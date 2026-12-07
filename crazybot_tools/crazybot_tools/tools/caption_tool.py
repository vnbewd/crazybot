# -*- coding: utf-8 -*-
"""
tools/caption_tool.py — ✍️ viết caption / nội dung mạng xã hội.

5 loại: Facebook · TikTok · Chúc sinh nhật · Bán hàng · Tiêu đề

Hai chế độ:
  • Có AI (truyền llm vào Kit)  → viết theo chủ đề người dùng nhập.
  • Không có AI                 → dùng bộ khung template soạn sẵn, vẫn ra 3 bản
                                  khác nhau, không cần mạng, không tốn phí.
"""
from __future__ import annotations

import random
import re
from html import escape

from .. import ui
from ..kit import ToolError

KEY = "cap"
GROUP = "C"
EMOJI = "✍️"

TYPES = ("facebook", "tiktok", "birthday", "sales", "headline")

# Bộ khung dự phòng (khi không có AI). {topic} sẽ được thay bằng nội dung người dùng gõ.
TEMPLATES: dict[str, list[str]] = {
    "facebook": [
        "✨ {topic}\n\nMình vừa thử và thấy đáng chia sẻ thật.\n"
        "Bạn nào đang quan tâm thì lưu lại, comment mình gửi thêm nhé 👇",
        "Hôm nay mình muốn kể về {topic}.\n\n"
        "Điều làm mình bất ngờ nhất: càng tìm hiểu càng thấy nó đơn giản hơn mình nghĩ.\n"
        "Ai từng trải qua chuyện này chưa? Kể mình nghe với 💬",
        "3 điều mình học được về {topic}:\n\n1️⃣ Bắt đầu nhỏ, đừng chờ hoàn hảo\n"
        "2️⃣ Làm đều mỗi ngày quan trọng hơn làm thật nhiều một lúc\n"
        "3️⃣ Có người cùng làm thì đi xa hơn\n\nBạn thấy điều nào đúng nhất? 👇",
        "Chuyện là: {topic}.\n\nMình đã do dự rất lâu, cuối cùng vẫn làm thử.\n"
        "Kết quả không hoàn hảo nhưng mình không hối hận.\n"
        "Ai đang chần chừ giống mình hôm trước thì đọc hết bài này nhé 🌱",
        "Góc nhỏ cuối ngày 🌙\n\n{topic}\n\n"
        "Không cần hay hơn ai, chỉ cần hơn chính mình hôm qua.\n"
        "Chúc bạn một tối bình yên. Ai thấy đúng thì thả ❤️",
    ],
    "tiktok": [
        "HOOK (0-3s): “Bạn có biết {topic} không?”\n\n"
        "THÂN (3-20s):\n• Nêu 1 vấn đề ai cũng gặp\n• Đưa 2 mẹo xử lý nhanh\n• Quay cận thao tác\n\n"
        "CTA (20-30s): “Lưu lại để dùng khi cần, follow để xem phần 2.”",
        "Mở đầu: “Đừng làm {topic} theo cách này…”\n\n"
        "Nội dung:\n1. Sai lầm phổ biến\n2. Cách làm đúng trong 30 giây\n3. Kết quả trước/sau\n\n"
        "Caption: {topic} — lưu ngay kẻo quên 🔖\nHashtag: #meohay #crazytop #xuhuong",
        "POV: bạn cần {topic} nhưng không biết bắt đầu từ đâu 😩\n\n"
        "Video 3 nhịp:\n• Nhịp 1: nỗi đau (quay mặt thật)\n• Nhịp 2: bấm nút / thao tác thật nhanh\n"
        "• Nhịp 3: kết quả + biểu cảm\n\nCTA: “Thử ngay, nhớ tag tôi khi thành công.”",
    ],
    "birthday": [
        "🎂 Chúc mừng sinh nhật {topic}!\n\nChúc bạn tuổi mới nhiều sức khỏe, "
        "công việc thuận lợi và luôn giữ được nụ cười như hôm nay.\n"
        "Cảm ơn vì đã là một phần trong năm vừa qua của mình ❤️",
        "Happy birthday {topic} 🎉\n\nMong rằng năm nay bạn gặp nhiều điều tử tế, "
        "làm được những việc mình thích và bớt phải lo những chuyện không đáng.\n"
        "Nhớ giữ sức khỏe nhé!",
        "Gửi {topic} nhân ngày đặc biệt này 🎁\n\n"
        "Không cần điều gì quá lớn lao, chỉ mong bạn mỗi ngày đều thấy nhẹ nhàng hơn hôm qua.\n"
        "Chúc bạn sinh nhật vui vẻ, ấm áp và đủ đầy.",
    ],
    "sales": [
        "🔥 {topic}\n\n• Chất lượng đã kiểm tra\n• Giá hợp lý, không phí ẩn\n"
        "• Hỗ trợ đổi trả rõ ràng\n\nInbox mình để nhận báo giá hôm nay nhé 📩",
        "Bạn đang tìm {topic}?\n\nMình đang có sẵn, số lượng không nhiều.\n"
        "Ai cần thì nhắn ngay, mình giữ hàng trong 24h ⏰",
        "Đừng mua {topic} trước khi đọc 3 điều này:\n\n"
        "1️⃣ Kiểm tra kỹ mô tả và bảo hành\n2️⃣ Hỏi rõ phí vận chuyển\n"
        "3️⃣ Chọn nơi có phản hồi nhanh\n\nMình đáp ứng đủ cả 3 — nhắn để xem bảng giá 👇",
    ],
    "headline": [
        "{topic} — giải pháp cho người bận rộn",
        "5 điều bạn chưa biết về {topic}",
        "{topic}: làm đúng cách, tiết kiệm một nửa thời gian",
        "Đừng để {topic} làm bạn mất thêm một ngày",
        "Bí quyết {topic} mà 90% người bỏ qua",
    ],
}

