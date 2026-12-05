"""Hoạt hình cel vẽ bằng code (rmvideo/cel): kiểm nhanh các hợp đồng mà prompt đạo diễn đặt ra — nét mực không nhấp nháy
(cùng seed -> cùng nét), lò xo vượt quá 8–12%, máy quay parallax, phụ đề ≤ 3 từ / 1,1–2,5 giây trong vùng an toàn, rig
nhân vật ghép đúng và cận cảnh res=2 không đổi kích thước thế giới. Không dựng MP4 (ffmpeg) để CI nhanh."""
from __future__ import annotations

import json
import os

import numpy as np
from PIL import Image

from rmvideo.cel import FPS, H, SUB_BOTTOM, SUB_MARGIN, SUB_MAX, SUB_MIN, W
from rmvideo.cel.anim import Blinker, spring
from rmvideo.cel.camera import Cam, push
from rmvideo.cel.check import changes_per_10s, ink_flicker, ink_mask_of
from rmvideo.cel.ink import Canvas, ink_stroke
from rmvideo.cel.post import Post
from rmvideo.cel.rig import mat_apply, mat_inv, mat_mul, mat_trs
from rmvideo.cel.shot import CharSpec, Shot, Stage, compose
from rmvideo.cel.subtitle import SUB_FLASH, Subtitler, cards_for, split_words


def test_ink_stroke_is_deterministic_per_seed():
    pts = [(10.0, 10.0), (120.0, 40.0), (200.0, 150.0)]
    a = ink_stroke(pts, width=4, seed=7)
    b = ink_stroke(pts, width=4, seed=7)
    c = ink_stroke(pts, width=4, seed=8)
    assert a == b                                 # cùng seed -> cùng polygon (không nhấp nháy khi cache)
    assert a != c
    assert len(a) >= 2 * len(pts)                 # polygon hai mép


def test_spring_overshoots_8_to_12_percent_then_settles():
    peak = max(spring(i / 200) for i in range(300))
    assert 1.08 <= peak <= 1.12
    assert abs(spring(1.4) - 1.0) < 1e-6
    assert spring(0.0) == 0.0


def test_camera_parallax_matrix():
    cam = Cam(W / 2, H / 2, 1.0)
    assert cam.matrix(1.0) == (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)          # máy đứng giữa, zoom 1: đồng nhất
    cam = push(1.0, 1.0, 1.0, 2.0, cx=600, cy=700)
    # điểm ngắm (cx, cy) luôn về giữa màn hình ở lớp parallax 1
    assert mat_apply(cam.matrix(1.0), (600, 700)) == (W / 2, H / 2)
    # lớp xa (parallax 0.5) phóng ít hơn lớp giữa
    assert cam.matrix(0.5)[0] < cam.matrix(1.0)[0]


def test_matrix_helpers_invert():
    m = mat_mul(mat_trs(100, 50, 30, 1.5), mat_trs(-20, 10, -10))
    p = (33.0, 77.0)
    q = mat_apply(mat_inv(m), mat_apply(m, p))
    assert abs(q[0] - p[0]) < 1e-6 and abs(q[1] - p[1]) < 1e-6


def test_subtitles_three_words_and_duration_bounds():
    cards = split_words("My landlord raised my rent four hundred dollars, the day I got laid off.")
    assert all(len(c.split()) <= 3 for c in cards)
    assert cards[0] == "My landlord raised"
    cs = cards_for([("My landlord raised my rent four hundred dollars.", 0.0, 3.0), ("Then he smiled.", 3.0, 4.5)])
    for c in cs:                     # 1.18.4: câu đọc nhanh thì thẻ được ngắn hơn SUB_MIN, nhưng không tràn sang câu sau
        assert SUB_FLASH - 1e-9 <= c.t1 - c.t0 <= SUB_MAX + 1e-9
        assert len(c.text.split()) <= 3
    assert all(c.t1 <= 3.0 + 1e-9 for c in cs[:-1]) and cs[-1].t0 == 3.0 and cs[-1].text == "Then he smiled."
    assert cs[0].t0 == 0.0 and cs[-1].t1 - cs[-1].t0 >= SUB_MIN - 1e-9
    sub = Subtitler(cs)
    assert sub.safe_violations() == []
    for c in cs:
        im, (x, y) = sub._render(c.text)
        assert x >= SUB_MARGIN - 20 and x + im.width <= W - SUB_MARGIN + 20
        assert y + im.height <= H - SUB_BOTTOM + 40


