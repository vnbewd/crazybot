# HANDOFF — Dự án Crazybot (Telegram Bot)

**Cập nhật lần cuối:** 07/12/2026 (Chiều)
**Thư mục trên máy:** `D:\crazybot`
**Repo / Drive:** `crazybot`

---

## 1. Công nghệ & Môi trường
* **Ngôn ngữ:** Python 3.13 (môi trường ảo `.venv` tại `D:\crazybot\.venv`)
* **Thư viện chính:** `python-telegram-bot==21.*`, `python-dotenv`, `tzdata` (đã cài cho múi giờ `Asia/Ho_Chi_Minh`)
* **Thư viện bộ công cụ (`crazybot_tools`):** `pyTelegramBotAPI`, `pillow`, `qrcode`, `pypdf`
* **Cơ sở dữ liệu:** SQLite (`crazybot.db` cho bot chính, `crazybot_tools.sqlite3` cho bộ công cụ, chế độ `WAL`)

---

## 2. Những gì đã hoàn thành & chạy ổn định
* **Khởi tạo dự án & Bảo mật:**
  * Đã tạo `.env` chứa `BOT_TOKEN`, `ADMIN_ID`, `BOT_USERNAME`.
  * Đã tạo `.gitignore` chặn đẩy `.env`, `*.db`, `__pycache__/`, `.venv/` lên GitHub.
* **Hệ thống Đa ngôn ngữ (`vi` / `en` / `zh`):**
  * Hoàn thiện `i18n.py` và 3 file `locales/vi.json`, `locales/en.json`, `locales/zh.json`.
  * Đổi ngôn ngữ cập nhật tức thì cả nội dung tin nhắn lẫn nút bấm bàn phím và lưu vào DB.
* **Tính năng Quà mỗi ngày (20.000 điểm):**
  * Hoàn thiện `handlers/daily.py` và `db.py` (`claim_daily` dùng `BEGIN IMMEDIATE` + `PRIMARY KEY (user_id, claim_date)`).
  * Chặn nhận 2 lần/ngày, chặn nhận trong nhóm, reset theo 00:00 giờ Việt Nam.
* **Tích hợp bộ 11 công cụ (`crazybot_tools`):**
  * Đã copy `crazybot_tools` vào `D:\crazybot\crazybot_tools\`, cài đủ thư viện và chạy `python -m crazybot_tools.selftest` đạt **PASS 48 · FAIL 0**.
  * Đã tạo cầu nối `crazybot_tools/ptb_bridge.py` (`CrazyBotPTBAdapter`, `attach_to_crazybot`) để chạy bộ công cụ trên `python-telegram-bot`.
  * Đã cập nhật `main.py` gọi `attach_to_crazybot(app, brand_name="crazybot")`.
  * Bot khởi động thành công (`python main.py` -> `Application started`).

---

## 3. Cấu trúc thư mục hiện tại
```text
D:\crazybot\
├── .env (không đẩy lên GitHub)
├── .gitignore
├── HANDOFF.md
├── config.py
├── db.py
├── i18n.py
├── keyboards.py
├── main.py
├── crazybot.db (tự sinh, không đẩy lên GitHub)
├── handlers\
│   ├── menu.py
│   └── daily.py
├── locales\
│   ├── vi.json
│   ├── en.json
│   └── zh.json
└── crazybot_tools\
    ├── __init__.py
    ├── ptb_bridge.py
    ├── kit.py
    ├── store.py
    ├── ui.py
    ├── i18n.py
    ├── config.py
    ├── selftest.py
    ├── locales\
    ├── data\
    ├── utils\
    └── tools\
---

## 4. Cập nhật 07/12/2026 (tối) — hoàn thiện

**Đã thêm**
* `handlers/screens.py` + `keyboards.py`: 8 màn còn thiếu — `m:invite`, `m:points`, `m:topup`,
  `m:newchat`, `m:wipe`, `m:feedback`, `m:tools`, `m:group` (kèm thẻ nhóm, duyệt nạp điểm).
* `handlers/helpers.py`: tiện ích chung (định dạng số, thanh tiến độ, cộng thưởng mời).
* `handlers/fallback.py`: lưới an toàn — chữ lạ → gợi ý mở menu, nút cũ → toast, lỗi → báo nhẹ + log.
* `main.py`: `error_handler`, `post_init` đăng ký menu lệnh Telegram cho vi/en/zh,
  handler nhóm 9 cho fallback. Bộ tool đã xử lý tin thì `ApplicationHandlerStop` (không trả lời 2 lần).
* `.gitignore` chặn thêm `*.sqlite3*`, `*.log`, `._tmp/`; đã bỏ `crazytop_tools.sqlite3` khỏi repo.
* Thêm `requirements.txt`, `.env.example`, `README.md`.

**Giao diện**
* Danh sách ngôn ngữ có nút **☰ MENU** đóng (giống thẻ chính).
* Bộ công cụ có nút đóng ở góc phải, quay về `tl|core|home|`.
* Hàng nút cân lại: không còn nút nào một mình chiếm cả hàng; tối đa 2 nút/hàng.
* `btn.menu_close` đổi thành **☰ MENU** (trước là chữ bị lỗi font).

**Điền cấu hình** (`config.py`): quà ngày 20.000 · mời 20.000/lượt · mốc 10 · 5 gói nạp 20k–500k.

**Sửa lỗi**
* `db.wipe_user` xoá luôn dòng `users` → mất sạch điểm. Giờ giữ ví **và** lượt quà hôm nay
  (tránh cày điểm bằng cách xoá rồi nhận lại); xoá mời/nạp/góp ý/phiên.
* Nút "Công cụ" trước đây không phản hồi (bridge chỉ bắt `^tl|`) → đã bắt thêm `m:tools|m:congcu`.
* `set_my_commands` + cảnh báo thiếu `job-queue` (nhắc xoá tin spam) → đã ghim trong requirements.

**Kiểm thử:** `python smoke_test.py` → ✅ mọi nút có phản hồi + 5 test nghiệp vụ
(mời 2 chiều, chặn mời trùng, quà ngày lần 2, xoá dữ liệu giữ điểm, từ cấm, chống spam).
`python -m crazybot_tools.selftest` → PASS.
