"""1.18.0: truyện cel viết theo 3 bước (ý từ stickman-video-studio): Gemini viết LỜI -> biên tập viên đọc lại và sửa ->
dựng CẢNH cho lời đã chốt; bộ lọc cụm «giọng AI» tiếng Anh; tiếng hiệu ứng gắn theo cảnh."""
from __future__ import annotations

import asyncio
import copy
import json

import pytest

import prompt_engine
from rmvideo.cel import story


def _brief(ex: dict) -> dict:
    return dict(story.brief_for([], door=ex["door"]), narrator=ex["narrator"], villain=ex["villain"])


def _lines(st: dict) -> dict:
    return {k: st[k] for k in ("title", "titles", "plan", "narration", "description", "hashtags")}


class FakeGemini:
    """Trả lời theo nhãn bước (label): mỗi bước một hàng đợi; ghi lại (nhãn, lời nhắc, các trường schema)."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, **queues: list) -> None:
        self.q = {k: list(v) for k, v in queues.items()}
        self.calls: list[tuple[str, str, list[str]]] = []
        monkeypatch.setattr(prompt_engine, "call_gemini", self)

    async def __call__(self, prompt: str, schema: dict | None = None, **kw: object) -> str:
        label = str(kw.get("label"))
        self.calls.append((label, prompt, list((schema or {}).get("properties") or [])))
        key = {"Lời kể cel": "lines", "Biên tập cel": "edit", "Cảnh cel": "shots"}[label]
        item = self.q[key].pop(0) if len(self.q[key]) > 1 else self.q[key][0]
        if isinstance(item, Exception):
            raise item
        return json.dumps(item)

    def labels(self) -> list[str]:
        return [c[0] for c in self.calls]


def test_three_steps_editor_fix_reaches_shots(monkeypatch):
    ex = story.example_story()
    draft = _lines(ex)
    tell = copy.deepcopy(draft)
    tell["narration"][7] = "Fast forward, he gave me twelve days."
    edited = {"problems": ["line 6: 'So I did.' only reads as a list item"], "title": ex["title"], "titles": ex["titles"],
              "narration": [*ex["narration"][:5], "So I read all eleven pages.", *ex["narration"][6:]]}
    nowide = {"shots": [dict(s, size="medium" if s["size"] == "wide" else s["size"]) for s in ex["shots"]]}
    g = FakeGemini(monkeypatch, lines=[tell, draft], edit=[edited], shots=[nowide, {"shots": ex["shots"]}])
    logs: list[str] = []
    st = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert g.labels() == ["Lời kể cel", "Lời kể cel", "Biên tập cel", "Cảnh cel", "Cảnh cel"]
    assert g.calls[0][2] == list(story.lines_schema()["properties"]) and "shots" not in g.calls[0][2]
    assert "sounds AI-written («Fast forward»)" in g.calls[1][1]             # lượt viết lại nhận đúng lỗi giọng AI
    assert "A chain, not a list" in g.calls[0][1] and "A chain, not a list" in g.calls[2][1]
    assert "8. Fast forward" not in g.calls[2][1] and "8. [sigh] He gave me twelve." in g.calls[2][1]
    assert "6. So I read all eleven pages." in g.calls[3][1]           # cảnh dựng trên lời ĐÃ biên tập
    assert "use at least one wide shot" in g.calls[4][1]
    assert st["narration"][5] == "So I read all eleven pages." and st["edit_notes"] == edited["problems"]
    assert st["plan"] == ex["plan"] and st["door"] == ex["door"] and story.problems(st) == []
    assert sum(1 for s in st["shots"] if s["sfx"] != "none") == 4 and st["est_secs"] > 30
    assert any("Biên tập cel: 1 vấn đề" in s and "sửa 1 câu" in s for s in logs)


@pytest.mark.parametrize("bad", ["short", "boom", "empty"])
def test_editor_never_breaks_a_passing_draft(monkeypatch, bad):
    ex = story.example_story()
    edit: object = {"short": {"problems": ["x"], "title": ex["title"], "titles": ex["titles"], "narration": ex["narration"][:9]},
                    "boom": RuntimeError("503 overloaded"),
                    "empty": {"problems": [], "title": "", "titles": [], "narration": []}}[bad]
    g = FakeGemini(monkeypatch, lines=[_lines(ex)], edit=[edit], shots=[{"shots": ex["shots"]}])
    logs: list[str] = []
    st = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert st["narration"] == ex["narration"] and "edit_notes" not in st
    edits = 2 if bad == "short" else 1                     # 1.18.1: bản sửa hỏng được gửi lại MỘT lượt, rồi mới giữ nháp
    assert g.labels() == ["Lời kể cel"] + ["Biên tập cel"] * edits + ["Cảnh cel"]
    assert any("giữ bản nháp" in s for s in logs)


def test_editor_long_titles_keep_the_edited_narration(monkeypatch):
    """Job #49: biên tập viên sửa lời tốt nhưng tiêu đề > 12 từ — trước đây bỏ cả bản sửa."""
    ex = story.example_story()
    long = "Mr. Haskett charged me six thousand two hundred dollars for a car with zero brakes so I checked"
    edited = {"problems": ["line 6 is a list item"], "title": long, "titles": [long, long, long],
              "narration": [*ex["narration"][:5], "So I read all eleven pages.", *ex["narration"][6:]]}
    g = FakeGemini(monkeypatch, lines=[_lines(ex)], edit=[edited], shots=[{"shots": ex["shots"]}])
    logs: list[str] = []
    st = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert g.labels() == ["Lời kể cel", "Biên tập cel", "Cảnh cel"]
    assert st["narration"][5] == "So I read all eleven pages." and st["edit_notes"] == ["line 6 is a list item"]
    assert st["title"] == ex["title"] and st["titles"] == ex["titles"] and story.problems(st) == []
    assert any("tiêu đề mới không đạt" in s and "giữ tiêu đề nháp" in s for s in logs)


