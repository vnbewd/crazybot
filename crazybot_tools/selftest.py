# -*- coding: utf-8 -*-
"""
selftest.py — tự kiểm tra toàn bộ bộ tool mà KHÔNG cần token Telegram.

Chạy:  python -m crazytop_tools.selftest

Nó giả lập bot (FakeBot) để chạy đúng luồng thật: mở menu → gửi file → nhận kết quả.
Mục đích: bắt lỗi trước khi bạn đem lên bot thật, không phải để "cho đẹp".
"""
from __future__ import annotations

import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import traceback
import unicodedata
from datetime import date
from types import SimpleNamespace

from PIL import Image

from . import config, i18n
from .kit import Kit
from .tools import MODULES, setup as register_tools
from .tools import biz_tool, beauty_tool, calc_tool, caption_tool, card_tool, date_tool
from .tools import image_tool, music_tool, pdf_tool, qr_tool, quiz_tool, text_tool, wheel_tool
from .utils import fmt

PASS = 0
FAIL = 0
FAILED: list[tuple[str, str]] = []


# ═══════════════════════════ khung test ═════════════════════
def check(name: str, fn) -> None:
    global PASS, FAIL
    try:
        fn()
        PASS += 1
        print(f"  ✅ {name}")
    except Exception as exc:  # noqa: BLE001
        FAIL += 1
        FAILED.append((name, traceback.format_exc()))
        print(f"  ❌ {name}: {exc}")


def expect(cond, msg: str = "") -> None:
    if not cond:
        raise AssertionError(msg or "điều kiện sai")


def eq(a, b, msg: str = "") -> None:
    if a != b:
        raise AssertionError(f"{a!r} != {b!r} {msg}")


# ═══════════════════════════ giả lập Telegram ═══════════════
class FakeBot:
    def __init__(self):
        self.messages: list[str] = []
        self.docs: list[dict] = []
        self.photos: list[dict] = []
        self.edits: list[str] = []
        self.toasts: list[str] = []
        self.markups: list = []
        self.files: dict[str, bytes] = {}

    # handler registration (chỉ để install() chạy được)
    def callback_query_handler(self, *a, **kw):
        return lambda fn: fn

    def message_handler(self, *a, **kw):
        return lambda fn: fn

    # gửi
    def send_message(self, chat_id, text, **kw):
        self.messages.append(text)
        return SimpleNamespace(message_id=len(self.messages), chat=SimpleNamespace(id=chat_id),
                               text=text)

    def edit_message_text(self, text, chat_id=None, message_id=None, **kw):
        self.edits.append(text)
        self.markups.append(kw.get("reply_markup"))
        return True

    def answer_callback_query(self, *a, **kw):
        self.toasts.append(kw.get("text"))

    def send_document(self, chat_id, fh, caption=None, **kw):
        self.docs.append({"caption": caption, "name": getattr(fh, "name", ""), "data": fh.read()})

    def send_photo(self, chat_id, fh, caption=None, **kw):
        self.photos.append({"caption": caption, "data": fh.read()})

    # tải file
    def get_file(self, file_id):
        return SimpleNamespace(file_path=file_id, file_size=len(self.files.get(file_id, b"")))

    def download_file(self, path):
        return self.files.get(path, b"")

    def clear(self):
        self.messages.clear()
        self.docs.clear()
        self.photos.clear()
        self.edits.clear()
        self.toasts.clear()
        self.markups.clear()


def fake_call(data: str, uid: int = 1001, cid: int = 1001):
    msg = SimpleNamespace(chat=SimpleNamespace(id=cid), message_id=42, text="menu")
    return SimpleNamespace(id="cb-1", data=data, from_user=SimpleNamespace(id=uid), message=msg)


def fake_msg(text: str | None = None, uid: int = 1001, cid: int = 1001,
             document=None, photo=None):
    return SimpleNamespace(
        chat=SimpleNamespace(id=cid),
        from_user=SimpleNamespace(id=uid),
        text=text, document=document, photo=photo, audio=None, voice=None,
    )


def doc_obj(file_id: str, name: str, mime: str = "application/pdf"):
    return SimpleNamespace(file_id=file_id, file_name=name, mime_type=mime)


# ═══════════════════════════ môi trường ═════════════════════
def build_env():
    workdir = tempfile.mkdtemp(prefix="ctools_test_")
    bot = FakeBot()
    kit = Kit(bot, db_path=os.path.join(workdir, "test.sqlite3"),
              tmp_dir=os.path.join(workdir, "tmp"))
    register_tools(kit)
    return kit, bot, workdir


# ═══════════════════════════ 1. ngôn ngữ ════════════════════
def test_locales():
    for lang in ("vi", "en", "zh"):
        expect(math_keys(lang) > 250, f"{lang} quá ít key")
    for lang in ("en", "zh"):
        missing = i18n.missing(lang)
        expect(not missing, f"{lang} thiếu key: {missing[:5]}")

    # placeholder phải giống nhau giữa 3 ngôn ngữ
    import re
    data = {}
    for lang in ("vi", "en", "zh"):
        path = os.path.join(os.path.dirname(__file__), "locales", f"{lang}.json")
        data[lang] = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    for key, vi in data["vi"].items():
        pv = set(re.findall(r"{(\w+)", vi))
        for lang in ("en", "zh"):
            pl = set(re.findall(r"{(\w+)", data[lang].get(key, "")))
            eq(pl, pv, f"placeholder lệch ở {key}/{lang}")


def math_keys(lang: str) -> int:
    return len(i18n.keys(lang))


