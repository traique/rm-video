"""Lời nhắc và schema JSON cho Gemini: đọc mục lục, đọc một bài thành lesson.json, viết kịch bản theo kho mẫu cảnh.

Model KHÔNG vẽ tự do: chỉ chọn mẫu cảnh (TEMPLATES) và điền dữ liệu ngắn; hình do scene.html vẽ từ dữ liệu đó, ảnh minh
hoạ (image_en) do FLUX vẽ. Mọi cảnh phải ghi trang nguồn (số trang theo file PDF, đúng nhãn ảnh gửi đi)."""
from __future__ import annotations

import copy
from typing import Any

TEMPLATES = ("hook", "figure", "diagram", "steps", "list", "compare", "chart", "term", "quiz", "bigfact", "end")
IMAGE_TEMPLATES = ("hook", "figure", "diagram")       # cảnh có ảnh FLUX làm nền / vật trung tâm
MIN_SCENES, MAX_SCENES = 5, 10
WORDS_MIN, WORDS_MAX = 130, 240                        # ~3,2 chữ/giây VieNeu -> 45-80 giây lời
SCENE_WORDS_MIN, SCENE_WORDS_MAX = 6, 60
_DROP = {"minLength", "maxLength", "additionalProperties"}

# Phong cách ảnh (03/12: theo mẫu video «làng nghề debug» rất được xem): mô hình 3D đồ chơi kiểu voxel / diorama, ánh sáng
# ấm. Hình khối tròn trịa che được lỗi tay / mặt của model ảnh, đồng nhất giữa các cảnh, nhìn «sống» hơn vẽ phẳng.
STYLE_EN = ("cute voxel 3D diorama render, blocky toy-like characters and objects, miniature scene, soft rounded blocks, "
            "warm cinematic lighting, pastel bright colors, clean simple background, centered subject, vertical 9:16, "
            "no text, no letters, no watermark")


def gemini_schema(schema: dict, ordering: list[str] | None = None) -> dict:
    """Schema -> dạng Gemini nhận (bỏ minLength/maxLength/additionalProperties, đệ quy); propertyOrdering tuỳ chọn."""
    def clean(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: clean(v) for k, v in node.items() if k not in _DROP}
        if isinstance(node, list):
            return [clean(x) for x in node]
        return node
    out = clean(copy.deepcopy(schema))
    if ordering:
        out["propertyOrdering"] = ordering
    return out


# ---------------- mục lục ----------------

TOC_SCHEMA = {
    "type": "object",
    "properties": {
        "lessons": {"type": "array", "items": {"type": "object", "properties": {
            "no": {"type": "integer"}, "title": {"type": "string"}, "printed_page": {"type": "integer"}},
            "required": ["no", "title", "printed_page"]}},
    },
    "required": ["lessons"],
}

PRINTED_SCHEMA = {
    "type": "object",
    "properties": {"pages": {"type": "array", "items": {"type": "object", "properties": {
        "label": {"type": "string"}, "printed_page": {"type": "integer"}}, "required": ["label", "printed_page"]}}},
    "required": ["pages"],
}


def toc_prompt(book_title: str) -> str:
    return (f"Đây là các trang MỤC LỤC (và vài trang đầu / cuối) của sách giáo khoa «{book_title}». Liệt kê mọi BÀI học "
            "trong mục lục: số bài (no), tên bài (title, đúng chữ trong sách), và số trang IN trên sách (printed_page) nơi bài "
            "bắt đầu. Bỏ qua các mục không phải bài học (Lời nói đầu, Ôn tập chủ đề, Bảng thuật ngữ, Mục lục). Nếu sách chia "
            "theo chủ đề thì vẫn chỉ liệt kê các bài. Trả về JSON đúng schema.")


def printed_prompt() -> str:
    return ("Mỗi ảnh là một trang sách, có nhãn «Trang PDF k». Với MỖI ảnh, đọc SỐ TRANG IN trên sách (thường ở góc dưới hoặc "
            "mép ngoài trang) và trả về {label: nhãn ảnh, printed_page: số trang in}. Không đọc được thì printed_page = 0. JSON.")


