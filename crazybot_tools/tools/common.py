# -*- coding: utf-8 -*-
"""
tools/common.py — vài hàm dùng chung cho các tool (tải file, gửi kết quả, báo lỗi).

Mục đích: mỗi tool không phải lặp lại 20 dòng kiểm tra loại file.
"""
from __future__ import annotations

import os

from ..kit import ToolError


def t(kit, msg, key: str, **kw) -> str:
    return kit.t(msg.from_user.id, key, **kw)


def download_pdf(kit, msg) -> str:
    """Tải 1 file PDF người dùng gửi. Sai loại file → ToolError."""
    if not msg.document:
        raise ToolError("err.need_pdf")
    name = (msg.document.file_name or "").lower()
    if not name.endswith(".pdf") and (msg.document.mime_type or "") != "application/pdf":
        raise ToolError("err.need_pdf")
    path, _ = kit.download(msg)
    with open(path, "rb") as fh:
        if fh.read(5) != b"%PDF-":
            kit.safe_remove(path)
            raise ToolError("err.need_pdf")
    return path


def download_image(kit, msg) -> str:
    """Tải 1 ảnh (gửi dạng photo hoặc document ảnh)."""
    if msg.photo:
        path, _ = kit.download(msg)
        return path
    if msg.document:
        name = (msg.document.file_name or "").lower()
        if name.endswith((".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff")):
            path, _ = kit.download(msg)
            return path
    raise ToolError("err.need_image")


def send_text(kit, msg, text: str, kb=None) -> None:
    kit.send(msg.chat.id, text, kb)


def send_file(kit, msg, path: str, caption: str = "", as_photo: bool = False) -> None:
    kit.send_file(msg.chat.id, path, caption=caption or None, as_photo=as_photo)


def sniff_kind(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"):
        return "image"
    if ext == ".pdf":
        return "pdf"
    return "other"


def hint_buttons(kit, msg, data=None) -> None:
    """Người dùng gõ chữ khi đang chờ bấm nút — nhắc nhẹ, không làm gì."""
    kit.send(msg.chat.id, kit.t(msg.from_user.id, "state.use_buttons"))
