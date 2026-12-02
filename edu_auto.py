"""📚 Video học từ SGK (1.14.0): kho sách, bộ nhớ video đã làm (ý nào của bài nào), tạo job «làm 1 video ngay», nhạc nền.

Giai đoạn mẫu (docs/KE_HOACH_SGK_VIDEO.md): làm tay từng video bằng nút / lệnh, soát rồi mới bật tự động đăng kênh riêng
(vòng lịch + token kênh riêng làm ở bước sau, theo mẫu kids_auto). Trạng thái: edu_auto.json cạnh bot."""
from __future__ import annotations

import json
import logging
import os
import random
import threading
import time
from typing import Any

import config
from rmvideo.edu import pdf

BASE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.environ.get("EDU_STATE") or os.path.join(BASE, "edu_auto.json")
BGM_DIR = os.path.join(BASE, "assets", "edu_bgm")
AUDIO_EXTS = (".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac")
KEEP = 500
_LOCK = threading.Lock()


def channel() -> dict:
    return {"name": config.EDU_CHANNEL_NAME, "tagline": config.EDU_TAGLINE, "hashtags": config.EDU_HASHTAGS}


def load_state(path: str | None = None) -> dict:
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
        logging.error("edu_auto.json hỏng (%s), đã đổi tên thành .bad", e)
        st = {}
    st.setdefault("videos", [])
    return st


def save_state(st: dict, path: str | None = None) -> None:
    path = path or STATE_FILE
    st["videos"] = st["videos"][-KEEP:]
    tmp = f"{path}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def used_ideas(st: dict, slug: str, no: int) -> list[str]:
    return [v.get("idea") or "" for v in st["videos"] if v.get("book") == slug and int(v.get("lesson") or 0) == int(no)]


def pick_idea(lesson: dict, used: list[str], want: int | None = None, rnd: random.Random | None = None) -> tuple[int, dict]:
    """Chỉ số + ý video: ý người dùng chọn (want), không thì ý CHƯA làm của bài (ngẫu nhiên), hết thì xoay lại từ đầu."""
    ideas = lesson.get("ideas") or [{"title": lesson.get("title"), "concept": lesson.get("summary"), "pages": lesson.get("pdf_pages")}]
    if want is not None and 0 <= want < len(ideas):
        return want, ideas[want]
    fresh = [i for i, x in enumerate(ideas) if (x.get("title") or "") not in used]
    rnd = rnd or random.Random()
    i = rnd.choice(fresh) if fresh else rnd.randrange(len(ideas))
    return i, ideas[i]


def remember(job: Any, brief: dict, script: dict, lesson: dict) -> None:
    with _LOCK:
        st = load_state()
        hit = next((v for v in reversed(st["videos"]) if v.get("job") == job.id), None)
        if hit is None:
            hit = {"job": job.id, "created_at": time.time()}
            st["videos"].append(hit)
        hit.update({"book": brief.get("book"), "lesson": int(brief.get("lesson") or 0), "idea": brief.get("idea_title") or "",
                    "title": script.get("title") or "", "lesson_title": lesson.get("title") or ""})
        save_state(st)


def make_now(slug: str, no: int, idea: int | None = None, source: str = "web", chat_id: int = 0):
    """Tạo MỘT job video học ngay (không tự đăng). Trả Job; hàng đợi đầy thì ném QueueFull."""
    from rmvideo.app import job_factory
    from state import queue
    meta = pdf.load_meta(slug)
    if not meta:
        raise RuntimeError(f"không có sách «{slug}» trong kho (tải PDF lên ở mục 📚 Video học)")
    ls = pdf.lesson_of(meta, no)
    if not ls:
        raise RuntimeError(f"sách «{meta.get('title')}» chưa có bài {no} trong mục lục (bấm «Quét mục lục» trước)")
    brief = {"book": slug, "lesson": int(no), "idea": idea, "seed": random.randrange(1, 10**6)}
    job = job_factory.edu(brief=brief, source=source, chat_id=chat_id or config.admin_chat_id() or 0,
                          title_hint=f"{meta.get('title')} — bài {no}: {ls.get('title') or ''}")
    queue.put(job)
    return job


def music_items() -> list:
    try:
        files = sorted(f for f in os.listdir(BGM_DIR) if f.lower().endswith(AUDIO_EXTS))
    except OSError:
        files = []
    return [{"key": "file:" + f, "name": f, "path": os.path.join(BGM_DIR, f)} for f in files]


def pick_music(rnd: random.Random | None = None) -> dict | None:
    """Nhạc nền: một file trong assets/edu_bgm/ (EDU_BGM=files), Kaggle lấy qua PUBLIC_URL; off / không có file = không nhạc."""
    if (config.EDU_BGM or "files").strip().lower() == "off":
        return None
    items = music_items()
    if not items:
        return None
    import kaggle_worker
    it = (rnd or random.Random()).choice(items)
    if not kaggle_worker.can_ref(it["path"]):
        logging.warning("Video học: có nhạc nền nhưng chưa đặt PUBLIC_URL nên Kaggle không lấy được, dựng không nhạc")
        return None
    return {**kaggle_worker.ref(it["path"], kind="audio"), "title": it["name"]}


def status_text() -> str:
    st = load_state()
    bks = pdf.books()
    lines = [f"📚 Video học «{config.EDU_CHANNEL_NAME}»: giai đoạn làm MẪU (bấm «Làm 1 video» với từng bài, soát video rồi "
             "mới bật tự động đăng kênh riêng — bước sau)",
             f"Model đọc / viết: {config.EDU_GEMINI_MODEL} | giọng: {config.EDU_VOICE} | ảnh minh hoạ: {config.EDU_IMAGE_MODEL} "
             f"| nhạc nền: {len(music_items())} bài"]
    if not bks:
        lines.append("Chưa có sách: tải PDF sách giáo khoa lên (ví dụ Khoa học 5 — Kết nối tri thức).")
    for b in bks:
        n = len(b.get("lessons") or [])
        lines.append(f"  • «{b.get('title')}» ({b.get('slug')}): {b.get('pages')} trang, "
                     + (f"{n} bài (mục lục: {b.get('toc_source')})" if n else "CHƯA có mục lục — bấm «Quét mục lục»")
                     + ("" if b.get("has_pdf") else " — THIẾU file PDF, tải lên lại"))
    lines.append(f"Đã làm {len(st['videos'])} video.")
    for v in st["videos"][-6:][::-1]:
        lines.append(f"  #{v.get('job')} {v.get('book')} bài {v.get('lesson')}: {v.get('title') or v.get('idea') or '(đang làm)'}")
    return "\n".join(lines)
