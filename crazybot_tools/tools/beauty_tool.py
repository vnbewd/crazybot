# -*- coding: utf-8 -*-
"""
tools/beauty_tool.py — 🎨 Chỉnh ảnh "kiểu Xingtu" chạy ngay trong Telegram.

Bốn nhóm tính năng:
  1. Bộ lọc màu (16 kiểu) + sáng / tương phản / bão hoà / nhiệt độ / phơi sáng / HSL
  2. Làm đẹp: da mịn, trắng da, thon mặt, to mắt, môi hồng, xoá mụn  ← ưu tiên
  3. Xoá nền / tách người (GrabCut hoặc theo màu nền), thay nền trắng / màu / mờ
  4. Ghép ảnh (2–9 tấm), thêm chữ, sticker

Toàn bộ chạy offline trên máy chủ của bot, ảnh không gửi đi đâu.
Thiếu OpenCV thì vẫn chạy: bộ lọc / HSL / ghép / chữ / sticker đủ dùng,
riêng thon mặt + to mắt + tách người sẽ tự hạ cấp (dùng CDLL có sẵn).
"""
from __future__ import annotations

import json
import math
import os
import re
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .. import config, ui
from ..kit import ToolError
from ..utils import render
from . import common

KEY = "beauty"
GROUP = "E"
EMOJI = "🎨"

STEP = "beauty:sess"
WEBSETP = "beauty:webfile"
PREVIEW_SIDE = int(os.getenv("CTOOLS_BEAUTY_PREVIEW", "1024") or 1024)
FULL_SIDE = int(os.getenv("CTOOLS_BEAUTY_FULL", "1600") or 1600)
MAX_SIDE_IN = int(os.getenv("CTOOLS_BEAUTY_IN", "3000") or 3000)  # ảnh gốc lớn hơn thì thu nhỏ khi nhận
HIST_MAX = 15


def _webapp_url() -> str:
    """Địa chỉ trình chỉnh ảnh dạng Mini App (rỗng = không hiện nút)."""
    url = (getattr(config, "PHOTO_WEBAPP_URL", "") or os.getenv("PHOTO_WEBAPP_URL", "") or "").strip()
    return url if url.startswith("http") else ""


def _is_private(target) -> bool:
    msg = getattr(target, "message", target)
    return (getattr(msg, "chat_type", "") or "private") == "private"


def _center_crop(im: Image.Image, ratio: float) -> Image.Image:
    """Cắt giữa ảnh theo tỉ lệ rộng/cao."""
    if ratio <= 0:
        return im
    w, h = im.size
    if w / h > ratio:                 # quá rộng → cắt hai bên
        nw = int(round(h * ratio))
        x = (w - nw) // 2
        return im.crop((x, 0, x + nw, h))
    nh = int(round(w / ratio))        # quá cao → cắt trên dưới
    y = (h - nh) // 2
    return im.crop((0, y, w, y + nh))

try:                        # OpenCV là tuỳ chọn: thiếu vẫn chạy
    import cv2

    cv2.setNumThreads(2)
except Exception:           # pragma: no cover
    cv2 = None


# ═══════════════════════════ BỘ LỌC MÀU ════════════════════════════
# br=sáng co=tương phản sa=bão hoà te=nhiệt độ ga=gamma fade=nâng đen
# bw=đen trắng sep=sepia vig=tối góc soft=lung linh sharp=làm nét
FILTERS: dict[str, dict] = {
    "none":     {},
    "natural":  {"br": 3, "co": 5, "sa": 7},
    "fresh":    {"br": 8, "co": 2, "sa": 14, "te": -5, "ga": 0.97},
    "warm":     {"br": 5, "sa": 9, "te": 22},
    "cool":     {"br": 2, "sa": 5, "te": -20},
    "film":     {"br": -2, "co": 6, "sa": -8, "fade": 0.16, "te": 4},
    "vintage":  {"sep": 0.35, "co": 10, "fade": 0.10, "vig": 30},
    "bw":       {"bw": 1, "co": 16, "br": 2},
    "vivid":    {"sa": 38, "co": 16, "br": 2},
    "fade":     {"fade": 0.22, "sa": -16, "co": -4},
    "sunset":   {"br": 6, "te": 30, "sa": 18, "vig": 26},
    "korean":   {"br": 12, "co": -6, "sa": -4, "te": 6, "soft": 0.18},
    "japan":    {"br": 9, "co": -10, "sa": -14, "te": -8, "soft": 0.12},
    "soft":     {"soft": 0.30, "br": 6, "sa": -4},
    "matte":    {"fade": 0.18, "co": 10, "sa": -12, "br": -2},
    "hdr":      {"co": 22, "sa": 12, "sharp": 40, "br": 3},
    "sepia":    {"sep": 0.85, "co": 6},
}
FILTER_ORDER = list(FILTERS.keys())

# Thanh trượt: mã → (nhãn i18n, min, max, bước)
SLIDERS = {
    "br": ("beauty.light.bright", -100, 100, 5),
    "co": ("beauty.light.contrast", -100, 100, 5),
    "sa": ("beauty.light.sat", -100, 100, 5),
    "te": ("beauty.light.temp", -100, 100, 5),
    "ex": ("beauty.light.exp", -100, 100, 5),
    "sh": ("beauty.light.sharp", 0, 100, 10),
    "vi": ("beauty.light.vignette", 0, 100, 10),
    "hh": ("beauty.light.hue", -180, 180, 10),
    "hs": ("beauty.light.hsat", -100, 100, 5),
    "hl": ("beauty.light.hlight", -100, 100, 5),
    "smooth": ("beauty.beauty.smooth", 0, 100, 10),
    "whiten": ("beauty.beauty.whiten", 0, 100, 10),
    "slim": ("beauty.beauty.slim", 0, 100, 10),
    "eye": ("beauty.beauty.eye", 0, 100, 10),
    "lip": ("beauty.beauty.lip", 0, 100, 10),
    "blemish": ("beauty.beauty.blemish", 0, 100, 10),
    "tol": ("beauty.bg.tol", 5, 120, 10),
}

DEFAULTS = {
    "filter": "none",
    "br": 0, "co": 0, "sa": 0, "te": 0, "ex": 0, "sh": 0, "vi": 0,
    "hh": 0, "hs": 0, "hl": 0,
    "smooth": 0, "whiten": 0, "slim": 0, "eye": 0, "lip": 0, "blemish": 0,
    "cut": "none", "fill": "transparent", "bgcolor": "#ffffff", "tol": 30,
    "cols": 0, "gap": 12, "collage_bg": "#ffffff", "radius": 18,
    "text": "", "text_pos": "bc", "text_size": 1.0, "text_color": "#ffffff",
    "stamp": "none", "stamp_color": "#ff3b5c", "stamp_scale": 1.0,
    "rotate": 0, "flip": 0,
}

TEXT_COLORS = ["#ffffff", "#111111", "#ffd400", "#ff3b5c", "#38bdf8", "#22c55e"]
BG_COLORS = ["#ffffff", "#111111", "#f2e8dc", "#ffe7ef", "#e6f0ff", "#e9f7ef"]
STAMP_COLORS = ["#ff3b5c", "#ffffff", "#ffd400", "#38bdf8", "#22c55e", "#111111"]
STAMPS = ["none", "heart", "star", "ring", "frame", "sale", "new", "hot"]
POSITIONS = ["tl", "tc", "tr", "ml", "mc", "mr", "bl", "bc", "br"]


# ═══════════════════════════ TIỆN ÍCH NUMPY ═══════════════════════
def _np(im: Image.Image) -> np.ndarray:
    return np.asarray(im.convert("RGB"), dtype=np.float32)


