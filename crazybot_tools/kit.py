# -*- coding: utf-8 -*-
"""
kit.py — "bộ khung" nối các tool vào bot.

Bot của bạn chỉ cần 3 dòng:

    from crazytop_tools import Kit
    kit = Kit(bot).install()
    # xong. gõ /tools để thấy menu

Kit lo: menu, ngôn ngữ, router callback, phiên chờ nhập, tải file, gửi file, bắt lỗi.
Mỗi tool chỉ lo đúng việc của nó.
"""
from __future__ import annotations

import inspect
import logging
import os
import re
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from telebot import types

from . import config, i18n, ui
from .store import Store
from .utils.fmt import chunk

try:  # telebot ≥ 4.4
    from telebot.handler_backends import ContinueHandling
except Exception:  # pragma: no cover
    class ContinueHandling:  # type: ignore
        pass

log = logging.getLogger("crazytop_tools")


class ToolError(Exception):
    """Lỗi "có thể nói với người dùng" — tool ném cái này, Kit dịch ra câu thân thiện."""

    def __init__(self, key: str, **kw: Any):
        super().__init__(key)
        self.key = key
        self.kw = kw


@dataclass
class Tool:
    key: str
    group: str
    emoji: str
    name_key: str
    desc_key: str
    menu: Callable  # menu(kit, call)


def _now() -> float:
    return time.time()


