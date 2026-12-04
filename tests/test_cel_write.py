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
    many = {"shots": [dict(s, sfx="pop") for s in ex["shots"]]}               # tiếng ở mọi cảnh: bị bắt, viết lại
    g = FakeGemini(monkeypatch, lines=[tell, draft], edit=[edited], shots=[many, {"shots": ex["shots"]}])
    logs: list[str] = []
    st = asyncio.run(story.write(_brief(ex), models=("m",), log=logs.append))
    assert g.labels() == ["Lời kể cel", "Lời kể cel", "Biên tập cel", "Cảnh cel", "Cảnh cel"]
    assert g.calls[0][2] == list(story.lines_schema()["properties"]) and "shots" not in g.calls[0][2]
    assert "sounds AI-written («Fast forward»)" in g.calls[1][1]             # lượt viết lại nhận đúng lỗi giọng AI
    assert "A chain, not a list" in g.calls[0][1] and "A chain, not a list" in g.calls[2][1]
    assert "8. Fast forward" not in g.calls[2][1] and "8. He gave me twelve days." in g.calls[2][1]
    assert "6. So I read all eleven pages." in g.calls[3][1]           # cảnh dựng trên lời ĐÃ biên tập
    assert "too many sound effects" in g.calls[4][1]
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
    assert g.labels() == ["Lời kể cel", "Biên tập cel", "Cảnh cel"]
    assert any("giữ bản nháp" in s for s in logs)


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
