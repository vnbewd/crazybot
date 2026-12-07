# -*- coding: utf-8 -*-
"""
tools/video_tool.py — 🎬 Sửa video (CapCut mini) ngay trong Telegram.

Cùng một clip, sửa xong vẫn sửa tiếp được (cắt → lọc màu → ghép nhạc → xuất),
không phải gửi lại từ đầu.

Làm được:
  ✂️ cắt đoạn · ⚡ tốc độ · 🎨 lọc màu · ✍️ chữ trên video · 📐 tỉ lệ khung
  🔄 xoay/lật · 🔊 âm lượng · 🎵 ghép nhạc nền · 🧩 ghép nhiều clip
  🖼 ảnh → video · 📸 lấy ảnh bìa · 🎞 video → GIF · 🗜 nén nhẹ · 🎧 tách nhạc

Toàn bộ xử lý bằng ffmpeg trên máy chủ bot; file gốc chỉ nằm trong thư mục tạm
và bị dọn sau 3 giờ (kit.cleanup_dir lúc khởi động).
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import shutil
import subprocess
import textwrap

from .. import config, i18n, ui
from ..kit import ToolError

log = logging.getLogger("crazybot.video")

KEY = "vid"
GROUP = "A"
EMOJI = "🎬"

STEP_FILE = "vid:file"          # đang chờ video gốc
STEP_TRIM = "vid:trim"          # đang chờ khoảng cắt
STEP_TEXT = "vid:text"          # đang chờ nội dung chữ
STEP_MUSIC = "vid:music"        # đang chờ file nhạc
STEP_MERGE = "vid:merge"        # đang gom nhiều clip
STEP_IMGS = "vid:imgs"          # đang gom ảnh để làm slideshow

STATE_OPT = "vid:opt"           # đã có clip, chờ chọn kiểu
STATE_AGAIN = "vid:again"       # vừa xuất xong, chỉnh tiếp

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"

MAX_SEC = int(os.getenv("CTOOLS_VIDEO_MAX_SEC", "300") or 300)
MAX_OUT_MB = int(os.getenv("CTOOLS_VIDEO_OUT_MB", "45") or 45)
MAX_PARTS = 6
MAX_IMGS = 10

VIDEO_EXT = (".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".3gp", ".ts")
AUDIO_EXT = (".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac")

ACTIONS = (
    "trim", "speed", "filter", "text", "ratio", "rotate",
    "volume", "music", "merge", "slideshow", "thumb", "gif",
    "compress", "audio",
)

# nhãn + giá trị cho từng bảng chọn
OPTIONS: dict[str, list[tuple[str, str]]] = {
    "speed": [("vid.speed_05", "0.5"), ("vid.speed_15", "1.5"),
              ("vid.speed_2", "2"), ("vid.speed_3", "3"), ("vid.speed_4", "4")],
    "filter": [("vid.f_cinematic", "cinematic"), ("vid.f_vintage", "vintage"),
               ("vid.f_bw", "bw"), ("vid.f_warm", "warm"),
               ("vid.f_cool", "cool"), ("vid.f_vivid", "vivid"),
               ("vid.f_soft", "soft")],
    "ratio": [("vid.r_916", "9:16"), ("vid.r_11", "1:1"),
              ("vid.r_169", "16:9"), ("vid.r_45", "4:5")],
    "rotate": [("vid.rot_90", "cw"), ("vid.rot_270", "ccw"),
               ("vid.rot_180", "180"), ("vid.flip_h", "fh"), ("vid.flip_v", "fv")],
    "volume": [("vid.vol_mute", "0"), ("vid.vol_50", "0.5"),
               ("vid.vol_150", "1.5"), ("vid.vol_200", "2")],
    "music": [("vid.mus_duck", "duck"), ("vid.mus_replace", "replace")],
    "thumb": [("vid.thumb_1", "1"), ("vid.thumb_3", "3"), ("vid.thumb_mid", "mid")],
    "gif": [("vid.gif_3", "3"), ("vid.gif_5", "5"), ("vid.gif_full", "full")],
    "compress": [("vid.comp_720", "720"), ("vid.comp_480", "480")],
}

RATIO_SIZE = {"9:16": (720, 1280), "1:1": (720, 720),
              "16:9": (1280, 720), "4:5": (864, 1080)}

FILTERS = {
    "cinematic": "eq=contrast=1.12:saturation=1.05:brightness=-0.02,"
                 "colorbalance=bs=0.10:bm=0.05",
    "vintage": "curves=vintage,eq=saturation=0.92:contrast=1.05,vignette=PI/5",
    "bw": "hue=s=0,eq=contrast=1.15",
    "warm": "colorbalance=rs=0.12:gs=0.04:bs=-0.10,eq=saturation=1.08",
    "cool": "colorbalance=bs=0.14:gs=0.02:rs=-0.08,eq=saturation=1.05",
    "vivid": "eq=saturation=1.45:contrast=1.10",
    "soft": "gblur=sigma=0.4,eq=brightness=0.03:contrast=1.03:saturation=1.03",
}

FONT_FALLBACK = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


# ═══════════════════════════ ffmpeg ═══════════════════════════
def _run(args: list[str], timeout: int = 300) -> None:
    if not shutil.which("ffmpeg"):
        raise ToolError("vid.no_ffmpeg")
    cmd = [FFMPEG, "-hide_banner", "-nostdin", "-y", "-loglevel", "error"] + args
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise ToolError("vid.no_ffmpeg")
    except Exception:
        log.exception("không chạy được ffmpeg")
        raise ToolError("vid.fail")
    if proc.returncode != 0:
        log.warning("ffmpeg lỗi: %s", proc.stderr.decode("utf-8", "ignore")[-600:])
        raise ToolError("vid.fail")


def _enc(crf: int = 23, abr: str = "128k") -> list[str]:
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", abr,
            "-movflags", "+faststart", "-max_muxing_queue_size", "1024"]


def info(path: str) -> dict:
    """Thông tin cơ bản của file media."""
    cmd = [FFPROBE, "-v", "error", "-print_format", "json",
           "-show_format", "-show_streams", path]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=60).stdout
        data = json.loads(out.decode("utf-8", "ignore") or "{}")
    except Exception:
        data = {}
    streams = data.get("streams") or []
    vids = [s for s in streams if s.get("codec_type") == "video"]
    auds = [s for s in streams if s.get("codec_type") == "audio"]
    fmt = data.get("format") or {}
    dur = 0.0
    try:
        dur = float(fmt.get("duration") or 0)
    except (TypeError, ValueError):
        dur = 0.0
    if dur <= 0 and vids:
        try:
            dur = float(vids[0].get("duration") or 0)
        except (TypeError, ValueError):
            dur = 0.0
    w = int(vids[0].get("width") or 0) if vids else 0
    h = int(vids[0].get("height") or 0) if vids else 0
    return {"dur": dur, "w": w, "h": h, "has_video": bool(vids),
            "has_audio": bool(auds), "size": os.path.getsize(path) if os.path.exists(path) else 0}


def fmt_dur(sec: float) -> str:
    sec = max(0, int(round(sec or 0)))
    return f"{sec // 60}:{sec % 60:02d}"


def fmt_size(num: int) -> str:
    mb = (num or 0) / (1024 * 1024)
    return f"{mb:.1f}MB" if mb >= 1 else f"{int(num / 1024)}KB"


def _font() -> str:
    for path in tuple(config.FONT_BOLD_CANDIDATES) + FONT_FALLBACK:
        if os.path.exists(path):
            return path
    return ""


# ═══════════════════════════ thao tác ════════════════════════
def op_trim(src: str, out: str, start: float, end: float) -> None:
    dur = max(0.5, end - start)
    _run(["-ss", f"{start:.3f}", "-i", src, "-t", f"{dur:.3f}"] + _enc() + [out])


def op_speed(src: str, out: str, factor: float) -> None:
    factor = min(4.0, max(0.25, factor))
    meta = info(src)
    args = ["-i", src]
    vf = f"setpts=PTS/{factor}"
    if meta["has_audio"]:
        chain, left = [], factor
        while left > 2.0:
            chain.append("atempo=2.0")
            left /= 2.0
        while left < 0.5:
            chain.append("atempo=0.5")
            left /= 0.5
        chain.append(f"atempo={left:.4f}")
        _run(args + ["-vf", vf, "-af", ",".join(chain)] + _enc() + [out])
    else:
        _run(args + ["-vf", vf, "-an"] + _enc() + [out])


def op_filter(src: str, out: str, name: str) -> None:
    flt = FILTERS.get(name)
    if not flt:
        raise ToolError("vid.fail")
    _run(["-i", src, "-vf", flt] + _enc() + [out])


def op_text(src: str, out: str, text: str, pos: str, tmp_dir: str) -> None:
    text = (text or "").strip()[:200]
    if not text:
        raise ToolError("vid.ask_text")
    meta = info(src)
    height = meta["h"] or 720
    size = max(18, int(height / 18))
    wrapped = "\n".join(textwrap.wrap(text, 24)[:4])
    txt_path = os.path.join(tmp_dir, f"cap_{abs(hash(wrapped)) % 10 ** 8}.txt")
    with open(txt_path, "w", encoding="utf-8") as fh:
        fh.write(wrapped)
    y = {"top": "h*0.08", "mid": "(h-text_h)/2", "bottom": "h*0.80"}.get(pos, "h*0.80")
    font = _font()
    parts = [f"textfile='{txt_path}'", f"fontsize={size}", "fontcolor=white",
             "line_spacing=10", "box=1", "boxcolor=black@0.45", "boxborderw=18",
             "x=(w-text_w)/2", f"y={y}"]
    if font:
        parts.insert(1, f"fontfile='{font}'")
    _run(["-i", src, "-vf", "drawtext=" + ":".join(parts)] + _enc() + [out])


def op_ratio(src: str, out: str, ratio: str) -> None:
    tw, th = RATIO_SIZE.get(ratio, RATIO_SIZE["9:16"])
    meta = info(src)
    w, h = meta["w"] or tw, meta["h"] or th
    target = tw / th
    src_ar = w / h if h else target
    if src_ar > target:                  # quá ngang → cắt hai bên
        cw, ch = int(h * target), h
    else:                                # quá dọc → cắt trên dưới
        cw, ch = w, int(w / target)
    cw, ch = max(2, cw // 2 * 2), max(2, ch // 2 * 2)
    vf = (f"crop={cw}:{ch}:(iw-{cw})/2:(ih-{ch})/2,scale={tw}:{th}:flags=lanczos,setsar=1")
    _run(["-i", src, "-vf", vf] + _enc() + [out])


def op_rotate(src: str, out: str, mode: str) -> None:
    vf = {
        "cw": "transpose=1",
        "ccw": "transpose=2",
        "180": "transpose=1,transpose=1",
        "fh": "hflip",
        "fv": "vflip",
    }.get(mode, "transpose=1")
    _run(["-i", src, "-vf", vf] + _enc() + [out])


def op_volume(src: str, out: str, value: float) -> None:
    if value <= 0:
        _run(["-i", src, "-an", "-c:v", "copy", out])
        return
    meta = info(src)
    if not meta["has_audio"]:
        raise ToolError("vid.no_audio")
    value = min(4.0, value)
    _run(["-i", src, "-af", f"volume={value:.2f}:precision=float"] + _enc() + [out])


def op_music(src: str, out: str, music: str, mode: str) -> None:
    meta = info(src)
    dur = max(1.0, meta["dur"])
    base = ["-i", src, "-stream_loop", "-1", "-i", music]
    if mode == "replace" or not meta["has_audio"]:
        _run(base + ["-map", "0:v:0", "-map", "1:a:0", "-shortest",
                     "-t", f"{dur:.3f}"] + _enc() + [out])
        return
    flt = ("[1:a]volume=0.45[m];"
           "[0:a]volume=0.55[o];"
           "[o][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    _run(base + ["-filter_complex", flt, "-map", "0:v:0", "-map", "[a]",
                 "-t", f"{dur:.3f}"] + _enc() + [out])


def _normalize(src: str, out: str, w: int, h: int) -> None:
    meta = info(src)
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=30")
    args = ["-i", src]
    if meta["has_audio"]:
        args += ["-map", "0:v:0", "-map", "0:a:0", "-vf", vf]
    else:
        args += ["-f", "lavfi", "-t", f"{max(meta['dur'], 0.5):.3f}",
                 "-i", "anullsrc=r=44100:cl=stereo",
                 "-map", "0:v:0", "-map", "1:a:0", "-vf", vf, "-shortest"]
    _run(args + _enc(26) + [out])


def op_merge(parts: list[str], out: str, tmp_dir: str) -> None:
    if len(parts) < 2:
        raise ToolError("vid.need_more")
    meta = info(parts[0])
    w, h = meta["w"] or 1280, meta["h"] or 720
    long_side = max(w, h)
    if long_side > 1280:
        k = 1280 / long_side
        w, h = int(w * k), int(h * k)
    w, h = max(2, w // 2 * 2), max(2, h // 2 * 2)
    norm = []
    for i, part in enumerate(parts):
        dest = os.path.join(tmp_dir, f"norm_{abs(hash(part)) % 10 ** 8}_{i}.mp4")
        _normalize(part, dest, w, h)
        norm.append(dest)
    list_path = os.path.join(tmp_dir, f"concat_{abs(hash(out)) % 10 ** 8}.txt")
    with open(list_path, "w", encoding="utf-8") as fh:
        for part in norm:
            fh.write(f"file '{part}'\n")
    _run(["-f", "concat", "-safe", "0", "-i", list_path,
          "-c", "copy", "-movflags", "+faststart", out], timeout=420)


def op_slideshow(images: list[str], out: str, per: float = 3.0) -> None:
    if not images:
        raise ToolError("err.need_image")
    w, h = 720, 1280
    args, chains = [], []
    for i, img in enumerate(images[:MAX_IMGS]):
        args += ["-loop", "1", "-t", f"{per:.2f}", "-i", img]
        chains.append(
            f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=30,format=yuv420p[v{i}]"
        )
    n = len(chains)
    concat = "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[out]"
    flt = ";".join(chains) + ";" + concat
    _run(args + ["-filter_complex", flt, "-map", "[out]", "-an"] + _enc(24) + [out],
         timeout=420)


def op_thumb(src: str, out: str, at: str) -> None:
    meta = info(src)
    when = {"1": 1.0, "3": 3.0}.get(at, max(0.0, meta["dur"] / 2))
    when = min(when, max(0.0, meta["dur"] - 0.2))
    _run(["-ss", f"{when:.2f}", "-i", src, "-frames:v", "1", "-q:v", "3", out])


def op_gif(src: str, out: str, mode: str) -> None:
    meta = info(src)
    dur = {"3": 3.0, "5": 5.0}.get(mode, min(10.0, meta["dur"] or 3))
    dur = min(dur, max(1.0, meta["dur"] or dur))
    flt = ("fps=12,scale=480:-1:flags=lanczos,split[a][b];"
           "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer")
    _run(["-ss", "0", "-t", f"{dur:.2f}", "-i", src,
          "-filter_complex", flt, "-loop", "0", out], timeout=240)


def op_compress(src: str, out: str, height: str) -> None:
    h = 720 if str(height) == "720" else 480
    vf = f"scale=-2:{h}:flags=lanczos"
    _run(["-i", src, "-vf", vf] + _enc(30, "96k") + [out])


def op_audio(src: str, out: str) -> None:
    meta = info(src)
    if not meta["has_audio"]:
        raise ToolError("vid.no_audio")
    _run(["-i", src, "-vn", "-c:a", "libmp3lame", "-b:a", "192k", out])


# ═══════════════════════════ khung chat ═══════════════════════
def _set(kit, chat_id, uid, step: str, data: dict | None = None) -> None:
    """Đặt phiên nhập theo (chat, user) — không cần đối tượng Message."""
    kit.store.set_state(chat_id, uid, step, data or {})


def _get(kit, chat_id, uid):
    return _get(kit, chat_id, uid)


def _label(lang: str, key: str, **kw) -> str:
    return i18n.t(lang, key, **kw)


def _opts_kb(lang: str, act: str):
    pairs = [(_label(lang, key), f"tl|vid|go|{act}:{val}") for key, val in OPTIONS.get(act, [])]
    return ui.kb_buttons(lang, pairs, back_cb="tl|vid|menu|")


def _ask_video_text(lang: str) -> str:
    return _label(lang, "vid.ask_video", max=MAX_SEC // 60)


def menu(kit, call):
    """Màn hình chính của tool video."""
    lang = kit.lang(call.from_user.id)
    kit.clear_state(call.message.chat.id, call.from_user.id)
    pairs = [(_label(lang, f"vid.act.{a}"), f"tl|vid|ask|{a}") for a in ACTIONS]
    rows = ui.kb_buttons(lang, pairs, back_cb="tl|core|grp|A", per_row=2)
    body = _label(lang, "vid.title") + "\n\n" + _label(lang, "vid.body")
    if not shutil.which("ffmpeg"):
        # nói thẳng thiếu bộ xử lý, đừng để người dùng bấm rồi nhận lỗi chung chung
        body += "\n\n⚠️ " + _label(lang, "vid.no_ffmpeg")
    kit.edit(call, body, rows)


def ask(kit, call, act: str = ""):
    """Bắt đầu một thao tác: xin video (hoặc ảnh / nhiều clip)."""
    lang = kit.lang(call.from_user.id)
    kit.clear_state(call.message.chat.id, call.from_user.id)
    if act == "slideshow":
        kit.ask(call, STEP_IMGS, _label(lang, "vid.ask_imgs"),
                ui.kb_cancel(lang, KEY, [(("✅ " + _label(lang, "vid.imgs_go")), "tl|vid|mk|")]),
                {"imgs": []})
        return
    if act == "merge":
        kit.ask(call, STEP_MERGE, _label(lang, "vid.ask_more", n=0),
                ui.kb_cancel(lang, KEY, [(("✅ " + _label(lang, "vid.merge_go")), "tl|vid|mk|")]),
                {"parts": []})
        return
    kit.ask(call, STEP_FILE, _ask_video_text(lang), ui.kb_cancel(lang, KEY),
            {"act": act or "trim"})


# ─────────── nhận file ───────────
def _is_video(msg) -> bool:
    if getattr(msg, "video", None):
        return True
    doc = getattr(msg, "document", None)
    if doc:
        name = (doc.file_name or "").lower()
        mime = (doc.mime_type or "").lower()
        return name.endswith(VIDEO_EXT) or mime.startswith("video/")
    return False


def _is_audio(msg) -> bool:
    if getattr(msg, "audio", None):
        return True
    doc = getattr(msg, "document", None)
    if doc:
        name = (doc.file_name or "").lower()
        mime = (doc.mime_type or "").lower()
        return name.endswith(AUDIO_EXT) or mime.startswith("audio/")
    return False


def _take_video(kit, msg) -> str:
    if not _is_video(msg):
        raise ToolError("vid.need_video")
    path, _name = kit.download(msg)
    if not os.path.splitext(path)[1].lower() in VIDEO_EXT:
        new = path + ".mp4"
        os.replace(path, new)
        path = new
    meta = info(path)
    if not meta["has_video"]:
        kit.safe_remove(path)
        raise ToolError("vid.need_video")
    if meta["dur"] > MAX_SEC:
        kit.safe_remove(path)
        raise ToolError("vid.too_long", max=MAX_SEC)
    if meta["dur"] <= 0:
        kit.safe_remove(path)
        raise ToolError("vid.need_video")
    return path


def on_video(kit, msg, data):
    """Người dùng vừa gửi video gốc."""
    lang = kit.lang(msg.from_user.id)
    act = (data or {}).get("act") or "trim"
    path = _take_video(kit, msg)
    meta = info(path)
    if act == "trim":
        kit.ask(msg, STEP_TRIM, _label(lang, "vid.ask_trim", dur=fmt_dur(meta["dur"])),
                ui.kb_cancel(lang, KEY), {"path": path, "dur": meta["dur"]})
        return
    if act == "text":
        kit.ask(msg, STEP_TEXT, _label(lang, "vid.ask_text"),
                ui.kb_cancel(lang, KEY), {"path": path})
        return
    if act == "music":
        kit.ask(msg, STEP_MUSIC, _label(lang, "vid.ask_music"),
                ui.kb_cancel(lang, KEY), {"path": path})
        return
    kit.set_state(msg, STATE_OPT, {"path": path})
    if act == "audio":
        _render_and_send(kit, msg.chat.id, msg.from_user.id, act, "", path)
        return
    kit.send(msg.chat.id, _label(lang, "vid.act_title") + "\n" +
             _label(lang, f"vid.act.{act}"), _opts_kb(lang, act))


def on_trim(kit, msg, data):
    lang = kit.lang(msg.from_user.id)
    path = (data or {}).get("path") or ""
    if not os.path.exists(path):
        raise ToolError("err.state_expired")
    dur = float((data or {}).get("dur") or info(path)["dur"])
    start, end = _parse_range(msg.text or "", dur)
    if end is None:
        raise ToolError("vid.bad_range")
    kit.set_state(msg, STATE_AGAIN, {"path": path})
    _render_and_send(kit, msg.chat.id, msg.from_user.id, "trim", f"{start}:{end}", path)


def on_text(kit, msg, data):
    lang = kit.lang(msg.from_user.id)
    path = (data or {}).get("path") or ""
    if not os.path.exists(path):
        raise ToolError("err.state_expired")
    text = (msg.text or "").strip()
    if not text:
        raise ToolError("vid.ask_text")
    kit.set_state(msg, STATE_OPT, {"path": path, "text": text})
    kit.send(msg.chat.id, _label(lang, "vid.ask_pos"),
             ui.kb_buttons(lang, [
                 (_label(lang, "vid.pos_top"), "tl|vid|pos|top"),
                 (_label(lang, "vid.pos_mid"), "tl|vid|pos|mid"),
                 (_label(lang, "vid.pos_bottom"), "tl|vid|pos|bottom"),
             ], back_cb="tl|vid|menu|"))


def on_music(kit, msg, data):
    path = (data or {}).get("path") or ""
    if not os.path.exists(path):
        raise ToolError("err.state_expired")
    if not _is_audio(msg):
        raise ToolError("vid.need_music")
    song, _name = kit.download(msg)
    if not os.path.splitext(song)[1].lower() in AUDIO_EXT:
        new = song + ".mp3"
        os.replace(song, new)
        song = new
    kit.set_state(msg, STATE_OPT, {"path": path, "song": song})
    lang = kit.lang(msg.from_user.id)
    kit.send(msg.chat.id, _label(lang, "vid.ask_music_mode"),
             _opts_kb(lang, "music"))


def on_merge(kit, msg, data):
    lang = kit.lang(msg.from_user.id)
    parts = list((data or {}).get("parts") or [])
    path = _take_video(kit, msg)
    parts.append(path)
    if len(parts) >= MAX_PARTS:
        kit.set_state(msg, STATE_OPT, {"path": path})
        _render_and_send(kit, msg.chat.id, msg.from_user.id, "merge", "", path, parts=parts)
        return
    kit.ask(msg, STEP_MERGE, _label(lang, "vid.ask_more", n=len(parts)),
            ui.kb_cancel(lang, KEY, [(("✅ " + _label(lang, "vid.merge_go")), "tl|vid|mk|")]),
            {"parts": parts})


def on_images(kit, msg, data):
    images = list((data or {}).get("imgs") or [])
    if not getattr(msg, "photo", None):
        raise ToolError("err.need_image")
    path, _name = kit.download(msg)
    images.append(path)
    kit.set_state(msg, STEP_IMGS, {"imgs": images})
    lang = kit.lang(msg.from_user.id)
    if len(images) >= MAX_IMGS:
        kit.send(msg.chat.id, _label(lang, "vid.imgs_enough", n=len(images)))
        return
    kit.send(msg.chat.id, _label(lang, "vid.imgs_got", n=len(images)),
             ui.kb_buttons(lang, [("✅ " + _label(lang, "vid.imgs_go"), "tl|vid|mk|")],
                           back_cb="tl|vid|menu|"))


def on_text_pos(kit, call, pos: str = ""):
    """Đã có chữ + vị trí → vẽ lên video."""
    _uid = call.from_user.id
    chat_id = call.message.chat.id
    st = _get(kit, chat_id, _uid)
    if not st:
        return kit.toast(call, _label(kit.lang(_uid), "err.state_expired"))
    path = (st[1] or {}).get("path") or ""
    text = (st[1] or {}).get("text") or ""
    if not path or not os.path.exists(path):
        return kit.toast(call, _label(kit.lang(_uid), "err.state_expired"))
    kit.toast(call)
    kit.set_state(call, STATE_AGAIN, {"path": path})
    _render_and_send(kit, chat_id, _uid, "text", f"{pos or 'bottom'}", path, text=text)


def do_go(kit, call, payload: str = ""):
    """Bấm một lựa chọn trong bảng chọn."""
    uid = call.from_user.id
    chat_id = call.message.chat.id
    lang = kit.lang(uid)
    act, _, opt = (payload or "").partition(":")
    st = _get(kit, chat_id, uid)
    if not st:
        return kit.toast(call, _label(lang, "err.state_expired"))
    data = st[1] or {}
    path = data.get("path") or ""
    if not path or not os.path.exists(path):
        return kit.toast(call, _label(lang, "err.state_expired"))
    if act == "trim":                            # cắt đoạn cần nhập tay
        return kit.ask(call, STEP_TRIM, _label(lang, "vid.ask_trim", dur=fmt_dur(info(path)["dur"])),
                       ui.kb_cancel(lang, KEY), {"path": path, "dur": info(path)["dur"]})
    kit.toast(call)
    kit.set_state(call, STATE_AGAIN, {"path": path})
    _render_and_send(kit, chat_id, uid, act, opt, path,
                     song=data.get("song") or "")


def again(kit, call, payload: str = ""):
    """Chỉnh tiếp chính file vừa xuất."""
    uid = call.from_user.id
    chat_id = call.message.chat.id
    lang = kit.lang(uid)
    st = _get(kit, chat_id, uid)
    path = ((st[1] or {}).get("path") if st else "") or ""
    if not path or not os.path.exists(path):
        return kit.toast(call, _label(lang, "err.state_expired"))
    kit.toast(call)
    kit.set_state(call, STATE_OPT, {"path": path})
    pairs = [(_label(lang, f"vid.act.{a}"), f"tl|vid|asknow|{a}") for a in ACTIONS]
    kit.edit(call, _label(lang, "vid.again_body", dur=fmt_dur(info(path)["dur"])),
             ui.kb_buttons(lang, pairs, back_cb="tl|vid|menu|", per_row=2))


def ask_now(kit, call, act: str = ""):
    """Đã có clip đang sửa → vào thẳng bảng chọn của thao tác đó."""
    uid = call.from_user.id
    chat_id = call.message.chat.id
    lang = kit.lang(uid)
    st = _get(kit, chat_id, uid)
    path = ((st[1] or {}).get("path") if st else "") or ""
    if not path or not os.path.exists(path):
        return kit.toast(call, _label(lang, "err.state_expired"))
    kit.toast(call)
    kit.set_state(call, STATE_OPT, {"path": path})
    if act == "trim":
        return kit.ask(call, STEP_TRIM, _label(lang, "vid.ask_trim", dur=fmt_dur(info(path)["dur"])),
                       ui.kb_cancel(lang, KEY), {"path": path, "dur": info(path)["dur"]})
    if act == "text":
        return kit.ask(call, STEP_TEXT, _label(lang, "vid.ask_text"),
                       ui.kb_cancel(lang, KEY), {"path": path})
    if act == "music":
        return kit.ask(call, STEP_MUSIC, _label(lang, "vid.ask_music"),
                       ui.kb_cancel(lang, KEY), {"path": path})
    if act == "audio":
        return _render_and_send(kit, chat_id, uid, "audio", "", path)
    kit.edit(call, _label(lang, "vid.act_title") + "\n" + _label(lang, f"vid.act.{act}"),
             _opts_kb(lang, act))


def mk(kit, call, payload: str = ""):
    """Nút ✅ của luồng ghép clip / làm slideshow."""
    uid = call.from_user.id
    chat_id = call.message.chat.id
    lang = kit.lang(uid)
    st = _get(kit, chat_id, uid)
    if not st:
        return kit.toast(call, _label(lang, "err.state_expired"))
    step, data = st
    if step == STEP_MERGE:
        parts = list((data or {}).get("parts") or [])
        if len(parts) < 2:
            return kit.toast(call, _label(lang, "vid.need_more"), alert=True)
        kit.toast(call)
        kit.set_state(call, STATE_AGAIN, {"path": parts[0]})
        _render_and_send(kit, chat_id, uid, "merge", "", parts[0], parts=parts)
        return
    if step == STEP_IMGS:
        imgs = list((data or {}).get("imgs") or [])
        if not imgs:
            return kit.toast(call, _label(lang, "err.need_image"), alert=True)
        kit.toast(call)
        kit.set_state(call, STATE_AGAIN, {"path": imgs[0]})
        _render_and_send(kit, chat_id, uid, "slideshow", "", imgs[0], imgs=imgs)
        return
    kit.toast(call)


# ─────────── xuất kết quả ───────────
def _parse_range(text: str, dur: float) -> tuple[float, float | None]:
    """'0:05 - 0:25' | '5 25' | '5-25' | '5' → (start, end)."""
    raw = (text or "").strip().replace(",", ".")
    nums = re.findall(r"\d+(?::\d+)?(?:\.\d+)?", raw)
    if not nums:
        return 0.0, None

    def sec(token: str) -> float:
        if ":" in token:
            mm, ss = token.split(":", 1)
            return float(mm) * 60 + float(ss)
        return float(token)

    vals = [sec(n) for n in nums[:2]]
    start = max(0.0, min(vals[0], dur))
    end = min(vals[1], dur) if len(vals) > 1 else dur
    if end - start < 0.3:
        return start, None
    return start, end


def _render(kit, act: str, opt: str, path: str, data: dict | None = None) -> tuple[str, str]:
    """Chạy thao tác, trả (đường dẫn kết quả, ext)."""
    data = data or {}
    tmp = kit.tmp_dir
    ext = ".mp4"

    if act == "trim":
        s_str, _, e_str = (opt or "").partition(":")
        start, end = float(s_str or 0), float(e_str or 0)
        if end <= start:
            raise ToolError("vid.bad_range")
        out = kit.temp_path(".mp4", "trim")
        op_trim(path, out, start, end)
    elif act == "speed":
        out = kit.temp_path(".mp4", "speed")
        op_speed(path, out, float(opt or 1))
    elif act == "filter":
        out = kit.temp_path(".mp4", "filter")
        op_filter(path, out, opt or "cinematic")
    elif act == "text":
        out = kit.temp_path(".mp4", "text")
        op_text(path, out, data.get("text") or "", opt or "bottom", tmp)
    elif act == "ratio":
        out = kit.temp_path(".mp4", "ratio")
        op_ratio(path, out, opt or "9:16")
    elif act == "rotate":
        out = kit.temp_path(".mp4", "rotate")
        op_rotate(path, out, opt or "cw")
    elif act == "volume":
        out = kit.temp_path(".mp4", "volume")
        op_volume(path, out, float(opt or 1))
    elif act == "music":
        out = kit.temp_path(".mp4", "music")
        song = data.get("song") or ""
        if not song or not os.path.exists(song):
            raise ToolError("vid.need_music")
        op_music(path, out, song, opt or "duck")
    elif act == "merge":
        out = kit.temp_path(".mp4", "merge")
        op_merge(list(data.get("parts") or []), out, tmp)
    elif act == "slideshow":
        out = kit.temp_path(".mp4", "slide")
        op_slideshow(list(data.get("imgs") or []), out)
    elif act == "thumb":
        out = kit.temp_path(".jpg", "thumb")
        op_thumb(path, out, opt or "1")
        ext = ".jpg"
    elif act == "gif":
        out = kit.temp_path(".gif", "gif")
        op_gif(path, out, opt or "3")
        ext = ".gif"
    elif act == "compress":
        out = kit.temp_path(".mp4", "small")
        op_compress(path, out, opt or "720")
    elif act == "audio":
        out = kit.temp_path(".mp3", "audio")
        op_audio(path, out)
        ext = ".mp3"
    else:
        raise ToolError("vid.fail")

    if not os.path.exists(out) or os.path.getsize(out) == 0:
        raise ToolError("vid.fail")
    return out, ext


def _shrink(kit, path: str, ext: str) -> str:
    """Kết quả quá nặng để gửi Telegram → nén lại."""
    if ext != ".mp4" or os.path.getsize(path) <= MAX_OUT_MB * 1024 * 1024:
        return path
    out = kit.temp_path(".mp4", "small")
    try:
        op_compress(path, out, "480")
        if os.path.getsize(out) < os.path.getsize(path):
            return out
    except Exception:
        log.warning("nén lại thất bại")
    return path


def _send_media(kit, chat_id: int, path: str, caption: str, kb, ext: str) -> None:
    bot = kit.bot
    try:
        with open(path, "rb") as fh:
            if ext == ".jpg":
                bot.send_photo(chat_id, fh, caption=caption, reply_markup=kb, parse_mode="HTML")
            elif ext == ".mp3":
                try:
                    bot.send_audio(chat_id, fh, caption=caption, reply_markup=kb,
                                   parse_mode="HTML")
                except Exception:
                    fh.seek(0)
                    bot.send_document(chat_id, fh, caption=caption, reply_markup=kb,
                                      parse_mode="HTML")
            elif ext == ".gif":
                try:
                    bot.send_animation(chat_id, fh, caption=caption, reply_markup=kb,
                                       parse_mode="HTML")
                except Exception:
                    fh.seek(0)
                    bot.send_document(chat_id, fh, caption=caption, reply_markup=kb,
                                      parse_mode="HTML")
            else:
                try:
                    bot.send_video(chat_id, fh, caption=caption, reply_markup=kb,
                                   parse_mode="HTML", supports_streaming=True)
                except Exception:
                    fh.seek(0)
                    bot.send_document(chat_id, fh, caption=caption, reply_markup=kb,
                                      parse_mode="HTML")
    except Exception:
        log.exception("gửi video lỗi")
        kit.send(chat_id, i18n.t(kit._lang_of_chat(chat_id), "err.send_file"))


def _render_and_send(kit, chat_id: int, uid: int, act: str, opt: str, path: str,
                     parts: list[str] | None = None, song: str = "",
                     text: str = "", imgs: list[str] | None = None) -> None:
    lang = kit.lang(uid)
    st = _get(kit, chat_id, uid)
    data = dict((st[1] if st else {}) or {})
    if parts:
        data["parts"] = parts
    if imgs:
        data["imgs"] = imgs
    if song:
        data["song"] = song
    if text:
        data["text"] = text
    try:
        kit.send(chat_id, _label(lang, "vid.working"))
    except Exception:
        pass
    try:
        out, ext = _render(kit, act, opt, path, data)
        out = _shrink(kit, out, ext)
    except ToolError:
        raise
    except Exception:
        log.exception("xuất video lỗi act=%s", act)
        raise ToolError("vid.fail")

    meta = info(out)
    if ext == ".mp4":
        caption = _label(lang, "vid.done", dur=fmt_dur(meta["dur"]),
                         res=f"{meta['w']}×{meta['h']}", size=fmt_size(meta["size"]))
    else:
        caption = _label(lang, "vid.done_file", size=fmt_size(meta["size"]))
    kb = ui.kb_buttons(lang, [
        (_label(lang, "vid.again"), "tl|vid|again|"),
        (_label(lang, "vid.menu"), "tl|vid|menu|"),
    ], back_cb=None, per_row=2)
    _send_media(kit, chat_id, out, caption, kb, ext)
    _set(kit, chat_id, uid, STATE_AGAIN, {"path": out})


# ═══════════════════════════ cài đặt ═════════════════════════
def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "ask", ask)
    kit.add_cb(KEY, "asknow", ask_now)
    kit.add_cb(KEY, "go", do_go)
    kit.add_cb(KEY, "pos", on_text_pos)
    kit.add_cb(KEY, "again", again)
    kit.add_cb(KEY, "mk", mk)
    kit.add_step(STEP_FILE, on_video)
    kit.add_step(STEP_TRIM, on_trim)
    kit.add_step(STEP_TEXT, on_text)
    kit.add_step(STEP_MUSIC, on_music)
    kit.add_step(STEP_MERGE, on_merge)
    kit.add_step(STEP_IMGS, on_images)