def _pil(a: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


def _bc(a: np.ndarray, br: float, co: float) -> np.ndarray:
    a = a + br * 2.2
    return (a - 128.0) * (1.0 + co / 100.0) + 128.0


def _sat(a: np.ndarray, s: float) -> np.ndarray:
    if not s:
        return a
    g = (a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114)[..., None]
    return g + (a - g) * (1.0 + s / 100.0)


def _temp(a: np.ndarray, t: float) -> np.ndarray:
    if not t:
        return a
    k = t / 100.0
    a = a.copy()
    a[..., 0] *= 1.0 + 0.30 * k
    a[..., 1] *= 1.0 + 0.05 * k
    a[..., 2] *= 1.0 - 0.30 * k
    return a


def _gamma(a: np.ndarray, g: float) -> np.ndarray:
    if not g or abs(g - 1.0) < 1e-3:
        return a
    return 255.0 * np.power(np.clip(a, 0, 255) / 255.0, g)


def _fade(a: np.ndarray, k: float) -> np.ndarray:
    if not k:
        return a
    return a * (1.0 - k) + 140.0 * k


def _sepia(a: np.ndarray, k: float) -> np.ndarray:
    if not k:
        return a
    m = np.array([[0.393, 0.769, 0.189],
                  [0.349, 0.686, 0.168],
                  [0.272, 0.534, 0.131]], dtype=np.float32)
    return a * (1.0 - k) + (a @ m.T) * k


def _bw(a: np.ndarray) -> np.ndarray:
    g = a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114
    return np.repeat(g[..., None], 3, axis=2)


def _vignette(a: np.ndarray, strength: float) -> np.ndarray:
    if not strength:
        return a
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - w / 2) / (w * 0.66)) ** 2 + ((yy - h / 2) / (h * 0.66)) ** 2)
    mask = np.clip(1.0 - (strength / 100.0) * np.clip(d - 0.50, 0, 1) * 1.7, 0, 1)
    return a * mask[..., None]


def _rgb_to_hsv(a: np.ndarray):
    x = a / 255.0
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    mx = np.max(x, axis=-1)
    mn = np.min(x, axis=-1)
    df = mx - mn
    h = np.zeros_like(mx)
    with np.errstate(invalid="ignore", divide="ignore"):
        m = (mx == r) & (df > 1e-6)
        h[m] = ((g[m] - b[m]) / df[m]) % 6
        m = (mx == g) & (df > 1e-6)
        h[m] = ((b[m] - r[m]) / df[m]) + 2
        m = (mx == b) & (df > 1e-6)
        h[m] = ((r[m] - g[m]) / df[m]) + 4
    h = h / 6.0
    s = np.where(mx > 1e-6, df / np.maximum(mx, 1e-6), 0.0)
    return h, s, mx


def _hsv_to_rgb(h, s, v) -> np.ndarray:
    h = (h % 1.0) * 6.0
    i = np.floor(h).astype(np.int32) % 6
    f = h - np.floor(h)
    p = v * (1 - s)
    q = v * (1 - s * f)
    t = v * (1 - s * (1 - f))
    out = np.zeros(h.shape + (3,), dtype=np.float32)
    table = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]
    for k, (rr, gg, bb) in enumerate(table):
        m = i == k
        out[..., 0][m] = rr[m]
        out[..., 1][m] = gg[m]
        out[..., 2][m] = bb[m]
    return out * 255.0


def _hsl(a: np.ndarray, dh: float, ds: float, dl: float) -> np.ndarray:
    if not (dh or ds or dl):
        return a
    h, s, v = _rgb_to_hsv(a)
    if dh:
        h = (h + dh / 360.0) % 1.0
    if ds:
        s = np.clip(s * (1.0 + ds / 100.0), 0, 1)
    if dl:
        if dl > 0:
            v = v + (1.0 - v) * (dl / 100.0)
        else:
            v = v * (1.0 + dl / 100.0)
    return _hsv_to_rgb(h, s, v)


def _remap(a: np.ndarray, mapx: np.ndarray, mapy: np.ndarray) -> np.ndarray:
    """Bilinear remap thuần numpy (không cần OpenCV)."""
    h, w = a.shape[:2]
    x0 = np.floor(mapx).astype(np.int32)
    y0 = np.floor(mapy).astype(np.int32)
    fx = (mapx - x0)[..., None]
    fy = (mapy - y0)[..., None]
    x0 = np.clip(x0, 0, w - 1)
    y0 = np.clip(y0, 0, h - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    top = a[y0, x0] * (1 - fx) + a[y0, x1] * fx
    bot = a[y1, x0] * (1 - fx) + a[y1, x1] * fx
    return top * (1 - fy) + bot * fy


# ═══════════════════════════ KHUÔN MẶT ═════════════════════════════
_CASCADE_CACHE: dict[str, object] = {}
_CASCADE_URL = ("https://raw.githubusercontent.com/opencv/opencv/4.x/"
                "data/haarcascades/")


def _cascade_dir() -> str:
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "data", "cascades")
    os.makedirs(folder, exist_ok=True)
    return folder


def _cascade(name: str):
    """Nạp haarcascade; máy nào thiếu file thì tải 1 lần rồi lưu lại."""
    if cv2 is None:
        return None
    if name in _CASCADE_CACHE:
        return _CASCADE_CACHE[name]
    candidates = []
    base = getattr(getattr(cv2, "data", None), "haarcascades", None)
    if base:
        candidates.append(os.path.join(base, name))
    local = os.path.join(_cascade_dir(), name)
    candidates.append(local)
    path = next((p for p in candidates if p and os.path.exists(p)), None)
    if path is None:
        try:
            urllib.request.urlretrieve(_CASCADE_URL + name, local)
            path = local
        except Exception:
            path = None
    clf = None
    if path:
        try:
            c = cv2.CascadeClassifier(path)
            clf = None if c.empty() else c
        except Exception:
            clf = None
    _CASCADE_CACHE[name] = clf
    return clf


def _detect_faces(a: np.ndarray) -> list[tuple[int, int, int, int]]:
    clf = _cascade("haarcascade_frontalface_default.xml")
    if clf is None:
        return []
    try:
        gray = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
        h, w = gray.shape[:2]
        scale = 1.0
        if max(h, w) > 900:
            scale = 900.0 / max(h, w)
            gray = cv2.resize(gray, None, fx=scale, fy=scale)
        found = clf.detectMultiScale(gray, scaleFactor=1.12, minNeighbors=5,
                                     minSize=(max(30, int(40 * scale)),) * 2)
        out = [(int(x / scale), int(y / scale), int(fw / scale), int(fh / scale))
               for x, y, fw, fh in found]
        out.sort(key=lambda f: f[2] * f[3], reverse=True)
        return out
    except Exception:
        return []


def _heuristic_face(a: np.ndarray):
    """Ảnh không có cascade (hoặc OpenCV thiếu module): đoán vùng đầu theo màu da.

    Không chính xác bằng Haar nhưng đủ để thon mặt / làm mịn đúng vùng trên ảnh chân dung.
    """
    m = _skin_mask(a, None)
    h, w = m.shape
    y_lo, y_hi = 0, max(10, int(h * 0.58))
    x_lo, x_hi = int(w * 0.08), max(int(w * 0.92), int(w * 0.10))
    sub = m[y_lo:y_hi, x_lo:x_hi]
    if sub.size == 0:
        return None
    rows = (sub > 0.45).mean(axis=1)
    ys = np.where(rows > 0.18)[0]
    if len(ys) < 5:
        return None
    y1, y2 = int(ys.min()) + y_lo, int(ys.max()) + y_lo
    band = m[y1:y2 + 1, x_lo:x_hi]
    cols = (band > 0.45).mean(axis=0)
    xs = np.where(cols > 0.12)[0]
    if len(xs) < 5:
        return None
    cx = (int(xs.min()) + int(xs.max())) / 2.0 + x_lo
    fw = int((int(xs.max()) - int(xs.min())) * 1.05)
    if fw > int(w * 0.45):          # vùng "da" quá rộng → ước lượng không tin được
        return None
    fw = max(int(w * 0.12), fw)
    fh = min(int(fw * 1.30), h)
    x1 = int(max(0, min(w - fw, cx - fw / 2)))
    y1 = int(max(0, min(h - fh, y1 - int(fh * 0.06))))
    if fw * fh < h * w * 0.012:
        return None
    return (x1, y1, fw, fh)


