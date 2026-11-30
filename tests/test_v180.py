"""1.8.0: truyện bé gây cấn hơn — mỗi truyện là MỘT câu hỏi mở (câu móc) giữ bí mật tới cảnh 6-7, giữa truyện nhiều cảnh kết
bằng câu móc, có chỗ bé thấy manh mối trước nhân vật, đáp án bất ngờ mà vẽ được; câu dạy tiếng Anh không chen sau câu móc
và không vào cảnh lộ đáp án (yêu cầu 30/11: «cốt truyện hấp dẫn và gây cấn hơn để giữ chân bé»)."""
import asyncio
import json
import random
from types import SimpleNamespace

import prompt_engine
from rmvideo.kids import pitch, prompts, story, writer

DATA = story.load()


# ---------------- câu móc cuối cảnh ----------------

def test_cliffhanger_detection_and_sentences():
    assert story.cliffhanger("Thỏ Trắng chạy ra đồi. Bỗng có tiếng sột soạt sau bụi hoa…")
    assert story.cliffhanger("Gấu Nâu mở giỏ ra. Ai ngờ trong giỏ trống trơn!")
    assert story.cliffhanger("Mèo Cam hỏi: «Ủa, cái giỏ đâu rồi?»")                 # câu hỏi trong lời thoại cuối cảnh
    assert story.cliffhanger("Sóc Nhỏ nhón chân bước tới. Rầm!")
    assert not story.cliffhanger("Hai bạn cùng ăn bánh, cười vui.")
    assert not story.cliffhanger("Mèo Cam hỏi: «Cái giỏ đâu rồi?» Sóc Nhỏ lắc đầu.")     # câu hỏi giữa cảnh, câu cuối bình thường
    t = "Gấu Nâu nói: «Đi thôi. Nhanh lên!» Thỏ Trắng gật đầu. Bỗng…"
    st = story.sentence_starts(t)
    # không cắt giữa ngoặc thoại, không tách lời thoại khỏi câu dẫn sau ngoặc («…» Thỏ Trắng gật đầu)
    assert [t[i:i + 5] for i in st] == ["Gấu N", "Bỗng…"]
    assert story.last_sentence(t) == "Bỗng…"


def test_teaching_line_goes_before_the_cliffhanger():
    beat = "À, cái giỏ đó tiếng Anh là basket. Bé nói theo nè: basket!"
    out = story.insert_beat("Gấu Nâu ôm cái giỏ. Bỗng có tiếng sột soạt…", beat)
    assert out == f"Gấu Nâu ôm cái giỏ. {beat} Bỗng có tiếng sột soạt…"              # cảnh vẫn kết bằng câu móc
    assert story.insert_beat("Gấu Nâu ôm cái giỏ, cười vui.", beat).endswith(beat)
    q = "Gấu Nâu nói: «Ai lấy cái giỏ vậy ta?»"                                        # một câu duy nhất trong ngoặc: không cắt
    assert story.insert_beat(q, beat) == f"{q} {beat}"


def _scenes(texts):
    return {"scenes": [{"text": t, "characters": ["brown_bear"], "action_en": "Brown Bear looks around"} for t in texts]}


def test_beats_skip_reveal_scene_and_prefer_calm_endings():
    texts = ["Cái giỏ biến mất! Gấu Nâu ngó quanh.", "Gấu Nâu đi tìm.", "Rầm! Ối!", "Gấu Nâu thấy cái giỏ trống. Bỗng…",
             "Gấu Nâu thấy cái giỏ dưới gốc cây, cười vui.", "Cao trào.", "Hoá ra Sóc Nhỏ mượn cái giỏ!", "Kết vui."]
    st = dict(_scenes(texts), reveal_scene=7)
    got = story.add_beats(st, {"words": [{"en": "basket", "vi": "cái giỏ"}]}, DATA)
    assert got == [("basket", 4)]                                    # cảnh 4 kết bằng câu móc, cảnh 7 lộ đáp án -> cảnh 5
    st2 = dict(_scenes(texts), reveal_scene=5)
    got2 = story.add_beats(st2, {"words": [{"en": "basket", "vi": "cái giỏ"}]}, DATA)
    assert got2[0][1] != 4 and got2[0][1] not in story.EARLY_SCENES


