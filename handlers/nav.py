# -*- coding: utf-8 -*-
"""
nav.py — lưới nút cố định dưới ô nhập:

    📢 Channel      🎮 GAMES      🛠 TOOLS
    👥 Group        🎬 Sửa Ảnh và Video   ▶️ Music
    👥 My Group     (trống)       (trống)

Bấm nút nào đi thẳng vào màn đó, không cần mở bảng chính trước.
Bấm lúc đang nhập dở (góp ý, tìm game, tool đang chờ file...) thì huỷ phiên đó.
"""
import logging

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M, Update
from telegram.constants import ParseMode
from telegram.ext import ApplicationHandlerStop, ContextTypes

import config, db
from handlers import games
from handlers.daily import main_text
from i18n import t
from keyboards import (kb_back, kb_group_list, kb_main, nav_key_of,
                       norm_nav)

log = logging.getLogger(__name__)


def _clean(text: str) -> str:
    return norm_nav(text)


def is_nav(text: str) -> bool:
    return bool(nav_key_of(text))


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


def _kit(ctx):
    return ctx.application.bot_data.get("ct_kit")


async def on_nav(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Chạm một ô trong lưới nút cố định."""
    msg = update.effective_message
    if not msg or not msg.text or not is_nav(msg.text):
        return                      # không phải nút của mình → để handler sau xử lý

    u = update.effective_user
    try:
        db.ensure_user(u)
        _clear_pending(ctx, update.effective_chat.id, u.id)
    except Exception:
        log.exception("nav: chuẩn bị phiên")
    label = _clean(msg.text)
    key = nav_key_of(msg.text)
    try:
        lang = db.get_lang(u.id)
    except Exception:
        lang = "vi"
    kit = _kit(ctx)

    try:
        if key == "channel":
            await _show_channel(msg, lang)
        elif key == "games":
            await games.cmd_games(update, ctx)
        elif key == "tools":
            adapter = ctx.application.bot_data.get("ct_adapter")
            if adapter is not None:
                await adapter._cmd_tools(update, ctx)
            else:
                await msg.reply_text("/tools")
        elif key == "studio":
            await _show_studio(msg, lang, kit)
        elif key == "music":
            await _show_music(msg, lang, kit)
        elif key == "mygroup":
            await _show_my_groups(msg, u.id, lang)
        elif key == "group":
            await _show_group_help(msg, lang)
        else:                        # NAV_MENU
            claimed = not db.can_claim_today(u.id)
            await msg.reply_text(main_text(u.id, lang),
                                 reply_markup=kb_main(lang, claimed),
                                 parse_mode=ParseMode.MARKDOWN)
    except Exception:
        log.exception("nav: %s", label)
        # Không bao giờ để người dùng bấm mà màn hình đứng im
        try:
            await msg.reply_text(
                t(lang, "nav.broken"),
                reply_markup=M([[B(t(lang, "btn.tools"), callback_data="m:tools")],
                                _nav_foot(lang)]),
            )
        except Exception:
            log.exception("nav: không gửi được thông báo lỗi")

    raise ApplicationHandlerStop      # đã xử lý xong, không cho chạy tiếp


# ─────────────────────────── các màn hình ───────────────────────────
async def _show_channel(msg, lang: str) -> None:
    """📢 Channel — kênh thông báo của chủ bot."""
    url = (getattr(config, "CHANNEL_URL", "") or "").strip()
    title = (getattr(config, "CHANNEL_TITLE", "") or "").strip() or "Channel"
    if not url:
        await msg.reply_text(t(lang, "nav.channel_missing"))
        return
    await msg.reply_text(
        t(lang, "nav.channel_intro", title=title),
        reply_markup=M([[B(t(lang, "nav.channel_open"), url=url)]]),
    )


def _nav_foot(lang: str) -> list:
    """Hàng đáy của các màn mở từ lưới nút: quay lại + đóng."""
    return [B(t(lang, "btn.back"), callback_data="m:main"),
            B(t(lang, "btn.menu_close"), callback_data="m:close")]


def _tools_markup(lang: str, tools) -> M:
    """Bàn phím nhóm công cụ — dựng thẳng bằng PTB, không qua lớp chuyển đổi."""
    rows = [[B(f"{getattr(tl, 'emoji', '')} {_tool_name(lang, tl)}".strip(),
               callback_data=f"tl|core|tool|{tl.key}")] for tl in tools]
    rows.append(_nav_foot(lang))
    return M(rows)


def _tool_name(lang: str, tool) -> str:
    try:
        from crazybot_tools import i18n as ti
        return ti.t(lang, tool.name_key)
    except Exception:
        return getattr(tool, "key", "?")


async def _fallback_tools(msg, lang: str) -> None:
    """Không lấy được bộ công cụ → vẫn mở đường, tuyệt đối không im lặng."""
    await msg.reply_text(
        t(lang, "nav.tools_fallback"),
        reply_markup=M([[B(t(lang, "btn.tools"), callback_data="m:tools")],
                        _nav_foot(lang)]),
    )


async def _show_studio(msg, lang: str, kit) -> None:
    """🎬 Sửa Ảnh và Video — mở thẳng nhóm công cụ ảnh + video."""
    try:
        tlang = kit.lang(msg.from_user.id) if kit is not None else lang
        tools = kit.tools_in("A") if kit is not None else []
    except Exception:
        log.exception("nav: studio lấy danh sách tool")
        tools, tlang = [], lang
    if not tools:
        await _fallback_tools(msg, lang)
        return
    try:
        from crazybot_tools import i18n as ti
        body = ti.t(tlang, "group.A.desc")
    except Exception:
        body = t(lang, "nav.tools_fallback")
    await msg.reply_text(body, reply_markup=_tools_markup(tlang, tools),
                         parse_mode=ParseMode.HTML)


async def _show_music(msg, lang: str, kit) -> None:
    """▶️ Music — vào thẳng bộ công cụ âm nhạc."""
    try:
        tlang = kit.lang(msg.from_user.id) if kit is not None else lang
        from crazybot_tools import i18n as ti
        text = f"{ti.t(tlang, 'tool.music.name')}\n\n{ti.t(tlang, 'tool.music.desc')}"
        label = ti.t(tlang, "tool.music.name")
    except Exception:
        log.exception("nav: music dựng màn hình")
        await _fallback_tools(msg, lang)
        return
    await msg.reply_text(
        text,
        reply_markup=M([[B(f"🎵 {label}", callback_data="tl|music|menu|")],
                        _nav_foot(tlang)]),
        parse_mode=ParseMode.HTML,
    )


async def _show_my_groups(msg, user_id: int, lang: str) -> None:
    """👥 My Group — danh sách nhóm bot đang quản lý."""
    groups = db.list_owned_groups(user_id)
    if not groups:
        await msg.reply_text(
            t(lang, "screen.group.title") + "\n\n" +
            t(lang, "screen.group.none", contact=config.CONTACT_ADMIN),
            reply_markup=kb_back(lang),
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    await msg.reply_text(
        t(lang, "screen.group.title") + "\n\n" +
        t(lang, "screen.group.body", n=len(groups)),
        reply_markup=kb_group_list(lang, groups),
        parse_mode=ParseMode.MARKDOWN,
    )


async def _show_group_help(msg, lang: str) -> None:
    """👥 Group — bot làm được gì trong nhóm + cách bật."""
    await msg.reply_text(
        t(lang, "nav.group_intro"),
        reply_markup=M([
            [B(t(lang, "btn.group"), callback_data="m:group")],
            [B(t(lang, "btn.back"), callback_data="m:main")],
        ]),
        parse_mode=ParseMode.MARKDOWN,
    )
