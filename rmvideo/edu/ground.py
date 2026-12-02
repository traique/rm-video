"""Bộ kiểm «bám sách» bằng mã — không tin model: mọi số trong lời / hình phải có trong bài, mọi cảnh phải ghi trang nguồn
nằm trong bài, mẫu cảnh đúng dữ liệu, độ dài lời vừa 60-80 giây, không kêu gọi đăng ký. Trả danh sách lỗi (rỗng = đạt);
blocking() = lỗi chặn không chấp nhận dù hết lượt viết lại."""
from __future__ import annotations

import re
from typing import Any
from collections.abc import Iterable

from rmvideo.edu import prompts

_NUM_RX = re.compile(r"\d+(?:[.,]\d+)*")
SMALL_OK = {str(i) for i in range(0, 11)}        # số đếm nhỏ («3 bước», «2 cột») không cần có trong sách
CTA_RX = re.compile(r"đăng k[ýi]|theo dõi kênh|nhấn like|bấm like|like và|subscribe|chuông thông báo|follow", re.IGNORECASE)
_ASCII_WORD = re.compile(r"^[A-Za-z]+$")


def numbers_in(text: str) -> set[str]:
    """Các số trong chữ, chuẩn hoá: «1.000» -> «1000», «37,5» -> «37.5»."""
    out = set()
    for m in _NUM_RX.finditer(text or ""):
        s = m.group(0)
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):        # 1.000.000 kiểu Việt
            s = s.replace(".", "")
        s = s.replace(",", ".")
        out.add(s)
    return out


def lesson_numbers(lesson: dict) -> set[str]:
    """Mọi số xuất hiện bất kỳ đâu trong lesson.json (chữ mục, ý, hình, thuật ngữ, câu hỏi, danh sách numbers)."""
    import json
    src = {k: lesson.get(k) for k in ("title", "summary", "sections", "facts", "figures", "terms", "questions", "numbers")}
    return numbers_in(json.dumps(src, ensure_ascii=False))


def lesson_pages(lesson: dict) -> set[int]:
    return {int(p) for p in lesson.get("pdf_pages") or [] if str(p).isdigit() or isinstance(p, int)}


def word_count(text: str) -> int:
    return len([w for w in (text or "").split() if w.strip(".,;:!?…«»\"()")])


def scene_texts(sc: dict) -> list[str]:
    """Mọi chữ hiện trên hình của một cảnh (tiêu đề, mục, cặp) — để soát số liệu."""
    out = [str(sc.get("title") or "")] + [str(x) for x in sc.get("items") or []]
    for p in sc.get("pairs") or []:
        out += [str(p.get("k") or ""), str(p.get("v") or "")]
    return out


def is_english(text: str, min_words: int = 4) -> bool:
    words = [w.strip(".,;:!?«»\"()") for w in (text or "").split()]
    words = [w for w in words if w]
    if len(words) < min_words:
        return False
    ascii_words = sum(1 for w in words if _ASCII_WORD.match(w) and len(w) > 2)
    return ascii_words / len(words) > 0.6


def normalize(script: dict) -> dict:
    """Dọn dữ liệu model trả: cắt khoảng trắng, bỏ mục rỗng, ép kiểu, cắt số cảnh / mục quá dài."""
    out: dict[str, Any] = {"title": " ".join(str(script.get("title") or "").split())[:120], "scenes": [],
           "description": " ".join(str(script.get("description") or "").split())[:900],
           "hashtags": [re.sub(r"[^0-9A-Za-z_]", "", str(h).lstrip("#")) for h in script.get("hashtags") or []][:8]}
    out["hashtags"] = [h for h in out["hashtags"] if h]
    for sc in (script.get("scenes") or [])[:prompts.MAX_SCENES]:
        if not isinstance(sc, dict):
            continue
        t = str(sc.get("template") or "").strip().lower()
        items = [" ".join(str(x).split()) for x in (sc.get("items") or []) if str(x).strip()][:8]
        pairs = [{"k": " ".join(str(p.get("k") or "").split()), "v": " ".join(str(p.get("v") or "").split())}
                 for p in (sc.get("pairs") or []) if isinstance(p, dict) and (str(p.get("k") or "").strip()
                                                                              or str(p.get("v") or "").strip())][:8]
        pages: list[int] = []
        for p in sc.get("pages") or []:
            try:
                pages.append(int(p))
            except (TypeError, ValueError):
                pass
        try:
            answer = int(sc.get("answer") or 0)
        except (TypeError, ValueError):
            answer = 0
        out["scenes"].append({"template": t, "title": " ".join(str(sc.get("title") or "").split())[:120],
                              "narration": " ".join(str(sc.get("narration") or "").split()),
                              "items": items, "pairs": pairs, "image_en": " ".join(str(sc.get("image_en") or "").split())[:400],
                              "answer": answer, "pages": sorted(set(pages))})
    return out