# ---------------- bộ kiểm độ cuốn ----------------

def _story(**kw):
    texts = ["Cái giỏ của Gấu Nâu biến mất! Bỗng có tiếng sột soạt…", "Gấu Nâu chạy ra vườn tìm.",
             "Gấu Nâu thấy dấu chân nhỏ. Dấu chân của ai vậy?", "Gấu Nâu gặp Thỏ Trắng.", "Hai bạn tìm khắp đồi.",
             "Gấu Nâu ngồi xuống thở dài.", "Hoá ra Sóc Nhỏ mượn giỏ để hái dâu tặng Gấu Nâu!", "Ba bạn cùng ăn dâu, cười vui."]
    return {"scenes": [{"text": t} for t in texts], "answer_vi": "Sóc Nhỏ mượn giỏ", "reveal_scene": 7, **kw}


def test_suspense_problems():
    texts = [s["text"] for s in _story()["scenes"]]
    assert story.suspense_problems(_story(), texts) == []
    early = story.suspense_problems(_story(reveal_scene=4), texts)
    assert any("giữ bí mật tới cảnh 6" in p for p in early)
    miss = story.suspense_problems(_story(answer_vi="cơn gió"), texts)
    assert any("phải được nói rõ ở cảnh 7" in p for p in miss)
    animal = story.suspense_problems(_story(answer_vi="chú nhím con"), texts)
    assert any("không vẽ được" in p for p in animal)
    flat = [t.rstrip("…?").replace("Bỗng có tiếng sột soạt", "Gấu Nâu buồn").replace("Dấu chân của ai vậy", "Gấu Nâu đi")
            + "." for t in texts]
    assert any("câu móc" in p for p in story.suspense_problems(_story(), flat))
    old = {"scenes": _story()["scenes"]}                             # bản cũ / Qwen không ghi đáp án: chỉ xét câu móc cuối cảnh
    assert story.suspense_problems(old, texts) == []
    n = story.normalize({"title": "x", "hook": "Ai lấy giỏ?", "answer_vi": " «Sóc Nhỏ mượn giỏ!» ", "reveal_scene": "7",
                         "scenes": []}, DATA)
    assert n["answer_vi"] == "Sóc Nhỏ mượn giỏ" and n["reveal_scene"] == 7
    assert story.normalize({"reveal_scene": "bảy"}, DATA)["reveal_scene"] is None


def test_memory_remembers_answers():
    lines = story.recent_lines([{"created_at": 1, "title": "Ai lấy giỏ?", "premise": "Giỏ biến mất.", "answer": "Sóc Nhỏ"}])
    assert lines == ["Ai lấy giỏ? — Giỏ biến mất. (đáp án: Sóc Nhỏ)"]


def test_remember_done_stores_answer(monkeypatch, tmp_path):
    import kids_auto
    monkeypatch.setattr(kids_auto, "STATE_FILE", str(tmp_path / "kids_auto.json"), raising=False)
    st = {"stories": [], "parked": []}
    monkeypatch.setattr(kids_auto, "load_state", lambda: st)
    monkeypatch.setattr(kids_auto, "save_state", lambda s: None)
    kids_auto.remember_done(SimpleNamespace(id=3), {"words": []}, {"title": "T", "answer_vi": "Sóc Nhỏ mượn giỏ", "scenes": []})
    assert st["stories"][-1]["answer"] == "Sóc Nhỏ mượn giỏ"


# ---------------- lời nhắc + schema ----------------

