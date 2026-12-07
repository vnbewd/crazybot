# -*- coding: utf-8 -*-
"""
tools/qr_tool.py — 🔳 tạo mã QR.

Link/Text · WiFi · Số điện thoại · Danh thiếp (vCard) · Thông tin chuyển khoản

QR tạo offline bằng thư viện qrcode — không gọi dịch vụ ngoài, không lưu nội dung.
"""
from __future__ import annotations

import os

from .. import ui
from ..kit import ToolError
from ..utils import render
from . import common

KEY = "qr"
GROUP = "A"
EMOJI = "🔳"

MAX_LEN = 1200

# (action, key mô tả, ví dụ mẫu)
KINDS = {
    "text": ("qr.kind.text", "qr.hint.text"),
    "wifi": ("qr.kind.wifi", "qr.hint.wifi"),
    "phone": ("qr.kind.phone", "qr.hint.phone"),
    "vcard": ("qr.kind.vcard", "qr.hint.vcard"),
    "bank": ("qr.kind.bank", "qr.hint.bank"),
}


def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [(f"qr.btn.{name}", f"tl|qr|start|{name}") for name in KINDS]
    kit.edit(call, kit.t(uid, "tool.qr.desc"), ui.kb_tool(lang, KEY, actions))


def start(kit, call, payload: str):
    uid = call.from_user.id
    kind = payload if payload in KINDS else "text"
    kit.ask(call, "qr:input", kit.t(uid, KINDS[kind][1]),
            ui.kb_cancel(kit.lang(uid), KEY), data={"kind": kind})


def on_input(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    kind = data.get("kind") or "text"
    raw = (msg.text or "").strip()
    if not raw:
        raise ToolError("qr.err.empty")

    payload_text = _build(kind, raw)
    if len(payload_text) > MAX_LEN:
        raise ToolError("qr.err.too_long", max=MAX_LEN)

    path = _make_qr(kit, payload_text)
    kit.clear_state(chat_id, uid)
    caption = kit.t(uid, "qr.done", kind=kit.t(uid, KINDS[kind][0]))
    kit.send_file(chat_id, path, caption=caption, as_photo=True,
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|qr"))


def _build(kind: str, raw: str) -> str:
    """Chuẩn hoá nội dung người dùng gõ thành payload QR đúng chuẩn."""
    if kind == "text":
        return raw

    if kind == "wifi":  # TênWiFi | mật khẩu | WPA
        parts = [p.strip() for p in raw.replace("\n", "|").split("|")]
        ssid = parts[0] if parts else ""
        password = parts[1] if len(parts) > 1 else ""
        auth = (parts[2] if len(parts) > 2 else "WPA").upper()
        if auth not in ("WPA", "WEP", "NOPASS"):
            auth = "WPA"
        if not ssid:
            raise ToolError("qr.err.wifi")
        pwd = "" if auth == "NOPASS" else password
        return f"WIFI:T:{auth};S:{_esc(ssid)};P:{_esc(pwd)};;"

    if kind == "phone":
        digits = "".join(ch for ch in raw if ch.isdigit() or ch == "+")
        if len(digits) < 6:
            raise ToolError("qr.err.phone")
        return f"tel:{digits}"

    if kind == "vcard":  # Tên | SĐT | Email | Công ty
        parts = [p.strip() for p in raw.replace("\n", "|").split("|")]
        name = parts[0] if parts else ""
        if not name:
            raise ToolError("qr.err.vcard")
        phone = parts[1] if len(parts) > 1 else ""
        email = parts[2] if len(parts) > 2 else ""
        org = parts[3] if len(parts) > 3 else ""
        lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{name}", f"N:{name};;;;"]
        if phone:
            lines.append(f"TEL;TYPE=CELL:{phone}")
        if email:
            lines.append(f"EMAIL:{email}")
        if org:
            lines.append(f"ORG:{org}")
        lines.append("END:VCARD")
        return "\r\n".join(lines)

    if kind == "bank":  # Ngân hàng | Số TK | Chủ TK | Số tiền
        parts = [p.strip() for p in raw.replace("\n", "|").split("|")]
        bank = parts[0] if parts else ""
        number = parts[1] if len(parts) > 1 else ""
        owner = parts[2] if len(parts) > 2 else ""
        amount = parts[3] if len(parts) > 3 else ""
        if not bank or not number:
            raise ToolError("qr.err.bank")
        body = f"Chuyển khoản: {bank} | STK: {number}"
        if owner:
            body += f" | Chủ TK: {owner}"
        if amount:
            body += f" | Số tiền: {amount}"
        return body

    return raw


def _esc(value: str) -> str:
    """Escape ký tự đặc biệt của chuẩn WIFI: theo spec."""
    out = str(value)
    for ch in ("\\", ";", ",", ":", '"'):
        out = out.replace(ch, "\\" + ch)
    return out


def _make_qr(kit, text: str) -> str:
    try:
        import qrcode
        from qrcode.constants import ERROR_CORRECT_M
    except ImportError:
        raise ToolError("err.missing_lib", lib="qrcode")

    qr = qrcode.QRCode(version=None, error_correction=ERROR_CORRECT_M,
                       box_size=12, border=3)
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color=(17, 24, 39), back_color=(255, 255, 255)).convert("RGB")

    # Thêm dải chữ nhỏ dưới mã để in ra biết là QR gì
    label = text[:60].replace("\n", " ")
    width = max(img.width, 520)
    canvas = render.gradient((width, img.height + 64), (255, 255, 255), (243, 244, 246),
                             diagonal=False)
    canvas.paste(img, ((width - img.width) // 2, 0))
    from PIL import ImageDraw
    draw = ImageDraw.Draw(canvas)
    f = render.font(20)
    label = render.ellipsis(draw, label, f, width - 40)
    draw.text((width // 2, img.height + 32), label, font=f, fill=(75, 85, 99), anchor="mm")

    path = kit.temp_path(".png", "qr")
    canvas.save(path, "PNG", optimize=True)
    return path


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_step("qr:input", on_input)
