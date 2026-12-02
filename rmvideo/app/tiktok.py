"""(Botkeep) Đăng TikTok qua Content Posting API (1.10.0): kênh bếp («cook») và kênh truyện bé («kids») là HAI tài khoản
TikTok riêng, giống hai Fanpage / hai kênh YouTube.

Vì sao mặc định là «gửi nháp» (tài liệu TikTok for Developers cập nhật 25-30/11/2026):
- Đăng thẳng (Direct Post, quyền video.publish): ứng dụng CHƯA qua kiểm duyệt chỉ đăng được video «chỉ mình tôi» lên tài
  khoản đang để riêng tư (lỗi unaudited_client_can_only_post_to_private_accounts); hướng dẫn kiểm duyệt ghi rõ không nhận
  «công cụ đăng lên tài khoản do bạn / nhóm bạn quản lý» và ứng dụng «dùng riêng» -> bot này gần như chắc chắn không qua.
- Gửi nháp (Upload, quyền video.upload): không bị giới hạn đó (chỉ tối đa 5 bản nháp chờ trong 24 giờ mỗi tài khoản). Video
  vào hộp thư TikTok, chủ kênh chạm thông báo -> dán chữ đăng (bot gửi qua Telegram / Zoom) -> Đăng. Chạy được ở Sandbox
  (không phải nộp kiểm duyệt; tài khoản TikTok của kênh thêm vào «Target users»).
TIKTOK_POST: «draft» (mặc định) | «direct»: thử đăng thẳng công khai, TikTok chặn (ứng dụng chưa kiểm duyệt / tài khoản riêng
tư / chưa cấp quyền đăng) thì video đó tự chuyển sang gửi nháp, bot nhớ DIRECT_OFF giây rồi mới thử đăng thẳng lại | «off»:
không dùng API (gói đăng TikTok qua Telegram như cũ). Chưa kết nối / kết nối đang dừng: gói đăng TikTok (tiktok_kit) lo.

Kết nối: OAuth web (Login Kit). Nút «🎵 Kết nối TikTok» -> trang TikTok -> PUBLIC_URL + /tiktok/callback đổi mã lấy refresh
token, lưu TIKTOK_REFRESH_TOKEN (bếp) / KIDS_TIKTOK_REFRESH_TOKEN (bé). TikTok XOAY VÒNG refresh token: mỗi lần làm mới trả
token mới, phải lưu đè ngay (giữ token cũ là lần sau hỏng) -> làm mới có khoá, lưu cài đặt trước khi dùng access token. Thời
hạn đọc từ expires_in / refresh_expires_in (tài liệu ghi 2 giờ / 180 ngày, ví dụ ghi 24 giờ / 365 ngày): gần hết hạn thì
trạng thái nhắc kết nối lại.

Tải: FILE_UPLOAD (không cần xác minh tên miền cho link video). init -> PUT từng khúc (Content-Range): file ≤ CHUNK gửi một khúc,
lớn hơn thì khúc CHUNK, khúc cuối gộp phần dư (TikTok: khúc 5-64 MB, khúc cuối ≤ 128 MB, file < 5 MB một khúc, tối đa 1000
khúc). publish_id lưu TRƯỚC khi gửi byte: bot dừng giữa chừng thì lượt sau hỏi trạng thái, TikTok đã nhận đủ thì không gửi
lại (không thành hai bản nháp / hai bài). Xong thì hỏi trạng thái tới khi vào hộp thư (SEND_TO_USER_INBOX) / đã đăng
(PUBLISH_COMPLETE) / lỗi (FAILED); bản nháp còn được hỏi thêm INBOX_WATCH giây để biết bạn đã bấm Đăng chưa.

Giờ: TikTok API không có hẹn giờ. Gửi nháp trước giờ vàng LEAD giây (kịp mở TikTok đăng đúng giờ); đăng thẳng đúng giờ vàng.
Giờ vàng = giờ hẹn Fanpage (như gói đăng TikTok). Lỗi tách khỏi Facebook / YouTube. Trạng thái: tiktok.json (TIKTOK_API_STATE)."""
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
from typing import Any

import aiohttp

import config

AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
REVOKE_URL = "https://open.tiktokapis.com/v2/oauth/revoke/"
API = "https://open.tiktokapis.com/v2"
CALLBACK = "/tiktok/callback"
SCOPES = ("user.info.basic", "video.upload")        # gửi nháp vào hộp thư TikTok
PUBLISH = "video.publish"                            # đăng thẳng: chỉ xin khi TIKTOK_POST=direct
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE_FILE = os.environ.get("TIKTOK_API_STATE") or os.path.join(_ROOT, "tiktok.json")
VN = timezone(timedelta(hours=7))
# aigc: gắn nhãn «Nội dung do AI tạo» khi đăng thẳng (truyện bé: ảnh FLUX + giọng AI; TikTok bắt khai nội dung AI)
CHANNELS: dict[str, dict[str, Any]] = {
    "cook": {"key": "TIKTOK_REFRESH_TOKEN", "vi": "kênh bếp", "aigc": False},
    "kids": {"key": "KIDS_TIKTOK_REFRESH_TOKEN", "vi": "kênh truyện bé", "aigc": True},
}
CAPTION_MAX = 2200            # TikTok: chữ đăng ≤ 2200 ký tự UTF-16
CHUNK = 10 << 20              # 10 MiB: khúc cuối < 20 MiB, RAM ít
LEAD = 10 * 60                # gửi nháp trước giờ vàng 10 phút
MAX_TRIES = 5
NET_MAX_WAIT = 15 * 60        # lỗi mạng phía máy chủ bot (DNS, không nối được): thử lại sau 1, 2, 4, 8, 15, 15… phút
NET_WARN = 4                  # lỗi mạng liên tiếp lần thứ 4 (~15 phút): báo một lần
LATER = 6 * 3600              # hết hạn mức ngày (quá nhiều bài / nháp chờ): thử lại sau 6 giờ
CONNECT_TTL = 15 * 60
CHECK_EVERY = 60              # tải xong: hỏi trạng thái mỗi phút
CHECK_GIVEUP = 3 * 3600
INBOX_EVERY = 30 * 60         # nháp đã vào hộp thư: hỏi xem bạn đã bấm Đăng chưa
INBOX_WATCH = 2 * 86400
DIRECT_OFF = 7 * 86400        # TikTok chặn đăng thẳng: gửi nháp 7 ngày rồi mới thử lại
PENDING_MAX_AGE = 3 * 86400
RENEW_WARN = 14 * 86400       # refresh token còn dưới 14 ngày: nhắc kết nối lại
KEEP_ITEMS = 300
FATAL = {"invalid_grant", "invalid_client", "unauthorized_client", "invalid_scope", "scope_not_authorized",
         "auth_removed", "spam_risk_user_banned_from_posting"}