class Kit:
    def __init__(
        self,
        bot,
        db_path: str | None = None,
        llm: Optional[Callable[..., str]] = None,
        admin_ids: Optional[list[int]] = None,
        default_lang: str | None = None,
        tmp_dir: str | None = None,
        brand_name: str = "CrazyTop",
    ):
        self.bot = bot
        self.store = Store(db_path or config.DB_PATH)
        self.llm = llm
        self.admin_ids = {int(x) for x in (admin_ids or [])}
        self.default_lang = i18n.normalize(default_lang or config.DEFAULT_LANG)
        self.tmp_dir = tmp_dir or config.TMP_DIR
        self.brand_name = brand_name
        os.makedirs(self.tmp_dir, exist_ok=True)

        self.tools: dict[str, Tool] = {}
        self._cbs: dict[tuple[str, str], Callable] = {}
        self._steps: dict[str, Callable] = {}
        self._webapps: list[Callable] = []
        self._installed = False
        self._recent: dict[str, float] = {}

    # ═══════════════════════════ cài đặt ═══════════════════════════
    def install(self, claim_menu: bool = True) -> "Kit":
        """
        Gắn handler vào bot. Gọi MỘT lần, sau khi đã tạo bot.

        claim_menu=True: bắt luôn nút "🛠 Công cụ" (m:tools) của menu CrazyTop cũ.
        """
        if self._installed:
            return self
        b = self.bot

        b.callback_query_handler(func=lambda c: bool(c.data) and c.data.startswith(config.CB_PREFIX))(
            self._on_callback
        )
        b.message_handler(commands=["tools", "congcu"])(self._cmd_tools)
        b.message_handler(commands=["ngonngu", "language"])(self._cmd_lang)
        b.message_handler(commands=["huy", "cancel"])(self._cmd_cancel)
        b.message_handler(func=self._has_state,
                          content_types=["text", "photo", "document", "audio", "voice"])(self._on_input)

        if claim_menu:
            b.callback_query_handler(func=lambda c: c.data in ("m:tools", "m:congcu"))(self._on_menu_click)
        # Nút ❌ Đóng của bộ tool: xoá tin nhắn cho gọn
        b.callback_query_handler(func=lambda c: c.data == "m:close")(self._on_close)

        self._installed = True
        self.store.purge_old_states(config.STATE_TTL_SEC)
        log.info("crazytop_tools: đã gắn %d tool", len(self.tools))
        return self

    def add_tool(self, tool: Tool) -> None:
        self.tools[tool.key] = tool

    def add_cb(self, tool_key: str, action: str, fn: Callable) -> None:
        if self._wants_payload(fn):
            self._cbs[(tool_key, action)] = fn
        else:
            self._cbs[(tool_key, action)] = lambda k, c, p: fn(k, c)

    @staticmethod
    def _wants_payload(fn: Callable) -> bool:
        """Handler nhận payload không? menu(kit, call) hay menu(kit, call, payload)."""
        try:
            params = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            return True
        pos = [p for p in params.values()
               if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        if any(p.kind == p.VAR_POSITIONAL for p in params.values()):
            return True
        return len(pos) >= 3

    def add_step(self, step: str, fn: Callable) -> None:
        self._steps[step] = fn

    def add_webapp(self, fn: Callable) -> None:
        """fn(kit, msg) — nhận dữ liệu Telegram.WebApp.sendData gửi về."""
        self._webapps.append(fn)

    def handle_webapp(self, m) -> bool:
        """Gọi khi có web_app_data. Trả True nếu có tool xử lý."""
        for fn in self._webapps:
            try:
                if fn(self, m):
                    return True
            except Exception:
                log.exception("web_app_data lỗi")
        return False

    # ═══════════════════════════ ngôn ngữ ══════════════════════════
    def lang(self, user_id: int) -> str:
        return i18n.normalize(self.store.get_lang(user_id) or self.default_lang)

    def set_lang(self, user_id: int, lang: str) -> None:
        self.store.set_lang(user_id, i18n.normalize(lang))

    def t(self, user_id, key: str, **kw) -> str:
        lang = i18n.normalize(user_id) if isinstance(user_id, str) else self.lang(int(user_id))
        return i18n.t(lang, key, **kw)

    # ═══════════════════════════ gửi tin ═══════════════════════════
    def _lang_of_chat(self, chat_id) -> str:
        try:
            return i18n.normalize(self.store.get_lang(int(chat_id)) or self.default_lang)
        except Exception:
            return i18n.normalize(self.default_lang)

    def send(self, chat_id: int, text: str, kb=None, parse_mode: str = "HTML") -> None:
        kb = ui.with_close(self._lang_of_chat(chat_id), kb)
        for part in chunk(text, config.MAX_TEXT_SEND):
            try:
                self.bot.send_message(chat_id, part, reply_markup=kb, parse_mode=parse_mode,
                                      disable_web_page_preview=True)
            except Exception:
                log.exception("send_message lỗi chat=%s", chat_id)

    def edit(self, call, text: str, kb=None, parse_mode: str = "HTML") -> None:
        """Sửa tin nhắn đang có; không sửa được (quá cũ / y hệt) thì gửi tin mới."""
        msg = getattr(call, "message", None)
        chat_id = msg.chat.id if msg else call.from_user.id
        kb = ui.with_close(self._lang_of_chat(chat_id), kb)
        if msg and getattr(msg, "text", None):
            try:
                self.bot.edit_message_text(
                    text, chat_id=chat_id, message_id=msg.message_id,
                    reply_markup=kb, parse_mode=parse_mode, disable_web_page_preview=True,
                )
                return
            except Exception:
                pass
        self.send(chat_id, text, kb, parse_mode)

    def toast(self, call, text: str | None = None, alert: bool = False) -> None:
        try:
            self.bot.answer_callback_query(call.id, text=text or None, show_alert=alert)
        except Exception:
            pass

    def send_file(self, chat_id: int, path: str, caption: str | None = None,
                  as_photo: bool = False, kb=None) -> None:
        """Gửi file rồi xoá. Ảnh ≤ 10MB gửi dạng photo cho đẹp, còn lại gửi document."""
        try:
            with open(path, "rb") as fh:
                if as_photo and path.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    try:
                        self.bot.send_photo(chat_id, fh, caption=caption, reply_markup=kb,
                                            parse_mode="HTML")
                        return
                    except Exception:
                        fh.seek(0)
                self.bot.send_document(chat_id, fh, caption=caption, reply_markup=kb,
                                       parse_mode="HTML")
        except Exception:
            log.exception("gửi file lỗi: %s", path)
            self.send(chat_id, i18n.t(self.default_lang, "err.send_file"))
        finally:
            self.safe_remove(path)

    # ═══════════════════════════ phiên nhập ════════════════════════
    def ask(self, target, step: str, text: str, kb=None, data: dict | None = None) -> None:
        chat_id, user_id = self._target(target)
        self.store.set_state(chat_id, user_id, step, data or {})
        self.send(chat_id, text, kb)

    def set_state(self, target, step: str, data: dict | None = None) -> None:
        chat_id, user_id = self._target(target)
        self.store.set_state(chat_id, user_id, step, data or {})

    def get_state(self, msg):
        return self.store.get_state(msg.chat.id, msg.from_user.id)

    def update_state(self, msg, data: dict) -> None:
        self.store.update_state_data(msg.chat.id, msg.from_user.id, data)

    def clear_state(self, chat_id: int, user_id: int) -> None:
        self.store.clear_state(chat_id, user_id)

    def handle_message(self, m) -> bool:
        """
        Gọi từ handler chat của bạn khi bot đã có handler bắt mọi tin nhắn.

            if kit.handle_message(message):
                return

        Trả True nếu tool vừa xử lý tin nhắn đó (đang ở giữa luồng nhập liệu).
        """
        if not getattr(m, "from_user", None):
            return False
        if self.store.get_state(m.chat.id, m.from_user.id) is None:
            return False
        self._on_input(m)
        return True

    def _has_state(self, m) -> bool:
        if not getattr(m, "from_user", None):
            return False
        st = self.store.get_state(m.chat.id, m.from_user.id)
        return st is not None

    def _on_input(self, m):
        text = (m.text or "").strip()
        if text.startswith("/"):          # lệnh thì nhường cho handler khác
            self.store.clear_state(m.chat.id, m.from_user.id)
            return ContinueHandling() if ContinueHandling else None

        st = self.store.get_state(m.chat.id, m.from_user.id)
        if not st:
            return
        step, data = st
        if _now() - float(data.get("_ts", 0)) > config.STATE_TTL_SEC:
            self.store.clear_state(m.chat.id, m.from_user.id)
            self.send(m.chat.id, self.t(m.from_user.id, "err.state_expired"))
            return
        fn = self._steps.get(step)
        if not fn:
            self.store.clear_state(m.chat.id, m.from_user.id)
            return
        try:
            fn(self, m, data)
        except ToolError as exc:
            self.send(m.chat.id, self.t(m.from_user.id, exc.key, **exc.kw))
        except Exception:
            log.exception("tool step lỗi: %s", step)
            self.store.clear_state(m.chat.id, m.from_user.id)
            self.send(m.chat.id, self.t(m.from_user.id, "err.generic"))

    # ═══════════════════════════ router ════════════════════════════
    def _on_callback(self, call):
        uid = call.from_user.id
        try:
            parts = (call.data or "").split("|", 3)
            while len(parts) < 4:
                parts.append("")
            _, tool_key, action, payload = parts[:4]

            if self._dup(uid, call.data) and not any(
                    tag in (call.data or "") for tag in ("|ans|", "|next|", "|finish|")):
                return self.toast(call)
            if tool_key == "core":
                return self._nav(call, action, payload)

            fn = self._cbs.get((tool_key, action))
            if not fn:
                return self.toast(call, self.t(uid, "err.unknown_action"))
            fn(self, call, payload)
        except ToolError as exc:
            self.toast(call, self.t(uid, exc.key, **exc.kw), alert=True)
        except Exception:
            log.exception("callback lỗi: %s", getattr(call, "data", ""))
            self.toast(call, self.t(uid, "err.generic"), alert=True)

    def _dup(self, uid: int, data: str) -> bool:
        """Bấm đúp cùng 1 nút trong 1,2 giây → bỏ qua lần 2."""
        key = f"{uid}:{data}"
        last = self._recent.get(key, 0)
        now = _now()
        self._recent[key] = now
        if now - last < 1.2:
            return True
        if len(self._recent) > 5000:
            self._recent = {k: v for k, v in self._recent.items() if now - v < 60}
        return False

    def _nav(self, call, action: str, payload: str):
        uid = call.from_user.id
        lang = self.lang(uid)

        if action == "home":
            return self.edit(call, self._home_text(lang), ui.kb_home(lang))

        if action == "grp":
            return self.edit(call, i18n.t(lang, f"group.{payload}.desc"),
                             ui.kb_group(lang, payload, self.tools_in(payload)))

        if action == "tool":
            tool = self.tools.get(payload)
            if not tool:
                return self.toast(call, i18n.t(lang, "err.unknown_action"))
            return tool.menu(self, call)

        if action == "langmenu":
            return self.edit(call, i18n.t(lang, "lang.title"), ui.kb_lang(lang))

        if action == "setlang":
            self.set_lang(uid, payload)
            lang = self.lang(uid)
            self.toast(call, i18n.t(lang, "lang.saved"))
            return self.edit(call, self._home_text(lang), ui.kb_home(lang))

        if action == "cancel":
            self.clear_state(call.message.chat.id if call.message else uid, uid)
            self.toast(call, i18n.t(lang, "state.cancelled"))
            return self.edit(call, self._home_text(lang), ui.kb_home(lang))

        return self.toast(call)

    def _home_text(self, lang: str) -> str:
        return i18n.t(lang, "home.text", brand=self.brand_name)

    def tools_in(self, group: str) -> list[Tool]:
        return [t for t in self.tools.values() if t.group == group]

    # ═══════════════════════════ lệnh ══════════════════════════════
    def _cmd_tools(self, m):
        lang = self.lang(m.from_user.id)
        self.clear_state(m.chat.id, m.from_user.id)
        self.send(m.chat.id, self._home_text(lang), ui.kb_home(lang))

    def _cmd_lang(self, m):
        lang = self.lang(m.from_user.id)
        self.send(m.chat.id, i18n.t(lang, "lang.title"), ui.kb_lang(lang))

    def _cmd_cancel(self, m):
        self.clear_state(m.chat.id, m.from_user.id)
        self.send(m.chat.id, self.t(m.from_user.id, "state.cancelled"))

    def _on_close(self, call):
        self.toast(call)
        try:
            self.bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            # xoá không được thì thay bằng một câu ngắn
            try:
                self.bot.edit_message_text("👌", chat_id=call.message.chat.id,
                                           message_id=call.message.message_id)
            except Exception:
                pass

    def _on_menu_click(self, call):
        uid = call.from_user.id
        lang = self.lang(uid)
        self.toast(call)
        self.edit(call, self._home_text(lang), ui.kb_home(lang))

    # ═══════════════════════════ tiện ích ══════════════════════════
    def nav_keyboard(self, chat, show: bool = True) -> None:
        """Ẩn / hiện hàng nút ☰ MENU · 🎮 GAMES · 🛠 TOOLS dưới ô nhập.

        Vào trong bộ công cụ thì ẩn đi (màn hình đã có nút riêng, đỡ trùng một hàng),
        về menu chính hoặc bấm ❌ Đóng thì hiện lại. Chỉ áp dụng cho chat riêng.
        """
        fn = getattr(self.bot, "set_nav_keyboard", None)
        if not callable(fn):
            return
        chat_id, chat_type = None, "private"
        try:
            if getattr(chat, "message", None) is not None:          # CallbackQuery
                chat_id = chat.message.chat.id
                chat_type = getattr(chat.message.chat, "type", "private")
            elif getattr(chat, "chat", None) is not None:           # Message
                chat_id = chat.chat.id
                chat_type = getattr(chat.chat, "type", "private")
            elif isinstance(chat, int):
                chat_id = chat
        except Exception:
            return
        if chat_id is None or chat_type != "private":
            return
        try:
            fn(chat_id, show)
        except Exception:
            log.exception("nav_keyboard")

    @staticmethod
    def _target(target) -> tuple[int, int]:
        if hasattr(target, "message") and target.message is not None:  # CallbackQuery
            return target.message.chat.id, target.from_user.id
        if hasattr(target, "chat"):  # Message
            return target.chat.id, target.from_user.id
        raise TypeError("target phải là Message hoặc CallbackQuery")

    def temp_path(self, suffix: str, prefix: str = "ct") -> str:
        name = f"{prefix}_{uuid.uuid4().hex[:10]}{suffix}"
        return os.path.join(self.tmp_dir, name)

    @staticmethod
    def safe_remove(path: str | None) -> None:
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    def download(self, msg) -> tuple[str, str]:
        """Tải file/ảnh người dùng gửi. Trả (đường dẫn tạm, tên gốc)."""
        file_id, name = None, ""
        if getattr(msg, "video", None):
            file_id = msg.video.file_id
            name = msg.video.file_name or "video.mp4"
        elif getattr(msg, "animation", None):
            file_id = msg.animation.file_id
            name = msg.animation.file_name or "anim.mp4"
        elif msg.document:
            file_id, name = msg.document.file_id, msg.document.file_name or "file"
        elif msg.photo:
            file_id, name = msg.photo[-1].file_id, "photo.jpg"
        elif msg.audio:
            file_id, name = msg.audio.file_id, msg.audio.file_name or "audio.mp3"
        elif msg.voice:
            file_id, name = msg.voice.file_id, "voice.ogg"
        if not file_id:
            raise ToolError("err.need_file")

        info = self.bot.get_file(file_id)
        size = getattr(info, "file_size", 0) or 0
        if size > config.MAX_MB * 1024 * 1024:
            raise ToolError("err.file_too_big", max=config.MAX_MB)

        raw = self.bot.download_file(info.file_path)
        ext = os.path.splitext(name)[1].lower() or ".bin"
        path = self.temp_path(ext)
        with open(path, "wb") as fh:
            fh.write(raw)
        return path, name

    def cleanup_dir(self) -> None:
        """Xoá file tạm cũ hơn 3 giờ (gọi lúc khởi động)."""
        cutoff = _now() - 3 * 3600
        try:
            for name in os.listdir(self.tmp_dir):
                path = os.path.join(self.tmp_dir, name)
                try:
                    if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                        os.remove(path)
                except OSError:
                    pass
        except OSError:
            pass

    # ═══════════════════════════ LLM (tuỳ chọn) ════════════════════
    def ask_llm(self, prompt: str, system: str = "", timeout: int = 60) -> str | None:
        """
        Gọi model nếu bạn truyền hàm llm vào Kit. Không có thì trả None
        (các tool đều có phương án chạy không cần AI).
        Hàm llm nhận (prompt, system) và trả str.
        """
        if not self.llm:
            return None
        try:
            return str(self.llm(prompt, system=system) or "").strip() or None
        except TypeError:
            try:
                return str(self.llm(prompt) or "").strip() or None
            except Exception:
                log.exception("llm lỗi")
                return None
        except Exception:
            log.exception("llm lỗi")
            return None
