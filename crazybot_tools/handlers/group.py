# -*- coding: utf-8 -*-
"""
group.py — quản lý nhóm: đăng ký nhóm, welcome thành viên mới,
lọc từ cấm, chống spam. Chạy ở group=-3 (trước bộ công cụ).
"""
import logging
import time
from collections import defaultdict, deque

from telegram import Update
from telegram.constants import ChatType, ParseMode
from telegram.ext import ContextTypes

import config, db
from i18n import t

log = logging.getLogger(__name__)

# chat_id -> user_id -> deque[timestamp]
_FLOOD: dict[int, dict[int, deque]] = defaultdict(lambda: defaultdict(deque))


def _is_group(update: Update) -> bool:
    chat = update.effective_chat
    return bool(chat) and chat.type in (ChatType.GROUP, ChatType.SUPERGROUP)


async def _is_admin(update: Update, ctx) -> bool:
    try:
        m = await ctx.bot.get_chat_member(update.effective_chat.id, update.effective_user.id)
        return m.status in ("administrator", "creator")
    except Exception:
        return False


def _group_lang(chat_id: int) -> str:
    g = db.get_group(chat_id)
    return (g["lang"] if g and g["lang"] else "vi")


# ═════════════════════ đăng ký / cài đặt ═════════════════════
async def cmd_setup(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_group(update):
        await update.message.reply_text(t(db.get_lang(update.effective_user.id),
                                          "group.only_in_group"))
        return
    if not await _is_admin(update, ctx):
        await update.message.reply_text(t(_group_lang(update.effective_chat.id),
                                          "group.need_admin"))
        return
    chat = update.effective_chat
    db.upsert_group(chat.id, chat.title or "", update.effective_user.id)
    lang = _group_lang(chat.id)
    await update.message.reply_text(t(lang, "group.setup_ok", title=chat.title or ""),
                                    parse_mode=ParseMode.MARKDOWN)


async def cmd_welcome(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await _set_field(update, ctx, "welcome")


async def cmd_rules(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await _set_field(update, ctx, "rules")


async def _set_field(update: Update, ctx, field: str):
    if not _is_group(update):
        return
    lang = _group_lang(update.effective_chat.id)
    if not await _is_admin(update, ctx):
        await update.message.reply_text(t(lang, "group.need_admin"))
        return
    text = " ".join(ctx.args) if ctx.args else ""
    if not text:
        g = db.get_group(update.effective_chat.id)
        cur = (g[field] if g and g[field] else "") or t(lang, "common.not_set")
        await update.message.reply_text(
            t(lang, "group.current", field=field, value=cur), parse_mode=ParseMode.MARKDOWN)
        return
    db.upsert_group(update.effective_chat.id, update.effective_chat.title or "",
                    update.effective_user.id)
    db.set_group_field(update.effective_chat.id, field, text[:1000])
    await update.message.reply_text(t(lang, "group.saved", field=field))


async def cmd_banwords(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_group(update):
        return
    lang = _group_lang(update.effective_chat.id)
    if not await _is_admin(update, ctx):
        await update.message.reply_text(t(lang, "group.need_admin"))
        return
    words = [w.strip() for w in " ".join(ctx.args).split(",") if w.strip()]
    if not words:
        g = db.get_group(update.effective_chat.id)
        cur = (g["banwords"] if g and g["banwords"] else "") or t(lang, "common.not_set")
        await update.message.reply_text(t(lang, "group.current_ban", value=cur),
                                        parse_mode=ParseMode.MARKDOWN)
        return
    db.upsert_group(update.effective_chat.id, update.effective_chat.title or "",
                    update.effective_user.id)
    db.set_group_field(update.effective_chat.id, "banwords", ",".join(words)[:1000])
    await update.message.reply_text(t(lang, "group.saved_ban", n=len(words)))


async def cmd_antispam(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_group(update):
        return
    lang = _group_lang(update.effective_chat.id)
    if not await _is_admin(update, ctx):
        await update.message.reply_text(t(lang, "group.need_admin"))
        return
    arg = (ctx.args[0].lower() if ctx.args else "")
    cur = db.get_group(update.effective_chat.id)
    val = 1 if arg in ("on", "1", "bat", "bật") else 0 if arg in ("off", "0", "tat", "tắt") \
        else (0 if (cur and cur["antispam"]) else 1)
    db.upsert_group(update.effective_chat.id, update.effective_chat.title or "",
                    update.effective_user.id)
    db.set_group_field(update.effective_chat.id, "antispam", val)
    await update.message.reply_text(
        t(lang, "group.antispam_on" if val else "group.antispam_off"))


# ═════════════════════ thành viên mới ═════════════════════
async def on_new_members(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.new_chat_members:
        return
    g = db.get_group(update.effective_chat.id)
    if not g:
        db.upsert_group(update.effective_chat.id, update.effective_chat.title or "")
        return
    lang = _group_lang(update.effective_chat.id)
    template = g["welcome"] or t(lang, "group.default_welcome")
    for member in msg.new_chat_members:
        if member.is_bot:
            continue
        name = member.first_name or member.username or ""
        try:
            await msg.reply_text(template.format(name=name,
                                                 title=update.effective_chat.title or "",
                                                 rules=g["rules"] or ""),
                                 parse_mode=ParseMode.HTML)
        except Exception:
            try:
                await msg.reply_text(template.replace("{name}", name))
            except Exception:
                pass


# ═════════════════════ lọc từ cấm + chống spam ═════════════════════
async def on_group_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.text:
        return
    chat_id = update.effective_chat.id
    g = db.get_group(chat_id)
    if not g:
        return
    user = update.effective_user
    if not user or user.is_bot:
        return

    # 1) từ cấm
    words = [w.strip().lower() for w in (g["banwords"] or "").split(",") if w.strip()]
    if words:
        low = msg.text.lower()
        hit = next((w for w in words if w in low), None)
        if hit:
            try:
                await msg.delete()
            except Exception:
                pass
            lang = _group_lang(chat_id)
            try:
                warn = await msg.chat.send_message(
                    t(lang, "group.banword_warn", name=user.first_name or ""))
                ctx.job_queue.run_once(_del_later, 8, data=(chat_id, warn.message_id)) \
                    if ctx.job_queue else None
            except Exception:
                pass
            return

    # 2) chống spam
    if g["antispam"]:
        now = time.time()
        dq = _FLOOD[chat_id][user.id]
        dq.append(now)
        while dq and now - dq[0] > config.GROUP_ANTISPAM_WINDOW:
            dq.popleft()
        if len(dq) > config.GROUP_ANTISPAM_LIMIT:
            dq.clear()
            for m in (msg,):
                try:
                    await m.delete()
                except Exception:
                    pass
            lang = _group_lang(chat_id)
            try:
                await msg.chat.send_message(
                    t(lang, "group.spam_warn", name=user.first_name or ""))
            except Exception:
                pass


async def _del_later(ctx: ContextTypes.DEFAULT_TYPE):
    chat_id, message_id = ctx.job.data
    try:
        await ctx.bot.delete_message(chat_id, message_id)
    except Exception:
        pass