LATER_CODES = {"spam_risk_too_many_posts", "spam_risk_too_many_pending_share", "reached_active_user_cap"}
SOON_CODES = {"rate_limit_exceeded"}
# đăng thẳng bị chặn -> gửi nháp video đó (ứng dụng chưa kiểm duyệt, tài khoản riêng tư, chưa cấp video.publish)
NO_DIRECT = {"unaudited_client_can_only_post_to_private_accounts", "privacy_level_option_mismatch", "scope_not_authorized"}
WORKING = {"PROCESSING_UPLOAD", "PROCESSING_DOWNLOAD"}
_LOCK = asyncio.Lock()
_TOKEN_LOCK = asyncio.Lock()
_ACCESS: dict[str, tuple[str, float, str]] = {}      # kênh -> (access token, hết hạn, dấu refresh token)
_PENDING: dict[str, tuple[str, float]] = {}          # state OAuth -> (kênh, hết hạn)


class TTError(RuntimeError):
    """fatal: phải kết nối lại (thử lại vô ích); later: hạn mức ngày, thử lại sau LATER; soon: giới hạn theo phút."""

    def __init__(self, msg: str, code: str = "", status: int = 0, fatal: bool = False, later: bool = False,
                 soon: bool = False):
        super().__init__(msg)
        self.code, self.status, self.fatal, self.later, self.soon = code, status, fatal, later, soon


def net_error(e: BaseException) -> str:
    """Lỗi mạng phía máy chủ bot (không tra được tên miền, không nối được, đứt giữa chừng, quá giờ) -> câu giải thích tiếng
    Việt; lỗi khác (TikTok trả lời lỗi) -> "". Lỗi mạng không tính vào MAX_TRIES: video chờ tới khi mạng lại (tối đa
    PENDING_MAX_AGE), không bị bỏ vì máy chủ mất mạng một lúc (1.12.1, lỗi «Temporary failure in name resolution» 01/12)."""
    if isinstance(e, TTError) or not isinstance(e, (aiohttp.ClientConnectionError, asyncio.TimeoutError)):
        return ""
    msg = str(e) or type(e).__name__
    host = str(getattr(e, "host", "") or "TikTok")
    low = msg.lower()
    if type(e).__name__ == "ClientConnectorDNSError" or "name resolution" in low or "name or service not known" in low \
            or "nodename nor servname" in low or "no address associated" in low:
        return f"máy chủ bot không tra được địa chỉ {host} (DNS của máy chủ tạm lỗi, không phải lỗi TikTok)"
    if isinstance(e, asyncio.TimeoutError):
        return "kết nối tới TikTok quá giờ (mạng máy chủ bot chậm / chập chờn)"
    return f"máy chủ bot mất kết nối tới {host} ({msg[:120]})"


# ---------------- cài đặt / trạng thái ----------------

def _fp(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:12] if s else ""


def client() -> tuple[str, str]:
    return (config.TIKTOK_CLIENT_KEY or "").strip(), (config.TIKTOK_CLIENT_SECRET or "").strip()


def refresh_token(ch: str) -> str:
    return str(getattr(config, CHANNELS[ch]["key"], "") or "").strip()


def key_fp(ch: str) -> str:
    ck, sec = client()
    rt = refresh_token(ch)
    return _fp(f"{rt}|{ck}|{sec}") if rt else ""


def mode() -> str:
    v = str(getattr(config, "TIKTOK_POST", "") or "").strip()
    return v if v in ("draft", "direct", "off") else "draft"


def missing(ch: str) -> str:
    """Lý do chưa đăng được qua API cho kênh `ch` ("" = sẵn sàng)."""
    ck, sec = client()
    if not refresh_token(ch):
        return f"chưa kết nối TikTok cho {CHANNELS[ch]['vi']}"
    if not (ck and sec):
        return "thiếu TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET (Cài đặt → 🔑 Tài khoản & API)"
    return ""


def load_state(path: str | None = None) -> dict:
    """{"items": [video chờ / đã gửi], "paused": {kênh: {why, fp, at}}, "channels": {kênh: {open_id, name, …}},
    "direct_off": {kênh: {why, until}}}."""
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
        logging.error("tiktok.json hỏng (%s), đã đổi tên thành .bad", e)
        st = {}
    for k in ("paused", "channels", "direct_off"):
        st.setdefault(k, {})
    st.setdefault("items", [])
    return st


def save_state(st: dict, path: str | None = None) -> None:
    path = path or STATE_FILE
    st["items"] = st["items"][-KEEP_ITEMS:]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _patch(key: str, **fields: Any) -> dict:
    st = load_state()
    out: dict = {}
    for it in st["items"]:
        if it.get("key") == key:
            it.update(fields)
            out = it
    save_state(st)
    return out


def paused(ch: str, st: dict | None = None) -> dict:
    """Lần dừng còn hiệu lực của kênh ({} = không dừng): đổi khoá (kết nối lại, sửa secret) là hết dừng."""
    st = st or load_state()
    p = st["paused"].get(ch) or {}
    if p.get("same") and not same_account(ch, st):  # 1.13.1: hai kênh đã tách tài khoản
        return {}
    return p if p and p.get("fp") == key_fp(ch) else {}


def connected(ch: str) -> bool:
    """Đang bật đăng TikTok qua API cho kênh (kể cả khi kết nối đang dừng vì lỗi)."""
    return mode() != "off" and not missing(ch)


def handles(ch: str) -> bool:
    """API lo video mới của kênh: gói đăng TikTok (tiktok_kit) nhường. Kết nối đang dừng thì gói đăng lo như cũ."""
    if not connected(ch):
        return False
    st = load_state()
    return not paused(ch, st) and not same_account(ch, st)


def cut16(text: str, n: int = CAPTION_MAX) -> str:
    """Cắt chữ còn ≤ n đơn vị UTF-16 (emoji ngoài BMP tính 2), như TikTok đếm."""
    units, out = 0, []
    for c in text:
        u = 2 if ord(c) > 0xFFFF else 1
        if units + u > n:
            break
        units += u
        out.append(c)
    return "".join(out)


def chunks(size: int) -> tuple[int, int]:
    """(chunk_size, total_chunk_count) theo luật TikTok: total = floor(size / chunk), khúc cuối gộp phần dư."""
    if size <= CHUNK:
        return size, 1
    return CHUNK, size // CHUNK


def _at(ts: float) -> str:
    return datetime.fromtimestamp(ts, VN).strftime("%H:%M %d/%m")


# ---------------- HTTP ----------------

