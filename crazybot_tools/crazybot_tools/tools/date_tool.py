# -*- coding: utf-8 -*-
"""
tools/date_tool.py — 📅 tính ngày.

Khoảng cách 2 mốc · Tính tuổi · Đếm ngược · Cộng/trừ ngày · Kỷ niệm kế tiếp

Nhận nhiều kiểu gõ: 25/12/2025, 25-12-2025, 2025-12-25, 25/12 (năm nay).
"""
from __future__ import annotations

from datetime import date

from .. import ui
from ..kit import ToolError
from ..utils import fmt

KEY = "date"
GROUP = "B"
EMOJI = "📅"


def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [
        ("date.btn.between", "tl|date|start|between"),
        ("date.btn.age", "tl|date|start|age"),
        ("date.btn.countdown", "tl|date|start|countdown"),
        ("date.btn.add", "tl|date|start|add"),
        ("date.btn.anniversary", "tl|date|start|anniversary"),
    ]
    kit.edit(call, kit.t(uid, "tool.date.desc"), ui.kb_tool(lang, KEY, actions))


def start(kit, call, action: str):
    uid = call.from_user.id
    kit.ask(call, "date:input", kit.t(uid, f"date.hint.{action or 'between'}"),
            ui.kb_cancel(kit.lang(uid), KEY), data={"action": action or "between"})


def on_input(kit, msg, data):
    action = data.get("action") or "between"
    raw = (msg.text or "").strip()
    parts = [p.strip() for p in raw.replace("\n", "|").split("|")]
    today = date.today()

    if action == "between":
        if len(parts) < 2:
            raise ToolError("date.err.between")
        a = fmt.parse_date(parts[0], today.year)
        b = fmt.parse_date(parts[1], today.year)
        if not a or not b:
            raise ToolError("date.err.format")
        days = fmt.days_between(a, b)
        text = kit.t(msg.from_user.id, "date.between.result",
                     a=fmt.fmt_date(a), b=fmt.fmt_date(b), days=abs(days),
                     weeks=abs(days) // 7, left=abs(days) % 7,
                     months=round(abs(days) / 30.44, 1),
                     years=round(abs(days) / 365.25, 2),
                     order=kit.t(msg.from_user.id,
                                 "date.after" if days >= 0 else "date.before"))

    elif action == "age":
        birth = fmt.parse_date(parts[0], today.year)
        if not birth:
            raise ToolError("date.err.format")
        if birth > today:
            raise ToolError("date.err.future")
        y, m, d = fmt.age_on(birth, today)
        nxt = fmt.next_anniversary(birth, today)
        text = kit.t(msg.from_user.id, "date.age.result",
                     birth=fmt.fmt_date(birth), years=y, months=m, days=d,
                     total_days=fmt.days_between(birth, today),
                     next=fmt.fmt_date(nxt), left=fmt.days_between(today, nxt))

    elif action == "countdown":
        target = fmt.parse_date(parts[0], today.year)
        if not target:
            raise ToolError("date.err.format")
        delta = fmt.days_between(today, target)
        text = kit.t(msg.from_user.id, "date.countdown.result",
                     target=fmt.fmt_date(target), weekday=fmt.weekday_vi(target),
                     days=delta if delta >= 0 else 0,
                     passed=(kit.t(msg.from_user.id, "date.passed", n=abs(delta))
                             if delta < 0 else ""),
                     weeks=abs(delta) // 7, left=abs(delta) % 7)

    elif action == "add":
        base = fmt.parse_date(parts[0], today.year)
        if not base or len(parts) < 2:
            raise ToolError("date.err.add")
        amount = fmt.parse_int(parts[1].replace("+", ""))
        if amount is None:
            raise ToolError("date.err.add")
        result = fmt.add_days(base, amount)
        text = kit.t(msg.from_user.id, "date.add.result",
                     base=fmt.fmt_date(base), n=amount, result=fmt.fmt_date(result),
                     weekday=fmt.weekday_vi(result))

    else:  # anniversary
        day = fmt.parse_date(parts[0], today.year)
        if not day:
            raise ToolError("date.err.format")
        nxt = fmt.next_anniversary(day, today)
        text = kit.t(msg.from_user.id, "date.anniversary.result",
                     day=fmt.fmt_date(day), next=fmt.fmt_date(nxt),
                     weekday=fmt.weekday_vi(nxt),
                     left=fmt.days_between(today, nxt),
                     years=nxt.year - day.year)

    kit.clear_state(msg.chat.id, msg.from_user.id)
    kit.send(msg.chat.id, text, ui.kb_buttons(kit.lang(msg.from_user.id), [],
                                              back_cb="tl|core|tool|date"))


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_step("date:input", on_input)