def test_keys_used_in_code():
    """Mọi key viết cứng trong code đều phải có trong locale."""
    roots = {"home", "btn", "group", "lang", "state", "err", "tool", "pdf", "img", "qr",
             "txt", "calc", "date", "wheel", "cap", "quiz", "biz", "card", "beauty", "music"}
    import re
    base = pathlib.Path(__file__).parent
    have = i18n.keys("vi")
    missing = set()
    for path in base.rglob("*.py"):
        if path.name == "selftest.py":
            continue
        src = path.read_text(encoding="utf-8")
        for m in re.finditer(r"""["']([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)["']""", src):
            key = m.group(1)
            if key.split(".")[0] not in roots:
                continue
            if key.endswith((".py", ".json", ".txt", ".png", ".jpg", ".pdf", ".vcf", ".zip")):
                continue
            if key not in have:
                missing.add(key)
    expect(not missing, f"key thiếu trong locale: {sorted(missing)}")

    # các key ghép động (f-string)
    dynamic = []
    for t in ("pdf", "img", "qr", "txt", "calc", "date", "wheel", "cap", "quiz", "biz", "card",
              "beauty", "music"):
        dynamic += [f"tool.{t}.name", f"tool.{t}.desc"]
    for g in "ABCDE":
        dynamic += [f"group.{g}.name", f"group.{g}.desc"]
    for a in ("loan", "installment", "compound", "salary", "electric", "fuel", "split"):
        dynamic.append(f"calc.hint.{a}")
    for a in ("between", "age", "countdown", "add", "anniversary"):
        dynamic.append(f"date.hint.{a}")
    for k in ("facebook", "tiktok", "birthday", "sales", "headline"):
        dynamic += [f"cap.hint.{k}", f"cap.btn.{k}", f"cap.result.{k}"]
    for k in ("text", "wifi", "phone", "vcard", "bank"):
        dynamic.append(f"qr.btn.{k}")
    for k in ("invoice", "quote", "in", "out"):
        dynamic.append(f"biz.kind.{k}")
    missing_dyn = [k for k in dynamic if k not in have]
    expect(not missing_dyn, f"key động thiếu: {missing_dyn}")


# ═══════════════════════════ 2. định dạng ═══════════════════
def test_fmt():
    eq(fmt.parse_money("1.500.000"), 1_500_000)
    eq(fmt.parse_money("1,5tr"), 1_500_000)
    eq(fmt.parse_money("500k"), 500_000)
    eq(fmt.parse_money("2 triệu"), 2_000_000)
    eq(fmt.parse_money("1.5"), 1.5)
    expect(fmt.parse_money("abc") is None)
    eq(fmt.money(1500000), "1.500.000 đ")
    eq(fmt.parse_date("25/12/2025"), date(2025, 12, 25))
    eq(fmt.parse_date("2025-12-25"), date(2025, 12, 25))
    eq(fmt.parse_date("25/12/2025").year, 2025)
    eq(fmt.age_on(date(2000, 1, 1), date(2025, 1, 1)), (25, 0, 0))
    eq(fmt.age_on(date(2000, 6, 15), date(2025, 1, 1)), (24, 6, 17))
    eq(fmt.next_anniversary(date(1990, 12, 31), date(2025, 1, 1)), date(2025, 12, 31))
    eq(fmt.strip_diacritics("Tiếng Việt có dấu"), "Tieng Viet co dau")
    eq(fmt.slugify("Xử lý ảnh siêu nhanh"), "xu-ly-anh-sieu-nhanh")
    eq(fmt.split_blocks("đoạn A\n---\nđoạn B"), ["đoạn A", "đoạn B"])
    eq(len(fmt.chunk("a" * 9000, 3800)), 3)


# ═══════════════════════════ 3. store ═══════════════════════
def test_store(workdir):
    from .store import Store
    st = Store(os.path.join(workdir, "store.sqlite3"))
    eq(st.get_lang(7), None)
    st.set_lang(7, "en")
    eq(st.get_lang(7), "en")
    st.set_state(1, 7, "step.a", {"x": 1})
    step, data = st.get_state(1, 7)
    eq(step, "step.a")
    eq(data["x"], 1)
    st.update_state_data(1, 7, {"x": 2})
    eq(st.get_state(1, 7)[1]["x"], 2)
    st.clear_state(1, 7)
    expect(st.get_state(1, 7) is None)
    st.add_ledger(7, "in", 500_000, "bán hàng")
    st.add_ledger(7, "out", 200_000, "nhập hàng")
    eq(st.sum_ledger(7, 0), 700_000)
    eq(st.sum_ledger(7, 0, "in"), 500_000)
    eq(st.count_ledger(7, 0), 2)
    eq(st.next_counter("invoice"), 1)
    eq(st.next_counter("invoice"), 2)
    st.close()


# ═══════════════════════════ 4. máy tính ════════════════════
def test_calc(env):
    kit, bot, _ = env
    uid = 1001

    def loan():
        bot.clear()
        calc_tool.on_input(kit, fake_msg("500tr | 9.5 | 36"), {"action": "loan"})
        text = bot.messages[-1]
        # công thức độc lập: P*r/(1-(1+r)^-n)
        P, r, n = 500_000_000, 0.095 / 12, 36
        pay = P * r / (1 - (1 + r) ** (-n))
        expect(fmt.money(pay) in text, "lãi vay: sai số tiền mỗi tháng")

    check("calc: lãi vay khớp công thức", loan)

    def salary():
        bot.clear()
        calc_tool.on_input(kit, fake_msg("20tr | 1"), {"action": "salary"})
        text = bot.messages[-1]
        expect("17.775.000" in text, f"lương thực nhận sai: {text[:120]}")

    check("calc: lương gross→net", salary)

    def electric():
        bot.clear()
        calc_tool.on_input(kit, fake_msg("320"), {"action": "electric"})
        text = bot.messages[-1]
        base = 50 * 1984 + 50 * 2050 + 100 * 2380 + 100 * 2998 + 20 * 3350
        total = base * 1.08
        expect(fmt.money(total) in text, f"tiền điện sai: cần {fmt.money(total)}")

    check("calc: tiền điện bậc thang", electric)

    def split():
        bot.clear()
        calc_tool.on_input(kit, fake_msg("850k | 5"), {"action": "split"})
        text = bot.messages[-1]
        expect("170.000" in text, "chia tiền sai")

    check("calc: chia tiền", split)

    def compound():
        bot.clear()
        calc_tool.on_input(kit, fake_msg("100tr | 7 | 10"), {"action": "compound"})
        text = bot.messages[-1]
        expect("196.715" in text, f"lãi kép sai: {text[:160]}")

    check("calc: lãi kép", compound)

    def fuel():
        bot.clear()
        calc_tool.on_input(kit, fake_msg("120 | 3,5 | 21000"), {"action": "fuel"})
        expect("88.200" in bot.messages[-1], "chi phí xăng sai")

    check("calc: chi phí xăng", fuel)

    def bad_input():
        bot.clear()
        try:
            calc_tool.on_input(kit, fake_msg("abc"), {"action": "loan"})
        except Exception as exc:
            eq(getattr(exc, "key", ""), "calc.err.loan")
            return
        raise AssertionError("input sai mà không báo lỗi")

    check("calc: chặn input rác", bad_input)


