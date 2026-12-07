# -*- coding: utf-8 -*-
"""
screens.py — toàn bộ màn hình còn thiếu:
  m:invite · m:points · m:topup · m:newchat · m:wipe · m:feedback
  m:group  · m:close  · duyệt nạp điểm (admin)
"""
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import config, db
from i18n import t, LANG_LABEL
from keyboards import (kb_back, kb_feedback, kb_group_card, kb_group_list,
                       kb_invite, kb_new_chat, kb_points, kb_topup, kb_wipe)
from handlers.helpers import bar, credit_referral_if_any, fmt, link_of, points_of

log = logging.getLogger(__name__)


async def _edit(q, text: str, markup=None) -> None:
    await q.answer()
    try:
        await q.edit_message_text(text, reply_markup=markup,
                                  parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit: %s", e)


def _ensure(q) -> int:
    db.ensure_user(q.from_user)
    return db.get_lang(q.from_user.id)


# ═════════════════════ đóng menu ═════════════════════
async def close_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    uid = q.from_user.id
    db.clear_state(uid)
    kit = ctx.application.bot_data.get("ct_kit")
    if kit is not None:
        try:
            kit.store.clear_state(q.message.chat_id, uid)
        except Exception:
            pass
    await q.answer(t(db.get_lang(uid), "toast.menu_closed"))
    try:
        await q.message.delete()
    except Exception:
        pass


# ═════════════════════ LINK MỜI ═════════════════════
async def show_invite(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    await credit_referral_if_any(ctx, q.from_user)
    uid = q.from_user.id
    st = db.invite_stats(uid)
    text = "\n".join([
        t(lang, "screen.invite.title"), "",
        t(lang, "screen.invite.body",
          link=link_of(uid), reward=fmt(config.INVITE_REWARD_POINTS)),
        "",
        t(lang, "screen.invite.stats",
          invited=st["invited"], valid=st["valid"], pending=st["pending"],
          goal=config.INVITE_GOAL),
    ])
    await _edit(q, text, kb_invite(lang, link_of(uid)))


# ═════════════════════ ĐIỂM & TIẾN ĐỘ ═════════════════════
async def show_points(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    await credit_referral_if_any(ctx, q.from_user)
    uid = q.from_user.id
    st = db.invite_stats(uid)
    goal = max(1, config.INVITE_GOAL)
    left = max(0, goal - st["invited"])
    pct = min(100, round(100 * st["invited"] / goal))
    text = "\n".join([
        t(lang, "screen.points.title"), "",
        t(lang, "screen.points.body",
          points=fmt(points_of(uid)), invited=st["invited"], goal=goal,
          valid=st["valid"], pending=st["pending"],
          bar=bar(st["invited"], goal), pct=pct, left=left,
          reward=fmt(config.INVITE_REWARD_POINTS)),
    ])
    await _edit(q, text, kb_points(lang))


# ═════════════════════ NẠP ĐIỂM ═════════════════════
async def show_topup(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    text = "\n".join([
        t(lang, "screen.topup.title"), "",
        t(lang, "screen.topup.body",
          points=fmt(points_of(q.from_user.id)),
          bank=config.BANK_INFO["bank"],
          account=config.BANK_INFO["account"],
          holder=config.BANK_INFO["holder"],
          contact=config.CONTACT_ADMIN),
    ])
    await _edit(q, text, kb_topup(lang))


async def request_topup(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    uid = q.from_user.id
    pkg_id = q.data.split(":")[2]
    pkg = next((p for p in config.TOPUP_PACKAGES if str(p["id"]) == pkg_id), None)
    if not pkg:
        await q.answer(t(lang, "toast.pkg_gone"), show_alert=True)
        return

    tid = db.topup_create(uid, pkg_id, pkg["amount"], pkg["points"])
    await q.answer(t(lang, "toast.topup_sent"))

    text = "\n".join([
        t(lang, "screen.topup.detail_title", amount=pkg["amount"],
          points=fmt(pkg["points"]), order=tid),
        "",
        t(lang, "screen.topup.detail_body",
          bank=config.BANK_INFO["bank"],
          account=config.BANK_INFO["account"],
          holder=config.BANK_INFO["holder"],
          amount=pkg["amount"], order=tid,
          contact=config.CONTACT_ADMIN),
    ])
    try:
        await q.edit_message_text(text, reply_markup=kb_back(lang),
                                  parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit topup: %s", e)

    # Báo admin duyệt
    if config.ADMIN_ID:
        u = q.from_user
        admin_text = t("vi", "admin.topup_request", order=tid,
                       name=(u.first_name or ""), uid=uid,
                       username=("@" + u.username) if u.username else "—",
                       amount=pkg["amount"], points=fmt(pkg["points"]))
        from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
        try:
            await ctx.bot.send_message(
                config.ADMIN_ID, admin_text, parse_mode=ParseMode.MARKDOWN,
                reply_markup=M([[B(t("vi", "btn.admin_ok"), callback_data=f"top:ok:{tid}"),
                                 B(t("vi", "btn.admin_no"), callback_data=f"top:no:{tid}")]]))
        except Exception:
            log.warning("không gửi được yêu cầu nạp tới admin")


async def topup_decision(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id != config.ADMIN_ID:
        await q.answer(t(db.get_lang(q.from_user.id), "toast.only_admin"), show_alert=True)
        return
    _, action, tid = q.data.split(":")
    ok = action == "ok"
    row = db.topup_decide(int(tid), ok)
    if not row:
        await q.answer(t("vi", "toast.topup_already"), show_alert=True)
        return
    await q.answer(t("vi", "toast.topup_ok" if ok else "toast.topup_no"))
    try:
        await q.edit_message_text(
            (t("vi", "admin.topup_done") if ok else t("vi", "admin.topup_rejected"))
            .format(order=tid, uid=row["user_id"], points=fmt(row["points"])))
    except Exception:
        pass
    lang = db.get_lang(row["user_id"])
    try:
        await ctx.bot.send_message(
            row["user_id"],
            t(lang, "notify.topup_ok" if ok else "notify.topup_no",
              amount=row["amount"] or "", points=fmt(row["points"]),
              balance=fmt(points_of(row["user_id"])), order=tid,
              contact=config.CONTACT_ADMIN),
            parse_mode=ParseMode.MARKDOWN)
    except Exception:
        log.info("không báo được cho user %s", row["user_id"])


# ═════════════════════ TRÒ CHUYỆN MỚI ═════════════════════
async def show_newchat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    await _edit(q, t(lang, "screen.newchat.title") + "\n\n" +
                t(lang, "screen.newchat.body"), kb_new_chat(lang))


async def do_newchat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    uid = q.from_user.id
    db.clear_state(uid)
    kit = ctx.application.bot_data.get("ct_kit")
    if kit is not None:
        try:
            kit.store.clear_state(q.message.chat_id, uid)
        except Exception:
            pass
    await q.answer(t(lang, "toast.newchat_done"))
    from handlers.daily import main_text
    try:
        await q.edit_message_text(main_text(uid, lang),
                                  reply_markup=kb_back(lang),
                                  parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit newchat: %s", e)


# ═════════════════════ XOÁ HẾT (2 bước) ═════════════════════
async def show_wipe(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    await _edit(q, t(lang, "screen.wipe.title") + "\n\n" +
                t(lang, "screen.wipe.body"), kb_wipe(lang, 1))


async def wipe_step(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    step = q.data.split(":")[2]

    if step == "2":
        await _edit(q, t(lang, "screen.wipe.title") + "\n\n" +
                    t(lang, "screen.wipe.step2"), kb_wipe(lang, 2))
        return

    # bước cuối: xoá thật
    uid = q.from_user.id
    kit = ctx.application.bot_data.get("ct_kit")
    if kit is not None:
        try:
            kit.store.clear_state(q.message.chat_id, uid)
        except Exception:
            pass
    db.wipe_user(uid)
    db.ensure_user(q.from_user)
    await q.answer(t(lang, "toast.wipe_done"))
    from handlers.daily import main_text
    try:
        await q.edit_message_text(t(lang, "screen.wipe.done") + "\n\n" +
                                  main_text(uid, lang),
                                  reply_markup=kb_back(lang),
                                  parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("edit wipe: %s", e)


# ═════════════════════ BÁO LỖI / GÓP Ý ═════════════════════
async def show_feedback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    await _edit(q, t(lang, "screen.feedback.title") + "\n\n" +
                t(lang, "screen.feedback.body"), kb_feedback(lang))


async def feedback_write(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    db.set_state(q.from_user.id, "fb:write")
    await q.answer()
    try:
        await q.edit_message_text(
            t(lang, "screen.feedback.write") + "\n\n" + t(lang, "screen.feedback.hint"),
            reply_markup=kb_back(lang))
    except BadRequest:
        pass


# ═════════════════════ QUẢN LÝ NHÓM ═════════════════════
async def show_group(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    groups = db.list_owned_groups(q.from_user.id)
    if not groups:
        await _edit(q, t(lang, "screen.group.title") + "\n\n" +
                    t(lang, "screen.group.none", contact=config.CONTACT_ADMIN),
                    kb_back(lang))
        return
    await _edit(q, t(lang, "screen.group.title") + "\n\n" +
                t(lang, "screen.group.body", n=len(groups)),
                kb_group_list(lang, groups))


async def group_card(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    chat_id = int(q.data.split(":")[1])
    g = db.get_group(chat_id)
    if not g or (g["owner_id"] and g["owner_id"] != q.from_user.id):
        await q.answer(t(lang, "toast.only_admin"), show_alert=True)
        return
    await _edit(q, _group_text(lang, g), kb_group_card(lang, chat_id, g["antispam"] or 0))


def _group_text(lang: str, g) -> str:
    def val(x, empty_key):
        x = (x or "").strip()
        return x if x else t(lang, empty_key)

    return "\n".join([
        t(lang, "screen.group.card_title", title=g["title"] or str(g["chat_id"])),
        "",
        t(lang, "screen.group.row_welcome", value=val(g["welcome"], "common.not_set")),
        t(lang, "screen.group.row_rules", value=(val(g["rules"], "common.not_set")[:80])),
        t(lang, "screen.group.row_ban", value=val(g["banwords"], "common.not_set")),
        t(lang, "screen.group.row_antispam",
          value=t(lang, "common.on") if g["antispam"] else t(lang, "common.off")),
        "",
        t(lang, "screen.group.tip"),
    ])


async def group_toggle(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = _ensure(q)
    chat_id = int(q.data.split(":")[2])
    g = db.get_group(chat_id)
    if not g or (g["owner_id"] and g["owner_id"] != q.from_user.id):
        await q.answer(t(lang, "toast.only_admin"), show_alert=True)
        return
    new_val = 0 if g["antispam"] else 1
    db.set_group_field(chat_id, "antispam", new_val)
    g = db.get_group(chat_id)
    await q.answer(t(lang, "toast.saved"))
    try:
        await q.edit_message_text(_group_text(lang, g),
                                  reply_markup=kb_group_card(lang, chat_id, new_val))
    except BadRequest:
        pass


async def group_edit(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Bấm nút sửa welcome / rules / banwords / lang trong thẻ nhóm."""
    q = update.callback_query
    lang = _ensure(q)
    _, _, chat_id, field = q.data.split(":")
    chat_id = int(chat_id)
    g = db.get_group(chat_id)
    if not g or (g["owner_id"] and g["owner_id"] != q.from_user.id):
        await q.answer(t(lang, "toast.only_admin"), show_alert=True)
        return

    if field == "lang":
        # đổi ngôn ngữ nhóm: xoay vòng vi → en → zh
        order = ["vi", "en", "zh"]
        cur = g["lang"] if g["lang"] in order else "vi"
        new = order[(order.index(cur) + 1) % len(order)]
        db.set_group_field(chat_id, "lang", new)
        g = db.get_group(chat_id)
        await q.answer(t(lang, "toast.saved"))
        try:
            await q.edit_message_text(_group_text(lang, g),
                                      reply_markup=kb_group_card(lang, chat_id, g["antispam"]))
        except BadRequest:
            pass
        return

    db.set_state(q.from_user.id, f"grp:{field}:{chat_id}")
    await q.answer()
    try:
        await q.edit_message_text(
            t(lang, f"screen.group.ask_{field}") + "\n\n" + t(lang, "screen.group.ask_tip"),
            reply_markup=kb_back(lang))
    except BadRequest:
        pass