def _error(status: int, d: Any) -> TTError:
    e = d.get("error") if isinstance(d, dict) else None
    if isinstance(e, str):                               # máy chủ OAuth: {"error": "invalid_grant", "error_description": …}
        code, msg = e, str(d.get("error_description") or e)
    elif isinstance(e, dict):                            # API: {"data": …, "error": {"code", "message", "log_id"}}
        code, msg = str(e.get("code") or ""), str(e.get("message") or e.get("code") or "")
    else:
        code, msg = "", f"HTTP {status}"
    later = code in LATER_CODES
    soon = not later and (code in SOON_CODES or status == 429)
    fatal = not (later or soon) and code in FATAL
    return TTError(f"TikTok: {msg[:200]} ({code or status})", code, status, fatal, later, soon)


async def _json(resp: aiohttp.ClientResponse) -> dict:
    try:
        d = await resp.json(content_type=None)
    except Exception:
        d = {}
    d = d if isinstance(d, dict) else {}
    e = d.get("error")
    if resp.status >= 400 or isinstance(e, str) or (isinstance(e, dict) and str(e.get("code") or "ok") != "ok"):
        raise _error(resp.status, d)
    return d


def _session() -> aiohttp.ClientSession:
    return aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600, sock_connect=30))


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}


def _remember_token(ch: str, d: dict, now: float) -> None:
    st = load_state()
    info = st["channels"].setdefault(ch, {})
    if d.get("refresh_expires_in"):
        info["rt_exp"] = now + float(d["refresh_expires_in"])
    if d.get("scope"):
        info["scope"] = sorted(s for s in str(d["scope"]).split(",") if s)
    if d.get("open_id"):                            # token xoay vòng: vẫn biết tài khoản nào (chặn hai kênh chung một)
        info.update(open_id=str(d["open_id"]), fp=key_fp(ch))
    save_state(st)


async def access_token(ch: str, session: aiohttp.ClientSession, margin: float = 300) -> str:
    """Access token từ refresh token của kênh, giữ trong bộ nhớ tới khi còn dưới `margin` giây. TikTok trả refresh token
    MỚI mỗi lần làm mới: lưu đè vào cài đặt ngay (có khoá: hai lượt làm mới cùng lúc thì lượt sau dùng token đã chết)."""
    hit = _ACCESS.get(ch)
    if hit and hit[2] == key_fp(ch) and hit[1] > time.time() + margin:
        return hit[0]
    async with _TOKEN_LOCK:
        hit = _ACCESS.get(ch)
        if hit and hit[2] == key_fp(ch) and hit[1] > time.time() + margin:
            return hit[0]
        why = missing(ch)
        if why:
            raise TTError(why, fatal=True)
        ck, sec = client()
        rt = refresh_token(ch)
        now = time.time()
        async with session.post(TOKEN_URL, data={"client_key": ck, "client_secret": sec, "grant_type": "refresh_token",
                                                 "refresh_token": rt}) as r:
            d = await _json(r)
        tok = str(d.get("access_token") or "")
        if not tok:
            raise TTError("TikTok: máy chủ không trả access token")
        new = str(d.get("refresh_token") or "")
        if new and new != rt:
            config.save_settings({CHANNELS[ch]["key"]: new})
        _ACCESS[ch] = (tok, now + float(d.get("expires_in") or 3600), key_fp(ch))
        _remember_token(ch, d, now)
        return tok


async def user_info(token: str, session: aiohttp.ClientSession) -> dict:
    """{open_id, display_name} của tài khoản TikTok (quyền user.info.basic)."""
    async with session.get(f"{API}/user/info/", params={"fields": "open_id,display_name"},
                           headers=_auth(token)) as r:
        d = await _json(r)
    return dict((d.get("data") or {}).get("user") or {})


async def creator_info(token: str, session: aiohttp.ClientSession) -> dict:
    """Thông tin người đăng (quyền video.publish): privacy_level_options, *_disabled, creator_username…"""
    async with session.post(f"{API}/post/publish/creator_info/query/", headers=_auth(token)) as r:
        d = await _json(r)
    return dict(d.get("data") or {})


def post_info(ch: str, info: dict, caption: str) -> dict | None:
    """Thân post_info đăng thẳng CÔNG KHAI; None khi tài khoản không cho công khai (đang để riêng tư) -> gửi nháp."""
    if "PUBLIC_TO_EVERYONE" not in (info.get("privacy_level_options") or []):
        return None
    return {"title": cut16(caption), "privacy_level": "PUBLIC_TO_EVERYONE",
            "disable_comment": bool(info.get("comment_disabled")), "disable_duet": bool(info.get("duet_disabled")),
            "disable_stitch": bool(info.get("stitch_disabled")), "brand_content_toggle": False,
            "brand_organic_toggle": False, "is_aigc": bool(CHANNELS[ch]["aigc"])}


async def init(token: str, session: aiohttp.ClientSession, size: int, post: dict | None = None) -> tuple[str, str]:
    """Mở lượt tải (FILE_UPLOAD). post=None: gửi nháp vào hộp thư; có post_info: đăng thẳng. Trả (publish_id, upload_url)."""
    chunk, count = chunks(size)
    body: dict[str, Any] = {"source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk,
                                            "total_chunk_count": count}}
    url = f"{API}/post/publish/inbox/video/init/"
    if post is not None:
        body["post_info"] = post
        url = f"{API}/post/publish/video/init/"
    async with session.post(url, json=body, headers=_auth(token)) as r:
        d = await _json(r)
    data = d.get("data") or {}
    pid, up = str(data.get("publish_id") or ""), str(data.get("upload_url") or "")
    if not (pid and up):
        raise TTError("TikTok không trả publish_id / upload_url")
    return pid, up


async def put_file(session: aiohttp.ClientSession, url: str, path: str, size: int) -> None:
    """Gửi file theo từng khúc, tuần tự (TikTok: khúc giữa trả 206, khúc cuối 201)."""
    chunk, count = chunks(size)
    with open(path, "rb") as f:
        for i in range(count):
            start = i * chunk
            end = size - 1 if i == count - 1 else start + chunk - 1
            f.seek(start)
            data = f.read(end - start + 1)
            async with session.put(url, data=data, headers={"Content-Type": "video/mp4",
                                                            "Content-Range": f"bytes {start}-{end}/{size}"}) as r:
                if r.status not in (200, 201, 206):
                    body = (await r.text())[:150]
                    raise TTError(f"TikTok không nhận khúc {i + 1}/{count} (HTTP {r.status}) {body}".strip(),
                                  "upload_http", r.status, soon=r.status == 429)


async def fetch_status(token: str, session: aiohttp.ClientSession, publish_id: str) -> dict:
    async with session.post(f"{API}/post/publish/status/fetch/", json={"publish_id": publish_id},
                            headers=_auth(token)) as r:
        d = await _json(r)
    return dict(d.get("data") or {})


