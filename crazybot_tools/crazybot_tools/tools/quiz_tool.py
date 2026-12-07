# -*- coding: utf-8 -*-
"""
tools/quiz_tool.py — 🧠 quiz + trắc nghiệm tính cách.

Nội dung nằm trong data/quizzes.json — bạn tự thêm câu hỏi, không cần sửa code.

Cách chạy: mỗi câu là 1 tin nhắn có nút A/B/C/D. Bấm là biết đúng/sai ngay
(kèm giải thích), hết bài thì có ảnh kết quả để chia sẻ lên Facebook/TikTok.
"""
from __future__ import annotations

import json
import os

from PIL import ImageDraw

from .. import ui
from ..kit import ToolError
from ..utils import render
from . import common

KEY = "quiz"
GROUP = "C"
EMOJI = "🧠"

_DATA_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "data", "quizzes.json")
_CACHE: dict | None = None
LETTERS = "ABCD"


def _data() -> dict:
    global _CACHE
    if _CACHE is None:
        try:
            with open(_DATA_PATH, "r", encoding="utf-8") as fh:
                _CACHE = json.load(fh)
        except Exception:
            _CACHE = {}
    return _CACHE


def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [
        ("quiz.btn.personality", "tl|quiz|start|personality"),
        ("quiz.btn.knowledge", "tl|quiz|start|knowledge"),
        ("quiz.btn.fun", "tl|quiz|start|fun"),
    ]
    kit.edit(call, kit.t(uid, "tool.quiz.desc"), ui.kb_tool(lang, KEY, actions))


def start(kit, call, payload: str):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    kind = payload if payload in _data() else "knowledge"
    quiz = _data().get(kind) or {}
    if not quiz.get("questions"):
        raise ToolError("quiz.err.empty")

    state = {"kind": kind, "idx": 0, "score": 0, "picks": []}
    kit.set_state(call, "quiz:run", state)
    _send_question(kit, call, state)


def _send_question(kit, call, state: dict, edit: bool = False):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    quiz = _data()[state["kind"]]
    questions = quiz["questions"]
    idx = state["idx"]

    if idx >= len(questions):
        return _finish(kit, call, state)

    q = questions[idx]
    lines = [kit.t(uid, "quiz.progress", i=idx + 1, n=len(questions)), "", f"<b>{q['q']}</b>", ""]
    rows: list[list] = []
    for i, opt in enumerate(q["options"]):
        label = opt["text"] if isinstance(opt, dict) else opt
        lines.append(f"{LETTERS[i]}. {label}")
        rows.append([ui.B(f"{LETTERS[i]}", f"tl|quiz|ans|{i}")])
    rows.append([ui.B(kit.t(uid, "btn.cancel"), "tl|core|cancel|")])

    text = "\n".join(lines)
    kb = ui.M(rows)
    if edit and call.message:
        kit.edit(call, text, kb)
    else:
        kit.send(chat_id, text, kb)


def answer(kit, call, payload: str):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st or st[0] != "quiz:run":
        raise ToolError("quiz.err.expired")
    state = st[1]
    state.pop("_ts", None)

    quiz = _data()[state["kind"]]
    q = quiz["questions"][state["idx"]]
    try:
        choice = int(payload)
    except ValueError:
        raise ToolError("err.unknown_action")
    if not 0 <= choice < len(q["options"]):
        raise ToolError("err.unknown_action")

    is_personality = state["kind"] == "personality"
    lines = [f"<b>{q['q']}</b>", ""]

    if is_personality:
        picked = q["options"][choice]
        state.setdefault("picks", []).append(picked.get("type", "D"))
        lines.append(kit.t(uid, "quiz.picked", choice=picked["text"]))
        lines.append(kit.t(uid, "quiz.personality_note"))
    else:
        correct = int(q.get("answer", 0))
        right = choice == correct
        if right:
            state["score"] = int(state.get("score", 0)) + 1
        lines.append(kit.t(uid, "quiz.right") if right else
                     kit.t(uid, "quiz.wrong", answer=LETTERS[correct],
                           text=q["options"][correct]))
        if q.get("explain"):
            lines.append(f"<i>{q['explain']}</i>")

    state["idx"] = int(state["idx"]) + 1
    total = len(quiz["questions"])
    last = state["idx"] >= total
    kit.set_state(call, "quiz:run", state)

    label = kit.t(uid, "quiz.show_result") if last else kit.t(uid, "quiz.next", i=state["idx"] + 1)
    action = "tl|quiz|finish|" if last else "tl|quiz|next|"
    kit.edit(call, "\n".join(lines), ui.M([[ui.B(label, action)]]))