# ---------------- đọc một bài ----------------

LESSON_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "no": {"type": "integer"},
        "summary": {"type": "string"},
        "sections": {"type": "array", "items": {"type": "object", "properties": {
            "heading": {"type": "string"}, "page": {"type": "integer"}, "text": {"type": "string"}},
            "required": ["heading", "page", "text"]}},
        "facts": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "page": {"type": "integer"},
            "kind": {"type": "string", "enum": ["number", "process", "definition", "example", "comparison", "cause", "other"]}},
            "required": ["text", "page", "kind"]}},
        "figures": {"type": "array", "items": {"type": "object", "properties": {
            "page": {"type": "integer"}, "caption": {"type": "string"}, "content": {"type": "string"}},
            "required": ["page", "caption", "content"]}},
        "terms": {"type": "array", "items": {"type": "object", "properties": {
            "term": {"type": "string"}, "meaning": {"type": "string"}, "page": {"type": "integer"}},
            "required": ["term", "meaning", "page"]}},
        "questions": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "page": {"type": "integer"}}, "required": ["text", "page"]}},
        "numbers": {"type": "array", "items": {"type": "string"}},
        "ideas": {"type": "array", "items": {"type": "object", "properties": {
            "title": {"type": "string"}, "hook": {"type": "string"}, "concept": {"type": "string"},
            "pages": {"type": "array", "items": {"type": "integer"}}}, "required": ["title", "hook", "concept", "pages"]}},
    },
    "required": ["title", "no", "summary", "sections", "facts", "figures", "terms", "questions", "numbers", "ideas"],
}
LESSON_ORDER = ["title", "no", "summary", "sections", "facts", "figures", "terms", "questions", "numbers", "ideas"]


def lesson_prompt(book_title: str, no: int, pages: list[int]) -> str:
    pg = ", ".join(str(p) for p in pages)
    return (f"Đây là các trang {pg} (số trang theo file PDF, đúng nhãn «Trang k» kèm mỗi ảnh) của sách giáo khoa «{book_title}», "
            f"bài {no}. Hãy đọc KỸ toàn bộ chữ, hình, bảng, sơ đồ trong các trang này và trả về JSON đúng schema:\n"
            "- title: tên bài đúng chữ trong sách; summary: 2-3 câu tóm tắt nội dung chính.\n"
            "- sections: từng mục của bài (heading đúng chữ sách, page = trang PDF có mục đó, text = nội dung mục viết lại "
            "ĐẦY ĐỦ Ý và SÁT CHỮ SÁCH, giữ nguyên mọi số liệu, tên gọi, thuật ngữ; tối đa 900 ký tự mỗi mục).\n"
            "- facts: các ý kiến thức riêng lẻ có thể dùng làm một câu trong video (mỗi ý một câu ngắn, đúng chữ sách), "
            "kind: number (có số liệu) | process (các bước / quá trình) | definition | example | comparison | cause | other.\n"
            "- figures: từng hình / sơ đồ / bảng: caption đúng chữ sách và content = mô tả hình cho người không nhìn thấy "
            "(hình vẽ gì, mũi tên chỉ gì, bảng có cột gì, số liệu gì).\n"
            "- terms: thuật ngữ / từ khoá được in đậm hoặc giải nghĩa trong bài, kèm nghĩa theo sách.\n"
            "- questions: câu hỏi / hoạt động / bài tập trong bài (đúng chữ sách).\n"
            "- numbers: MỌI con số, năm, số liệu, đơn vị xuất hiện trong bài (dạng chuỗi như trong sách: «100 °C», «3 lần»).\n"
            "- ideas: 3-4 ý làm video ngắn 60-80 giây, mỗi ý MỘT khái niệm / hiện tượng / quá trình trong bài mà học sinh "
            "lớp 5 thấy thú vị (title ngắn, hook = câu hỏi gây tò mò 1 câu, concept = ý chính 1-2 câu, pages = trang "
            "chứa nội dung đó). Không bịa nội dung ngoài các trang đã cho.\n"
            "Chỉ dùng chữ tiếng Việt có dấu đầy đủ.")


