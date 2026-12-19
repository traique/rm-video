"""🎵 TikTok (1.10.0): kết nối tài khoản (OAuth Login Kit), thử, ngắt; trang TikTok chuyển về sau khi cho phép; file xác
minh URL tiktok….txt (công khai, TikTok tải để xác nhận bạn sở hữu link web của bot)."""
import asyncio
import html

from aiohttp import web

from queue_manager import JobQueue
from rmvideo.app import tiktok
from rmvideo.interfaces.web.auth import _check, _client_key, _password_ok, login_locked, record_fail
from rmvideo.interfaces.web.http import REAUTH_FIELD, _json_dict

_BG: set = set()                 # giữ tham chiếu lượt gửi thử chạy nền (không bị dọn giữa chừng)
_PAGE = """<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Kết nối TikTok</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:560px;margin:40px auto;padding:0 16px;background:#fff;color:#111}}
@media (prefers-color-scheme:dark){{body{{background:#111;color:#eee}}a{{color:#8ab4f8}}}}</style></head>
<body><h1>🎵 Kết nối TikTok</h1><p>{msg}</p><p><a href="/">← Về bảng điều khiển</a></p></body></html>"""


def add_routes(app: web.Application, queue: JobQueue, hooks: dict) -> None:
    async def tt_status(request: web.Request) -> web.Response:
        _check(request)
        return web.json_response({ch: tiktok.status_lines(ch) for ch in tiktok.CHANNELS})

    async def tt_action(request: web.Request) -> web.Response:
        """connect: link trang TikTok (nhập lại mật khẩu web như token Fanpage: đổi nơi video được đăng tới) | test |
        disconnect | send_test: gửi ngay video mới nhất của kênh vào hộp thư nháp (1.10.1, thử Sandbox / quay demo)."""
        _check(request)
        ch, act = request.match_info["ch"], request.match_info["act"]
        if ch not in tiktok.CHANNELS or act not in ("connect", "test", "disconnect", "send_test"):
            raise web.HTTPNotFound()
        body = await _json_dict(request) if request.can_read_body else {}
        vi = tiktok.CHANNELS[ch]["vi"]
        if act in ("connect", "disconnect") and request.headers.get("X-Auth") is None:
            key = _client_key(request)
            wait = login_locked(key)
            if wait:
                raise web.HTTPTooManyRequests(text=f"Sai mật khẩu quá nhiều lần, thử lại sau {wait} giây.")
            pw = str(body.get(REAUTH_FIELD) or "")
            if not _password_ok(pw):
                if pw:
                    record_fail(key)
                    await asyncio.sleep(0.5)
                return web.json_response({"need_password": True, "keys": [tiktok.CHANNELS[ch]["key"]],
                                          "error": "Sai mật khẩu" if pw else f"Nhập lại mật khẩu web để đổi TikTok {vi}"},
                                         status=403)
        try:
            if act == "connect":
                return web.json_response({"url": tiktok.start(ch)})
            if act == "test":
                text = f"✅ TikTok {vi}: tài khoản «{await tiktok.check(ch)}»"
            elif act == "send_test":
                text = tiktok.send_test(ch)
                task = asyncio.get_running_loop().create_task(tiktok.tick())     # gửi ngay, không chờ vòng 1 phút
                _BG.add(task)
                task.add_done_callback(_BG.discard)
            else:
                await tiktok.disconnect(ch)
                text = f"✅ Đã ngắt TikTok {vi}"
        except tiktok.TTError as e:
            text = f"❌ {e}"
        return web.json_response({"text": text, "status": tiktok.status_lines(ch)})

    async def callback(request: web.Request) -> web.Response:
        q = request.query
        if q.get("error"):
            tiktok._PENDING.pop(q.get("state", ""), None)
            msg = (f"❌ Chưa kết nối: TikTok báo «{q.get('error_description') or q['error']}» (bạn bấm huỷ, chưa cấp quyền, "
                   "hoặc tài khoản chưa có trong Target users của Sandbox). Bấm lại «🎵 Kết nối TikTok».")
        else:
            try:
                ch, name, warn = await tiktok.finish(q.get("state", ""), q.get("code", ""))
                msg = f"✅ Đã kết nối {tiktok.CHANNELS[ch]['vi']} với tài khoản TikTok «{name}». {warn}".strip()
            except tiktok.TTError as e:
                msg = f"❌ {e}"
            except Exception as e:
                msg = f"❌ Lỗi khi kết nối: {str(e)[:200]}"
        return web.Response(text=_PAGE.format(msg=html.escape(msg)), content_type="text/html",
                            headers={"Cache-Control": "no-store"})

    async def verify(request: web.Request) -> web.Response:
        """Công khai: TikTok tải PUBLIC_URL/tiktok….txt để xác minh URL prefix (nội dung lấy từ TIKTOK_VERIFY)."""
        text = tiktok.verify_text(request.match_info["name"])
        if not text:
            raise web.HTTPNotFound()
        return web.Response(text=text, content_type="text/plain", headers={"Cache-Control": "no-store"})

    app.router.add_get("/api/tiktok", tt_status)
    app.router.add_post("/api/tiktok/{ch}/{act}", tt_action)
    app.router.add_get(tiktok.CALLBACK, callback)
    app.router.add_get(r"/{name:tiktok[A-Za-z0-9_-]{1,80}\.txt}", verify)