def next_question(kit, call, _payload=""):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st or st[0] != "quiz:run":
        raise ToolError("quiz.err.expired")
    state = st[1]
    state.pop("_ts", None)
    _send_question(kit, call, state, edit=True)


def finish(kit, call, _payload=""):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st:
        raise ToolError("quiz.err.expired")
    state = st[1]
    state.pop("_ts", None)
    kit.clear_state(chat_id, uid)

    kind = state.get("kind")
    quiz = _data()[kind]
    total = len(quiz["questions"])

    if kind == "personality":
        picks = state.get("picks") or ["D"]
        counts: dict[str, int] = {}
        for t in picks:
            counts[t] = counts.get(t, 0) + 1
        best = max(counts, key=lambda k: (counts[k], -picks.index(k)))
        result = quiz["results"].get(best, {})
        title = result.get("title", best)
        body = result.get("body", "")
        subtitle = kit.t(uid, "quiz.result.type", n=len(picks))
    else:
        score = int(state.get("score", 0))
        title = kit.t(uid, "quiz.result.score", score=score, total=total)
        if score == total:
            body = kit.t(uid, "quiz.result.perfect")
        elif score >= total * 0.7:
            body = kit.t(uid, "quiz.result.good")
        elif score >= total * 0.4:
            body = kit.t(uid, "quiz.result.ok")
        else:
            body = kit.t(uid, "quiz.result.low")
        subtitle = kit.t(uid, "quiz.result.subtitle_knowledge")

    text = f"<b>{title}</b>\n\n{body}"
    kb = ui.kb_buttons(kit.lang(uid), [
        (kit.t(uid, "quiz.again"), f"tl|quiz|start|{kind}"),
        (kit.t(uid, "tool.quiz.name"), "tl|core|tool|quiz"),
    ])
    kit.send(chat_id, text, kb)

    try:
        card = _result_card(kit, title, subtitle)
        kit.send_file(chat_id, card, caption=kit.t(uid, "quiz.share_hint"), as_photo=True)
    except Exception:
        pass


# ═══════════════════════════ ảnh kết quả ════════════════════
def _result_card(kit, title: str, subtitle: str) -> str:
    w, h = 1000, 560
    img = render.gradient((w, h), (37, 99, 235), (124, 58, 237))
    draw = ImageDraw.Draw(img)

    # vòng trang trí
    for r in (330, 250):
        draw.ellipse((w - r - 60, -r // 2, w + r - 60, r * 3 // 2), outline=(255, 255, 255))

    draw.text((70, 90), kit.brand_name.upper(), font=render.font(30, bold=True),
              fill=(255, 255, 255, 160))
    draw.text((70, 150), "KẾT QUẢ", font=render.font(26), fill=(226, 232, 240))

    f_title = render.font(56, bold=True)
    lines = render.wrap(draw, title, f_title, w - 160)
    y = 230
    for line in lines[:3]:
        draw.text((70, y), line, font=f_title, fill=(255, 255, 255))
        y += 72

    draw.text((70, y + 10), subtitle, font=render.font(30), fill=(219, 234, 254))

    path = kit.temp_path(".png", "quiz")
    img.convert("RGB").save(path, "PNG", optimize=True)
    return path


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_cb(KEY, "ans", answer)
    kit.add_cb(KEY, "next", next_question)
    kit.add_cb(KEY, "finish", finish)
    kit.add_step("quiz:run", common.hint_buttons)
