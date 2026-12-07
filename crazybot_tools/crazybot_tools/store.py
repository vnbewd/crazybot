# -*- coding: utf-8 -*-
"""
store.py — SQLite cho bộ tool.

Chỉ 4 bảng, không dính gì tới DB của bot bạn (dùng file riêng):
  user_lang    ngôn ngữ từng người dùng
  state        phiên đang chờ nhập (mỗi chat+user 1 dòng)
  ledger       sổ thu chi của CrazyBiz
  counters     số đếm (số hóa đơn tự tăng)

Vì sao state để trong DB chứ không để dict trong RAM:
  bot restart / chạy nhiều process → người dùng vẫn đang ở giữa luồng nhập liệu,
  mất state là bot "quên" mất họ đang làm gì.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_lang (
    user_id   INTEGER PRIMARY KEY,
    lang      TEXT NOT NULL,
    updated   REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS state (
    chat_id   INTEGER NOT NULL,
    user_id   INTEGER NOT NULL,
    step      TEXT NOT NULL,
    data      TEXT NOT NULL DEFAULT '{}',
    updated   REAL NOT NULL,
    PRIMARY KEY (chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS ledger (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   INTEGER NOT NULL,
    kind      TEXT NOT NULL,              -- 'in' = thu, 'out' = chi
    amount    REAL NOT NULL,
    note      TEXT NOT NULL DEFAULT '',
    created   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ledger_user ON ledger(user_id, created);
CREATE TABLE IF NOT EXISTS counters (
    name      TEXT PRIMARY KEY,
    value     INTEGER NOT NULL
);
"""


class Store:
    def __init__(self, path: str):
        self.path = path
        folder = os.path.dirname(os.path.abspath(path))
        if folder:
            os.makedirs(folder, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            try:
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA synchronous=NORMAL")
            except sqlite3.Error:
                pass
            self._conn.commit()

    # ───────────────────────── ngôn ngữ ─────────────────────────
    def get_lang(self, user_id: int) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT lang FROM user_lang WHERE user_id=?", (int(user_id),)
            ).fetchone()
        return row["lang"] if row else None

    def set_lang(self, user_id: int, lang: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO user_lang(user_id, lang, updated) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET lang=excluded.lang, updated=excluded.updated",
                (int(user_id), lang, time.time()),
            )
            self._conn.commit()

    # ───────────────────────── phiên nhập ───────────────────────
    def get_state(self, chat_id: int, user_id: int):
        with self._lock:
            row = self._conn.execute(
                "SELECT step, data, updated FROM state WHERE chat_id=? AND user_id=?",
                (int(chat_id), int(user_id)),
            ).fetchone()
        if not row:
            return None
        try:
            data = json.loads(row["data"] or "{}")
        except ValueError:
            data = {}
        data["_ts"] = row["updated"]
        return row["step"], data

    def set_state(self, chat_id: int, user_id: int, step: str, data: dict | None = None) -> None:
        payload = json.dumps(data or {}, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                "INSERT INTO state(chat_id, user_id, step, data, updated) VALUES(?,?,?,?,?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET "
                "step=excluded.step, data=excluded.data, updated=excluded.updated",
                (int(chat_id), int(user_id), step, payload, time.time()),
            )
            self._conn.commit()

    def update_state_data(self, chat_id: int, user_id: int, data: dict) -> None:
        payload = json.dumps(data, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                "UPDATE state SET data=?, updated=? WHERE chat_id=? AND user_id=?",
                (payload, time.time(), int(chat_id), int(user_id)),
            )
            self._conn.commit()

    def clear_state(self, chat_id: int, user_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM state WHERE chat_id=? AND user_id=?",
                (int(chat_id), int(user_id)),
            )
            self._conn.commit()

    def purge_old_states(self, ttl: int) -> int:
        with self._lock:
            cur = self._conn.execute("DELETE FROM state WHERE updated < ?", (time.time() - ttl,))
            self._conn.commit()
        return cur.rowcount or 0

    # ───────────────────────── sổ thu chi ───────────────────────
    def add_ledger(self, user_id: int, kind: str, amount: float, note: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO ledger(user_id, kind, amount, note, created) VALUES(?,?,?,?,?)",
                (int(user_id), kind, float(amount), note, time.time()),
            )
            self._conn.commit()
        return cur.lastrowid

    def sum_ledger(self, user_id: int, since: float, kind: str | None = None) -> float:
        sql = "SELECT COALESCE(SUM(amount),0) AS s FROM ledger WHERE user_id=? AND created>=?"
        args: list = [int(user_id), since]
        if kind:
            sql += " AND kind=?"
            args.append(kind)
        with self._lock:
            row = self._conn.execute(sql, args).fetchone()
        return float(row["s"] or 0)

    def count_ledger(self, user_id: int, since: float) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM ledger WHERE user_id=? AND created>=?",
                (int(user_id), since),
            ).fetchone()
        return int(row["c"] or 0)

    def last_ledger(self, user_id: int, limit: int = 10) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT kind, amount, note, created FROM ledger "
                "WHERE user_id=? ORDER BY id DESC LIMIT ?",
                (int(user_id), int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_ledger(self, user_id: int) -> int:
        with self._lock:
            cur = self._conn.execute("DELETE FROM ledger WHERE user_id=?", (int(user_id),))
            self._conn.commit()
        return cur.rowcount or 0

    # ───────────────────────── số đếm ───────────────────────────
    def next_counter(self, name: str) -> int:
        with self._lock:
            self._conn.execute(
                "INSERT INTO counters(name, value) VALUES(?, 1) "
                "ON CONFLICT(name) DO UPDATE SET value = value + 1",
                (name,),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT value FROM counters WHERE name=?", (name,)).fetchone()
        return int(row["value"])

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass
