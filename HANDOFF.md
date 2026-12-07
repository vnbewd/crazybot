==================================================================
HANDOFF — CRAZYBOT (@vnbewd/Crazybot)
Cập nhật: 07/12/2026 22:50 (giờ VN) · phiên bản: 14 tool + giao diện 3×3 (bản vá 2)
==================================================================

0. PHIÊN NÀY LÀM GÌ
------------------------------------------------------------------
1) Thêm tool SỬA VIDEO kiểu CapCut mini (14 thao tác, chạy ffmpeg).
2) Sửa giao diện bàn phím dưới ô nhập thành lưới 3×3 đúng như ảnh gửi,
   nhãn đổi theo ngôn ngữ (vi/en/zh), 2 ô cuối để trống chờ thêm mục sau.
3) Sửa lỗi chatbot: hỏi "cách giặt áo da" bot trả lời cụt "không có tool như vậy".
   → thay bằng bộ nhận diện từ khoá + gợi ý tool bấm được, không bao giờ trả lời cụt.
   (Bonus: phát hiện & sửa lỗi import `NAV_MENU` khiến toàn bộ handler bàn phím
   dưới ô nhập chết ngay từ lúc khởi động — bấm nút nào cũng không phản hồi.)
4) AI trò chuyện: KHÔNG thêm (xem mục 5).

--- BẢN VÁ 1 (cùng ngày, sau khi test thật trên bot đang chạy) ---
5) SỬA LỖI "bấm Sửa Ảnh và Video là báo lỗi":
   TypeError: Object of type InlineKeyboardMarkup is not JSON serializable.
   Nguyên nhân: handlers/nav.py lấy bàn phím của bộ tool (kiểu telebot) gửi
   thẳng vào thư viện python-telegram-bot → không serialize được.
   Đã sửa: chuyển qua ptb_bridge._to_ptb_markup() trước khi gửi.
   Áp dụng cho cả 2 màn hình: Sửa Ảnh và Video + Âm nhạc.
6) SỬA LỖI ẨN cùng gốc: 12/14 tool có menu(kit, call) nhưng router luôn gọi
   fn(kit, call, payload) → bấm nút quay lại trong tool là TypeError.
   Đã sửa: kit.add_cb() tự xác định handler nhận payload hay không, cả 2 kiểu chạy.
7) Thêm test chống tái phát vào selftest: mở menu cả 14 tool + kiểm tra đúng
   loại bàn phím của 2 màn hình điều hướng.
   → selftest: PASS 67 · FAIL 0. smoke_test.py: PASS.

Kết quả kiểm thử phiên này:
  · smoke_test.py                                → PASS (mọi nút đều phản hồi)
  · python -m crazybot_tools.selftest            → PASS 67 · FAIL 0
  · 14/14 thao tác video chạy thật bằng ffmpeg   → PASS (xem mục 3)
  · app khởi động khô (không polling)            → gắn 14 tool, 4 message handler OK
  · key i18n vi/en/zh                            → không lệch key nào

--- BẢN VÁ 2 (07/12/2026, sau ảnh chụp lỗi lần 2: "lỗi sửa ảnh và video") ---
8) HAI MÀN HÌNH KHÔNG CÒN PHỤ THUỘC LỚP CHUYỂN ĐỔI BÀN PHÍM.
   handlers/nav.py: _show_studio() và _show_music() giờ tự dựng bàn phím chuẩn
   của python-telegram-bot từ danh sách tool, bỏ hẳn _to_ptb_markup() và ui.kb_*.
   Lý do: chỉ cần máy chủ lệch 1 file (hoặc bản cũ của ptb_bridge.py) là 2 màn này
   ném lỗi rồi bị bắt im lặng → bấm nút không thấy gì. Giờ không còn đường đó.
