# -*- coding: utf-8 -*-
"""
tools/calc_tool.py — 🧮 máy tính "đời sống" cho người Việt.

Lãi vay · Trả góp · Lãi kép · Lương thực nhận · Tiền điện · Chi phí xăng · Chia tiền

Công thức ghi rõ ngay trong code để bạn kiểm tra lại được, không phải "hộp đen".
Sai số làm tròn: hiển thị tới đồng, không làm tròn tới nghìn (tránh mất tiền oan).
"""
from __future__ import annotations

from .. import config, ui
from ..kit import ToolError
from ..utils import fmt
from . import common

KEY = "calc"
GROUP = "B"
EMOJI = "🧮"


def menu(kit, call):
    uid = call.from_user.id
    lang = kit.lang(uid)
    actions = [
        ("calc.btn.loan", "tl|calc|start|loan"),
        ("calc.btn.installment", "tl|calc|start|installment"),
        ("calc.btn.compound", "tl|calc|start|compound"),
        ("calc.btn.salary", "tl|calc|start|salary"),
        ("calc.btn.electric", "tl|calc|start|electric"),
        ("calc.btn.fuel", "tl|calc|start|fuel"),
        ("calc.btn.split", "tl|calc|start|split"),
    ]
    kit.edit(call, kit.t(uid, "tool.calc.desc"), ui.kb_tool(lang, KEY, actions))


def start(kit, call, action: str):
    uid = call.from_user.id
    kit.ask(call, "calc:input", kit.t(uid, f"calc.hint.{action or 'loan'}"),
            ui.kb_cancel(kit.lang(uid), KEY), data={"action": action or "loan"})


def on_input(kit, msg, data):
    action = data.get("action") or "loan"
    raw = (msg.text or "").strip()
    parts = [p.strip() for p in raw.replace("\n", "|").split("|")]
    handler = {
        "loan": _loan,
        "installment": _installment,
        "compound": _compound,
        "salary": _salary,
        "electric": _electric,
        "fuel": _fuel,
        "split": _split,
    }.get(action, _loan)
    text = handler(kit, msg.from_user.id, parts)
    kit.clear_state(msg.chat.id, msg.from_user.id)
    kit.send(msg.chat.id, text, ui.kb_buttons(kit.lang(msg.from_user.id), [],
                                              back_cb="tl|core|tool|calc"))


# ═══════════════════════════ 1. lãi vay ═════════════════════
def _loan(kit, uid, parts):
    if len(parts) < 3:
        raise ToolError("calc.err.loan")
    principal = fmt.parse_money(parts[0])
    rate = fmt.parse_number(parts[1])
    months = fmt.parse_int(parts[2])
    if not principal or principal <= 0 or rate is None or not months or months <= 0:
        raise ToolError("calc.err.loan")
    if months > 600:
        raise ToolError("calc.err.months")

    r = rate / 100 / 12
    # Cách 1: trả đều (annuity) — ngân hàng hay gọi "gốc + lãi chia đều"
    if r == 0:
        pay = principal / months
    else:
        pay = principal * r / (1 - (1 + r) ** (-months))
    total_annuity = pay * months
    interest_annuity = total_annuity - principal

    # Cách 2: gốc đều (dư nợ giảm dần)
    base = principal / months
    first = base + principal * r
    last = base + base * r
    total_flat = sum(base + (principal - base * i) * r for i in range(months))
    interest_flat = total_flat - principal

    return kit.t(
        uid, "calc.loan.result",
        p=fmt.money(principal), rate=fmt.pct(rate, 2), n=months,
        pay=fmt.money(pay), total=fmt.money(total_annuity), interest=fmt.money(interest_annuity),
        first=fmt.money(first), last=fmt.money(last),
        total2=fmt.money(total_flat), interest2=fmt.money(interest_flat),
        save=fmt.money(interest_annuity - interest_flat),
    )


# ═══════════════════════════ 2. trả góp ═════════════════════
def _installment(kit, uid, parts):
    if len(parts) < 3:
        raise ToolError("calc.err.installment")
    price = fmt.parse_money(parts[0])
    upfront = fmt.parse_money(parts[1]) or 0
    months = fmt.parse_int(parts[2])
    fee_pct = fmt.parse_number(parts[3]) if len(parts) > 3 else 0.0
    if not price or price <= 0 or not months or months <= 0:
        raise ToolError("calc.err.installment")
    if upfront >= price:
        raise ToolError("calc.err.upfront")

    financed = price - upfront
    fee = financed * (fee_pct or 0) / 100
    monthly = (financed + fee) / months
    return kit.t(uid, "calc.installment.result",
                 price=fmt.money(price), upfront=fmt.money(upfront),
                 n=months, monthly=fmt.money(monthly),
                 fee=fmt.money(fee), total=fmt.money(financed + fee + upfront),
                 extra=fmt.money(fee))