# ---------------- kịch bản ----------------

SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "scenes": {"type": "array", "items": {"type": "object", "properties": {
            "template": {"type": "string", "enum": list(TEMPLATES)},
            "title": {"type": "string"},
            "narration": {"type": "string"},
            "items": {"type": "array", "items": {"type": "string"}},
            "pairs": {"type": "array", "items": {"type": "object", "properties": {
                "k": {"type": "string"}, "v": {"type": "string"}}, "required": ["k", "v"]}},
            "image_en": {"type": "string"},
            "answer": {"type": "integer"},
            "pages": {"type": "array", "items": {"type": "integer"}},
        }, "required": ["template", "title", "narration", "items", "pairs", "image_en", "answer", "pages"]}},
        "description": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "scenes", "description", "hashtags"],
}
SCRIPT_ORDER = ["title", "scenes", "description", "hashtags"]

TEMPLATE_GUIDE = """Kho mẫu cảnh (template) và dữ liệu mỗi mẫu cần:
- hook: CẢNH ĐẦU TIÊN, bắt buộc. title = chữ to trên màn (3-7 chữ, gây tò mò, có thể là câu hỏi), narration = câu móc 1-2 câu
  đọc ngay giây đầu, image_en = ảnh nền minh hoạ (mô tả bằng tiếng Anh, vật thể / hiện tượng cụ thể, không chữ).
- figure: ảnh minh hoạ toàn khung + chú thích ngắn (title). image_en bắt buộc. Dùng cho hiện tượng, sự vật cần «thấy».
- diagram: một vật / hệ thống ở giữa (image_en: vật đó, nền trơn) + 3-6 nhãn bộ phận / yếu tố xung quanh (items, mỗi nhãn 1-4 chữ).
- steps: quá trình / các bước (title + items 3-6 bước, mỗi bước ≤ 8 chữ) — mũi tên nối, hiện lần lượt theo lời.
- list: 2-5 ý chính ngắn (items, mỗi ý ≤ 9 chữ), title là chủ đề.
- compare: so sánh 2 thứ: items = [tên cột trái, tên cột phải] (đúng 2), pairs = 2-5 hàng, k = ô cột trái, v = ô cột phải
  (mỗi ô ≤ 6 chữ), title = tiêu chí / chủ đề so sánh.
- chart: biểu đồ cột từ số liệu trong sách: pairs = 2-6 cột, k = nhãn, v = CON SỐ (chỉ số, đơn vị để ở title).
- term: 1-3 thẻ thuật ngữ: pairs k = thuật ngữ, v = nghĩa ngắn theo sách (≤ 14 chữ).
- quiz: câu hỏi ôn (title = câu hỏi ≤ 14 chữ, items = 3 phương án ngắn, answer = chỉ số phương án đúng tính từ 0);
  narration đọc câu hỏi, dừng, rồi nói đáp án ở nửa sau.
- bigfact: một con số / sự thật nổi bật: title = con số kèm đơn vị hoặc 2-4 chữ («100 °C»), items = [1 câu giải thích ≤ 12 chữ].
- end: cảnh cuối (tuỳ chọn): title = câu chốt gợi mở ≤ 8 chữ, items = 2-3 từ khoá vừa học; narration ≤ 2 câu, KHÔNG kêu
  gọi đăng ký / theo dõi / like.
Trường không dùng của mẫu để rỗng ([] / "" / 0). Mỗi cảnh ghi pages = các trang PDF chứa nội dung cảnh đó."""


