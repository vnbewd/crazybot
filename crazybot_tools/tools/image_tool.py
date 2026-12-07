# -*- coding: utf-8 -*-
"""
tools/image_tool.py — 🖼 bộ xử lý ảnh.

Nén · Đổi định dạng · Resize · Cắt tỉ lệ · Ảnh hồ sơ (3×4 / 4×6)

Tất cả chạy offline bằng Pillow, không gửi ảnh của người dùng đi đâu cả.
"""
from __future__ import annotations

import os

from PIL import Image, ImageOps

from .. import ui
from ..kit import ToolError
from ..utils import render
from . import common

KEY = "img"
GROUP = "A"
EMOJI = "🖼"

# Tỉ lệ cắt: (nhãn key, rộng, cao)
RATIOS = [
    ("img.ratio.1_1", 1, 1),
    ("img.ratio.3_4", 3, 4),
    ("img.ratio.4_3", 4, 3),
    ("img.ratio.9_16", 9, 16),
    ("img.ratio.16_9", 16, 9),
]

# Ảnh hồ sơ: (nhãn key, cm rộng, cm cao)
PHOTO_SIZES = [
    ("img.photo.3x4", 3, 4),
    ("img.photo.4x6", 4, 6),
]

MAX_SIDE = 8000          # chặn ảnh quá lớn làm treo máy
PHOTO_DPI = 300


def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [
        ("img.btn.compress", "tl|img|compress|"),
        ("img.btn.convert", "tl|img|convert|"),
        ("img.btn.resize", "tl|img|resize|"),
        ("img.btn.crop", "tl|img|crop|"),
        ("img.btn.photo", "tl|img|photo|"),
    ]
    kit.edit(call, kit.t(uid, "tool.img.desc"), ui.kb_tool(lang, KEY, actions))


# ═══════════════════════════ nhận ảnh ═══════════════════════
def start(kit, call, action: str):
    uid = call.from_user.id
    kit.ask(call, "img:file", kit.t(uid, "img.ask"),
            ui.kb_cancel(kit.lang(uid), KEY), data={"action": action})


def on_file(kit, msg, data):
    path = common.download_image(kit, msg)
    uid, chat_id = msg.from_user.id, msg.chat.id
    lang = kit.lang(uid)
    action = data.get("action") or "compress"

    try:
        with Image.open(path) as probe:
            w, h = probe.size
            if max(w, h) > MAX_SIDE:
                raise ToolError("img.err.too_large", side=MAX_SIDE)
    except ToolError:
        kit.safe_remove(path)
        raise
    except Exception:
        kit.safe_remove(path)
        raise ToolError("err.need_image")

    kit.set_state(msg, "img:opt", {"path": path, "action": action})
    info = kit.t(uid, "img.got", w=w, h=h, size=render.size_human(os.path.getsize(path)))
    kb = _option_kb(kit, lang, action)
    kit.send(chat_id, info, kb)


def _option_kb(kit, lang: str, action: str):
    pairs: list[tuple[str, str]] = []
    if action == "compress":
        for q, key in ((80, "img.q.high"), (65, "img.q.med"), (45, "img.q.low")):
            pairs.append((kit.t(lang, key), f"tl|img|do_compress|{q}"))
    elif action == "convert":
        pairs = [("JPG", "tl|img|do_convert|jpg"), ("PNG", "tl|img|do_convert|png"),
                 ("WEBP", "tl|img|do_convert|webp")]
    elif action == "resize":
        for side in (720, 1280, 1920, 2560):
            pairs.append((f"{side}px", f"tl|img|do_resize|{side}"))
    elif action == "crop":
        for key, rw, rh in RATIOS:
            pairs.append((kit.t(lang, key), f"tl|img|do_crop|{rw}x{rh}"))
    elif action == "photo":
        for key, cw, ch in PHOTO_SIZES:
            pairs.append((kit.t(lang, key), f"tl|img|do_photo|{cw}x{ch}"))
    return ui.kb_buttons(lang, pairs, back_cb="tl|core|tool|img", per_row=2)


# ═══════════════════════════ xử lý ══════════════════════════
def _take(kit, call):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st:
        raise ToolError("err.state_expired")
    path = st[1].get("path")
    if not path or not os.path.exists(path):
        raise ToolError("err.state_expired")
    return chat_id, uid, path


