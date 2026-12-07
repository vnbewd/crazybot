# -*- coding: utf-8 -*-
"""
tools/biz_tool.py — 💼 công cụ cho người bán hàng.

Báo giá / Hóa đơn (xuất ảnh gửi thẳng cho khách) · Tính lợi nhuận
Sổ thu chi (lưu vào SQLite riêng, xem báo cáo ngày/tháng)

Vì sao xuất ảnh chứ không PDF: khách mở trên điện thoại xem được ngay,
không cần app đọc PDF; ai cần PDF thì gửi ảnh này vào tool PDF → ảnh→PDF.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PIL import Image, ImageDraw

from .. import ui
from ..kit import ToolError
from ..utils import fmt, render
from . import common

KEY = "biz"
GROUP = "D"
EMOJI = "💼"

W, H = 1000, 1420


def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [
        ("biz.btn.invoice", "tl|biz|start|invoice"),
        ("biz.btn.quote", "tl|biz|start|quote"),
        ("biz.btn.profit", "tl|biz|profit"),
        ("biz.btn.income", "tl|biz|ledger|in"),
        ("biz.btn.expense", "tl|biz|ledger|out"),
        ("biz.btn.report", "tl|biz|report|"),
    ]
    kit.edit(call, kit.t(uid, "tool.biz.desc"), ui.kb_tool(lang, KEY, actions))


def start(kit, call, payload: str):
    uid = call.from_user.id
    kind = payload if payload in ("invoice", "quote") else "invoice"
    kit.ask(call, "biz:doc", kit.t(uid, f"biz.hint.{kind}"),
            ui.kb_cancel(kit.lang(uid), KEY), data={"kind": kind})


# ═══════════════════════════ hóa đơn / báo giá ══════════════
def on_doc(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    kind = data.get("kind") or "invoice"
    customer, items, vat = _parse_doc(msg.text or "")
    if not items:
        raise ToolError("biz.err.no_items")

    subtotal = sum(qty * price for _name, qty, price in items)
    vat_amount = subtotal * vat / 100
    total = subtotal + vat_amount

    number = kit.store.next_counter(kind)
    path = _render_doc(kit, kind, customer, items, subtotal, vat, vat_amount, total, number,
                       kit.lang(uid))
    kit.clear_state(chat_id, uid)

    caption = kit.t(uid, "biz.doc.done", kind=kit.t(uid, f"biz.kind.{kind}"),
                    total=fmt.money(total))
    kit.send_file(chat_id, path, caption=caption, as_photo=True,
                  kb=ui.kb_buttons(kit.lang(uid), [
                      (kit.t(uid, "biz.again"), f"tl|biz|start|{kind}"),
                  ], back_cb="tl|core|tool|biz"))


def _parse_doc(raw: str):
    """Dòng 3 phần = mặt hàng; dòng 'vat 8' = thuế; còn lại là thông tin khách."""
    customer_lines: list[str] = []
    items: list[tuple[str, float, float]] = []
    vat = 0.0

    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("vat"):
            value = fmt.parse_number(line[3:].strip().replace("%", ""))
            vat = max(0.0, min(30.0, value or 0))
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 3:
            name = parts[0]
            qty = fmt.parse_number(parts[1])
            price = fmt.parse_money(parts[2])
            if not name or qty is None or price is None or qty <= 0:
                continue
            items.append((name[:60], qty, price))
            if len(items) >= 15:
                break
        else:
            customer_lines.append(" | ".join(parts))
            if len(customer_lines) >= 2:
                break
    return customer_lines, items, vat


def _render_doc(kit, kind: str, customer: list[str], items, subtotal: float,
                vat: float, vat_amount: float, total: float, number: int,
                lang: str = "vi") -> str:
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # header
    draw.rectangle((0, 0, W, 150), fill=(17, 24, 39))
    draw.text((56, 44), kit.brand_name.upper(), font=render.font(34, bold=True),
              fill=(255, 255, 255))
    draw.text((56, 92), kit.t(lang, "biz.doc.software"),
              font=render.font(22), fill=(148, 163, 184))

    title = kit.t(lang, f"biz.kind.{kind}").upper()
    draw.text((W - 56, 60), title, font=render.font(40, bold=True), fill=(255, 255, 255),
              anchor="ra")
    draw.text((W - 56, 108), f"No. {number:05d}", font=render.font(22), fill=(203, 213, 225),
              anchor="ra")

    y = 190
    draw.text((56, y), datetime.now().strftime("%d/%m/%Y  %H:%M"),
              font=render.font(22), fill=(107, 114, 128))
    y += 56

    # khách hàng
    if customer:
        draw.text((56, y), kit.t(lang, "biz.doc.customer"),
                  font=render.font(24, bold=True), fill=(17, 24, 39))
        y += 38
        for line in customer:
            draw.text((56, y), render.ellipsis(draw, line, render.font(24), W - 112),
                      font=render.font(24), fill=(55, 65, 81))
            y += 34
        y += 20

    # bảng hàng
    widths = [430, 80, 170, 208]
    rows = [[kit.t(lang, "biz.doc.item"),
             kit.t(lang, "biz.doc.qty"),
             kit.t(lang, "biz.doc.price"),
             kit.t(lang, "biz.doc.amount")]]
    for name, qty, price in items:
        qty_text = ("%g" % qty).replace(".", ",")
        rows.append([name, qty_text, fmt.money(price), fmt.money(qty * price)])

    y = render.draw_table(draw, 56, y, widths, rows, render.font(22), render.font(22, bold=True),
                          row_h=44, aligns=["l", "r", "r", "r"])
    y += 30

    # tổng
    def money_line(label: str, value: str, bold: bool = False):
        nonlocal y
        f = render.font(30 if bold else 24, bold=bold)
        draw.text((W - 300, y), label, font=f, fill=(107, 114, 128), anchor="ra")
        draw.text((W - 56, y), value, font=f, fill=(17, 24, 39), anchor="ra")
        y += 48

    money_line(kit.t(lang, "biz.doc.subtotal"), fmt.money(subtotal))
    if vat:
        money_line(kit.t(lang, "biz.doc.vat", p=("%g" % vat)), fmt.money(vat_amount))
    draw.line((W - 460, y, W - 56, y), fill=(229, 231, 235), width=2)
    y += 24
    money_line(kit.t(lang, "biz.doc.total"), fmt.money(total), bold=True)

    # footer
    draw.rectangle((0, H - 120, W, H), fill=(249, 250, 251))
    draw.text((W // 2, H - 78), kit.t(lang, "biz.doc.thanks"),
              font=render.font(26), fill=(75, 85, 99), anchor="ma")
    draw.text((W // 2, H - 42),
              kit.t(lang, "biz.doc.contact", brand=kit.brand_name),
              font=render.font(20), fill=(156, 163, 175), anchor="ma")

    path = kit.temp_path(".png", kind)
    img.save(path, "PNG", optimize=True)
    return path


# ═══════════════════════════ lợi nhuận ══════════════════════
def start_profit(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "biz:profit", kit.t(uid, "biz.hint.profit"),
            ui.kb_cancel(kit.lang(uid), KEY), data={})


def on_profit(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    parts = [p.strip() for p in (msg.text or "").replace("\n", "|").split("|")]
    if len(parts) < 2:
        raise ToolError("biz.err.profit")
    cost = fmt.parse_money(parts[0])
    price = fmt.parse_money(parts[1])
    qty = fmt.parse_number(parts[2]) if len(parts) > 2 else 1
    fee_pct = fmt.parse_number(parts[3]) if len(parts) > 3 else 0.0
    if not cost or not price or cost <= 0 or price <= 0:
        raise ToolError("biz.err.profit")
    qty = qty or 1
    fee_pct = fee_pct or 0.0

    fee = price * fee_pct / 100
    profit_unit = price - cost - fee
    margin = profit_unit / price * 100 if price else 0
    total = profit_unit * qty

    text = kit.t(uid, "biz.profit.result",
                 cost=fmt.money(cost), price=fmt.money(price),
                 qty=("%g" % qty).replace(".", ","),
                 fee=fmt.money(fee), profit=fmt.money(profit_unit),
                 margin=fmt.pct(margin, 1), total=fmt.money(total))
    kit.clear_state(chat_id, uid)
    kit.send(chat_id, text, ui.kb_buttons(kit.lang(uid), [
        (kit.t(uid, "biz.btn.profit"), "tl|biz|profit"),
    ], per_row=1, back_cb="tl|core|tool|biz"))


# ═══════════════════════════ sổ thu chi ═════════════════════
def start_ledger(kit, call, payload: str):
    uid = call.from_user.id
    kind = payload if payload in ("in", "out") else "in"
    kit.ask(call, "biz:ledger", kit.t(uid, f"biz.hint.ledger_{kind}"),
            ui.kb_cancel(kit.lang(uid), KEY), data={"kind": kind})


def on_ledger(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    kind = data.get("kind") or "in"
    parts = [p.strip() for p in (msg.text or "").replace("\n", "|").split("|")]
    amount = fmt.parse_money(parts[0]) if parts else None
    note = parts[1][:120] if len(parts) > 1 else ""
    if not amount or amount <= 0:
        raise ToolError("biz.err.amount")

    kit.store.add_ledger(uid, kind, amount, note)
    kit.clear_state(chat_id, uid)
    kit.send(chat_id,
             kit.t(uid, "biz.ledger.saved", kind=kit.t(uid, f"biz.kind.{kind}"),
                   amount=fmt.money(amount), note=note or "—"),
             ui.kb_buttons(kit.lang(uid), [
                 (kit.t(uid, "biz.btn.report"), "tl|biz|report|"),
                 (kit.t(uid, "biz.btn.income"), "tl|biz|ledger|in"),
                 (kit.t(uid, "biz.btn.expense"), "tl|biz|ledger|out"),
             ], back_cb="tl|core|tool|biz"))


def report(kit, call, _payload=""):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    month = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()

    tin = kit.store.sum_ledger(uid, today, "in")
    tout = kit.store.sum_ledger(uid, today, "out")
    min_ = kit.store.sum_ledger(uid, month, "in")
    mout = kit.store.sum_ledger(uid, month, "out")
    count = kit.store.count_ledger(uid, month)
    last = kit.store.last_ledger(uid, 8)

    lines = []
    for item in last:
        sign = "+" if item["kind"] == "in" else "−"
        when = datetime.fromtimestamp(item["created"]).strftime("%d/%m %H:%M")
        note = item["note"] or kit.t(uid, "biz.report.no_note")
        lines.append(f"{sign}{fmt.short_money(item['amount'])} · {note} · {when}")
    detail = "\n".join(lines) or kit.t(uid, "biz.report.empty")

    text = kit.t(uid, "biz.report.result",
                 tin=fmt.money(tin), tout=fmt.money(tout), tbal=fmt.money(tin - tout),
                 min=fmt.money(min_), mout=fmt.money(mout), mbal=fmt.money(min_ - mout),
                 count=count, detail=detail)
    kit.send(chat_id, text, ui.kb_buttons(kit.lang(uid), [
        (kit.t(uid, "biz.btn.income"), "tl|biz|ledger|in"),
        (kit.t(uid, "biz.btn.expense"), "tl|biz|ledger|out"),
    ], back_cb="tl|core|tool|biz"))


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_cb(KEY, "profit", start_profit)
    kit.add_cb(KEY, "ledger", start_ledger)
    kit.add_cb(KEY, "report", report)
    kit.add_step("biz:doc", on_doc)
    kit.add_step("biz:profit", on_profit)
    kit.add_step("biz:ledger", on_ledger)
