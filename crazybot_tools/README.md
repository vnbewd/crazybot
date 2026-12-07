# Crazybot — bot Telegram đa năng (menu + 14 công cụ + quản lý nhóm)

Bot Telegram viết bằng **python-telegram-bot 21**, giao diện nút bấm, 3 ngôn ngữ **vi / en / zh**,
đi kèm bộ 14 công cụ (PDF, ảnh, **video**, QR, chữ, tính toán, vòng quay, quiz, báo giá…) chạy chung trong một bot.

## 1. Tính năng

**Menu chính (chat riêng)** — mỗi màn hình đều có nút đóng ở góc phải:

| Nút | Nội dung |
|---|---|
| 🎁 Quà mỗi ngày | Nhận điểm mỗi ngày, chặn nhận 2 lần/ngày, reset 00:00 giờ VN |
| 👥 Mời bạn | Link mời riêng, thưởng 2 chiều, thanh tiến độ tới mốc |
| 💎 Điểm & tiến độ | Số dư, đã mời bao nhiêu, tiến độ mốc thưởng |
| 💳 Nạp điểm | Danh sách gói, gửi yêu cầu → admin duyệt tay |
| ✨ Trò chuyện mới | Xoá phiên đang dở, giữ file & trí nhớ |
| 🗑 Xoá hết | Xác nhận 2 bước, **không trừ điểm trong ví** |
| 📣 Báo lỗi / Góp ý | Gửi thẳng tới admin kèm mã đơn |
| 🛠 Công cụ | Mở bộ 14 tool (có nút đóng riêng) |
| 👥 Quản lý nhóm | Cài welcome / nội quy / từ cấm / chống spam cho từng nhóm |
| 🌐 Ngôn ngữ | Đổi vi / en / zh, lưu vào DB, cập nhật ngay cả nút bấm |

**Trong nhóm:** welcome thành viên mới, lọc từ cấm, chống spam (nhắc nhở + tự xoá),
`/setup` để đăng ký nhóm, `/rules` `/welcome` `/ban` `/antispam`.

**Bộ công cụ:** 14 tool nhóm A–E (PDF, ảnh, video, QR, caption, văn bản, tính toán, ngày tháng,
vòng quay, quiz, card, báo giá) — nhận file gửi tới khi đang ở giữa luồng.

## 2. Cài đặt

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # rồi điền token
```

`.env`:

```ini
BOT_TOKEN=123456:ABC...
ADMIN_ID=123456789        # id Telegram của bạn, dùng cho /reply và duyệt nạp
BOT_USERNAME=CrazyTopVN_bot
DB_PATH=crazybot.db
```

Lấy `ADMIN_ID`: nhắn `/id` cho bot.

Chạy:

```bash
python main.py
```

Kiểm thử (không cần token thật, không gọi mạng):

```bash
python smoke_test.py                  # bấm thử toàn bộ nút + nghiệp vụ
python -m crazybot_tools.selftest     # tự kiểm tra 14 tool
```

## 3. Cấu hình — `config.py`

| Thông số | Ý nghĩa | Đang đặt |
|---|---|---|
| `DAILY_GIFT_POINTS` | Điểm quà mỗi ngày | `20000` |
| `INVITE_REWARD_POINTS` | Thưởng mỗi lượt mời **hợp lệ**, cả 2 phía | `20000` |
| `INVITE_GOAL` | Mốc hiển thị thanh tiến độ | `10` |
| `TOPUP_PACKAGES` | Danh sách gói nạp (id / amount / points) | 5 gói 20k–500k |
| `TIMEZONE`, `DAILY_RESET_HOUR` | Múi giờ & giờ reset | `Asia/Ho_Chi_Minh`, `0` |
| `CURRENCY`, `POINTS_NAME` | Đơn vị hiển thị | `đ`, `điểm` |

Chỉ sửa ở `config.py`, không sửa số rải trong code.

## 4. Quy ước dữ liệu

* `crazybot.db` — người dùng, ví điểm, lượt mời, nạp, góp ý, nhóm, phiên chờ nhập (SQLite, WAL).
* `crazytop_tools.sqlite3` — dữ liệu riêng của bộ công cụ (tự sinh).
* Cả hai **không** đẩy lên Git (xem `.gitignore`). Sao lưu: copy 2 file này là đủ.

## 5. Đưa lên VPS (systemd)

```ini
# /etc/systemd/system/crazybot.service
[Unit]
Description=Crazybot Telegram
After=network-online.target

[Service]
WorkingDirectory=/opt/crazybot
ExecStart=/opt/crazybot/.venv/bin/python main.py
Restart=always
RestartSec=5
User=crazybot

[Install]
WantedBy=multi-user.target
```

```bash
systemctl enable --now crazybot
journalctl -u crazybot -f
```

## 6. Ghi chú vận hành

* Nút **Xoá hết** giữ nguyên điểm trong ví *và* giữ lượt quà hôm nay (tránh cày điểm bằng cách xoá rồi nhận lại).
* Nạp điểm duyệt tay: người dùng bấm gói → admin nhận thông báo → bấm duyệt → cộng điểm.
  Trả lời góp ý bằng `/reply <user_id> <nội dung>`.
* Bot chạy `concurrent_updates(False)` để tránh đua ghi SQLite; nếu cần nhanh hơn thì chuyển sang Postgres.
