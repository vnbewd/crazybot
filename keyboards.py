# -*- coding: utf-8 -*-
"""Bàn phím inline. Mọi màn hình đều có nút đóng ở góc phải."""

from telegram import (InlineKeyboardButton as B, InlineKeyboardMarkup as M,
                      KeyboardButton, ReplyKeyboardMarkup)

import re

import config

from i18n import t, LANG_LABEL, LANGS

# ───────── bàn phím cố định dưới ô nhập (lưới 3×3) ─────────
# 3 hàng × 3 cột, 2 ô cuối để trống cho mục thêm sau.
# Nhãn đổi theo ngôn ngữ của từng người; khi bấm thì nhận mọi biến thể cũ.
NAV_ORDER = ("channel", "games", "tools", "group", "studio", "music", "mygroup")

NAV_LABELS = {
    "channel": {"vi": "Kênh", "en": "Channel", "zh": "频道"},
    "games":   {"vi": "GAMES", "en": "GAMES", "zh": "GAMES"},
    "tools":   {"vi": "TOOL", "en": "TOOLS", "zh": "工具"},
    "group":   {"vi": "Nhóm", "en": "Group", "zh": "群组"},
    "studio":  {"vi": "Sửa Ảnh và Video", "en": "Photo & Video", "zh": "修图与视频"},
    "music":   {"vi": "Âm nhạc", "en": "Music", "zh": "音乐"},
    "mygroup": {"vi": "Nhóm của tôi", "en": "My Group", "zh": "我的群"},
}

# nhãn cũ (trước khi đổi giao diện) — vẫn phải bấm được
NAV_LEGACY = {
    "channel": ("📢 Channel",),
    "games": ("🎮 GAMES",),
    "tools": ("🛠 TOOLS",),
    "group": ("👥 Group",),
    "studio": ("🎬 Sửa Ảnh và Video",),
    "music": ("▶️ Music",),
    "mygroup": ("👥 My Group",),
}

# giữ tên cũ cho chỗ khác đang import
NAV_CHANNEL = NAV_LEGACY["channel"][0]
NAV_GAMES = NAV_LEGACY["games"][0]
NAV_TOOLS = NAV_LEGACY["tools"][0]
NAV_GROUP = NAV_LEGACY["group"][0]
NAV_STUDIO = NAV_LEGACY["studio"][0]
NAV_MUSIC = NAV_LEGACY["music"][0]
NAV_MYGROUP = NAV_LEGACY["mygroup"][0]

# ô trống (chờ thêm mục mới) — dùng ký tự vô hình cho đúng thiết kế
NAV_BLANK = "ᅠ"
NAV_BLANK2 = "ᅠᅠ"

_EMOJI_RE = re.compile(r"[^\w\s&]", re.UNICODE)


def norm_nav(text: str) -> str:
    """Chuẩn hoá nhãn: bỏ emoji, gộp khoảng trắng, viết hoa."""
    return " ".join(_EMOJI_RE.sub("", (text or "")).split()).upper()


def nav_label(key: str, lang: str = "vi") -> str:
    """Nhãn hiển thị của một mục theo ngôn ngữ người dùng."""
    try:
        val = t(lang, f"nav.k_{key}")
        if val and val != f"nav.k_{key}":
            return val
    except Exception:
        pass
    return NAV_LABELS.get(key, {}).get(lang) or NAV_LABELS.get(key, {}).get("vi", key)


def nav_labels(lang: str = "vi") -> list[str]:
    return [nav_label(k, lang) for k in NAV_ORDER]


def _fold(text: str) -> str:
    """Bỏ dấu tiếng Việt để so khớp mềm ("Sửa" ~ "Sua")."""
    import unicodedata
    s = unicodedata.normalize("NFD", text or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D")
    return " ".join(s.split()).upper()


def nav_key_of(text: str) -> str:
    """Trả về key của mục trong lưới (hoặc ""). Nhận cả nhãn cũ."""
    want = norm_nav(text)
    if not want:
        return ""
    for key in NAV_ORDER:
        for lang in ("vi", "en", "zh"):
            if norm_nav(NAV_LABELS[key][lang]) == want:
                return key
        for old in NAV_LEGACY.get(key, ()):
            if norm_nav(old) == want:
                return key
        # nhãn trong file ngôn ngữ (nếu chủ bot tự sửa)
        for lang in LANGS:
            if norm_nav(nav_label(key, lang)) == want:
                return key
    # Lớp dự phòng: so khớp không phân biệt dấu. Có máy/ bàn phím gửi lên nhãn
    # bị mất dấu ("Sua Anh va Video"), nếu so khớp cứng thì bấm nút sẽ im lặng.
    folded = _fold(want)
    if folded:
        for key in NAV_ORDER:
            for cand in ([NAV_LABELS[key][l] for l in ("vi", "en", "zh")]
                         + list(NAV_LEGACY.get(key, ()))
                         + [nav_label(key, l) for l in LANGS]):
                if _fold(norm_nav(cand)) == folded:
                    return key
    return ""


NAV_TEXTS = tuple({norm_nav(v) for key in NAV_ORDER
                   for v in list(NAV_LABELS[key].values()) + list(NAV_LEGACY[key])
                   + [nav_label(key, l) for l in LANGS]})


def kb_nav(lang: str = "vi") -> ReplyKeyboardMarkup:
    """Lưới nút luôn hiện ở đáy khung chat (thay cho bàn phím gõ).

    Hàng 1: Kênh · GAMES · TOOL
    Hàng 2: Nhóm · Sửa Ảnh và Video · Âm nhạc
    Hàng 3: Nhóm của tôi · (trống) · (trống)
    """
    lb = nav_labels(lang)
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(lb[0]), KeyboardButton(lb[1]), KeyboardButton(lb[2])],
            [KeyboardButton(lb[3]), KeyboardButton(lb[4]), KeyboardButton(lb[5])],
            [KeyboardButton(lb[6]), KeyboardButton(NAV_BLANK), KeyboardButton(NAV_BLANK2)],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder=" · ".join(lb[:6]),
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