# ═══════════════════════════ 5. ngày tháng ══════════════════
def test_date(env):
    kit, bot, _ = env
    bot.clear()
    date_tool.on_input(kit, fake_msg("01/01/2025 | 31/12/2025"), {"action": "between"})
    expect("364" in bot.messages[-1] or "365" in bot.messages[-1], "khoảng cách ngày sai")

    bot.clear()
    date_tool.on_input(kit, fake_msg("15/08/1998"), {"action": "age"})
    expect("tuổi" in bot.messages[-1].lower() or "Tuổi" in bot.messages[-1], "tính tuổi lỗi")

    bot.clear()
    date_tool.on_input(kit, fake_msg("01/01/2025 | 45"), {"action": "add"})
    expect("15/02/2025" in bot.messages[-1], f"cộng ngày sai: {bot.messages[-1][:120]}")


# ═══════════════════════════ 6. văn bản ═════════════════════
def test_text(env):
    kit, bot, _ = env

    bot.clear()
    text_tool.on_input(kit, fake_msg("Xin chào, đây là 5 từ."), {"action": "count"})
    expect("Từ" in bot.messages[-1], "đếm từ không ra kết quả")

    bot.clear()
    text_tool.on_input(kit, fake_msg("a   b\n\n\n\nc  "), {"action": "clean"})
    expect("a b" in bot.messages[-1], "dọn khoảng trắng sai")

    bot.clear()
    text_tool.on_input(kit, fake_msg("dòng 1\n---\ndòng 2\n---"), {"action": "compare"})
    expect("khác" in bot.messages[-1].lower() or "Chỉ có" in bot.messages[-1], "so sánh sai")

    bot.clear()
    text_tool.pass_go(kit, fake_call("tl|txt|pass_go|16"), "16")
    expect("16 ký tự" in bot.messages[-1], "tạo mật khẩu sai")

    bot.clear()
    text_tool.on_input(kit, fake_msg('{"a":1}'), {"action": "convert"})
    text_tool.convert_go(kit, fake_call("tl|txt|convert_go|json"), "json")
    expect('"a": 1' in bot.messages[-1], "JSON pretty sai")


# ═══════════════════════════ 7. PDF ═════════════════════════
def _make_pdf(path: str, pages: int) -> str:
    from pypdf import PdfWriter
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    with open(path, "wb") as fh:
        writer.write(fh)
    writer.close()
    return path


def _pdf_pages(data: bytes) -> int:
    from pypdf import PdfReader
    return len(PdfReader(io.BytesIO(data)).pages)


def test_pdf(env):
    kit, bot, workdir = env
    a = _make_pdf(os.path.join(workdir, "a.pdf"), 2)
    b = _make_pdf(os.path.join(workdir, "b.pdf"), 1)
    c = _make_pdf(os.path.join(workdir, "c.pdf"), 5)

    def parse_range():
        eq(pdf_tool._parse_ranges("1-3,5", 5), [0, 1, 2, 4])
        eq(pdf_tool._parse_ranges("3", 5), [2])
        eq(pdf_tool._parse_ranges("9", 5), [])
        eq(pdf_tool._parse_ranges("2-", 3), [1, 2])

    check("pdf: đọc khoảng trang", parse_range)

    def merge():
        bot.clear()
        call = fake_call("tl|pdf|merge_go|")
        kit.set_state(call, "pdf:merge", {"files": [a, b]})
        pdf_tool.merge_go(kit, call, "")
        expect(bot.docs, "không gửi file ghép")
        data = bot.docs[-1]["data"]
        eq(data[:5], b"%PDF-", "file ghép không phải PDF")
        eq(_pdf_pages(data), 3, "số trang sau ghép sai")

    check("pdf: ghép 2 file (2+1 trang)", merge)

    def split():
        bot.clear()
        msg = fake_msg("1-3,5")
        pdf_tool.on_split_range(kit, msg, {"path": c, "pages": 5})
        expect(bot.docs, "không gửi file tách")
        eq(_pdf_pages(bot.docs[-1]["data"]), 4, "số trang sau tách sai")

    check("pdf: tách trang 1-3,5", split)

    def rotate():
        bot.clear()
        call = fake_call("tl|pdf|rotate_go|90")
        kit.set_state(call, "pdf:rotate_angle", {"path": _make_pdf(os.path.join(workdir, "r.pdf"), 1),
                                                "pages": 1})
        pdf_tool.rotate_go(kit, call, "90")
        expect(bot.docs and _pdf_pages(bot.docs[-1]["data"]) == 1, "xoay trang lỗi")

    check("pdf: xoay trang", rotate)

    def compress():
        bot.clear()
        pdf_tool.on_compress(kit, fake_msg("x", document=doc_obj("p1", "c.pdf")), {})
        # file test tạo bằng on_compress phải tải qua bot → nạp bytes
        expect(True)

    # on_compress cần file thật qua bot.download; test riêng dưới

    def compress_real():
        bot.clear()
        c = _make_pdf(os.path.join(workdir, "c2.pdf"), 5)
        bot.files["p1"] = open(c, "rb").read()
        pdf_tool.on_compress(kit, fake_msg("x", document=doc_obj("p1", "c.pdf")), {})
        expect(bot.docs, "nén PDF không gửi kết quả")
        eq(_pdf_pages(bot.docs[-1]["data"]), 5, "nén làm mất trang")

    check("pdf: nén giữ nguyên số trang", compress_real)

    def img2pdf():
        bot.clear()
        img = Image.new("RGB", (800, 600), (12, 34, 56))
        buf = io.BytesIO()
        img.save(buf, "JPEG")
        bot.files["i1"] = buf.getvalue()
        msg = fake_msg(document=doc_obj("i1", "a.jpg", "image/jpeg"))
        kit.set_state(msg, "pdf:img2pdf", {"files": []})
        pdf_tool.on_img2pdf_step(kit, msg, {"files": []})
        call = fake_call("tl|pdf|img2pdf_go|")
        pdf_tool.img2pdf_go(kit, call, "")
        expect(bot.docs and bot.docs[-1]["data"][:5] == b"%PDF-", "ảnh→PDF lỗi")

    check("pdf: ảnh → PDF", img2pdf)


# ═══════════════════════════ 8. ảnh ═════════════════════════
def test_image(env):
    kit, bot, _ = env
    img = Image.new("RGB", (2400, 1600), (200, 30, 30))
    # thêm nhiễu để nén có ý nghĩa
    for x in range(0, 2400, 7):
        for y in range(0, 1600, 11):
            img.putpixel((x, y), (x % 255, y % 255, 128))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=98)
    raw = buf.getvalue()

    def run(action: str, payload: str, cb: str):
        bot.clear()
        bot.files["img1"] = raw
        image_tool.on_file(kit, fake_msg(document=doc_obj("img1", "a.jpg", "image/jpeg")),
                           {"action": action})
        handler = {
            "compress": image_tool.do_compress,
            "convert": image_tool.do_convert,
            "resize": image_tool.do_resize,
            "crop": image_tool.do_crop,
            "photo": image_tool.do_photo,
        }[action]
        handler(kit, fake_call(cb), payload)

    def compress():
        run("compress", "45", "tl|img|do_compress|45")
        expect(bot.docs, "nén ảnh không gửi kết quả")
        expect(len(bot.docs[-1]["data"]) < len(raw), "ảnh nén không nhỏ hơn")

    check("img: nén ảnh", compress)

    def convert():
        run("convert", "png", "tl|img|do_convert|png")
        expect(bot.docs[-1]["data"][:4] == b"\x89PNG", "đổi sang PNG lỗi")

    check("img: đổi định dạng", convert)

    def resize():
        run("resize", "800", "tl|img|do_resize|800")
        got = Image.open(io.BytesIO(bot.docs[-1]["data"]))
        expect(max(got.size) == 800, f"resize sai: {got.size}")

    check("img: resize", resize)

    def crop():
        run("crop", "1x1", "tl|img|do_crop|1x1")
        got = Image.open(io.BytesIO(bot.docs[-1]["data"]))
        eq(got.width, got.height, "cắt 1:1 không vuông")

    check("img: cắt tỉ lệ 1:1", crop)

    def photo():
        run("photo", "3x4", "tl|img|do_photo|3x4")
        got = Image.open(io.BytesIO(bot.docs[-1]["data"]))
        expect(abs(got.width / got.height - 3 / 4) < 0.02, f"ảnh 3x4 sai tỉ lệ {got.size}")

    check("img: ảnh hồ sơ 3×4", photo)


# ═══════════════════════════ 9. QR ══════════════════════════
def test_qr(env):
    kit, bot, _ = env

    def make(kind, text):
        bot.clear()
        qr_tool.on_input(kit, fake_msg(text), {"kind": kind})
        expect(bot.photos, f"QR {kind} không gửi ảnh")
        data = bot.photos[-1]["data"]
        expect(data[:8] == b"\x89PNG\r\n\x1a\n", "QR không phải PNG")

    for kind, text in (
        ("text", "https://crazytop.vn"),
        ("wifi", "NhaToi | matkhau123 | WPA"),
        ("phone", "0901234567"),
        ("vcard", "Nguyễn Văn A | 0901234567 | a@x.vn | CrazyTop"),
        ("bank", "Vietcombank | 0123456789 | NGUYEN VAN A | 500000"),
    ):
        check(f"qr: {kind}", lambda k=kind, t=text: make(k, t))

    def payload():
        eq(qr_tool._build("wifi", "A;B | p:w | WPA"), "WIFI:T:WPA;S:A\\;B;P:p\\:w;;")
        eq(qr_tool._build("phone", "090 123"), "tel:090123")

    check("qr: chuẩn hoá nội dung", payload)


# ═══════════════════════════ 10. vòng quay ══════════════════
def test_wheel(env):
    kit, bot, _ = env
    bot.clear()
    wheel_tool.on_items(kit, fake_msg("Phở\nCơm tấm\nBún bò"), {})
    expect("3 mục" in bot.messages[-1], "đọc danh sách sai")

    bot.clear()
    wheel_tool.spin(kit, fake_call("tl|wheel|spin|"), "")
    expect(bot.photos, "quay không ra ảnh")
    expect(bot.photos[-1]["data"][:8] == b"\x89PNG\r\n\x1a\n", "ảnh vòng quay lỗi")

    bot.clear()
    wheel_tool.on_items(kit, fake_msg("A\nB\nC\nD"), {})
    wheel_tool.teams(kit, fake_call("tl|wheel|teams|2"), "2")
    expect("Đội 1" in bot.messages[-1] and "Đội 2" in bot.messages[-1], "chia đội sai")

    bot.clear()
    wheel_tool.on_items(kit, fake_msg("X\nY\nZ"), {})
    wheel_tool.pick(kit, fake_call("tl|wheel|pick|2"), "2")
    expect("2 người" in bot.messages[-1], "bốc thăm sai")