def test_prompt_has_suspense_skeleton_and_fields():
    brief = story.pick(DATA, [], random.Random(1))
    brief["pitch"] = {"title": "Ai lấy giỏ?", "premise": "Giỏ biến mất.", "question": "Ai lấy chiếc giỏ của Gấu Nâu?",
                      "answer": "Sóc Nhỏ mượn giỏ", "peek": "cái đuôi vàng ló sau bụi"}
    u = prompts.user_prompt(brief, DATA)
    assert "BỘ XƯƠNG HỒI HỘP" in u and "LỘ ĐÁP ÁN" in u and "BÉ THẤY TRƯỚC" in u and "đồng hồ đếm ngược" in u
    assert "«Ai lấy chiếc giỏ của Gấu Nâu?» — đáp án: «Sóc Nhỏ mượn giỏ», CHỈ lộ ở cảnh 6 hoặc 7" in u
    assert "Chỗ bé thấy trước nhân vật: cái đuôi vàng ló sau bụi" in u
    assert "KHÔNG vẽ đáp án" in u and "`answer_vi`" in u and "`reveal_scene`" in u and "answer_vi: Gấu Nâu cầm diều" in u
    sch = prompts.schema(DATA)
    assert {"answer_vi", "reveal_scene"} <= set(sch["required"]) and sch["properties"]["reveal_scene"]["type"] == "integer"
    order = writer.gemini_schema(sch)["propertyOrdering"]
    assert order.index("answer_vi") < order.index("scenes") and order.index("reveal_scene") < order.index("scenes")
    assert "12. HỒI HỘP" in prompts.REVISE_CHECK and "13. Đáp án" in prompts.REVISE_CHECK
    st = story.normalize(_story(title="Ai lấy giỏ", hook="Ai lấy giỏ của Gấu Nâu?"), DATA)
    rv = prompts.revise_messages(st, brief, DATA, {"name": "K"})[1]["content"]
    assert "Sóc Nhỏ mượn giỏ" in rv and "đáp án chỉ lộ ở cảnh `reveal_scene`" in rv
    fix = prompts.user_prompt(brief, DATA, ["lỗi x"], previous=st)
    assert "Đáp án: Sóc Nhỏ mượn giỏ (lộ ở cảnh 7)" in fix


# ---------------- ý truyện ----------------

PITCHES = [{"kind": "bí ẩn", "title": "Ai lấy giỏ của Gấu Nâu?", "premise": "Giỏ biến mất, chỉ còn dấu chân nhỏ.",
            "question": "Ai lấy chiếc giỏ của Gấu Nâu?", "answer": "Sóc Nhỏ mượn giỏ hái dâu", "peek": "đuôi vàng sau bụi",
            "mood": "curious"},
           {"kind": "bí ẩn", "title": "Ai ăn vụng bánh của Mèo Cam?", "premise": "Bánh mất, hoá ra là chú nhím đói.",
            "question": "Ai ăn vụng bánh?", "answer": "một chú nhím con", "peek": "gai nhọn", "mood": "curious"},
           {"kind": "đua giờ", "title": "Thỏ Trắng có kịp phơi áo?", "premise": "Mây đen kéo tới rất nhanh mà áo còn ướt sũng.",
            "question": "Thỏ Trắng có kịp cất áo trước khi mưa không?", "answer": "kịp nhờ cơn gió", "peek": "", "mood": "playful"}]


def test_pitch_asks_for_question_answer_peek_and_rejects_new_animals(monkeypatch):
    calls = []

    async def fake(prompt, images=None, schema=None, label="", timeout=60, thinking="", model=""):
        calls.append(prompt)
        if prompt.startswith("Bạn là biên kịch truyện tranh"):
            return json.dumps({"pitches": PITCHES}, ensure_ascii=False)
        return json.dumps({"scores": [{"i": 0, "score": 9}, {"i": 1, "score": 6}], "best": 0})
    monkeypatch.setattr(prompt_engine, "_call_gemini", fake)
    brief = story.pick(DATA, [], random.Random(4))
    got = asyncio.run(pitch.choose(brief, DATA, [], ["m1"], log=lambda s: None))
    gen, judge = calls[0], calls[1]
    assert "video dọc ~50 giây" in gen and '"question"' in gen and '"answer"' in gen and '"peek"' in gen
    assert "ít nhất 2 ý thuộc: " + ", ".join(pitch.QUESTION_KINDS) in gen and "KHÔNG thêm con vật hay người mới" in gen
    assert "chú nhím" not in judge and "câu hỏi: Ai lấy chiếc giỏ của Gấu Nâu?" in judge and "đáp án bất ngờ mà hợp lý" in judge
    assert got["question"] == "Ai lấy chiếc giỏ của Gấu Nâu?" and got["answer"] == "Sóc Nhỏ mượn giỏ hái dâu"
    assert got["peek"] == "đuôi vàng sau bụi" and got["n"] == 2
    assert pitch.problems({"title": "Ai ăn bánh?", "premise": "một hai ba bốn năm sáu bảy tám chín", "answer": "chú chim"}, [])
