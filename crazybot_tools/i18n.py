# -*- coding: utf-8 -*-
"""
i18n.py — đọc locales/*.json, dịch theo ngôn ngữ của từng người dùng.

Sửa file .json xong không cần restart bot: file được đọc lại khi mtime đổi.
Rơi key: ngôn ngữ hiện tại → vi → chính tên key (để không bao giờ trắng màn hình).
"""
from __future__ import annotations

import json
import os
import threading
from typing import Any

from . import config

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locales")
_LOCK = threading.RLock()
_CACHE: dict[str, dict[str, str]] = {}
_MTIME: dict[str, float] = {}


def _load(lang: str) -> dict[str, str]:
    path = os.path.join(_DIR, f"{lang}.json")
    with _LOCK:
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            return {}
        if _CACHE.get(lang) is not None and _MTIME.get(lang) == mtime:
            return _CACHE[lang]
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = _CACHE.get(lang, {})
        _CACHE[lang] = data
        _MTIME[lang] = mtime
        return data


def normalize(lang: str | None) -> str:
    """'vi-VN', 'en-US', 'zh-hans' → 'vi' / 'en' / 'zh'."""
    if not lang:
        return config.DEFAULT_LANG
    short = str(lang).replace("_", "-").split("-")[0].strip().lower()
    return short if short in config.LANGS else config.DEFAULT_LANG


def t(lang: str, key: str, **kw: Any) -> str:
    lang = normalize(lang)
    text = _load(lang).get(key)
    if text is None:
        text = _load("vi").get(key)
    if text is None:
        return key
    if kw:
        try:
            return text.format(**kw)
        except (KeyError, IndexError, ValueError):
            return text
    return text


def keys(lang: str) -> set[str]:
    return set(_load(lang).keys())


def missing(lang: str) -> list[str]:
    """Key có ở vi nhưng thiếu ở lang — dùng cho selftest."""
    return sorted(keys("vi") - keys(lang))


def reload() -> None:
    with _LOCK:
        _CACHE.clear()
        _MTIME.clear()
