# -*- coding: utf-8 -*-
"""
games.py — mục 🎮 Games.

Nguồn dữ liệu: `games_catalog.json` ở gốc project. Thêm game mới = thêm 1 mục
vào file đó là bot tự hiện, không phải sửa code.

Game chạy dạng Telegram Mini App (WebApp) mở từ nút bấm, dùng chung
`config.GAMES_WEBAPP_URL`.
"""
import json
import logging
import os
import unicodedata

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M, Update, WebAppInfo
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import config, db
from i18n import t

log = logging.getLogger(__name__)

CATALOG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "games_catalog.json"
)


# ─────────────────────────── dữ liệu ───────────────────────────
def load_catalog() -> list[dict]:
    try:
        with open(CATALOG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except FileNotFoundError:
        log.warning("thiếu games_catalog.json")
        return []
    except Exception:
        log.exception("đọc games_catalog.json lỗi")
        return []


def norm(text: str) -> str:
    """Bỏ dấu tiếng Việt để tìm không cần gõ đúng dấu."""
    s = unicodedata.normalize("NFD", str(text).lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.replace("đ", "d")


def pick(value, lang: str):
    """Lấy chuỗi theo ngôn ngữ, thiếu thì rơi về tiếng Việt."""
    if isinstance(value, dict):
        return value.get(lang) or value.get("vi") or ""
    return value or ""


def _haystack(game: dict, lang: str) -> str:
    parts = [
        pick(game.get("name"), lang),
        pick(game.get("desc"), lang),
        pick(game.get("genre"), lang),
        " ".join(pick(game.get("modes"), lang) or []),
        " ".join(game.get("tags") or []),
        game.get("id", ""),
    ]
    return norm(" ".join(str(p) for p in parts))


def search_games(query: str, lang: str) -> list[dict]:
    catalog = load_catalog()
    q = norm(query).strip()
    if not q:
        return catalog
    words = [w for w in q.split() if w]
    out = []
    for g in catalog:
        hay_words = _haystack(g, lang).split()
        # khớp theo đầu từ để "ran" không dính "tran"/"trang"
        if all(any(hw.startswith(w) for hw in hay_words) for w in words):
            out.append(g)
    return out


# ─────────────────────────── url ───────────────────────────
def webapp_base() -> str:
    return (getattr(config, "GAMES_WEBAPP_URL", "") or "").rstrip("/")


def game_url(game: dict) -> str:
    path = game.get("url") or ""
    return webapp_base() + "/" + path.lstrip("/") if path else webapp_base()


def board_url(game: dict | None = None) -> str:
    path = (game or {}).get("board") or "#/board"
    return webapp_base() + "/" + path.lstrip("/")


def _open_btn(label: str, url: str):
    """Nút mở game: mặc định là Mini App; đặt GAMES_OPEN_MODE=url để mở bằng trình duyệt."""
    if (getattr(config, "GAMES_OPEN_MODE", "webapp") or "webapp").lower() == "url":
        return B(label, url=url)
    return B(label, web_app=WebAppInfo(url=url))


def _is_private(update: Update) -> bool:
    chat = update.effective_chat
    return bool(chat and chat.type == "private")


# ─────────────────────────── nội dung ───────────────────────────
def game_line(game: dict, lang: str) -> str:
    name = pick(game.get("name"), lang)
    genre = pick(game.get("genre"), lang)
    emoji = game.get("emoji") or "🎮"
    return f"{emoji} <b>{name}</b> · {genre}"


def games_text(lang: str) -> str:
    live = [g for g in load_catalog() if g.get("status") == "live"]
    soon = [g for g in load_catalog() if g.get("status") != "live"]
    lines = [t(lang, "screen.games.title"), "", t(lang, "screen.games.body")]

    if live:
        lines.append("")
        for g in live:
            lines.append(game_line(g, lang))
            lines.append(f"<i>{pick(g.get('desc'), lang)}</i>")

    if soon:
        names = ", ".join(pick(g.get("name"), lang) for g in soon)
        lines += ["", t(lang, "screen.games.soon", names=names)]

    return "\n".join(lines)


def detail_text(game: dict, lang: str) -> str:
    name = pick(game.get("name"), lang)
    genre = pick(game.get("genre"), lang)
    emoji = game.get("emoji") or "🎮"
    modes = pick(game.get("modes"), lang) or []
    lines = [
        f"{emoji} <b>{name}</b>",
        f"<i>{genre}</i>",
        "",
        pick(game.get("desc"), lang),
    ]
    if modes:
        lines += ["", t(lang, "screen.games.modes", modes=" · ".join(modes))]
    if game.get("status") != "live":
        lines += ["", t(lang, "screen.games.soon_one")]
    return "\n".join(lines)


def results_text(query: str, results: list[dict], lang: str) -> str:
    if not results:
        return t(lang, "screen.games.no_result", query=query)
    return t(lang, "screen.games.results", query=query, n=len(results))


# ─────────────────────────── bàn phím ───────────────────────────
def kb_games(lang: str) -> M:
    rows = []
    for g in load_catalog():
        if g.get("status") != "live":
            continue
        label = t(lang, "btn.game_play", name=pick(g.get("name"), lang),
                  emoji=g.get("emoji") or "🎮")
        rows.append([_open_btn(label, game_url(g))])
    rows.append([
        B(t(lang, "btn.game_search"), callback_data="gm:search"),
        _open_btn(t(lang, "btn.game_board"), board_url()),
    ])
    rows.append([B(t(lang, "btn.menu_close"), callback_data="m:close")])
    return M(rows)


def kb_results(lang: str, results: list[dict]) -> M:
    rows = [[B(f"{g.get('emoji') or '🎮'} {pick(g.get('name'), lang)}",
               callback_data=f"gm:g:{g['id']}")] for g in results[:8]]
    rows.append([
        B(t(lang, "btn.game_search"), callback_data="gm:search"),
        B(t(lang, "btn.back"), callback_data="gm:list"),
    ])
    return M(rows)


def kb_detail(lang: str, game: dict) -> M:
    rows = []
    if game.get("status") == "live":
        rows.append([_open_btn(t(lang, "btn.game_open"), game_url(game))])
        rows.append([_open_btn(t(lang, "btn.game_board"), board_url(game))])
    rows.append([
        B(t(lang, "btn.back"), callback_data="gm:list"),
        B(t(lang, "btn.menu_close"), callback_data="m:close"),
    ])
    return M(rows)


def kb_search_prompt(lang: str) -> M:
    return M([[B(t(lang, "btn.back"), callback_data="gm:list"),
               B(t(lang, "btn.menu_close"), callback_data="m:close")]])


# ─────────────────────────── handler ───────────────────────────
async def _edit(q, text: str, markup=None) -> None:
    await q.answer()
    try:
        await q.edit_message_text(text, reply_markup=markup, parse_mode=ParseMode.HTML)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("games edit: %s", e)


async def show_games(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    db.ensure_user(q.from_user)
    lang = db.get_lang(q.from_user.id)
    db.clear_state(q.from_user.id)
    if not _is_private(update):
        await q.answer(t(lang, "toast.games_private"), show_alert=True)
        return
    await _edit(q, games_text(lang), kb_games(lang))


async def cmd_games(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """/games [từ khoá] — mở mục Games hoặc tìm luôn."""
    u = update.effective_user
    db.ensure_user(u)
    lang = db.get_lang(u.id)
    if update.effective_chat.type != "private":
        await update.message.reply_text(t(lang, "toast.games_private"))
        return
    if ctx.args:
        query = " ".join(ctx.args)
        results = search_games(query, lang)
        await update.message.reply_text(
            results_text(query, results, lang),
            reply_markup=kb_results(lang, results),
            parse_mode=ParseMode.HTML)
        return
    await update.message.reply_text(games_text(lang), reply_markup=kb_games(lang),
                                    parse_mode=ParseMode.HTML)


async def start_search(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    db.ensure_user(q.from_user)
    lang = db.get_lang(q.from_user.id)
    db.set_state(q.from_user.id, "gm:search")
    await q.answer()
    try:
        await q.edit_message_text(t(lang, "screen.games.search_prompt"),
                                  reply_markup=kb_search_prompt(lang),
                                  parse_mode=ParseMode.HTML)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            log.warning("games search: %s", e)


async def handle_search_text(msg, ctx, user, lang: str, text: str):
    """Gọi từ handlers/states.py khi người dùng đang ở phiên tìm game."""
    results = search_games(text, lang)
    await msg.reply_text(results_text(text, results, lang),
                         reply_markup=kb_results(lang, results),
                         parse_mode=ParseMode.HTML)


async def game_detail(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    db.ensure_user(q.from_user)
    lang = db.get_lang(q.from_user.id)
    gid = q.data.split(":", 2)[2]
    game = next((g for g in load_catalog() if g.get("id") == gid), None)
    if not game:
        await q.answer(t(lang, "toast.stale_button"), show_alert=True)
        return
    await _edit(q, detail_text(game, lang), kb_detail(lang, game))
