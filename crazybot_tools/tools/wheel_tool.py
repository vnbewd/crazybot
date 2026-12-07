# -*- coding: utf-8 -*-
"""
tools/wheel_tool.py — 🎡 vòng quay quyết định.

Quay ngẫu nhiên · Chia đội · Bốc thăm người thắng

Vòng quay được vẽ bằng Pillow nên gửi thẳng vào chat, không cần ảnh mẫu.
Dùng random.SystemRandom (nguồn ngẫu nhiên của hệ điều hành) — không thiên vị.
"""
from __future__ import annotations

import math
import random
from html import escape
from typing import Sequence

from PIL import Image, ImageDraw

from .. import ui
from ..kit import ToolError
from ..utils import render
from . import common

KEY = "wheel"
GROUP = "B"
EMOJI = "🎡"

PALETTE = [
    (239, 68, 68), (249, 115, 22), (234, 179, 8), (34, 197, 94),
    (14, 165, 233), (99, 102, 241), (168, 85, 247), (236, 72, 153),
    (20, 184, 166), (132, 204, 22), (244, 63, 94), (59, 130, 246),
]
MIN_ITEMS, MAX_ITEMS = 2, 12
_rng = random.SystemRandom()


def menu(kit, call):
    uid = call.from_user.id
    kit.edit(call, kit.t(uid, "tool.wheel.desc"),
             ui.kb_tool(kit.lang(uid), KEY, [("wheel.btn.start", "tl|wheel|start|")]))


def start(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "wheel:items", kit.t(uid, "wheel.ask"),
            ui.kb_cancel(kit.lang(uid), KEY), data={})