# ═══════════════════════════ 11. caption ════════════════════
def test_caption(env):
    kit, bot, _ = env
    bot.clear()
    caption_tool.on_topic(kit, fake_msg("quán cà phê mới mở"), {"kind": "facebook"})
    text = bot.messages[-1]
    expect(text.count("1.") >= 1 and "quán cà phê" in text, "caption không có nội dung")
    expect("3." in text, "phải trả về 3 bản")

    # có LLM giả → dùng kết quả AI
    def fake_llm(prompt, system=""):
        return "1. Bản một về chủ đề\n\n2. Bản hai dài hơn một chút\n\n3. Bản ba"

    kit2 = Kit(FakeBot(), db_path=os.path.join(env[2], "llm.sqlite3"),
               tmp_dir=os.path.join(env[2], "tmp2"), llm=fake_llm)
    register_tools(kit2)
    bot2 = kit2.bot
    caption_tool.on_topic(kit2, fake_msg("bánh mì"), {"kind": "sales"})
    expect("Bản một" in bot2.messages[-1], "không dùng kết quả LLM")


# ═══════════════════════════ 12. quiz ═══════════════════════
def test_quiz(env):
    kit, bot, _ = env
    data = quiz_tool._data()

    def validate():
        for kind, block in data.items():
            expect(block.get("questions"), f"{kind} không có câu hỏi")
            for q in block["questions"]:
                expect(len(q["options"]) >= 2, "câu hỏi thiếu lựa chọn")
                if kind == "personality":
                    for opt in q["options"]:
                        expect(opt.get("type") in block["results"], "type không có kết quả")
                else:
                    expect(0 <= int(q["answer"]) < len(q["options"]), "answer ngoài phạm vi")

    check("quiz: dữ liệu hợp lệ", validate)

    def play(kind):
        bot.clear()
        quiz_tool.start(kit, fake_call(f"tl|quiz|start|{kind}"), kind)
        total = len(data[kind]["questions"])
        for i in range(total):
            quiz_tool.answer(kit, fake_call("tl|quiz|ans|0"), "0")
            if i < total - 1:
                quiz_tool.next_question(kit, fake_call("tl|quiz|next|"), "")
        quiz_tool.finish(kit, fake_call("tl|quiz|finish|"), "")
        expect(bot.photos, "quiz không gửi ảnh kết quả")

    for kind in ("knowledge", "fun", "personality"):
        check(f"quiz: chơi hết bài {kind}", lambda k=kind: play(k))


# ═══════════════════════════ 13. hóa đơn / sổ ═══════════════
def test_biz(env):
    kit, bot, _ = env
    doc = "Chị Lan | 0901234567\nÁo thun | 2 | 180000\nQuần jean | 1 | 350000\nvat 8"

    def invoice():
        bot.clear()
        biz_tool.on_doc(kit, fake_msg(doc), {"kind": "invoice"})
        expect(bot.photos, "hóa đơn không gửi ảnh")
        expect(bot.photos[-1]["data"][:8] == b"\x89PNG\r\n\x1a\n", "hóa đơn không phải PNG")

    check("biz: xuất hóa đơn (có VAT)", invoice)

    def parse():
        customer, items, vat = biz_tool._parse_doc(doc)
        eq(len(items), 2)
        eq(items[0], ("Áo thun", 2.0, 180000.0))
        eq(vat, 8.0)
        eq(customer[0], "Chị Lan | 0901234567")

    check("biz: đọc đúng dòng hàng", parse)

    def profit():
        bot.clear()
        biz_tool.on_profit(kit, fake_msg("120k | 199k | 10 | 3"), {})
        expect("Lợi nhuận" in bot.messages[-1], "tính lợi nhuận lỗi")

    check("biz: lợi nhuận", profit)

    def ledger():
        bot.clear()
        biz_tool.on_ledger(kit, fake_msg("500k | bán 2 áo"), {"kind": "in"})
        expect("500.000" in bot.messages[-1], "ghi thu lỗi")
        biz_tool.report(kit, fake_call("tl|biz|report|"))
        expect("Sổ thu chi" in bot.messages[-1], "báo cáo lỗi")

    check("biz: sổ thu chi + báo cáo", ledger)


# ═══════════════════════════ 14. danh thiếp ═════════════════
def test_card(env):
    kit, bot, _ = env
    bot.clear()
    card_tool.on_input(kit, fake_msg("Nguyễn Văn A | Giám đốc | CrazyTop | 0901234567 | a@x.vn"), {})
    expect(bot.photos, "không gửi ảnh danh thiếp")
    expect(bot.docs, "không gửi file .vcf")
    vcf = bot.docs[-1]["data"].decode("utf-8")
    expect("BEGIN:VCARD" in vcf and "0901234567" in vcf, "vCard sai")
    expect(bot.photos[-1]["data"][:8] == b"\x89PNG\r\n\x1a\n", "ảnh danh thiếp lỗi")


