# -*- coding: utf-8 -*-
"""
config.py — mọi con số / đường dẫn của bộ tool gom về một chỗ.

Sửa ở đây, không sửa rải rác trong code.
"""
from __future__ import annotations

import os

# ─────────────────────────── ĐƯỜNG DẪN ───────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("CTOOLS_DB", os.path.join(BASE_DIR, "crazytop_tools.sqlite3"))
TMP_DIR = os.getenv("CTOOLS_TMP", os.path.join(BASE_DIR, "._tmp"))

# ─────────────────────────── NGÔN NGỮ ────────────────────────────
DEFAULT_LANG = "vi"
LANGS = ("vi", "en", "zh")
LANG_LABEL = {"vi": "🇻🇳 Tiếng Việt", "en": "🇬🇧 English", "zh": "🇨🇳 中文"}

# ─────────────────────────── ROUTER ──────────────────────────────
# callback_data luôn có dạng:  tl|<tool>|<action>|<payload>
CB_PREFIX = "tl|"

# Phiên chờ người dùng nhập (giây). Quá hạn thì bỏ phiên, không treo bot.
STATE_TTL_SEC = 1800

# ─────────────────────────── GIỚI HẠN FILE ───────────────────────
MAX_FILES = 20                     # số file tối đa 1 lượt ghép
MAX_MB = 20                        # Bot API: bot chỉ tải được file ≤ 20MB
MAX_TEXT_SEND = 3800               # ký tự tối đa gửi thẳng vào chat

# ─────────────────────── 🎨 ẢNH ĐẸP / 🎵 NHẠC ────────────────────
# Chỉnh ảnh: cạnh dài tối đa khi xem trước / khi lưu
BEAUTY_PREVIEW_SIDE = int(os.getenv("CTOOLS_BEAUTY_PREVIEW", "1024") or 1024)
BEAUTY_FULL_SIDE = int(os.getenv("CTOOLS_BEAUTY_FULL", "1600") or 1600)

# Nghe nhạc: thư mục tải tạm, chất lượng mặc định (128 / 192 / 320 kbps)
MUSIC_DIR = os.getenv("CTOOLS_MUSIC_DIR", "")
MUSIC_QUALITY = os.getenv("CTOOLS_MUSIC_QUALITY", "192")
MUSIC_MAX_SEC = int(os.getenv("CTOOLS_MUSIC_MAX_SEC", "7200") or 7200)
MAX_INPUT_LINES = 200              # dòng tối đa cho báo giá / danh sách

# ─────────────────────────── NHÓM TOOL ───────────────────────────
GROUP_ORDER = ("A", "B", "C", "D", "E")
GROUP_EMOJI = {"A": "🧰", "B": "🧮", "C": "📣", "D": "💼", "E": "✨"}

# ─────────────────────────── TÍNH TIỀN VIỆT NAM ──────────────────
# Giá điện EVN (bậc thang, đ/kWh) — giá tham khảo, sửa được ở đây.
ELECTRIC_TIERS = [
    (50, 1984),
    (100, 2050),
    (200, 2380),
    (300, 2998),
    (400, 3350),
    (float("inf"), 3460),
]
ELECTRIC_VAT = 0.08                # VAT 8%

# Bảo hiểm bắt buộc người lao động đóng (BHXH 8% + BHYT 1.5% + BHTN 1%)
INSURANCE_RATE = 0.105
# Giảm trừ gia cảnh (nghìn đồng)
PERSONAL_DEDUCTION = 11_000_000
DEPENDENT_DEDUCTION = 4_400_000

# Biểu thuế TNCN lũy tiến từng phần: (trần thu nhập tính thuế, thuế suất)
PIT_BRACKETS = [
    (5_000_000, 0.05),
    (10_000_000, 0.10),
    (18_000_000, 0.15),
    (32_000_000, 0.20),
    (52_000_000, 0.25),
    (80_000_000, 0.30),
    (float("inf"), 0.35),
]

# ─────────────────────────── HIỂN THỊ ────────────────────────────
# Màu chủ đạo của ảnh do tool tạo ra (R, G, B)
BRAND = (17, 24, 39)
BRAND_2 = (37, 99, 235)
ACCENT = (250, 204, 21)

# Font: tự dò font hỗ trợ tiếng Việt trên Windows / Linux / macOS.
FONT_CANDIDATES = (
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
)
FONT_BOLD_CANDIDATES = (
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
)

# ---------- Photo Studio: trình chỉnh ảnh dạng Mini App ----------
# Bấm nút trong bot là mở trình chỉnh ảnh toàn màn hình (thanh trượt, xem trước ngay).
PHOTO_WEBAPP_URL = os.getenv("PHOTO_WEBAPP_URL", "https://photostudio-vn92.web.zaka.live/")
PHOTO_OPEN_MODE = os.getenv("PHOTO_OPEN_MODE", "webapp")
