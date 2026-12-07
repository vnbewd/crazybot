# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
from typing import Callable, Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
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
    def __init__(self, message_id: int, chat_id: int, user_id: int, text: str = ""):
        self.message_id = message_id
        self.chat = _FakeChat(chat_id)
        self.from_user = _FakeUser(user_id)
        self.text = text
        self.caption = None
        self.document = None
        self.photo = None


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
            if cb:
                ptb_row.append(InlineKeyboardButton(text=text, callback_data=cb))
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

    def reply_to(self, message, text, reply_markup=None, parse_mode=None, **kwargs):
        chat_id = getattr(getattr(message, "chat", None), "id", None)
        if chat_id is not None:
            self.send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)

    def get_file(self, file_id):
        raise RuntimeError("Vui long gui file/anh truc tiep de xu ly tren ban cau noi crazybot.")

    def download_file(self, file_path):
        raise RuntimeError("Vui long gui file/anh truc tiep de xu ly tren ban cau noi crazybot.")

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
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_text))

    def _make_fake_msg(self, update: Update, text: str = ""):
        msg = update.effective_message
        user = update.effective_user
        chat = update.effective_chat
        return _FakeMessage(
            message_id=msg.message_id if msg else 0,
            chat_id=chat.id if chat else 0,
            user_id=user.id if user else 0,
            text=text or (msg.text if msg and msg.text else ""),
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
        )
        fake_cq = _FakeCallbackQuery(cq.id, fake_user, fake_msg, cq.data or "")
        for pred, fn in self.callback_handlers:
            try:
                if pred is None or pred(fake_cq):
                    fn(fake_cq)
                    return
            except Exception as e:
                log.exception("Loi xu ly callback crazybot_tools: %s", e)

    async def _on_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        msg = update.effective_message
        if not msg or not msg.text:
            return
        fake_msg = self._make_fake_msg(update, msg.text)
        for _, _, pred, fn in self.message_handlers:
            try:
                if pred is not None and pred(fake_msg):
                    fn(fake_msg)
                    return
            except Exception as e:
                log.exception("Loi xu ly tin nhan crazybot_tools: %s", e)


def attach_to_crazybot(app: Application, brand_name: str = "crazybot", llm: Optional[Callable] = None) -> CrazyBotPTBAdapter:
    return CrazyBotPTBAdapter(app=app, brand_name=brand_name, llm=llm)