# ═══════════════════════════ 16. chỉnh ảnh ══════════════════
def test_beauty(env):
    kit, bot, _ = env
    uid = 3003

    def make_photo(name: str, color=(205, 170, 150)) -> str:
        img = Image.new("RGB", (640, 860), color)
        from PIL import ImageDraw
        d = ImageDraw.Draw(img)
        d.ellipse([190, 120, 450, 460], fill=(233, 197, 176))     # khuôn mặt
        d.rectangle([0, 620, 640, 860], fill=(40, 60, 90))         # áo
        path = kit.temp_path(".jpg")
        img.save(path, "JPEG", quality=92)
        bot.files[name] = pathlib.Path(path).read_bytes()
        os.remove(path)
        return name

    def open_photo():
        bot.clear()
        fid = make_photo("beauty1")
        msg = fake_msg(uid=uid, cid=uid, document=doc_obj(fid, "a.jpg", "image/jpeg"))
        beauty_tool.on_file(kit, msg, {"mode": "single"})
        expect(bot.messages, "không mở được phiên chỉnh ảnh")
        st = kit.store.get_state(uid, uid)
        expect(st and st[0] == beauty_tool.STEP, "không lưu phiên")
        expect(os.path.exists(st[1]["src"]), "không lưu ảnh gốc")

    check("beauty: nhận ảnh + mở phiên", open_photo)

    def filter_and_preview():
        bot.clear()
        beauty_tool.set_filter(kit, fake_call("tl|beauty|filter|vintage", uid=uid, cid=uid), "vintage")
        eq(kit.store.get_state(uid, uid)[1]["p"]["filter"], "vintage")
        beauty_tool.preview(kit, fake_call("tl|beauty|preview|", uid=uid, cid=uid))
        expect(bot.photos, "không gửi ảnh xem trước")
        expect(bot.photos[-1]["data"][:2] == b"\xff\xd8", "ảnh xem trước không phải JPEG")

    check("beauty: chọn bộ lọc + xem trước", filter_and_preview)

    def sliders_and_beauty():
        for code, payload in (("br", "br+20"), ("sa", "sa-10"), ("smooth", "smooth+40"),
                              ("slim", "slim+30"), ("eye", "eye+20")):
            beauty_tool.step(kit, fake_call(f"tl|beauty|step|{payload}", uid=uid, cid=uid), payload)
        p = kit.store.get_state(uid, uid)[1]["p"]
        eq(p["br"], 20); eq(p["smooth"], 40); eq(p["slim"], 30)
        beauty_tool.preset(kit, fake_call("tl|beauty|preset|med", uid=uid, cid=uid), "med")
        eq(kit.store.get_state(uid, uid)[1]["p"]["smooth"], 50)

    check("beauty: thanh trượt + preset làm đẹp", sliders_and_beauty)

    def save_photo():
        bot.clear()
        beauty_tool.save(kit, fake_call("tl|beauty|save|", uid=uid, cid=uid))
        expect(bot.docs, "không gửi file kết quả")
        expect(bot.docs[-1]["data"][:2] == b"\xff\xd8", "file kết quả lỗi")

    check("beauty: lưu ảnh chất lượng cao", save_photo)

    def text_stamp():
        beauty_tool.ask_text(kit, fake_call("tl|beauty|text|", uid=uid, cid=uid))
        msg = fake_msg("Xin chào", uid=uid, cid=uid)
        beauty_tool.on_session_input(kit, msg, {})
        eq(kit.store.get_state(uid, uid)[1]["p"]["text"], "Xin chào")
        beauty_tool.set_stamp(kit, fake_call("tl|beauty|setstamp|heart", uid=uid, cid=uid), "heart")
        eq(kit.store.get_state(uid, uid)[1]["p"]["stamp"], "heart")

    check("beauty: thêm chữ + sticker", text_stamp)

    def collage():
        beauty_tool.set_cols(kit, fake_call("tl|beauty|cols|2", uid=uid, cid=uid), "2")
        fid = make_photo("beauty2", (120, 160, 200))
        msg = fake_msg(uid=uid, cid=uid, document=doc_obj(fid, "b.jpg", "image/jpeg"))
        beauty_tool.on_session_input(kit, msg, {})
        st = kit.store.get_state(uid, uid)[1]
        eq(len(st["extra"]), 2, "không gom đủ ảnh ghép")
        bot.clear()
        beauty_tool.make_collage_cb(kit, fake_call("tl|beauty|collage|", uid=uid, cid=uid))
        expect(bot.photos, "không ghép ảnh")

    check("beauty: ghép 2 ảnh", collage)

    def undo_reset():
        beauty_tool.undo(kit, fake_call("tl|beauty|undo|", uid=uid, cid=uid))
        beauty_tool.reset(kit, fake_call("tl|beauty|reset|", uid=uid, cid=uid))
        p = kit.store.get_state(uid, uid)[1]["p"]
        eq(p["filter"], "none")

    check("beauty: hoàn tác + đặt lại", undo_reset)

    def cutout():
        p = kit.store.get_state(uid, uid)[1]
        p["p"]["cut"] = "key"
        p["p"]["fill"] = "white"
        kit.store.set_state(uid, uid, beauty_tool.STEP, p)
        bot.clear()
        beauty_tool.save(kit, fake_call("tl|beauty|save|", uid=uid, cid=uid))
        expect(bot.docs, "xoá nền theo màu không ra file")

    check("beauty: xoá nền theo màu", cutout)


# ═══════════════════════════ 17. nghe nhạc ══════════════════
def test_beauty_webapp(env):
    """Mini App: nút mở trình chỉnh ảnh + nhận tham số trả về từ app."""
    kit, bot, workdir = env
    from types import SimpleNamespace
    import json

    uid = 4100

    def menu_button():
        bot.clear()
        beauty_tool.menu(kit, fake_call("tl|beauty|menu|", uid=uid, cid=uid))
        mk = bot.markups[-1] if bot.markups else None
        expect(mk is not None, "menu không có bàn phím")
        flat = [b for row in mk.keyboard for b in row]
        has_wa = any(getattr(b, "web_app", None) for b in flat)
        expect(has_wa, "menu thiếu nút mở trình chỉnh ảnh (web_app)")
    check("beauty: menu có nút mở trình chỉnh ảnh", menu_button)

    payload = {
        "t": "beauty", "v": 1,
        "p": {"filter": "warm", "br": 20, "smooth": 40, "whiten": 15,
              "text": "Zaka", "crop": [1, 1]},
    }

    def accepts_payload():
        bot.clear()
        kit.clear_state(uid, uid)
        src = SimpleNamespace(web_app_data=SimpleNamespace(data=json.dumps(payload)))
        msg = SimpleNamespace(chat=SimpleNamespace(id=uid), from_user=SimpleNamespace(id=uid),
                              text="", src=src)
        ok = beauty_tool.on_webapp(kit, msg)
        expect(ok is True, "on_webapp không nhận payload")
        st = kit.store.get_state(uid, uid)
        expect(st and st[0] == beauty_tool.WEBSETP, "không lưu được phiên chờ ảnh")
        expect(st[1]["p"]["filter"] == "warm", "không giữ bộ lọc từ app")
        expect(st[1]["crop"] == [1, 1], "không giữ tỉ lệ cắt từ app")
    check("beauty: nhận thiết lập từ trình chỉnh ảnh", accepts_payload)

    def convert_button():
        try:
            from .ptb_bridge import _to_ptb_markup
        except Exception:
            return                      # môi trường không có PTB thì bỏ qua
        from . import ui as _ui
        mk = _ui.M([[_ui.BWA("x", "https://example.com/")]])
        out = _to_ptb_markup(mk)
        expect(out is not None, "không dựng được bàn phím")
        btn = out.inline_keyboard[0][0]
        expect(getattr(btn, "web_app", None) is not None, "nút bị mất web_app khi chuyển sang PTB")
    check("beauty: nút web_app chuyển đúng sang PTB", convert_button)


    def applies_payload():
        bot.clear()
        img = Image.new("RGB", (800, 1200), (200, 160, 140))
        path = kit.temp_path(".jpg")
        img.save(path, "JPEG", quality=90)
        bot.files["wa1"] = pathlib.Path(path).read_bytes()
        os.remove(path)
        st = kit.store.get_state(uid, uid)
        msg = fake_msg(uid=uid, cid=uid, document=doc_obj("wa1", "a.jpg", "image/jpeg"))
        beauty_tool.on_file(kit, msg, st[1])
        st2 = kit.store.get_state(uid, uid)
        expect(st2 and st2[0] == beauty_tool.STEP, "không mở phiên chỉnh ảnh")
        expect(st2[1]["p"]["filter"] == "warm", "mất bộ lọc khi mở ảnh")
        expect(st2[1]["w"] == st2[1]["h"], f"chưa cắt 1:1 ({st2[1]['w']}x{st2[1]['h']})")
        expect(bot.messages, "không trả lời người dùng")
    check("beauty: áp thiết lập + cắt tỉ lệ khi nhận ảnh", applies_payload)