def test_blinker_two_to_four_seconds_apart():
    b = Blinker(5, 30.0, FPS)
    starts = [t0 for t0, _ in b.closed]
    gaps = [b_ - a for a, b_ in zip(starts, starts[1:])]
    assert gaps and all(2.0 - 1e-6 <= g <= 4.0 + 1e-6 for g in gaps)
    assert any(b.is_closed(t0 + 0.5 / FPS) for t0, _ in b.closed)


def test_changes_per_10s_counts_big_diffs():
    diffs = [0.0] * 29 + [0.1] + [0.0] * 29 + [0.1]        # 2 đổi lớn trong 60 cặp (2 giây) -> 10 / 10 giây
    assert abs(changes_per_10s(diffs, 30) - 10.0) < 1e-9


def test_character_rig_composes_and_res2_keeps_world_size():
    stage = Stage()
    base = CharSpec("dale", "three_quarter", (540, 1180), 1.0, poses=((0.0, "rest"),), faces=((0.0, "neutral"),))
    big = CharSpec("dale", "three_quarter", (540, 1180), 1.0, res=2.0, ink=2.3, poses=((0.0, "rest"),))
    shot = Shot("t", 1.0, "apartment_night", lambda t: Cam(), [base])
    f1 = compose(shot, 0.0, stage, static=True, silhouette=(0, 0, 0), no_set=True)
    shot.chars = [big]
    f2 = compose(shot, 0.0, stage, static=True, silhouette=(0, 0, 0), no_set=True)
    a1 = np.asarray(f1.convert("L")) < 128
    a2 = np.asarray(f2.convert("L")) < 128
    ys1, xs1 = np.nonzero(a1)
    ys2, xs2 = np.nonzero(a2)
    assert ys1.size and ys2.size
    # cùng hộp bao (± vài px): bộ phận vẽ 2× được chia lại tỷ lệ khi ghép
    assert abs(ys1.min() - ys2.min()) <= 4 and abs(ys1.max() - ys2.max()) <= 4
    assert abs(xs1.min() - xs2.min()) <= 4 and abs(xs1.max() - xs2.max()) <= 4
    assert ys1.min() < 1180 < ys1.max()                # pos là điểm hông: đầu ở trên, chân ở dưới


def test_static_character_has_no_ink_flicker():
    stage = Stage()
    c = CharSpec("dale", "front", (540, 1180), 1.0)
    shot = Shot("t", 1.0, "apartment_night", lambda t: Cam(), [c])
    frames = [compose(shot, t / FPS, stage, static=True, no_set=True) for t in range(3)]
    mask = ink_mask_of(frames[0])
    assert mask.sum() > 0
    assert ink_flicker(frames, mask) < 0.5 / 255