def test_editor_gets_one_repair_turn_for_line_limits(monkeypatch):
    """Job #50: bản sửa có câu 13–15 từ — gửi lại biên tập viên kèm lỗi; bản sửa lại đạt thì nhận (nhận xét lượt đầu)."""
    ex = story.example_story()
    tail = [*ex["narration"][6:]]
    long = {"problems": ["line 6 only reads as a list item"], "title": ex["title"], "titles": ex["titles"],
            "narration": [*ex["narration"][:5], "So I sat down that night and read all eleven pages of the lease slowly.", *tail]}
    fixed = {"problems": [], "title": ex["title"], "titles": ex["titles"],
             "narration": [*ex["narration"][:5], "So I read all eleven pages.", *tail]}
    g = FakeGemini(monkeypatch, lines=[_lines(ex)], edit=[long, fixed], shots=[{"shots": ex["shots"]}])
    logs: list[str] = []
    st = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert g.labels() == ["Lời kể cel", "Biên tập cel", "Biên tập cel", "Cảnh cel"]
    assert "line 6 must be 2-12 words (got 15)" in g.calls[2][1] and "PREVIOUS ATTEMPT" in g.calls[2][1]
    assert "COUNT the words" in g.calls[1][1]
    assert st["narration"][5] == "So I read all eleven pages." and st["edit_notes"] == ["line 6 only reads as a list item"]
    assert any("gửi lại biên tập viên" in s for s in logs) and any("(lượt 2)" in s for s in logs)


def test_too_many_sfx_are_trimmed_not_rewritten(monkeypatch):
    """Job #49 / #50: 7 và 9 tiếng -> trước đây bắt viết lại cả phần cảnh; giờ giữ SFX_MAX tiếng rải đều."""
    ex = story.example_story()
    many = {"shots": [dict(s, sfx="pop") for s in ex["shots"]]}
    g = FakeGemini(monkeypatch, lines=[_lines(ex)], edit=[_lines(ex)], shots=[many])
    logs: list[str] = []
    st = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert g.labels() == ["Lời kể cel", "Biên tập cel", "Cảnh cel"]
    on = [i for i, s in enumerate(st["shots"]) if s["sfx"] != "none"]
    assert len(on) == story.SFX_MAX and on[0] == 0 and on[-1] == len(st["shots"]) - 1
    assert min(b - a for a, b in zip(on, on[1:])) >= 3 and story.problems(st) == []
    assert any(f"giữ {story.SFX_MAX} rải đều" in s for s in logs)
    shots = [{"sfx": x} for x in ("none", "ding", "none", "stamp", "thud")]
    assert story.trim_sfx(shots) == [] and [s["sfx"] for s in shots] == ["none", "ding", "none", "stamp", "thud"]


def test_failing_steps_raise_with_step_name(monkeypatch):
    ex = story.example_story()
    FakeGemini(monkeypatch, lines=[_lines(ex)], edit=[_lines(ex)], shots=[{"shots": ex["shots"][:5]}])
    with pytest.raises(RuntimeError, match="cảnh cel không đạt sau viết lại: exactly one shot per narration line"):
        asyncio.run(story.write(_brief(ex), models=("m",), log=lambda s: None))
    bad = dict(_lines(ex), narration=ex["narration"][:4])
    FakeGemini(monkeypatch, lines=[bad], edit=[bad], shots=[{"shots": ex["shots"]}])
    with pytest.raises(RuntimeError, match="lời kể cel không đạt sau viết lại: narration must have"):
        asyncio.run(story.write(_brief(ex), models=("m",), log=lambda s: None))


def test_ai_tells_are_caught_but_natural_lines_pass():
    ex = story.example_story()
    assert not [line for line in ex["narration"] if story.tells(line)]
    for line in ("Little did I know he kept a spare key.", "Fast-forward two weeks.", "Here's the kicker: page nine.",
                 "Moreover, the heater was broken.", "The moral of the story is read your lease.",
                 "Not only did he pay, but also apologized.", "Buckle up, it gets worse."):
        assert story.tells(line), line
    for line in ("Turns out page nine had a clause.", "Two weeks later he came back.", "I just smiled."):
        assert not story.tells(line), line
    st = copy.deepcopy(ex)
    st["narration"][3] = "Little did I know, the lease had a clause."
    errs = story.problems(st)
    assert errs == ["line 4 sounds AI-written («Little did I know»): say what happened instead"]
    assert all(story.is_minor(e) for e in errs)                              # lượt cuối: không bỏ cả truyện vì một cụm