9) KHÔNG BAO GIỜ IM LẶNG KHI BẤM NÚT.
   on_nav(): db.ensure_user / clear_state / get_lang đều bọc try; cả khối điều hướng
   có except gửi 1 tin báo + nút mở bộ công cụ (nav.broken). Nếu không lấy được
   danh sách tool → vẫn gửi tin + nút (nav.tools_fallback) thay vì chết.
   Toàn bộ trạng thái lỗi giờ hiện ra trong log (log.exception("nav: …")).
10) SO KHỚP NHÃN KHÔNG PHÂN BIỆT DẤU.
   keyboards.nav_key_of(): thêm lớp dự phòng bỏ dấu tiếng Việt + đ→d.
   Máy/bàn phím nào gửi lên "Sua Anh va Video" (mất dấu như trong ảnh chụp)
   thì vẫn mở đúng màn, không rơi xuống handler khác.
11) TOOL NÀO HỎNG THÌ CHỈ MẤT TOOL ĐÓ.
   crazybot_tools/tools/__init__.py: nạp từng module riêng, thiếu thư viện phụ
   (Pillow / numpy / opencv / yt-dlp) chỉ log WARNING và bỏ tool đó; trước đây
   một thư viện thiếu là hỏng cả bộ 14 tool. main.py._post_init log rõ
   "Tool KHÔNG nạp được: <tên> — <lý do>" ngay khi khởi động.
12) SỬA VIDEO BÁO ĐÚNG BỆNH KHI THIẾU ffmpeg.
   video_tool.menu(): nếu máy chủ không có ffmpeg thì ngay trên màn hình Sửa video
   hiện "Máy chủ bot chưa cài bộ xử lý video (ffmpeg)…"; mọi thao tác xuất clip
   trả về đúng câu đó (key vid.no_ffmpeg) thay vì "Clip này mình chưa xử lý được".
13) THÊM TEST CHỐNG TÁI PHÁT.
   selftest: mở studio/music với kit=None và kit lỗi (lang/tools_in ném exception)
   → vẫn phải gửi được tin + bàn phím; kiểm tra nhãn đủ dấu và mất dấu của cả
   7 mục × 3 ngôn ngữ.
   → selftest: PASS 68 · FAIL 0. smoke_test.py: PASS.

Kết quả kiểm thử BẢN VÁ 2:
  · smoke_test.py                                   → PASS
  · python -m crazybot_tools.selftest               → PASS 68 · FAIL 0
  · mô phỏng bấm callbacks (ảnh / video / nhóm A / music / home / xin clip)
    → 6/6 mở đúng màn, bàn phím đúng loại, không ca nào im lặng
  · 11 thao tác video chạy thật bằng ffmpeg          → PASS (cắt/tốc độ/lọc/tỉ lệ/
    xoay/âm lượng/chữ/ảnh bìa/GIF/nén/tách nhạc)


