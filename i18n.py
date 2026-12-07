# -*- coding: utf-8 -*-
import json, os

LANGS = ("vi", "en", "zh")
DEFAULT_LANG = "vi"
LANG_NAME = {"vi": "Vietnamese", "en": "English", "zh": "Simplified Chinese"}
LANG_LABEL = {"vi": "🇻🇳 Tiếng Việt", "en": "🇬🇧 English", "zh": "🇨🇳 中文"}

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locales")
_CACHE: dict[str, dict] = {}


def _load(lang: str) -> dict:
    if lang not in _CACHE:
        try:
            with open(os.path.join(_DIR, f"{lang}.json"), encoding="utf-8") as f:
                _CACHE[lang] = json.load(f)
        except FileNotFoundError:
            _CACHE[lang] = {}
    return _CACHE[lang]


def t(lang: str, key: str, **kw) -> str:
    if lang not in LANGS:
        lang = DEFAULT_LANG
    text = _load(lang).get(key) or _load(DEFAULT_LANG).get(key) or key
    if not kw:
        return text
    try:
        return text.format(**kw)
    except (KeyError, IndexError):
        return text        # thiếu biến thì trả nguyên câu, KHÔNG crash bot


def detect(tg_code: str | None) -> str:
    if not tg_code:
        return DEFAULT_LANG
    c = tg_code.lower()
    if c.startswith("vi"):
        return "vi"
    if c.startswith("en"):
        return "en"
    if c.startswith("zh"):
        return "zh"
    return DEFAULT_LANG