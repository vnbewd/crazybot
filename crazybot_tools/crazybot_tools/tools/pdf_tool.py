# -*- coding: utf-8 -*-
"""
tools/pdf_tool.py — 🧾 bộ công cụ PDF.

Ghép · Tách · Ảnh→PDF · PDF→Ảnh · Xoay · Nén

Nguyên tắc: chỉ dùng pypdf + Pillow (thuần Python, cài bằng pip, không cần
Ghostscript). Riêng PDF→Ảnh cần bộ render: ưu tiên pymupdf, không có thì
dùng pdftoppm (poppler). Thiếu cả hai thì báo rõ cách cài, không đoán bừa.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import zipfile

from .. import ui
from ..kit import ToolError
from ..utils import render
from . import common

KEY = "pdf"
GROUP = "A"
EMOJI = "🧾"

TOOL = None  # được tools/__init__.py gán


# ═══════════════════════════ menu ═══════════════════════════
def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [
        ("pdf.btn.merge", "tl|pdf|merge|"),
        ("pdf.btn.split", "tl|pdf|split|"),
        ("pdf.btn.img2pdf", "tl|pdf|img2pdf|"),
        ("pdf.btn.pdf2img", "tl|pdf|pdf2img|"),
        ("pdf.btn.rotate", "tl|pdf|rotate|"),
        ("pdf.btn.compress", "tl|pdf|compress|"),
    ]
    kit.edit(call, kit.t(uid, "tool.pdf.desc"), ui.kb_tool(lang, KEY, actions))


# ═══════════════════════════ nhận file ══════════════════════
def _kb_multi(kit, lang: str, count: int):
    return ui.kb_cancel(lang, KEY, extra=[
        (kit.t(lang, "pdf.merge.go", n=count), "tl|pdf|merge_go|"),
        (kit.t(lang, "pdf.merge.reset"), "tl|pdf|merge_reset|"),
    ])


def start_merge(kit, call, _payload=""):
    uid = call.from_user.id
    lang = kit.lang(uid)
    kit.ask(call, "pdf:merge",
            kit.t(uid, "pdf.merge.ask", max=20),
            ui.kb_cancel(lang, KEY),
            data={"files": []})


def on_merge_step(kit, msg, data):
    path = common.download_pdf(kit, msg)
    files = data.get("files", [])
    if len(files) >= 20:
        kit.safe_remove(path)
        raise ToolError("pdf.err.too_many", max=20)
    files.append(path)
    kit.update_state(msg, {"files": files})
    lang = kit.lang(msg.from_user.id)
    kit.send(msg.chat.id, kit.t(msg.from_user.id, "pdf.merge.received", n=len(files)),
             _kb_multi(kit, lang, len(files)))


def merge_go(kit, call, _payload=""):
    uid = call.from_user.id
    st = kit.store.get_state(call.message.chat.id if call.message else uid, uid)
    if not st:
        raise ToolError("err.state_expired")
    _step, data = st
    files = data.get("files") or []
    if len(files) < 2:
        raise ToolError("pdf.err.need_two")
    try:
        from pypdf import PdfWriter
    except ImportError:
        raise ToolError("err.missing_lib", lib="pypdf")

    out = kit.temp_path(".pdf", "merged")
    writer = PdfWriter()
    for path in files:
        if not os.path.exists(path):
            raise ToolError("pdf.err.missing_file")
        writer.append(path)
    with open(out, "wb") as fh:
        writer.write(fh)
    writer.close()
    pages = _count_pages(out)
    for path in files:
        kit.safe_remove(path)
    kit.clear_state(call.message.chat.id if call.message else uid, uid)
    kit.send_file(call.message.chat.id, out,
                  caption=kit.t(uid, "pdf.merge.done", n=len(files), pages=pages),
                  kb=ui.kb_buttons(lang := kit.lang(uid), [], back_cb="tl|core|tool|pdf"))


def merge_reset(kit, call, _payload=""):
    uid = call.from_user.id
    st = kit.store.get_state(call.message.chat.id if call.message else uid, uid)
    if st:
        for path in st[1].get("files") or []:
            kit.safe_remove(path)
    kit.clear_state(call.message.chat.id if call.message else uid, uid)
    kit.toast(call, kit.t(uid, "pdf.merge.reset_done"))
    kit.edit(call, kit.t(uid, "tool.pdf.desc"), ui.kb_tool(kit.lang(uid), KEY, _actions(kit, uid)))


def _actions(kit, uid):
    return [
        ("pdf.btn.merge", "tl|pdf|merge|"),
        ("pdf.btn.split", "tl|pdf|split|"),
        ("pdf.btn.img2pdf", "tl|pdf|img2pdf|"),
        ("pdf.btn.pdf2img", "tl|pdf|pdf2img|"),
        ("pdf.btn.rotate", "tl|pdf|rotate|"),
        ("pdf.btn.compress", "tl|pdf|compress|"),
    ]


def _count_pages(path: str) -> int:
    try:
        from pypdf import PdfReader
        return len(PdfReader(path).pages)
    except Exception:
        return 0


# ═══════════════════════════ tách trang ══════════════════════
def start_split(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "pdf:split_file", kit.t(uid, "pdf.split.ask"),
            ui.kb_cancel(kit.lang(uid), KEY), data={})


def on_split_file(kit, msg, data):
    path = common.download_pdf(kit, msg)
    total = _count_pages(path)
    kit.set_state(msg, "pdf:split_range", {"path": path, "pages": total})
    kit.send(msg.chat.id, kit.t(msg.from_user.id, "pdf.split.got", pages=total),
             ui.kb_cancel(kit.lang(msg.from_user.id), KEY))
    kit.send(msg.chat.id, kit.t(msg.from_user.id, "pdf.split.range_hint"))


def on_split_range(kit, msg, data):
    path = data.get("path")
    if not path or not os.path.exists(path):
        raise ToolError("err.state_expired")
    total = int(data.get("pages") or 0)
    pages = _parse_ranges(msg.text or "", total)
    if not pages:
        raise ToolError("pdf.err.range")

    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        raise ToolError("err.missing_lib", lib="pypdf")

    reader = PdfReader(path)
    writer = PdfWriter()
    for index in pages:
        writer.add_page(reader.pages[index])
    out = kit.temp_path(".pdf", "split")
    with open(out, "wb") as fh:
        writer.write(fh)
    kit.safe_remove(path)
    kit.clear_state(msg.chat.id, msg.from_user.id)
    kit.send_file(msg.chat.id, out,
                  caption=kit.t(msg.from_user.id, "pdf.split.done", n=len(pages)))


def _parse_ranges(raw: str, total: int) -> list[int]:
    """'1-3,5' → [0,1,2,4]. Tự bỏ số ngoài phạm vi, giữ thứ tự người dùng gõ."""
    out: list[int] = []
    for part in raw.replace(" ", "").replace(";", ",").split(","):
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                start = int(a) if a else 1
                end = int(b) if b else total
            except ValueError:
                continue
            if start > end:
                start, end = end, start
            out.extend(range(start, end + 1))
        else:
            try:
                out.append(int(part))
            except ValueError:
                continue
    seen, clean = set(), []
    for p in out:
        if 1 <= p <= total and p not in seen:
            seen.add(p)
            clean.append(p - 1)
    return clean


# ═══════════════════════════ ảnh → PDF ══════════════════════
def start_img2pdf(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "pdf:img2pdf", kit.t(uid, "pdf.img2pdf.ask"),
            ui.kb_cancel(kit.lang(uid), KEY), data={"files": []})


def on_img2pdf_step(kit, msg, data):
    path = common.download_image(kit, msg)
    files = data.get("files", [])
    if len(files) >= 20:
        kit.safe_remove(path)
        raise ToolError("pdf.err.too_many", max=20)
    files.append(path)
    kit.update_state(msg, {"files": files})
    lang = kit.lang(msg.from_user.id)
    kit.send(msg.chat.id, kit.t(msg.from_user.id, "pdf.merge.received", n=len(files)),
             ui.kb_cancel(lang, KEY, extra=[
                 (kit.t(lang, "pdf.img2pdf.go", n=len(files)), "tl|pdf|img2pdf_go|"),
             ]))


def img2pdf_go(kit, call, _payload=""):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st:
        raise ToolError("err.state_expired")
    files = st[1].get("files") or []
    if not files:
        raise ToolError("err.need_image")

    from PIL import Image
    out = kit.temp_path(".pdf", "images")
    pages = []
    try:
        a4 = (1240, 1754)  # A4 @150dpi
        for path in files:
            with Image.open(path) as raw:
                page = render.fit_center(raw.convert("RGB"), a4)
            pages.append(page)
        # A4 @150dpi, ảnh vừa khung, nền trắng
        pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=150.0)
    except Exception:
        raise ToolError("pdf.err.img2pdf")
    finally:
        for img in pages:
            try:
                img.close()
            except Exception:
                pass
        for path in files:
            kit.safe_remove(path)
    kit.clear_state(chat_id, uid)
    kit.send_file(chat_id, out, caption=kit.t(uid, "pdf.img2pdf.done", n=len(files)),
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|pdf"))


# ═══════════════════════════ PDF → ảnh ══════════════════════
def start_pdf2img(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "pdf:pdf2img", kit.t(uid, "pdf.pdf2img.ask"),
            ui.kb_cancel(kit.lang(uid), KEY), data={})


def on_pdf2img(kit, msg, data):
    path = common.download_pdf(kit, msg)
    uid = msg.from_user.id
    chat_id = msg.chat.id
    images, workdir = _render_pdf(kit, path, max_pages=20)
    kit.safe_remove(path)
    if not images:
        raise ToolError("pdf.err.pdf2img")

    if len(images) <= 10:
        for img in images:
            kit.send_file(chat_id, img, caption=None, as_photo=True)
    else:
        zip_path = kit.temp_path(".zip", "pdf2img")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for img in images:
                zf.write(img, os.path.basename(img))
        for img in images:
            kit.safe_remove(img)
        kit.send_file(chat_id, zip_path, caption=kit.t(uid, "pdf.pdf2img.done", n=len(images)))
    shutil.rmtree(workdir, ignore_errors=True)


def _render_pdf(kit, path: str, max_pages: int = 20) -> tuple[list[str], str]:
    """Render các trang PDF thành PNG. Trả (danh sách ảnh, thư mục tạm)."""
    workdir = kit.temp_path("", "pdfpages")
    os.makedirs(workdir, exist_ok=True)

    try:  # 1) pymupdf — nhanh nhất, không cần cài thêm binary
        import fitz  # type: ignore

        doc = fitz.open(path)
        out = []
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            pix = page.get_pixmap(dpi=150)
            target = os.path.join(workdir, f"page_{i+1:02d}.png")
            pix.save(target)
            out.append(target)
        doc.close()
        if out:
            return out, workdir
    except ImportError:
        pass
    except Exception:
        pass

    # 2) poppler-utils
    binary = shutil.which("pdftoppm")
    if binary:
        try:
            subprocess.run(
                [binary, "-r", "150", "-png", "-f", "1", "-l", str(max_pages), path,
                 os.path.join(workdir, "page")],
                check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            out = sorted(
                os.path.join(workdir, n) for n in os.listdir(workdir) if n.startswith("page")
            )
            if out:
                return out, workdir
        except Exception:
            pass

    shutil.rmtree(workdir, ignore_errors=True)
    raise ToolError("pdf.err.no_render")


# ═══════════════════════════ xoay trang ══════════════════════
def start_rotate(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "pdf:rotate", kit.t(uid, "pdf.rotate.ask"),
            ui.kb_cancel(kit.lang(uid), KEY), data={})


def on_rotate_file(kit, msg, data):
    path = common.download_pdf(kit, msg)
    total = _count_pages(path)
    kit.set_state(msg, "pdf:rotate_angle", {"path": path, "pages": total})
    lang = kit.lang(msg.from_user.id)
    kit.send(msg.chat.id, kit.t(msg.from_user.id, "pdf.rotate.pick", pages=total),
             ui.kb_buttons(lang, [
                 (kit.t(lang, "pdf.rotate.90"), "tl|pdf|rotate_go|90"),
                 (kit.t(lang, "pdf.rotate.180"), "tl|pdf|rotate_go|180"),
                 (kit.t(lang, "pdf.rotate.270"), "tl|pdf|rotate_go|270"),
             ], back_cb="tl|core|tool|pdf"))


def rotate_go(kit, call, payload: str):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st:
        raise ToolError("err.state_expired")
    path = st[1].get("path")
    if not path or not os.path.exists(path):
        raise ToolError("err.state_expired")
    try:
        angle = int(payload or "90")
    except ValueError:
        angle = 90

    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        raise ToolError("err.missing_lib", lib="pypdf")

    reader = PdfReader(path)
    writer = PdfWriter()
    for page in reader.pages:
        page.rotate(angle)
        writer.add_page(page)
    out = kit.temp_path(".pdf", "rotate")
    with open(out, "wb") as fh:
        writer.write(fh)
    kit.safe_remove(path)
    kit.clear_state(chat_id, uid)
    kit.send_file(chat_id, out, caption=kit.t(uid, "pdf.rotate.done", deg=angle),
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|pdf"))


# ═══════════════════════════ nén ═════════════════════════════
def start_compress(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "pdf:compress", kit.t(uid, "pdf.compress.ask"),
            ui.kb_cancel(kit.lang(uid), KEY), data={})


def on_compress(kit, msg, data):
    path = common.download_pdf(kit, msg)
    uid, chat_id = msg.from_user.id, msg.chat.id
    before = os.path.getsize(path)
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        raise ToolError("err.missing_lib", lib="pypdf")

    reader = PdfReader(path)
    writer = PdfWriter()
    for page in reader.pages:
        try:
            page.compress_content_streams()
        except Exception:
            pass
        writer.add_page(page)
    try:
        writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)
    except Exception:
        pass
    writer.add_metadata({"/Producer": f"{kit.brand_name} Tools"})
    out = kit.temp_path(".pdf", "compressed")
    with open(out, "wb") as fh:
        writer.write(fh)
    kit.safe_remove(path)

    after = os.path.getsize(out)
    if after >= before:  # nén không lợi → trả bản gốc đã tối ưu cấu trúc
        caption = kit.t(uid, "pdf.compress.same", size=render.size_human(before))
    else:
        caption = kit.t(uid, "pdf.compress.done",
                        before=render.size_human(before), after=render.size_human(after),
                        pct=round(100 - after * 100 / before))
    kit.send_file(chat_id, out, caption=caption,
                  kb=ui.kb_buttons(kit.lang(uid), [], back_cb="tl|core|tool|pdf"))


# ═══════════════════════════ đăng ký ════════════════════════
def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "merge", start_merge)
    kit.add_cb(KEY, "merge_go", merge_go)
    kit.add_cb(KEY, "merge_reset", merge_reset)
    kit.add_cb(KEY, "split", start_split)
    kit.add_cb(KEY, "img2pdf", start_img2pdf)
    kit.add_cb(KEY, "img2pdf_go", img2pdf_go)
    kit.add_cb(KEY, "pdf2img", start_pdf2img)
    kit.add_cb(KEY, "rotate", start_rotate)
    kit.add_cb(KEY, "rotate_go", rotate_go)
    kit.add_cb(KEY, "compress", start_compress)

    kit.add_step("pdf:merge", on_merge_step)
    kit.add_step("pdf:split_file", on_split_file)
    kit.add_step("pdf:split_range", on_split_range)
    kit.add_step("pdf:img2pdf", on_img2pdf_step)
    kit.add_step("pdf:pdf2img", on_pdf2img)
    kit.add_step("pdf:rotate", on_rotate_file)
    kit.add_step("pdf:rotate_angle", common.hint_buttons)
    kit.add_step("pdf:compress", on_compress)