def test_sfx_names_are_checked():
    ex = story.example_story()
    st = copy.deepcopy(ex)
    st["shots"][2]["sfx"] = "explosion"
    assert "shot 3: sfx must be one of" in " ".join(story.problems(st))
    assert story._parse(json.dumps(ex))["shots"][6]["sfx"] == "ding"
    old = json.loads(json.dumps(ex))
    for s in old["shots"]:
        s.pop("sfx")
    assert {s["sfx"] for s in story._parse(old)["shots"]} == {"none"}       # kịch bản cũ (chưa có sfx) vẫn đạt
    assert story.problems(story._parse(old)) == []


def _long_line(ex: dict, i: int = 8, n: int = 13) -> dict:
    """Lời mẫu có câu i dài n từ (13 = lỗi nhỏ, nhận được ở lượt cuối)."""
    st = copy.deepcopy(_lines(ex))
    st["narration"][i] = " ".join(["word"] * n)
    return st


def test_best_rewrite_turn_is_kept_when_a_later_turn_is_worse(monkeypatch):
    """Job #52 (04/12): lượt 2 chỉ còn một câu 13 từ (lỗi nhỏ) nhưng lượt 3 thiếu câu — trước đây chỉ xét lượt cuối nên bỏ
    cả truyện «lời kể cel không đạt sau viết lại». Giờ giữ lượt tốt nhất (ít lỗi thật nhất)."""
    ex = story.example_story()
    few = dict(_lines(ex), narration=ex["narration"][:15])                    # 15 câu: lỗi thật
    ok = _long_line(ex)
    g = FakeGemini(monkeypatch, lines=[few, ok, few], edit=[RuntimeError("503 overloaded")], shots=[{"shots": ex["shots"]}])
    logs: list[str] = []
    st = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert g.labels() == ["Lời kể cel"] * 3 + ["Biên tập cel", "Cảnh cel"]
    assert st["narration"] == ok["narration"] and len(st["minor"]) == 1
    assert st["minor"][0].startswith("line 9 must be 2-12 words (got 13)")
    assert any("dùng bản lượt 2" in s for s in logs) and any("lỗi nhỏ" in s for s in logs)
    assert [e for e in story.problems(st) if not story.is_minor(e)] == []      # job Kaggle cũng nhận


def test_gemini_error_on_a_rewrite_keeps_the_best_turn(monkeypatch):
    """Lượt viết lại gặp 503 / JSON hỏng: dùng bản tốt nhất đã có thay vì bỏ truyện; lượt đầu lỗi thì vẫn báo lỗi gọi."""
    ex = story.example_story()
    ok = _long_line(ex)
    g = FakeGemini(monkeypatch, lines=[ok, RuntimeError("503 UNAVAILABLE")], edit=[RuntimeError("503")],
                   shots=[{"shots": ex["shots"]}])
    logs: list[str] = []
    st = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert g.labels() == ["Lời kể cel", "Lời kể cel", "Biên tập cel", "Cảnh cel"]
    assert st["narration"] == ok["narration"] and st["minor"]
    assert any("lượt 2: lỗi gọi Gemini" in s and "dùng bản lượt 1" in s for s in logs)
    FakeGemini(monkeypatch, lines=[RuntimeError("503 UNAVAILABLE")], edit=[_lines(ex)], shots=[{"shots": ex["shots"]}])
    with pytest.raises(RuntimeError, match="503 UNAVAILABLE"):
        asyncio.run(story.write(_brief(ex), models=("m",), log=lambda s: None))
    bad = dict(_lines(ex), narration=ex["narration"][:15])                  # lỗi thật + Gemini lỗi: vẫn báo lỗi thật
    FakeGemini(monkeypatch, lines=[bad, RuntimeError("503")], edit=[_lines(ex)], shots=[{"shots": ex["shots"]}])
    with pytest.raises(RuntimeError, match="lời kể cel không đạt sau viết lại: narration must have"):
        asyncio.run(story.write(_brief(ex), models=("m",), log=lambda s: None))


def test_missing_loop_ending_is_a_minor_problem(monkeypatch):
    """Job #52 lượt 3: chỉ còn «the last line must echo the first line's words» — truyện vẫn kể trọn, nhận ở lượt cuối."""
    ex = story.example_story()
    st = copy.deepcopy(ex)
    st["narration"][-1] = "Nobody on the street ever mentioned it again."
    errs = story.problems(st)
    assert errs == ["the last line must echo the first line's words (loop ending)"] and story.is_minor(errs[0])
    g = FakeGemini(monkeypatch, lines=[_lines(st)], edit=[RuntimeError("503")], shots=[{"shots": ex["shots"]}])
    logs: list[str] = []
    got = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert g.labels() == ["Lời kể cel"] * (story.REWRITES + 1) + ["Biên tập cel", "Cảnh cel"]   # vẫn xin sửa trước
    assert got["narration"][-1] == "Nobody on the street ever mentioned it again." and got["minor"] == errs