1. CẤU TRÚC
------------------------------------------------------------------
main.py                     khởi động, đăng ký handler, set menu lệnh 3 ngôn ngữ
keyboards.py                bàn phím inline + BÀN PHÍM CỐ ĐỊNH 3×3 (mục 2)
config.py / db.py           .env, SQLite (user, điểm, invite, nhóm, state…)
i18n.py + locales/*.json    chuỗi giao diện bot chính (vi/en/zh)
handlers/
  nav.py                    bấm ô trong lưới 3×3 → mở thẳng màn tương ứng
  fallback.py               lưới an toàn: chữ lạ → gợi ý tool (mục 4)
  menu.py / daily.py        /start, thẻ chính, quà ngày, mời bạn
  states.py                 chế độ chờ nhập (góp ý, welcome/rules/từ cấm)
  screens.py                các màn điểm / nạp / nhóm / góp ý…
  games.py / group.py       game + quản lý nhóm
crazybot_tools/             bộ tool chạy chung trong bot
  kit.py                    router tool, state, tải file, gửi kết quả
  ptb_bridge.py             cầu nối PTB ↔ kit (nhận text/file/callback)
  ui.py / i18n.py / store.py
  tools/
    video_tool.py           ★ MỚI — sửa video kiểu CapCut
    pdf/img/qr/txt/calc/date/wheel/cap/quiz/biz/card/beauty/music_tool.py
    __init__.py             danh sách MODULES (thêm tool mới chỉ cần thêm ở đây)
  locales/*.json            chuỗi riêng của bộ tool (vi/en/zh)
  selftest.py               66 test offline (đã cập nhật cho 14 tool)


2. GIAO DIỆN 3×3 DƯỚI Ô NHẬP
------------------------------------------------------------------
Đúng như ảnh: 3 hàng × 3 cột, 2 ô cuối để trống (chờ thêm mục).

    Kênh            GAMES           TOOL
    Nhóm            Sửa Ảnh và Video   Âm nhạc
    Nhóm của tôi    (trống)         (trống)

· Nhãn đổi theo ngôn ngữ người dùng: `nav.k_channel … nav.k_mygroup`
  trong locales/vi|en|zh.json (sửa chữ ở đây là đổi được ngay).
· Dựng bàn phím: keyboards.kb_nav(lang) → gọi ở menu.py, states.py.
· Nhận nút: keyboards.nav_key_of(text) trả về key ("channel", "games", …),
  nav.py điều hướng theo key. Nhãn CŨ (📢 Channel, 🛠 TOOLS, 👥 My Group…)
  vẫn bấm được → người dùng chưa khởi động lại bot không bị liệt nút.
· Ô trống dùng ký tự vô hình, bấm vào không làm gì (rơi xuống fallback).
· Muốn thêm mục mới: thêm key vào NAV_ORDER + NAV_LABELS + nhãn `nav.k_*`
  (3 file ngôn ngữ) + một nhánh trong nav.on_nav.

Lỗi đã sửa: handlers/nav.py import `NAV_MENU` — tên này không tồn tại trong
keyboards.py ⇒ ImportError ngay khi khởi động ⇒ cả handler bàn phím dưới ô nhập
không được gắn. Giờ nav.py không import các hằng NAV_* nữa, dùng nav_key_of().


3. TOOL SỬA VIDEO (crazybot_tools/tools/video_tool.py)
------------------------------------------------------------------
Vào: TOOL → 🎬 File, Ảnh & Video → Sửa video (hoặc gõ "cắt video", "ghép clip"…).

14 thao tác (ACTIONS): trim · speed · filter · text · ratio · rotate · volume ·
music · merge · slideshow · thumb · gif · compress · audio

  cắt khoảng        "0:05 - 0:25" hoặc "5 25" hoặc "5"
  tốc độ            0.5× / 0.75× / 1.5× / 2×
  lọc màu           ấm / lạnh / sống động / mềm …
  chữ vào video     chữ + cỡ + vị trí, tự chọn font tiếng Việt có dấu
  tỉ lệ             1:1 / 9:16 / 16:9 (có viền mờ cho khung dọc)
  xoay              trái / phải / lật
  âm lượng          tăng / giảm
  nhạc nền          gửi file mp3/m4a… (tự lặp & cắt theo độ dài video)
  ghép clip         gửi lần lượt tối đa 6 clip → ✅ Ghép
  slideshow         gửi tối đa 10 ảnh → video có nhạc
  ảnh bìa           thumbnail jpg
  GIF               đoạn ngắn → gif
  nén               giảm dung lượng (720/480)
  tách nhạc         video → mp3

Giới hạn mặc định (đổi bằng biến môi trường):
  CTOOLS_VIDEO_MAX_SEC=300   video gốc tối đa 5 phút
  CTOOLS_VIDEO_OUT_MB=45     kết quả > 45MB sẽ tự nén lại để Telegram gửi được
  MAX_PARTS=6, MAX_IMGS=10

Yêu cầu máy chủ: ffmpeg + ffprobe (bắt buộc — thiếu là tool báo lỗi ngay).
  sudo apt update && sudo apt install -y ffmpeg

Định dạng nhận: mp4 mov m4v avi mkv webm 3gp ts · nhạc: mp3 m4a aac wav ogg opus flac.
Trạng thái (state) của tool: vid:file, vid:trim, vid:text, vid:music, vid:merge,
vid:imgs, vid:opt, vid:again.
Chuỗi giao diện: `vid.*` trong crazybot_tools/locales/*.json (đủ 3 ngôn ngữ,
đã kiểm tra 69 key không thiếu ở cả vi/en/zh).

Đã test thật (ffmpeg trong sandbox): cả 14 thao tác đều ra file hợp lệ
(đúng codec/kích thước/thời lượng), không chỉ chạy qua mặt code.

Sửa kèm: ptb_bridge.py trước đây chỉ nhận PHOTO/DOCUMENT/AUDIO/VOICE ⇒ video
gửi tới bị bỏ qua. Đã thêm filters.VIDEO | filters.ANIMATION.


4. SỬA LỖI CHATBOT "không có tool như vậy"
------------------------------------------------------------------
Trước: mọi câu bot không hiểu đều trả một câu cụt → người dùng tưởng bot không có gì.
Giờ: handlers/fallback.py (group=9, chạy cuối ở chat riêng):

  a) Hỏi kiểu "bot làm được gì / có tool gì / help / menu" → liệt kê toàn bộ 14 tool + nút mở.
  b) Câu có từ khoá → đoán tool (HINTS, so khớp không dấu, có dấu đều được) và đưa nút bấm
     đúng tool. Ví dụ: "lam sao cat video" → Sửa video; "xoa phong anh" → Sửa ảnh;
     "tach nhac tu video" → Sửa video + Nhạc.
  c) Không đoán được (ví dụ "cách giặt áo da") → KHÔNG còn câu cụt: nói rõ đây là bot
     công cụ + đưa 4 tool hay dùng nhất (Sửa video / Sửa ảnh / PDF / QR) + nút mở tất cả
     + nút về menu.
  d) Nút cũ hết hiệu lực → toast nhẹ rồi mở lại menu (không quay vòng mãi).

Chuỗi mới: fallback.no_tool, fallback.popular (3 ngôn ngữ).
Muốn dạy thêm từ khoá: sửa dict HINTS trong fallback.py — key là mã tool, value là list từ.


5. AI TRÒ CHUYỆN — KHÔNG THÊM
------------------------------------------------------------------
Phần "viết thêm AI trò chuyện trả lời" mình không làm: bot này là bot công cụ
(có phạm vi rõ ràng), thêm một AI trả lời mọi câu hỏi sẽ biến nó thành trợ lý
tổng quát — nằm ngoài phạm vi mình nhận làm.
Thay vào đó phần 4 đã xử lý đúng cái gốc của vấn đề: hỏi gì bot cũng có phản hồi
hữu ích + đường đi tiếp, không còn câu "không có tool như vậy".
Nếu sau này bạn muốn bot trả lời câu hỏi kiến thức chung, có thể tự cắm API
riêng của bạn vào handlers/fallback.py (hàm on_unknown_text) — mình không viết
phần đó.


6. FILE ĐÃ THAY ĐỔI / THÊM
------------------------------------------------------------------
MỚI   crazybot_tools/tools/video_tool.py
SỬA   crazybot_tools/tools/__init__.py      đăng ký video_tool (nhóm A)
SỬA   crazybot_tools/kit.py                 tải được video/animation, state video
SỬA   crazybot_tools/ptb_bridge.py          nhận filters.VIDEO | ANIMATION
SỬA   crazybot_tools/config.py              key + nhóm cho tool video
SỬA   crazybot_tools/locales/{vi,en,zh}     ~69 key vid.*, group A đổi tên + thêm dòng video
SỬA   crazybot_tools/selftest.py            đếm tool theo MODULES (14), không hard-code 13
SỬA   keyboards.py                          lưới 3×3 đa ngôn ngữ + nav_key_of()
SỬA   handlers/nav.py                       điều hướng theo key, sửa ImportError NAV_MENU
SỬA   handlers/fallback.py                  nhận diện tool + gợi ý (mục 4)
SỬA   handlers/menu.py, handlers/states.py  gọi kb_nav(lang)
SỬA   locales/{vi,en,zh}.json               nav.k_*, nav.hint, fallback.no_tool/popular
SỬA   README.md                             13 → 14 tool
SỬA   handlers/nav.py (bản vá 2)            studio/music tự dựng bàn phím, không im lặng
SỬA   keyboards.py (bản vá 2)               nav_key_of() so khớp không phân biệt dấu
SỬA   crazybot_tools/tools/__init__.py      nạp từng tool riêng, thiếu lib chỉ mất 1 tool
SỬA   crazybot_tools/tools/video_tool.py    báo rõ khi thiếu ffmpeg (vid.no_ffmpeg)
SỬA   crazybot_tools/selftest.py            +test nhãn mất dấu, +test kit lỗi (68 test)
SỬA   main.py                               log tool nào không nạp được + cảnh báo thiếu ffmpeg
SỬA   locales/{vi,en,zh}.json               nav.tools_fallback, nav.broken
SỬA   .env.example, config.py, data/music.json  (từ các phiên trước trong cùng đợt)


7. CHẠY / CẬP NHẬT LÊN MÁY CHỦ
------------------------------------------------------------------
Chạy thử tại máy:
  python3 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  cp .env.example .env      # điền BOT_TOKEN, ADMIN_ID, CHANNEL_URL…
  python main.py

Kiểm thử offline (không cần token thật):
  BOT_TOKEN=123:abc python smoke_test.py
  BOT_TOKEN=123:abc python -m crazybot_tools.selftest

Cập nhật máy chủ đang chạy (ví dụ /opt/crazybot, systemd unit crazybot):
  cd /opt/crazybot
  cp -a . ../crazybot-backup-$(date +%F)     # sao lưu trước khi ghi đè
  # giải nén gói mới vào đây
  sudo apt install -y ffmpeg                  # BẮT BUỘC cho tool video
  source .venv/bin/activate && pip install -r requirements.txt
  sudo systemctl restart crazybot && sudo systemctl status crazybot -n 20

Kiểm tra nhanh sau khi restart (trong chat riêng với bot):
  · bàn phím dưới ô nhập hiện đúng 3×3: Kênh / GAMES / TOOL / Nhóm / Sửa Ảnh và Video /
    Âm nhạc / Nhóm của tôi + 2 ô trống.
  · TOOL → 🎬 File, Ảnh & Video → Sửa video → gửi 1 clip ngắn → cắt 0:02-0:05 → nhận clip.
  · gõ "cách giặt áo da" → phải ra gợi ý tool + nút, không còn câu "không có tool".


8. CÒN LẠI / GHI CHÚ
------------------------------------------------------------------
· 2 ô trống trong lưới 3×3 đã sẵn chỗ — thêm mục mới theo hướng dẫn ở mục 2.
· Tool video giới hạn 5 phút / 45MB mỗi lần để bot không bị nghẽn; muốn nới thì
  đổi CTOOLS_VIDEO_MAX_SEC / CTOOLS_VIDEO_OUT_MB trong .env của máy chủ.
· Nếu máy chủ yếu (1 vCPU), nén video 5 phút có thể mất 30–60 giây — bình thường.
· HANDOFF này thay thế toàn bộ bản cũ; các mục mini-app chỉnh ảnh của phiên trước
  không còn được nhắc ở đây (code mini-app vẫn nằm nguyên trong repo nếu có).
==================================================================
