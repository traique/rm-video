"""🎞️ Hoạt hình cel (1.16.0): trạng thái, làm 1 truyện ngay, một lượt tự động, chạy lại sau lỗi. Kết nối YouTube kênh
«cel» đi qua routes_youtube như hai kênh kia."""
from aiohttp import web

from queue_manager import JobQueue
from rmvideo.interfaces.web.auth import _check


def add_routes(app: web.Application, queue: JobQueue, hooks: dict) -> None:
    def _payload() -> dict:
        import cel_auto
        st = cel_auto.load_state()
        return {"status": cel_auto.status_text(), "times": cel_auto.times(), "tz": cel_auto.tz().key,
                "stories": [{"job": s.get("job"), "title": s.get("title", ""), "door": s.get("door", ""),
                             "narrator": s.get("narrator", ""), "created_at": s.get("created_at")}
                            for s in st["stories"][-10:][::-1]]}

    async def cel_status(request):
        _check(request)
        p = _payload()
        return web.json_response({"text": p["status"], **p})

    async def cel_action(request):
        """now: làm 1 truyện ngay (không tự đăng; JSON {"door": ...} để ép cửa) | resume: chạy lại sau lỗi | tick: một lượt
        tự động (khi CEL_AUTO bật)."""
        _check(request)
        import cel_auto
        act = request.match_info["act"]
        try:
            if act == "now":
                body = await request.json() if request.can_read_body else {}
                job = cel_auto.make_now("web", door=str((body or {}).get("door") or ""))
                msg = f"✅ Đã xếp job #{job.id}: {job.title_hint}. Theo dõi ở Hàng đợi; xong thì tải về soát."
            elif act == "resume":
                msg = await cel_auto.resume()
            elif act == "tick":
                msg = await cel_auto.tick(force=True)
            else:
                raise web.HTTPNotFound()
        except web.HTTPException:
            raise
        except Exception as e:
            msg = f"❌ {str(e)[:300]}"
        return web.json_response({"text": msg, **_payload()})

    app.router.add_get("/api/cel", cel_status)
    app.router.add_post("/api/cel/{act}", cel_action)
