# Patch: 🎨 Chỉnh ảnh (kiểu Xingtu) + 🎵 Nghe nhạc cho Crazybot

Patch này thêm **2 tool mới** vào mục **🛠 TOOLS** của Crazybot, nằm trong một nhóm riêng
**✨ Ảnh đẹp & Nhạc** (nhóm E). Bot từ 11 tool → **13 tool**.

```
🛠 TOOLS
 └─ ✨ Ảnh đẹp & Nhạc
     ├─ 🎨 Chỉnh ảnh
     └─ 🎵 Nghe nhạc
```

---

## 1. Tool 🎨 Chỉnh ảnh — có gì

| Nhóm | Nội dung |
|---|---|
| 🎨 Bộ lọc màu | 17 kiểu: Tự nhiên, Tươi sáng, Ấm, Lạnh, Phim, Cổ điển, Đen trắng, Rực rỡ, Bạc màu, Hoàng hôn, Hàn Quốc, Nhật Bản, Mềm mại, Matte, HDR, Sepia, Gốc |
| ☀️ Sáng & màu | Sáng, Tương phản, Bão hoà, Nhiệt độ, Phơi sáng, Làm nét, Tối góc + **HSL** (Hue / Độ đậm / Độ sáng), Xoay 90°, Lật ảnh |
| ✨ Làm đẹp (ưu tiên) | **Da mịn, Trắng da, Thon mặt, To mắt, Môi hồng, Xoá mụn** + 3 mức nhanh: Nhẹ / Vừa / Mạnh |
| ✂️ Xoá nền | 🧠 Tách người (GrabCut) · 🪄 Xoá theo màu nền (có thanh độ nhạy) → nền trong suốt / trắng / màu / nền mờ |
| 🖼 Ghép ảnh | Ghép 2–9 ảnh, chọn 1–4 cột, khe, màu nền, bo góc |
| 🔤 Chữ & tem | Thêm chữ (tiếng Việt có dấu), 9 vị trí, 3 cỡ, 6 màu · Sticker: ❤️ tim, ⭐ sao, ⭕ vòng, ▭ khung, SALE / NEW / HOT |

Cách dùng: `🛠 TOOLS` → `✨ Ảnh đẹp & Nhạc` → `🎨 Chỉnh ảnh` → `📷 Gửi ảnh để chỉnh` → gửi ảnh →
bấm các nhóm để chỉnh → `👁 Xem trước` → `💾 Lưu ảnh` (nhận file chất lượng cao, bấm giữ → Lưu về máy).

Ảnh xử lý **trên máy chủ của bot**, không gửi đi đâu. File tạm tự xoá sau 3 giờ.

---

## 2. Tool 🎵 Nghe nhạc — có gì

| Nút | Việc |
|---|---|
| 🔗 Dán link | Dán link **YouTube / TikTok / Facebook / SoundCloud / Instagram / Zing MP3…** → bot gửi file audio. Nghe **không quảng cáo**, **nghe nền**, **tắt màn hình / khoá máy vẫn phát** |
| 🔎 Tìm bài | Gõ tên bài / ca sĩ → 5 kết quả → chọn 1 là phát |
| 📃 Playlist | Lưu bài, phát lại, xoá bài (tối đa 30 bài/người) |
| ⬇️ Tải offline | Gửi file .mp3 để lưu về máy, nghe offline |
| 🎚 Chất lượng | 128 / 192 / 320 kbps |

Vì sao tắt màn hình vẫn phát: bot gửi **file audio** (không phải iframe YouTube), nên
trình phát của chính Telegram lo phần phát nền — không có quảng cáo để chặn.

---

## 3. Yêu cầu hệ thống

- Python **3.10+** (repo đang dùng `str | None` nên cần 3.10 trở lên)
- **ffmpeg** trên máy chủ (bắt buộc cho tool nhạc — chuyển sang MP3)
- RAM: khuyến nghị **≥ 1GB** (ảnh 1600px + OpenCV tốn ~250–350MB lúc xử lý)

```bash
# Ubuntu / Debian
sudo apt update && sudo apt install -y ffmpeg
```

---

## 4. Cách cài

> Trước khi làm: sao lưu repo đang chạy.
> ```bash
> cd /opt/crazybot && cp -a . ../crazybot-backup-$(date +%F)
> ```

### Cách A — chép đè (nhanh nhất, khuyến nghị)

```bash
cd /opt/crazybot          # thư mục bot đang chạy
unzip -o ~/crazybot-patch-13tools.zip -d /opt/crazybot
```

Trong zip đã đúng cây thư mục, chỉ ghi đè đúng các file cần thiết:

**File mới**
- `crazybot_tools/tools/beauty_tool.py`
- `crazybot_tools/tools/music_tool.py`

**File sửa**
- `crazybot_tools/tools/__init__.py` (đăng ký 2 tool)
- `crazybot_tools/config.py` (thêm nhóm E + thông số ảnh/nhạc)
- `crazybot_tools/ptb_bridge.py` (thêm `send_audio`, `send_voice`, `delete_message`)
- `crazybot_tools/locales/vi.json`, `en.json`, `zh.json` (chuỗi 3 ngôn ngữ)
- `crazybot_tools/selftest.py` (test cho 2 tool mới)
- `requirements.txt` (numpy, opencv-python-headless, yt-dlp)
- `main.py` (menu lệnh: 11 → 13 công cụ)
- `README.md`

