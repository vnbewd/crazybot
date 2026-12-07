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

        -- Ai mời ai. invited_id là khoá chính: 1 người chỉ được mời 1 lần.
        CREATE TABLE IF NOT EXISTS referrals (
            invited_id  INTEGER PRIMARY KEY,
            inviter_id  INTEGER NOT NULL,
            created_at  TEXT    NOT NULL,
            credited    INTEGER DEFAULT 0,   -- 0 = chờ dùng thật, 1 = đã cộng điểm
            credited_at TEXT
        );

        CREATE TABLE IF NOT EXISTS topups (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL,
            package_id TEXT,
            amount     TEXT,
            points     INTEGER NOT NULL,
            status     TEXT DEFAULT 'pending',  -- pending / approved / rejected
            created_at TEXT NOT NULL,
            decided_at TEXT
        );

        CREATE TABLE IF NOT EXISTS feedbacks (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL,
            username   TEXT,
            text       TEXT NOT NULL,
            created_at TEXT NOT NULL,
            handled    INTEGER DEFAULT 0
        );

        -- Phiên chờ nhập (báo lỗi, sửa cài đặt nhóm...)
        CREATE TABLE IF NOT EXISTS states (
            user_id    INTEGER PRIMARY KEY,
            kind       TEXT NOT NULL,
            data       TEXT DEFAULT '{}',
            updated_at TEXT NOT NULL
        );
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

        gcols = [r["name"] for r in con.execute("PRAGMA table_info(groups)")]
        for name, ddl in [
            ("lang", "TEXT DEFAULT 'vi'"),
            ("welcome", "TEXT"),
            ("rules", "TEXT"),
            ("banwords", "TEXT"),
            ("antispam", "INTEGER DEFAULT 1"),
            ("owner_id", "INTEGER DEFAULT 0"),
            ("title", "TEXT"),
        ]:
            if name not in gcols:
                con.execute(f"ALTER TABLE groups ADD COLUMN {name} {ddl}")
                print(f"[migration] groups += {name}")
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



# ═══════════════════════════════════════════════════════════
#  PHIÊN CHỜ NHẬP (báo lỗi, sửa cài đặt nhóm...)
# ═══════════════════════════════════════════════════════════
def set_state(user_id: int, kind: str, data: dict | None = None) -> None:
    import json
    con = connect()
    try:
        con.execute(
            "INSERT INTO states(user_id, kind, data, updated_at) VALUES (?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET kind=excluded.kind, "
            "data=excluded.data, updated_at=excluded.updated_at",
            (user_id, kind, json.dumps(data or {}, ensure_ascii=False),
             now().isoformat(timespec="seconds")))
    finally:
        con.close()


def get_state(user_id: int):
    import json
    con = connect()
    try:
        row = con.execute("SELECT kind, data, updated_at FROM states WHERE user_id=?",
                          (user_id,)).fetchone()
    finally:
        con.close()
    if not row:
        return None
    try:
        data = json.loads(row["data"] or "{}")
    except ValueError:
        data = {}
    return row["kind"], data


def clear_state(user_id: int) -> None:
    con = connect()
    try:
        con.execute("DELETE FROM states WHERE user_id=?", (user_id,))
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════
#  GIỚI THIỆU BẠN BÈ
# ═══════════════════════════════════════════════════════════
def create_referral(invited_id: int, inviter_id: int) -> bool:
    """Ghi nhận 1 lượt mời. Trả False nếu đã có hoặc không hợp lệ."""
    if not inviter_id or invited_id == inviter_id:
        return False
    stamp = now().isoformat(timespec="seconds")
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "INSERT OR IGNORE INTO users(user_id, lang, points, created_at) VALUES (?,?,0,?)",
            (invited_id, "vi", stamp))
        con.execute(
            "INSERT OR IGNORE INTO users(user_id, lang, points, created_at) VALUES (?,?,0,?)",
            (inviter_id, "vi", stamp))
        cur = con.execute(
            "INSERT OR IGNORE INTO referrals(invited_id, inviter_id, created_at, credited) "
            "VALUES (?,?,?,0)", (invited_id, inviter_id, stamp))
        if cur.rowcount == 0:
            con.execute("ROLLBACK")
            return False
        con.execute("UPDATE users SET invited = invited + 1 WHERE user_id=?", (inviter_id,))
        con.execute("COMMIT")
        return True
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        con.close()


def credit_referral(invited_id: int) -> tuple[int, int] | None:
    """
    Cộng thưởng khi người được mời dùng thật (nhận quà ngày / mở công cụ).
    Trả (inviter_id, points) đúng 1 lần duy nhất, các lần sau trả None.
    """
    stamp = now().isoformat(timespec="seconds")
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT inviter_id, credited FROM referrals WHERE invited_id=?",
            (invited_id,)).fetchone()
        if not row or row["credited"]:
            con.execute("ROLLBACK")
            return None
        inviter_id = row["inviter_id"]
        con.execute(
            "UPDATE referrals SET credited=1, credited_at=? WHERE invited_id=?",
            (stamp, invited_id))
        con.execute("UPDATE users SET points = points + ?, valid_invites = valid_invites + 1 "
                    "WHERE user_id=?", (config.INVITE_REWARD_POINTS, inviter_id))
        con.execute("UPDATE users SET points = points + ? WHERE user_id=?",
                    (config.INVITE_REWARD_POINTS, invited_id))
        con.execute("COMMIT")
        return inviter_id, config.INVITE_REWARD_POINTS
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        con.close()


