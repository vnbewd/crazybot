# -*- coding: utf-8 -*-
"""
tools/text_tool.py — 🔤 bộ công cụ văn bản.

Đếm · Dọn khoảng trắng · Đổi hoa/thường · Mật khẩu · So sánh · Chuyển đổi
(JSON đẹp, base64, slug, bỏ dấu tiếng Việt)

Chạy thuần Python — nhanh, không tốn phí gọi AI.
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import string

from .. import ui
from ..kit import ToolError
from ..utils import fmt, render
from . import common

KEY = "txt"
GROUP = "A"
EMOJI = "🔤"


def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [
        ("txt.btn.count", "tl|txt|start|count"),
        ("txt.btn.clean", "tl|txt|start|clean"),
        ("txt.btn.case", "tl|txt|start|case"),
        ("txt.btn.pass", "tl|txt|pass|"),
        ("txt.btn.compare", "tl|txt|start|compare"),
        ("txt.btn.convert", "tl|txt|start|convert"),
    ]
    kit.edit(call, kit.t(uid, "tool.txt.desc"), ui.kb_tool(lang, KEY, actions))


def start(kit, call, action: str):
    uid = call.from_user.id
    hints = {
        "count": "txt.hint.count",
        "clean": "txt.hint.clean",
        "case": "txt.hint.case",
        "compare": "txt.hint.compare",
        "convert": "txt.hint.convert",
    }
    kit.ask(call, "txt:input", kit.t(uid, hints.get(action, "txt.hint.count")),
            ui.kb_cancel(kit.lang(uid), KEY), data={"action": action})


def on_input(kit, msg, data):
    action = data.get("action") or "count"
    text = msg.text or ""
    if not text.strip():
        raise ToolError("txt.err.empty")

    if action == "count":
        return _do_count(kit, msg, text)
    if action == "clean":
        return _do_clean(kit, msg, text)
    if action == "case":
        return _ask_case(kit, msg, text)
    if action == "compare":
        return _do_compare(kit, msg, text)
    if action == "convert":
        return _ask_convert(kit, msg, text)
    return _do_count(kit, msg, text)


# ─────────────────────────── đếm ───────────────────────────
def _do_count(kit, msg, text: str):
    uid, chat_id = msg.from_user.id, msg.chat.id
    words = len(re.findall(r"\S+", text))
    chars = len(text)
    chars_no_space = len(re.sub(r"\s", "", text))
    sentences = len([s for s in re.split(r"[.!?…]+", text) if s.strip()])
    paragraphs = len([p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()])
    lines = len(text.splitlines())
    minutes = max(1, round(words / 200)) if words else 0

    body = kit.t(uid, "txt.count.body", words=words, chars=chars, nospace=chars_no_space,
                 sentences=sentences, paragraphs=paragraphs, lines=lines,
                 chars_no_diacritic=len(fmt.strip_diacritics(text)), read=minutes)
    kit.clear_state(chat_id, uid)
    kit.send(chat_id, body, ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|txt"))


# ─────────────────────────── dọn khoảng trắng ──────────────
def _do_clean(kit, msg, text: str):
    uid, chat_id = msg.from_user.id, msg.chat.id
    out_lines = []
    for line in text.splitlines():
        line = re.sub(r"[ \t\u00a0]+", " ", line).strip()
        out_lines.append(line)
    cleaned = "\n".join(out_lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    saved = len(text) - len(cleaned)
    _send_long(kit, chat_id, uid, cleaned,
               header=kit.t(uid, "txt.clean.done", saved=saved))


# ─────────────────────────── hoa/thường ────────────────────
def _ask_case(kit, msg, text: str):
    uid = msg.from_user.id
    kit.set_state(msg, "txt:case", {"text": text})
    lang = kit.lang(uid)
    kit.send(msg.chat.id, kit.t(uid, "txt.case.pick"), ui.kb_cancel(lang, KEY, extra=[
        (kit.t(lang, "txt.case.upper"), "tl|txt|case_go|upper"),
        (kit.t(lang, "txt.case.lower"), "tl|txt|case_go|lower"),
        (kit.t(lang, "txt.case.title"), "tl|txt|case_go|title"),
        (kit.t(lang, "txt.case.sentence"), "tl|txt|case_go|sentence"),
    ]))


def case_go(kit, call, payload: str):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st:
        raise ToolError("err.state_expired")
    text = st[1].get("text") or ""
    mode = payload or "lower"
    if mode == "upper":
        out = text.upper()
    elif mode == "lower":
        out = text.lower()
    elif mode == "title":
        out = string.capwords(text)
    else:
        out = ". ".join(s.strip().capitalize() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip())
    kit.clear_state(chat_id, uid)
    _send_long(kit, chat_id, uid, out, header=kit.t(uid, f"txt.case.{mode}"))


# ─────────────────────────── mật khẩu ──────────────────────
def start_password(kit, call, _payload=""):
    uid = call.from_user.id
    lang = kit.lang(uid)
    kit.send(call.message.chat.id if call.message else uid,
             kit.t(uid, "txt.pass.pick"),
             ui.kb_cancel(lang, KEY, extra=[
                 ("8", "tl|txt|pass_go|8"), ("12", "tl|txt|pass_go|12"),
                 ("16", "tl|txt|pass_go|16"), ("24", "tl|txt|pass_go|24"),
             ]))


def pass_go(kit, call, payload: str):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    try:
        length = max(6, min(64, int(payload or "12")))
    except ValueError:
        length = 12

    alphabet = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pwd) and any(c.isupper() for c in pwd)
                and any(c.isdigit() for c in pwd) and any(c in "!@#$%^&*()-_=+" for c in pwd)):
            break
    strong = _strength(pwd)
    kit.send(chat_id, kit.t(uid, "txt.pass.done", pwd=f"<code>{pwd}</code>", n=length,
                            strength=strong),
             ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|txt"))


def _strength(pwd: str) -> str:
    score = 0
    score += 1 if len(pwd) >= 12 else 0
    score += 1 if len(pwd) >= 16 else 0
    score += sum(1 for ok in (any(c.islower() for c in pwd), any(c.isupper() for c in pwd),
                              any(c.isdigit() for c in pwd),
                              any(not c.isalnum() for c in pwd)) if ok)
    return "★★★★★"[:min(5, score)] or "★"


# ─────────────────────────── so sánh ───────────────────────
def _do_compare(kit, msg, text: str):
    uid, chat_id = msg.from_user.id, msg.chat.id
    blocks = fmt.split_blocks(text)
    if len(blocks) < 2:
        raise ToolError("txt.err.compare")

    a_lines = [l.strip() for l in blocks[0].splitlines() if l.strip()]
    b_lines = [l.strip() for l in blocks[1].splitlines() if l.strip()]
    only_a = [l for l in a_lines if l not in b_lines]
    only_b = [l for l in b_lines if l not in a_lines]
    same = len([l for l in a_lines if l in b_lines])

    parts = [kit.t(uid, "txt.compare.head",
                   na=len(a_lines), nb=len(b_lines), same=same,
                   diff=len(a_lines) + len(b_lines) - 2 * same)]
    if only_a:
        parts.append(kit.t(uid, "txt.compare.only_a"))
        parts.extend(f"• {line}" for line in only_a[:30])
    if only_b:
        parts.append(kit.t(uid, "txt.compare.only_b"))
        parts.extend(f"• {line}" for line in only_b[:30])
    if not only_a and not only_b:
        parts.append(kit.t(uid, "txt.compare.same"))
    kit.clear_state(chat_id, uid)
    _send_long(kit, chat_id, uid, "\n".join(parts))


# ─────────────────────────── chuyển đổi ────────────────────
def _ask_convert(kit, msg, text: str):
    uid = msg.from_user.id
    kit.set_state(msg, "txt:convert", {"text": text})
    lang = kit.lang(uid)
    kit.send(msg.chat.id, kit.t(uid, "txt.convert.pick"), ui.kb_cancel(lang, KEY, extra=[
        (kit.t(lang, "txt.convert.json"), "tl|txt|convert_go|json"),
        (kit.t(lang, "txt.convert.b64"), "tl|txt|convert_go|b64"),
        (kit.t(lang, "txt.convert.unb64"), "tl|txt|convert_go|unb64"),
        (kit.t(lang, "txt.convert.slug"), "tl|txt|convert_go|slug"),
        (kit.t(lang, "txt.convert.noaccent"), "tl|txt|convert_go|noaccent"),
        (kit.t(lang, "txt.convert.upper_first"), "tl|txt|convert_go|capitalize"),
    ]))


def convert_go(kit, call, payload: str):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st:
        raise ToolError("err.state_expired")
    text = st[1].get("text") or ""
    mode = payload or "json"

    if mode == "json":
        try:
            out = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
        except ValueError:
            raise ToolError("txt.err.json")
    elif mode == "b64":
        out = base64.b64encode(text.encode("utf-8")).decode("ascii")
    elif mode == "unb64":
        try:
            out = base64.b64decode(text.strip(), validate=False).decode("utf-8", "replace")
        except Exception:
            raise ToolError("txt.err.b64")
    elif mode == "slug":
        out = fmt.slugify(text)
    elif mode == "noaccent":
        out = fmt.strip_diacritics(text)
    else:
        out = text[:1].upper() + text[1:]

    kit.clear_state(chat_id, uid)
    _send_long(kit, chat_id, uid, out, header=kit.t(uid, "txt.convert.done"))


# ─────────────────────────── gửi kết quả ───────────────────
def _send_long(kit, chat_id: int, uid: int, text: str, header: str = ""):
    """Ngắn thì gửi thẳng, dài thì đóng gói .txt cho khỏi trôi tin nhắn."""
    lang = kit.lang(uid)
    kb = ui.kb_buttons(lang, [], back_cb="tl|core|tool|txt")
    full = (header + "\n\n" + text) if header else text
    if len(full) <= 3000:
        kit.send(chat_id, full, kb)
        return
    path = kit.temp_path(".txt", "text")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(full)
    size = render.size_human(os.path.getsize(path))
    kit.send_file(chat_id, path, caption=kit.t(uid, "txt.sent_as_file", n=len(text), size=size),
                  kb=kb)


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_cb(KEY, "pass", start_password)
    kit.add_cb(KEY, "pass_go", pass_go)
    kit.add_cb(KEY, "case_go", case_go)
    kit.add_cb(KEY, "convert_go", convert_go)
    kit.add_step("txt:input", on_input)
    kit.add_step("txt:case", common.hint_buttons)
    kit.add_step("txt:convert", common.hint_buttons)
