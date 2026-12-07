==================================================================
HANDOFF — CRAZYBOT + SHADOW ARENA
Cập nhật: 07/12/2026 19:xx (giờ VN) · phiên bản web: build index-CklzxsKl.js
==================================================================

==================================================================
HANDOFF — CRAZYBOT  (cập nhật 07/12/2026 20:xx giờ VN)
==================================================================

0. PHIÊN NÀY — TRÌNH CHỈNH ẢNH DẠNG APP (Mini App)
------------------------------------------------------------------
• Web app: https://photostudio-vn92.web.zaka.live/
  (React + Vite + Tailwind, build dist đã deploy: index-DoPx5hVO.js)
• Trong bot: 🛠 Công cụ → 🎨 Chỉnh ảnh có thêm nút "✨ Mở trình chỉnh ảnh"
  (InlineKeyboardButton.web_app, chỉ hiện trong chat riêng).
• App làm được: 17 bộ lọc, Sáng/Tương phản/Bão hoà/Nhiệt độ/Phơi sáng/Tối góc/Hue,
  da mịn + trắng da + 3 mức nhanh, cắt 7 tỉ lệ, xoay/lật, chữ (cỡ/màu/vị trí),
  hoàn tác - làm lại, giữ để so sánh, Lưu JPEG. Xử lý 100% trên máy người dùng.
• Nút ➤ gửi tham số về bot qua Telegram.WebApp.sendData (JSON {t:"beauty",p:{...}})
  → bot lưu phiên "beauty:webfile" → người dùng gửi ảnh gốc → bot render nét cao
  (có cả cắt tỉ lệ từ app).
• File sửa trong bot: config.py, crazybot_tools/{config,kit,ptb_bridge,ui}.py,
  tools/beauty_tool.py, selftest.py, locales/{vi,en,zh}.json.
• Test: python -m crazybot_tools.selftest → PASS 66 · FAIL 0 (thêm 3 test cho luồng app).
  smoke_test.py của bot: sạch.
• Đổi địa chỉ web: PHOTO_WEBAPP_URL trong crazybot_tools/config.py (hoặc .env).

1. TÌNH TRẠNG HIỆN TẠI (đang chạy thật)
------------------------------------------------------------------
• Bộ game (Mini App): https://shadowarena-r7k4.web.zaka.live
  - Trang chủ Games: ô tìm kiếm (gõ không dấu vẫn ra: ran, doi khang, me cung...),
    lọc theo thể loại, thẻ game, mục bảng xếp hạng riêng.
  - ⚔️ Vô Ảnh Chiến (đối kháng kiểu MK4) — ĐÃ SỬA XONG theo yêu cầu: xoay ngang + nút mờ.
  - 🐍 Bóng Xà (rắn săn mồi) — 6 chế độ, chạy tốt, không đụng tới trong phiên này.
• Bot Crazybot: mục Games + hàng nút ☰ MENU | 🎮 GAMES | 🛠 TOOLS đã gắn từ trước.
  Phiên này KHÔNG đổi gì phía bot => KHÔNG cần chép lại patch, không cần cài thêm gì.
  Chỉ cần mở Mini App là thấy bản mới (web đã deploy, bot trỏ đúng địa chỉ cũ).

2. THAY ĐỔI TRONG PHIÊN NÀY (game đối kháng)
------------------------------------------------------------------
a) Xoay ngang màn hình
   - Vào trận là tự xin fullscreen + khoá hướng ngang (screen.orientation.lock('landscape')).
   - Máy nào không cho khoá hướng (Telegram iOS, máy bật khoá xoay): màn chơi tự xoay
     khung 90° để vẫn chơi theo chiều ngang, kèm dòng nhắc "↻ Xoay máy ngang cho rõ"
     hiện 4 giây rồi tự mờ.
   - Nút ⇄ (góc phải trên) lật chiều 0°/180° nếu cầm máy ngược.
   - Thoát trận là tự mở khoá hướng, về đúng màn chọn chế độ.

b) Nút điều khiển mờ nhưng bấm được
   - Mức mờ mặc định giờ là "Vừa" (trước là "Mờ" quá khó thấy) — đổi ngay trong trận
     bằng nút "◐ Vừa / Mờ / Rõ" ở thanh trên.
   - Chạm vào bất kỳ đâu trên màn chơi => toàn bộ nút sáng rõ ngay, rảnh tay 1,5 giây
     thì mờ lại. Bấm giữ nút thì nút tự sáng + nhún xuống.
   - Đã tắt hết gesture ăn cắp chạm (touch-action:none, không bôi đen, không kéo trang,
     không bật menu copy của iOS) — đây chính là lý do trước đây "bấm không ăn".
   - Thanh trên cao thêm 4px cho khỏi chui dưới tai thỏ / thanh Telegram.

