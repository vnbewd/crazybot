# -*- coding: utf-8 -*-
"""
fallback.py — lưới an toàn cuối cùng:
  · tin nhắn chữ bot không hiểu  → đoán tool gần nhất, gợi ý bấm luôn (không còn câu "không có tool như vậy")
  · câu hỏi kiểu "bot làm được gì" → liệt kê toàn bộ tool đang có
  · nút bấm cũ / không còn tồn tại → toast nhẹ, không quay mãi
  · lỗi bất ngờ                    → log lại + báo người dùng thân thiện
"""
import logging
import unicodedata

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.ext import ContextTypes

import db
from crazybot_tools import i18n as ti
from i18n import t

log = logging.getLogger(__name__)

# ── danh mục tool + từ khoá nhận diện (không dấu hay có dấu đều khớp) ──
TOOL_KEYS = ("vid", "img", "beauty", "music", "cap", "pdf", "qr", "txt",
             "calc", "date", "wheel", "quiz", "biz", "card")

HINTS = {
    "vid": ("video", "cat video", "ghep video", "noi video", "trim", "capcut", "sua video",
            "mp4", "gif", "phu de", "subtitle", "chu vao video", "tach nhac", "lay nhac",
            "am thanh", "am luong", "nen video", "toc do video", "xoat video", "quay video",
            "xem video", "khung doc", "9:16", "thumbnail", "anh dai dien video", "long tieng",
            "clip", "ghep", "ghep clip", "edit video", "sua clip", "tiktok", "reels", "story"),
    "img": ("anh", "hinh", "pic", "photo", "sua anh", "cat anh", "crop", "resize", "nen anh",
            "doi duoi", "png", "jpg", "jpeg", "webp", "avatar", "xoa phong", "lam net",
            "ghep anh", "so sanh anh", "chinh mau"),
    "beauty": ("lam dep", "trang diem", "makeup", "tuoi", "tre hoa", "mat muot", "da mat",
               "khuon mat", "chup chan dung", "portrait", "face"),
    "music": ("nhac", "bai hat", "mp3", "remix", "playlist", "nghe nhac", "loi bai hat"),
    "cap": ("caption", "chu thich", "hashtag", "viet caption", "mo ta anh"),
    "pdf": ("pdf", "ghep pdf", "tach pdf", "nen pdf", "pdf sang anh", "anh sang pdf",
            "word", "docx", "xoay pdf", "xoa trang pdf"),
    "qr": ("qr", "ma qr", "ma vach", "wifi", "chuyen khoan", "danh thiep", "vcard", "link"),
    "txt": ("van ban", "dem chu", "dem tu", "viet hoa", "chu thuong", "mat khau", "password",
            "so sanh doan van", "don khoang trang", "text"),
    "calc": ("lai suat", "vay", "tra gop", "lai kep", "luong", "tien dien", "xang",
             "chia tien", "tinh toan", "may tinh", "tinh tien"),
    "date": ("ngay", "thang", "nam", "tuoi", "dem nguoc", "countdown", "bao nhieu ngay",
             "khoang cach", "ky niem", "cong ngay"),
    "wheel": ("vong quay", "quay so", "chia doi", "boc tham", "random", "chon ngau nhien"),
    "quiz": ("quiz", "trac nghiem", "do vui", "cau do", "kiem tra kien thuc"),
    "biz": ("hoa don", "bao gia", "hop dong", "bien nhan", "tinh gia", "invoice", "quotation"),
    "card": ("thiep", "thiep chuc mung", "thiep moi", "card", "invitation"),
}

META_WORDS = ("bot lam duoc gi", "lam duoc gi", "co tool gi", "co gi", "danh sach tool",
              "help", "tro giup", "huong dan", "menu", "tool gi", "nhung gi", "chuc nang")


def _norm(text: str) -> str:
    """Bỏ dấu tiếng Việt + hạ chữ thường để so khớp thoải mái."""
    text = (text or "").lower()
    text = text.replace("đ", "d")
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(text.split())


