# -*- coding: utf-8 -*-
"""
fallback.py — lưới an toàn cuối cùng:
  · tin nhắn văn bản không khớp gì  → gợi ý mở menu (không để bot im lặng)
  · nút bấm cũ / không còn tồn tại → toast nhẹ, không quay mãi
  · lỗi bất ngờ                    → log lại + báo người dùng thân thiện
"""
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.ext import ContextTypes

import db
from i18n import t

log = logging.getLogger(__name__)


async def on_unknown_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Nhắn chữ mà bot không hiểu → chỉ nhắc trong chat riêng, nhóm thì im."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not msg.text:
        return
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    lang = db.get_lang(user.id)
    await msg.reply_text(
        t(lang, "fallback.hint"),
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(t(lang, "fallback.open_menu"), callback_data="m:main")
        ]]),
        parse_mode=ParseMode.MARKDOWN)


async def on_unknown_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Nút cũ (sau khi bot cập nhật) → báo nhẹ rồi mở lại menu."""
    q = update.callback_query
    if not q:
        return
    lang = db.get_lang(q.from_user.id)
    await q.answer(t(lang, "toast.stale_button"), show_alert=False)


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    """Không để người dùng nhìn màn hình đứng: log đầy đủ, báo một câu ngắn."""
    log.exception("Lỗi không lường trước", exc_info=ctx.error)

    if not isinstance(update, Update):
        return
    lang = db.get_lang(update.effective_user.id) if update.effective_user else "vi"
    note = t(lang, "error.generic")

    try:
        if update.callback_query:
            await update.callback_query.answer(note, show_alert=True)
        elif update.effective_message:
            await update.effective_message.reply_text(note)
    except Exception:
        log.debug("không gửi được thông báo lỗi tới người dùng")
