"""📚 Video học (1.14.0): kho sách PDF (tải lên / xoá), quét mục lục, đọc bài (ý video), làm 1 video ngay, trạng thái.

1.14.1: nginx trước bot trên Botkeep trả 413 với request lớn -> trang web gửi sách theo khúc nhỏ (/api/edu/book/chunk, khúc
<1MB, ghép lại trên máy chủ), hoặc dán link Google Drive (act «link», bot tự tải nền)."""
import asyncio
import logging
import os
import re
import tempfile
import time

from aiohttp import web

from queue_manager import JobQueue
from rmvideo.interfaces.web.auth import _check
from rmvideo.interfaces.web.http import _json_dict, _multipart, _read_capped

PDF_MAX = 150 << 20          # sách giáo khoa scan màu ~30-110MB (= edu_auto.PDF_MAX)
CHUNK_MAX = 8 << 20          # một khúc tải lên (trang web gửi ~0.9MB, gặp 413 thì chia nhỏ nữa)
PART_TTL = 6 * 3600          # file ghép dở bỏ quá 6 giờ thì xoá
_UID = re.compile(r"[0-9a-f]{16,40}")
_TASKS: set = set()          # giữ tham chiếu việc tải Drive chạy nền


def _part_path(uid: str) -> str:
    from rmvideo.edu import pdf
    return os.path.join(pdf.BOOKS_DIR, f".upload_{uid}.part")


def _purge_parts() -> None:
    from rmvideo.edu import pdf
    try:
        names = os.listdir(pdf.BOOKS_DIR)
    except OSError:
        return
    for n in names:
        p = os.path.join(pdf.BOOKS_DIR, n)
        if n.startswith((".upload_", ".drive_", "tmp")) and time.time() - os.path.getmtime(p) > PART_TTL:
            try:
                os.remove(p)
            except OSError:
                pass


def _added_msg(meta: dict) -> str:
    n = len(meta.get("lessons") or [])
    return (f"✅ Đã thêm «{meta['title']}» ({meta['pages']} trang, "
            + (f"{n} bài theo lớp chữ của PDF)" if n else "bản scan: bấm «Quét mục lục» để Gemini đọc mục lục)"))


def _payload() -> dict:
    import edu_auto
    from rmvideo.edu import pdf
    st = edu_auto.load_state()
    books = [{"slug": b.get("slug"), "title": b.get("title"), "pages": b.get("pages"), "has_pdf": b.get("has_pdf"),
              "toc_source": b.get("toc_source") or "", "text_layer": bool(b.get("text_layer")),
              "lessons": [{"no": x.get("no"), "title": x.get("title"), "page": x.get("page"), "page_to": x.get("page_to")}
                          for x in b.get("lessons") or []]} for b in pdf.books()]
    return {"status": edu_auto.status_text(), "books": books, "importing": edu_auto.importing(),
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
        return web.json_response({"text": _added_msg(meta), "slug": meta["slug"], **_payload()})

    async def chunk(request):
        """Tải sách theo khúc: body là bytes thô, query id (hex ngẫu nhiên của lần tải), offset, total, name, title.
        Khúc phải nối đúng chỗ (offset = cỡ đã nhận, lệch thì trả 409 + «have» để trang gửi tiếp); khúc cuối thì ghép xong
        và thêm sách. Mỗi request nhỏ nên lọt giới hạn body của nginx."""
        _check(request)
        from rmvideo.edu import pdf
        q = request.query
        uid = q.get("id", "")
        try:
            offset, total = int(q.get("offset", "")), int(q.get("total", ""))
        except ValueError:
            raise web.HTTPBadRequest(text="Thiếu offset / total") from None
        if not _UID.fullmatch(uid) or offset < 0 or total <= 0:
            raise web.HTTPBadRequest(text="Tham số tải lên sai")
        if total > PDF_MAX:
            raise web.HTTPBadRequest(text=f"File PDF quá {PDF_MAX >> 20}MB")
        name = q.get("name", "")
        if not name.lower().endswith(".pdf"):
            raise web.HTTPBadRequest(text="Chỉ nhận file PDF")
        os.makedirs(pdf.BOOKS_DIR, exist_ok=True)
        path = _part_path(uid)
        if offset == 0:
            _purge_parts()
            if os.path.exists(path):
                os.remove(path)
        have = os.path.getsize(path) if os.path.exists(path) else 0
        if offset != have:
            return web.json_response({"text": f"Khúc lệch chỗ (máy chủ đã có {have} byte)", "have": have}, status=409)
        data = bytearray()
        while piece := await request.content.read(1 << 20):
            data += piece
            if len(data) > CHUNK_MAX or have + len(data) > total:
                raise web.HTTPBadRequest(text="Khúc tải lên quá cỡ")
        if not data:
            raise web.HTTPBadRequest(text="Khúc rỗng")
        if offset == 0 and not data.startswith(b"%PDF"):
            raise web.HTTPBadRequest(text="File không phải PDF")
        with open(path, "ab") as f:
            f.write(data)
        have += len(data)
        if have < total:
            return web.json_response({"have": have})
        title = (q.get("title", "").strip() or os.path.splitext(os.path.basename(name))[0])[:120].strip()
        if not title:
            os.remove(path)
            raise web.HTTPBadRequest(text="Thiếu tên sách")
        try:
            meta = await asyncio.to_thread(pdf.add_book, path, title)
        finally:
            if os.path.exists(path):
                os.remove(path)
        return web.json_response({"text": _added_msg(meta), "have": have, "done": True, "slug": meta["slug"], **_payload()})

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
            if act == "link":
                from rmvideo.edu import drive
                url = str(d.get("url") or "").strip()
                drive.file_id(url)                                  # link sai thì báo ngay
                if edu_auto.importing():
                    raise RuntimeError("đang tải một sách khác từ Drive, đợi xong rồi thêm tiếp")
                title = str(d.get("title") or "").strip()[:120]

                async def run() -> None:
                    try:
                        await edu_auto.import_drive(url, title)
                    except Exception as e:
                        logging.warning("Video học: tải sách từ Drive lỗi: %s", str(e)[:300])
                task = asyncio.create_task(run())
                _TASKS.add(task)
                task.add_done_callback(_TASKS.discard)
                await asyncio.sleep(0)
                msg = "⏳ Bot đang tải sách từ Google Drive (sách scan ~50MB mất khoảng 1 phút), xem tiến độ bên dưới"
            elif act == "scan":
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
    app.router.add_post("/api/edu/book/chunk", chunk)
    app.router.add_post("/api/edu/{act}", action)
