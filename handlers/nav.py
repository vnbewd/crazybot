# -*- coding: utf-8 -*-
"""
nav.py — hàng nút cố định dưới ô nhập: ☰ MENU · 🎮 GAMES · 🛠 TOOLS.

Người dùng bấm nút nào thì đi thẳng vào màn đó (không cần mở bảng chính trước).
Bấm lúc đang nhập dở (góp ý, tìm game, tool đang chờ file...) thì huỷ phiên đó.
"""
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ApplicationHandlerStop, ContextTypes

import db
from handlers import games
from handlers.daily import main_text
from keyboards import NAV_GAMES, NAV_MENU, NAV_TEXTS, NAV_TOOLS, kb_main

log = logging.getLogger(__name__)


def _clean(text: str) -> str:
    return " ".join((text or "").split()).upper()


def is_nav(text: str) -> bool:
    return _clean(text) in NAV_TEXTS


def _clear_pending(ctx, chat_id: int, user_id: int) -> None:
    """Huỷ mọi phiên đang chờ nhập của bot chính và của bộ công cụ."""
    try:
        db.clear_state(user_id)
    except Exception:
        log.exception("nav: clear_state")
    kit = ctx.application.bot_data.get("ct_kit")
    if kit is not None:
        try:
            kit.store.clear_state(chat_id, user_id)
        except Exception:
            pass


async def on_nav(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Chạm nút trong hàng ☰ MENU · 🎮 GAMES · 🛠 TOOLS."""
    msg = update.effective_message
    if not msg or not msg.text or not is_nav(msg.text):
        return                      # không phải nút của mình → để handler sau xử lý

    u = update.effective_user
    db.ensure_user(u)
    _clear_pending(ctx, update.effective_chat.id, u.id)
    label = _clean(msg.text)

    try:
        if label == NAV_GAMES:
            await games.cmd_games(update, ctx)
        elif label == NAV_TOOLS:
            adapter = ctx.application.bot_data.get("ct_adapter")
            if adapter is not None:
                await adapter._cmd_tools(update, ctx)
            else:
                await msg.reply_text("/tools")
        else:                        # NAV_MENU
            lang = db.get_lang(u.id)
            claimed = not db.can_claim_today(u.id)
            await msg.reply_text(main_text(u.id, lang),
                                 reply_markup=kb_main(lang, claimed),
                                 parse_mode=ParseMode.MARKDOWN)
    except Exception:
        log.exception("nav: %s", label)

    raise ApplicationHandlerStop      # đã xử lý xong, không cho chạy tiếp