def _detect_eyes(a: np.ndarray, face) -> list[tuple[float, float, float]]:
    clf = _cascade("haarcascade_eye.xml")
    if not face:
        return []
    if clf is None:
        fx, fy, fw, fh = face
        r = fw * 0.14
        return [(fx + fw * 0.32, fy + fh * 0.36, r),
                (fx + fw * 0.68, fy + fh * 0.36, r)]
    x, y, fw, fh = face
    roi = a[y:y + int(fh * 0.62), x:x + fw]
    try:
        gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
        found = clf.detectMultiScale(gray, 1.1, 6, minSize=(int(fw * 0.10),) * 2)
    except Exception:
        return []
    out = []
    for ex, ey, ew, eh in found:
        out.append((x + ex + ew / 2.0, y + ey + eh / 2.0, ew))
    return out[:2]


def _blur_mask(mask: np.ndarray, radius: float) -> np.ndarray:
    if radius <= 0:
        return mask
    im = Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8), "L")
    im = im.filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(im, dtype=np.float32) / 255.0


def _skin_mask(a: np.ndarray, face=None) -> np.ndarray:
    """Vùng da: theo YCbCr (ổn định hơn RGB), giới hạn trong khuôn mặt nếu có."""
    x = np.clip(a, 0, 255).astype(np.uint8)
    if cv2 is not None:
        ycc = cv2.cvtColor(x, cv2.COLOR_RGB2YCrCb)
        yy = ycc[..., 0].astype(np.int16)
        cr = ycc[..., 1].astype(np.int16)
        cb = ycc[..., 2].astype(np.int16)
        m = (cr > 132) & (cr < 182) & (cb > 76) & (cb < 132) & (yy > 45)
    else:
        r = a[..., 0]
        g = a[..., 1]
        b = a[..., 2]
        mx = np.maximum(np.maximum(r, g), b)
        mn = np.minimum(np.minimum(r, g), b)
        m = (r > 88) & (g > 38) & (b > 18) & (mx - mn > 12) & (r > g) & (r > b * 0.9)
    m = m.astype(np.float32)
    h, w = m.shape
    if face:
        fx, fy, fw, fh = face
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nx = (xx - (fx + fw / 2)) / max(1.0, fw * 0.52)
        ny = (yy - (fy + fh / 2)) / max(1.0, fh * 0.62)
        inside = np.clip(1 - (nx * nx + ny * ny), 0, 1)
        m = m * np.clip(inside * 2.2, 0, 1)
    return _blur_mask(m, max(1.0, min(h, w) / 400.0))


def _warp_slim(a: np.ndarray, face, strength: float) -> np.ndarray:
    h, w = a.shape[:2]
    x, y, fw, fh = face
    cx, cy = x + fw / 2.0, y + fh / 2.0
    rx, ry = fw * 0.62, fh * 0.80
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - cx) / max(1.0, rx)
    ny = (yy - cy) / max(1.0, ry)
    inside = np.clip(1 - nx * nx, 0, 1) * np.clip(1 - ny * ny, 0, 1)
    k = (strength / 100.0) * 0.16
    mapx = xx + nx * rx * k * inside
    return _remap(a, mapx, yy)


def _bulge(a: np.ndarray, cx: float, cy: float, radius: float, k: float) -> np.ndarray:
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = xx - cx
    dy = yy - cy
    d2 = (dx * dx + dy * dy) / max(1.0, radius * radius)
    m = np.clip(1 - d2, 0, 1)
    scale = 1 - k * m * m
    mapx = cx + dx * scale
    mapy = cy + dy * scale
    return _remap(a, mapx, mapy)


def _beauty(a: np.ndarray, p: dict) -> np.ndarray:
    if not any(p.get(k) for k in ("smooth", "whiten", "slim", "eye", "lip", "blemish")):
        return a
    faces = _detect_faces(np.clip(a, 0, 255).astype(np.uint8))
    face = faces[0] if faces else _heuristic_face(a)
    mask = _skin_mask(a, face)

    precise = bool(faces)
    if p.get("slim") and face:
        k = float(p["slim"]) * (1.0 if precise else 0.6)
        a = _warp_slim(a, face, k)

    if p.get("eye") and face:
        eyes = _detect_eyes(np.clip(a, 0, 255).astype(np.uint8), face)
        k = (float(p["eye"]) / 100.0) * (0.42 if precise else 0.28)
        for ex, ey, ew in eyes:
            a = _bulge(a, ex, ey, max(12.0, ew * 1.25), k)

    strength = float(p.get("smooth") or 0) / 100.0
    blem = float(p.get("blemish") or 0) / 100.0
    if strength > 0 or blem > 0:
        a8 = np.clip(a, 0, 255).astype(np.uint8)
        if cv2 is not None:
            smooth = cv2.bilateralFilter(a8, 7, 45 + 45 * strength, 8).astype(np.float32)
            if blem > 0:
                med = cv2.medianBlur(a8, 5).astype(np.float32)
                a = a * (1 - blem * 0.7) + med * (blem * 0.7)
        else:
            smooth = _np(_pil(a).filter(ImageFilter.GaussianBlur(2.2)))
        s = np.clip(strength, 0, 1)
        mm = (mask * s)[..., None]
        a = a * (1 - mm) + smooth * mm

    if p.get("whiten"):
        s = float(p["whiten"]) / 100.0
        lift = (255.0 - a) * 0.28 * s
        a = a + lift
        a = _sat(a, -8 * s)

    if p.get("lip") and face:
        a = _lip(a, face, float(p["lip"]) / 100.0)

    return a


def _lip(a: np.ndarray, face, s: float) -> np.ndarray:
    h, w = a.shape[:2]
    x, y, fw, fh = face
    x0, x1 = max(0, int(x)), min(w, int(x + fw))
    y0, y1 = max(0, int(y + fh * 0.55)), min(h, int(y + fh))
    if x1 <= x0 or y1 <= y0:
        return a
    roi = a[y0:y1, x0:x1]
    r, g, b = roi[..., 0], roi[..., 1], roi[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    m = (r > 70) & (r > g * 1.25) & (r > b * 1.15) & ((mx - mn) > 18)
    m = _blur_mask(m.astype(np.float32), 2.0)[..., None]
    pink = np.array([230.0, 108.0, 128.0], dtype=np.float32)
    roi = roi * (1 - m * s * 0.55) + pink * (m * s * 0.55)
    a[y0:y1, x0:x1] = roi
    return a


# ═══════════════════════════ XOÁ NỀN ═══════════════════════════════
def log_alpha_fail() -> None:
    import logging
    logging.getLogger("crazybot.beauty").debug("grabCut lỗi", exc_info=True)


def _alpha_grabcut(a8: np.ndarray) -> np.ndarray | None:
    if cv2 is None:
        return None
    h, w = a8.shape[:2]
    try:
        scale = 1.0
        small = a8
        if max(h, w) > 480:
            scale = 480.0 / max(h, w)
            small = cv2.resize(a8, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        sh, sw = small.shape[:2]
        mask = np.zeros((sh, sw), np.uint8)
        rect = (int(sw * 0.03), int(sh * 0.02), int(sw * 0.94), int(sh * 0.96))
        bgd = np.zeros((1, 65), np.float64)
        fgd = np.zeros((1, 65), np.float64)
        cv2.grabCut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR), mask, rect,
                    bgd, fgd, 4, cv2.GC_INIT_WITH_RECT)
        alpha = np.where((mask == 2) | (mask == 0), 0.0, 1.0).astype(np.float32)
        if scale != 1.0:
            alpha = cv2.resize(alpha, (w, h), interpolation=cv2.INTER_LINEAR)
        alpha = cv2.GaussianBlur(alpha, (7, 7), 0)
        if alpha.mean() < 0.02:
            return None
        return alpha
    except Exception:
        log_alpha_fail()
        return None


def _alpha_key(a8: np.ndarray, tol: float) -> np.ndarray:
    im = Image.fromarray(a8.copy(), "RGB")
    key = (255, 0, 255)
    thresh = int(max(5, min(120, tol)))
    pts = [(0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1)]
    for pt in pts:
        try:
            ImageDraw.floodfill(im, pt, key, thresh=thresh)
        except Exception:
            pass
    arr = np.asarray(im)
    removed = (arr[..., 0] > 250) & (arr[..., 1] < 5) & (arr[..., 2] > 250)
    alpha = np.where(removed, 0.0, 1.0).astype(np.float32)
    return _blur_mask(alpha, 1.5)


