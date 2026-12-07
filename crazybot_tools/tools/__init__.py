# -*- coding: utf-8 -*-
"""
tools/__init__.py — danh sách tool + hàm setup() duy nhất.

Nạp từng tool riêng lẻ: một tool thiếu thư viện phụ (Pillow, numpy, yt-dlp...)
thì chỉ tool đó biến mất khỏi menu, bot vẫn chạy, các tool khác vẫn dùng được.
Trước đây nạp cả gói một lần nên chỉ cần một thư viện thiếu là hỏng cả bộ.
"""
from __future__ import annotations

import importlib
import logging

from ..kit import Kit, Tool

log = logging.getLogger(__name__)

MODULE_NAMES = (
    "pdf_tool",
    "image_tool",
    "qr_tool",
    "text_tool",
    "calc_tool",
    "date_tool",
    "wheel_tool",
    "caption_tool",
    "quiz_tool",
    "biz_tool",
    "card_tool",
    "beauty_tool",
    "music_tool",
    "video_tool",
)

MODULES = []
MISSING: dict[str, str] = {}

for _name in MODULE_NAMES:
    try:
        _mod = importlib.import_module(f"{__name__}.{_name}")
    except Exception as _err:            # thiếu thư viện phụ → bỏ tool đó, không chết cả bộ
        MISSING[_name] = f"{type(_err).__name__}: {_err}"
        log.warning("Bỏ tool %s vì không nạp được (%s)", _name, MISSING[_name])
        continue
    globals()[_name] = _mod
    MODULES.append(_mod)

GROUPS = {m.KEY: m.GROUP for m in MODULES}


def setup(kit: Kit) -> Kit:
    for module in MODULES:
        try:
            kit.add_tool(Tool(
                key=module.KEY,
                group=module.GROUP,
                emoji=module.EMOJI,
                name_key=f"tool.{module.KEY}.name",
                desc_key=f"tool.{module.KEY}.desc",
                menu=module.menu,
            ))
            module.setup(kit)
        except Exception:
            log.exception("Tool %s không gắn được", getattr(module, "KEY", "?"))
            kit.tools.pop(getattr(module, "KEY", ""), None)
    return kit