# ═══════════════════════════ 3. lãi kép ═════════════════════
def _compound(kit, uid, parts):
    if len(parts) < 3:
        raise ToolError("calc.err.compound")
    principal = fmt.parse_money(parts[0])
    rate = fmt.parse_number(parts[1])
    years = fmt.parse_number(parts[2])
    if not principal or principal <= 0 or rate is None or not years or years <= 0:
        raise ToolError("calc.err.compound")
    if years > 50:
        raise ToolError("calc.err.years")

    whole = int(years)
    future = principal * (1 + rate / 100) ** years
    rows = []
    for y in range(1, min(whole, 10) + 1):
        value = principal * (1 + rate / 100) ** y
        rows.append(f"  • Năm {y}: {fmt.money(value)}  (+{fmt.money(value - principal)})")
    if whole > 10:
        rows.append("  • …")

    return kit.t(uid, "calc.compound.result",
                 p=fmt.money(principal), rate=fmt.pct(rate, 2),
                 years=("%g" % years).replace(".", ","),
                 future=fmt.money(future), profit=fmt.money(future - principal),
                 x=("%.2f" % (future / principal)).replace(".", ","),
                 rows="\n".join(rows))


# ═══════════════════════════ 4. lương ═══════════════════════
def _salary(kit, uid, parts):
    gross = fmt.parse_money(parts[0])
    dependents = fmt.parse_int(parts[1]) if len(parts) > 1 else 0
    dependents = max(0, min(20, dependents or 0))
    if not gross or gross <= 0:
        raise ToolError("calc.err.salary")

    # Trần đóng BHXH: 20 lần lương cơ sở (2,34 triệu) = 46,8 triệu
    insurance_base = min(gross, 46_800_000)
    insurance = insurance_base * config.INSURANCE_RATE

    taxable = gross - insurance - config.PERSONAL_DEDUCTION - config.DEPENDENT_DEDUCTION * dependents
    taxable = max(0.0, taxable)
    pit, detail = _pit(taxable)
    net = gross - insurance - pit

    lines = [f"• {kit.t(uid, 'calc.salary.insurance')}: {fmt.money(insurance)}"]
    if detail:
        lines.append(f"• {kit.t(uid, 'calc.salary.pit_detail')}: " +
                     ", ".join(f"{fmt.pct(rate*100, 0)} → {fmt.money(amount)}"
                               for rate, amount in detail))
    return kit.t(uid, "calc.salary.result",
                 gross=fmt.money(gross), dep=dependents,
                 taxable=fmt.money(taxable), pit=fmt.money(pit), net=fmt.money(net),
                 detail="\n".join(lines))


def _pit(taxable: float) -> tuple[float, list[tuple[float, float]]]:
    """Thuế TNCN lũy tiến từng phần. Trả (tổng thuế, chi tiết từng bậc)."""
    total, lower, detail = 0.0, 0.0, []
    for cap, rate in config.PIT_BRACKETS:
        if taxable <= lower:
            break
        amount = min(taxable, cap) - lower
        tax = amount * rate
        total += tax
        detail.append((rate, tax))
        lower = cap
    return total, detail


# ═══════════════════════════ 5. tiền điện ═══════════════════
def _electric(kit, uid, parts):
    kwh = fmt.parse_number(parts[0])
    if kwh is None or kwh < 0:
        raise ToolError("calc.err.kwh")
    if kwh > 100_000:
        raise ToolError("calc.err.kwh")

    remaining, lower, lines, base = float(kwh), 0.0, [], 0.0
    for cap, price in config.ELECTRIC_TIERS:
        if remaining <= 0:
            break
        use = min(remaining, cap - lower)
        cost = use * price
        base += cost
        if use > 0:
            lines.append(f"  • {int(use)} kWh × {fmt.money(price)} = {fmt.money(cost)}")
        remaining -= use
        lower = cap

    vat = base * config.ELECTRIC_VAT
    total = base + vat
    return kit.t(uid, "calc.electric.result",
                 kwh=("%g" % kwh).replace(".", ","), base=fmt.money(base),
                 vat=fmt.money(vat), total=fmt.money(total),
                 per_kwh=fmt.money(total / kwh if kwh else 0),
                 rows="\n".join(lines))


# ═══════════════════════════ 6. xăng xe ═════════════════════
def _fuel(kit, uid, parts):
    if len(parts) < 3:
        raise ToolError("calc.err.fuel")
    km = fmt.parse_number(parts[0])
    per100 = fmt.parse_number(parts[1])
    price = fmt.parse_money(parts[2])
    if not km or not per100 or not price or min(km, per100, price) <= 0:
        raise ToolError("calc.err.fuel")

    liters = km * per100 / 100
    cost = liters * price
    return kit.t(uid, "calc.fuel.result",
                 km=("%g" % km).replace(".", ","), per100=("%g" % per100).replace(".", ","),
                 price=fmt.money(price), liters=("%.2f" % liters).replace(".", ","),
                 cost=fmt.money(cost), per_km=fmt.money(cost / km))


# ═══════════════════════════ 7. chia tiền ═══════════════════
def _split(kit, uid, parts):
    if len(parts) < 2:
        raise ToolError("calc.err.split")
    total = fmt.parse_money(parts[0])
    people = fmt.parse_int(parts[1])
    if not total or total <= 0 or not people or people <= 0:
        raise ToolError("calc.err.split")
    if people > 200:
        raise ToolError("calc.err.people")

    each = total / people
    rounded = round(each / 1000) * 1000          # làm tròn tới nghìn cho dễ đưa tiền
    if rounded * people < total:
        rounded += 1000
    diff = rounded * people - total
    return kit.t(uid, "calc.split.result",
                 total=fmt.money(total), n=people,
                 each=fmt.money(each), rounded=fmt.money(rounded),
                 diff=fmt.money(diff))


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "start", start)
    kit.add_step("calc:input", on_input)