def _compose(im: Image.Image, alpha: np.ndarray, p: dict, base: Image.Image) -> Image.Image:
    a = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    amask = Image.fromarray(a, "L").resize(im.size, Image.LANCZOS)
    fill = p.get("fill") or "transparent"
    if fill == "blur":
        bg = base.filter(ImageFilter.GaussianBlur(max(6, im.width // 90)))
    elif fill == "color":
        bg = Image.new("RGB", im.size, _hex(p.get("bgcolor") or "#ffffff"))
    elif fill == "white":
        bg = Image.new("RGB", im.size, (255, 255, 255))
    else:
        out = im.convert("RGBA")
        out.putalpha(amask)
        return out
    bg = bg.convert("RGB")
    bg.paste(im.convert("RGB"), (0, 0), amask)
    return bg


def _hex(value: str, default=(255, 255, 255)) -> tuple[int, int, int]:
    try:
        v = str(value).strip().lstrip("#")
        if len(v) == 3:
            v = "".join(ch * 2 for ch in v)
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except Exception:
        return default


# ═══════════════════════════ RENDER ════════════════════════════════
def _open_image(path: str) -> Image.Image:
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert("RGB")


def _fit(im: Image.Image, side: int) -> Image.Image:
    if max(im.size) > side:
        im = im.copy()
        im.thumbnail((side, side), Image.LANCZOS)
    return im


def render_image(im: Image.Image, p: dict, side: int) -> Image.Image:
    """Áp toàn bộ thông số p lên ảnh im, giới hạn cạnh dài = side."""
    im = _fit(im, side)
    if p.get("rotate"):
        im = im.rotate(-int(p["rotate"]), expand=True)
    if p.get("flip"):
        im = ImageOps.mirror(im)

    a = _np(im)
    alpha = None
    cut = p.get("cut") or "none"
    if cut != "none":
        a8 = np.clip(a, 0, 255).astype(np.uint8)
        alpha = _alpha_grabcut(a8) if cut == "grabcut" else _alpha_key(a8, float(p.get("tol") or 30))
        if alpha is not None:
            # thu nhỏ alpha về đúng kích thước (grabcut chạy cùng kích thước nên thường khớp)
            if alpha.shape != a.shape[:2]:
                alpha = np.asarray(Image.fromarray(alpha, "F").resize((im.width, im.height)),
                                   dtype=np.float32)

    f = FILTERS.get(p.get("filter") or "none", {})
    if f:
        if f.get("bw"):
            a = _bw(a)
        if f.get("sep"):
            a = _sepia(a, float(f["sep"]))
        a = _bc(a, f.get("br", 0), f.get("co", 0))
        a = _sat(a, f.get("sa", 0))
        a = _temp(a, f.get("te", 0))
        if f.get("ga"):
            a = _gamma(a, float(f["ga"]))
        if f.get("fade"):
            a = _fade(a, float(f["fade"]))
        if f.get("vig"):
            a = _vignette(a, float(f["vig"]))

        # các hiệu ứng cần PIL: làm mềm / làm nét
        if f.get("soft") or f.get("sharp"):
            tmp = _pil(a)
            if f.get("soft"):
                blur = tmp.filter(ImageFilter.GaussianBlur(max(1.0, min(im.size) / 220.0)))
                tmp = Image.blend(tmp, blur, float(f["soft"]))
            if f.get("sharp"):
                tmp = tmp.filter(ImageFilter.UnsharpMask(
                    radius=max(1.0, min(im.size) / 300.0), percent=int(f["sharp"]), threshold=3))
            a = _np(tmp)

    a = _bc(a, float(p.get("br") or 0), float(p.get("co") or 0))
    if p.get("ex"):
        a = a * (2.0 ** (float(p["ex"]) / 100.0))
    a = _sat(a, float(p.get("sa") or 0))
    a = _temp(a, float(p.get("te") or 0))
    a = _hsl(a, float(p.get("hh") or 0), float(p.get("hs") or 0), float(p.get("hl") or 0))
    a = _beauty(a, p)
    a = _vignette(a, float(p.get("vi") or 0))

    out = _pil(a)
    if p.get("sh"):
        out = out.filter(ImageFilter.UnsharpMask(radius=2, percent=int(p["sh"]), threshold=3))

    if alpha is not None:
        out = _compose(out, alpha, p, im)
    else:
        out = out.convert("RGB")

    out = _draw_text(out, p)
    out = _draw_stamp(out, p)
    return out


def _draw_text(im: Image.Image, p: dict) -> Image.Image:
    text = (p.get("text") or "").strip()
    if not text:
        return im
    im = im.convert("RGB")
    draw = ImageDraw.Draw(im)
    size = max(14, int(im.width * 0.055 * float(p.get("text_size") or 1.0)))
    f = render.font(size, bold=True)
    lines = text.split("\n")[:4]
    line_h = int(size * 1.22)
    total_h = line_h * len(lines)
    box_w = max(int(draw.textlength(line, font=f)) for line in lines)
    margin = int(im.width * 0.04)
    pos = p.get("text_pos") or "bc"
    vx = {"t": margin, "m": max(margin, (im.height - total_h) // 2),
          "b": max(margin, im.height - total_h - margin)}[pos[0]]
    hx = {"l": margin, "c": max(margin, (im.width - box_w) // 2),
          "r": max(margin, im.width - box_w - margin)}[pos[1]]
    color = _hex(p.get("text_color") or "#ffffff")
    stroke = 2 if size >= 34 else 1
    y = vx
    for line in lines:
        draw.text((hx, y), line, font=f, fill=color,
                  stroke_width=stroke, stroke_fill=(0, 0, 0))
        y += line_h
    return im


def _draw_stamp(im: Image.Image, p: dict) -> Image.Image:
    kind = p.get("stamp") or "none"
    if kind == "none":
        return im
    im = im.convert("RGBA")
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    color = _hex(p.get("stamp_color") or "#ff3b5c")
    scale = float(p.get("stamp_scale") or 1.0)
    w, h = im.size
    size = int(min(w, h) * 0.22 * scale)
    pos = p.get("stamp_pos") or "br"
    margin = int(min(w, h) * 0.05)
    cx = {"l": margin + size // 2, "c": w // 2, "r": w - margin - size // 2}[pos[1]]
    cy = {"t": margin + size // 2, "m": h // 2, "b": h - margin - size // 2}[pos[0]]
    r = size // 2

    if kind == "heart":
        pts = []
        for i in range(120):
            t = i / 120.0 * 2 * math.pi
            x = 16 * math.sin(t) ** 3
            y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((cx + x * r / 17.0, cy + y * r / 17.0))
        d.polygon(pts, fill=color + (230,) if len(color) == 3 else color)
    elif kind == "star":
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rad = r if i % 2 == 0 else r * 0.45
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        d.polygon(pts, fill=color)
    elif kind == "ring":
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=max(4, size // 14))
    elif kind == "frame":
        d.rounded_rectangle([margin, margin, w - margin, h - margin],
                            radius=max(8, w // 40), outline=color, width=max(6, size // 12))
    else:
        label = {"sale": "SALE", "new": "NEW", "hot": "HOT"}.get(kind, kind.upper())
        f = render.font(max(16, size // 3), bold=True)
        bw = int(d.textlength(label, font=f)) + size // 3
        bh = size // 2
        box = [cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2]
        d.rounded_rectangle(box, radius=bh // 3, fill=color)
        d.text((cx, cy), label, font=f, fill=(255, 255, 255) if color != (255, 255, 255) else (0, 0, 0),
               anchor="mm")

    out = Image.alpha_composite(im, layer)
    return out.convert("RGB")


# ═══════════════════════════ GHÉP ẢNH ═════════════════════════════
def make_collage(images: list[Image.Image], p: dict, side: int) -> Image.Image:
    n = len(images)
    if n == 0:
        raise ToolError("err.need_image")
    cols = int(p.get("cols") or 0)
    if cols <= 0:
        cols = 2 if n <= 4 else 3
    cols = max(1, min(4, cols))
    rows = math.ceil(n / cols)
    gap = max(0, int(p.get("gap") or 0))
    radius = max(0, int(p.get("radius") or 0))

    aspect = images[0].width / max(1, images[0].height)
    aspect = min(1.5, max(0.6, aspect))
    cell_w = (side - gap * (cols + 1)) / cols
    cell_h = cell_w / aspect
    if cell_h * rows + gap * (rows + 1) > side * 1.4:
        cell_h = (side * 1.4 - gap * (rows + 1)) / rows
        cell_w = cell_h * aspect

    cw, ch = int(cell_w), int(cell_h)
    canvas_w = cw * cols + gap * (cols + 1)
    canvas_h = ch * rows + gap * (rows + 1)
    canvas = Image.new("RGB", (canvas_w, canvas_h), _hex(p.get("collage_bg") or "#ffffff"))

    for i, im in enumerate(images[:cols * rows]):
        cell = ImageOps.fit(im, (cw, ch), Image.LANCZOS, centering=(0.5, 0.45))
        if radius:
            mask = Image.new("L", (cw, ch), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, cw, ch], radius=radius, fill=255)
        else:
            mask = None
        x = gap + (i % cols) * (cw + gap)
        y = gap + (i // cols) * (ch + gap)
        canvas.paste(cell, (x, y), mask)
    return canvas


# ═══════════════════════════ UI ════════════════════════════════════
def _btn(text: str, data: str):
    return ui.B(text, data)


def _kb_tabs(lang: str) -> list[list]:
    t = lambda k: ui.i18n.t(lang, k)
    return [
        [_btn(t("beauty.tab.filter"), "tl|beauty|tab|filter"),
         _btn(t("beauty.tab.light"), "tl|beauty|tab|light")],
        [_btn(t("beauty.tab.beauty"), "tl|beauty|tab|beauty"),
         _btn(t("beauty.tab.bg"), "tl|beauty|tab|bg")],
        [_btn(t("beauty.tab.collage"), "tl|beauty|tab|collage"),
         _btn(t("beauty.tab.deco"), "tl|beauty|deco|")],
    ]


def _kb_main(lang: str) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: ui.i18n.t(lang, k)
    rows = _kb_tabs(lang) + [
        [_btn(t("beauty.btn.preview"), "tl|beauty|preview|"),
         _btn(t("beauty.btn.save"), "tl|beauty|save|")],
        [_btn(t("beauty.btn.undo"), "tl|beauty|undo|"),
         _btn(t("beauty.btn.reset"), "tl|beauty|reset|")],
        [_btn(t("beauty.btn.new"), "tl|beauty|pick|")],
    ]
    return ui.M(rows)


def _kb_filter(lang: str, p: dict) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: ui.i18n.t(lang, k)
    rows, row = [], []
    for key in FILTER_ORDER:
        mark = "✅ " if p.get("filter") == key else ""
        row.append(_btn(mark + t(f"beauty.filter.{key}"), f"tl|beauty|filter|{key}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([_btn(t("beauty.btn.preview"), "tl|beauty|preview|"),
                 _btn(t("beauty.btn.save"), "tl|beauty|save|")])
    rows.append([_btn(t("btn.back"), "tl|beauty|tab|home"), _btn(t("btn.close"), "m:close")])
    return ui.M(rows)


def _slider_row(lang: str, code: str, p: dict) -> list:
    label_key, lo, hi, step = SLIDERS[code]
    value = int(p.get(code) or 0)
    return [_btn(f"{ui.i18n.t(lang, label_key)} {value:+d}", "tl|beauty|noop|"),
            _btn("−", f"tl|beauty|step|{code}-{step}"),
            _btn("＋", f"tl|beauty|step|{code}+{step}")]


def _kb_light(lang: str, p: dict) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: ui.i18n.t(lang, k)
    rows = [_slider_row(lang, code, p) for code in
            ("br", "co", "sa", "te", "ex", "sh", "vi")]
    rows += [_slider_row(lang, code, p) for code in ("hh", "hs", "hl")]
    rows.append([_btn(t("beauty.btn.rotate"), "tl|beauty|rotate|"),
                 _btn(t("beauty.btn.flip"), "tl|beauty|flip|")])
    rows.append([_btn(t("beauty.btn.preview"), "tl|beauty|preview|"),
                 _btn(t("beauty.btn.save"), "tl|beauty|save|")])
    rows.append([_btn(t("btn.back"), "tl|beauty|tab|home"), _btn(t("btn.close"), "m:close")])
    return ui.M(rows)


def _kb_beauty(lang: str, p: dict) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: ui.i18n.t(lang, k)
    rows = [[_btn(t("beauty.preset.soft"), "tl|beauty|preset|soft"),
             _btn(t("beauty.preset.med"), "tl|beauty|preset|med"),
             _btn(t("beauty.preset.strong"), "tl|beauty|preset|strong")]]
    rows += [_slider_row(lang, code, p) for code in
             ("smooth", "whiten", "slim", "eye", "lip", "blemish")]
    rows.append([_btn(t("beauty.btn.preview"), "tl|beauty|preview|"),
                 _btn(t("beauty.btn.save"), "tl|beauty|save|")])
    rows.append([_btn(t("btn.back"), "tl|beauty|tab|home"), _btn(t("btn.close"), "m:close")])
    return ui.M(rows)


def _kb_bg(lang: str, p: dict) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: ui.i18n.t(lang, k)
    cut = p.get("cut") or "none"
    fill = p.get("fill") or "transparent"
    mark = lambda cond: "✅ " if cond else ""
    rows = [
        [_btn(mark(cut == "grabcut") + t("beauty.bg.grab"), "tl|beauty|cut|grabcut"),
         _btn(mark(cut == "key") + t("beauty.bg.key"), "tl|beauty|cut|key")],
        [_btn(mark(cut == "none") + t("beauty.bg.none"), "tl|beauty|cut|none")],
        [_btn(mark(fill == "transparent") + t("beauty.bg.trans"), "tl|beauty|fill|transparent"),
         _btn(mark(fill == "white") + t("beauty.bg.white"), "tl|beauty|fill|white")],
        [_btn(mark(fill == "color") + t("beauty.bg.color"), "tl|beauty|fill|color"),
         _btn(mark(fill == "blur") + t("beauty.bg.blur"), "tl|beauty|fill|blur")],
    ]
    if cut == "key":
        rows.append(_slider_row(lang, "tol", p))
    rows.append([_btn(t("beauty.bg.pick_color"), "tl|beauty|bgcolor|"),
                 _btn(t("beauty.btn.preview"), "tl|beauty|preview|")])
    rows.append([_btn(t("beauty.btn.save"), "tl|beauty|save|")])
    rows.append([_btn(t("btn.back"), "tl|beauty|tab|home"), _btn(t("btn.close"), "m:close")])
    return ui.M(rows)


def _kb_collage(lang: str, p: dict, n: int) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: ui.i18n.t(lang, k)
    cols = int(p.get("cols") or 0)
    rows = [
        [_btn(t("beauty.collage.add"), "tl|beauty|addmore|"),
         _btn(t("beauty.collage.make"), "tl|beauty|collage|")],
        [_btn(f"1 {'✅' if cols == 1 else ''}", "tl|beauty|cols|1"),
         _btn(f"2 {'✅' if cols == 2 else ''}", "tl|beauty|cols|2"),
         _btn(f"3 {'✅' if cols == 3 else ''}", "tl|beauty|cols|3"),
         _btn(f"4 {'✅' if cols == 4 else ''}", "tl|beauty|cols|4")],
        [_btn(t("beauty.collage.gap"), "tl|beauty|gap|"),
         _btn(t("beauty.collage.bg"), "tl|beauty|bgc|"),
         _btn(t("beauty.collage.clear"), "tl|beauty|clr|")],
        [_btn(t("beauty.btn.preview"), "tl|beauty|preview|"),
         _btn(t("beauty.btn.save"), "tl|beauty|save|")],
        [_btn(t("btn.back"), "tl|beauty|tab|home"), _btn(t("btn.close"), "m:close")],
    ]
    return ui.M(rows)


def _kb_deco(lang: str, p: dict) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: ui.i18n.t(lang, k)
    rows = [
        [_btn(t("beauty.text.enter"), "tl|beauty|text|"),
         _btn(t("beauty.text.size"), "tl|beauty|tsize|")],
        [_btn(t("beauty.text.color"), "tl|beauty|tcolor|"),
         _btn(t("beauty.text.pos"), "tl|beauty|tpos|")],
    ]
    # lưới 3×3 chọn vị trí chữ
    for r in ("t", "m", "b"):
        row = []
        for c in ("l", "c", "r"):
            code = r + c
            mark = "✅" if (p.get("text_pos") or "bc") == code else "•"
            row.append(_btn(mark, f"tl|beauty|setpos|{code}"))
        rows.append(row)
    rows.append([_btn(t("beauty.stamp.kind"), "tl|beauty|stamp|none"),
                 _btn(t("beauty.stamp.color"), "tl|beauty|scolor|")])
    rows.append([_btn(t("beauty.stamp.size"), "tl|beauty|ssize|"),
                 _btn(t("beauty.stamp.pos"), "tl|beauty|spos|")])
    row = []
    for kind in STAMPS[:4]:
        row.append(_btn(kind.upper(), f"tl|beauty|setstamp|{kind}"))
    rows.append(row)
    row = []
    for kind in STAMPS[4:]:
        row.append(_btn(kind.upper(), f"tl|beauty|setstamp|{kind}"))
    rows.append(row)
    rows.append([_btn(t("beauty.btn.preview"), "tl|beauty|preview|"),
                 _btn(t("beauty.btn.save"), "tl|beauty|save|")])
    rows.append([_btn(t("btn.back"), "tl|beauty|tab|home"), _btn(t("btn.close"), "m:close")])
    return ui.M(rows)


# ═══════════════════════════ TRẠNG THÁI ════════════════════════════
def _session(kit, call):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st or st[0] not in (STEP, "beauty:text"):
        raise ToolError("err.state_expired")
    data = st[1]
    data.setdefault("p", {})
    for k, v in DEFAULTS.items():
        data["p"].setdefault(k, v)
    data.setdefault("hist", [])
    data.setdefault("extra", [])
    return chat_id, uid, data


def _save_state(kit, chat_id: int, uid: int, data: dict, step: str = STEP) -> None:
    data.pop("_ts", None)
    kit.store.set_state(chat_id, uid, step, data)


def _push_hist(data: dict) -> None:
    hist = data.setdefault("hist", [])
    hist.append(dict(data.get("p") or {}))
    if len(hist) > HIST_MAX:
        hist.pop(0)


def _status(kit, uid: int, data: dict) -> str:
    p = data.get("p") or {}
    t = lambda k, **kw: kit.t(uid, k, **kw)
    cut_name = t(f"beauty.bg.{ {'grabcut':'grab','key':'key','none':'none'}.get(p.get('cut'),'none') }")
    lines = [t("beauty.status.title", w=data.get("w", 0), h=data.get("h", 0))]
    n = len(data.get("extra") or [])
    if n > 1:
        lines.append(t("beauty.collage.count", n=n))
    lines.append(t("beauty.status.filter", name=t(f"beauty.filter.{p.get('filter','none')}")))
    lines.append(t("beauty.status.light", br=p.get("br", 0), co=p.get("co", 0),
                   sa=p.get("sa", 0), te=p.get("te", 0)))
    lines.append(t("beauty.status.beauty", smooth=p.get("smooth", 0), whiten=p.get("whiten", 0),
                   slim=p.get("slim", 0), eye=p.get("eye", 0), lip=p.get("lip", 0)))
    lines.append(t("beauty.status.bg", cut=cut_name))
    if (p.get("text") or "").strip():
        lines.append(t("beauty.status.text", text=(p["text"][:40])))
    if (p.get("stamp") or "none") != "none":
        lines.append(t("beauty.status.stamp", kind=p["stamp"].upper()))
    if cv2 is None:
        lines.append(t("beauty.note_nocv"))
    lines.append(t("beauty.tip"))
    return "\n".join(lines)


def _tab_kb(kit, lang: str, data: dict, tab: str):
    p = data.get("p") or {}
    if tab == "filter":
        return _kb_filter(lang, p)
    if tab == "light":
        return _kb_light(lang, p)
    if tab == "beauty":
        return _kb_beauty(lang, p)
    if tab == "bg":
        return _kb_bg(lang, p)
    if tab == "collage":
        return _kb_collage(lang, p, len(data.get("extra") or []))
    if tab == "deco":
        return _kb_deco(lang, p)
    return _kb_main(lang)


# ═══════════════════════════ RENDER ẢNH ════════════════════════════
def _source_images(data: dict) -> list[Image.Image]:
    ims = []
    for path in data.get("extra") or []:
        if path and os.path.exists(path):
            ims.append(_open_image(path))
    if not ims:
        src = data.get("src")
        if not src or not os.path.exists(src):
            raise ToolError("err.state_expired")
        ims = [_open_image(src)]
    return ims


def _render(data: dict, side: int) -> Image.Image:
    p = data.get("p") or {}
    ims = _source_images(data)
    if len(ims) > 1:
        base = make_collage(ims, p, min(side, 1600))
        return render_image(base, {**p, "cut": "none"}, side)
    return render_image(ims[0], p, side)


def _to_file(kit, im: Image.Image, quality: int = 92) -> str:
    path = kit.temp_path(".jpg")
    if im.mode != "RGB":
        im = im.convert("RGB")
    im.save(path, "JPEG", quality=quality, optimize=True, progressive=True)
    return path


def _send_preview(kit, call, data: dict) -> None:
    chat_id, uid, _ = _session(kit, call)
    im = _render(data, PREVIEW_SIDE)
    path = _to_file(kit, im, 88)
    kb = ui.M([[_btn(kit.t(uid, "beauty.btn.save"), "tl|beauty|save|"),
                _btn(kit.t(uid, "beauty.btn.back_edit"), "tl|beauty|tab|home")]])
    kit.send_file(chat_id, path, caption=kit.t(uid, "beauty.preview.caption",
                                               w=im.width, h=im.height),
                  as_photo=True, kb=kb)


# ═══════════════════════════ MENU / NHẬN ẢNH ═══════════════════════
def menu(kit, call, _payload=""):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if st and st[0] in (STEP, "beauty:text"):
        data = st[1]
        for k, v in DEFAULTS.items():
            data.setdefault("p", {}).setdefault(k, v)
        kit.edit(call, _status(kit, uid, data), _kb_main(kit.lang(uid)))
        return
    if st:                                  # phiên treo (đang chờ ảnh / chờ chữ): bỏ
        kit.clear_state(chat_id, uid)
    lang = kit.lang(uid)
    webapp = _webapp_url()
    if webapp and _is_private(call):
        rows = [
            [ui.BWA(kit.t(uid, "beauty.btn.webapp"), webapp)],
            [ui.B(kit.t(uid, "beauty.btn.pick"), "tl|beauty|pick|")],
            ui._back(lang, "tl|core|grp|E"),
        ]
        kit.edit(call, kit.t(uid, "tool.beauty.desc") + "\n\n" + kit.t(uid, "beauty.webapp.tip"),
                 ui.M(rows))
        return
    kit.edit(call, kit.t(uid, "tool.beauty.desc"),
             ui.kb_tool(lang, KEY, [("beauty.btn.pick", "tl|beauty|pick|")]))


def pick(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, "beauty:file", kit.t(uid, "beauty.ask"),
            ui.kb_cancel(kit.lang(uid), KEY), data={"mode": "single"})


def on_webapp(kit, msg):
    """Nhận tham số từ trình chỉnh ảnh Mini App (Telegram.WebApp.sendData)."""
    src_msg = getattr(msg, "src", None)
    wd = getattr(src_msg, "web_app_data", None) if src_msg is not None else None
    raw = (getattr(wd, "data", "") or "") if wd is not None else ""
    if not raw:
        return False
    try:
        payload = json.loads(raw)
    except Exception:
        return False
    if not isinstance(payload, dict) or payload.get("t") != "beauty":
        return False

    p = dict(DEFAULTS)
    sp = payload.get("p") or {}
    if isinstance(sp, dict):
        for key, val in sp.items():
            if key in DEFAULTS and isinstance(val, (int, float, str)):
                p[key] = val
    crop = sp.get("crop") or [0, 0]

    uid, chat_id = msg.from_user.id, msg.chat.id
    kit.store.set_state(chat_id, uid, WEBSETP,
                        {"mode": "single", "p": p, "crop": crop})
    kit.send(chat_id, kit.t(uid, "beauty.webapp.ask"),
             ui.kb_cancel(kit.lang(uid), KEY))
    return True


def on_file(kit, msg, data):
    """Nhận ảnh đầu tiên → mở phiên chỉnh ảnh."""
    path = common.download_image(kit, msg)
    uid, chat_id = msg.from_user.id, msg.chat.id
    try:
        im = _open_image(path)
    except Exception:
        kit.safe_remove(path)
        raise ToolError("err.need_image")
    if max(im.size) > MAX_SIDE_IN:
        im = im.copy()
        im.thumbnail((MAX_SIDE_IN, MAX_SIDE_IN), Image.LANCZOS)

    crop = (data or {}).get("crop") or [0, 0]
    try:
        cw, ch = float(crop[0]), float(crop[1])
    except Exception:
        cw = ch = 0
    if cw > 0 and ch > 0:
        im = _center_crop(im, cw / ch)

    src = kit.temp_path(".jpg")
    im.convert("RGB").save(src, "JPEG", quality=95)
    kit.safe_remove(path)

    mode = (data or {}).get("mode") or "single"
    kit.clear_state(chat_id, uid)
    p = dict(DEFAULTS)
    preset = (data or {}).get("p") or {}
    if isinstance(preset, dict):
        for key, val in preset.items():
            if key in DEFAULTS and isinstance(val, (int, float, str)):
                p[key] = val
    if mode == "collage":
        extra = list((data or {}).get("extra") or [])
        extra.append(src)
        data_new = {"src": src, "p": p, "hist": [], "extra": extra,
                    "w": im.width, "h": im.height}
    else:
        data_new = {"src": src, "p": p, "hist": [], "extra": [],
                    "w": im.width, "h": im.height}
    _save_state(kit, chat_id, uid, data_new)

    if mode == "collage":
        kit.send(chat_id, _status(kit, uid, data_new), _kb_collage(kit.lang(uid), p, len(data_new["extra"])))
    else:
        kit.send(chat_id, kit.t(uid, "beauty.got", w=im.width, h=im.height,
                                size=render.size_human(os.path.getsize(src)))
                 + "\n\n" + _status(kit, uid, data_new), _kb_main(kit.lang(uid)))


def add_more(kit, call, _payload=""):
    """Giữ nguyên phiên, chỉ nhắc gửi thêm ảnh (ảnh mới sẽ được ghép vào)."""
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    if not st or st[0] != STEP:
        return pick(kit, call)
    kit.send(chat_id, kit.t(uid, "beauty.collage.add_hint"),
             ui.kb_cancel(kit.lang(uid), KEY))


def on_session_input(kit, msg, data):
    """Đang trong phiên chỉnh ảnh: nhận thêm ảnh, hoặc nhận chữ để chèn."""
    text = (getattr(msg, "text", None) or "").strip()
    uid, chat_id = msg.from_user.id, msg.chat.id
    state = kit.store.get_state(chat_id, uid)
    step = state[0] if state else ""
    st_data = state[1] if state else {}
    p = dict(DEFAULTS)
    p.update(st_data.get("p") or {})
    st_data["p"] = p
    st_data.setdefault("extra", [])
    st_data.setdefault("hist", [])

    has_img = bool(getattr(msg, "photo", None) or
                   (getattr(msg, "document", None) and
                    (msg.document.file_name or "").lower().endswith(
                        (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"))))
    if has_img:
        path = common.download_image(kit, msg)
        try:
            im = _open_image(path)
        except Exception:
            kit.safe_remove(path)
            raise ToolError("err.need_image")
        if max(im.size) > MAX_SIDE_IN:
            im = im.copy()
            im.thumbnail((MAX_SIDE_IN, MAX_SIDE_IN), Image.LANCZOS)
        saved = kit.temp_path(".jpg")
        im.convert("RGB").save(saved, "JPEG", quality=95)
        kit.safe_remove(path)
        if len(st_data["extra"]) >= 9:
            st_data["extra"] = []
        if not st_data["extra"] and st_data.get("src"):
            st_data["extra"].append(st_data["src"])
        st_data["extra"].append(saved)
        if len(st_data["extra"]) == 1:
            st_data["src"] = saved
        st_data["w"], st_data["h"] = im.width, im.height
        _save_state(kit, chat_id, uid, st_data)
        n = len(st_data["extra"])
        kit.send(chat_id, kit.t(uid, "beauty.collage.added", n=n) + "\n\n" + _status(kit, uid, st_data),
                 _kb_collage(kit.lang(uid), p, n) if n > 1 else _kb_main(kit.lang(uid)))
        return

    if text:
        if step != "beauty:text":
            kit.send(chat_id, kit.t(uid, "beauty.use_buttons"), _kb_main(kit.lang(uid)))
            return
        _push_hist(st_data)
        p["text"] = text[:120]
        _save_state(kit, chat_id, uid, st_data)
        kit.send(chat_id, kit.t(uid, "beauty.text.saved", text=text[:60]), _kb_deco(kit.lang(uid), p))
        return

    kit.send(chat_id, kit.t(uid, "beauty.need_image_again"), _kb_main(kit.lang(uid)))


# ═══════════════════════════ CALLBACKS ═════════════════════════════
def tab(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    lang = kit.lang(uid)
    kit.edit(call, _status(kit, uid, data), _tab_kb(kit, lang, data, payload or "home"))


def step(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    m = re.match(r"^([a-z]+)([+-]\d+)$", payload or "")
    if not m:
        return kit.toast(call)
    code, delta = m.group(1), int(m.group(2))
    if code not in SLIDERS:
        return kit.toast(call)
    _label, lo, hi, _st = SLIDERS[code]
    p = data["p"]
    cur = int(p.get(code) or 0)
    _push_hist(data)
    p[code] = max(lo, min(hi, cur + delta))
    _save_state(kit, chat_id, uid, data)
    tab_for = {"smooth": "beauty", "whiten": "beauty", "slim": "beauty",
               "eye": "beauty", "lip": "beauty", "blemish": "beauty",
               "tol": "bg", "hh": "light", "hs": "light", "hl": "light"}.get(code, "light")
    kit.edit(call, _status(kit, uid, data), _tab_kb(kit, kit.lang(uid), data, tab_for))


def set_filter(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    if payload not in FILTERS:
        return kit.toast(call)
    _push_hist(data)
    data["p"]["filter"] = payload
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_filter(kit.lang(uid), data["p"]))


def preset(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    table = {
        "soft": {"smooth": 25, "whiten": 12, "slim": 10, "eye": 10, "lip": 12, "blemish": 15},
        "med": {"smooth": 50, "whiten": 25, "slim": 25, "eye": 25, "lip": 25, "blemish": 30},
        "strong": {"smooth": 75, "whiten": 45, "slim": 45, "eye": 45, "lip": 40, "blemish": 45},
    }
    if payload not in table:
        return kit.toast(call)
    _push_hist(data)
    data["p"].update(table[payload])
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_beauty(kit.lang(uid), data["p"]))


def set_cut(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    if payload not in ("none", "grabcut", "key"):
        return kit.toast(call)
    _push_hist(data)
    data["p"]["cut"] = payload
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_bg(kit.lang(uid), data["p"]))


def set_fill(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    if payload not in ("transparent", "white", "color", "blur"):
        return kit.toast(call)
    data["p"]["fill"] = payload
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_bg(kit.lang(uid), data["p"]))


def bg_color(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    cur = data["p"].get("bgcolor") or BG_COLORS[0]
    try:
        idx = (BG_COLORS.index(cur) + 1) % len(BG_COLORS)
    except ValueError:
        idx = 0
    data["p"]["bgcolor"] = BG_COLORS[idx]
    data["p"]["fill"] = "color"
    _save_state(kit, chat_id, uid, data)
    kit.toast(call, BG_COLORS[idx])
    kit.edit(call, _status(kit, uid, data), _kb_bg(kit.lang(uid), data["p"]))


def set_cols(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    try:
        cols = int(payload)
    except ValueError:
        return kit.toast(call)
    data["p"]["cols"] = max(1, min(4, cols))
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data),
             _kb_collage(kit.lang(uid), data["p"], len(data.get("extra") or [])))


def cycle_gap(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    gap = int(data["p"].get("gap") or 0)
    data["p"]["gap"] = {0: 6, 6: 12, 12: 24, 24: 40, 40: 0}.get(gap, 12)
    _save_state(kit, chat_id, uid, data)
    kit.toast(call, f"gap={data['p']['gap']}")
    kit.edit(call, _status(kit, uid, data),
             _kb_collage(kit.lang(uid), data["p"], len(data.get("extra") or [])))


def cycle_bg_color(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    cur = data["p"].get("collage_bg") or BG_COLORS[0]
    try:
        idx = (BG_COLORS.index(cur) + 1) % len(BG_COLORS)
    except ValueError:
        idx = 0
    data["p"]["collage_bg"] = BG_COLORS[idx]
    _save_state(kit, chat_id, uid, data)
    kit.toast(call, BG_COLORS[idx])
    kit.edit(call, _status(kit, uid, data),
             _kb_collage(kit.lang(uid), data["p"], len(data.get("extra") or [])))


def clear_extra(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    data["extra"] = []
    _save_state(kit, chat_id, uid, data)
    kit.toast(call, kit.t(uid, "beauty.collage.cleared"))
    kit.edit(call, _status(kit, uid, data), _kb_main(kit.lang(uid)))


def make_collage_cb(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    if len(data.get("extra") or []) < 2:
        return kit.toast(call, kit.t(uid, "beauty.collage.need2"), alert=True)
    _send_preview(kit, call, data)


def rotate(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    data["p"]["rotate"] = (int(data["p"].get("rotate") or 0) + 90) % 360
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_light(kit.lang(uid), data["p"]))


def flip(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    data["p"]["flip"] = 0 if data["p"].get("flip") else 1
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_light(kit.lang(uid), data["p"]))


def ask_text(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    kit.send(chat_id, kit.t(uid, "beauty.text.ask"), ui.kb_cancel(kit.lang(uid), KEY))
    # đổi bước nhưng GIỮ nguyên dữ liệu phiên (không dùng kit.ask vì nó xoá data)
    _save_state(kit, chat_id, uid, data, step="beauty:text")


def cycle_text_size(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    size = float(data["p"].get("text_size") or 1.0)
    data["p"]["text_size"] = {1.0: 1.4, 1.4: 1.9, 1.9: 0.7, 0.7: 1.0}.get(size, 1.0)
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_deco(kit.lang(uid), data["p"]))


def cycle_text_color(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    cur = data["p"].get("text_color") or TEXT_COLORS[0]
    try:
        idx = (TEXT_COLORS.index(cur) + 1) % len(TEXT_COLORS)
    except ValueError:
        idx = 0
    data["p"]["text_color"] = TEXT_COLORS[idx]
    _save_state(kit, chat_id, uid, data)
    kit.toast(call, TEXT_COLORS[idx])
    kit.edit(call, _status(kit, uid, data), _kb_deco(kit.lang(uid), data["p"]))


def set_pos(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    if payload not in POSITIONS:
        return kit.toast(call)
    data["p"]["text_pos"] = payload
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_deco(kit.lang(uid), data["p"]))


def stamp_pos(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    order = ["br", "bl", "tr", "tl", "mc", "bc", "tc"]
    cur = data["p"].get("stamp_pos") or "br"
    data["p"]["stamp_pos"] = order[(order.index(cur) + 1) % len(order)] if cur in order else "br"
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_deco(kit.lang(uid), data["p"]))


def cycle_stamp_size(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    s = float(data["p"].get("stamp_scale") or 1.0)
    data["p"]["stamp_scale"] = {1.0: 1.4, 1.4: 1.9, 1.9: 0.7, 0.7: 1.0}.get(s, 1.0)
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_deco(kit.lang(uid), data["p"]))


def cycle_stamp_color(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    cur = data["p"].get("stamp_color") or STAMP_COLORS[0]
    try:
        idx = (STAMP_COLORS.index(cur) + 1) % len(STAMP_COLORS)
    except ValueError:
        idx = 0
    data["p"]["stamp_color"] = STAMP_COLORS[idx]
    _save_state(kit, chat_id, uid, data)
    kit.toast(call, STAMP_COLORS[idx])
    kit.edit(call, _status(kit, uid, data), _kb_deco(kit.lang(uid), data["p"]))


def set_stamp(kit, call, payload: str):
    chat_id, uid, data = _session(kit, call)
    if payload not in STAMPS:
        return kit.toast(call)
    data["p"]["stamp"] = payload
    _save_state(kit, chat_id, uid, data)
    kit.edit(call, _status(kit, uid, data), _kb_deco(kit.lang(uid), data["p"]))


def deco(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    kit.edit(call, _status(kit, uid, data), _kb_deco(kit.lang(uid), data["p"]))


def preview(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    kit.toast(call, kit.t(uid, "beauty.rendering"))
    _send_preview(kit, call, data)


def save(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    kit.toast(call, kit.t(uid, "beauty.rendering"))
    im = _render(data, FULL_SIDE)
    if data["p"].get("cut") != "none" and data["p"].get("fill") == "transparent":
        path = kit.temp_path(".png")
        im.save(path, "PNG", optimize=True)
    else:
        path = _to_file(kit, im, 93)
    kit.send_file(chat_id, path,
                  caption=kit.t(uid, "beauty.saved", w=im.width, h=im.height),
                  as_photo=False)


def undo(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    hist = data.get("hist") or []
    if not hist:
        return kit.toast(call, kit.t(uid, "beauty.nothing_undo"))
    data["p"] = hist.pop()
    _save_state(kit, chat_id, uid, data)
    kit.toast(call, kit.t(uid, "beauty.undone"))
    kit.edit(call, _status(kit, uid, data), _kb_main(kit.lang(uid)))


def reset(kit, call, _payload=""):
    chat_id, uid, data = _session(kit, call)
    _push_hist(data)
    data["p"] = dict(DEFAULTS)
    _save_state(kit, chat_id, uid, data)
    kit.toast(call, kit.t(uid, "beauty.reset_done"))
    kit.edit(call, _status(kit, uid, data), _kb_main(kit.lang(uid)))


def noop(kit, call, _payload=""):
    return kit.toast(call)


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "pick", pick)
    kit.add_cb(KEY, "addmore", add_more)
    kit.add_cb(KEY, "tab", tab)
    kit.add_cb(KEY, "step", step)
    kit.add_cb(KEY, "filter", set_filter)
    kit.add_cb(KEY, "preset", preset)
    kit.add_cb(KEY, "cut", set_cut)
    kit.add_cb(KEY, "fill", set_fill)
    kit.add_cb(KEY, "bgcolor", bg_color)
    kit.add_cb(KEY, "cols", set_cols)
    kit.add_cb(KEY, "gap", cycle_gap)
    kit.add_cb(KEY, "bgc", cycle_bg_color)
    kit.add_cb(KEY, "clr", clear_extra)
    kit.add_cb(KEY, "collage", make_collage_cb)
    kit.add_cb(KEY, "rotate", rotate)
    kit.add_cb(KEY, "flip", flip)
    kit.add_cb(KEY, "text", ask_text)
    kit.add_cb(KEY, "tsize", cycle_text_size)
    kit.add_cb(KEY, "tcolor", cycle_text_color)
    kit.add_cb(KEY, "tpos", deco)
    kit.add_cb(KEY, "setpos", set_pos)
    kit.add_cb(KEY, "stamp", deco)
    kit.add_cb(KEY, "setstamp", set_stamp)
    kit.add_cb(KEY, "scolor", cycle_stamp_color)
    kit.add_cb(KEY, "ssize", cycle_stamp_size)
    kit.add_cb(KEY, "spos", stamp_pos)
    kit.add_cb(KEY, "deco", deco)
    kit.add_cb(KEY, "preview", preview)
    kit.add_cb(KEY, "save", save)
    kit.add_cb(KEY, "undo", undo)
    kit.add_cb(KEY, "reset", reset)
    kit.add_cb(KEY, "noop", noop)
    kit.add_step("beauty:file", on_file)
    kit.add_step(WEBSETP, on_file)
    kit.add_webapp(on_webapp)
    kit.add_step("beauty:text", on_session_input)
    kit.add_step(STEP, on_session_input)
