# HANDOFF — Dự án Crazybot (Telegram Bot)

**Cập nhật lần cuối:** 07/12/2026  
**Thư mục trên máy:** `D:\crazybot`  
**Repo / Drive:** `crazybot`  

---

## 1. Công nghệ & Môi trường
* **Ngôn ngữ:** Python 3.13 (môi trường ảo `.venv` tại `D:\crazybot\.venv`)
* **Thư viện chính:** `python-telegram-bot==21.*`, `python-dotenv`, `tzdata` (bắt buộc trên Windows cho múi giờ `Asia/Ho_Chi_Minh`)
* **Cơ sở dữ liệu:** SQLite (`crazybot.db`, chế độ `WAL`)

---

## 2. Những gì đã hoàn thành & chạy ổn định
* **Khởi tạo dự án & Bảo mật:**
  * Đã tạo `.env` chứa `BOT_TOKEN`, `ADMIN_ID`, `BOT_USERNAME`.
  * Đã tạo `.gitignore` chặn đẩy `.env`, `*.db`, `__pycache__/`, `.venv/` lên GitHub.
* **Hệ thống Đa ngôn ngữ (`vi` / `en` / `zh`):**
  * Hoàn thiện `i18n.py` và 3 file `locales/vi.json`, `locales/en.json`, `locales/zh.json`.
  * Đã kiểm tra khớp 100% số lượng key (`37` key/file, `diff = set()`).
  * Đổi ngôn ngữ cập nhật tức thì cả nội dung tin nhắn lẫn nút bấm bàn phím và lưu vào DB.
* **Tính năng Quà mỗi ngày (20.000 điểm):**
  * Hoàn thiện `handlers/daily.py` và `db.py` (`claim_daily` dùng `BEGIN IMMEDIATE` + `PRIMARY KEY (user_id, claim_date)`).
  * Chặn nhận 2 lần/ngày, chặn nhận trong nhóm, reset theo 00:00 giờ Việt Nam.
* **Bot đã chạy thành công:** Đã test `/start`, đổi ngôn ngữ và nhận quà 20k trên Telegram (`python main.py`).

---

## 3. Cấu trúc thư mục hiện tại
```text
D:\crazybot\
├── .env                 (không đẩy lên GitHub)
├── .gitignore
├── HANDOFF.md
├── config.py
├── db.py
├── i18n.py
├── keyboards.py
├── main.py
├── crazybot.db          (tự sinh, không đẩy lên GitHub)
├── handlers\
│   ├── menu.py
│   └── daily.py
└── locales\
    ├── vi.json
    ├── en.json
    └── zh.json
```

---

## 4. Việc cần làm ở phiên tiếp theo
1. **Điền thông số còn trống trong `config.py`:**
   * `INVITE_REWARD_POINTS` (điểm thưởng mỗi lượt mời)
   * `INVITE_GOAL` (mốc tiến độ mời)
   * `TOPUP_PACKAGES` (danh sách gói nạp)
2. **Code bổ sung các màn hình & handler còn lại:**
   * `m:invite` (Link mời) & `m:points` (Điểm & tiến độ)
   * `m:topup` (Nạp điểm)
   * `m:newchat` (Trò chuyện mới — giữ file & trí nhớ)
   * `m:wipe` (Xoá hết — xác nhận 2 bước)
   * `m:feedback` (Báo lỗi / Góp ý)
   * `m:tools` (Công cụ) & `m:group` (Quản lý nhóm)