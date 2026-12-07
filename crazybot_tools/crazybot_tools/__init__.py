# -*- coding: utf-8 -*-
"""
crazytop_tools — 11 công cụ chạy ngay trong Telegram, ráp vào CrazyTop bằng 3 dòng.

    from crazytop_tools import install
    install(bot)          # xong

Muốn truyền AI cho phần viết caption:
    install(bot, llm=my_llm)   # my_llm(prompt, system="") -> str

Chạy tự kiểm tra (không cần token):
    python -m crazytop_tools.selftest
"""
from __future__ import annotations

from . import config, i18n
from .kit import Kit, Tool, ToolError
from .tools import MODULES
from .tools import setup as register_tools

__version__ = "1.0.0"
__all__ = ["Kit", "Tool", "ToolError", "install", "create_kit", "config", "i18n", "MODULES"]


def create_kit(bot, **kwargs) -> Kit:
    """Tạo Kit + gắn đủ 11 tool (chưa đăng ký handler với bot)."""
    kit = Kit(bot, **kwargs)
    register_tools(kit)
    kit.cleanup_dir()
    return kit


def install(bot, claim_menu: bool = True, **kwargs) -> Kit:
    """Tạo Kit, gắn 11 tool và đăng ký handler. Gọi đúng 1 lần."""
    return create_kit(bot, **kwargs).install(claim_menu=claim_menu)
