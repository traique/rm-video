"""(Botkeep) Gemini đọc ảnh trang SGK: mục lục (bản scan), số trang in, và một bài -> lesson.json (cache theo hash sách).

Mọi số trang trong lesson.json là số trang THEO FILE PDF (1-based, đúng nhãn «Trang k» của ảnh gửi đi) — nhất quán giữa
đọc, kiểm (ground) và bảng truy nguồn; số trang in chỉ dùng để đổi mục lục sang trang PDF."""
from __future__ import annotations

import json
import logging
import os
import statistics
import tempfile
from collections.abc import Awaitable, Callable
from typing import Any

from rmvideo.edu import pdf, prompts, script as script_mod

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE_DIR = os.environ.get("EDU_CACHE") or os.path.join(BASE, "cache", "edu")
TOC_HEAD, TOC_TAIL = 6, 4         # trang đầu / cuối gửi đọc mục lục (SGK Kết nối tri thức: mục lục ở trang 3-4 hoặc cuối)
SAMPLE_PAGES = 3                  # trang mẫu để tính lệch số trang in / trang PDF
Log = Callable[[str], None]
Ask = Callable[..., Awaitable[Any]]          # test: (prompt, schema, label, images) -> chữ JSON / dict


def _images(paths: list[str]) -> list[bytes]:
    return [open(p, "rb").read() for p in paths]


def cache_path(meta: dict, no: int) -> str:
    return os.path.join(CACHE_DIR, f"{meta.get('hash') or 'x'}_{int(no):02d}.json")


def cached(meta: dict, no: int) -> dict | None:
    try:
        with open(cache_path(meta, no), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("scenes") is None and d.get("sections") is not None else None
    except (OSError, ValueError):
        return None


async def _ask(prompt: str, schema: dict, label: str, images: list[bytes], ask: Ask | None = None) -> dict:
    ask = ask or script_mod.ask_gemini
    raw = await ask(prompt, schema, label, images) if ask is not script_mod.ask_gemini else \
        await script_mod.ask_gemini(prompt, schema, label, images=images)
    return script_mod.parse_json(raw)


async def printed_offset(path: str, n_pages: int, log: Log = logging.info, ask: Ask | None = None) -> int | None:
    """Lệch = trang PDF - trang in (theo trung vị vài trang mẫu). Có lớp chữ: đọc số ở cuối trang; không: hỏi Gemini."""
    ks = sorted({min(n_pages - 1, max(0, round(n_pages * (i + 1) / (SAMPLE_PAGES + 1)))) for i in range(SAMPLE_PAGES)})
    diffs: list[int] = []
    if pdf.has_text_layer(path):
        import re
        for k in ks:
            txt = pdf.page_text(path, k).strip().split("\n")
            cands = [ln.strip() for ln in (txt[:3] + txt[-3:]) if re.fullmatch(r"\d{1,3}", ln.strip())]
            if cands:
                diffs.append((k + 1) - int(cands[-1]))
    if not diffs:
        with tempfile.TemporaryDirectory(prefix="edu_pg_") as td:
            paths = pdf.render_pages(path, ks, td, max_side=1000)
            d = await _ask(prompts.printed_prompt() + "\nNhãn: " + ", ".join(f"Trang PDF {k + 1}" for k in ks),
                           prompts.gemini_schema(prompts.PRINTED_SCHEMA), "Trang PDF", _images(paths), ask)
        for item in d.get("pages") or []:
            try:
                k = int(str(item.get("label") or "").split()[-1])
                pp = int(item.get("printed_page") or 0)
            except (ValueError, IndexError):
                continue
            if pp > 0:
                diffs.append(k - pp)
    if not diffs:
        return None
    off = int(statistics.median(diffs))
    log(f"Video học: trang PDF = trang in + {off}")
    return off


async def scan_toc(slug: str, log: Log = logging.info, ask: Ask | None = None) -> dict:
    """Đọc mục lục bằng Gemini (sách scan, hoặc lớp chữ không tìm được «Bài n»), lưu vào meta của sách."""
    meta = pdf.load_meta(slug)
    if not meta:
        raise RuntimeError(f"không có sách «{slug}» trong kho")
    path = pdf.pdf_path(slug)
    n = int(meta.get("pages") or pdf.page_count(path))
    ks = sorted(set(list(range(0, min(TOC_HEAD, n))) + list(range(max(0, n - TOC_TAIL), n))))
    log(f"Video học: đọc mục lục «{meta.get('title')}» ({len(ks)} trang)")
    with tempfile.TemporaryDirectory(prefix="edu_toc_") as td:
        paths = pdf.render_pages(path, ks, td, max_side=1200)
        d = await _ask(prompts.toc_prompt(meta.get("title") or slug), prompts.gemini_schema(prompts.TOC_SCHEMA), "Trang",
                       _images(paths), ask)
    off = await printed_offset(path, n, log, ask)
    if off is None:
        off = 0
        log("Video học: không đọc được số trang in, coi trang in = trang PDF")
    lessons = []
    seen: set[int] = set()
    for x in d.get("lessons") or []:
        try:
            no, pp = int(x.get("no")), int(x.get("printed_page"))
        except (TypeError, ValueError):
            continue
        k = pp + off - 1
        if no in seen or not 0 <= k < n:
            continue
        seen.add(no)
        lessons.append({"no": no, "title": " ".join(str(x.get("title") or "").split())[:120], "page": k, "printed": pp})
    if not lessons:
        raise RuntimeError("Gemini không tìm thấy bài nào trong mục lục — sách có mục lục ở các trang đầu / cuối không?")
    meta["lessons"] = pdf.with_ranges(lessons, n)
    meta["offset"] = off
    meta["toc_source"] = "gemini"
    pdf.save_meta(slug, meta)
    log(f"Video học: mục lục {len(lessons)} bài")
    return meta


async def lesson(slug: str, no: int, log: Log = logging.info, ask: Ask | None = None, force: bool = False) -> dict:
    """lesson.json của bài `no` (cache theo hash sách + số bài). Thêm: book, slug, pdf_pages (1-based), read_model."""
    meta = pdf.load_meta(slug)
    if not meta:
        raise RuntimeError(f"không có sách «{slug}» trong kho")
    if not force:
        c = cached(meta, no)
        if c:
            return c
    ls = pdf.lesson_of(meta, no)
    if not ls:
        raise RuntimeError(f"sách «{meta.get('title')}» chưa có bài {no} trong mục lục (quét mục lục trước)")
    path = pdf.pdf_path(slug)
    if not os.path.isfile(path):
        raise RuntimeError(f"thiếu file PDF của sách «{slug}» (tải lên lại)")
    ks = list(range(int(ls["page"]), int(ls.get("page_to", ls["page"])) + 1))
    pages_1 = [k + 1 for k in ks]
    log(f"Video học: Gemini đọc bài {no} «{ls.get('title')}» ({len(ks)} trang)")
    with tempfile.TemporaryDirectory(prefix="edu_les_") as td:
        paths = pdf.render_pages(path, ks, td)
        prompt = prompts.lesson_prompt(meta.get("title") or slug, no, pages_1)
        d = await _ask(prompt, prompts.gemini_schema(prompts.LESSON_SCHEMA, prompts.LESSON_ORDER), "Trang", _images(paths), ask)
    out = _normalize(d, meta, slug, no, pages_1, ls)
    os.makedirs(CACHE_DIR, exist_ok=True)
    tmp = cache_path(meta, no) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, cache_path(meta, no))
    return out