def test_post_chain_returns_uint8_rgb_and_lifts_black():
    post = Post(W, H)
    img = Image.new("RGB", (W, H), (0, 0, 0))
    out = post(img, 0)
    assert out.dtype == np.uint8 and out.shape == (H, W, 3)
    px = out[H // 2, W // 2].astype(int)
    assert px[0] >= 20 and px.min() >= 6                 # đen nâng lên #1a0f0b ± hạt phim 3/255 (không có đen tuyệt đối)


def test_canvas_supersample_reduces_to_requested_size():
    cv = Canvas(100, 80, ss=3)
    cv.shape([(10, 10), (90, 10), (90, 70), (10, 70)], (200, 100, 50), 3.0, 1)
    im = cv.image()
    assert im.size == (100, 80) and im.mode == "RGBA"
    assert im.getpixel((50, 40))[3] == 255


def test_cast_builds_on_shared_rig_with_shared_poses():
    """C1: cả dàn dựng từ rig `human`, 3 góc × 5 biểu cảm, cùng kho tư thế ≥ 12; hồ sơ data.json khớp mã."""
    import importlib
    import json
    from pathlib import Path

    from rmvideo.cel.cast import FACES, VIEWS, human

    data = json.loads(Path("rmvideo/cel/data.json").read_text(encoding="utf-8"))
    keys = list(data["characters"])
    assert keys == ["dale", "maya", "haskett", "brenda", "sam"]
    assert len([n for n in human.POSES if n not in ("hold_letter", "letter_high")]) >= 12
    door_ids = {d["id"] for d in data["doors"]}
    for key in keys:
        info = data["characters"][key]
        mod = importlib.import_module(f"rmvideo.cel.cast.{key}")
        assert mod.LOOK.key == key and mod.LOOK.prop == info["prop"] and mod.POSES is human.POSES
        assert set(info["doors"]) <= door_ids
        for v in VIEWS:
            ch = mod.build(v, prop=False)
            assert {p.name for p in ch.slots["head"]} == {f"head_{f}" for f in FACES}
            assert "prop" not in ch.slots
        ch = mod.build("three_quarter")
        assert ("prop" in ch.slots) == bool(info["prop"])
    for d in data["doors"]:
        assert d["villain"] in ("haskett", "brenda", "guest")
        assert all(n in ("dale", "maya") for n in d["narrators"])


def test_sets_build_three_parallax_layers_with_named_marks():
    """C1b: mọi bối cảnh dựng được 3 lớp xa/giữa/gần (parallax tăng dần), có DESC_EN / LIGHT / MARKS; điểm đứng nằm trong khung."""
    from rmvideo.cel.sets import SETS, info
    from rmvideo.cel.sets.room import Mark

    assert len(SETS) >= 8
    for name in SETS:
        si = info(name)
        assert si.desc_en and len(si.light) == 3 and si.marks
        for m in si.marks.values():
            assert isinstance(m, Mark) and 0 <= m.x <= W and 900 <= m.y <= 1300
            assert m.default_pose in ("sit", "rest")
    stage = Stage()
    layers = stage.layers("diner")
    assert [L.name for L, _ in layers] == ["far", "mid", "near"]
    ps = [L.parallax for L, _ in layers]
    assert ps[0] < ps[1] == 1.0 < ps[2]
    assert all(img.width > W and img.height > H for _, img in layers)


def test_story_validator_accepts_example_and_rejects_broken():
    """C2: kịch bản mẫu đạt bộ kiểm; bản hỏng (CTA, thương hiệu, cảnh 1 không cận mặt, hai whip liền, mark sai) bị bắt."""
    import copy

    from rmvideo.cel import story

    st = story.example_story()
    brief = {"door": "landlord_rent", "narrator": "dale", "villain": "haskett"}
    assert story.problems(st, brief) == []
    assert 45 <= story.est_seconds(st) <= 85
    bad = copy.deepcopy(st)
    bad["narration"][3] = "Please subscribe and like this video."
    bad["narration"][5] = "I drove to Walmart."
    bad["shots"][0]["size"] = "medium"
    bad["shots"][1]["transition_out"] = "whip"       # cảnh 1 đã whip -> hai liền
    bad["shots"][2]["chars"][0]["mark"] = "boss"      # mark của office, không phải apartment_night
    bad["narrator"] = "maya"
    errs = story.problems(bad, brief)
    joined = " | ".join(errs)
    for key in ("call to action", "real brand", "shot 1 must be close_up", "two whip", "not in set", "narrator must be dale"):
        assert key in joined, (key, errs)
    # bộ phân tích chịu JSON lỏng (narration dạng {"text"}), cảnh thiếu beat
    raw = {"title": "x", "titles": ["a", "b", "c"], "door": "x", "narrator": "dale", "villain": "haskett",
           "narration": [{"text": "My boss fired me on day 1."}] * 20, "shots": [{"set": "office", "chars": [{"id": "dale", "mark": "visitor"}]}] * 20,
           "description": "", "hashtags": ["#a"]}
    p = story._parse(raw)
    assert len(p["narration"]) == 20 and p["shots"][0]["chars"][0]["pose"] == "rest" and p["hashtags"] == ["a"]
    assert any("beat" in e for e in story.problems(p))


def test_story_to_shots_uses_marks_sit_poses_and_timing():
    """C2: JSON -> Shot: một cảnh mỗi câu, dài = âm thanh + nghỉ sau câu (story.tails), mark ngồi -> tư thế sit_*, cận cảnh res=2 + mờ nền,
    whip đổi chiều luân phiên; mốc toàn cục của phụ đề khớp cảnh."""
    from rmvideo.cel import story
    from rmvideo.cel.cast import human

    st = story.example_story()
    durs = story.est_durs(st)
    shots = story.build_shots(st, durs)
    assert len(shots) == len(st["narration"]) == len(durs)
    pauses = story.tails(st["narration"])                                    # 1.19.0: nghỉ theo nhịp câu
    assert all(abs(s.dur - (d + p)) < 1e-6 for s, d, p in zip(shots, durs, pauses))
    assert pauses[-1] == story.TAIL and max(pauses) > story.TAIL
    first = shots[0]
    assert first.chars[0].res == 2.0 and first.blur_bg > 0 and first.chars[0].faces[0][1] == "neutral"
    assert any(f == "surprised" for _, f in first.chars[0].faces)
    sofa = next(s for s in shots if s.set == "apartment_day" and s.chars[0].pos == (260, 1250))
    assert all(name.startswith("sit") for _, name in sofa.chars[0].poses)
    assert all(name in human.POSES for s in shots for c in s.chars for _, name in c.poses)
    dirs = [s.whip_dir for s in shots if s.transition_out == "whip"]
    assert dirs[:2] == [1, -1]
    assert shots[-1].transition_out == "cut"
    lines = story.narration_lines(st, shots, durs)
    t0s = story.starts(shots)
    assert lines[0][1] == 0.0 and abs(lines[1][1] - t0s[1]) < 1e-6 and t0s[1] > shots[0].dur   # whip chèn 5 khung
    cam = shots[0].cam(0.0)
    assert cam.zoom > 2.0                                                                     # cận mặt


def test_story_door_rotation_avoids_recent_and_alternates_narrator():
    import random

    from rmvideo.cel import story

    stories = [{"door": "landlord_rent", "narrator": "dale", "title": "a"}, {"door": "boss_hr", "narrator": "maya", "title": "b"}]
    for seed in range(20):
        b = story.brief_for(stories, None, random.Random(seed))
        assert b["door"] not in ("landlord_rent", "boss_hr")
        d = story.door_by_id(b["door"])
        assert b["villain"] == d["villain"] in ("haskett", "brenda") and b["narrator"] in d["narrators"]
        if "dale" in d["narrators"]:
            assert b["narrator"] == "dale"                      # luân phiên: truyện trước Maya kể
    prompt = story.prompt_for(story.brief_for(stories, None, random.Random(1)), stories)
    assert "Maple Court" in prompt and "- dale = Dale" in prompt and "- diner:" in prompt and "WORDS ONLY" in prompt
    assert "Marks:" not in prompt and "poses:" not in prompt                  # 1.18.0: bước viết lời không thấy kho cảnh
    shots = story.shots_prompt_for(story.example_story())
    assert "diner:" in shots and "(seated)" in shots and "sit" in shots and "1. My landlord" in shots
    assert "ding | stamp" in shots.replace("none | ", "")


def test_tts_helpers_silent_engine_and_track_assembly(tmp_path):
    """C3: engine im lặng dài theo số từ; WAV đi-về nguyên vẹn; ghép câu đúng mốc; cắt im lặng giữ mép."""
    from rmvideo.cel import tts
    assert tts.normalize("Rent’s due — 9 a.m. “sharp”") == 'Rent\'s due , 9 AM "sharp"'
    a = tts.synth_silent("one two three four five six")          # 6 từ / 2.75 = 2.18 s
    assert abs(len(a) / tts.SR - 6 / tts.WORDS_PER_SEC) < 0.01
    clips = tts.synth_lines(["I paid rent.", "He said no."], "nobody", str(tmp_path / "t"), engine="silent", log=lambda s: None)
    assert [c[1] >= 1.0 for c in clips] == [True, True] and all(os.path.exists(c[0]) for c in clips)
    tone = np.sin(np.arange(tts.SR) * 2 * np.pi * 440 / tts.SR).astype(np.float32) * 0.5
    padded = np.concatenate([np.zeros(tts.SR // 2, np.float32), tone, np.zeros(tts.SR, np.float32)])
    trimmed = tts.trim_silence(padded)
    assert abs(len(trimmed) - (tts.SR + 2 * int(0.06 * tts.SR))) <= 2
    p = str(tmp_path / "tone.wav")
    assert abs(tts.write_wav(p, tone) - 1.0) < 1e-6
    back, sr = tts.read_wav(p)
    assert sr == tts.SR and len(back) == len(tone) and np.abs(back - tone).max() < 1e-3
    track = tts.assemble([(p, 1.0), (p, 1.0)], [0.0, 2.0], 3.5, str(tmp_path / "track.wav"))
    t, _ = tts.read_wav(track)
    assert abs(len(t) / tts.SR - 3.5) < 1e-3
    loud = lambda a, b: np.abs(t[int(a * tts.SR):int(b * tts.SR)]).max()        # noqa: E731
    assert loud(0.4, 0.6) > 0.3 and loud(1.2, 1.9) < 1e-3 and loud(2.4, 2.6) > 0.3


def test_cel_job_preview_renders_video_with_audio_and_report(tmp_path):
    """C3: run_sync với engine im lặng, 2 cảnh, 6 fps -> mp4 có tiếng 48 kHz, cover/contact/report/story, kiểm chạy."""
    from rmvideo.cel import job, story
    st = story.example_story()
    spec = {"kind": "cel", "story": st, "preview": {"fps": 6, "shots": 2}, "tts": "silent", "procs": 1}
    logs: list[str] = []
    res = job.run_sync(spec, str(tmp_path / "job"), logs.append)
    assert res["kind"] == "cel" and os.path.exists(res["video"]), res
    for name in ("cover.jpg", "story.json", "report.json", "contact.jpg"):
        assert os.path.exists(res["files"][name]), name
    probe = job._probe(res["video"])
    assert probe["audio"] and probe["dur"] > 2.0 and abs(probe["dur"] - res["qa"]["dur"]) < 0.5
    rep = json.load(open(res["files"]["report.json"], encoding="utf-8"))
    assert rep["fps"] == 6 and len(rep["durs"]) == 2 and len(rep["shots"]) == 2
    assert [x["sfx"] for x in rep["sfx"]] == ["whoosh"] and any("tiếng hiệu ứng: 1" in s for s in logs)   # cảnh 1 lia nhanh
    assert not [p for p in rep["problems"] if p.startswith("dài")]         # bản xem thử cố ý ngắn: không bắt lỗi thời lượng
    assert res["qa"]["motion"] >= job.MOTION_MIN, res["qa"]
    assert res["title"] == st["title"] and len(res["titles"]) == 3
    assert "s/khung" in job.summary(res)
    bad = job.run_sync({"story": {**st, "narration": st["narration"][:3]}, "tts": "silent"}, str(tmp_path / "bad"), logs.append)
    assert not bad["ok"] and "không đạt bộ kiểm" in bad["error"]


def test_gemini_schema_ordering_matches_cel_fields(monkeypatch):
    """1.17.1 (job #47): schema gửi Gemini mang `propertyOrdering` của truyện bé (hook, answer_vi, scenes…) mà truyện cel không
    có -> Gemini 404 «Requested entity was not found» ở mọi model. Bắt schema đúng chỗ gửi đi (call_gemini) trên đường
    story.write; schema truyện bé cũng không được nhắc trường không có."""
    import json as _json

    import asyncio

    import prompt_engine
    from rmvideo.cel import story
    from rmvideo.kids import prompts as kprompts
    from rmvideo.kids import story as kstory
    from rmvideo.kids import writer
    sent = []
    ex = story.example_story()

    async def call_gemini(prompt, schema=None, **kw):
        sent.append((kw.get("model"), schema))
        return _json.dumps(ex)
    monkeypatch.setattr(prompt_engine, "call_gemini", call_gemini)
    brief = dict(story.brief_for([], door=ex["door"]), narrator=ex["narrator"], villain=ex["villain"])
    asyncio.run(story.write(brief, models=("m1",), log=lambda s: None))
    assert [m for m, _ in sent] == ["m1"] * 3                 # 1.18.0: viết lời, biên tập, dựng cảnh
    for (_m, sch), want in zip(sent, (story.lines_schema(), story.edit_schema(), story.shots_schema())):
        assert sch["propertyOrdering"] == list(sch["properties"]) == list(want["properties"])
    assert list(story.gemini_schema()["properties"]) == list(story.schema()["properties"])
    kids = writer.gemini_schema(kprompts.schema(kstory.load()))
    assert set(kids["propertyOrdering"]) <= set(kids["properties"])
    assert writer.gemini_schema({"type": "object", "properties": {"b": {}, "a": {}}}, order=("a", "zz"))["propertyOrdering"] == ["a", "b"]


def test_cel_models_are_unique(monkeypatch):
    import config
    from rmvideo.app.flow import cel as flow_cel
    monkeypatch.setattr(config, "CEL_GEMINI_MODEL", "")
    monkeypatch.setattr(config, "CEL_GEMINI_REVISE_MODEL", "")
    monkeypatch.setattr(config, "KIDS_GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setattr(config, "KIDS_GEMINI_REVISE_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODELS", "")
    assert flow_cel.models() == ["gemini-4-hydrogen", "gemini-3.5-flash-lite"]
    monkeypatch.setattr(config, "CEL_GEMINI_MODEL", "x")
    monkeypatch.setattr(config, "GEMINI_MODEL", "y")
    assert flow_cel.models() == ["x", "gemini-3.5-flash-lite", "y"]


def test_default_gemini_models_avoid_hydrogen(monkeypatch):
    """1.18.1: gemini-4-hydrogen 503 liên tục (04/12) -> mặc định gemini-3.5-flash-lite (free tier rộng); cả ba ô cùng một
    model thì cel vẫn có model dự phòng chung khi quá tải."""
    import config
    from rmvideo.app import settings
    from rmvideo.app.flow import cel as flow_cel
    defaults = {s.key: s.default for s in settings.SCHEMA}
    assert defaults["KIDS_GEMINI_MODEL"] == "gemini-3.5-flash-lite" and defaults["CEL_GEMINI_MODEL"] == ""
    assert not [k for k, v in defaults.items() if "hydrogen" in str(v)]
    for k in ("CEL_GEMINI_MODEL", "CEL_GEMINI_REVISE_MODEL"):
        monkeypatch.setattr(config, k, "")
    for k in ("KIDS_GEMINI_MODEL", "KIDS_GEMINI_REVISE_MODEL", "GEMINI_MODEL", "GEMINI_FALLBACK_MODELS"):
        monkeypatch.setattr(config, k, defaults[k])
    assert flow_cel.models() == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash"]


def test_gemini_schema_has_no_array_bounds_but_keeps_enums():
    """1.17.2 (job #48): Gemini 400 «schema produces a constraint that has too many states» — mảng có giới hạn độ dài lồng
    nhau. Schema gửi đi không còn minItems/maxItems ở đâu cả, vẫn giữ enum; đối tượng lồng có thứ tự trường hợp lệ."""
    import json as _json

    from rmvideo.cel import story
    sch = story.gemini_schema()
    dumped = _json.dumps(sch)
    assert not any(k in dumped for k in ('"minItems"', '"maxItems"', '"minimum"', '"maximum"'))
    shot = sch["properties"]["shots"]["items"]
    assert shot["properties"]["set"]["enum"] and shot["properties"]["chars"]["items"]["properties"]["pose"]["enum"]

    def walk(node):
        if isinstance(node, dict):
            if "propertyOrdering" in node:
                assert node["propertyOrdering"] == list(node["properties"]), node["propertyOrdering"]
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(sch)
    assert "minItems" in _json.dumps(story.schema())         # schema gốc (bộ kiểm / tài liệu) vẫn giữ giới hạn


def test_line1_numbers_minor_length_and_json_shape(monkeypatch):
    """1.17.2 (job #48): câu 1 «Ninety-four dollars…» bị báo thiếu con số; truyện bị bỏ sau 3 lượt chỉ vì một câu 13 / 12 từ
    — lỗi ấy giờ nhận ở lượt cuối (và job Kaggle không từ chối lại); lời nhắc có hình dạng JSON cho chế độ JSON thường."""
    import asyncio
    import copy as _copy
    import json as _json

    import prompt_engine
    from rmvideo.cel import job as cel_job
    from rmvideo.cel import story
    ex = story.example_story()
    for first in ("Ninety-four dollars in pies, gone in one week.", "My landlord came back on a Monday with a new fee.",
                  "Three weeks before Christmas my boss cut my hours."):
        st = _copy.deepcopy(ex)
        st["narration"][0] = first
        assert not [e for e in story.problems(st) if e.startswith("line 1 must contain")], first
    st = _copy.deepcopy(ex)
    st["narration"][0] = "My landlord said the rent was going up again soon."
    assert "line 1 must contain a number, date or dollar amount" in story.problems(st)

    long = _copy.deepcopy(ex)                                   # câu 9 dài 13 từ (giới hạn 12): lỗi nhỏ
    long["narration"][8] = " ".join(["word"] * 13)
    errs = story.problems(long)
    assert errs and all(story.is_minor(e) for e in errs), errs
    worse = _copy.deepcopy(ex)
    worse["narration"][8] = " ".join(["word"] * 16)
    assert not all(story.is_minor(e) for e in story.problems(worse))

    sent = []

    async def call_gemini(prompt, schema=None, **kw):
        sent.append(prompt)
        return _json.dumps(long)
    monkeypatch.setattr(prompt_engine, "call_gemini", call_gemini)
    brief = dict(story.brief_for([], door=ex["door"]), narrator=ex["narrator"], villain=ex["villain"])
    logs: list[str] = []
    got = asyncio.run(story.write(brief, models=("m",), log=logs.append))
    # lời: 1 + REWRITES lượt (câu 13 từ không sửa) rồi nhận lỗi nhỏ; biên tập: 1; cảnh: 1
    assert len(sent) == story.REWRITES + 3 and got["minor"] and any("lỗi nhỏ" in s for s in logs)
    assert '"narration": ["line 1"' in sent[0] and '"shots": [{"no": 1' in sent[-1]
    import inspect                                               # job Kaggle lọc đúng loại lỗi nhỏ trước khi từ chối
    assert "story_mod.is_minor(e)" in inspect.getsource(cel_job.run_sync)
    assert [e for e in story.problems(got) if not story.is_minor(e)] == []