def do_compress(kit, call, payload: str):
    chat_id, uid, path = _take(kit, call)
    try:
        quality = max(20, min(95, int(payload or "65")))
    except ValueError:
        quality = 65

    before = os.path.getsize(path)
    out = kit.temp_path(".jpg", "compressed")
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
    kit.safe_remove(path)
    after = os.path.getsize(out)
    if after >= before:
        # Nén không lợi (ảnh vốn đã nhỏ) → vẫn trả ảnh nhưng nói thật
        caption = kit.t(uid, "img.compress.same", size=render.size_human(before))
    else:
        caption = kit.t(uid, "img.compress.done",
                        before=render.size_human(before), after=render.size_human(after),
                        pct=round(100 - after * 100 / before))
    kit.clear_state(chat_id, uid)
    kit.send_file(chat_id, out, caption=caption, as_photo=False,
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|img"))


def do_convert(kit, call, payload: str):
    chat_id, uid, path = _take(kit, call)
    fmt = (payload or "jpg").lower()
    ext = {"jpg": ".jpg", "jpeg": ".jpg", "png": ".png", "webp": ".webp"}.get(fmt, ".jpg")
    out = kit.temp_path(ext, "convert")
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img)
        if ext == ".jpg":
            img = img.convert("RGB")
            img.save(out, "JPEG", quality=92, optimize=True)
        elif ext == ".png":
            img.save(out, "PNG", optimize=True)
        else:
            img.save(out, "WEBP", quality=90, method=6)
    kit.safe_remove(path)
    kit.clear_state(chat_id, uid)
    kit.send_file(chat_id, out, caption=kit.t(uid, "img.convert.done", fmt=ext[1:].upper()),
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|img"))


def do_resize(kit, call, payload: str):
    chat_id, uid, path = _take(kit, call)
    try:
        side = int(payload or "1280")
    except ValueError:
        side = 1280
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        before = img.size
        copy = img.copy()
        copy.thumbnail((side, side), Image.LANCZOS)
        out = kit.temp_path(".jpg", "resized")
        copy.save(out, "JPEG", quality=90, optimize=True)
    kit.safe_remove(path)
    kit.clear_state(chat_id, uid)
    kit.send_file(chat_id, out,
                  caption=kit.t(uid, "img.resize.done", w=copy.width, h=copy.height,
                                ow=before[0], oh=before[1]),
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|img"))


def do_crop(kit, call, payload: str):
    chat_id, uid, path = _take(kit, call)
    try:
        rw, rh = (int(x) for x in (payload or "1x1").split("x"))
    except ValueError:
        rw, rh = 1, 1
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        out_path = kit.temp_path(".jpg", "cropped")
        cropped = ImageOps.fit(img, _fit_box(img.size, rw, rh), method=Image.LANCZOS,
                               centering=(0.5, 0.5))
        cropped.save(out_path, "JPEG", quality=92, optimize=True)
    kit.safe_remove(path)
    kit.clear_state(chat_id, uid)
    kit.send_file(chat_id, out_path,
                  caption=kit.t(uid, "img.crop.done", w=cropped.width, h=cropped.height),
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|img"))


def _fit_box(size: tuple[int, int], rw: int, rh: int) -> tuple[int, int]:
    """Khung cắt lớn nhất có tỉ lệ rw:rh nằm trong ảnh gốc."""
    w, h = size
    if w / h > rw / rh:
        return (int(h * rw / rh), h)
    return (w, int(w * rh / rw))


def do_photo(kit, call, payload: str):
    """Ảnh hồ sơ: 3×4 cm / 4×6 cm ở 300dpi, nền trắng, cắt giữa."""
    chat_id, uid, path = _take(kit, call)
    try:
        cw, ch = (int(x) for x in (payload or "3x4").split("x"))
    except ValueError:
        cw, ch = 3, 4
    target = (round(cw / 2.54 * PHOTO_DPI), round(ch / 2.54 * PHOTO_DPI))
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        out_path = kit.temp_path(".jpg", "photo")
        render.fit_center(img, target).save(out_path, "JPEG", quality=95, dpi=(PHOTO_DPI, PHOTO_DPI))
    kit.safe_remove(path)
    kit.clear_state(chat_id, uid)
    kit.send_file(chat_id, out_path,
                  caption=kit.t(uid, "img.photo.done", w=target[0], h=target[1],
                                cm=f"{cw}×{ch}"),
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|img"))


# ═══════════════════════════ đăng ký ════════════════════════
def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "compress", lambda k, c, p: start(k, c, "compress"))
    kit.add_cb(KEY, "convert", lambda k, c, p: start(k, c, "convert"))
    kit.add_cb(KEY, "resize", lambda k, c, p: start(k, c, "resize"))
    kit.add_cb(KEY, "crop", lambda k, c, p: start(k, c, "crop"))
    kit.add_cb(KEY, "photo", lambda k, c, p: start(k, c, "photo"))
    kit.add_cb(KEY, "do_compress", do_compress)
    kit.add_cb(KEY, "do_convert", do_convert)
    kit.add_cb(KEY, "do_resize", do_resize)
    kit.add_cb(KEY, "do_crop", do_crop)
    kit.add_cb(KEY, "do_photo", do_photo)
    kit.add_step("img:file", on_file)