# ---------------- kết nối ----------------

def redirect_uri() -> str:
    base = (config.PUBLIC_URL or "").strip().rstrip("/")
    if not base.startswith("https://"):
        raise TTError("Cần đặt PUBLIC_URL (link web https của bot, Cài đặt → 🔑 Tài khoản & API) trước khi kết nối "
                      "TikTok — TikTok chỉ nhận địa chỉ chuyển hướng https")
    return base + CALLBACK


def scopes() -> tuple[str, ...]:
    return SCOPES + ((PUBLISH,) if mode() == "direct" else ())


def start(ch: str, now: float | None = None) -> str:
    """Link trang cho phép của TikTok cho kênh `ch` (state ngẫu nhiên, dùng một lần trong CONNECT_TTL)."""
    if ch not in CHANNELS:
        raise TTError("kênh không hợp lệ")
    ck, sec = client()
    if not (ck and sec):
        raise TTError("Điền TIKTOK_CLIENT_KEY và TIKTOK_CLIENT_SECRET (Cài đặt → 🔑 Tài khoản & API) trước khi kết nối "
                      "TikTok")
    uri = redirect_uri()
    now = time.time() if now is None else now
    for k, (_c, exp) in list(_PENDING.items()):
        if exp < now:
            del _PENDING[k]
    while len(_PENDING) >= 20:
        _PENDING.pop(next(iter(_PENDING)))
    state = secrets.token_urlsafe(24)
    _PENDING[state] = (ch, now + CONNECT_TTL)
    q = {"client_key": ck, "response_type": "code", "scope": ",".join(scopes()), "redirect_uri": uri, "state": state,
         "disable_auto_auth": "1"}
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def _other(ch: str) -> str:
    return next(c for c in CHANNELS if c != ch)


def _open_id(ch: str, st: dict) -> str:
    """open_id tài khoản TikTok đang nối với kênh ("" = chưa biết, hay đã đổi token mà chưa đọc lại tài khoản)."""
    rec = st["channels"].get(ch) or {}
    if not refresh_token(ch) or (rec.get("fp") and rec["fp"] != key_fp(ch)):
        return ""
    return str(rec.get("open_id") or "")


def same_account(ch: str, st: dict | None = None) -> str:
    """1.13.1: lý do giữ video ("" = không) khi kênh bếp và kênh bé cùng nối MỘT tài khoản TikTok: đăng tiếp thì video
    bếp lẫn sang tài khoản truyện bé (và ngược lại)."""
    st = st or load_state()
    o = _other(ch)
    a = _open_id(ch, st)
    if not a or a != _open_id(o, st):
        return ""
    name = (st["channels"].get(ch) or {}).get("name") or (st["channels"].get(o) or {}).get("name") or "?"
    return (f"{CHANNELS[ch]['vi']} và {CHANNELS[o]['vi']} đang cùng kết nối một tài khoản TikTok «{name}» — bot không "
            "gửi để video bếp không lẫn sang tài khoản truyện bé (và ngược lại). Bấm «🎵 Kết nối TikTok» ở bên bị chọn "
            "nhầm và đăng nhập đúng tài khoản")


async def finish(state: str, code: str, session: aiohttp.ClientSession | None = None,
                 now: float | None = None) -> tuple[str, str, str]:
    """TikTok chuyển về /tiktok/callback: đổi mã lấy refresh token, lưu vào cài đặt. Trả (kênh, tên tài khoản, cảnh báo)."""
    now = time.time() if now is None else now
    hit = _PENDING.pop(state or "", None)
    if not hit or hit[1] < now:
        raise TTError("Phiên kết nối đã hết hạn hoặc không hợp lệ: bấm lại «🎵 Kết nối TikTok» trên web")
    ch = hit[0]
    if not code:
        raise TTError("TikTok không trả mã xác nhận")
    ck, sec = client()
    own = session is None
    s = session or _session()
    try:
        async with s.post(TOKEN_URL, data={"client_key": ck, "client_secret": sec, "code": code,
                                           "grant_type": "authorization_code", "redirect_uri": redirect_uri()}) as r:
            d = await _json(r)
        rt, at = str(d.get("refresh_token") or ""), str(d.get("access_token") or "")
        granted = {x for x in str(d.get("scope") or "").split(",") if x}
        if granted and "video.upload" not in granted:
            raise TTError("Chưa cấp quyền gửi video vào TikTok: kết nối lại và để nguyên ô quyền «chia sẻ nội dung dưới "
                          "dạng bản nháp»")
        if not (rt and at):
            raise TTError("TikTok không trả token: bấm «🎵 Kết nối TikTok» lại")
        try:
            name = str((await user_info(at, s)).get("display_name") or "")
        except TTError as e:
            logging.info("TikTok: chưa đọc được tên tài khoản (%s)", e)
            name = ""
    finally:
        if own:
            await s.close()
    config.save_settings({CHANNELS[ch]["key"]: rt})
    _ACCESS[ch] = (at, now + float(d.get("expires_in") or 3600), key_fp(ch))
    st = load_state()
    open_id = str(d.get("open_id") or "")
    st["channels"][ch] = {"open_id": open_id, "name": name, "scope": sorted(granted), "at": now, "fp": key_fp(ch),
                          **({"rt_exp": now + float(d["refresh_expires_in"])} if d.get("refresh_expires_in") else {})}
    st["paused"].pop(ch, None)
    st["direct_off"].pop(ch, None)
    save_state(st)
    o = _other(ch)
    warn = []
    if same_account(ch, st):
        warn.append(f"⚠️ Tài khoản này đang dùng cho cả {CHANNELS[o]['vi']}: bot KHÔNG gửi video lên cả hai kênh tới khi "
                    "mỗi bên là một tài khoản TikTok riêng (bấm «🎵 Kết nối TikTok» ở bên bị chọn nhầm).")
    if mode() == "direct" and granted and PUBLISH not in granted:
        warn.append("ℹ️ Chưa có quyền đăng thẳng (video.publish): bot gửi nháp vào hộp thư TikTok.")
    logging.info("TikTok: đã kết nối %s với tài khoản «%s»", CHANNELS[ch]["vi"], name)
    return ch, name or "?", " ".join(warn)


