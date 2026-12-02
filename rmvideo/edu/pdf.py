"""(Botkeep) Sách giáo khoa PDF: kho sách, cắt bài, render trang thành ảnh JPEG cho Gemini đọc (PyMuPDF).

SGK PDF trôi nổi phần nhiều là bản scan (không có lớp chữ): mục lục và nội dung đều phải đọc từ ẢNH trang (reader.py);
có lớp chữ thì tận dụng để tìm «Bài n» và số trang in, đỡ một lượt Gemini. Không giữ ảnh trang lâu (ổ Botkeep 2 GB):
render vào thư mục tạm lúc cần, chỉ cache lesson.json."""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from typing import Any

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BOOKS_DIR = os.environ.get("EDU_BOOKS") or os.path.join(BASE, "books")
MAX_SIDE = 1400            # cạnh dài ảnh trang gửi Gemini (chữ SGK cỡ 11-12 pt đọc rõ; ~200-350 KB JPEG)
JPEG_Q = 82
MAX_PAGES_PER_LESSON = 10  # một bài SGK tiểu học 3-6 trang; quá là mục lục đọc sai
_LESSON_RX = re.compile(r"^\s*B[ÀA]I\s+(\d{1,2})\b", re.IGNORECASE | re.MULTILINE)


def _fitz() -> Any:
    import pymupdf
    return pymupdf


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFD", (name or "").replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60] or "sach"


def file_hash(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def page_count(path: str) -> int:
    with _fitz().open(path) as doc:
        return int(doc.page_count)


def page_text(path: str, k: int) -> str:
    """Lớp chữ của trang k (0-based); bản scan trả chuỗi rỗng."""
    with _fitz().open(path) as doc:
        if not 0 <= k < doc.page_count:
            return ""
        return doc[k].get_text("text") or ""


def has_text_layer(path: str, sample: int = 6) -> bool:
    """Có lớp chữ thật (≥ 200 ký tự ở ít nhất 2 trong vài trang giữa sách)?"""
    with _fitz().open(path) as doc:
        n = doc.page_count
        if n == 0:
            return False
        ks = sorted({min(n - 1, max(0, round(n * (i + 1) / (sample + 1)))) for i in range(sample)})
        hits = sum(1 for k in ks if len((doc[k].get_text("text") or "").strip()) >= 200)
        return hits >= min(2, len(ks))


def render_page(path: str, k: int, out: str, max_side: int = MAX_SIDE, quality: int = JPEG_Q) -> str:
    """Trang k (0-based) -> JPEG `out`, cạnh dài max_side."""
    fitz = _fitz()
    with fitz.open(path) as doc:
        page = doc[k]
        r = page.rect
        scale = max_side / max(r.width, r.height)
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        pix.save(out, jpg_quality=quality)
    return out


def render_pages(path: str, pages: list[int], out_dir: str, max_side: int = MAX_SIDE) -> list[str]:
    return [render_page(path, k, os.path.join(out_dir, f"page_{k + 1:03d}.jpg"), max_side) for k in pages]


def lessons_from_text(path: str) -> list[dict]:
    """[{no, title, page}] (page 0-based) từ lớp chữ: trang nào mở đầu bằng «BÀI n» là trang đầu bài n. Trang mục lục
    (liệt kê nhiều «Bài n» một trang) bỏ qua. Scan: []."""
    out: list[dict] = []
    seen: set[int] = set()
    with _fitz().open(path) as doc:
        for k in range(doc.page_count):
            txt = (doc[k].get_text("text") or "").strip()
            m = _LESSON_RX.search(txt[:300])
            if not m or len({x.group(1) for x in _LESSON_RX.finditer(txt[:2000])}) > 1:
                continue
            no = int(m.group(1))
            if no in seen:
                continue
            seen.add(no)
            rest = txt[m.end():].strip().split("\n")
            title = next((ln.strip(" .:") for ln in rest if ln.strip()), "")
            out.append({"no": no, "title": title[:120], "page": k})
    return out


def with_ranges(lessons: list[dict], n_pages: int) -> list[dict]:
    """Thêm page_to: tới trước bài kế (tối đa MAX_PAGES_PER_LESSON trang)."""
    ls = sorted(lessons, key=lambda x: x["page"])
    for i, x in enumerate(ls):
        nxt = ls[i + 1]["page"] - 1 if i + 1 < len(ls) else n_pages - 1
        x["page_to"] = min(nxt, x["page"] + MAX_PAGES_PER_LESSON - 1, n_pages - 1)
    return ls


# ---------------- kho sách ----------------

def meta_path(slug: str) -> str:
    return os.path.join(BOOKS_DIR, slug + ".json")


def pdf_path(slug: str) -> str:
    return os.path.join(BOOKS_DIR, slug + ".pdf")


def load_meta(slug: str) -> dict | None:
    try:
        with open(meta_path(slug), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def save_meta(slug: str, meta: dict) -> None:
    os.makedirs(BOOKS_DIR, exist_ok=True)
    tmp = meta_path(slug) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    os.replace(tmp, meta_path(slug))


def books() -> list[dict]:
    """Mọi sách trong kho: meta + có file PDF không."""
    out: list[dict] = []
    try:
        names = sorted(f for f in os.listdir(BOOKS_DIR) if f.endswith(".json"))
    except OSError:
        return out
    for f in names:
        slug = f[:-5]
        m = load_meta(slug)
        if m:
            m = {**m, "slug": slug, "has_pdf": os.path.isfile(pdf_path(slug))}
            out.append(m)
    return out


def add_book(src_path: str, title: str) -> dict:
    """Đưa PDF vào kho: tên sách -> slug, hash, số trang, có lớp chữ không, danh sách bài (nếu có lớp chữ). Mục lục bản
    scan do reader.scan_toc (Gemini) điền sau."""
    slug = slugify(title) or "sach"
    os.makedirs(BOOKS_DIR, exist_ok=True)
    dst = pdf_path(slug)
    if os.path.abspath(src_path) != os.path.abspath(dst):
        os.replace(src_path, dst)
    n = page_count(dst)
    text = has_text_layer(dst)
    lessons = with_ranges(lessons_from_text(dst), n) if text else []
    meta = {"title": title.strip()[:120], "hash": file_hash(dst), "pages": n, "text_layer": text,
            "lessons": lessons, "toc_source": "text" if lessons else ""}
    save_meta(slug, meta)
    return {**meta, "slug": slug}


def lesson_of(meta: dict, no: int) -> dict | None:
    for x in meta.get("lessons") or []:
        if int(x.get("no") or 0) == int(no):
            return x
    return None


def remove_book(slug: str) -> None:
    for p in (pdf_path(slug), meta_path(slug)):
        try:
            os.remove(p)
        except OSError:
            pass