def _tpl_problems(i: int, sc: dict) -> list[str]:
    t, n = sc["template"], i + 1
    items, pairs = sc["items"], sc["pairs"]
    p: list[str] = []
    if t not in prompts.TEMPLATES:
        return [f"cảnh {n}: mẫu «{t}» không có trong kho mẫu"]
    if t in prompts.IMAGE_TEMPLATES and (len(sc["image_en"]) < 12 or not is_english(sc["image_en"], 2)):
        p.append(f"cảnh {n} ({t}): thiếu image_en (mô tả ảnh bằng tiếng Anh)")
    if t == "hook" and not 1 <= len(sc["title"].split()) <= 9:
        p.append(f"cảnh {n} (hook): title là chữ to 3-7 chữ")
    if t == "diagram" and not 3 <= len(items) <= 6:
        p.append(f"cảnh {n} (diagram): cần 3-6 nhãn trong items")
    if t == "steps" and not 3 <= len(items) <= 6:
        p.append(f"cảnh {n} (steps): cần 3-6 bước trong items")
    if t == "list" and not 2 <= len(items) <= 5:
        p.append(f"cảnh {n} (list): cần 2-5 ý trong items")
    if t == "compare":
        if len(items) != 2:
            p.append(f"cảnh {n} (compare): items phải là đúng 2 tên cột")
        if not 2 <= len(pairs) <= 5:
            p.append(f"cảnh {n} (compare): cần 2-5 hàng trong pairs")
    if t == "chart":
        if not 2 <= len(pairs) <= 6:
            p.append(f"cảnh {n} (chart): cần 2-6 cột trong pairs")
        elif any(not re.fullmatch(r"-?\d+(?:[.,]\d+)?", pr["v"].replace(" ", "")) for pr in pairs):
            p.append(f"cảnh {n} (chart): v của mỗi cột phải là con số")
    if t == "term" and not 1 <= len(pairs) <= 3:
        p.append(f"cảnh {n} (term): cần 1-3 thẻ thuật ngữ trong pairs")
    if t == "quiz":
        if not 2 <= len(items) <= 4:
            p.append(f"cảnh {n} (quiz): cần 2-4 phương án trong items")
        elif not 0 <= sc["answer"] < len(items):
            p.append(f"cảnh {n} (quiz): answer phải là chỉ số phương án đúng (0-{len(items) - 1})")
        if not sc["title"]:
            p.append(f"cảnh {n} (quiz): title là câu hỏi")
    if t == "bigfact" and not sc["title"]:
        p.append(f"cảnh {n} (bigfact): title là con số / sự thật nổi bật")
    if t in ("steps", "list", "compare", "chart", "term", "bigfact", "end") and not sc["title"]:
        p.append(f"cảnh {n} ({t}): thiếu title")
    long_items = [x for x in items if len(x.split()) > 12]
    if long_items:
        p.append(f"cảnh {n}: mục quá dài (≤ 12 chữ): «{long_items[0][:60]}»")
    return p


