
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
from i18n import t, LANG_LABEL, LANGS


def kb_main(lang: str, daily_claimed: bool = False) -> M:
    b = lambda k, d: B(t(lang, k), callback_data=d)
    return M([
        [b("btn.invite", "m:invite"), b("btn.points", "m:points")],
        [b("btn.topup", "m:topup"),
         b("btn.daily_done", "m:daily") if daily_claimed
         else b("btn.daily", "m:daily")],
        [b("btn.newchat", "m:newchat"), b("btn.lang", "m:lang")],
        [b("btn.feedback", "m:feedback")],
        [b("btn.wipe", "m:wipe")],
    ])


def kb_daily(lang: str, claimed: bool) -> M:
    if claimed:
        return M([[B(t(lang, "btn.back"), callback_data="m:main")]])
    return M([
        [B(t(lang, "btn.claim"), callback_data="act:daily:claim")],
        [B(t(lang, "btn.back"), callback_data="m:main")],
    ])


def kb_lang_current(lang: str) -> M:
    row = []
    for code in LANGS:
        mark = "✅ " if code == lang else ""
        row.append(B(mark + LANG_LABEL[code],
                     callback_data="noop" if code == lang else f"lang:set:{code}"))
    return M([row, [B(t(lang, "btn.back"), callback_data="m:main")]])


def kb_back(lang: str) -> M:
    return M([[B(t(lang, "btn.back"), callback_data="m:main")]])

