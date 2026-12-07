
# -*- coding: utf-8 -*-
import os
from dotenv import load_dotenv

load_dotenv()

# ---------- Bắt buộc ----------
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
if not BOT_TOKEN:
    raise SystemExit("Thiếu BOT_TOKEN trong file .env")

ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
BOT_USERNAME = os.getenv("BOT_USERNAME", "CrazyTopVN_bot")
DB_PATH = os.getenv("DB_PATH", "crazybot.db")

# ---------- Luật chơi của bot BẠN (đổi ở đây, đừng đổi trong code) ----------
DAILY_GIFT_POINTS = 9999999999        # ← 5/ngày (xem PHẦN 1 nếu muốn quy VNĐ)

INVITE_REWARD_POINTS = 9999999999          # điền sau: mỗi lượt mời hiệu lực
INVITE_GOAL          = 9999999999         # mốc hiển thị tiến độ

TIMEZONE = "Asia/Ho_Chi_Minh"
DAILY_RESET_HOUR = 0              # 0 = nửa đêm giờ VN

# Gói nạp — điền sau, đúng thứ tự muốn hiển thị
TOPUP_PACKAGES = [
    # {"id": "p1", "amount": "20.000đ", "points": 2000},
]

CURRENCY = "đ"
POINTS_NAME = "điểm"