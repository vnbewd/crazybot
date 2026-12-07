# CẬP NHẬT — TRÌNH CHỈNH ẢNH DẠNG APP (Mini App)

Bản này thêm **trình chỉnh ảnh mở toàn màn hình ngay trong Telegram**: kéo thanh trượt,
xem trước tức thì, chọn ảnh từ thư viện máy — giống app chỉnh ảnh, không phải bấm từng nút.

Link đã chạy sẵn (không cần cài web):

```
https://photostudio-vn92.web.zaka.live/
```

---

## 1. Có gì mới

**Trong bot**
- Vào 🛠 Công cụ → 🎨 Chỉnh ảnh: hàng đầu có nút **✨ Mở trình chỉnh ảnh**.
  Bấm là mở toàn màn hình, không phải gõ lệnh.
- Nút này **chỉ bấm được trong chat riêng với bot** (giới hạn của Telegram, giống nút game).
- Cách chỉnh cũ bằng nút bấm vẫn còn nguyên, dùng khi thích chỉnh trên máy chủ.

**Trong app**
- **Bộ lọc**: 17 bộ lọc, ảnh thu nhỏ hiện ngay kết quả.
- **Ánh sáng**: Sáng · Tương phản · Bão hoà · Nhiệt độ · Phơi sáng · Tối góc · Hue — kéo là thấy ngay.
- **Làm đẹp**: da mịn, trắng da + 3 mức nhanh Nhẹ / Vừa / Mạnh.
- **Cắt**: 7 tỉ lệ (1:1, 4:5, 3:4, 9:16, 16:9, 3:2), xoay trái/phải, lật.
- **Chữ**: nhập chữ, cỡ, 6 màu, 9 vị trí.
- **Hoàn tác / làm lại**, giữ nút **⇆ Giữ để so sánh** với ảnh gốc.
- **Lưu**: tải ảnh JPEG về máy.
- **Nút ➤ (góc phải trên)**: gửi thiết lập về bot → bot hỏi lại ảnh gốc → xuất file nét cao
  (dùng khi điện thoại chặn tải file trong Telegram, hoặc muốn bot xử lý nốt phần nặng
  như thon mặt / to mắt / xoá nền).

Toàn bộ phần chỉnh màu, làm mịn, cắt, chữ chạy **ngay trên điện thoại** — không gửi ảnh lên server.

---

## 2. Cài (2 phút)

1. **Backup** thư mục bot đang chạy (copy ra chỗ khác).
2. Giải nén `crazybot-patch-photoapp.zip`.
3. Copy **ruột** bên trong đè vào thư mục bot (Replace / Ghi đè):
   ```
   crazybot/config.py
   crazybot/crazybot_tools/config.py
   crazybot/crazybot_tools/kit.py
   crazybot/crazybot_tools/ptb_bridge.py
   crazybot/crazybot_tools/ui.py
   crazybot/crazybot_tools/tools/beauty_tool.py
   crazybot/crazybot_tools/selftest.py
   crazybot/crazybot_tools/locales/{vi,en,zh}.json
   ```
   ⚠️ Đừng copy nguyên thư mục `crazybot-patch-photoapp` vào trong thư mục bot.
4. Không cần `pip install` gì thêm (không thêm thư viện mới).
5. Restart bot.
6. Kiểm tra:
   ```
   python -m crazybot_tools.selftest
   ```
   Phải ra **PASS 66 · FAIL 0**.

---

## 3. Đổi địa chỉ web (nếu bạn tự host chỗ khác)

Mở `crazybot_tools/config.py`, sửa:

```python
PHOTO_WEBAPP_URL = "https://photostudio-vn92.web.zaka.live/"
```

Hoặc đặt biến môi trường `PHOTO_WEBAPP_URL=...` trong file `.env` rồi restart.
Địa chỉ phải là **https** thì Telegram mới cho mở Mini App.

Muốn tắt nút, để chuỗi rỗng `""` — bot tự ẩn nút, chỉ còn cách chỉnh bằng nút bấm.

---

## 4. Test nhanh trên điện thoại

1. Chat riêng với bot → 🛠 Công cụ → 🎨 Chỉnh ảnh.
2. Bấm **✨ Mở trình chỉnh ảnh** → app mở toàn màn hình.
3. **Chọn ảnh từ máy** → kéo thử thanh Sáng, bấm 1 bộ lọc.
4. Bấm **Lưu** → kiểm tra thư viện ảnh.
5. Bấm **➤** → quay lại chat, bot nhắn “gửi ảnh gốc” → gửi ảnh → bot trả file nét cao.

---

## 5. Lỗi thường gặp

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| Bấm nút không mở gì | Đang ở **nhóm** — Mini App chỉ mở trong chat riêng với bot. |
| App mở ra trắng | Điện thoại chặn tải `telegram-web-app.js`; kiểm tra mạng, mở lại. |
| Bấm Lưu không thấy ảnh | Telegram trên iOS hay chặn tải file → dùng nút **➤** gửi về bot để nhận file. |
| Nút ✨ không hiện | `PHOTO_WEBAPP_URL` để rỗng, hoặc bản `ui.py`/`ptb_bridge.py` chưa được đè. |
| `selftest` báo thiếu key i18n | Chưa copy `crazybot_tools/locales/*.json`. |
| Kéo thanh trượt giật | Ảnh quá lớn; app đã tự thu về 1200px khi xem trước, xuất file mới dùng ảnh gốc. |

---

## 6. Bản full và bản patch

- `crazybot-patch-photoapp.zip` — chỉ 10 file thay đổi. **Nên dùng cái này.**
- `crazybot-full-photoapp.zip` — nguyên bộ bot để đối chiếu.
  ⚠️ Bản full có `crazytop_tools.sqlite3` (database demo) — **đừng** đè 3 file `.sqlite3*`
  vào bot đang có dữ liệu thật, sẽ mất user và điểm.
