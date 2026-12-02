"""📚 Video học (1.14.0): kho sách PDF (tải lên / xoá), quét mục lục, đọc bài (ý video), làm 1 video ngay, trạng thái."""
import asyncio
import logging
import os
import tempfile

from aiohttp import web

from queue_manager import JobQueue
from rmvideo.interfaces.web.auth import _check
from rmvideo.interfaces.web.http import _json_dict, _multipart, _read_capped

PDF_MAX = 120 << 20          # sách giáo khoa scan màu ~30-80MB


def _payload() -> dict:
    import edu_auto
    from rmvideo.edu import pdf
    st = edu_auto.load_state()
    books = [{"slug": b.get("slug"), "title": b.get("title"), "pages": b.get("pages"), "has_pdf": b.get("has_pdf"),
              "toc_source": b.get("toc_source") or "", "text_layer": bool(b.get("text_layer")),
              "lessons": [{"no": x.get("no"), "title": x.get("title"), "page": x.get("page"), "page_to": x.get("page_to")}
                          for x in b.get("lessons") or []]} for b in pdf.books()]
    return {"status": edu_auto.status_text(), "books": books,
            "videos": [{"job": v.get("job"), "book": v.get("book"), "lesson": v.get("lesson"), "idea": v.get("idea"),
                        "title": v.get("title"), "created_at": v.get("created_at")} for v in st["videos"][-10:][::-1]]}


def add_routes(app: web.Application, queue: JobQueue, hooks: dict) -> None:
    async def status(request):
        _check(request)
        p = _payload()
        return web.json_response({"text": p["status"], **p})

    async def upload(request):
        """Tải PDF sách lên: multipart «file» (+ «title»). Sách cùng tên thì thay file (mục lục quét lại)."""
        _check(request)
        from rmvideo.edu import pdf
        reader = await _multipart(request)
        title, tmp_path = "", ""
        try:
            while part := await reader.next():
                if part.name == "title":
                    title = (await part.text())[:120].strip()
                elif part.name == "file":
                    if not (part.filename or "").lower().endswith(".pdf"):
                        raise web.HTTPBadRequest(text="Chỉ nhận file PDF")
                    data = await _read_capped(part, PDF_MAX, f"File PDF quá {PDF_MAX >> 20}MB")
                    if not data.startswith(b"%PDF"):
                        raise web.HTTPBadRequest(text="File không phải PDF")
                    title = title or os.path.splitext(os.path.basename(part.filename or ""))[0][:120]
                    os.makedirs(pdf.BOOKS_DIR, exist_ok=True)
                    fd, tmp_path = tempfile.mkstemp(suffix=".pdf", dir=pdf.BOOKS_DIR)
                    with os.fdopen(fd, "wb") as f:
                        f.write(data)
            if not tmp_path:
                raise web.HTTPBadRequest(text="Thiếu file PDF")
            if not title:
                raise web.HTTPBadRequest(text="Thiếu tên sách")
            meta = await asyncio.to_thread(pdf.add_book, tmp_path, title)
            tmp_path = ""
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
        n = len(meta.get("lessons") or [])
        msg = (f"✅ Đã thêm «{meta['title']}» ({meta['pages']} trang, "
               + (f"{n} bài theo lớp chữ của PDF)" if n else "bản scan: bấm «Quét mục lục» để Gemini đọc mục lục)"))
        return web.json_response({"text": msg, "slug": meta["slug"], **_payload()})

    async def action(request):
        """scan {book}: Gemini đọc mục lục | lesson {book, no, force}: đọc bài, trả ý video | now {book, lesson, idea}:
        xếp 1 job video học | remove {book}: xoá sách khỏi kho."""
        _check(request)
        import edu_auto
        from rmvideo.edu import pdf, reader
        act = request.match_info["act"]
        d = await _json_dict(request)
        slug = str(d.get("book") or "").strip()
        extra: dict = {}
        try:
            if act == "scan":
                meta = await reader.scan_toc(slug)
                ls = meta.get("lessons") or []
                msg = f"✅ «{meta.get('title')}»: {len(ls)} bài" + (f", bài 1 ở trang PDF {ls[0]['page'] + 1}" if ls else "")
            elif act == "lesson":
                no = int(d.get("no") or 0)
                ls = await reader.lesson(slug, no, force=bool(d.get("force")))
                extra["lesson"] = {k: ls.get(k) for k in ("book", "no", "title", "summary", "pdf_pages", "ideas", "read_model")}
                msg = f"✅ Bài {no} «{ls.get('title')}»: {len(ls.get('ideas') or [])} ý video"
            elif act == "now":
                idea = d.get("idea")
                job = edu_auto.make_now(slug, int(d.get("lesson") or 0), int(idea) if idea not in (None, "") else None, "web")
                msg = f"✅ Đã xếp job #{job.id}: {job.title_hint}. Theo dõi ở Hàng đợi; xong thì tải về soát."
            elif act == "remove":
                if not pdf.load_meta(slug):
                    raise RuntimeError(f"không có sách «{slug}»")
                pdf.remove_book(slug)
                msg = f"✅ Đã xoá sách «{slug}» khỏi kho"
            else:
                raise web.HTTPNotFound()
        except web.HTTPException:
            raise
        except Exception as e:
            logging.warning("Video học web %s: %s", act, str(e)[:300])
            msg = f"❌ {str(e)[:300]}"
        return web.json_response({"text": msg, **extra, **_payload()})

    app.router.add_get("/api/edu", status)
    app.router.add_post("/api/edu/book", upload)
    app.router.add_post("/api/edu/{act}", action)
