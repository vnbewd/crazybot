# -*- coding: utf-8 -*-
"""
utils/fmt.py — định dạng số / tiền / ngày / dung lượng, và đọc số người dùng gõ.

Người Việt gõ "1.500.000", "1,5tr", "500k", "2 triệu" — đều hiểu được.
Không hiểu thì trả None để tool báo lỗi rõ ràng, không đoán bừa.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

# ─────────────────────────── số ───────────────────────────
_UNITS = {
    "k": 1_000, "nghin": 1_000,
    "tr": 1_000_000, "trieu": 1_000_000, "m": 1_000_000, "cu": 1_000_000,
    "ty": 1_000_000_000, "b": 1_000_000_000,
}


def parse_money(raw) -> float | None:
    """'1.500.000' → 1500000 | '1,5tr' → 1500000 | '500k' → 500000."""
    if raw is None:
        return None
    s = str(raw).strip().lower().replace("₫", "").replace("đ", "").replace("vnd", "")
    s = strip_diacritics(s)
    s = s.replace(" ", "")
    if not s:
        return None
    mult = 1.0
    for unit in sorted(_UNITS, key=len, reverse=True):
        if s.endswith(unit) and len(s) > len(unit):
            mult = _UNITS[unit]
            s = s[: -len(unit)]
            break
    # 1.500.000 / 1,500,000 ; 1,5 → 1.5
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
        s = s.replace(".", "").replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s) * mult
    except ValueError:
        return None


def parse_number(raw) -> float | None:
    """Số thường (không đơn vị). '12,5' → 12.5."""
    if raw is None:
        return None
    s = str(raw).strip().replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_int(raw) -> int | None:
    v = parse_number(raw)
    return int(v) if v is not None else None


def money(v: float, suffix: str = "đ") -> str:
    """1500000 → '1.500.000 đ'."""
    try:
        n = float(v)
    except (TypeError, ValueError):
        return str(v)
    if abs(n - round(n)) < 0.005:
        body = f"{int(round(n)):,}".replace(",", ".")
    else:
        body = f"{n:,.2f}".replace(",", "|").replace(".", ",").replace("|", ".")
    return f"{body} {suffix}".strip()


def short_money(v: float) -> str:
    """1500000 → '1,5 tr'."""
    n = abs(float(v))
    sign = "-" if v < 0 else ""
    if n >= 1_000_000_000:
        return f"{sign}{n/1_000_000_000:.1f}".replace(".", ",") + " tỷ"
    if n >= 1_000_000:
        return f"{sign}{n/1_000_000:.1f}".replace(".", ",") + " tr"
    if n >= 1_000:
        return f"{sign}{n/1_000:.0f}k"
    return f"{sign}{n:.0f}"


def pct(v: float, digits: int = 1) -> str:
    return f"{v:.{digits}f}".replace(".", ",") + "%"


def size_human(num_bytes: float) -> str:
    n = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} GB"


# ─────────────────────────── ngày ───────────────────────────
_DATE_FORMATS = (
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%Y/%m/%d",
    "%d/%m/%y", "%d-%m-%y", "%d/%m", "%d-%m",
)
_WEEKDAYS_VI = ("Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật")


def parse_date(raw, default_year: int | None = None) -> date | None:
    """'25/12/2025' | '2025-12-25' | '25/12' → date."""
    if raw is None:
        return None
    s = str(raw).strip()
    for fmt in _DATE_FORMATS:
        try:
            d = datetime.strptime(s, fmt).date()
        except ValueError:
            continue
        if "%Y" not in fmt and "%y" not in fmt:
            d = d.replace(year=default_year or date.today().year)
        return d
    return None


def weekday_vi(d: date) -> str:
    return _WEEKDAYS_VI[d.weekday()]


def fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def days_between(a: date, b: date) -> int:
    return (b - a).days


def add_days(d: date, n: int) -> date:
    return d + timedelta(days=n)


def age_on(birth: date, on: date | None = None) -> tuple[int, int, int]:
    """Trả (năm, tháng, ngày) tuổi tại ngày `on`."""
    on = on or date.today()
    if birth > on:
        return (0, 0, 0)
    years = on.year - birth.year
    months = on.month - birth.month
    days = on.day - birth.day
    if days < 0:
        months -= 1
        prev_month = (on.month - 1) or 12
        prev_year = on.year if on.month > 1 else on.year - 1
        import calendar
        days += calendar.monthrange(prev_year, prev_month)[1]
    if months < 0:
        years -= 1
        months += 12
    return (years, months, days)


def next_anniversary(d: date, today: date | None = None) -> date:
    """Ngày kỷ niệm/sinh nhật kế tiếp (bỏ qua 29/02 ở năm không nhuận)."""
    today = today or date.today()
    try:
        cand = d.replace(year=today.year)
    except ValueError:
        cand = d.replace(year=today.year, day=28)
    if cand < today:
        try:
            cand = d.replace(year=today.year + 1)
        except ValueError:
            cand = d.replace(year=today.year + 1, day=28)
    return cand


# ─────────────────────────── chữ ───────────────────────────
def strip_diacritics(text: str) -> str:
    """'Tiếng Việt có dấu' → 'Tieng Viet co dau' (giữ nguyên chữ không dấu)."""
    import unicodedata

    text = str(text).replace("đ", "d").replace("Đ", "D")
    out = []
    for ch in text:
        if ch in "đĐ":
            out.append("d" if ch == "đ" else "D")
            continue
        decomposed = unicodedata.normalize("NFD", ch)
        out.append("".join(c for c in decomposed if unicodedata.category(c) != "Mn"))
    return unicodedata.normalize("NFC", "".join(out))


def slugify(text: str) -> str:
    s = strip_diacritics(str(text)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return re.sub(r"-{2,}", "-", s)


def split_blocks(text: str, seps=("---", "===")) -> list[str]:
    """Tách 2 đoạn văn bản bằng dòng '---'."""
    pattern = r"\n\s*(?:" + "|".join(re.escape(s) for s in seps) + r")\s*\n"
    parts = re.split(pattern, str(text), maxsplit=1)
    return [p.strip() for p in parts]


def chunk(text: str, limit: int) -> list[str]:
    """Cắt text dài thành nhiều mảnh ≤ limit ký tự, ưu tiên cắt ở dòng trống."""
    text = str(text)
    if len(text) <= limit:
        return [text]
    chunks, buf = [], ""
    for line in text.split("\n"):
        if len(buf) + len(line) + 1 > limit:
            if buf:
                chunks.append(buf)
            while len(line) > limit:
                chunks.append(line[:limit])
                line = line[limit:]
            buf = line
        else:
            buf = f"{buf}\n{line}" if buf else line
    if buf:
        chunks.append(buf)
    return chunks
