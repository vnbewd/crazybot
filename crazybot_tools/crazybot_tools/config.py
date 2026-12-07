# -*- coding: utf-8 -*-
from __future__ import annotations

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
TMP_DIR = os.path.join(BASE_DIR, "._tmp")
MUSIC_DIR = os.path.join(BASE_DIR, "._music")
DB_PATH = os.path.join(BASE_DIR, "crazytop_tools.sqlite3")
MUSIC_PLAYLIST_FILE = os.path.join(DATA_DIR, "music.json")

DEFAULT_LANG: str = (
    os.getenv("CTOOLS_DEFAULT_LANG") or os.getenv("DEFAULT_LANG") or "vi"
).strip().lower()
SUPPORTED_LANGS: tuple[str, ...] = ("vi", "en", "zh")

# Giới hạn gửi tin nhắn & file
MAX_TEXT_SEND: int = int(os.getenv("CTOOLS_MAX_TEXT_SEND") or "4000")
MAX_MB: int = int(os.getenv("CTOOLS_MAX_MB") or "48")
STATE_TTL_SEC: int = int(os.getenv("CTOOLS_STATE_TTL_SEC") or "1800")
MAX_PLAYLIST_ITEMS: int = int(os.getenv("CTOOLS_MAX_PLAYLIST_ITEMS") or "30")

# Thứ tự & icon nhóm công cụ
GROUP_ORDER: tuple[str, ...] = ("A", "B", "C", "D", "E")
GROUP_EMOJI: dict[str, str] = {
    "A": "🎬",
    "B": "📄",
    "C": "🧰",
    "D": "🎯",
    "E": "✨",
}

# Mini App chỉnh ảnh (mở trong chat riêng với bot)
PHOTO_WEBAPP_URL: str = (
    os.getenv("PHOTO_WEBAPP_URL") or "https://photostudio-vn92.web.zaka.live/"
).strip()

# Cấu hình chỉnh ảnh / làm đẹp
CTOOLS_BEAUTY_PREVIEW: int = int(os.getenv("CTOOLS_BEAUTY_PREVIEW") or "1024")
CTOOLS_BEAUTY_FULL: int = int(os.getenv("CTOOLS_BEAUTY_FULL") or "1600")
CTOOLS_BEAUTY_IN: int = int(os.getenv("CTOOLS_BEAUTY_IN") or "3000")

# Cấu hình nghe nhạc / tải audio
CTOOLS_MUSIC_QUALITY: int = int(os.getenv("CTOOLS_MUSIC_QUALITY") or "192")
CTOOLS_MUSIC_MAX_SEC: int = int(os.getenv("CTOOLS_MUSIC_MAX_SEC") or "7200")
CTOOLS_MUSIC_CACHE_MB: int = int(os.getenv("CTOOLS_MUSIC_CACHE_MB") or "1200")
CTOOLS_YT_COOKIES: str = (os.getenv("CTOOLS_YT_COOKIES") or "").strip()

# Cấu hình sửa video
CTOOLS_VIDEO_MAX_SEC: int = int(os.getenv("CTOOLS_VIDEO_MAX_SEC") or "300")
CTOOLS_VIDEO_OUT_MB: int = int(os.getenv("CTOOLS_VIDEO_OUT_MB") or "45")