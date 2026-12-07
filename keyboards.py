# -*- coding: utf-8 -*-
"""Bàn phím inline. Mọi màn hình đều có nút đóng ở góc phải."""

from telegram import (InlineKeyboardButton as B, InlineKeyboardMarkup as M,
                      KeyboardButton, ReplyKeyboardMarkup)

import config

from i18n import t, LANG_LABEL, LANGS

# ───────── bàn phím cố định dưới ô nhập (☰ MENU · 🎮 GAMES · 🛠 TOOLS) ─────────
# Nhãn giữ nguyên ở cả 3 ngôn ngữ để bấm lúc nào cũng khớp.
NAV_MENU = "☰ MENU"
NAV_GAMES = "🎮 GAMES"
NAV_TOOLS = "🛠 TOOLS"
NAV_TEXTS = (NAV_MENU, NAV_GAMES, NAV_TOOLS)


def kb_nav() -> ReplyKeyboardMarkup:
    """Hàng nút luôn hiện ở đáy khung chat (thay cho bàn phím gõ)."""
    return ReplyKeyboardMarkup(
        [[KeyboardButton(NAV_MENU), KeyboardButton(NAV_GAMES),
          KeyboardButton(NAV_TOOLS)]],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="☰ MENU · 🎮 GAMES · 🛠 TOOLS",
    )


def _foot(lang: str) -> list:
    """Hàng cuối: quay lại + đóng."""
    return [B(t(lang, "btn.back"), callback_data="m:main"),
            B(t(lang, "btn.menu_close"), callback_data="m:close")]


def kb_main(lang: str, daily_claimed: bool = False, invited: int = 0) -> M:
    b = lambda k, d: B(t(lang, k), callback_data=d)
    daily_btn = (b("btn.daily_done", "m:daily") if daily_claimed
                 else b("btn.daily", "m:daily"))
    return M([
        [b("btn.tools", "m:tools")],
        [b("btn.invite", "m:invite"), b("btn.points", "m:points")],
        [b("btn.topup", "m:topup"), daily_btn],
        [b("btn.newchat", "m:newchat"), b("btn.lang", "m:lang")],
        [b("btn.group", "m:group"), b("btn.feedback", "m:feedback")],
        [b("btn.wipe", "m:wipe")],
        [b("btn.games", "m:games"), B(t(lang, "btn.menu_close"), callback_data="m:close")],
    ])


def kb_daily(lang: str, claimed: bool) -> M:
    if claimed:
        return M([_foot(lang)])
    return M([
        [B(t(lang, "btn.claim"), callback_data="act:daily:claim")],
        _foot(lang),
    ])


def kb_lang_current(lang: str) -> M:
    row = []
    for code in LANGS:
        mark = "✅ " if code == lang else ""
        row.append(B(mark + LANG_LABEL[code],
                     callback_data="noop" if code == lang else f"lang:set:{code}"))
    return M([row, _foot(lang)])


def kb_back(lang: str) -> M:
    return M([_foot(lang)])


# ───────────── mời bạn / điểm ─────────────
def kb_invite(lang: str, link: str) -> M:
    share = f"https://t.me/share/url?url={link}&text={t(lang, 'invite.share_text')}"
    return M([
        [B(t(lang, "btn.copy"), url=link)],
        [B(t(lang, "btn.share"), url=share)],
        [B(t(lang, "btn.points"), callback_data="m:points")],
        _foot(lang),
    ])


def kb_points(lang: str) -> M:
    return M([
        [B(t(lang, "btn.invite"), callback_data="m:invite"),
         B(t(lang, "btn.topup"), callback_data="m:topup")],
        _foot(lang),
    ])


# ───────────── nạp điểm ─────────────
def kb_topup(lang: str) -> M:
    rows = []
    for p in config.TOPUP_PACKAGES:
        rows.append([B(t(lang, "btn.topup_pkg", amount=p["amount"], points=f"{p['points']:,}".replace(",", ".")),
                       callback_data=f"top:req:{p['id']}")])
    rows.append(_foot(lang))
    return M(rows)


def kb_topup_detail(lang: str, tid: int) -> M:
    return M([
        [B(t(lang, "btn.topup_sent"), callback_data="noop")],
        _foot(lang),
    ])


# ───────────── trò chuyện mới / xoá ─────────────
def kb_new_chat(lang: str) -> M:
    return M([
        [B(t(lang, "btn.newchat_ok"), callback_data="act:newchat")],
        _foot(lang),
    ])


def kb_wipe(lang: str, step: int = 1) -> M:
    if step == 1:
        return M([
            [B(t(lang, "btn.wipe_ok"), callback_data="act:wipe:2")],
            _foot(lang),
        ])
    return M([
        [B(t(lang, "btn.wipe_really"), callback_data="act:wipe:go")],
        [B(t(lang, "btn.cancel"), callback_data="m:main")],
    ])


def kb_feedback(lang: str) -> M:
    return M([
        [B(t(lang, "btn.write"), callback_data="act:fb:write")],
        _foot(lang),
    ])


# ───────────── nhóm ─────────────
def kb_group_list(lang: str, groups: list[dict]) -> M:
    rows = []
    for g in groups:
        rows.append([B(t(lang, "btn.group_one", title=(g.get("title") or str(g["chat_id"]))[:40]),
                       callback_data=f"grp:{g['chat_id']}")])
    rows.append(_foot(lang))
    return M(rows)


def kb_group_card(lang: str, chat_id: int, antispam: int) -> M:
    cid = chat_id
    return M([
        [B(t(lang, "btn.grp_welcome"), callback_data=f"grp:set:{cid}:welcome"),
         B(t(lang, "btn.grp_rules"), callback_data=f"grp:set:{cid}:rules")],
        [B(t(lang, "btn.grp_ban"), callback_data=f"grp:set:{cid}:banwords"),
         B(t(lang, "btn.grp_lang"), callback_data=f"grp:set:{cid}:lang")],
        [B(t(lang, "btn.grp_antispam_on") if antispam else t(lang, "btn.grp_antispam_off"),
           callback_data=f"grp:toggle:{cid}")],
        [B(t(lang, "btn.back"), callback_data="m:group"),
         B(t(lang, "btn.menu_close"), callback_data="m:close")],
    ])
