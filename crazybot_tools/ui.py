# -*- coding: utf-8 -*-
"""
ui.py — toàn bộ bàn phím của bộ tool.

Quy ước callback_data:  tl|<tool>|<action>|<payload>
  tl|core|home|            về menu chính của bộ tool
  tl|core|grp|A            mở nhóm A
  tl|core|tool|pdf         mở 1 tool
  tl|core|langmenu|        chọn ngôn ngữ
  tl|core|setlang|en       đổi ngôn ngữ
  tl|core|cancel|          huỷ phiên đang nhập
"""
from __future__ import annotations

from telebot import types as tg

from . import config, i18n


def B(text: str, data: str) -> tg.InlineKeyboardButton:
    return tg.InlineKeyboardButton(text, callback_data=data)


def M(rows: list[list[tg.InlineKeyboardButton]]) -> tg.InlineKeyboardMarkup:
    return tg.InlineKeyboardMarkup(rows)


def _back(lang: str, cb: str = "tl|core|home|") -> list[tg.InlineKeyboardButton]:
    return [B(i18n.t(lang, "btn.back"), cb)]


# ─────────────────────────── menu ───────────────────────────


def kb_home(lang: str) -> tg.InlineKeyboardMarkup:
    rows = []
    for group in config.GROUP_ORDER:
        rows.append([B(
            f"{config.GROUP_EMOJI[group]} {i18n.t(lang, 'group.%s.name' % group)}",
            f"tl|core|grp|{group}",
        )])
    rows.append([B(i18n.t(lang, "btn.lang_short"), "tl|core|langmenu|")])
    return M(rows)


def kb_group(lang: str, group: str, tools: list) -> tg.InlineKeyboardMarkup:
    rows = [[B(f"{t.emoji} {i18n.t(lang, t.name_key)}", f"tl|core|tool|{t.key}")] for t in tools]
    rows.append(_back(lang))
    return M(rows)


def kb_lang(lang: str) -> tg.InlineKeyboardMarkup:
    rows = []
    for code in config.LANGS:
        mark = "✅ " if code == lang else ""
        rows.append([B(mark + config.LANG_LABEL[code], f"tl|core|setlang|{code}")])
    rows.append(_back(lang))
    return M(rows)


def kb_tool(lang: str, tool_key: str, actions: list[tuple[str, str]]) -> tg.InlineKeyboardMarkup:
    """
    actions: [(i18n_key, callback_data), ...] — 2 nút 1 hàng nếu nhãn ngắn.
    """
    rows: list[list[tg.InlineKeyboardButton]] = []
    row: list[tg.InlineKeyboardButton] = []
    for key, cb in actions:
        row.append(B(i18n.t(lang, key), cb))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append(_back(lang, f"tl|core|grp|{_group_of(tool_key)}"))
    return M(rows)


def _group_of(tool_key: str) -> str:
    from .tools import GROUPS
    return GROUPS.get(tool_key, "A")


def kb_buttons(lang: str, pairs: list[tuple[str, str]], back_cb: str | None = None,
               per_row: int = 2) -> tg.InlineKeyboardMarkup:
    """Bàn phím chung: pairs = [(nhãn đã dịch, callback_data)]."""
    rows: list[list[tg.InlineKeyboardButton]] = []
    row: list[tg.InlineKeyboardButton] = []
    for label, cb in pairs:
        row.append(B(label, cb))
        if len(row) >= per_row:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    if back_cb is not None:
        rows.append(_back(lang, back_cb))
    return M(rows)


def kb_cancel(lang: str, tool_key: str, extra: list[tuple[str, str]] | None = None) -> tg.InlineKeyboardMarkup:
    rows = []
    if extra:
        rows.append([B(label, cb) for label, cb in extra])
    rows.append([B(i18n.t(lang, "btn.cancel"), "tl|core|cancel|"),
                 B(i18n.t(lang, "btn.back"), f"tl|core|tool|{tool_key}")])
    return M(rows)