def validate(script: dict, lesson: dict) -> list[str]:
    scenes = script.get("scenes") or []
    p: list[str] = []
    if not prompts.MIN_SCENES <= len(scenes) <= prompts.MAX_SCENES:
        p.append(f"cần {prompts.MIN_SCENES}-{prompts.MAX_SCENES - 1} cảnh, có {len(scenes)}")
    if scenes and scenes[0]["template"] != "hook":
        p.append("cảnh 1 phải là hook")
    if sum(1 for s in scenes[1:] if s["template"] == "hook"):
        p.append("chỉ cảnh 1 là hook")
    if scenes and not any(s["template"] in ("steps", "list", "compare", "chart", "diagram", "bigfact") for s in scenes):
        p.append("cần ít nhất 1 cảnh hình do mã vẽ (steps / list / compare / chart / diagram / bigfact)")
    for i in range(1, len(scenes)):
        if scenes[i]["template"] == scenes[i - 1]["template"] and scenes[i]["template"] not in ("figure",):
            p.append(f"cảnh {i} và {i + 1} cùng mẫu «{scenes[i]['template']}»: xen kẽ mẫu khác")
            break
    total = 0
    allowed = lesson_numbers(lesson) | SMALL_OK
    pages = lesson_pages(lesson)
    for i, sc in enumerate(scenes):
        n = i + 1
        p += _tpl_problems(i, sc)
        w = word_count(sc["narration"])
        total += w
        if not prompts.SCENE_WORDS_MIN <= w <= prompts.SCENE_WORDS_MAX:
            p.append(f"cảnh {n}: lời {w} chữ, cần {prompts.SCENE_WORDS_MIN}-{prompts.SCENE_WORDS_MAX}")
        if is_english(sc["narration"]):
            p.append(f"cảnh {n}: lời phải bằng tiếng Việt")
        if CTA_RX.search(sc["narration"]) or CTA_RX.search(" ".join(scene_texts(sc))):
            p.append(f"cảnh {n}: không kêu gọi đăng ký / theo dõi / like")
        bad = sorted((numbers_in(sc["narration"]) | numbers_in(" ".join(scene_texts(sc)))) - allowed)
        if sc["template"] == "chart":                       # số liệu cột đã soát riêng theo sách (ở trên cùng tập allowed)
            pass
        if bad:
            p.append(f"cảnh {n}: số «{', '.join(bad[:4])}» không có trong bài — chỉ dùng số liệu trong sách")
        if not sc["pages"]:
            p.append(f"cảnh {n}: thiếu pages (trang nguồn)")
        elif pages and not set(sc["pages"]) <= pages:
            p.append(f"cảnh {n}: trang {sorted(set(sc['pages']) - pages)} không thuộc bài (trang {min(pages)}-{max(pages)})")
    if scenes and not prompts.WORDS_MIN <= total <= prompts.WORDS_MAX:
        p.append(f"tổng lời {total} chữ, cần {prompts.WORDS_MIN}-{prompts.WORDS_MAX}")
    if not script.get("title"):
        p.append("thiếu title")
    return p


def blocking(script: dict, lesson: dict) -> list[str]:
    """Lỗi không chấp nhận được dù hết lượt: thiếu / sai mẫu, số ngoài sách, trang ngoài bài, lời quá dài / ngắn hẳn."""
    out = []
    for s in validate(script, lesson):
        if ("không có trong bài" in s or "không thuộc bài" in s or "không có trong kho mẫu" in s or "cần " in s and "cảnh, có" in s
                or "phải là hook" in s or "thiếu image_en" in s or "tiếng Việt" in s):
            out.append(s)
    total = sum(word_count(s["narration"]) for s in script.get("scenes") or [])
    if total and not prompts.WORDS_MIN * 0.75 <= total <= prompts.WORDS_MAX * 1.2:
        out.append(f"tổng lời {total} chữ lệch quá xa")
    return out


def script_text(script: dict) -> str:
    """Kịch bản đọc được cho người soát: từng cảnh = mẫu, chữ trên hình, lời, trang nguồn."""
    lines = []
    for i, sc in enumerate(script.get("scenes") or [], 1):
        on = [sc.get("title") or ""] + list(sc.get("items") or []) + [f"{p['k']}: {p['v']}" for p in sc.get("pairs") or []]
        on = [x for x in on if x]
        lines.append(f"{i}. [{sc.get('template')}] " + " | ".join(on) + (f"  (trang {', '.join(map(str, sc.get('pages') or []))})")
                     + f"\n   🗣 {sc.get('narration')}")
    return "\n".join(lines)


def sources_table(script: dict) -> list[dict]:
    """Bảng truy nguồn: mỗi cảnh -> trang."""
    return [{"scene": i, "template": sc.get("template"), "pages": sc.get("pages") or [], "narration": sc.get("narration")}
            for i, sc in enumerate(script.get("scenes") or [], 1)]


def flatten(items: Iterable) -> list:
    return [x for it in items for x in (it if isinstance(it, (list, tuple)) else [it])]
