# -*- coding: utf-8 -*-
"""
tools/card_tool.py — 🪪 danh thiếp điện tử.

Nhập 1 dòng: Tên | Chức vụ | Công ty | SĐT | Email
Nhận về: 1 ảnh danh thiếp + 1 file .vcf (bấm vào là lưu thẳng vào danh bạ).

QR trên thiếp chứa đúng nội dung vCard — quét bằng camera là ra danh bạ,
không cần cài app riêng.
"""
from __future__ import annotations

import os
from html import escape

from PIL import Image, ImageDraw

from .. import ui
from ..kit import ToolError
from ..utils import render
from . import common

KEY = "card"
GROUP = "D"
EMOJI = "🪪"

W, H = 1200, 700


def menu(kit, call):
    uid = call.from_user.id
    kit.edit(call, kit.t(uid, "tool.card.desc"),
             ui.kb_tool(kit.lang(uid), KEY, [("card.btn.make", "tl|card|start|")]))


def start(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "card:input", kit.t(uid, "card.hint"),
            ui.kb_cancel(kit.lang(uid), KEY), data={})


def on_input(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    parts = [p.strip() for p in (msg.text or "").replace("\n", "|").split("|")]
    name = parts[0] if parts else ""
    if not name:
        raise ToolError("card.err.name")
    position = parts[1] if len(parts) > 1 else ""
    company = parts[2] if len(parts) > 2 else ""
    phone = parts[3] if len(parts) > 3 else ""
    email = parts[4] if len(parts) > 4 else ""

    vcard = _vcard(name, position, company, phone, email)

    image_path = _render_card(kit, name, position, company, phone, email, vcard,
                              kit.lang(uid))
    vcf_path = kit.temp_path(".vcf", "contact")
    with open(vcf_path, "w", encoding="utf-8") as fh:
        fh.write(vcard)

    kit.clear_state(chat_id, uid)
    kb = ui.kb_buttons(kit.lang(uid), [
        (kit.t(uid, "card.btn.make"), "tl|card|start|"),
    ], back_cb="tl|core|tool|card")

    kit.send_file(chat_id, image_path, caption=kit.t(uid, "card.done", name=escape(name)),
                  as_photo=True, kb=kb)
    kit.send_file(chat_id, vcf_path, caption=kit.t(uid, "card.vcf"))


def _vcard(name: str, position: str, company: str, phone: str, email: str) -> str:
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{name}", f"N:{name};;;;"]
    if company:
        lines.append(f"ORG:{company}")
    if position:
        lines.append(f"TITLE:{position}")
    if phone:
        lines.append(f"TEL;TYPE=CELL:{phone}")
    if email:
        lines.append(f"EMAIL;TYPE=WORK:{email}")
    lines.append("END:VCARD")
    return "\r\n".join(lines)


def _render_card(kit, name: str, position: str, company: str, phone: str,
                 email: str, vcard: str, lang: str = "vi") -> str:
    img = render.gradient((W, H), (15, 23, 42), (30, 64, 175))
    draw = ImageDraw.Draw(img)

    # vệt sáng chéo cho đỡ phẳng
    for i in range(40):
        draw.line((W - 520 + i * 16, 0, W - 320 + i * 16, H), fill=(37, 99, 235), width=8)

    # vạch màu thương hiệu
    draw.rectangle((0, 0, 12, H), fill=(250, 204, 21))

    # tên + chức vụ
    f_name = render.font(58, bold=True)
    draw.text((72, 120), render.ellipsis(draw, name, f_name, W - 520), font=f_name,
              fill=(255, 255, 255))

    y = 200
    if position:
        draw.text((72, y), render.ellipsis(draw, position, render.font(30), W - 540),
                  font=render.font(30), fill=(191, 219, 254))
        y += 52
    if company:
        draw.text((72, y), render.ellipsis(draw, company, render.font(28, bold=True), W - 540),
                  font=render.font(28, bold=True), fill=(250, 204, 21))
        y += 52

    draw.line((72, y + 16, 620, y + 16), fill=(71, 85, 105), width=2)
    y += 54

    for icon, value in (("☎", phone), ("✉", email)):
        if value:
            draw.text((72, y), icon, font=render.font(28), fill=(148, 163, 184))
            draw.text((120, y), render.ellipsis(draw, value, render.font(28), 500),
                      font=render.font(28), fill=(226, 232, 240))
            y += 50

    draw.text((72, H - 70), kit.brand_name.upper(),
              font=render.font(22, bold=True), fill=(100, 116, 139))

    # khối QR bên phải
    qr_box = (W - 380, 120, W - 80, H - 120)
    render.shadow_card(img, qr_box, radius=24, fill=(255, 255, 255))
    qr_img = _qr_image(vcard, 240)
    img.paste(qr_img, (qr_box[0] + 30, qr_box[1] + 30))
    draw = ImageDraw.Draw(img)
    draw.text(((qr_box[0] + qr_box[2]) // 2, qr_box[3] - 46),
              kit.t(lang, "card.scan"), font=render.font(20, bold=True),
              fill=(55, 65, 81), anchor="mm")

    path = kit.temp_path(".png", "card")
    img.save(path, "PNG", optimize=True)
    return path


def _qr_image(text: str, size: int) -> Image.Image:
    try:
        import qrcode
    except ImportError:
        raise ToolError("err.missing_lib", lib="qrcode")
    qr = qrcode.QRCode(box_size=8, border=1)
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color=(17, 24, 39), back_color=(255, 255, 255)).convert("RGB")
    return img.resize((size, size), Image.NEAREST)


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_step("card:input", on_input)