def guess_tools(raw: str, limit: int = 3) -> list[str]:
    """Đoán tool người dùng đang cần dựa trên từ khoá trong câu."""
    q = _norm(raw)
    if not q:
        return []
    score: dict[str, int] = {}
    for key, words in HINTS.items():
        for w in words:
            if " " in w or len(w) > 3:
                if w in q:
                    score[key] = score.get(key, 0) + (3 if len(w) > 5 else 2)
            elif f" {w} " in f" {q} ":
                score[key] = score.get(key, 0) + 1
    best = sorted(score.items(), key=lambda kv: kv[1], reverse=True)
    return [k for k, v in best[:limit] if v > 0]


TOOLS_HOME_CB = "tl|core|home|"   # màn hình gốc của bộ công cụ


def tname(lang: str, key: str) -> str:
    """Tên tool nằm trong bộ i18n của crazybot_tools."""
    try:
        return ti.t(lang, f"tool.{key}.name")
    except Exception:
        return key


def _btn(lang: str, key: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(tname(lang, key), callback_data=f"tl|{key}|menu|")


async def on_unknown_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Chữ bot không hiểu → gợi ý tool gần nhất, không bao giờ im lặng."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not msg.text:
        return
    if update.effective_chat.type != ChatType.PRIVATE:
        return

    lang = db.get_lang(user.id)
    text = (msg.text or "").strip()
    norm = _norm(text)

    rows: list[list[InlineKeyboardButton]] = []

    # 1) hỏi bot làm được gì → liệt kê toàn bộ tool
    if any(w in norm for w in META_WORDS):
        names = " · ".join(tname(lang, k) for k in TOOL_KEYS)
        body = f"{t(lang, 'fallback.catalog_title')}\n\n{names}\n\n{t(lang, 'fallback.catalog_hint')}"
        rows = [[InlineKeyboardButton(t(lang, "fallback.open_tools"), callback_data=TOOLS_HOME_CB)],
                [InlineKeyboardButton(t(lang, "fallback.open_menu"), callback_data="m:main")]]
        await msg.reply_text(body, reply_markup=InlineKeyboardMarkup(rows),
                             parse_mode=ParseMode.MARKDOWN)
        return

    # 2) đoán tool gần nhất
    keys = guess_tools(text)
    if keys:
        head = f"{t(lang, 'fallback.smart_title')}\n\n{t(lang, 'fallback.smart_hint')}"
        pairs = [_btn(lang, k) for k in keys]
        rows = [[p] for p in pairs]
        rows.append([InlineKeyboardButton(t(lang, "fallback.open_tools"), callback_data=TOOLS_HOME_CB)])
        await msg.reply_text(head, reply_markup=InlineKeyboardMarkup(rows),
                             parse_mode=ParseMode.MARKDOWN)
        return

    # 3) không đoán được gì → vẫn mở đường, đưa mấy tool dùng nhiều nhất
    popular = ("vid", "img", "pdf", "qr")
    rows = [[_btn(lang, k)] for k in popular]
    rows.append([InlineKeyboardButton(t(lang, "fallback.open_tools"), callback_data=TOOLS_HOME_CB)])
    rows.append([InlineKeyboardButton(t(lang, "fallback.open_menu"), callback_data="m:main")])
    await msg.reply_text(
        f"{t(lang, 'fallback.no_tool')}\n\n{t(lang, 'fallback.popular')}",
        reply_markup=InlineKeyboardMarkup(rows),
        parse_mode=ParseMode.MARKDOWN)


async def on_unknown_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Nút cũ (sau khi bot cập nhật) → báo nhẹ rồi mở lại menu."""
    q = update.callback_query
    if not q:
        return
    lang = db.get_lang(q.from_user.id)
    await q.answer(t(lang, "toast.stale_button"), show_alert=False)


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    """Không để người dùng nhìn màn hình đứng: log đầy đủ, báo một câu ngắn."""
    log.exception("Lỗi không lường trước", exc_info=ctx.error)

    if not isinstance(update, Update):
        return
    lang = db.get_lang(update.effective_user.id) if update.effective_user else "vi"
    note = t(lang, "error.generic")

    try:
        if update.callback_query:
            await update.callback_query.answer(note, show_alert=True)
        elif update.effective_message:
            await update.effective_message.reply_text(note)
    except Exception:
        log.debug("không gửi được thông báo lỗi tới người dùng")
