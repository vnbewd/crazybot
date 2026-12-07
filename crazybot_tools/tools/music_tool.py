# -*- coding: utf-8 -*-
"""
tools/music_tool.py — 🎵 Nghe nhạc trong Telegram.

• Dán link YouTube / TikTok / Facebook / SoundCloud / Instagram → bot gửi file audio.
• Tìm bài hát ngay trong bot (5 kết quả) → chọn là phát.
• Playlist riêng: lưu bài, phát lại, xoá.
• Tải về máy (gửi file mp3) để nghe offline.

Vì sao dùng file audio thay vì nhúng trình phát YouTube:
  file audio phát bằng trình phát của Telegram → KHÔNG có quảng cáo, nghe nền được,
  tắt màn hình vẫn chạy, khoá máy vẫn chạy. Nhúng iframe thì không làm được mấy việc đó.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import shutil
import threading
import time

from .. import ui
from ..kit import ToolError

log = logging.getLogger("crazybot.music")

KEY = "music"
GROUP = "E"
EMOJI = "🎵"

STEP_LINK = "music:link"
STEP_SEARCH = "music:search"
STEP_DEL = "music:del"

QUALITIES = ["128", "192", "320"]
MAX_TRACKS = 30
MAX_DURATION = int(os.getenv("CTOOLS_MUSIC_MAX_SEC", "7200") or 7200)   # 2 giờ
MAX_MB = 48
CACHE_HOURS = 24

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

URL_RE = re.compile(r"^https?://", re.I)

_LOCK = threading.RLock()


# ═══════════════════════════ KHO DỮ LIỆU ═══════════════════════════
def _path() -> str:
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(folder, exist_ok=True)
    return os.getenv("CTOOLS_MUSIC_DB", os.path.join(folder, "music.json"))


def _load() -> dict:
    try:
        with open(_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data: dict) -> None:
    path = _path()
    tmp = path + ".tmp"
    try:
        with _LOCK:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
            os.replace(tmp, path)
    except Exception:
        log.exception("không ghi được kho nhạc")


def _user(uid: int) -> dict:
    data = _load()
    u = data.get(str(uid))
    if not isinstance(u, dict):
        u = {}
    u.setdefault("tracks", [])
    u.setdefault("quality", os.getenv("CTOOLS_MUSIC_QUALITY", "192") or "192")
    if u["quality"] not in QUALITIES:
        u["quality"] = "192"
    data[str(uid)] = u
    return u


def _save_user(uid: int, u: dict) -> None:
    data = _load()
    data[str(uid)] = u
    _save(data)


def _cache_dir() -> str:
    folder = os.getenv("CTOOLS_MUSIC_DIR") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "._music")
    os.makedirs(folder, exist_ok=True)
    _prune(folder)
    return folder


CACHE_MAX_MB = int(os.getenv("CTOOLS_MUSIC_CACHE_MB", "1200") or 1200)


def _prune(folder: str) -> None:
    """Xoá file cũ hơn 24h; nếu vẫn quá nặng thì xoá bớt file cũ nhất."""
    cutoff = time.time() - CACHE_HOURS * 3600
    files = []
    try:
        for name in os.listdir(folder):
            p = os.path.join(folder, name)
            try:
                if not os.path.isfile(p):
                    continue
                st = os.stat(p)
                if st.st_mtime < cutoff:
                    os.remove(p)
                else:
                    files.append((st.st_mtime, st.st_size, p))
            except OSError:
                pass
        total = sum(f[1] for f in files)
        limit = CACHE_MAX_MB * 1024 * 1024
        if total > limit:
            for _mtime, size, p in sorted(files):
                try:
                    os.remove(p)
                    total -= size
                except OSError:
                    pass
                if total <= limit * 0.8:
                    break
    except OSError:
        pass


# ═══════════════════════════ YT-DLP ════════════════════════════════
def _ytdlp():
    try:
        import yt_dlp  # noqa: F401
        return yt_dlp
    except Exception:
        return None


def _ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def _base_opts() -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "socket_timeout": 25,
        "retries": 3,
        "fragment_retries": 3,
        "noplaylist": True,
        "cachedir": False,
        "user_agent": UA,
    }
    cookies = os.getenv("CTOOLS_YT_COOKIES") or ""
    if cookies and os.path.exists(cookies):
        opts["cookiefile"] = cookies
    return opts


def search(query: str, limit: int = 5) -> list[dict]:
    yt_dlp = _ytdlp()
    if yt_dlp is None:
        raise ToolError("music.err.lib")
    opts = _base_opts()
    opts.update({"skip_download": True, "extract_flat": "in_playlist"})
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
    out = []
    for e in (info or {}).get("entries") or []:
        if not e:
            continue
        vid = e.get("id") or ""
        url = e.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else "")
        if not url:
            continue
        out.append({
            "id": vid,
            "title": (e.get("title") or "")[:120],
            "duration": int(e.get("duration") or 0),
            "uploader": (e.get("uploader") or e.get("channel") or "")[:60],
            "url": url if url.startswith("http") else f"https://www.youtube.com/watch?v={vid}",
        })
    return out


def _pick_output(info: dict, ydl) -> str | None:
    for d in info.get("requested_downloads") or []:
        for key in ("filepath", "_filename"):
            p = d.get(key)
            if p and os.path.exists(p):
                return p
    try:
        base = ydl.prepare_filename(info)
    except Exception:
        return None
    stem = os.path.splitext(base)[0]
    for ext in (".mp3", ".m4a", ".opus", ".webm", ".ogg", ".aac"):
        if os.path.exists(stem + ext):
            return stem + ext
    return os.path.exists(base) and base or None


def fetch(url: str, quality: str, folder: str) -> dict:
    """Tải audio về folder. Trả {path,title,artist,duration,thumb,id}."""
    yt_dlp = _ytdlp()
    if yt_dlp is None:
        raise ToolError("music.err.lib")
    if not URL_RE.match(url or ""):
        raise ToolError("music.err.link")

    opts = _base_opts()
    opts.update({
        "format": "bestaudio/best",
        "outtmpl": os.path.join(folder, "%(id)s.%(ext)s"),
        "restrictfilenames": True,
        "writethumbnail": True,
    })
    if _ffmpeg():
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": quality,
        }]
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = _pick_output(info, ydl)

    if not path or not os.path.exists(path):
        raise ToolError("music.err.download")
    if os.path.getsize(path) > MAX_MB * 1024 * 1024:
        os.remove(path)
        raise ToolError("music.err.big", max=MAX_MB)

    thumb = None
    stem = os.path.splitext(path)[0]
    for ext in (".jpg", ".webp", ".png"):
        if os.path.exists(stem + ext):
            thumb = stem + ext
            break

    duration = int(info.get("duration") or 0)
    if duration > MAX_DURATION:
        os.remove(path)
        raise ToolError("music.err.duration")

    return {
        "path": path,
        "title": (info.get("title") or "Audio")[:120],
        "artist": (info.get("artist") or info.get("uploader") or "")[:60],
        "duration": duration,
        "thumb": thumb,
        "id": info.get("id") or "",
        "url": url,
    }


# ═══════════════════════════ GỬI NHẠC ══════════════════════════════
def _fmt_dur(sec: int) -> str:
    sec = max(0, int(sec or 0))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _human(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f}{unit}" if unit != "B" else f"{size}B"
        size /= 1024.0
    return f"{size:.1f}MB"


def _thumb_bytes(path: str | None) -> bytes | None:
    if not path or not os.path.exists(path):
        return None
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        im.thumbnail((320, 320))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=86)
        return buf.getvalue()
    except Exception:
        return None


def _send_audio(kit, chat_id: int, uid: int, track: dict, kb=None, caption: str | None = None) -> bool:
    """Gửi file nhạc dạng audio (nghe nền được). Không có send_audio thì gửi document."""
    path = track["path"]
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return False
    bot = kit.bot
    bio = io.BytesIO(data)
    bio.name = os.path.basename(path)
    caption = caption or kit.t(uid, "music.caption",
                               title=track.get("title") or "",
                               dur=_fmt_dur(track.get("duration")),
                               size=_human(len(data)))
    if hasattr(bot, "send_audio"):
        try:
            bot.send_audio(chat_id, bio,
                           caption=caption,
                           reply_markup=kb,
                           title=(track.get("title") or "Audio")[:64],
                           performer=(track.get("artist") or "")[:64],
                           duration=int(track.get("duration") or 0),
                           thumb=_thumb_bytes(track.get("thumb")))
            return True
        except Exception:
            log.exception("send_audio lỗi, thử gửi document")
            bio.seek(0)
    try:
        bot.send_document(chat_id, bio, caption=caption, reply_markup=kb)
        return True
    except Exception:
        log.exception("send_document lỗi")
        return False


def _cache(kit, uid: int, track: dict) -> None:
    """Giữ 1 bản trong cache để 'Tải offline' gửi lại ngay, khỏi tải lại."""
    try:
        folder = _cache_dir()
        ext = os.path.splitext(track["path"])[1] or ".mp3"
        vid = track.get("id") or hashlib.md5(track["path"].encode()).hexdigest()[:10]
        dest = os.path.join(folder, f"{uid}-{vid}{ext}")
        shutil.copyfile(track["path"], dest)
        track["cache"] = dest
    except Exception:
        log.exception("cache nhạc lỗi")


def _last_kb(kit, uid: int) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: kit.t(uid, k)
    return ui.M([
        [ui.B(t("music.btn.save_pl"), "tl|music|addlast|"),
         ui.B(t("music.btn.offline"), "tl|music|file|")],
        [ui.B(t("music.btn.search"), "tl|music|search|"),
         ui.B(t("music.btn.pl"), "tl|music|pl|")],
    ])


def _download_and_send(kit, chat_id: int, uid: int, url: str, kb_extra=None) -> bool:
    u = _user(uid)
    quality = u.get("quality") or "192"
    kit.send(chat_id, kit.t(uid, "music.downloading"))
    folder = _cache_dir()
    try:
        track = fetch(url, quality, folder)
    except ToolError as exc:
        kit.send(chat_id, kit.t(uid, exc.key, **exc.kw),
                 ui.M([[ui.B(kit.t(uid, "music.btn.link"), "tl|music|link|"),
                        ui.B(kit.t(uid, "music.btn.search"), "tl|music|search|")]]))
        return False
    except Exception:
        log.exception("tải nhạc lỗi url=%s", url)
        kit.send(chat_id, kit.t(uid, "music.err.download"),
                 ui.M([[ui.B(kit.t(uid, "music.btn.link"), "tl|music|link|")]]))
        return False

    ok = _send_audio(kit, chat_id, uid, track, kb=_last_kb(kit, uid))
    if not ok:
        kit.send(chat_id, kit.t(uid, "music.err.send"))
    # lưu bài vừa phát để "Lưu vào playlist" / "Tải offline" dùng lại
    u = _user(uid)
    _cache(kit, uid, track)
    u["last"] = {k: track.get(k) for k in ("title", "artist", "duration", "url", "id", "cache")}
    _save_user(uid, u)
    kit.safe_remove(track["path"])
    return ok


# ═══════════════════════════ MENU ══════════════════════════════════
def _menu_text(kit, uid: int) -> str:
    u = _user(uid)
    return kit.t(uid, "music.menu", quality=u.get("quality") or "192",
                 n=len(u.get("tracks") or []))


def _menu_kb(kit, uid: int) -> ui.tg.InlineKeyboardMarkup:
    t = lambda k: kit.t(uid, k)
    return ui.M([
        [ui.B(t("music.btn.link"), "tl|music|link|"),
         ui.B(t("music.btn.search"), "tl|music|search|")],
        [ui.B(t("music.btn.pl"), "tl|music|pl|"),
         ui.B(t("music.btn.offline"), "tl|music|file|")],
        [ui.B(t("music.btn.quality"), "tl|music|quality|")],
    ])


def menu(kit, call, _payload=""):
    uid = call.from_user.id
    kit.edit(call, _menu_text(kit, uid), _menu_kb(kit, uid))


# ═══════════════════════════ LUỒNG NHẬP ════════════════════════════
def ask_link(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, STEP_LINK, kit.t(uid, "music.ask_link"),
            ui.kb_cancel(kit.lang(uid), KEY))


def on_link(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    text = (msg.text or "").strip()
    if not text:
        kit.send(chat_id, kit.t(uid, "music.err.link"))
        return
    kit.clear_state(chat_id, uid)
    _download_and_send(kit, chat_id, uid, text)


def ask_search(kit, call, _payload=""):
    uid = call.from_user.id
    kit.ask(call, STEP_SEARCH, kit.t(uid, "music.ask_search"),
            ui.kb_cancel(kit.lang(uid), KEY))


def on_search(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    query = (msg.text or "").strip()
    if len(query) < 2:
        kit.send(chat_id, kit.t(uid, "music.ask_search"))
        return
    kit.send(chat_id, kit.t(uid, "music.searching", q=query))
    try:
        results = search(query, 5)
    except ToolError as exc:
        kit.clear_state(chat_id, uid)
        kit.send(chat_id, kit.t(uid, exc.key))
        return
    except Exception:
        log.exception("tìm nhạc lỗi q=%s", query)
        kit.clear_state(chat_id, uid)
        kit.send(chat_id, kit.t(uid, "music.err.search"))
        return
    if not results:
        kit.clear_state(chat_id, uid)
        kit.send(chat_id, kit.t(uid, "music.nores"), _menu_kb(kit, uid))
        return

    kit.set_state(msg, STEP_SEARCH, {"results": results})
    lines = [kit.t(uid, "music.results", q=query)]
    rows = []
    for i, r in enumerate(results):
        lines.append(f"{i + 1}. <b>{_esc(r['title'])}</b>\n"
                     f"    ⏱ {_fmt_dur(r['duration'])} · {_esc(r['uploader'])}")
        rows.append([ui.B(f"▶ {i + 1}. {r['title'][:34]}", f"tl|music|pick|{i}")])
    rows.append([ui.B(kit.t(uid, "music.btn.search_again"), "tl|music|search|")])
    kit.send(chat_id, "\n".join(lines), ui.M(rows))


def _esc(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def on_pick(kit, call, payload: str):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    st = kit.store.get_state(chat_id, uid)
    results = (st[1].get("results") if st else None) or []
    try:
        idx = int(payload)
        track = results[idx]
    except Exception:
        raise ToolError("music.err_pick")
    kit.clear_state(chat_id, uid)
    kit.toast(call, "🎵")
    _download_and_send(kit, chat_id, uid, track["url"])


# ═══════════════════════════ PLAYLIST ══════════════════════════════
def show_pl(kit, call, _payload=""):
    uid = call.from_user.id
    u = _user(uid)
    tracks = u.get("tracks") or []
    if not tracks:
        kit.edit(call, kit.t(uid, "music.pl.empty"), _menu_kb(kit, uid))
        return
    lines = [kit.t(uid, "music.pl.title", n=len(tracks))]
    for i, tr in enumerate(tracks[:15]):
        lines.append(f"{i + 1}. <b>{_esc(tr.get('title'))}</b> · {_fmt_dur(tr.get('duration'))}")
    rows = []
    row = []
    for i in range(min(len(tracks), 15)):
        row.append(ui.B(f"▶{i + 1}", f"tl|music|play|{i}"))
        if len(row) == 5:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([ui.B(kit.t(uid, "music.btn.del"), "tl|music|del|"),
                 ui.B(kit.t(uid, "music.btn.link"), "tl|music|link|")])
    rows.append([ui.B(kit.t(uid, "btn.back"), "tl|core|tool|music")])
    kit.edit(call, "\n".join(lines), ui.M(rows))


def play(kit, call, payload: str):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    u = _user(uid)
    tracks = u.get("tracks") or []
    try:
        idx = int(payload)
    except ValueError:
        return kit.toast(call)
    if idx < 0 or idx >= len(tracks):
        return kit.toast(call, kit.t(uid, "music.pl.end"))
    tr = tracks[idx]
    kit.toast(call, f"▶ {idx + 1}")
    ok = _download_and_send(kit, chat_id, uid, tr.get("url") or "")
    if ok and idx + 1 < len(tracks):
        kit.send(chat_id, kit.t(uid, "music.next_hint", n=idx + 2),
                 ui.M([[ui.B(kit.t(uid, "music.btn.next"), f"tl|music|play|{idx + 1}")]]))


def add_last(kit, call, _payload=""):
    uid = call.from_user.id
    u = _user(uid)
    last = u.get("last") or {}
    if not last.get("url"):
        return kit.toast(call, kit.t(uid, "music.nothing_play"), alert=True)
    tracks = u.setdefault("tracks", [])
    if any(t.get("url") == last.get("url") for t in tracks):
        return kit.toast(call, kit.t(uid, "music.pl.dupe"))
    if len(tracks) >= MAX_TRACKS:
        return kit.toast(call, kit.t(uid, "music.pl.full", n=MAX_TRACKS), alert=True)
    tracks.append({k: last.get(k) for k in ("title", "artist", "duration", "url", "id")})
    _save_user(uid, u)
    kit.toast(call, kit.t(uid, "music.pl.saved", n=len(tracks)))


def ask_del(kit, call, _payload=""):
    uid = call.from_user.id
    u = _user(uid)
    if not (u.get("tracks") or []):
        return kit.toast(call, kit.t(uid, "music.pl.empty"))
    kit.ask(call, STEP_DEL, kit.t(uid, "music.pl.del_ask"), ui.kb_cancel(kit.lang(uid), KEY))


def on_del(kit, msg, data):
    uid, chat_id = msg.from_user.id, msg.chat.id
    raw = (msg.text or "").strip()
    if not raw.isdigit():
        kit.send(chat_id, kit.t(uid, "music.pl.del_ask"))
        return
    idx = int(raw) - 1
    u = _user(uid)
    tracks = u.get("tracks") or []
    if idx < 0 or idx >= len(tracks):
        kit.send(chat_id, kit.t(uid, "music.pl.del_bad"))
        return
    removed = tracks.pop(idx)
    _save_user(uid, u)
    kit.clear_state(chat_id, uid)
    kit.send(chat_id, kit.t(uid, "music.pl.deleted", title=_esc(removed.get("title") or "")),
             _menu_kb(kit, uid))


# ═══════════════════════════ TẢI OFFLINE ═══════════════════════════
def send_file(kit, call, _payload=""):
    uid = call.from_user.id
    chat_id = call.message.chat.id if call.message else uid
    u = _user(uid)
    last = u.get("last") or {}
    if not last.get("url"):
        return kit.toast(call, kit.t(uid, "music.nothing_play"), alert=True)

    cache = last.get("cache")
    if not (cache and os.path.exists(cache)):
        kit.toast(call, kit.t(uid, "music.offline.fetching"))
        try:
            track = fetch(last["url"], u.get("quality") or "192", _cache_dir())
            _cache(kit, uid, track)
            cache = track.get("cache")
            kit.safe_remove(track["path"])
        except Exception:
            log.exception("tải offline lỗi")
            return kit.send(chat_id, kit.t(uid, "music.err.download"), _menu_kb(kit, uid))
    if not (cache and os.path.exists(cache)):
        return kit.send(chat_id, kit.t(uid, "music.err.download"), _menu_kb(kit, uid))

    # kit.send_file xoá file sau khi gửi → gửi bản copy để cache còn dùng lại
    tmp = kit.temp_path(os.path.splitext(cache)[1] or ".mp3")
    shutil.copyfile(cache, tmp)
    kit.send_file(chat_id, tmp,
                  caption=kit.t(uid, "music.offline.caption",
                                title=_esc(last.get("title") or "")),
                  as_photo=False)


def cycle_quality(kit, call, _payload=""):
    uid = call.from_user.id
    u = _user(uid)
    cur = u.get("quality") or "192"
    u["quality"] = QUALITIES[(QUALITIES.index(cur) + 1) % len(QUALITIES)] if cur in QUALITIES else "192"
    _save_user(uid, u)
    kit.toast(call, f"{u['quality']} kbps")
    kit.edit(call, _menu_text(kit, uid), _menu_kb(kit, uid))


def setup(kit):
    kit.add_cb(KEY, "menu", menu)
    kit.add_cb(KEY, "link", ask_link)
    kit.add_cb(KEY, "search", ask_search)
    kit.add_cb(KEY, "pick", on_pick)
    kit.add_cb(KEY, "pl", show_pl)
    kit.add_cb(KEY, "play", play)
    kit.add_cb(KEY, "addlast", add_last)
    kit.add_cb(KEY, "del", ask_del)
    kit.add_cb(KEY, "file", send_file)
    kit.add_cb(KEY, "quality", cycle_quality)
    kit.add_step(STEP_LINK, on_link)
    kit.add_step(STEP_SEARCH, on_search)
    kit.add_step(STEP_DEL, on_del)