def _normalize(d: dict, meta: dict, slug: str, no: int, pages_1: list[int], ls: dict) -> dict:
    def s(x: object, n: int = 2000) -> str:
        return " ".join(str(x or "").split())[:n]

    def pg(x: object) -> int:
        try:
            k = int(str(x))
        except (TypeError, ValueError):
            return pages_1[0]
        return k if k in pages_1 else min(pages_1, key=lambda p: abs(p - k))
    ideas: list[dict] = []
    out: dict[str, Any] = {"book": s(meta.get("title") or slug, 120), "slug": slug, "no": int(no), "title": s(d.get("title") or ls.get("title"), 160),
           "summary": s(d.get("summary"), 800), "pdf_pages": pages_1, "read_model": script_mod.model(),
           "sections": [{"heading": s(x.get("heading"), 160), "page": pg(x.get("page")), "text": s(x.get("text"), 1200)}
                        for x in d.get("sections") or [] if isinstance(x, dict)][:12],
           "facts": [{"text": s(x.get("text"), 300), "page": pg(x.get("page")), "kind": s(x.get("kind"), 20) or "other"}
                     for x in d.get("facts") or [] if isinstance(x, dict) and s(x.get("text"))][:40],
           "figures": [{"page": pg(x.get("page")), "caption": s(x.get("caption"), 200), "content": s(x.get("content"), 600)}
                       for x in d.get("figures") or [] if isinstance(x, dict)][:20],
           "terms": [{"term": s(x.get("term"), 60), "meaning": s(x.get("meaning"), 300), "page": pg(x.get("page"))}
                     for x in d.get("terms") or [] if isinstance(x, dict) and s(x.get("term"))][:20],
           "questions": [{"text": s(x.get("text"), 300), "page": pg(x.get("page"))}
                         for x in d.get("questions") or [] if isinstance(x, dict) and s(x.get("text"))][:20],
           "numbers": [s(x, 40) for x in d.get("numbers") or [] if s(x)][:80],
           "ideas": ideas}
    for x in d.get("ideas") or []:
        if not isinstance(x, dict) or not s(x.get("title")):
            continue
        ps = sorted({pg(p) for p in (x.get("pages") or []) if str(p).strip()}) or [pages_1[0]]
        ideas.append({"title": s(x.get("title"), 100), "hook": s(x.get("hook"), 200), "concept": s(x.get("concept"), 400),
                      "pages": ps})
    if not ideas:
        ideas.append({"title": out["title"], "hook": "", "concept": out["summary"], "pages": pages_1})
    return out