async def check(ch: str, session: aiohttp.ClientSession | None = None) -> str:
    """Tên tài khoản TikTok nếu kết nối dùng được; không thì ném TTError."""
    why = missing(ch)
    if why:
        raise TTError(why)
    own = session is None
    s = session or _session()
    try:
        tok = await access_token(ch, s)
        u = await user_info(tok, s)
        name = str(u.get("display_name") or "?")
    finally:
        if own:
            await s.close()
    st = load_state()
    st["channels"][ch] = {**(st["channels"].get(ch) or {}), "name": name,
                          **({"open_id": str(u["open_id"]), "fp": key_fp(ch)} if u.get("open_id") else {})}
    st["paused"].pop(ch, None)                      # «Thử TikTok» được: chạy tiếp
    save_state(st)
    same = same_account(ch, st)
    if same:
        raise TTError(same)
    return name


async def disconnect(ch: str, session: aiohttp.ClientSession | None = None) -> None:
    """Xoá refresh token của kênh (và thu hồi phía TikTok, lỗi thì thôi). Video đang chờ giữ lại tới khi kết nối lại."""
    key = CHANNELS[ch]["key"]
    if str(getattr(config, "_ENV", {}).get(key) or "").strip():
        raise TTError(f"{key} đang đặt bằng biến môi trường trên Botkeep: xoá biến đó trên Botkeep rồi khởi động lại bot "
                      "(nút Ngắt chỉ gỡ được token lưu từ web)")
    tok = ""
    own = session is None
    s = session or _session()
    try:
        if not missing(ch):
            try:
                tok = await access_token(ch, s)
            except Exception as e:
                logging.info("TikTok: không lấy được token để thu hồi (%s)", str(e)[:80])
        config.save_settings({key: "-"})
        _ACCESS.pop(ch, None)
        st = load_state()
        for k in ("channels", "paused", "direct_off"):
            st[k].pop(ch, None)
        save_state(st)
        if tok:
            ck, sec = client()
            try:
                async with s.post(REVOKE_URL, data={"client_key": ck, "client_secret": sec, "token": tok},
                                  timeout=aiohttp.ClientTimeout(total=20)) as r:
                    await r.read()
            except Exception as e:
                logging.info("TikTok: thu hồi token lỗi (%s), bỏ qua", str(e)[:80])
    finally:
        if own:
            await s.close()


# ---------------- hàng chờ ----------------

def enqueue(ch: str, job: int, path: str, caption: str, when: float | None, send_at: float, link: str = "",
            now: float | None = None, key: str = "", label: str = "", draft: bool = False) -> bool:
    """Thêm video vào hàng chờ TikTok (một lần mỗi key). label: tên trong tin báo thay «video #job»; draft: luôn gửi nháp
    (video gửi thử: không bao giờ đăng thẳng công khai)."""
    if ch not in CHANNELS or missing(ch):
        return False
    st = load_state()
    key = key or f"{ch}:{job}"
    if any(it.get("key") == key for it in st["items"]):
        return False
    it: dict[str, Any] = {"key": key, "ch": ch, "job": job, "path": path, "caption": cut16(caption), "link": link,
                          "when": when, "send_at": send_at, "status": "pending", "tries": 0, "next_try": 0,
                          "created": time.time() if now is None else now}
    it.update({k: v for k, v in (("label", label), ("draft", draft)) if v})
    st["items"].append(it)
    save_state(st)
    return True


def _name(it: dict) -> str:
    return str(it.get("label") or f"video #{it.get('job')}")


def latest_video(ch: str) -> tuple[str, str, str]:
    """(file, chữ đăng, tên) của video mới nhất của kênh còn trên máy — tìm trong hàng chờ TikTok, gói đăng TikTok,
    hàng chờ YouTube và (truyện bé) kho video tổng hợp tuần. ("", "", "") khi không có."""
    from rmvideo.app import tiktok_kit, youtube
    found: list[tuple[float, str, str, str]] = []
    for it in load_state()["items"]:
        if it.get("ch") == ch and not it.get("draft"):
            found.append((float(it.get("created") or 0), str(it.get("path") or ""), str(it.get("caption") or ""),
                          f"video #{it.get('job')}"))
    for it in tiktok_kit.load_state()["items"]:
        if it.get("ch") == ch:
            found.append((float(it.get("when") or 0), str(it.get("path") or ""), str(it.get("caption") or ""),
                          f"video #{it.get('job')}"))
    for it in youtube.load_state()["items"]:
        if it.get("ch") == ch and not it.get("long"):
            text = "\n\n".join(x for x in (str(it.get("title") or ""), str(it.get("desc") or "")) if x)
            found.append((float(it.get("created") or 0), str(it.get("path") or ""), text, _name(it)))
    if ch == "kids":
        from rmvideo.app import kids_weekly
        for c in kids_weekly.load_state().get("clips") or []:
            found.append((float(c.get("added") or 0), str(c.get("path") or ""), str(c.get("title") or ""),
                          f"truyện #{c.get('job')}"))
    ok = [f for f in found if f[1] and os.path.isfile(f[1])]
    if not ok:
        return "", "", ""
    _t, path, text, name = max(ok, key=lambda f: f[0])
    return path, text, name


def send_test(ch: str, now: float | None = None) -> str:
    """Nút «📤 Gửi thử video lên TikTok» (1.10.1): gửi NGAY video mới nhất của kênh vào hộp thư nháp (luôn gửi nháp, kể cả
    khi TIKTOK_POST=direct) — để thử kết nối Sandbox và quay video demo, không phải chờ tới giờ vàng."""
    now = time.time() if now is None else now
    if ch not in CHANNELS:
        raise TTError("kênh không hợp lệ")
    why = missing(ch)
    if why:
        raise TTError(why)
    p = paused(ch)
    if p:
        raise TTError(f"kết nối TikTok đang dừng ({p.get('why', '')}): bấm «🎵 Kết nối TikTok» lại trước")
    if any(it.get("ch") == ch and it.get("draft") and it.get("status") in ("pending", "uploading", "processing")
           for it in load_state()["items"]):
        raise TTError("đang gửi thử một video, chờ nó vào hộp thư TikTok rồi hãy gửi tiếp")
    path, text, name = latest_video(ch)
    if not path:
        raise TTError(f"chưa có video nào của {CHANNELS[ch]['vi']} còn trên máy: làm một video trước (vd «🧸 Làm 1 "
                      "truyện ngay»)")
    label = f"video thử ({name})"
    enqueue(ch, 0, path, text or "Video thử", None, now, now=now, key=f"{ch}:test:{int(now)}", label=label, draft=True)
    logging.info("TikTok: gửi thử %s lên %s", name, CHANNELS[ch]["vi"])
    return f"📤 Đang gửi {label} vào hộp thư nháp TikTok, khoảng 1–2 phút nữa Telegram / Zoom báo «đã vào hộp thư»."