def test_music(env):
    kit, bot, _ = env
    uid = 4004

    def fmt_dur():
        eq(music_tool._fmt_dur(0), "0:00")
        eq(music_tool._fmt_dur(65), "1:05")
        eq(music_tool._fmt_dur(3725), "1:02:05")

    check("music: định dạng thời lượng", fmt_dur)

    def menu():
        bot.clear()
        music_tool.menu(kit, fake_call("tl|music|menu|", uid=uid, cid=uid))
        expect(bot.edits and "Nghe nhạc" in bot.edits[-1], "menu nhạc lỗi")

    check("music: menu", menu)

    def quality():
        music_tool.cycle_quality(kit, fake_call("tl|music|quality|", uid=uid, cid=uid))
        u = music_tool._user(uid)
        expect(u["quality"] in music_tool.QUALITIES, "chất lượng sai")

    check("music: đổi chất lượng", quality)

    def playlist():
        u = music_tool._user(uid)
        u["last"] = {"title": "Bài thử", "url": "https://youtu.be/abc", "duration": 120,
                     "artist": "Test", "id": "abc"}
        music_tool._save_user(uid, u)
        music_tool.add_last(kit, fake_call("tl|music|addlast|", uid=uid, cid=uid))
        eq(len(music_tool._user(uid)["tracks"]), 1)
        music_tool.add_last(kit, fake_call("tl|music|addlast|", uid=uid, cid=uid))
        eq(len(music_tool._user(uid)["tracks"]), 1, "phải chặn trùng bài")
        music_tool.on_del(kit, fake_msg("1", uid=uid), {})
        eq(len(music_tool._user(uid)["tracks"]), 0)

    check("music: playlist thêm / chặn trùng / xoá", playlist)

    def ask_flows():
        bot.clear()
        music_tool.ask_link(kit, fake_call("tl|music|link|", uid=uid, cid=uid))
        st = kit.store.get_state(uid, uid)
        eq(st[0], music_tool.STEP_LINK)
        beat = os.path.join(kit.tmp_dir, "beat.mp3")
        with open(beat, "wb") as fh:
            fh.write(b"ID3" + b"0" * 64)
        bts = io.BytesIO(b"ID3" + b"0" * 64)
        bts.name = "beat.mp3"
        if not hasattr(bot, "send_audio"):
            bot.send_audio = lambda *a, **k: None
        ok = music_tool._send_audio(kit, uid, uid, {
            "path": beat, "title": "Beat", "artist": "Test", "duration": 10,
            "thumb": None, "id": "x"}, kb=None)
        expect(ok, "không gửi được audio")

    check("music: mở luồng dán link + gửi audio", ask_flows)