c) Hoàn thiện game
   - Đã chạy thử thật cả 5 chế độ, đều vào trận và có đủ nút:
     Arcade (4 đòn + 5 phím) · Đấu nhanh · 2 người (8 đòn + 10 phím chia 2 bên) ·
     Sinh tồn · Luyện tập. Không có lỗi runtime nào.
   - Trận đấu: thanh máu, nội lực, 3 hiệp thắng 2, đếm đòn, combo, tuyệt chiêu
     (kiếm khí / võ mồi / địa chấn / câu hồn / lốc đao / lôi kích), K.O., rung màn hình,
     màn kết quả + lưu điểm + bảng xếp hạng.

3. CÁCH CHƠI / ĐIỀU KHIỂN
------------------------------------------------------------------
• Cầm máy ngang (khuyến nghị). Nếu đang cầm dọc: màn chơi tự xoay, hoặc xoay máy lại
  là bố cục tự chuyển sang chuẩn ngang.
• P1: ◀ ▶ ▲ ▼ (đi/chặn/nhảy) + ĐẤM · ĐÁ · MẠNH · Đ.BIỆT.
• P2 (chế độ 2 người, cùng 1 máy): A/D/W/S + J/K/L/U.
• Bàn phím máy tính: P1 dùng A/D/W/S + J/K/L/U, P2 dùng phím mũi tên + 1/2/3/4.
• Nút giữa trên: ⇄ lật chiều · ◐ đổi độ mờ nút · ▐▐ tạm dừng.

4. KIẾN TRÚC / FILE
------------------------------------------------------------------
• Web: shadowarena/frontend (React + Vite + Tailwind + Framer Motion + lucide).
  - src/games/fighting/engine.ts — engine đối kháng (đòn, combo, AI 3 độ khó, hiệu ứng).
  - src/games/fighting/roster.ts — 6 anh hùng (bóng đen + vũ khí nhận diện).
  - src/pages/Fighting.tsx — màn chọn chế độ + màn chơi (xoay, độ mờ nút, pause, kết quả).
  - src/games/snake/engine.ts + src/pages/Snake.tsx — rắn săn mồi.
  - src/lib/api.ts — điểm cao lưu máy (localStorage) + gửi bảng xếp hạng PocketBase
    (/api/collections/scores/records). Lỗi mạng không làm hỏng game.
  - src/index.css — khối CSS .fx-* (màn chơi đối kháng) và .sn-* (rắn).
• Build: cd shadowarena/frontend && pnpm install && npx vite build  -> dist/
• Deploy: nén dist thành site.tar.gz, deploy-site.sh <tên project> => https://<tên>.web.zaka.live
• Bot patch (đã áp dụng): crazybot-patch/ (handlers/nav.py, handlers/games.py,
  games_catalog.json, sửa keyboards.py / config.py / main.py / locales/*).

5. THÊM GAME MỚI SAU NÀY
------------------------------------------------------------------
Mở games_catalog.json, thêm 1 mục (id, emoji, status, url, board, genre/name/desc theo
3 ngôn ngữ vi/en/zh, modes, tags). Bot tự hiện game mới, không phải sửa code.
Có sẵn 6 slot "Sắp có" (Bóng Súng, Xe Tăng, Caro, Ô Ăn Quan, Xếp Gạch, Đấu Trường 4 Người)
— chỉ cần đổi status thành "live" khi game đã có.
Muốn làm game mới (bắn nhau, tank, pikachu, flappy...) thì nhắn 1 câu.

6. LƯU Ý / GIỚI HẠN
------------------------------------------------------------------
• Nút mở Mini App chỉ chạy trong chat riêng với bot (giới hạn Telegram); bấm trong nhóm
  sẽ được nhắc mở chat riêng. Hàng nút dưới ô nhập cũng chỉ hiện ở chat riêng.
• Telegram không cho ép xoay màn hình trên mọi máy — máy nào chặn khoá hướng thì dùng
  khung tự xoay 90° (đã làm), vẫn chơi ngang được.
• Đã kiểm bằng browser thật trên bản build trùng với bản deploy: cả 5 chế độ vào trận OK,
  nút mờ 0.23 -> chạm sáng 0.65, không lỗi runtime. Máy này không mở được domain public
  nên không test trực tiếp trên link live được; link đã trả HTTP 200 và phục vụ đúng file
  index-CklzxsKl.js.

7. VIỆC CÓ THỂ LÀM TIẾP
------------------------------------------------------------------
• Thêm game mới vào 6 slot trống (bắn nhau góc nhìn trên xuống / tank / pikachu / flappy).
• Đấu trường 4 người nhiều máy (cần backend realtime).
• Nút thứ 4 trên hàng bàn phím bot (ví dụ Nạp điểm / Quà ngày) — thêm vài giây.
• Lọc bảng xếp hạng theo tuần / theo game / theo chế độ.