def after_facebook(ch: str, job: Any, path: str, desc: str, when: float | None, now: float | None = None) -> bool:
    """Gọi (qua tiktok_kit) sau khi Fanpage đã nhận bài: xếp video lên TikTok theo giờ hẹn `when` (None = ngay). Lỗi gì
    cũng không làm hỏng bài Facebook."""
    try:
        from rmvideo.app import notifier, tiktok_kit
        now = time.time() if now is None else now
        slot = float(when or now)
        send_at = max(now, slot - (LEAD if mode() == "draft" else 0))
        part = next((p for p in getattr(job, "parts", []) or [] if p.get("path") == path), None)
        ok = enqueue(ch, int(job.id), path, tiktok_kit.caption(str(getattr(job, "post", "") or ""), desc), when, send_at,
                     notifier.part_link(job, part) if part else "", now)
        if ok:
            logging.info("TikTok: xếp video #%s lên %s lúc %s", job.id, CHANNELS[ch]["vi"], _at(send_at))
        return ok
    except Exception as e:
        logging.warning("TikTok: không xếp được video #%s (%s)", getattr(job, "id", "?"), str(e)[:150])
        return False


def _want_direct(ch: str, now: float, st: dict, it: dict | None = None) -> bool:
    if mode() != "direct" or (it or {}).get("draft"):
        return False
    off = st["direct_off"].get(ch) or {}
    return float(off.get("until") or 0) <= now


async def _send_caption(it: dict, head: str) -> None:
    """Tin báo + một tin RIÊNG chỉ có chữ đăng (nhấn giữ -> Sao chép, dán vào TikTok)."""
    from state import notify_admin
    await notify_admin(head)
    await notify_admin(str(it.get("caption") or "") or "(không có chữ đăng)")


def _manual(it: dict) -> str:
    return (f"Đăng tay: tải video {it.get('link') or '(trên web panel)'} rồi đăng trong TikTok, chữ đăng ở tin kế tiếp.")


async def _pause(ch: str, why: str, fp: str, now: float, name: str, same: bool = False) -> None:
    from state import notify_admin
    st = load_state()
    st["paused"][ch] = {"why": why, "fp": fp, "at": now, **({"same": True} if same else {})}
    save_state(st)
    if same:
        await notify_admin(f"⛔ TikTok ({CHANNELS[ch]['vi']}) chưa gửi: {why}. ({name} vẫn giữ, tự gửi khi sửa xong; "
                           "trong lúc chờ, video mới đi theo gói đăng TikTok qua Telegram / Zoom.)")
        return
    await notify_admin(f"⛔ TikTok ({CHANNELS[ch]['vi']}) đã dừng: {why}. Bấm «🎵 Kết nối TikTok» trên web để kết nối lại "
                       f"({name} vẫn giữ để gửi). Trong lúc chờ, video mới đi theo gói đăng TikTok qua Telegram / Zoom.")


async def _no_direct(ch: str, why: str, now: float) -> None:
    from state import notify_admin
    st = load_state()
    first = ch not in st["direct_off"]
    st["direct_off"][ch] = {"why": why, "until": now + DIRECT_OFF}
    save_state(st)
    if first:
        await notify_admin(f"ℹ️ TikTok ({CHANNELS[ch]['vi']}) chưa cho đăng thẳng: {why}. Bot gửi nháp vào hộp thư TikTok "
                           f"thay (bạn bấm Đăng trong ứng dụng), {DIRECT_OFF // 86400} ngày nữa thử đăng thẳng lại.")


async def _upload_one(it: dict, now: float, s: aiohttp.ClientSession) -> str:
    from state import notify_admin
    ch, key, vi = it["ch"], it["key"], CHANNELS[it["ch"]]["vi"]
    name = _name(it)
    path = str(it.get("path") or "")
    if not os.path.isfile(path):
        _patch(key, status="failed", why="file video không còn trên máy")
        await notify_admin(f"⚠️ TikTok ({vi}): {name} không còn file trên máy, bỏ qua.")
        return f"{vi}: {name} không còn file"
    fp = key_fp(ch)
    same = same_account(ch)
    if same:                                        # 1.13.1: không gửi video bếp sang tài khoản truyện bé
        await _pause(ch, same, fp, now, name, same=True)
        return f"{vi}: {name} giữ lại (hai kênh cùng một tài khoản TikTok)"
    _patch(key, status="uploading", started=now)
    size = os.path.getsize(path)
    try:
        tok = await access_token(ch, s, margin=1800)
        pid = str(it.get("publish_id") or "")
        if pid:                                     # lượt trước dừng giữa chừng: TikTok đã nhận đủ thì không gửi lại
            try:
                got = await fetch_status(tok, s, pid)
            except TTError:
                got = {}
            stt = str(got.get("status") or "")
            if stt in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE", "PROCESSING_DOWNLOAD") or \
                    (stt == "PROCESSING_UPLOAD" and int(got.get("uploaded_bytes") or 0) >= size):
                _patch(key, status="processing", check_at=now, sent_at=now, why="", net=0)
                return f"{vi}: {name} TikTok đã nhận từ lượt trước"
        st = load_state()
        direct, post = False, None
        if _want_direct(ch, now, st, it):
            try:
                info = await creator_info(tok, s)
                if info.get("creator_username"):
                    st = load_state()
                    st["channels"].setdefault(ch, {})["username"] = str(info["creator_username"])
                    save_state(st)
                post = post_info(ch, info, str(it.get("caption") or ""))
                if post is None:
                    await _no_direct(ch, "tài khoản TikTok đang để riêng tư (không có tuỳ chọn công khai)", now)
            except TTError as e:
                if e.code not in NO_DIRECT:
                    raise
                await _no_direct(ch, str(e), now)
        if post is not None:
            try:
                pid, url = await init(tok, s, size, post)
                direct = True
            except TTError as e:
                if e.code not in NO_DIRECT:
                    raise
                await _no_direct(ch, str(e), now)
        if not direct:
            pid, url = await init(tok, s, size)
        _patch(key, publish_id=pid, mode="direct" if direct else "draft")
        await put_file(s, url, path, size)
    except Exception as e:
        t = max(now, time.time())
        why = (str(e) or type(e).__name__)[:200]
        err = e if isinstance(e, TTError) else None
        if err is not None and (err.status == 401 or err.code == "access_token_invalid"):
            _ACCESS.pop(ch, None)
        if err is not None and err.fatal:
            _patch(key, status="pending", why=why, publish_id="")
            await _pause(ch, why, fp, t, name)
            return f"{vi}: dừng ({why})"
        if err is not None and err.later:
            _patch(key, status="pending", why=why, next_try=t + LATER, publish_id="")
            extra = (" Bạn còn bản nháp chưa đăng trong hộp thư TikTok (tối đa 5 bản chờ / 24 giờ): mở TikTok đăng hoặc "
                     "xoá bớt." if err.code == "spam_risk_too_many_pending_share" else "")
            await notify_admin(f"⏳ TikTok ({vi}): {why}. Thử lại {name} lúc {_at(t + LATER)}.{extra}")
            return f"{vi}: {name} hết hạn mức, thử lại lúc {_at(t + LATER)}"
        net = net_error(e)
        if net:
            n = int(it.get("net") or 0) + 1
            nxt = t + min(NET_MAX_WAIT, 60 * 2 ** (n - 1))
            _patch(key, status="pending", why=net, net=n, next_try=nxt)
            if n == NET_WARN:
                await notify_admin(f"⚠️ TikTok ({vi}): {net}, đã {n} lần liên tiếp. Bot vẫn tự thử lại {name} (lần tới "
                                   f"{_at(nxt)}). Kéo dài thì khởi động lại bot trên Botkeep hoặc báo nhà cung cấp máy chủ.")
            return f"{vi}: {name} lỗi mạng ({net}), thử lại lúc {_at(nxt)}"
        if err is not None and err.soon:
            n = int(it.get("soon") or 0) + 1
            nxt = t + min(LATER, 120 * 2 ** (n - 1))
            _patch(key, status="pending", why=why, soon=n, next_try=nxt)
            return f"{vi}: {name} bị giới hạn tốc độ, thử lại lúc {_at(nxt)}"
        tries = int(it.get("tries") or 0) + 1
        if tries >= MAX_TRIES:
            _patch(key, status="failed", why=why, tries=tries)
            await notify_admin(f"⚠️ TikTok ({vi}): gửi {name} lỗi {tries} lần, bỏ qua: {why}\n{_manual(it)}")
            await notify_admin(str(it.get("caption") or "") or "(không có chữ đăng)")
            return f"{vi}: {name} bỏ sau {tries} lần lỗi"
        nxt = t + min(3600, 300 * 2 ** (tries - 1))
        _patch(key, status="pending", why=why, tries=tries, next_try=nxt)
        return f"{vi}: {name} lỗi ({why}), thử lại lúc {_at(nxt)}"
    _patch(key, status="processing", check_at=now + CHECK_EVERY, sent_at=now, why="", net=0)
    return f"{vi}: đã tải {name} lên TikTok ({'đăng thẳng' if direct else 'gửi nháp'})"