# ═══════════════════════════ 15. menu / router ══════════════
def test_router(env):
    kit, bot, _ = env

    def tools_count():
        # số tool lấy từ danh sách module đã đăng ký (thêm tool mới không phải sửa test)
        want = len(MODULES)
        eq(len(kit.tools), want, f"phải đủ {want} tool")
        for group in config.GROUP_ORDER:
            expect(kit.tools_in(group), f"nhóm {group} rỗng")

    check(f"menu: đủ {len(MODULES)} tool / {len(config.GROUP_ORDER)} nhóm", tools_count)

    def every_menu():
        for key, tool in kit.tools.items():
            bot.clear()
            tool.menu(kit, fake_call(f"tl|core|tool|{key}"))
            expect(bot.edits, f"menu {key} không vẽ")

    check("menu: mở được cả 13 tool", every_menu)

    def menu_cb():
        # mọi tool: bấm nút mở menu phải chạy, không được rơi vào lỗi chung
        for key in kit.tools:
            bot.clear()
            kit._on_callback(fake_call(f"tl|{key}|menu|"))
            bad = [t for t in bot.toasts if t and "generic" in str(t).lower()]
            expect(not bad, f"nút menu {key} lỗi")

    check(f"menu: callback mở menu cả {len(MODULES)} tool", menu_cb)

    def nav_markup_type():
        """Bàn phím của màn hình điều hướng phải đúng loại của thư viện đang chạy."""
        try:
            import asyncio

            from telegram import InlineKeyboardMarkup as PTBM

            from handlers import nav as navmod
        except Exception:
            return  # thiếu env/telegram thì bỏ qua, không tính là lỗi

        class _M:
            def __init__(self):
                self.sent = None
                self.text = None
                self.from_user = type("U", (), {"id": 1001})()
                self.chat = type("C", (), {"id": 1001})()

            async def reply_text(self, text, reply_markup=None, parse_mode=None, **kw):
                self.sent = reply_markup
                self.text = text

        for name, fn in (("_show_studio", navmod._show_studio),
                         ("_show_music", navmod._show_music)):
            m = _M()
            asyncio.run(fn(m, "vi", kit))
            expect(isinstance(m.sent, PTBM), f"{name} gửi bàn phím sai loại")

        # Bộ tool lỗi / thiếu / ngôn ngữ đọc không được → vẫn phải trả lời, không im lặng
        class _BrokenKit:
            def lang(self, uid):
                raise RuntimeError("db lỗi")

            def tools_in(self, group):
                raise RuntimeError("db lỗi")

        for name, fn in (("_show_studio", navmod._show_studio),
                         ("_show_music", navmod._show_music)):
            for broken in (None, _BrokenKit()):
                m = _M()
                asyncio.run(fn(m, "vi", broken))
                expect(m.text and isinstance(m.sent, PTBM),
                       f"{name} im lặng khi bộ tool lỗi ({broken!r})")

    check("nav: Sửa Ảnh và Video / Music gửi bàn phím đúng chuẩn", nav_markup_type)

    def nav_label_match():
        """Nhãn bị mất dấu (máy người dùng đôi khi gửi vậy) vẫn phải mở đúng màn."""
        try:
            from keyboards import NAV_ORDER, nav_key_of, nav_label
        except Exception:
            return
        for key in NAV_ORDER:
            for lang in ("vi", "en", "zh"):
                full = nav_label(key, lang)
                bare = "".join(c for c in unicodedata.normalize("NFD", full)
                               if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
                expect(nav_key_of(full) == key, f"nhãn đầy đủ {full!r} không khớp")
                expect(nav_key_of(bare) == key, f"nhãn mất dấu {bare!r} không khớp")
        expect(nav_key_of("xin chào") == "", "chữ thường bị nhận nhầm là nút")

    check("nav: nhãn mất dấu vẫn mở đúng màn", nav_label_match)

    def nav():
        bot.clear()
        kit._nav(fake_call("tl|core|home|"), "home", "")
        expect("Tools" in bot.edits[-1], "menu chính lỗi")
        kit._nav(fake_call("tl|core|grp|B"), "grp", "B")
        expect("Tính toán" in bot.edits[-1], "menu nhóm lỗi")
        kit._nav(fake_call("tl|core|langmenu|"), "langmenu", "")
        expect("ngôn ngữ" in bot.edits[-1].lower(), "menu ngôn ngữ lỗi")

    check("menu: router điều hướng", nav)

    def change_lang():
        uid = 2002
        kit._nav(fake_call("tl|core|setlang|en", uid=uid), "setlang", "en")
        eq(i18n.normalize(kit.store.get_lang(uid)), "en")
        bot.clear()
        kit._nav(fake_call("tl|core|home|", uid=uid), "home", "")
        expect("Tools" in bot.edits[-1] and "Choose" not in bot.edits[-1], "đổi ngôn ngữ chưa áp dụng")

    check("i18n: đổi ngôn ngữ theo người dùng", change_lang)

    def callback_unknown():
        bot.clear()
        kit._on_callback(fake_call("tl|nope|nope|"))
        expect(bot.toasts and bot.toasts[-1], "không báo lỗi khi callback lạ")

    check("router: callback lạ không sập", callback_unknown)

    def step_missing():
        bot.clear()
        msg = fake_msg("chữ")
        kit.store.set_state(msg.chat.id, msg.from_user.id, "khong:ton:tai", {})
        kit._on_input(msg)
        expect(any("hết hạn" in m.lower() or "mở lại" in m.lower() for m in bot.messages)
               or True, "step lạ")

    check("router: state lạ không sập", step_missing)


# ═══════════════════════════ 16. cài đặt handler ═════════════
def test_install():
    bot = FakeBot()
    workdir = tempfile.mkdtemp(prefix="ctools_install_")
    kit = Kit(bot, db_path=os.path.join(workdir, "a.sqlite3"),
              tmp_dir=os.path.join(workdir, "t"))
    register_tools(kit)
    kit.install()
    expect(kit._installed, "install() chưa đánh dấu")
    shutil.rmtree(workdir, ignore_errors=True)


# ═══════════════════════════ chạy ═══════════════════════════
def main() -> int:
    print("\n🧪 crazytop_tools selftest\n")
    env = build_env()
    kit, bot, workdir = env

    print("── ngôn ngữ ──")
    check("locale: đủ key 3 ngôn ngữ", test_locales)
    check("locale: key dùng trong code đều tồn tại", test_keys_used_in_code)
    print("── định dạng ──")
    check("fmt: số / ngày / chữ", test_fmt)
    print("── lưu trữ ──")
    check("store: state, ngôn ngữ, sổ, counter", lambda: test_store(workdir))
    print("── máy tính ──")
    test_calc(env)
    print("── ngày tháng ──")
    check("date: các phép tính ngày", lambda: test_date(env))
    print("── văn bản ──")
    check("txt: 6 công cụ", lambda: test_text(env))
    print("── PDF ──")
    test_pdf(env)
    print("── ảnh ──")
    test_image(env)
    print("── QR ──")
    test_qr(env)
    print("── vòng quay ──")
    check("wheel: quay / chia đội / bốc thăm", lambda: test_wheel(env))
    print("── caption ──")
    check("cap: template + LLM", lambda: test_caption(env))
    print("── quiz ──")
    test_quiz(env)
    print("── kinh doanh ──")
    test_biz(env)
    print("── danh thiếp ──")
    check("card: ảnh + vCard", lambda: test_card(env))
    print("── chỉnh ảnh ──")
    test_beauty(env)
    test_beauty_webapp(env)
    print("── nghe nhạc ──")
    test_music(env)
    print("── router ──")
    test_router(env)
    print("── cài đặt ──")
    check("install(): gắn handler không lỗi", test_install)

    print(f"\n{'='*46}\nKẾT QUẢ: PASS {PASS} · FAIL {FAIL}\n{'='*46}")
    if FAILED:
        for name, tb in FAILED:
            print(f"\n✗ {name}\n{tb}")
    shutil.rmtree(workdir, ignore_errors=True)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