### Cách B — dùng git patch

```bash
cd /opt/crazybot
git apply --check crazybot-13tools.patch && git apply crazybot-13tools.patch
```

### Cài thư viện + khởi động lại

```bash
cd /opt/crazybot
source .venv/bin/activate           # nếu dùng venv
pip install -r requirements.txt     # thêm numpy, opencv-python-headless, yt-dlp
python -m crazybot_tools.selftest   # phải ra: PASS 62 · FAIL 0
sudo systemctl restart crazybot
journalctl -u crazybot -f
```

Nếu chạy bằng PM2 / screen thì thay bước systemctl bằng cách restart tương ứng.

---

## 5. Kiểm tra sau khi cài (làm đúng thứ tự)

**Ảnh**
1. `/tools` → `✨ Ảnh đẹp & Nhạc` → `🎨 Chỉnh ảnh` → `📷 Gửi ảnh để chỉnh`
2. Gửi 1 ảnh chân dung → hiện bảng chỉnh + thông số ảnh
3. `🎨 Bộ lọc` → chọn `Hàn Quốc` → `👁 Xem trước` → có ảnh mới
4. `✨ Làm đẹp` → bấm `＋` ở **Da mịn / Thon mặt / To mắt** → `👁 Xem trước`
5. `✂️ Xoá nền` → `🧠 Tách người` → `Nền mờ` → `👁 Xem trước`
6. `🔤 Chữ & tem` → `✍️ Nhập chữ` → gõ `Xin chào` → gửi → `👁 Xem trước`
7. `💾 Lưu ảnh` → nhận file .jpg/.png

**Nhạc**
1. `🎵 Nghe nhạc` → `🔗 Dán link` → dán 1 link YouTube → sau ~10–30s nhận file audio
2. Bấm play, tắt màn hình điện thoại → nhạc vẫn chạy
3. `🔎 Tìm bài` → gõ tên bài → chọn kết quả → phát được
4. `➕ Lưu vào playlist` → `📃 Playlist` → `▶1` phát lại
5. `⬇️ Tải offline` → nhận file .mp3 lưu về máy

---

## 6. Cấu hình (tuỳ chọn, đặt trong `.env`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `CTOOLS_BEAUTY_PREVIEW` | `1024` | Cạnh dài ảnh xem trước |
| `CTOOLS_BEAUTY_FULL` | `1600` | Cạnh dài ảnh lưu (tăng lên 2048 nếu VPS khoẻ) |
| `CTOOLS_BEAUTY_IN` | `3000` | Ảnh gốc lớn hơn sẽ thu nhỏ khi nhận |
| `CTOOLS_MUSIC_QUALITY` | `192` | 128 / 192 / 320 kbps |
| `CTOOLS_MUSIC_MAX_SEC` | `7200` | Bài dài hơn (giây) sẽ không tải |
| `CTOOLS_MUSIC_CACHE_MB` | `1200` | Dung lượng cache nhạc tối đa (tự xoá bài cũ) |
| `CTOOLS_YT_COOKIES` | — | Đường dẫn file cookies.txt cho YouTube / Facebook |

---

## 7. Lỗi thường gặp

**“Không tải được bài này…”**
- Link riêng tư / video cần đăng nhập / chặn theo vùng → thử link khác.
- Facebook, TikTok, YouTube đôi khi bắt đăng nhập: xuất `cookies.txt` (tiện ích Get cookies.txt)
  rồi đặt biến `CTOOLS_YT_COOKIES=/opt/crazybot/cookies.txt` trong `.env`.
- YouTube báo “Sign in to confirm you're not a bot” → cập nhật yt-dlp (bên dưới) hoặc dùng cookies.

**“Phần tải nhạc chưa sẵn sàng…”** → chưa cài yt-dlp:
```bash
source .venv/bin/activate && pip install -r requirements.txt
```

**Nhạc tải về là .m4a/.webm thay vì .mp3** → thiếu ffmpeg:
```bash
sudo apt install -y ffmpeg && sudo systemctl restart crazybot
```

**Ảnh báo “Máy chủ chưa có OpenCV…” / thon mặt, to mắt không ăn** →
```bash
source .venv/bin/activate && pip install opencv-python-headless
```
(Lần đầu bấm “Tách người”, bot tự tải file nhận diện khuôn mặt ~900KB và lưu ở
`crazybot_tools/data/cascades/`.)

**VPS yếu / bot chậm khi xử lý ảnh** → giảm `CTOOLS_BEAUTY_FULL=1200` trong `.env`.

**Nút báo “phiên đã hết hạn”** → phiên chỉnh ảnh sống 30 phút, bấm `📷 Gửi ảnh để chỉnh` lại.

---

## 8. Bảo trì

- **Cập nhật yt-dlp mỗi 2–4 tuần** (YouTube đổi liên tục):
  ```bash
  source .venv/bin/activate && pip install -U yt-dlp && sudo systemctl restart crazybot
  ```
- File tạm ảnh: tự xoá sau 3 giờ (`crazybot_tools/._tmp`).
- Cache nhạc: `crazybot_tools/._music`, tự xoá sau 24 giờ hoặc khi vượt `CTOOLS_MUSIC_CACHE_MB`.
- Playlist của người dùng: `crazybot_tools/data/music.json` — **sao lưu file này** cùng `crazybot.db`.