def invite_stats(user_id: int) -> dict:
    con = connect()
    try:
        row = con.execute("SELECT invited, valid_invites FROM users WHERE user_id=?",
                          (user_id,)).fetchone()
        pending = con.execute(
            "SELECT COUNT(*) AS c FROM referrals WHERE inviter_id=? AND credited=0",
            (user_id,)).fetchone()["c"]
        return {"invited": row["invited"] if row else 0,
                "valid": row["valid_invites"] if row else 0,
                "pending": pending}
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════
#  NẠP ĐIỂM
# ═══════════════════════════════════════════════════════════
def topup_create(user_id: int, package_id: str, amount: str, points: int) -> int:
    stamp = now().isoformat(timespec="seconds")
    con = connect()
    try:
        cur = con.execute(
            "INSERT INTO topups(user_id, package_id, amount, points, status, created_at) "
            "VALUES (?,?,?,?,'pending',?)", (user_id, package_id, amount, points, stamp))
        return int(cur.lastrowid)
    finally:
        con.close()


def topup_get(tid: int):
    con = connect()
    try:
        return con.execute("SELECT * FROM topups WHERE id=?", (tid,)).fetchone()
    finally:
        con.close()


def topup_decide(tid: int, approve: bool) -> dict | None:
    """Admin duyệt/từ chối. Trả thông tin để báo người dùng, None nếu đã xử lý rồi."""
    stamp = now().isoformat(timespec="seconds")
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT * FROM topups WHERE id=?", (tid,)).fetchone()
        if not row or row["status"] != "pending":
            con.execute("ROLLBACK")
            return None
        con.execute("UPDATE topups SET status=?, decided_at=? WHERE id=?",
                    ("approved" if approve else "rejected", stamp, tid))
        if approve:
            con.execute("UPDATE users SET points = points + ? WHERE user_id=?",
                        (row["points"], row["user_id"]))
        con.execute("COMMIT")
        return dict(row)
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        con.close()


def topup_last(user_id: int, limit: int = 5) -> list[dict]:
    con = connect()
    try:
        rows = con.execute(
            "SELECT * FROM topups WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════
#  GÓP Ý / BÁO LỖI
# ═══════════════════════════════════════════════════════════
def feedback_add(user_id: int, username: str | None, text: str) -> int:
    con = connect()
    try:
        cur = con.execute(
            "INSERT INTO feedbacks(user_id, username, text, created_at) VALUES (?,?,?,?)",
            (user_id, username or "", text, now().isoformat(timespec="seconds")))
        return int(cur.lastrowid)
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════
#  XOÁ SẠCH DỮ LIỆU CỦA 1 NGƯỜI
# ═══════════════════════════════════════════════════════════
def wipe_user(user_id: int) -> None:
    """Xoá trí nhớ + lịch sử, GIỮ ví điểm và quà đã nhận hôm nay.

    Giữ daily_claims là cố ý: nếu xoá, người dùng bấm "xoá hết" rồi nhận quà
    lại trong cùng một ngày — thành lỗ hổng cày điểm.
    """
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM referrals WHERE invited_id=? OR inviter_id=?",
                    (user_id, user_id))
        con.execute("DELETE FROM topups WHERE user_id=?", (user_id,))
        con.execute("DELETE FROM feedbacks WHERE user_id=?", (user_id,))
        con.execute("DELETE FROM states WHERE user_id=?", (user_id,))
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════
#  NHÓM
# ═══════════════════════════════════════════════════════════
GROUP_FIELDS = {"welcome", "rules", "banwords", "antispam", "lang", "title"}


def upsert_group(chat_id: int, title: str = "", owner_id: int = 0) -> None:
    con = connect()
    try:
        con.execute(
            "INSERT INTO groups(chat_id, title, owner_id, lang) VALUES (?,?,?,'vi') "
            "ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title, "
            "owner_id=CASE WHEN excluded.owner_id>0 THEN excluded.owner_id ELSE owner_id END",
            (chat_id, title, owner_id))
    finally:
        con.close()


def get_group(chat_id: int):
    con = connect()
    try:
        return con.execute("SELECT * FROM groups WHERE chat_id=?", (chat_id,)).fetchone()
    finally:
        con.close()


def list_owned_groups(owner_id: int) -> list[dict]:
    con = connect()
    try:
        rows = con.execute(
            "SELECT * FROM groups WHERE owner_id=? ORDER BY chat_id", (owner_id,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def set_group_field(chat_id: int, field: str, value) -> None:
    if field not in GROUP_FIELDS:
        raise ValueError(f"field không hợp lệ: {field}")
    con = connect()
    try:
        con.execute("INSERT OR IGNORE INTO groups(chat_id, lang) VALUES (?,'vi')", (chat_id,))
        con.execute(f"UPDATE groups SET {field}=? WHERE chat_id=?", (value, chat_id))
    finally:
        con.close()