def script_prompt(lesson: dict, idea: dict, channel: dict, feedback: list[str] | None = None,
                  previous: dict | None = None) -> str:
    import json
    src = {k: lesson.get(k) for k in ("title", "no", "summary", "sections", "facts", "figures", "terms", "questions", "numbers")}
    name = channel.get("name") or "kênh"
    head = (f"Bạn viết kịch bản video ngắn dọc 9:16, 60-80 giây cho kênh «{name}»: học sinh lớp 5 (10-11 tuổi) xem trên điện "
            "thoại, giọng miền Nam tự nhiên, thân thiện, như thầy cô kể chuyện khoa học. Video phải BÁM SÁT SÁCH GIÁO KHOA: "
            "chỉ dùng kiến thức, số liệu, thuật ngữ có trong NỘI DUNG BÀI dưới đây (JSON), không thêm kiến thức ngoài sách, "
            "không bình luận, không nói «theo sách». Dùng đúng thuật ngữ của sách.\n\n")
    body = (f"NỘI DUNG BÀI (từ sách «{lesson.get('book') or ''}», bài {lesson.get('no')}):\n{json.dumps(src, ensure_ascii=False)}\n\n"
            f"Ý VIDEO HÔM NAY: «{idea.get('title')}» — {idea.get('concept')} (gợi ý móc: {idea.get('hook')}; trang "
            f"{', '.join(str(p) for p in idea.get('pages') or [])}). Chỉ xoay quanh ý này, không kể cả bài.\n\n"
            f"{TEMPLATE_GUIDE}\n\n"
            f"Yêu cầu:\n- {MIN_SCENES}-{MAX_SCENES - 1} cảnh, cảnh 1 là hook. Xen kẽ mẫu (không 2 cảnh liền cùng mẫu, trừ figure), "
            "có ít nhất 1 cảnh hình do mã vẽ (steps / list / compare / chart / diagram / bigfact) và 1-3 cảnh ảnh (figure / diagram).\n"
            f"- Tổng lời {WORDS_MIN}-{WORDS_MAX} chữ; mỗi cảnh {SCENE_WORDS_MIN}-{SCENE_WORDS_MAX} chữ, câu ngắn, dễ đọc to; "
            "lời cảnh nào nói đúng thứ hiện trên hình cảnh đó (các bước, nhãn, số liệu) theo đúng thứ tự.\n"
            "- Số liệu, đơn vị, tên gọi chép ĐÚNG như trong nội dung bài; không có số nào ngoài bài (trừ số đếm 1-10).\n"
            "- image_en: tiếng Anh, tả vật / cảnh CỤ THỂ, không chữ trong ảnh, không người thật nổi tiếng; nhất quán phong "
            "cách minh hoạ phẳng cho trẻ em.\n"
            "- description: 2-3 câu mô tả bài đăng + câu «Nội dung bám theo SGK <tên sách>, bài <số>»; hashtags: 4-6 thẻ "
            "không dấu (không có #).\n"
            "- Không kêu gọi đăng ký / theo dõi / like / bình luận; không «các em» quá nhiều (xưng «mình», gọi «bạn»).\n"
            "Chỉ dùng chữ tiếng Việt có dấu đầy đủ. Trả về JSON đúng schema.")
    tail = ""
    if feedback:
        tail += "\n\nBản trước CHƯA ĐẠT, lý do:\n- " + "\n- ".join(feedback) + "\nViết lại bản mới sửa đúng các lỗi trên."
        if previous:
            tail += "\n\nBản trước (để sửa, không chép nguyên):\n" + json.dumps(previous, ensure_ascii=False)[:6000]
    return head + body + tail


def image_prompt(scene: dict) -> str:
    """Prompt FLUX cho cảnh có ảnh: mô tả model + khối phong cách cố định (T5 chỉ đọc 256 token: giữ ngắn)."""
    desc = " ".join(str(scene.get("image_en") or "").split())[:300]
    if scene.get("template") == "diagram":
        desc = desc + ", single object centered on plain light background, large and clear"
    return f"{desc}. {STYLE_EN}"
