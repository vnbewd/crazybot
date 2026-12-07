# -*- coding: utf-8 -*-
"""Tiện ích dùng chung cho các handler."""
import logging

import config, db
from i18n import t
from telegram.constants import ParseMode

log = logging.getLogger(__name__)


def fmt(n) -> str:
    """1234567 -> '1.234.567'"""
    try:
        return f"{int(n):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(n)


def bar(done: int, goal: int, width: int = 10) -> str:
    if goal <= 0:
        return "▰" * width
    filled = max(0, min(width, round(width * done / goal)))
    return "▰" * filled + "▱" * (width - filled)


def points_of(user_id: int) -> int:
    row = db.get_user(user_id)
    return int(row["points"]) if row else 0


def link_of(user_id: int) -> str:
    return f"https://t.me/{config.BOT_USERNAME}?start=ref_{user_id}"


async def credit_referral_if_any(ctx, user) -> None:
    """Nếu user này đang là 'chờ xác nhận' thì cộng điểm cho cả 2 bên, báo người mời."""
    try:
        res = db.credit_referral(user.id)
    except Exception:
        log.exception("credit_referral lỗi user=%s", getattr(user, "id", "?"))
        return
    if not res:
        return
    inviter_id, pts = res
    lang = db.get_lang(inviter_id)
    name = (user.first_name or user.username or "Người bạn mời")
    try:
        await ctx.bot.send_message(
            inviter_id,
            t(lang, "notify.invite_credited", name=name, pts=fmt(pts),
              points=fmt(points_of(inviter_id))),
            parse_mode=ParseMode.MARKDOWN)
    except Exception:
        log.info("không báo được cho người mời %s", inviter_id)
