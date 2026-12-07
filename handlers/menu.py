# -*- coding: utf-8 -*-
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import config, db
from i18n import t, detect, LANG_LABEL
from keyboards import kb_main, kb_lang_current, kb_daily, kb_nav
from handlers.daily import main_text
from handlers.helpers import fmt, link_of
from handlers.screens import close_menu  # noqa: F401  (dùng khi cần import lại)

log = logging.getLogger(__name__)


def _clear_pending(ctx, chat_id: int, user_id: int) -> None:
    db.clear_state(user_id)
    kit = ctx.application.bot_data.get("ct_kit")
    if kit is not None:
        try:
            kit.store.clear_state(chat_id, user_id)
        except Exception:
            pass


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    existed = db.get_user(u.id) is not None
    db.ensure_user(u)

    row = db.get_user(u.id)
    lang = row["lang"] if row and row["lang"] else None
    if not lang:                       # lần đầu: đoán theo Telegram
        lang = detect(u.language_code)
        db.set_lang(u.id, lang)

    # link mời: https://t.me/Bot?start=ref_123456
    invited_note = ""
    if not existed and ctx.args:
        arg = ctx.args[0]
        if arg.startswith("ref_"):
            try:
                inviter_id = int(arg[4:])
            except ValueError:
                inviter_id = 0
            if inviter_id and db.create_referral(u.id, inviter_id):
                invited_note = "\n\n" + t(lang, "screen.main.invited",
                                          reward=fmt(config.INVITE_REWARD_POINTS))

    claimed = not db.can_claim_today(u.id)

    # Hàng nút cố định ☰ MENU · 🎮 GAMES · 🛠 TOOLS (chỉ trong chat riêng)
    if update.effective_chat.type == "private":
        try:
            await update.message.reply_text(
                t(lang, "nav.ready"), reply_markup=kb_nav(lang))
        except Exception:
            log.exception("gửi bàn phím nav")

    await update.message.reply_text(
        main_text(u.id, lang) + invited_note,
        reply_markup=kb_main(lang, claimed),
        parse_mode=ParseMode.MARKDOWN)


async def show_main(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    uid = q.from_user.id
    db.ensure_user(q.from_user)
    _clear_pending(ctx, q.message.chat_id if q.message else uid, uid)
    lang = db.get_lang(uid)
    claimed = not db.can_claim_today(uid)
    await q.answer()
    try:
        await q.edit_message_text(main_text(uid, lang),
                                  reply_markup=kb_main(lang, claimed),
                                  parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit main: %s", e)
    except Exception:
        log.exception("show_main")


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
    db.ensure_user(q.from_user)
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
                  daily_points=fmt(config.DAILY_GIFT_POINTS)))
    await update.message.reply_text(text,
                                    reply_markup=kb_daily(lang, claimed),
                                    parse_mode=ParseMode.MARKDOWN)


async def cmd_ref(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """ /ref — lấy link mời nhanh. """
    u = update.effective_user
    db.ensure_user(u)
    lang = db.get_lang(u.id)
    st = db.invite_stats(u.id)
    await update.message.reply_text(
        t(lang, "screen.invite.title") + "\n\n" +
        t(lang, "screen.invite.body", link=link_of(u.id),
          reward=fmt(config.INVITE_REWARD_POINTS)) + "\n\n" +
        t(lang, "screen.invite.stats", invited=st["invited"], valid=st["valid"],
          pending=st["pending"], goal=config.INVITE_GOAL),
        parse_mode=ParseMode.MARKDOWN)