def _post_link(ch: str, ids: Any) -> str:
    user = str((load_state()["channels"].get(ch) or {}).get("username") or "")
    vid = str((ids or [""])[0]) if isinstance(ids, list) else ""
    return f"https://www.tiktok.com/@{user}/video/{vid}" if user and vid else ""


async def _check_one(it: dict, now: float, s: aiohttp.ClientSession) -> str:
    """Hỏi trạng thái một video đã tải lên: vào hộp thư / đã đăng / lỗi."""
    from state import notify_admin
    ch, key, vi = it["ch"], it["key"], CHANNELS[it["ch"]]["vi"]
    name = _name(it)
    try:
        tok = await access_token(ch, s)
        got = await fetch_status(tok, s, str(it.get("publish_id") or ""))
    except Exception as e:
        err = e if isinstance(e, TTError) else None
        if err is not None and (err.status == 401 or err.code == "access_token_invalid"):
            _ACCESS.pop(ch, None)
        if err is not None and err.code in ("invalid_publish_id", "token_not_authorized_for_specified_publish_id"):
            _patch(key, status="unknown", why=str(e)[:200])
            return ""
        _patch(key, check_at=now + 5 * CHECK_EVERY)
        return ""
    stt = str(got.get("status") or "")
    if it.get("status") == "inbox":                 # nháp đã vào hộp thư: chờ bạn bấm Đăng
        if stt == "PUBLISH_COMPLETE":
            _patch(key, status="posted", posted_at=now)
            return f"{vi}: {name} đã đăng từ bản nháp"
        if stt == "FAILED":
            _patch(key, status="failed", why=f"bản nháp: {got.get('fail_reason') or 'FAILED'}")
        elif now - float(it.get("inbox_at") or now) > INBOX_WATCH:
            _patch(key, status="inbox_left")
        else:
            _patch(key, check_at=now + INBOX_EVERY)
        return ""
    if stt in WORKING or not stt:
        if now - float(it.get("sent_at") or now) > CHECK_GIVEUP:
            _patch(key, status="unknown", why=f"TikTok xử lý quá lâu ({stt or '?'})")
            await notify_admin(f"⚠️ TikTok ({vi}): {name} xử lý quá {CHECK_GIVEUP // 3600} giờ chưa xong, mở TikTok kiểm tra.")
        else:
            _patch(key, check_at=now + CHECK_EVERY)
        return ""
    who = str((load_state()["channels"].get(ch) or {}).get("name") or "")
    acct = f" «{who}»" if who else ""
    if stt == "SEND_TO_USER_INBOX":
        _patch(key, status="inbox", inbox_at=now, check_at=now + INBOX_EVERY)
        when = float(it.get("when") or 0)
        at = f", đăng lúc {_at(when)}" if when > now else ""
        ai = " → «Thêm tuỳ chọn» → bật «Nội dung do AI tạo»" if CHANNELS[ch]["aigc"] else ""
        await _send_caption(it, f"📥 TikTok {vi}{acct}: {name} đã vào hộp thư nháp{at}.\nMở TikTok → Hộp thư → thông báo "
                                f"video mới → chạm để mở → dán chữ đăng ở tin kế tiếp (nhấn giữ → Sao chép){ai} → Đăng.")
        return f"{vi}: {name} đã vào hộp thư TikTok"
    if stt == "PUBLISH_COMPLETE":
        _patch(key, status="posted", posted_at=now)
        link = _post_link(ch, got.get("publicaly_available_post_id"))
        if it.get("mode") == "direct":
            await notify_admin(f"🎵 Đã đăng {name} lên TikTok {vi}{acct} lúc {_at(now)}"
                               + (f"\n{link}" if link else " (TikTok duyệt nội dung vài phút mới hiện công khai)"))
        return f"{vi}: {name} đã đăng"
    reason = str(got.get("fail_reason") or stt)
    tries = int(it.get("tries") or 0) + 1
    if reason == "auth_removed":
        _patch(key, status="pending", publish_id="", why=reason)
        await _pause(ch, "tài khoản TikTok đã gỡ quyền của ứng dụng (auth_removed)", key_fp(ch), now, name)
        return f"{vi}: dừng (auth_removed)"
    if reason == "spam_risk_too_many_posts":
        _patch(key, status="pending", publish_id="", why=reason, next_try=now + LATER)
        return f"{vi}: {name} quá nhiều bài trong 24 giờ, thử lại lúc {_at(now + LATER)}"
    if reason == "internal" and tries < MAX_TRIES:
        _patch(key, status="pending", publish_id="", why=reason, tries=tries, next_try=now + 300 * 2 ** (tries - 1))
        return f"{vi}: {name} TikTok lỗi nội bộ, thử lại"
    _patch(key, status="failed", why=f"TikTok báo lỗi: {reason}")
    await notify_admin(f"⚠️ TikTok ({vi}): {name} không lên được ({reason}).\n{_manual(it)}")
    await notify_admin(str(it.get("caption") or "") or "(không có chữ đăng)")
    return f"{vi}: {name} lỗi {reason}"


