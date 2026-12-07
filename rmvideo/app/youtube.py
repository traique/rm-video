"""(Botkeep) Đăng YouTube Shorts (1.2.0): kênh bếp («cook») và kênh truyện bé («kids») là HAI kênh YouTube riêng, giống
hai Fanpage.

Kết nối (một lần mỗi kênh): OAuth 2.0 kiểu web. Một dự án Google Cloud (bật YouTube Data API v3, OAuth client «Web
application», địa chỉ chuyển hướng PUBLIC_URL + /youtube/callback) dùng chung cho cả hai kênh: YT_CLIENT_ID /
YT_CLIENT_SECRET. Nút «▶️ Kết nối YouTube» (mục 🤖 Tự động đăng / 🧸 Truyện bé) mở trang Google chọn tài khoản + kênh ->
/youtube/callback đổi mã lấy refresh token, lưu YT_REFRESH_TOKEN (bếp) / KIDS_YT_REFRESH_TOKEN (bé). Một tài khoản Google
quản lý được tới 100 kênh (kênh thương hiệu): Google hỏi chọn kênh lúc đăng nhập.

Đăng: autopost / kids_auto hẹn xong bài Fanpage thì gọi after_facebook(); run_forever (mỗi 2 phút) tải video lên bằng
giao thức resumable của YouTube Data API v3 (videos.insert: từ 1/6/2026 có hạn mức riêng 100 lần / ngày / dự án; từ
2/11/2026 dự án chưa qua kiểm duyệt không còn bị ép video riêng tư). Video dọc ≤ 3 phút YouTube tự xếp vào Shorts (1.6.2:
tiêu đề không gắn «#Shorts»). Giờ hẹn Facebook còn ở tương lai: tải lên riêng tư + publishAt (YouTube tự công khai đúng giờ);
sắp tới / đã qua thì công khai ngay. Khai «dành cho trẻ em» (selfDeclaredMadeForKids): kênh bếp không; kênh bé theo cài đặt
KIDS_YT_MADE_FOR_KIDS (1.6.2, mặc định không — khai dành cho trẻ em thì YouTube gần như không đề xuất video, kênh không có
lượt xem). Tiêu đề / mô tả: phần «▶ YouTube Shorts» của gói nội dung (prompt_engine.platform_post).

Lỗi tách khỏi Facebook: mạng / lỗi tạm thử lại sau 5, 10, 20, 40 phút (tối đa MAX_TRIES lần); hết hạn mức / giới hạn tải
lên của kênh: LATER giây sau; token bị thu hồi / thiếu quyền: dừng kênh đó, báo admin kết nối lại (kết nối lại là tự chạy
tiếp). Địa chỉ phiên tải lưu TRƯỚC khi gửi file: mạng rớt / bot dừng giữa chừng thì lượt sau hỏi phiên — YouTube đã
nhận đủ thì lấy id (không tải lại thành video trùng), còn dở thì tải tiếp. Trạng thái: youtube.json (YT_STATE)."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import secrets
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from collections.abc import Callable
from typing import Any

import aiohttp

import config

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
THUMB_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
# 1.9.0: + yt-analytics.readonly (yt_insights đọc % xem, đường giữ chân); kênh kết nối trước đó bấm «Kết nối YouTube» lại
SCOPES = ("https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly")
CALLBACK = "/youtube/callback"
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE_FILE = os.environ.get("YT_STATE") or os.path.join(_ROOT, "youtube.json")
VN = timezone(timedelta(hours=7))
# 26 = Howto & Style (nấu ăn), 1 = Film & Animation (truyện hoạt hình). mfk: khoá cài đặt «dành cho trẻ em» ("" = luôn không)
# lang: ngôn ngữ khai cho video (defaultLanguage / defaultAudioLanguage). 1.16.0: kênh thứ ba «cel» — hoạt hình vẽ bằng mã
# cho khán giả Mỹ (cel_auto.py): tiếng Anh, Film & Animation, KHÔNG BAO GIỜ khai «dành cho trẻ em» (mất bình luận + đề xuất).
CHANNELS: dict[str, dict[str, Any]] = {
    "cook": {"key": "YT_REFRESH_TOKEN", "vi": "kênh bếp", "category": "26", "mfk": "", "lang": "vi"},
    "kids": {"key": "KIDS_YT_REFRESH_TOKEN", "vi": "kênh truyện bé", "category": "1", "mfk": "KIDS_YT_MADE_FOR_KIDS",
             "lang": "vi"},
    "cel": {"key": "CEL_YT_REFRESH_TOKEN", "vi": "kênh hoạt hình", "category": "1", "mfk": "", "lang": "en"},
}
SHORT = {"cook": "kênh bếp", "kids": "kênh bé", "cel": "kênh hoạt hình"}     # tên ngắn trên nút «▶️ Kết nối YouTube …»
TITLE_MAX = 100                # YouTube: tiêu đề ≤ 100 ký tự, không có < >
DESC_MAX_BYTES = 4900          # YouTube: mô tả ≤ 5000 byte (tiếng Việt 2-3 byte / chữ có dấu)
MIN_LEAD = 15 * 60             # giờ hẹn gần hơn chừng này (tải lên mất vài phút): công khai ngay thay vì publishAt
MAX_TRIES = 5
LATER = 6 * 3600               # hết hạn mức / giới hạn tải lên của kênh: thử lại sau 6 giờ
CONNECT_TTL = 15 * 60          # phiên «Kết nối YouTube» (state OAuth) hết hạn sau 15 phút, dùng một lần
UPLOAD_TIMEOUT = 1800
SESSION_TTL = 6 * 86400        # địa chỉ phiên tải resumable của YouTube sống ~1 tuần: quá 6 ngày thì mở phiên mới
VIEWS_AFTER, VIEWS_RETRY, VIEWS_GIVEUP = 24 * 3600, 6 * 3600, 7 * 86400
KEEP_ITEMS = 300
# Ảnh bìa riêng cho Shorts (1.7.0, kênh bé): YouTube bỏ qua ảnh bìa đặt trước khi xử lý xong video (tài liệu thumbnails.set)
# -> chờ THUMB_WAIT sau khi tải lên, hỏi uploadStatus, «processed» mới đặt; chưa xong thì hỏi lại mỗi THUMB_RETRY, tối đa
# THUMB_TRIES lần. YouTube từ chối hẳn (403: kênh chưa xác minh số điện thoại / chưa được đặt ảnh bìa Shorts) thì thôi đặt
# cho kênh đó THUMB_OFF giây và báo admin một lần.
THUMB_WAIT, THUMB_RETRY, THUMB_TRIES, THUMB_OFF = 10 * 60, 15 * 60, 8, 7 * 86400
# 1.13.1: kênh bếp và kênh bé PHẢI là hai kênh YouTube khác nhau. Trước khi tải lên hỏi lại token đang trỏ kênh nào (1 đơn
# vị hạn mức, tối đa mỗi CHANNEL_CHECK giây một lần mỗi kênh); trùng kênh của bên kia thì không tải lên cả hai, báo admin
# (trước đây chỉ cảnh báo lúc kết nối rồi vẫn đăng: chọn nhầm kênh ở trang Google là video bếp lên kênh bé).
CHANNEL_CHECK = 6 * 3600
PENDING_MAX_AGE = 3 * 86400    # chờ quá 3 ngày (kênh dừng mà chưa kết nối lại): bỏ, để storage được dọn file
# 401 / authError KHÔNG nằm đây: access token hết hạn giữa lúc tải (PUT tới 30 phút) cũng trả 401 -> bỏ token trong bộ
# nhớ, thử lại như lỗi thường; refresh token bị thu hồi thì máy chủ OAuth trả invalid_grant -> dừng kênh.
FATAL = {"invalid_grant", "invalid_client", "unauthorized_client", "forbidden", "insufficientPermissions",
         "youtubeSignupRequired", "accessNotConfigured", "SERVICE_DISABLED"}
LATER_REASONS = {"quotaExceeded", "uploadLimitExceeded", "dailyLimitExceeded"}      # hạn mức ngày: 6 giờ sau
SOON_REASONS = {"rateLimitExceeded", "userRateLimitExceeded", "RESOURCE_EXHAUSTED"}  # theo phút: 10, 20, 40… phút
_LOCK = asyncio.Lock()
_ACCESS: dict[str, tuple[str, float, str]] = {}      # kênh -> (access token, hết hạn, dấu refresh token)
_PENDING: dict[str, tuple[str, float]] = {}          # state OAuth -> (kênh, hết hạn)


class YTError(RuntimeError):
    """fatal: phải kết nối lại / sửa cài đặt (thử lại vô ích); later: hết hạn mức ngày, thử lại sau LATER giây; soon:
    giới hạn theo phút, thử lại sớm (không tính là lần lỗi)."""

    def __init__(self, msg: str, reason: str = "", status: int = 0, fatal: bool = False, later: bool = False,
                 soon: bool = False):
        super().__init__(msg)
        self.reason, self.status, self.fatal, self.later, self.soon = reason, status, fatal, later, soon


# ---------------- cài đặt / trạng thái ----------------

def _fp(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:12] if s else ""


def client() -> tuple[str, str]:
    return (config.YT_CLIENT_ID or "").strip(), (config.YT_CLIENT_SECRET or "").strip()


def refresh_token(ch: str) -> str:
    return str(getattr(config, CHANNELS[ch]["key"], "") or "").strip()


def key_fp(ch: str) -> str:
    """Dấu của bộ khoá đang dùng cho kênh (refresh token + client): đổi bất kỳ khoá nào (kết nối lại, sửa secret) thì
    kênh đang dừng tự chạy lại."""
    cid, sec = client()
    rt = refresh_token(ch)
    return _fp(f"{rt}|{cid}|{sec}") if rt else ""


def made_for_kids(ch: str) -> bool:
    """Khai «dành cho trẻ em» khi tải lên (1.6.2): kênh bé theo KIDS_YT_MADE_FOR_KIDS (đọc lúc tải nên video đang chờ cũng
    theo cài đặt mới), kênh bếp luôn không. Trước 1.6.2 kênh bé luôn khai có -> YouTube không đề xuất, video không có view."""
    key = CHANNELS[ch]["mfk"]
    return bool(key) and str(getattr(config, key, "") or "").strip() == "1"


def missing(ch: str) -> str:
    """Lý do chưa đăng được lên YouTube cho kênh `ch` ("" = sẵn sàng)."""
    cid, sec = client()
    if not refresh_token(ch):
        return f"chưa kết nối YouTube cho {CHANNELS[ch]['vi']}"
    if not (cid and sec):
        return "thiếu YT_CLIENT_ID / YT_CLIENT_SECRET (Cài đặt → 🔑 Tài khoản & API)"
    return ""


def load_state(path: str | None = None) -> dict:
    """{"items": [video chờ / đã đăng], "paused": {kênh: {why, fp, at}}, "channels": {kênh: {id, title, at}}}."""
    path = path or STATE_FILE
    try:
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
        if not isinstance(st, dict):
            raise ValueError("không phải object JSON")
    except FileNotFoundError:
        st = {}
    except (OSError, ValueError) as e:
        try:
            os.replace(path, path + ".bad")
        except OSError:
            pass
        logging.error("youtube.json hỏng (%s), đã đổi tên thành .bad", e)
        st = {}
    for k in ("items",):
        st.setdefault(k, [])
    for k in ("paused", "channels", "thumb_off"):
        st.setdefault(k, {})
    return st


def save_state(st: dict, path: str | None = None) -> None:
    path = path or STATE_FILE
    st["items"] = st["items"][-KEEP_ITEMS:]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _patch(key: str, **fields: Any) -> dict:
    """Đọc lại file, sửa một mục theo khoá, ghi ngay (không await ở giữa: autopost / kids_auto thêm mục trong lúc đang tải
    lên thì không bị ghi đè mất)."""
    st = load_state()
    for it in st["items"]:
        if it.get("key") == key:
            it.update(fields)
    save_state(st)
    return st


# ---------------- chữ đăng ----------------

def _safe(s: str) -> str:
    return (s or "").replace("<", "‹").replace(">", "›")


def clean_title(t: str) -> str:
    """≤ TITLE_MAX ký tự, không < >, không «#Shorts» (1.6.2: bỏ khỏi tiêu đề, kể cả bài / video chờ làm từ bản cũ — video
    dọc ≤ 3 phút YouTube tự xếp vào Shorts); quá dài thì cắt ở ranh giới từ."""
    t = " ".join(re.sub(r"#shorts\b", " ", _safe(t), flags=re.I).split())
    if len(t) > TITLE_MAX:
        t = t[:TITLE_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "…"
    return t or "Video mới"


def clean_desc(d: str) -> str:
    b = _safe(d).strip().encode()
    return b[:DESC_MAX_BYTES].decode("utf-8", "ignore").rstrip() if len(b) > DESC_MAX_BYTES else b.decode()


def texts(post: str, title: str = "", desc: str = "") -> tuple[str, str]:
    """(tiêu đề, mô tả) cho YouTube: phần «▶ YouTube Shorts» của gói nội dung (dòng đầu là tiêu đề — bài làm trước 1.6.2
    còn đuôi «#Shorts», clean_title bỏ —, sau đó caption + công thức + hashtag + dòng ghi nguồn). Không có phần đó: dùng chữ
    đăng Fanpage (title, desc)."""
    post = (post or "").strip()
    sec = ""
    if "▶ YouTube Shorts:\n" in post:
        sec = post.split("▶ YouTube Shorts:\n", 1)[1].split("\n\n▶ ", 1)[0].strip()
    if sec:
        head, _, body = sec.partition("\n")
        return clean_title(head), clean_desc(body)
    t = title or (post.split("\n", 1)[0].replace("📌", "").strip() if post else "")
    return clean_title(t), clean_desc(desc or post)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scheduled(when: float | None, now: float) -> bool:
    return bool(when) and float(when or 0) >= now + MIN_LEAD


TAG_MAX, TAGS_MAX_CHARS = 30, 450    # YouTube: mỗi thẻ ≤ 30 ký tự (thẻ có dấu cách bị tính thêm dấu nháy), cả bộ ≤ 500 ký tự


def video_tags(ch: str, desc: str) -> list[str]:
    """Thẻ (snippet.tags, 1.5.0) cho tìm kiếm: hashtag trong mô tả (bỏ #) + từ khoá kênh (kênh bé: KIDS_KEYWORDS, tên kênh).
    Trước đây không gửi thẻ nên YouTube chỉ có tiêu đề / mô tả để hiểu video."""
    raw: list[str] = [t[1:] for t in re.findall(r"#[\w]+", desc or "") if len(t) > 2]
    if ch == "kids":                  # 1.6.1: cụm từ khoá có dấu (ba mẹ gõ tìm) trước hashtag không dấu — hết chỗ thì bỏ thẻ cuối
        kw = [k.strip() for k in str(getattr(config, "KIDS_KEYWORDS", "") or "").split(",") if k.strip()]
        raw = kw + raw + [str(getattr(config, "KIDS_CHANNEL_NAME", "") or "").strip()]
    elif ch == "cel":                 # 1.16.0: tên kênh hoạt hình + vài từ khoá người Mỹ hay tìm
        raw = raw + [str(getattr(config, "CEL_CHANNEL_NAME", "") or "").strip(), "animated story", "petty revenge story"]
    out: list[str] = []
    total = 0
    for t in raw:
        t = " ".join(t.replace("<", "").replace(">", "").split())[:TAG_MAX].strip()
        if not t or t.lower() in ("0", "off", "tắt") or t.lower() in {x.lower() for x in out}:
            continue
        cost = len(t) + (2 if " " in t else 0) + 1
        if total + cost > TAGS_MAX_CHARS:
            break
        out.append(t)
        total += cost
    return out


def _times(raw: str) -> list[str]:
    out = sorted({t.strip() for t in (raw or "").split(",") if re.fullmatch(r"\s*([01]\d|2[0-3]):[0-5]\d\s*", t)})
    return out


def slot_for(ch: str, when: float | None, now: float | None = None) -> float | None:
    """Giờ đăng YouTube cho bài Facebook hẹn lúc `when` (1.5.0): kênh bé có KIDS_YT_TIMES thì khung Facebook thứ k (theo
    KIDS_TIMES) đi với khung YouTube thứ k cùng ngày — hai nền tảng lệch giờ; bài ngoài khung (trễ khung Kaggle) lấy khung
    YouTube gần giờ Facebook nhất. KIDS_YT_TIMES trống / kênh bếp / đăng ngay: cùng giờ Facebook. Giờ YouTube đã qua (video
    xong trễ) thì đăng ngay (None)."""
    if not when or ch != "kids":
        return when
    yt = _times(str(getattr(config, "KIDS_YT_TIMES", "") or ""))
    fb = _times(str(getattr(config, "KIDS_TIMES", "") or ""))
    try:                                        # 1.9.0, KIDS_LEARN=2: giờ YouTube bot tự chọn theo số liệu kênh
        from rmvideo.app import yt_insights
        if yt_insights.mode() == "2":
            yt = yt_insights.auto_slots(max(1, len(fb)), float(when), configured=yt) or yt
    except Exception as e:
        logging.info("YouTube: chưa tự chọn được giờ đăng (%s), dùng giờ đã cài", str(e)[:120])
    if not yt:
        return when
    d = datetime.fromtimestamp(float(when), VN)
    hm = d.strftime("%H:%M")
    if hm in fb and fb.index(hm) < len(yt):
        pick = yt[fb.index(hm)]
    else:
        pick = min(yt, key=lambda t: abs(int(t[:2]) * 60 + int(t[3:]) - (d.hour * 60 + d.minute)))
    ts = datetime(d.year, d.month, d.day, int(pick[:2]), int(pick[3:]), tzinfo=VN).timestamp()
    now = time.time() if now is None else now
    return round(ts, 2) if ts >= now + MIN_LEAD else None


def video_body(ch: str, title: str, desc: str, when: float | None, now: float, tags: list | None = None) -> dict:
    """Thân videos.insert (snippet + status). Hẹn giờ: riêng tư + publishAt (YouTube chỉ nhận publishAt với video riêng
    tư); không thì công khai ngay. tags: thẻ tìm kiếm (video_tags), không có thì bỏ trường."""
    c = CHANNELS[ch]
    status: dict[str, Any] = {"privacyStatus": "public", "selfDeclaredMadeForKids": made_for_kids(ch), "embeddable": True}
    if scheduled(when, now):
        status.update(privacyStatus="private", publishAt=_iso(float(when or 0)))
    lang = str(c.get("lang") or "vi")
    snippet: dict[str, Any] = {"title": clean_title(title), "description": clean_desc(desc), "categoryId": c["category"],
                               "defaultLanguage": lang, "defaultAudioLanguage": lang}
    if tags:
        snippet["tags"] = [str(t) for t in tags][:60]
    return {"snippet": snippet, "status": status}


# ---------------- HTTP ----------------

def _error(status: int, d: Any) -> YTError:
    e = d.get("error") if isinstance(d, dict) else None
    if isinstance(e, str):                               # máy chủ OAuth: {"error": "invalid_grant", "error_description": …}
        reason, msg = e, str(d.get("error_description") or e)
    elif isinstance(e, dict):                            # YouTube API: {"error": {"code", "message", "errors": [{reason}]}}
        errs = e.get("errors") or [{}]
        reason = str((errs[0] or {}).get("reason") or e.get("status") or "")
        msg = str(e.get("message") or reason)
    else:
        reason, msg = "", f"HTTP {status}"
    later = reason in LATER_REASONS
    soon = not later and (reason in SOON_REASONS or status == 429)
    fatal = not (later or soon) and reason in FATAL
    return YTError(f"YouTube: {msg[:200]} ({reason or status})", reason, status, fatal, later, soon)


async def _json(resp: aiohttp.ClientResponse) -> dict:
    try:
        d = await resp.json(content_type=None)
    except Exception:
        d = {}
    if resp.status >= 400:
        raise _error(resp.status, d)
    return d if isinstance(d, dict) else {}


def _session() -> aiohttp.ClientSession:
    return aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300, sock_connect=30))


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def access_token(ch: str, session: aiohttp.ClientSession, margin: float = 60) -> str:
    """Access token (1 giờ) từ refresh token của kênh, giữ trong bộ nhớ tới khi còn dưới `margin` giây."""
    rt = refresh_token(ch)
    hit = _ACCESS.get(ch)
    if hit and hit[2] == key_fp(ch) and hit[1] > time.time() + margin:
        return hit[0]
    why = missing(ch)
    if why:
        raise YTError(why, fatal=True)
    cid, sec = client()
    async with session.post(TOKEN_URL, data={"client_id": cid, "client_secret": sec, "refresh_token": rt,
                                             "grant_type": "refresh_token"}) as r:
        d = await _json(r)
    tok = str(d.get("access_token") or "")
    if not tok:
        raise YTError("YouTube: máy chủ Google không trả access token")
    _ACCESS[ch] = (tok, time.time() + float(d.get("expires_in") or 3600), key_fp(ch))
    return tok


async def channel_info(token: str, session: aiohttp.ClientSession) -> tuple[str, str]:
    """(id, tên) kênh YouTube của token."""
    async with session.get(f"{API}/channels", params={"part": "snippet", "mine": "true"}, headers=_auth(token)) as r:
        d = await _json(r)
    items = d.get("items") or []
    if not items:
        raise YTError("Tài khoản Google này chưa có kênh YouTube: vào youtube.com tạo kênh trước rồi kết nối lại", fatal=True)
    return str(items[0].get("id") or ""), str((items[0].get("snippet") or {}).get("title") or "")


async def _session_state(s: aiohttp.ClientSession, loc: str, tok: str, size: int) -> tuple[str, Any]:
    """Hỏi phiên tải resumable đã nhận tới đâu (PUT rỗng, Content-Range: bytes */size): ("done", video) khi YouTube đã
    nhận đủ và tạo video; ("offset", số byte đã nhận) khi còn dở; ("gone", None) khi phiên hết hạn / không còn."""
    async with s.put(loc, data=b"", headers={**_auth(tok), "Content-Range": f"bytes */{size}"},
                     allow_redirects=False) as r:
        if r.status == 308:                          # còn dở: Range «bytes=0-N» là phần đã nhận (không có = chưa nhận gì)
            m = re.match(r"bytes=0-(\d+)$", r.headers.get("Range", ""))
            return "offset", int(m.group(1)) + 1 if m else 0
        if r.status in (404, 410):
            return "gone", None
        return "done", await _json(r)


async def upload(ch: str, path: str, title: str, desc: str, when: float | None,
                 session: aiohttp.ClientSession | None = None, now: float | None = None,
                 info: dict | None = None, resume_url: str = "",
                 on_session: Callable[[str], Any] | None = None, tags: list | None = None) -> str:
    """Tải video lên kênh `ch` (resumable: POST metadata -> địa chỉ phiên tải -> PUT file). Trả id video YouTube; info:
    nhận phần status YouTube trả về (privacyStatus, uploadStatus…) để soát. resume_url: phiên của lượt trước — hỏi YouTube
    đã nhận tới đâu: đã đủ (mạng rớt đúng lúc YouTube trả kết quả, bot dừng ngay sau khi tải xong) thì lấy luôn id, KHÔNG tải
    lại thành video trùng; còn dở thì tải tiếp từ chỗ dở. on_session(url): lưu phiên mới TRƯỚC khi gửi file."""
    now = time.time() if now is None else now
    size = os.path.getsize(path)
    own = session is None
    s = session or _session()
    try:
        tok = await access_token(ch, s, margin=UPLOAD_TIMEOUT)      # không để token hết hạn giữa lúc tải
        loc, offset, d = resume_url, 0, None
        if loc:
            state, val = await _session_state(s, loc, tok, size)
            if state == "done":
                d = val
            elif state == "offset":
                offset = int(val)
            else:
                loc = ""
        if d is None and not loc:
            async with s.post(UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"},
                              json=video_body(ch, title, desc, when, now, tags=tags),
                              headers={**_auth(tok), "X-Upload-Content-Type": "video/mp4",
                                       "X-Upload-Content-Length": str(size)}) as r:
                await _json(r)
                loc = r.headers.get("Location", "")
            if not loc:
                raise YTError("YouTube không trả địa chỉ tải lên")
            if on_session is not None:
                on_session(loc)
        if d is None:
            hdr = {**_auth(tok), "Content-Type": "video/mp4"}
            if offset:
                hdr["Content-Range"] = f"bytes {offset}-{size - 1}/{size}"
            with open(path, "rb") as f:
                f.seek(min(offset, size))
                async with s.put(loc, data=f, headers=hdr, allow_redirects=False,
                                 timeout=aiohttp.ClientTimeout(total=UPLOAD_TIMEOUT)) as r:
                    if r.status == 308:
                        raise YTError("YouTube chưa nhận đủ file (308), thử lại tải tiếp")
                    d = await _json(r)
        vid = str(d.get("id") or "")
        if not vid:
            raise YTError("YouTube không trả id video")
        if info is not None:
            info.update(d.get("status") or {})
        return vid
    finally:
        if own:
            await s.close()


async def set_thumbnail(ch: str, vid: str, path: str, session: aiohttp.ClientSession) -> None:
    """Ảnh bìa riêng (thumbnails.set, 1.6.0: video tổng hợp tuần). YouTube chỉ nhận khi kênh đã xác minh số điện thoại;
    lỗi gì cũng ném YTError để người gọi ghi chú — KHÔNG được coi là lỗi dừng kênh (video đã lên rồi)."""
    tok = await access_token(ch, session)
    with open(path, "rb") as f:
        data = f.read()
    async with session.post(THUMB_URL, params={"videoId": vid, "uploadType": "media"}, data=data,
                            headers={**_auth(tok), "Content-Type": "image/jpeg"}) as r:
        await _json(r)


async def processed(ch: str, vid: str, session: aiohttp.ClientSession) -> str:
    """status.uploadStatus của video («uploaded» = đang xử lý, «processed» = xong; «rejected» / «failed» / «deleted»)."""
    tok = await access_token(ch, session)
    async with session.get(f"{API}/videos", params={"part": "status", "id": vid}, headers=_auth(tok)) as r:
        d = await _json(r)
    items = d.get("items") or []
    return str(((items[0].get("status") or {}) if items else {}).get("uploadStatus") or ("deleted" if not items else ""))


async def long_uploads(ch: str, session: aiohttp.ClientSession) -> str:
    """status.longUploadsStatus của kênh (1.6.0): «allowed» = tải được video dài hơn 15 phút (kênh đã xác minh số điện
    thoại); khác đi thì YouTube từ chối video dài (rejectionReason «length»)."""
    tok = await access_token(ch, session)
    async with session.get(f"{API}/channels", params={"part": "status", "mine": "true"}, headers=_auth(tok)) as r:
        d = await _json(r)
    items = d.get("items") or []
    return str(((items[0].get("status") or {}) if items else {}).get("longUploadsStatus") or "")


async def views(ch: str, vid: str, session: aiohttp.ClientSession) -> int | None:
    tok = await access_token(ch, session)
    async with session.get(f"{API}/videos", params={"part": "statistics", "id": vid}, headers=_auth(tok)) as r:
        d = await _json(r)
    items = d.get("items") or []
    v = str(((items[0].get("statistics") or {}) if items else {}).get("viewCount") or "")
    return int(v) if v.isdigit() else None


# ---------------- kết nối ----------------

def redirect_uri() -> str:
    base = (config.PUBLIC_URL or "").strip().rstrip("/")
    if not (base.startswith("https://") or re.match(r"http://(localhost|127\.0\.0\.1)(:\d+)?$", base)):
        raise YTError("Cần đặt PUBLIC_URL (link web https của bot, Cài đặt → 🔑 Tài khoản & API) trước khi kết nối YouTube")
    return base + CALLBACK


def start(ch: str, now: float | None = None) -> str:
    """Link trang đồng ý của Google cho kênh `ch` (state ngẫu nhiên, dùng một lần trong CONNECT_TTL)."""
    if ch not in CHANNELS:
        raise YTError("kênh không hợp lệ")
    cid, sec = client()
    if not (cid and sec):
        raise YTError("Điền YT_CLIENT_ID và YT_CLIENT_SECRET (Cài đặt → 🔑 Tài khoản & API) trước khi kết nối YouTube")
    uri = redirect_uri()
    now = time.time() if now is None else now
    for k, (_c, exp) in list(_PENDING.items()):
        if exp < now:
            del _PENDING[k]
    while len(_PENDING) >= 20:
        _PENDING.pop(next(iter(_PENDING)))
    state = secrets.token_urlsafe(24)
    _PENDING[state] = (ch, now + CONNECT_TTL)
    q = {"client_id": cid, "redirect_uri": uri, "response_type": "code", "scope": " ".join(SCOPES),
         "access_type": "offline", "prompt": "select_account consent", "include_granted_scopes": "true", "state": state}
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def _others(ch: str) -> list[str]:
    return [c for c in CHANNELS if c != ch]


def _short(ch: str) -> str:
    return SHORT.get(ch, CHANNELS[ch]["vi"])


def same_channel(ch: str, st: dict | None = None) -> str:
    """Lý do không được tải lên kênh `ch` vì kết nối của nó và của một kênh khác (bếp / bé / hoạt hình, 1.16.0: xét từng
    cặp) đang trỏ CÙNG một kênh YouTube ("" = không trùng)."""
    st = st or load_state()
    a = st["channels"].get(ch) or {}
    # chỉ tin thông tin hỏi bằng token hiện tại (dán token khác tay thì lần tải sau hỏi lại)
    if not (refresh_token(ch) and a.get("id") and a.get("fp") == key_fp(ch)):
        return ""
    for o in _others(ch):
        b = st["channels"].get(o) or {}
        if not (refresh_token(o) and a["id"] == b.get("id") and b.get("fp") == key_fp(o)):
            continue
        return (f"{CHANNELS[ch]['vi']} và {CHANNELS[o]['vi']} đang cùng kết nối một kênh YouTube «{a.get('title') or a['id']}» "
                f"— bot không tải lên để video {_short(ch)} không lẫn sang {_short(o)} (và ngược lại). Bấm «▶️ Kết nối YouTube "
                f"{_short(ch)}» hoặc «▶️ Kết nối YouTube {_short(o)}» (bên bị chọn nhầm) và chọn đúng kênh ở trang Google")
    return ""


async def _verify_channel(ch: str, s: aiohttp.ClientSession, now: float) -> None:
    """Trước khi tải lên: hỏi lại token của kênh đang trỏ kênh YouTube nào (lưu vào youtube.json), trùng kênh của bên kia
    thì ném YTError(fatal, reason="sameChannel"). Hỏi lỗi (mạng, token cũ thiếu quyền đọc): dùng thông tin đã lưu."""
    for c in (ch, *_others(ch)):                    # bên kia đổi token mà chưa hỏi lại: hỏi luôn
        info = load_state()["channels"].get(c) or {}
        if c != ch and (not refresh_token(c) or info.get("fp") == key_fp(c)):
            continue
        if info.get("id") and info.get("fp") == key_fp(c) and now - float(info.get("checked") or 0) < CHANNEL_CHECK:
            continue
        try:
            yt_id, title = await channel_info(await access_token(c, s), s)
        except Exception as e:
            logging.info("YouTube: chưa hỏi được %s đang trỏ kênh nào (%s), dùng thông tin đã lưu", CHANNELS[c]["vi"],
                         str(e)[:120])
            continue
        st = load_state()
        st["channels"][c] = {**(st["channels"].get(c) or {}), "id": yt_id, "title": title, "fp": key_fp(c),
                             "checked": now}
        save_state(st)
    why = same_channel(ch)
    if why:
        raise YTError(why, reason="sameChannel", fatal=True)


async def finish(state: str, code: str, session: aiohttp.ClientSession | None = None,
                 now: float | None = None) -> tuple[str, str, str]:
    """Google chuyển về /youtube/callback: đổi mã lấy refresh token, lưu vào cài đặt. Trả (kênh, tên kênh YouTube,
    cảnh báo). Không cần cookie phiên (cookie SameSite=Strict không đi kèm lượt chuyển hướng từ Google): state ngẫu nhiên
    do người đã đăng nhập tạo, dùng một lần."""
    now = time.time() if now is None else now
    hit = _PENDING.pop(state or "", None)
    if not hit or hit[1] < now:
        raise YTError("Phiên kết nối đã hết hạn hoặc không hợp lệ: bấm lại «▶️ Kết nối YouTube» trên web")
    ch = hit[0]
    if not code:
        raise YTError("Google không trả mã xác nhận")
    cid, sec = client()
    own = session is None
    s = session or _session()
    try:
        async with s.post(TOKEN_URL, data={"code": code, "client_id": cid, "client_secret": sec,
                                           "redirect_uri": redirect_uri(), "grant_type": "authorization_code"}) as r:
            d = await _json(r)
        rt, at = str(d.get("refresh_token") or ""), str(d.get("access_token") or "")
        granted = set(str(d.get("scope") or "").split())
        if granted and SCOPES[0] not in granted:
            raise YTError("Chưa cấp quyền tải video lên YouTube: kết nối lại và tick ô quyền «quản lý video YouTube»")
        if not rt:
            raise YTError("Google không trả refresh token: vào myaccount.google.com/permissions gỡ quyền của ứng dụng rồi "
                          "kết nối lại")
        yt_id, title = await channel_info(at, s)
    finally:
        if own:
            await s.close()
    config.save_settings({CHANNELS[ch]["key"]: rt})
    _ACCESS[ch] = (at, now + float(d.get("expires_in") or 3600), key_fp(ch))
    st = load_state()
    st["channels"][ch] = {"id": yt_id, "title": title, "at": now, "fp": key_fp(ch), "checked": now}
    st["paused"].pop(ch, None)
    save_state(st)
    warn = ""
    same = same_channel(ch, st)
    if same:
        o = next((c for c in _others(ch) if CHANNELS[c]["vi"] in same), _others(ch)[0])
        warn = (f"⚠️ Kênh «{title}» đang dùng cho cả {CHANNELS[o]['vi']}: bot KHÔNG tải video lên cả hai kênh tới khi "
                f"mỗi bên là một kênh YouTube riêng. Bấm lại «▶️ Kết nối YouTube» ở bên bị chọn nhầm và chọn đúng kênh.")
    logging.info("YouTube: đã kết nối %s với kênh «%s» (%s)", CHANNELS[ch]["vi"], title, yt_id)
    return ch, title, warn


async def check(ch: str, session: aiohttp.ClientSession | None = None) -> str:
    """Tên kênh YouTube nếu kết nối dùng được; không thì ném YTError."""
    why = missing(ch)
    if why:
        raise YTError(why)
    own = session is None
    s = session or _session()
    try:
        tok = await access_token(ch, s)
        yt_id, title = await channel_info(tok, s)
    finally:
        if own:
            await s.close()
    st = load_state()
    st["channels"][ch] = {**(st["channels"].get(ch) or {}), "id": yt_id, "title": title, "fp": key_fp(ch),
                          "checked": time.time()}
    st["paused"].pop(ch, None)                      # «Thử YouTube» được: chạy tiếp (vd vừa bật API trên Google Cloud)
    save_state(st)
    why = same_channel(ch, st)
    if why:
        raise YTError(why)
    return title


async def disconnect(ch: str, session: aiohttp.ClientSession | None = None) -> None:
    """Xoá refresh token của kênh (và thu hồi phía Google, lỗi thì thôi). Video đang chờ giữ lại tới khi kết nối lại."""
    key = CHANNELS[ch]["key"]
    if str(getattr(config, "_ENV", {}).get(key) or "").strip():
        raise YTError(f"{key} đang đặt bằng biến môi trường trên Botkeep: xoá biến đó trên Botkeep rồi khởi động lại bot "
                      "(nút Ngắt chỉ gỡ được token lưu từ web)")
    rt = refresh_token(ch)
    config.save_settings({key: "-"})
    _ACCESS.pop(ch, None)
    st = load_state()
    st["channels"].pop(ch, None)
    st["paused"].pop(ch, None)
    save_state(st)
    if not rt:
        return
    own = session is None
    s = session or _session()
    try:
        async with s.post(REVOKE_URL, data={"token": rt}, timeout=aiohttp.ClientTimeout(total=20)) as r:
            await r.read()
    except Exception as e:
        logging.info("YouTube: thu hồi token lỗi (%s), bỏ qua", str(e)[:80])
    finally:
        if own:
            await s.close()


# ---------------- hàng chờ ----------------

def enqueue(ch: str, job: int, path: str, title: str, desc: str, when: float | None, now: float | None = None,
            tags: list | None = None, key: str = "", label: str = "", thumb: str = "", long: bool = False) -> bool:
    """Thêm video vào hàng chờ tải lên kênh `ch` (một lần mỗi job). False: kênh chưa kết nối hoặc đã có.
    1.6.0 (video tổng hợp tuần): key riêng (không theo job), label cho tin báo («tuyển tập 3» thay «video #0»), thumb =
    ảnh bìa riêng đặt sau khi tải lên, long = video dài (link youtu.be, không phải Shorts)."""
    if ch not in CHANNELS or missing(ch):
        return False
    st = load_state()
    key = key or f"{ch}:{job}"
    if any(it.get("key") == key for it in st["items"]):
        return False
    it: dict[str, Any] = {"key": key, "ch": ch, "job": job, "path": path, "title": clean_title(title),
                          "desc": clean_desc(desc), "when": when, "status": "pending", "tries": 0, "next_try": 0,
                          "created": time.time() if now is None else now, "tags": list(tags or [])}
    it.update({k: v for k, v in (("label", label), ("thumb", thumb), ("long", long)) if v})
    st["items"].append(it)
    save_state(st)
    return True


def _name(it: dict) -> str:
    """Tên mục trong tin báo / trạng thái: «video #12», hay nhãn riêng (video tổng hợp tuần)."""
    return str(it.get("label") or f"video #{it.get('job')}")


def cover_for(job: Any, path: str) -> str:
    """Ảnh bìa của đúng video `path` trong job.parts (nhãn «Ảnh bìa» cho «Video», «Ảnh bìa <nhãn>» cho phần khác),
    không có thì ảnh bìa đầu tiên; "" nếu job không có ảnh bìa."""
    parts = [p for p in getattr(job, "parts", None) or [] if os.path.isfile(str(p.get("path") or ""))]
    lab = next((str(p.get("label") or "") for p in parts if p.get("path") == path), "")
    want = ("Ảnh bìa" if lab in ("", "Video") else f"Ảnh bìa {lab}")
    covers = [p for p in parts if str(p.get("label", "")).startswith("Ảnh bìa")]
    hit = next((p for p in covers if p.get("label") == want), covers[0] if covers else None)
    return str(hit["path"]) if hit else ""


def after_facebook(ch: str, job: Any, path: str, title: str, desc: str, when: float | None) -> bool:
    """Gọi sau khi Fanpage đã nhận bài: xếp video lên YouTube theo giờ của kênh (slot_for: kênh bé có khung YouTube riêng,
    không thì cùng giờ hẹn Facebook) kèm thẻ tìm kiếm. Lỗi gì cũng không làm hỏng bài Facebook."""
    try:
        t, d = texts(str(getattr(job, "post", "") or ""), title, desc)
        at = slot_for(ch, when)
        # ảnh bìa riêng đặt sau khi YouTube xử lý xong: kênh bé (1.7.0, ảnh sạch không phụ đề); kênh bếp (1.13.1): ảnh bìa
        # của đúng bản đăng («Ảnh bìa Bản ngắn» cho bản ngắn), như ảnh bìa bài Fanpage
        thumb = cover_for(job, path)
        ok = enqueue(ch, int(job.id), path, t, d, at, tags=video_tags(ch, d), thumb=thumb)
        if ok:
            logging.info("YouTube: xếp video #%s lên %s%s", job.id, CHANNELS[ch]["vi"],
                         f" lúc {_at(at)}" if at else (" (đăng ngay)" if when else ""))
        return ok
    except Exception as e:
        logging.warning("YouTube: không xếp được video #%s (%s)", getattr(job, "id", "?"), str(e)[:150])
        return False


def _at(ts: float) -> str:
    return datetime.fromtimestamp(ts, VN).strftime("%H:%M %d/%m")


async def tick(now: float | None = None, session: aiohttp.ClientSession | None = None) -> str:
    if _LOCK.locked():
        return ""
    async with _LOCK:
        return await _tick(time.time() if now is None else now, session)


async def _tick(now: float, session: aiohttp.ClientSession | None) -> str:
    st = load_state()
    for it in [i for i in st["items"] if i.get("status") == "uploading"]:
        # có _LOCK nên không lượt nào đang tải: «uploading» còn lại là bot bị dừng giữa chừng. Video YouTube chỉ được tạo
        # khi phiên tải nhận đủ file, và phiên được lưu TRƯỚC khi gửi file -> lượt sau hỏi phiên: đã đủ thì lấy id, dở
        # thì tải tiếp; chưa có phiên thì chưa gửi byte nào, tải lại từ đầu không trùng.
        _patch(it["key"], status="pending", why="bot dừng giữa lúc tải lên, tải tiếp", next_try=0)
    st = load_state()

    def keep(ch: str, p: dict) -> bool:
        # khoá đã đổi (kết nối lại / dán tay / sửa secret): chạy tiếp; dừng vì trùng kênh: bên kia đã sửa thì chạy tiếp
        return ch in CHANNELS and p.get("fp") == key_fp(ch) and not (p.get("same") and not same_channel(ch, st))
    if any(not keep(ch, p) for ch, p in st["paused"].items()):
        st["paused"] = {ch: p for ch, p in st["paused"].items() if keep(ch, p)}
        save_state(st)
    old = [i for i in st["items"] if i.get("status") == "pending" and float(i.get("created") or now) < now - PENDING_MAX_AGE]
    for i in old:
        _patch(i["key"], status="failed", why=f"chờ quá {PENDING_MAX_AGE // 86400} ngày chưa tải lên được, bỏ")
    if old:
        st = load_state()
    it = next((i for i in st["items"] if i.get("status") == "pending" and float(i.get("next_try") or 0) <= now
               and i.get("ch") in CHANNELS and i["ch"] not in st["paused"] and not missing(i["ch"])), None)
    due = [i for i in st["items"] if i.get("status") == "done" and i.get("yt_id") and i.get("views") is None
           and i.get("ch") in CHANNELS and i["ch"] not in st["paused"] and not missing(i["ch"])
           and float(i.get("publish") or 0) + VIEWS_AFTER <= now < float(i.get("publish") or 0) + VIEWS_GIVEUP
           and float(i.get("views_next") or 0) <= now]
    off = {ch for ch, o in st["thumb_off"].items() if float((o or {}).get("until") or 0) > now}
    thumbs = [i for i in st["items"] if i.get("status") == "done" and i.get("yt_id") and i.get("thumb_wait")
              and float(i.get("thumb_at") or 0) <= now and i.get("ch") in CHANNELS and i["ch"] not in st["paused"]
              and i["ch"] not in off and not missing(i["ch"])]
    if it is None and not due and not thumbs:
        return ""
    own = session is None
    s = session or _session()
    try:
        msg = await _upload_one(it, now, s) if it else ""
        if due:
            await _update_views(due[0], now, s)
        if thumbs:
            tm = await _thumb_one(thumbs[0], now, s)
            msg = "; ".join(x for x in (msg, tm) if x)
        return msg
    finally:
        if own:
            await s.close()


async def _upload_one(it: dict, now: float, s: aiohttp.ClientSession) -> str:
    from state import notify_admin
    ch, key, vi = it["ch"], it["key"], CHANNELS[it["ch"]]["vi"]
    name = _name(it)
    if not os.path.isfile(str(it.get("path") or "")):
        _patch(key, status="failed", why="file video không còn trên máy")
        await notify_admin(f"⚠️ YouTube ({vi}): {name} không còn file trên máy, bỏ qua.")
        return f"{vi}: {name} không còn file"
    _patch(key, status="uploading", started=now)
    fp = key_fp(ch)                                 # trước khi await: kết nối lại giữa lúc tải không bị dừng nhầm
    info: dict = {}
    try:
        await _verify_channel(ch, s, now)
        fresh = float(it.get("session_at") or 0) > now - SESSION_TTL
        vid = await upload(ch, it["path"], it["title"], it.get("desc") or "", it.get("when"), s, now, info,
                           resume_url=str(it.get("session_url") or "") if fresh else "",
                           on_session=lambda url: _patch(key, session_url=url, session_at=now),
                           tags=list(it.get("tags") or []))
    except Exception as e:
        t = max(now, time.time())                   # lùi giờ thử lại tính từ lúc lỗi (một lượt tải có thể mất 30 phút)
        why = (str(e) or type(e).__name__)[:200]
        err = e if isinstance(e, YTError) else None
        if err is not None and err.status == 401:
            _ACCESS.pop(ch, None)                   # access token hết hạn / bị thu hồi: lượt sau xin token mới
        if err is not None and err.fatal:
            _patch(key, status="pending", why=why)
            st = load_state()
            same = err.reason == "sameChannel"
            st["paused"][ch] = {"why": why, "fp": fp, "at": t, **({"same": True} if same else {})}
            save_state(st)
            if same:
                await notify_admin(f"⛔ YouTube ({vi}) chưa tải lên: {why}. ({name} vẫn giữ, tự đăng khi sửa xong.)")
            else:
                await notify_admin(f"⛔ YouTube ({vi}) đã dừng: {why}. Bấm «▶️ Kết nối YouTube» trên web để kết nối lại, "
                                   f"hoặc sửa xong cài đặt thì bấm «Thử YouTube» ({name} vẫn giữ để đăng).")
            return f"{vi}: dừng ({why})"
        if err is not None and err.later:
            _patch(key, status="pending", why=why, next_try=t + LATER)
            return f"{vi}: {name} hết hạn mức, thử lại lúc {_at(t + LATER)}"
        if err is not None and err.soon:
            n = int(it.get("soon") or 0) + 1
            nxt = t + min(LATER, 600 * 2 ** (n - 1))
            _patch(key, status="pending", why=why, soon=n, next_try=nxt)
            return f"{vi}: {name} bị giới hạn tốc độ, thử lại lúc {_at(nxt)}"
        tries = int(it.get("tries") or 0) + 1
        if tries >= MAX_TRIES:
            _patch(key, status="failed", why=why, tries=tries)
            await notify_admin(f"⚠️ YouTube ({vi}): tải {name} lỗi {tries} lần, bỏ qua: {why}")
            return f"{vi}: {name} bỏ sau {tries} lần lỗi"
        nxt = t + min(3600, 300 * 2 ** (tries - 1))
        _patch(key, status="pending", why=why, tries=tries, next_try=nxt)
        return f"{vi}: {name} lỗi ({why}), thử lại lúc {_at(nxt)}"
    sched = scheduled(it.get("when"), now)
    publish = float(it["when"]) if sched else max(now, time.time())
    _patch(key, status="done", yt_id=vid, at=now, publish=publish, why="", desc="", yt_status=info, session_url="")
    want = "private" if sched else "public"
    warn = ""
    if info.get("uploadStatus") in ("rejected", "failed"):
        warn = (f"\n⚠️ YouTube báo video {info.get('uploadStatus')} "
                f"({info.get('rejectionReason') or info.get('failureReason') or '?'}): mở YouTube Studio kiểm tra.")
    elif info.get("privacyStatus") and info["privacyStatus"] != want:
        warn = (f"\n⚠️ YouTube để video ở chế độ «{info['privacyStatus']}» (bot yêu cầu «{want}»): mở YouTube Studio "
                "kiểm tra (dự án Google Cloud có thể đang bị giới hạn).")
    thumb = str(it.get("thumb") or "")
    if thumb and os.path.isfile(thumb) and not it.get("long"):
        # Shorts (1.7.0): đặt ảnh bìa sau khi YouTube xử lý xong video (_thumb_one), đặt ngay thì YouTube bỏ qua
        _patch(key, thumb_wait=True, thumb_at=max(now, time.time()) + THUMB_WAIT, thumb_tries=0)
    elif thumb and os.path.isfile(thumb):            # ảnh bìa riêng (video tổng hợp tuần): lỗi không làm hỏng video đã lên
        try:
            await set_thumbnail(ch, vid, thumb, s)
        except Exception as e:
            why = (str(e) or type(e).__name__)[:160]
            logging.info("YouTube: chưa đặt được ảnh bìa riêng cho %s (%s)", vid, why)
            warn += (f"\nℹ️ Chưa đặt được ảnh bìa riêng ({why}): YouTube chỉ nhận ảnh bìa riêng khi kênh đã xác minh số "
                     "điện thoại (youtube.com/verify); tạm dùng khung YouTube tự chọn.")
    at = _at(publish)
    link = f"https://youtu.be/{vid}" if it.get("long") else f"https://youtube.com/shorts/{vid}"
    await notify_admin(f"▶️ Đã {'hẹn đăng' if sched else 'đăng'} {name} lên YouTube ({vi}) lúc {at}: "
                       f"{it['title'][:80]}\n{link}{warn}")
    return f"{vi}: {'hẹn' if sched else 'đăng'} {vid} lúc {at}" + (" (cần kiểm tra)" if "⚠️" in warn else "")


async def _thumb_one(it: dict, now: float, s: aiohttp.ClientSession) -> str:
    """Đặt ảnh bìa riêng cho một Short đã tải lên (1.7.0): YouTube xử lý xong mới đặt; lỗi gì cũng không đụng tới video.
    403 (kênh chưa được đặt ảnh bìa: chưa xác minh số điện thoại / chưa có quyền ảnh bìa Shorts) -> thôi đặt cho kênh đó
    THUMB_OFF giây, báo admin một lần cách chọn khung đầu (sạch, không phụ đề) làm ảnh bìa trong ứng dụng YouTube."""
    from state import notify_admin
    key, ch, vid = it["key"], it["ch"], str(it["yt_id"])
    vi, name = CHANNELS[ch]["vi"], _name(it)
    path = str(it.get("thumb") or "")
    tries = int(it.get("thumb_tries") or 0) + 1
    if not os.path.isfile(path):
        _patch(key, thumb_wait=False, thumb_why="file ảnh bìa không còn trên máy")
        return ""
    try:
        up = await processed(ch, vid, s)
        if up in ("rejected", "failed", "deleted"):
            _patch(key, thumb_wait=False, thumb_why=f"video {up}")
            return ""
        if up != "processed":
            if tries >= THUMB_TRIES:
                _patch(key, thumb_wait=False, thumb_why=f"YouTube xử lý video quá lâu ({up or '?'})")
            else:
                _patch(key, thumb_tries=tries, thumb_at=now + THUMB_RETRY)
            return ""
        await set_thumbnail(ch, vid, path, s)
    except Exception as e:
        why = (str(e) or type(e).__name__)[:200]
        err = e if isinstance(e, YTError) else None
        if err is not None and err.status == 401:
            _ACCESS.pop(ch, None)
        if err is not None and err.status in (400, 403):
            _patch(key, thumb_wait=False, thumb_why=why)
            st = load_state()
            st["thumb_off"][ch] = {"why": why, "at": now, "until": now + THUMB_OFF}
            save_state(st)
            await notify_admin(f"ℹ️ YouTube ({vi}): chưa đặt được ảnh bìa riêng cho Short ({why}). YouTube chỉ nhận ảnh bìa "
                               "Shorts khi kênh đã xác minh số điện thoại (youtube.com/verify) và kênh được dùng ảnh bìa "
                               "Shorts. Bot thôi thử 7 ngày. Trong lúc đó: ứng dụng YouTube → mở Short → Chỉnh sửa → Hình "
                               "thu nhỏ → chọn khung ĐẦU (khung đầu không phụ đề, có chữ móc to).")
            return f"{vi}: không đặt được ảnh bìa ({why})"
        if tries >= THUMB_TRIES:
            _patch(key, thumb_wait=False, thumb_why=why)
        else:
            _patch(key, thumb_tries=tries, thumb_at=now + THUMB_RETRY, thumb_why=why)
        return ""
    _patch(key, thumb_wait=False, thumb_done=True, thumb_why="")
    return f"{vi}: đã đặt ảnh bìa riêng cho {name}"


async def _update_views(it: dict, now: float, s: aiohttp.ClientSession) -> None:
    try:
        v = await views(it["ch"], it["yt_id"], s)
    except Exception as e:
        if isinstance(e, YTError) and e.status == 401:
            _ACCESS.pop(it["ch"], None)
        logging.info("YouTube: đọc lượt xem %s lỗi (%s)", it.get("yt_id"), str(e)[:100])
        v = None
    _patch(it["key"], **({"views": v} if v is not None else {"views_next": now + VIEWS_RETRY}))


# ---------------- hiển thị / vòng chạy ----------------

def status_lines(ch: str, now: float | None = None) -> list[str]:
    now = time.time() if now is None else now
    why = missing(ch)
    if why:
        return [f"▶️ YouTube: {why} (nút «▶️ Kết nối YouTube»)"]
    st = load_state()
    info = st["channels"].get(ch) or {}
    items = [i for i in st["items"] if i.get("ch") == ch]
    done = [i for i in items if i.get("status") == "done"]
    wait = [i for i in items if i.get("status") in ("pending", "uploading")]
    bad = [i for i in items if i.get("status") in ("failed", "unknown")]
    head = f"▶️ YouTube: kênh «{info.get('title') or '?'}» | đã đăng {len(done)}, chờ {len(wait)}" + \
           (f", lỗi {len(bad)}" if bad else "")
    p = st["paused"].get(ch)
    same = same_channel(ch, st)
    if same:
        head += f" | ⛔ {same}"
    elif p:
        head += f" | DỪNG: {p.get('why', '')} — bấm «▶️ Kết nối YouTube» lại"
    lines = [head]
    fut = [i for i in done if float(i.get("publish") or 0) > now]
    if fut:
        lines.append("YouTube đã hẹn: " + ", ".join(_at(float(i["publish"])) for i in fut[-6:]))
    seen = [i for i in done if i.get("views") is not None][-5:]
    if seen:
        lines.append("Lượt xem YouTube sau 24h: " + ", ".join(f"{i.get('label') or '#' + str(i['job'])} {i['views']}"
                                                           for i in seen))
    if wait and wait[0].get("why"):
        lines.append(f"YouTube lỗi gần nhất ({_name(wait[0])}): {wait[0]['why']}")
    return lines


async def run_forever(every: float = 120) -> None:
    await asyncio.sleep(100)
    while True:
        try:
            msg = await tick()
            if msg:
                logging.info("YouTube: %s", msg)
        except Exception as e:
            logging.warning("YouTube lỗi: %s", str(e)[:200])
        await asyncio.sleep(every)


def pending_paths() -> set[str]:
    """File video còn chờ (storage không dọn các file này)."""
    now = time.time()
    return {str(i["path"]) for i in load_state()["items"] if i.get("status") in ("pending", "uploading") and i.get("path")
            and float(i.get("created") or now) >= now - PENDING_MAX_AGE}
