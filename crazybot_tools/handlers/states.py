# -*- coding: utf-8 -*-
"""
states.py — nhận tin nhắn văn bản khi người dùng đang ở giữa một luồng nhập:
  · gửi báo lỗi / góp ý
  · sửa welcome / rules / từ cấm của nhóm

Chạy ở group=-1 nên nếu không có phiên chờ thì nhường lại cho bộ công cụ.
"""
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ApplicationHandlerStop, ContextTypes

import config, db
from i18n import t
from keyboards import kb_back, kb_group_card
from handlers.helpers import fmt, points_of
from handlers.screens import _group_text

log = logging.getLogger(__name__)

GROUP_FIELD_LABEL = {
    "welcome": "screen.group.row_welcome",
    "rules": "screen.group.row_rules",
    "banwords": "screen.group.row_ban",
}

MAX_FEEDBACK = 2000


async def on_state_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not msg.text:
        return
    st = db.get_state(user.id)
    if not st:
        return
    kind, data = st
    lang = db.get_lang(user.id)
    text = msg.text.strip()

    # Huỷ
    if text in ("/huy", "/cancel", "⬅️ Huỷ", "⬅️ Hủy"):
        db.clear_state(user.id)
        raise ApplicationHandlerStop

    # ─── góp ý / báo lỗi ───
    if kind == "fb:write":
        db.clear_state(user.id)
        if len(text) < 3:
            await msg.reply_text(t(lang, "screen.feedback.too_short"))
            raise ApplicationHandlerStop
        fid = db.feedback_add(user.id, user.username, text[:MAX_FEEDBACK])
        log.info("feedback #%s từ %s", fid, user.id)
        await msg.reply_text(t(lang, "screen.feedback.sent", order=fid),
                             parse_mode=ParseMode.MARKDOWN)
        if config.ADMIN_ID:
            extra = ""
            if data.get("context"):
                extra = "\n\n" + t("vi", "admin.feedback_context", ctx=data["context"])
            try:
                await ctx.bot.send_message(
                    config.ADMIN_ID,
                    t("vi", "admin.feedback", order=fid, name=user.first_name or "",
                      uid=user.id,
                      username=("@" + user.username) if user.username else "—",
                      text=text[:MAX_FEEDBACK], extra=extra),
                    parse_mode=ParseMode.MARKDOWN)
            except Exception:
                log.warning("không gửi được góp ý #%s tới admin", fid)
        raise ApplicationHandlerStop

    # ─── tìm game ───
    if kind == "gm:search":
        db.clear_state(user.id)
        from handlers.games import handle_search_text
        await handle_search_text(msg, ctx, user, lang, text)
        raise ApplicationHandlerStop

    # ─── sửa cài đặt nhóm ───
    if kind.startswith("grp:"):
        _, field, chat_id = kind.split(":")
        chat_id = int(chat_id)
        db.clear_state(user.id)
        if text.lower() in ("xoa", "xoá", "xóa", "-", "reset"):
            value = ""
        else:
            value = text[:1000]
        db.set_group_field(chat_id, field, value)
        g = db.get_group(chat_id)
        await msg.reply_text(t(lang, "screen.group.saved", field=t(lang, GROUP_FIELD_LABEL[field])),
                             parse_mode=ParseMode.MARKDOWN)
        await msg.reply_text(_group_text(lang, g),
                             reply_markup=kb_group_card(lang, chat_id, g["antispam"] or 0),
                             parse_mode=ParseMode.MARKDOWN)
        raise ApplicationHandlerStop


async def cmd_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """ /menu — mở lại thẻ chính (dùng khi đã đóng thẻ). """
    from handlers.daily import main_text
    from keyboards import kb_main
    u = update.effective_user
    db.ensure_user(u)
    lang = db.get_lang(u.id)
    db.clear_state(u.id)
    claimed = not db.can_claim_today(u.id)
    if update.effective_chat.type == "private":      # gắn lại hàng ☰ MENU · 🎮 GAMES · 🛠 TOOLS
        from keyboards import kb_nav
        try:
            await update.message.reply_text("⌨️", reply_markup=kb_nav(lang))
        except Exception:
            pass
    await update.message.reply_text(main_text(u.id, lang),
                                   reply_markup=kb_main(lang, claimed),
                                   parse_mode=ParseMode.MARKDOWN)