PROMPTS = {
    "facebook": "Viết 3 caption Facebook tiếng Việt cho chủ đề: {topic}. "
                "Mỗi caption 4-7 dòng, giọng gần gũi, có 1-3 emoji, kết bằng câu hỏi mời bình luận. "
                "Không bịa số liệu, không hứa hẹn quá đà.",
    "tiktok": "Viết 3 kịch bản TikTok 30 giây tiếng Việt cho chủ đề: {topic}. "
              "Mỗi kịch bản ghi rõ HOOK (0-3s), THÂN (3-20s), CTA (20-30s) và 5 hashtag.",
    "birthday": "Viết 3 lời chúc sinh nhật tiếng Việt cho: {topic}. "
                "Ấm áp, tự nhiên, không sáo rỗng, mỗi lời 3-5 câu.",
    "sales": "Viết 3 mẫu caption bán hàng tiếng Việt cho sản phẩm: {topic}. "
             "Nêu 3 lợi ích cụ thể, có CTA rõ ràng, có 2-3 emoji. Không bịa con số, không cam kết y tế.",
    "headline": "Viết 8 tiêu đề (headline) tiếng Việt cho: {topic}. "
                "Ngắn dưới 12 từ, gây tò mò nhưng không giật tít sai sự thật.",
}


def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [(f"cap.btn.{name}", f"tl|cap|start|{name}") for name in TYPES]
    kit.edit(call, kit.t(uid, "tool.cap.desc"), ui.kb_tool(lang, KEY, actions))


def start(kit, call, payload: str):
    uid = call.from_user.id
    kind = payload if payload in TYPES else "facebook"
    kit.ask(call, "cap:topic", kit.t(uid, f"cap.hint.{kind}"),
            ui.kb_cancel(kit.lang(uid), KEY), data={"kind": kind})


def on_topic(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    kind = data.get("kind") or "facebook"
    topic = (msg.text or "").strip()
    if len(topic) < 2:
        raise ToolError("cap.err.topic")
    if len(topic) > 300:
        topic = topic[:300]

    kit.clear_state(chat_id, uid)
    kb = ui.kb_buttons(kit.lang(uid), [
        (kit.t(uid, "cap.again"), f"tl|cap|start|{kind}"),
        (kit.t(uid, "tool.cap.name"), "tl|core|tool|cap"),
    ], back_cb="tl|core|tool|cap")

    # 1) thử AI
    result = None
    if kit.llm:
        prompt = PROMPTS[kind].format(topic=topic)
        raw = kit.ask_llm(prompt, system="Bạn là copywriter người Việt, viết tự nhiên, "
                                        "không sáo rỗng, không bịa số liệu.")
        if raw:
            result = _clean(raw, kind)

    # 2) không có AI → template
    if not result:
        picks = random.SystemRandom().sample(TEMPLATES[kind], k=min(3, len(TEMPLATES[kind])))
        result = [p.replace("{topic}", topic) for p in picks]
        note = kit.t(uid, "cap.template_note")
    else:
        note = ""

    header = kit.t(uid, f"cap.result.{kind}", topic=escape(topic))
    body = "\n\n".join(f"{i}. {item}" for i, item in enumerate(result, start=1))
    text = f"{header}\n\n{body}"
    if note:
        text += f"\n\n<i>{note}</i>"
    kit.send(chat_id, text, kb)


def _clean(raw: str, kind: str) -> list[str]:
    """Tách kết quả AI thành từng bản, bỏ tiêu đề rác."""
    text = raw.strip()
    chunks = re.split(r"\n\s*(?:---+|===+)\s*\n", text)
    if len(chunks) < 2:
        chunks = re.split(r"\n\s*(?=\d+[.)]\s)", text)
    items = []
    for chunk in chunks:
        item = chunk.strip()
        item = re.sub(r"^\d+[.)]\s*", "", item).strip()
        if len(item) > 15:
            items.append(item)
    if not items:
        items = [text]
    return items[:5]


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_step("cap:topic", on_topic)
