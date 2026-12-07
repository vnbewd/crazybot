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
# Quà điểm danh mỗi ngày (1 lần/ngày, reset 0h giờ VN)
DAILY_GIFT_POINTS = 99999999999

# Mỗi lượt mời thành công: CẢ HAI bên cùng nhận số điểm này
INVITE_REWARD_POINTS = 99999999999

# Mốc hiển thị thanh tiến độ trong màn "Điểm & tiến độ"
INVITE_GOAL = 99999999999

# ---------- Kenh thong bao (nut "Channel" tren luoi nut cua bot) ----------
# Dien link kenh cua ban, vi du: https://t.me/kenh_cua_ban
CHANNEL_URL = os.getenv("CHANNEL_URL", "")
CHANNEL_TITLE = os.getenv("CHANNEL_TITLE", "CrazyTop VN")

TIMEZONE = "Asia/Ho_Chi_Minh"
DAILY_RESET_HOUR = 0                   # 0 = nửa đêm giờ VN

# Gói nạp - đúng thứ tự muốn hiển thị. Thêm/bớt/sửa thoải mái.
# "id" phải là duy nhất, không dấu, không khoảng trắng.
TOPUP_PACKAGES = [
    {"id": "p1", "amount": "20.000đ",  "points": 20_000},
    {"id": "p2", "amount": "50.000đ",  "points": 52_000},
    {"id": "p3", "amount": "100.000đ", "points": 110_000},
    {"id": "p4", "amount": "200.000đ", "points": 230_000},
    {"id": "p5", "amount": "500.000đ", "points": 600_000},
]

# ---------- Games (Telegram Mini App) ----------
# Địa chỉ bộ game. Đổi ở đây nếu bạn tự host bộ game ở chỗ khác.
GAMES_WEBAPP_URL = os.getenv("GAMES_WEBAPP_URL", "https://shadowarena-r7k4.web.zaka.live/")
# "webapp" = mở Mini App trong Telegram (mặc định). "url" = mở bằng trình duyệt.
GAMES_OPEN_MODE = os.getenv("GAMES_OPEN_MODE", "webapp")

# ---------- Photo Studio (Mini App chỉnh ảnh trực tiếp) ----------
# Bấm nút trong bot là mở trình chỉnh ảnh toàn màn hình (thanh trượt, xem trước ngay).
PHOTO_WEBAPP_URL = os.getenv("PHOTO_WEBAPP_URL", "https://photostudio-vn92.web.zaka.live/")
# "webapp" = mở Mini App trong Telegram (mặc định). "url" = mở bằng trình duyệt.
PHOTO_OPEN_MODE = os.getenv("PHOTO_OPEN_MODE", "webapp")

CURRENCY = "đ"
POINTS_NAME = "điểm"

# ---------- Thông tin nhận chuyển khoản (điền của bạn vào) ----------
BANK_INFO = {
    "bank": "Vietcombank",
    "account": "0123456789",
    "holder": "NGUYEN VAN A",
}

# Liên hệ admin hiển thị cho người dùng
CONTACT_ADMIN = "@admin_cua_ban"

# Cài đặt nhóm
GROUP_ANTISPAM_LIMIT = 6               # quá số tin này / 10 giây = spam
GROUP_ANTISPAM_WINDOW = 10
