# -*- coding: utf-8 -*-
import logging
from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import config, db
from i18n import t
from keyboards import kb_daily, kb_main

log = logging.getLogger(__name__)


def main_text(user_id: int, lang: str) -> str:
    row = db.get_user(user_id)
    points = row["points"] if row else 0
    claimed = not db.can_claim_today(user_id)
    status = t(lang, "screen.main.daily_done") if claimed else t(lang, "screen.main.daily_ready")
    return (t(lang, "screen.main.title") + "\n\n" +
            t(lang, "screen.main.body", points=points, daily_status=status))


async def show_daily(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = db.get_lang(q.from_user.id)
    claimed = not db.can_claim_today(q.from_user.id)

    if claimed:
        text = (t(lang, "screen.daily.title") + "\n\n" +
                t(lang, "screen.daily.done", next_daily=db.next_reset_str()))
    else:
        text = (t(lang, "screen.daily.title") + "\n\n" +
                t(lang, "screen.daily.body", daily_points=f"{config.DAILY_GIFT_POINTS:,}".replace(",", ".")))

    await q.answer()
    try:
        await q.edit_message_text(text, reply_markup=kb_daily(lang, claimed),
                                  parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit daily: %s", e)


async def claim_daily(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    u = q.from_user
    lang = db.get_lang(u.id)

    # 1) Chỉ chat riêng
    if q.message.chat.type != "private":
        await q.answer(t(lang, "toast.daily_private"), show_alert=True)
        return

    # 2) Ghi DB — đây là chỗ duy nhất quyết định được nhận hay không
    ok, added = db.claim_daily(u.id, config.DAILY_GIFT_POINTS)

    if not ok:
        # Đã nhận rồi (bấm lại, hoặc mở tin nhắn cũ)
        await q.answer(t(lang, "toast.daily_already"), show_alert=True)
        try:
            await q.edit_message_text(
                t(lang, "screen.daily.title") + "\n\n" +
                t(lang, "screen.daily.done", next_daily=db.next_reset_str()),
                reply_markup=kb_daily(lang, True), parse_mode=ParseMode.MARKDOWN)
        except BadRequest:
            pass
        return

    # 3) Thành công
    log.info("daily claim user=%s +%s", u.id, added)
    points = (db.get_user(u.id) or {})["points"]
    await q.answer(t(lang, "toast.daily_ok", n=f"{added:,}".replace(",", ".")))

    try:
        await q.edit_message_text(
            t(lang, "screen.daily.title") + "\n\n" +
            t(lang, "screen.daily.just_claimed",
              n=f"{added:,}".replace(",", "."),
              points=f"{points:,}".replace(",", "."),
              next_daily=db.next_reset_str()),
            reply_markup=kb_daily(lang, True), parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit after claim: %s", e)