# -*- coding: utf-8 -*-
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import config

TZ = ZoneInfo(config.TIMEZONE)


# ---------- Thời gian ----------
def now() -> datetime:
    return datetime.now(TZ)


def today_str() -> str:
    """'2026-12-07' theo giờ Việt Nam."""
    return now().strftime("%Y-%m-%d")


def next_reset_str() -> str:
    """Chuỗi hiển thị: '08/12 00:00'."""
    t = now() + timedelta(days=1)
    t = t.replace(hour=config.DAILY_RESET_HOUR, minute=0, second=0, microsecond=0)
    return t.strftime("%d/%m %H:%M")


# ---------- Kết nối ----------
def connect() -> sqlite3.Connection:
    con = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")   # cho phép đọc trong lúc ghi
    con.execute("PRAGMA busy_timeout=5000")  # chờ 5s thay vì báo lỗi ngay
    return con


def init_db() -> None:
    con = connect()
    try:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id      INTEGER PRIMARY KEY,
            username     TEXT,
            first_name   TEXT,
            lang         TEXT    DEFAULT 'vi',
            points       INTEGER DEFAULT 0,
            invited      INTEGER DEFAULT 0,
            valid_invites INTEGER DEFAULT 0,
            used_today   INTEGER DEFAULT 0,
            last_daily   TEXT,
            created_at   TEXT
        );

        CREATE TABLE IF NOT EXISTS daily_claims (
            user_id    INTEGER NOT NULL,
            claim_date TEXT    NOT NULL,   -- 'YYYY-MM-DD' giờ VN
            points     INTEGER NOT NULL,
            claimed_at TEXT    NOT NULL,
            PRIMARY KEY (user_id, claim_date)
        );

        CREATE TABLE IF NOT EXISTS groups (
            chat_id  INTEGER PRIMARY KEY,
            title    TEXT,
            lang     TEXT DEFAULT 'vi',
            welcome  TEXT,
            rules    TEXT,
            banwords TEXT,
            antispam INTEGER DEFAULT 1
        );

        CREATE INDEX IF NOT EXISTS idx_daily_date
            ON daily_claims(claim_date);
        """)

        # --- Migration: project cũ của bạn có thể thiếu vài cột ---
        cols = [r["name"] for r in con.execute("PRAGMA table_info(users)")]
        for name, ddl in [
            ("lang", "TEXT DEFAULT 'vi'"),
            ("points", "INTEGER DEFAULT 0"),
            ("invited", "INTEGER DEFAULT 0"),
            ("valid_invites", "INTEGER DEFAULT 0"),
            ("used_today", "INTEGER DEFAULT 0"),
            ("last_daily", "TEXT"),
            ("created_at", "TEXT"),
        ]:
            if name not in cols:
                con.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")
                print(f"[migration] users += {name}")
    finally:
        con.close()


# ---------- Người dùng ----------
def ensure_user(user, *, _con=None) -> None:
    """Tạo user nếu chưa có. Không ghi đè dữ liệu cũ."""
    con = _con or connect()
    own = _con is None
    try:
        con.execute(
            "INSERT OR IGNORE INTO users(user_id, username, first_name, lang, points, created_at) "
            "VALUES (?,?,?,?,0,?)",
            (user.id, user.username, user.first_name or "",
             "vi", now().isoformat(timespec="seconds")))
        con.execute(
            "UPDATE users SET username=?, first_name=? WHERE user_id=?",
            (user.username, user.first_name or "", user.id))
    finally:
        if own:
            con.close()


def get_user(user_id: int):
    con = connect()
    try:
        return con.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    finally:
        con.close()


def add_points(user_id: int, delta: int) -> int:
    con = connect()
    try:
        con.execute("UPDATE users SET points = points + ? WHERE user_id=?",
                    (delta, user_id))
        row = con.execute("SELECT points FROM users WHERE user_id=?", (user_id,)).fetchone()
        return row["points"] if row else 0
    finally:
        con.close()


# ---------- Ngôn ngữ ----------
def get_lang(user_id: int) -> str:
    row = get_user(user_id)
    return (row["lang"] if row and row["lang"] else "vi")


def set_lang(user_id: int, lang: str) -> None:
    con = connect()
    try:
        con.execute("UPDATE users SET lang=? WHERE user_id=?", (lang, user_id))
    finally:
        con.close()


def get_group_lang(chat_id: int) -> str:
    con = connect()
    try:
        row = con.execute("SELECT lang FROM groups WHERE chat_id=?", (chat_id,)).fetchone()
        return (row["lang"] if row and row["lang"] else "vi")
    finally:
        con.close()


def set_group_lang(chat_id: int, lang: str) -> None:
    con = connect()
    try:
        con.execute(
            "INSERT INTO groups(chat_id, lang) VALUES (?,?) "
            "ON CONFLICT(chat_id) DO UPDATE SET lang=excluded.lang",
            (chat_id, lang))
    finally:
        con.close()


# ---------- ⭐ QUÀ MỖI NGÀY — 2 hàm cốt lõi ----------
def can_claim_today(user_id: int) -> bool:
    con = connect()
    try:
        row = con.execute(
            "SELECT 1 FROM daily_claims WHERE user_id=? AND claim_date=?",
            (user_id, today_str())).fetchone()
        return row is None
    finally:
        con.close()


def claim_daily(user_id: int, amount: int) -> tuple[bool, int]:
    """
    Trả về (đã_nhận_được, số_điểm_vừa_cộng).
    Bấm 100 lần liên tiếp: chỉ lần đầu trả (True, 20000),
    tất cả lần sau trả (False, 0). Không cần khoá ngoài.
    """
    today = today_str()
    stamp = now().isoformat(timespec="seconds")

    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")          # khoá ghi, chặn 2 request cùng lúc

        # user phải tồn tại trước khi ghi
        con.execute(
            "INSERT OR IGNORE INTO users(user_id, lang, points, created_at) "
            "VALUES (?,?,0,?)", (user_id, "vi", stamp))

        cur = con.execute(
            "INSERT OR IGNORE INTO daily_claims(user_id, claim_date, points, claimed_at) "
            "VALUES (?,?,?,?)", (user_id, today, amount, stamp))

        if cur.rowcount == 0:                   # hôm nay đã có bản ghi → từ chối
            con.execute("ROLLBACK")
            return False, 0

        con.execute(
            "UPDATE users SET points = points + ?, last_daily = ? WHERE user_id=?",
            (amount, today, user_id))

        con.execute("COMMIT")
        return True, amount
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        con.close()


def daily_report(day: str | None = None) -> dict:
    """Dùng cho admin: hôm nay phát bao nhiêu, bao nhiêu người."""
    day = day or today_str()
    con = connect()
    try:
        r = con.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(points),0) AS total "
            "FROM daily_claims WHERE claim_date=?", (day,)).fetchone()
        return {"count": r["n"], "total": r["total"], "date": day}
    finally:
        con.close()

