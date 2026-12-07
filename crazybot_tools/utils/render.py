# -*- coding: utf-8 -*-
"""
utils/render.py — vẽ ảnh bằng Pillow: font tiếng Việt, chữ tự xuống dòng,
nền gradient, khung bo góc, bảng.

Dùng chung cho: vòng quay, hóa đơn, danh thiếp, thẻ kết quả quiz.
"""
from __future__ import annotations

import os
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .. import config
from .fmt import size_human  # noqa: F401  (dùng lại ở các tool)

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def find_font(bold: bool = False) -> str | None:
    for path in (config.FONT_BOLD_CANDIDATES if bold else config.FONT_CANDIDATES):
        if os.path.exists(path):
            return path
    return None


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = find_font(bold)
    key = (path or "default", size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if path:
        try:
            f = ImageFont.truetype(path, size)
        except OSError:
            f = ImageFont.load_default()
    else:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def text_w(draw: ImageDraw.ImageDraw, text: str, f) -> int:
    box = draw.textbbox((0, 0), text, font=f)
    return box[2] - box[0]


def wrap(draw: ImageDraw.ImageDraw, text: str, f, max_w: int) -> list[str]:
    """Xuống dòng theo từ; từ nào dài hơn max_w thì cắt theo ký tự."""
    out: list[str] = []
    for raw_line in str(text).split("\n"):
        if not raw_line:
            out.append("")
            continue
        words, line = raw_line.split(" "), ""
        for word in words:
            probe = (line + " " + word).strip()
            if draw.textlength(probe, font=f) <= max_w:
                line = probe
                continue
            if line:
                out.append(line)
            while draw.textlength(word, font=f) > max_w and len(word) > 1:
                cut = len(word)
                while cut > 1 and draw.textlength(word[:cut], font=f) > max_w:
                    cut -= 1
                out.append(word[:cut])
                word = word[cut:]
            line = word
        out.append(line)
    return out


def ellipsis(draw: ImageDraw.ImageDraw, text: str, f, max_w: int) -> str:
    text = str(text)
    if draw.textlength(text, font=f) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=f) > max_w:
        text = text[:-1]
    return text + "…"


def gradient(size: tuple[int, int], c1: Sequence[int], c2: Sequence[int],
             diagonal: bool = True) -> Image.Image:
    """Nền gradient dọc (hoặc chéo) — rẻ hơn ảnh mẫu, không cần asset."""
    w, h = size
    base = Image.new("RGB", (1, h))
    px = base.load()
    for y in range(h):
        k = y / max(1, h - 1)
        px[0, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * k) for i in range(3))
    img = base.resize((w, h), Image.BILINEAR)
    if diagonal:
        img = img.rotate(-18, resample=Image.BICUBIC, expand=False)
        img = img.resize((w, h), Image.BILINEAR)
    return img.convert("RGB")


def rounded(draw: ImageDraw.ImageDraw, box, radius: int, fill=None, outline=None, width: int = 1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def shadow_card(base: Image.Image, box, radius: int = 24, fill=(255, 255, 255),
                shadow_alpha: int = 60) -> None:
    """Vẽ 1 tấm card có bóng mờ (bóng vẽ trên layer riêng rồi blur)."""
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0, y0, x1, y1 = box
    d.rounded_rectangle((x0 + 6, y0 + 10, x1 + 6, y1 + 10), radius=radius,
                        fill=(0, 0, 0, shadow_alpha))
    base.paste(layer.filter(ImageFilter.GaussianBlur(12)), (0, 0), layer.filter(ImageFilter.GaussianBlur(12)))
    draw = ImageDraw.Draw(base)
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def fit_center(img: Image.Image, size: tuple[int, int], bg=(255, 255, 255)) -> Image.Image:
    """Thu ảnh vào giữa khung, giữ tỉ lệ, nền trắng."""
    canvas = Image.new("RGB", size, bg)
    copy = img.copy()
    copy.thumbnail(size, Image.LANCZOS)
    canvas.paste(copy, ((size[0] - copy.width) // 2, (size[1] - copy.height) // 2))
    return canvas


def draw_table(draw: ImageDraw.ImageDraw, x: int, y: int, widths: Iterable[int],
               rows: Sequence[Sequence[str]], f, header_f, row_h: int = 34,
               header_bg=(243, 244, 246), line=(229, 231, 235), pad: int = 10,
               aligns: Sequence[str] | None = None) -> int:
    """Vẽ bảng đơn giản, trả về y sau khi vẽ xong. aligns: 'l' trái / 'r' phải."""
    widths = list(widths)
    aligns = list(aligns or ["l"] * len(widths))
    total_w = sum(widths)
    cx = x
    draw.rectangle((x, y, x + total_w, y + row_h), fill=header_bg)
    for i, cell in enumerate(rows[0]):
        text = ellipsis(draw, cell, header_f, widths[i] - 2 * pad)
        if aligns[i] == "r":
            draw.text((cx + widths[i] - pad, y + row_h // 2), text, font=header_f,
                      fill=(17, 24, 39), anchor="rm")
        else:
            draw.text((cx + pad, y + row_h // 2), text, font=header_f,
                      fill=(17, 24, 39), anchor="lm")
        cx += widths[i]
    y += row_h
    body_f = f
    for row in rows[1:]:
        cx = x
        for i, cell in enumerate(row):
            text = ellipsis(draw, cell, body_f, widths[i] - 2 * pad)
            if aligns[i] == "r":
                draw.text((cx + widths[i] - pad, y + row_h // 2), text, font=body_f,
                          fill=(55, 65, 81), anchor="rm")
            else:
                draw.text((cx + pad, y + row_h // 2), text, font=body_f,
                          fill=(55, 65, 81), anchor="lm")
            cx += widths[i]
        y += row_h
        draw.line((x, y, x + total_w, y), fill=line, width=1)
    return y