async def tick(now: float | None = None, session: aiohttp.ClientSession | None = None) -> str:
    if _LOCK.locked():
        return ""
    async with _LOCK:
        return await _tick(time.time() if now is None else now, session)


async def _tick(now: float, session: aiohttp.ClientSession | None) -> str:
    st = load_state()
    for it in [i for i in st["items"] if i.get("status") == "uploading"]:
        # có _LOCK nên không lượt nào đang tải: «uploading» còn lại là bot bị dừng giữa chừng -> lượt sau hỏi publish_id
        _patch(it["key"], status="pending", why="bot dừng giữa lúc tải lên, tải tiếp", next_try=0)
    st = load_state()
    def keep(ch: str, p: dict) -> bool:             # đổi khoá, hay hết cảnh hai kênh chung tài khoản: chạy tiếp
        return ch in CHANNELS and p.get("fp") == key_fp(ch) and not (p.get("same") and not same_account(ch, st))
    if any(not keep(ch, p) for ch, p in st["paused"].items()):
        st["paused"] = {ch: p for ch, p in st["paused"].items() if keep(ch, p)}
        save_state(st)
    old = [i for i in st["items"] if i.get("status") == "pending" and float(i.get("created") or now) < now - PENDING_MAX_AGE]
    for i in old:
        _patch(i["key"], status="failed", why=f"chờ quá {PENDING_MAX_AGE // 86400} ngày chưa gửi được, bỏ")
    if old:
        st = load_state()

    def ready(i: dict) -> bool:
        return i.get("ch") in CHANNELS and i["ch"] not in st["paused"] and not missing(i["ch"])
    it = next((i for i in st["items"] if i.get("status") == "pending" and float(i.get("send_at") or 0) <= now
               and float(i.get("next_try") or 0) <= now and ready(i)), None)
    checks = [i for i in st["items"] if i.get("status") in ("processing", "inbox") and i.get("publish_id")
              and float(i.get("check_at") or 0) <= now and ready(i)][:3]
    if it is None and not checks:
        return ""
    own = session is None
    s = session or _session()
    try:
        out = [await _upload_one(it, now, s)] if it else []
        for c in checks:
            out.append(await _check_one(c, now, s))
        return "; ".join(x for x in out if x)
    finally:
        if own:
            await s.close()


# ---------------- hiển thị / vòng chạy ----------------

def status_lines(ch: str, now: float | None = None) -> list[str]:
    now = time.time() if now is None else now
    why = missing(ch)
    if why:
        return [f"🎵 TikTok: {why} (nút «🎵 Kết nối TikTok»)"]
    st = load_state()
    info = st["channels"].get(ch) or {}
    items = [i for i in st["items"] if i.get("ch") == ch]
    count = {k: sum(1 for i in items if i.get("status") in v) for k, v in
             (("inbox", ("inbox", "inbox_left")), ("posted", ("posted",)),
              ("wait", ("pending", "uploading", "processing")), ("bad", ("failed", "unknown")))}
    how = "gửi nháp vào hộp thư" if mode() == "draft" else "đăng thẳng"
    head = (f"🎵 TikTok (API, {how}): tài khoản «{info.get('name') or '?'}» | nháp đã gửi {count['inbox']}, đã đăng "
            f"{count['posted']}, chờ {count['wait']}" + (f", lỗi {count['bad']}" if count["bad"] else ""))
    p = paused(ch, st)
    same = same_account(ch, st)
    if same:
        head += f" | ⛔ {same} (tạm gửi gói đăng qua Telegram)"
    elif p:
        head += f" | DỪNG: {p.get('why', '')} — bấm «🎵 Kết nối TikTok» lại (tạm gửi gói đăng qua Telegram)"
    lines = [head]
    off = st["direct_off"].get(ch) or {}
    if mode() == "direct" and float(off.get("until") or 0) > now:
        lines.append(f"TikTok chưa cho đăng thẳng ({off.get('why', '')}): đang gửi nháp, thử lại sau "
                     f"{_at(float(off['until']))}")
    exp = float(info.get("rt_exp") or 0)
    if exp and exp - now < RENEW_WARN:
        lines.append(f"⚠️ Kết nối TikTok hết hạn {_at(exp)}: bấm «🎵 Kết nối TikTok» lại trước lúc đó")
    wait = [i for i in items if i.get("status") == "pending"]
    if wait:
        lines.append("TikTok sắp gửi: " + ", ".join(_at(max(float(i.get("send_at") or 0), float(i.get("next_try") or 0)))
                                                    for i in wait[:4]))
    last = next((i for i in reversed(items) if i.get("why") and i.get("status") in ("pending", "failed", "unknown")), None)
    if last and float(last.get("created") or 0) > now - 2 * 86400:
        lines.append(f"TikTok lỗi gần nhất ({_name(last)}): {last['why']}")
    return lines


async def run_forever(every: float = 60) -> None:
    await asyncio.sleep(90)
    while True:
        try:
            msg = await tick()
            if msg:
                logging.info("TikTok: %s", msg)
        except Exception as e:
            logging.warning("TikTok lỗi: %s", str(e)[:200])
        await asyncio.sleep(every)


def pending_paths() -> set[str]:
    """File video còn chờ gửi (storage không dọn các file này)."""
    now = time.time()
    return {str(i["path"]) for i in load_state()["items"] if i.get("status") in ("pending", "uploading") and i.get("path")
            and float(i.get("created") or now) >= now - PENDING_MAX_AGE}


def verify_text(name: str) -> str:
    """Nội dung file xác minh URL của TikTok (tiktok….txt ở gốc PUBLIC_URL), từ TIKTOK_VERIFY ("" = không có). Dán được
    nhiều dòng (ứng dụng chính + Sandbox): dòng có mã trùng tên file được chọn, không thì dòng đầu."""
    lines = [x.strip() for x in re.split(r"[\s,]+", str(getattr(config, "TIKTOK_VERIFY", "") or "")) if x.strip()]
    if not lines:
        return ""
    code = name[len("tiktok"):-len(".txt")] if name.startswith("tiktok") and name.endswith(".txt") else ""
    return next((x for x in lines if code and code in x), lines[0])
