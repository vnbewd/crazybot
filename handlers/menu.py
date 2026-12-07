# -*- coding: utf-8 -*-
import logging
from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import config, db
from i18n import t, detect, LANG_LABEL
from keyboards import kb_main, kb_lang_current
from handlers.daily import main_text

log = logging.getLogger(__name__)


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    db.ensure_user(u)

    row = db.get_user(u.id)
    lang = row["lang"] if row and row["lang"] else None
    if not lang:                       # lần đầu: đoán theo Telegram
        lang = detect(u.language_code)
        db.set_lang(u.id, lang)

    claimed = not db.can_claim_today(u.id)
    await update.message.reply_text(
        main_text(u.id, lang),
        reply_markup=kb_main(lang, claimed),
        parse_mode=ParseMode.MARKDOWN)


async def show_main(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = db.get_lang(q.from_user.id)
    claimed = not db.can_claim_today(q.from_user.id)
    await q.answer()
    try:
        await q.edit_message_text(main_text(q.from_user.id, lang),
                                  reply_markup=kb_main(lang, claimed),
                                  parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit main: %s", e)


async def show_lang(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = db.get_lang(q.from_user.id)
    await q.answer()
    try:
        await q.edit_message_text(
            t(lang, "screen.lang.title") + "\n\n" +
            t(lang, "screen.lang.body",
              current=LANG_LABEL[lang].split(" ", 1)[1]),
            reply_markup=kb_lang_current(lang), parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit lang: %s", e)


async def set_lang(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    new_lang = q.data.split(":")[2]
    db.set_lang(q.from_user.id, new_lang)

    await q.answer(t(new_lang, "toast.lang_changed"))
    # ⚠️ Phải vẽ lại CẢ chữ VÀ nút bằng ngôn ngữ mới
    claimed = not db.can_claim_today(q.from_user.id)
    try:
        await q.edit_message_text(main_text(q.from_user.id, new_lang),
                                  reply_markup=kb_main(new_lang, claimed),
                                  parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit after lang: %s", e)


async def noop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()


async def cmd_daily(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Cho phép gõ /daily thay vì bấm nút."""
    u = update.effective_user
    db.ensure_user(u)
    lang = db.get_lang(u.id)
    claimed = not db.can_claim_today(u.id)
    if claimed:
        text = (t(lang, "screen.daily.title") + "\n\n" +
                t(lang, "screen.daily.done", next_daily=db.next_reset_str()))
    else:
        text = (t(lang, "screen.daily.title") + "\n\n" +
                t(lang, "screen.daily.body",
                  daily_points=f"{config.DAILY_GIFT_POINTS:,}".replace(",", ".")))
    await update.message.reply_text(text,
                                    reply_markup=kb_daily(lang, claimed),
                                    parse_mode=ParseMode.MARKDOWN)