def on_items(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    items = _parse_items(msg.text or "")
    if len(items) < MIN_ITEMS:
        raise ToolError("wheel.err.need_two")
    if len(items) > MAX_ITEMS:
        raise ToolError("wheel.err.too_many", max=MAX_ITEMS)

    kit.set_state(msg, "wheel:ready", {"items": items})
    lang = kit.lang(uid)
    listing = "\n".join(f"{i+1}. {name}" for i, name in enumerate(items))
    kit.send(chat_id, kit.t(uid, "wheel.ready", n=len(items), list=listing),
             ui.kb_cancel(lang, KEY, extra=[
                 (kit.t(lang, "wheel.btn.spin"), "tl|wheel|spin|"),
                 (kit.t(lang, "wheel.btn.teams2"), "tl|wheel|teams|2"),
                 (kit.t(lang, "wheel.btn.teams3"), "tl|wheel|teams|3"),
                 (kit.t(lang, "wheel.btn.pick2"), "tl|wheel|pick|2"),
             ]))


def _parse_items(raw: str) -> list[str]:
    text = raw.replace(";", "\n").replace("|", "\n")
    parts: list[str] = []
    for line in text.splitlines():
        for piece in line.split(","):
            name = piece.strip(" \t-•")
            if name:
                parts.append(name[:40])
    # bỏ trùng nhưng giữ thứ tự
    seen, out = set(), []
    for name in parts:
        key = name.lower()
        if key not in seen:
            seen.add(key)
            out.append(name)
    return out


def _ready(kit, call):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st or not st[1].get("items"):
        raise ToolError("err.state_expired")
    return chat_id, uid, st[1]["items"]


def spin(kit, call, _payload=""):
    chat_id, uid, items = _ready(kit, call)
    winner = _rng.choice(items)
    path = _draw_wheel(kit, items, winner)
    kit.clear_state(chat_id, uid)
    kit.send_file(chat_id, path,
                  caption=kit.t(uid, "wheel.result", winner=escape(winner)),
                  as_photo=True,
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|wheel"))


def teams(kit, call, payload: str):
    chat_id, uid, items = _ready(kit, call)
    try:
        count = max(2, min(6, int(payload or "2")))
    except ValueError:
        count = 2
    if len(items) < count:
        raise ToolError("wheel.err.need_people", n=count)

    shuffled = items[:]
    _rng.shuffle(shuffled)
    buckets: list[list[str]] = [[] for _ in range(count)]
    for i, name in enumerate(shuffled):
        buckets[i % count].append(name)

    lines = []
    for i, bucket in enumerate(buckets, start=1):
        members = ", ".join(bucket)
        lines.append(kit.t(uid, "wheel.team_line", n=i, count=len(bucket), members=escape(members)))
    kit.clear_state(chat_id, uid)
    kit.send(chat_id, kit.t(uid, "wheel.teams.result", list="\n".join(lines)),
             ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|wheel"))


def pick(kit, call, payload: str):
    chat_id, uid, items = _ready(kit, call)
    try:
        count = max(1, min(len(items), int(payload or "1")))
    except ValueError:
        count = 1
    winners = _rng.sample(items, count)
    kit.clear_state(chat_id, uid)
    listing = "\n".join(f"🏅 {escape(name)}" for name in winners)
    kit.send(chat_id, kit.t(uid, "wheel.pick.result", n=count, list=listing),
             ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|wheel"))


# ═══════════════════════════ vẽ vòng quay ═══════════════════
def _draw_wheel(kit, items: Sequence[str], winner: str | None = None) -> str:
    size = 900
    center = size // 2
    radius = 360
    img = render.gradient((size, size + 120), (255, 255, 255), (241, 245, 249), diagonal=False)
    draw = ImageDraw.Draw(img)

    n = len(items)
    step = 360 / n
    start = -90 - step / 2          # để lát cắt đầu tiên nằm chính giữa phía trên
    winner_index = items.index(winner) if winner in items else -1

    for i, name in enumerate(items):
        a0 = start + i * step
        a1 = a0 + step
        color = PALETTE[i % len(PALETTE)]
        draw.pieslice((center - radius, center - radius, center + radius, center + radius),
                      a0, a1, fill=color, outline=(255, 255, 255), width=3)
        if i == winner_index:
            draw.pieslice((center - radius - 4, center - radius - 4,
                           center + radius + 4, center + radius + 4),
                          a0, a1, outline=(17, 24, 39), width=8)

        # nhãn: đặt ngang trong nan (luôn đọc được, không bị lộn ngược)
        mid = math.radians(a0 + step / 2)
        f_label = render.font(26 if n <= 6 else 22 if n <= 9 else 18, bold=True)
        dist = radius * 0.62
        arc_w = int(2 * dist * math.sin(math.radians(step) / 2) * 1.05)
        label = render.ellipsis(draw, name, f_label, max(60, arc_w))
        draw.text((center + math.cos(mid) * dist, center + math.sin(mid) * dist),
                  label, font=f_label, fill=(255, 255, 255), anchor="mm")

    # trục giữa
    draw.ellipse((center - 46, center - 46, center + 46, center + 46),
                 fill=(255, 255, 255), outline=(17, 24, 39), width=5)
    draw.text((center, center), "🎯", font=render.font(40), anchor="mm")

    # mũi tên chỉ ở đỉnh
    draw.polygon([(center, center - radius - 2), (center - 26, center - radius - 52),
                  (center + 26, center - radius - 52)], fill=(17, 24, 39))

    f = render.font(34, bold=True)
    caption = winner or kit.t(kit.default_lang, "wheel.title")
    draw.text((center, size + 46), render.ellipsis(draw, caption, f, size - 60),
              font=f, fill=(17, 24, 39), anchor="mm")

    path = kit.temp_path(".png", "wheel")
    img.save(path, "PNG", optimize=True)
    return path


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_cb(KEY, "spin", spin)
    kit.add_cb(KEY, "teams", teams)
    kit.add_cb(KEY, "pick", pick)
    kit.add_step("wheel:items", on_items)
    kit.add_step("wheel:ready", common.hint_buttons)
