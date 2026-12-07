# 🎮 GAMES — đã thêm vào Crazybot

Mục **Games** có 2 chỗ vào:
1. **Hàng nút cố định dưới ô nhập** — `☰ MENU | 🎮 GAMES | 🛠 TOOLS` (mới, luôn hiện, bấm là vào thẳng).
2. Nút `🎮 Games` nằm cạnh nút đóng ở bảng chính: `🎮 Games | ❌ Đóng`.

## 1. Chép file vào project

Chép **đè** các file trong gói này vào `D:\crazybot` (giữ đúng thư mục):

| File | Trạng thái |
|---|---|
| `handlers/nav.py` | **mới** (hàng nút ☰ MENU · 🎮 GAMES · 🛠 TOOLS) |
| `handlers/games.py` | **mới** |
| `games_catalog.json` | **mới** |
| `handlers/states.py` | sửa (thêm nhánh tìm game) |
| `keyboards.py` | sửa (thêm nút Games) |
| `config.py` | sửa (thêm địa chỉ bộ game) |
| `main.py` | sửa (đăng ký lệnh + nút) |
| `locales/vi.json`, `en.json`, `zh.json` | sửa (thêm chữ) |

Sau đó chạy lại bot như bình thường (`python main.py`). Không cần cài thêm thư viện.

## 2. Cách dùng

- Bấm **🎮 GAMES** ở hàng nút dưới ô nhập (hoặc **🎮 Games** trong bảng chính, hoặc gõ `/games`).
- Hàng nút dưới ô nhập chỉ hiện trong **chat riêng** với bot; nhãn giữ nguyên ở cả 3 ngôn ngữ nên đổi ngôn ngữ không phải làm gì thêm. Nếu bị ẩn, chạm vào ô nhập gõ chữ là nó hiện lại; muốn gắn lại ngay thì gõ `/menu` hoặc `/start`.
- Mỗi game là một nút mở thẳng game trong Telegram (Mini App), chơi được trên điện thoại và máy tính.
- **🔍 Tìm game**: bấm rồi gõ từ khoá — không cần dấu (`ran`, `doi khang`, `me cung`, `ban nhau`…).
- `/games rắn` — tìm nhanh ngay từ lệnh.
- **🏆 Bảng xếp hạng**: bảng chung theo từng chế độ + kỷ lục lưu trên máy người chơi.

## 3. Hai game đang mở

| Game | Nội dung |
|---|---|
| ⚔️ **Vô Ảnh Chiến** | Đối kháng 6 anh hùng bóng đêm. 5 chế độ: Arcade (6 đối thủ), Đấu nhanh (3 độ khó), 2 người cùng máy, Sinh tồn, Luyện tập. Có đỡ đòn, combo, tuyệt chiêu, 3 hiệp. |
| 🐍 **Bóng Xà** | Rắn săn mồi 6 chế độ: Cổ điển, Xuyên tường, Mê cung, Sinh tồn, Đua thời gian (60s), 2 người. |

Cả hai đều có **bảng xếp hạng, lưu điểm, âm thanh** (bật/tắt ở góc phải trên).

## 4. Thêm game sau này

Mở `games_catalog.json`, thêm một mục giống mẫu — bot tự hiện game mới, không phải sửa code:

```json
{
  "id": "ten-game",
  "emoji": "🎯",
  "status": "live",
  "url": "#/ten-game",
  "board": "#/board",
  "genre": { "vi": "Giải đố", "en": "Puzzle", "zh": "益智" },
  "name": { "vi": "Tên game", "en": "Game name", "zh": "游戏名" },
  "desc": { "vi": "Mô tả ngắn", "en": "Short desc", "zh": "简短说明" },
  "modes": { "vi": ["Cổ điển"], "en": ["Classic"], "zh": ["经典"] },
  "tags": ["tu khoa", "khong dau", "de tim"]
}
```

`"status": "soon"` để hiện dưới dạng “Sắp có” (không bấm vào được).

Khi có game mới cần làm phần chơi (giao diện + luật), nhắn mình — mình dựng và gắn vào là xong.

## 5. Nếu Telegram không chịu mở Mini App

Mở file `.env`, thêm dòng này rồi khởi động lại bot:

```
GAMES_OPEN_MODE=url
```

Khi đó nút game sẽ mở bằng trình duyệt thay vì cửa sổ Mini App (vẫn chơi được, chỉ khác cách mở).

## 6. Đổi địa chỉ bộ game

`.env`:

```
GAMES_WEBAPP_URL=https://dia-chi-moi-cua-ban/
```

Lưu ý: đổi địa chỉ thì phải có bộ game mới đặt ở đó, nếu không nút sẽ mở vào trang trắng.
