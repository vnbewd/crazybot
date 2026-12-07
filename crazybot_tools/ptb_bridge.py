# -*- coding: utf-8 -*-
from __future__ import annotations

import asyncio
import logging
from typing import Callable, Optional

from telegram import (InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardRemove, Update,
                      WebAppInfo)
from telegram.ext import (Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from crazybot_tools import install

log = logging.getLogger("crazybot.tools")


class _FakeUser:
    def __init__(self, user_id: int, username: str = "", first_name: str = ""):
        self.id = user_id
        self.username = username
        self.first_name = first_name


class _FakeChat:
    def __init__(self, chat_id: int, chat_type: str = "private"):
        self.id = chat_id
        self.type = chat_type


class _FakeMessage:
    """Tin nhắn giả để bộ tool (kiểu telebot) đọc được tin thật của PTB."""

    def __init__(self, message_id: int, chat_id: int, user_id: int, text: str = "",
                 src=None, chat_type: str = "private"):
        self.message_id = message_id
        self.chat = _FakeChat(chat_id, chat_type)
        self.from_user = _FakeUser(user_id)
        self.text = text
        self.caption = getattr(src, "caption", None) if src is not None else None
        # ⚠️ Bắt buộc copy: bộ tool cần .document/.photo/.audio/.voice để tải file
        self.document = getattr(src, "document", None) if src is not None else None
        self.photo = getattr(src, "photo", None) if src is not None else None
        self.audio = getattr(src, "audio", None) if src is not None else None
        self.voice = getattr(src, "voice", None) if src is not None else None
        self.video = getattr(src, "video", None) if src is not None else None


class _FakeFile:
    """Kết quả get_file của telebot: chỉ cần file_path + file_size."""

    def __init__(self, file_path: str, file_size: int = 0):
        self.file_path = file_path
        self.file_size = file_size
        self.file_id = ""


class _FakeCallbackQuery:
    def __init__(self, cq_id: str, from_user, message, data: str):
        self.id = cq_id
        self.from_user = from_user
        self.message = message
        self.data = data


def _to_ptb_markup(markup):
    if not markup:
        return None
    keyboard = getattr(markup, "keyboard", None)
    if not keyboard:
        return None
    rows = []
    for row in keyboard:
        ptb_row = []
        for btn in row:
            text = getattr(btn, "text", "")
            cb = getattr(btn, "callback_data", None)
            url = getattr(btn, "url", None)
            wa = getattr(btn, "web_app", None)
            if cb:
                ptb_row.append(InlineKeyboardButton(text=text, callback_data=cb))
            elif wa:
                if isinstance(wa, dict):
                    wa_url = wa.get("url") or ""
                elif isinstance(wa, str):
                    wa_url = wa
                else:
                    wa_url = getattr(wa, "url", "") or ""
                if wa_url:
                    ptb_row.append(InlineKeyboardButton(text=text, web_app=WebAppInfo(url=wa_url)))
            elif url:
                ptb_row.append(InlineKeyboardButton(text=text, url=url))
        if ptb_row:
            rows.append(ptb_row)
    return InlineKeyboardMarkup(rows) if rows else None


def _norm_cmds(cmds) -> set[str]:
    if not cmds:
        return set()
    if isinstance(cmds, str):
        cmds = [cmds]
    out = set()
    for c in cmds:
        s = str(c).strip().lstrip("/").lower()
        if s:
            out.add(s)
    return out


class CrazyBotPTBAdapter:
    """Cau noi giup crazybot_tools (telebot style) chay tren python-telegram-bot."""

    def __init__(self, app: Application, brand_name: str = "crazybot", llm: Optional[Callable] = None):
        self.app = app
        self.brand_name = brand_name
        self.message_handlers = []
        self.callback_handlers = []
        self._nav: dict[int, bool] = {}      # chat_id -> hàng nút dưới ô nhập đang hiện?
        self.kit = install(self, brand_name=brand_name, llm=llm)
        self._register_kit_handlers()

    def message_handler(self, commands=None, content_types=None, func=None):
        def deco(fn):
            self.message_handlers.append((commands, content_types, func, fn))
            return fn
        return deco

    def callback_query_handler(self, func=None):
        def deco(fn):
            self.callback_handlers.append((func, fn))
            return fn
        return deco

    def send_message(self, chat_id, text, reply_markup=None, parse_mode=None, **kwargs):
        ptb_markup = _to_ptb_markup(reply_markup)
        self.app.create_task(
            self.app.bot.send_message(
                chat_id=chat_id,
                text=text,
                reply_markup=ptb_markup,
                parse_mode=parse_mode,
            )
        )

    def edit_message_text(self, text, chat_id, message_id, reply_markup=None, parse_mode=None, **kwargs):
        ptb_markup = _to_ptb_markup(reply_markup)
        self.app.create_task(
            self.app.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=ptb_markup,
                parse_mode=parse_mode,
            )
        )

    def answer_callback_query(self, callback_query_id, text=None, show_alert=False, **kwargs):
        self.app.create_task(
            self.app.bot.answer_callback_query(
                callback_query_id=callback_query_id,
                text=text,
                show_alert=show_alert,
            )
        )

    # ───────── hàng nút ☰ MENU · 🎮 GAMES · 🛠 TOOLS dưới ô nhập ─────────
    def set_nav_keyboard(self, chat_id, show: bool = True) -> None:
        """Ẩn / hiện hàng nút dưới ô nhập (chỉ chat riêng).

        Telegram chỉ đổi ReplyKeyboard bằng MỘT tin nhắn có reply_markup, mà màn hình
        của bộ công cụ lại đang mang inline keyboard (1 tin chỉ chứa được 1 loại).
        Cách chạy: gửi 1 tin "chớp" mang bàn phím mới rồi xoá ngay — bàn phím vẫn
        đổi theo, chat không bị rác. Gọi lặp thì bỏ qua nhờ nhớ trạng thái.
        """
        try:
            chat_id = int(chat_id)
        except (TypeError, ValueError):
            return
        if self._nav.get(chat_id, True) == show:
            return
        self._nav[chat_id] = show
        try:
            self.app.create_task(self._flash_nav(chat_id, show))
        except Exception:
            self._nav.pop(chat_id, None)
            log.exception("set_nav_keyboard")

    async def _flash_nav(self, chat_id: int, show: bool) -> None:
        markup = None
        if show:
            try:
                from keyboards import kb_nav
                markup = _to_ptb_markup(kb_nav())
            except Exception:
                markup = None
            if markup is None:          # không dựng được bàn phím thì thôi
                return
        else:
            markup = ReplyKeyboardRemove()
        try:
            sent = await self.app.bot.send_message(
                chat_id=chat_id, text="·", reply_markup=markup,
                disable_notification=True)
        except Exception as e:
            log.debug("khong doi duoc ban phim duoi o nhap: %s", e)
            return
        await asyncio.sleep(0.7)
        try:
            await self.app.bot.delete_message(chat_id=chat_id,
                                              message_id=sent.message_id)
        except Exception:
            pass

    def send_photo(self, chat_id, photo, caption=None, reply_markup=None, **kwargs):
        ptb_markup = _to_ptb_markup(reply_markup)
        self.app.create_task(
            self.app.bot.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=caption,
                reply_markup=ptb_markup,
            )
        )

    def send_document(self, chat_id, document, caption=None, reply_markup=None, **kwargs):
        ptb_markup = _to_ptb_markup(reply_markup)
        self.app.create_task(
            self.app.bot.send_document(
                chat_id=chat_id,
                document=document,
                caption=caption,
                reply_markup=ptb_markup,
            )
        )

    def send_audio(self, chat_id, audio, caption=None, reply_markup=None,
                   title=None, performer=None, duration=None, thumb=None,
                   filename=None, **kwargs):
        """Gửi file nhạc dạng audio (trình phát Telegram: nghe nền, tắt màn hình vẫn chạy)."""
        ptb_markup = _to_ptb_markup(reply_markup)
        thumb_arg = thumb
        if thumb is not None:
            try:
                from telegram import InputFile
                if isinstance(thumb, (bytes, bytearray)):
                    thumb_arg = InputFile(bytes(thumb), filename="thumb.jpg")
            except Exception:
                thumb_arg = None
        kwargs = dict(chat_id=chat_id, audio=audio, caption=caption,
                      reply_markup=ptb_markup, title=title, performer=performer,
                      duration=int(duration) if duration else None,
                      thumbnail=thumb_arg)
        if filename:
            kwargs["filename"] = filename
        self.app.create_task(self.app.bot.send_audio(**kwargs))

    def send_voice(self, chat_id, voice, caption=None, reply_markup=None, **kwargs):
        ptb_markup = _to_ptb_markup(reply_markup)
        self.app.create_task(self.app.bot.send_voice(
            chat_id=chat_id, voice=voice, caption=caption, reply_markup=ptb_markup))

    def delete_message(self, chat_id, message_id):
        self.app.create_task(self.app.bot.delete_message(
            chat_id=chat_id, message_id=message_id))

    def reply_to(self, message, text, reply_markup=None, parse_mode=None, **kwargs):
        chat_id = getattr(getattr(message, "chat", None), "id", None)
        if chat_id is not None:
            self.send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)

    # ─────────── tải file người dùng gửi ───────────
    # Bộ tool chạy kiểu đồng bộ (telebot), nên gọi thẳng Bot API bằng urllib
    # thay vì chờ vòng lặp async — nếu không sẽ kẹt vòng lặp của PTB.
    def _token(self) -> str:
        bot = self.app.bot
        token = getattr(bot, "token", None) or getattr(bot, "_token", None) or ""
        return str(token)

    def _api(self, method: str, **params) -> dict:
        from urllib.parse import urlencode
        from urllib.request import urlopen
        import json

        token = self._token()
        if not token:
            raise RuntimeError("Không lấy được token bot")
        url = f"https://api.telegram.org/bot{token}/{method}?{urlencode(params)}"
        with urlopen(url, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        if not data.get("ok"):
            raise RuntimeError(data.get("description") or "Telegram API lỗi")
        return data["result"]

    def get_file(self, file_id):
        info = self._api("getFile", file_id=file_id)
        return _FakeFile(info.get("file_path", ""), int(info.get("file_size") or 0))

    def download_file(self, file_path):
        from urllib.request import urlopen

        token = self._token()
        url = f"https://api.telegram.org/file/bot{token}/{file_path}"
        with urlopen(url, timeout=120) as r:
            return r.read()

    def _register_kit_handlers(self):
        if self.kit is not None and hasattr(self.kit, "setup") and callable(self.kit.setup):
            self.kit.setup()

        log.info("Da dang ky crazybot_tools: %s message_handlers, %s callback_handlers",
                 len(self.message_handlers), len(self.callback_handlers))

        self.app.add_handler(CommandHandler("tools", self._cmd_tools))
        self.app.add_handler(CommandHandler("congcu", self._cmd_tools))
        self.app.add_handler(CommandHandler("ngonngu", self._cmd_lang))
        self.app.add_handler(CommandHandler("language", self._cmd_lang))
        self.app.add_handler(CommandHandler("huy", self._cmd_cancel))
        self.app.add_handler(CommandHandler("cancel", self._cmd_cancel))
        self.app.add_handler(CallbackQueryHandler(self._on_callback, pattern=r"^tl\|"))
        # ⚠️ Trước đây chỉ có ^tl\| nên nút "🛠 Công cụ" (m:tools) bấm không phản hồi.
        self.app.add_handler(CallbackQueryHandler(
            self._on_callback, pattern=r"^m:(tools|congcu)$"))
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_text))
        # ⚠️ Thiếu cái này thì mọi tool cần file (PDF, ảnh, QR...) không nhận được gì.
        self.app.add_handler(MessageHandler(
            filters.PHOTO | filters.Document.ALL | filters.AUDIO | filters.VOICE
            | filters.VIDEO | filters.ANIMATION,
            self._on_media))
        # Mini App gửi tham số chỉnh ảnh về bot (Telegram.WebApp.sendData)
        self.app.add_handler(MessageHandler(
            filters.StatusUpdate.WEB_APP_DATA, self._on_webapp))

    def _make_fake_msg(self, update: Update, text: str = ""):
        msg = update.effective_message
        user = update.effective_user
        chat = update.effective_chat
        return _FakeMessage(
            message_id=msg.message_id if msg else 0,
            chat_id=chat.id if chat else 0,
            user_id=user.id if user else 0,
            text=text or (msg.text if msg and msg.text else "") or (msg.caption if msg else ""),
            src=msg,
            chat_type=(chat.type if chat else "private"),
        )

    def _dispatch_command(self, fake_msg: _FakeMessage, target_names: set[str]) -> bool:
        for cmds, _, pred, fn in self.message_handlers:
            norm = _norm_cmds(cmds)
            if norm & target_names:
                try:
                    if pred is None or pred(fake_msg):
                        fn(fake_msg)
                        return True
                except Exception as e:
                    log.exception("Loi khi chay command %s: %s", target_names, e)
        for _, _, pred, fn in self.message_handlers:
            if pred is not None:
                try:
                    if pred(fake_msg):
                        fn(fake_msg)
                        return True
                except Exception as e:
                    log.exception("Loi khi chay predicate command %s: %s", target_names, e)
        return False

    async def _cmd_tools(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        log.info("Đã nhận /tools, số handler: %s", len(self.message_handlers))
        fake_msg = self._make_fake_msg(update, "/tools")
        matched = self._dispatch_command(fake_msg, {"tools", "congcu"})
        log.info("Ket qua khop handler /tools: %s", matched)

    async def _cmd_lang(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        fake_msg = self._make_fake_msg(update, "/ngonngu")
        self._dispatch_command(fake_msg, {"ngonngu", "language"})

    async def _cmd_cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        fake_msg = self._make_fake_msg(update, "/huy")
        self._dispatch_command(fake_msg, {"huy", "cancel"})

    async def _on_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        cq = update.callback_query
        if not cq:
            return
        user = update.effective_user
        msg = cq.message
        fake_user = _FakeUser(
            user_id=user.id if user else 0,
            username=(user.username or "") if user else "",
            first_name=(user.first_name or "") if user else "",
        )
        fake_msg = _FakeMessage(
            message_id=msg.message_id if msg else 0,
            chat_id=msg.chat.id if msg and msg.chat else 0,
            user_id=user.id if user else 0,
            text=msg.text if msg and msg.text else "",
            src=msg,
            chat_type=(msg.chat.type if msg and msg.chat else "private"),
        )
        fake_cq = _FakeCallbackQuery(cq.id, fake_user, fake_msg, cq.data or "")
        for pred, fn in self.callback_handlers:
            try:
                if pred is None or pred(fake_cq):
                    fn(fake_cq)
                    return
            except Exception as e:
                log.exception("Loi xu ly callback crazybot_tools: %s", e)

    async def _dispatch_message(self, fake_msg: _FakeMessage) -> bool:
        for _, _, pred, fn in self.message_handlers:
            try:
                if pred is not None and pred(fake_msg):
                    fn(fake_msg)
                    return True
            except Exception as e:
                log.exception("Loi xu ly tin nhan crazybot_tools: %s", e)
        return False

    async def _on_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        msg = update.effective_message
        if not msg or not msg.text:
            return
        if await self._dispatch_message(self._make_fake_msg(update, msg.text)):
            # bộ tool đã xử lý → chặn handler phía sau để không trả lời 2 lần
            raise ApplicationHandlerStop

    async def _on_webapp(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Dữ liệu trả về từ Mini App → chuyển cho tool tương ứng."""
        msg = update.effective_message
        if not msg:
            return
        if self.kit is not None and self.kit.handle_webapp(self._make_fake_msg(update, "")):
            raise ApplicationHandlerStop

    async def _on_media(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Ảnh / file / ghi âm → chuyển cho bộ tool khi người dùng đang ở giữa luồng."""
        msg = update.effective_message
        if not msg:
            return
        if await self._dispatch_message(self._make_fake_msg(update, msg.caption or "")):
            raise ApplicationHandlerStop


def attach_to_crazybot(app: Application, brand_name: str = "crazybot", llm: Optional[Callable] = None) -> CrazyBotPTBAdapter:
    adapter = CrazyBotPTBAdapter(app=app, brand_name=brand_name, llm=llm)
    # để handler khác (xoá phiên, trò chuyện mới) xoá được state của bộ tool
    try:
        app.bot_data["ct_kit"] = adapter.kit
    except Exception:
        pass
    return adapter