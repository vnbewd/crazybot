# -*- coding: utf-8 -*-
"""
tools/__init__.py — danh sách 11 tool + hàm setup() duy nhất.

Muốn bỏ 1 tool: comment dòng đó trong MODULES. Menu tự mất theo.
"""
from __future__ import annotations

from ..kit import Kit, Tool
from . import (
    beauty_tool,
    biz_tool,
    calc_tool,
    caption_tool,
    card_tool,
    date_tool,
    image_tool,
    music_tool,
    pdf_tool,
    qr_tool,
    quiz_tool,
    text_tool,
    video_tool,
    wheel_tool,
)

MODULES = [
    pdf_tool,
    image_tool,
    qr_tool,
    text_tool,
    calc_tool,
    date_tool,
    wheel_tool,
    caption_tool,
    quiz_tool,
    biz_tool,
    card_tool,
    beauty_tool,
    music_tool,
    video_tool,
]

GROUPS = {m.KEY: m.GROUP for m in MODULES}


def setup(kit: Kit) -> Kit:
    for module in MODULES:
        kit.add_tool(Tool(
            key=module.KEY,
            group=module.GROUP,
            emoji=module.EMOJI,
            name_key=f"tool.{module.KEY}.name",
            desc_key=f"tool.{module.KEY}.desc",
            menu=module.menu,
        ))
        module.setup(kit)
    return kit
