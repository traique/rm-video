"""1.12.0 — theo bài «3 nhà tù của Shorts» (30/11): (1) kết video không màn ôn từ / kêu theo dõi, video tự lặp; (2) nhịp hình
dày hơn — mỗi cảnh 2-4 cú máy, nảy zoom ở từ khoá; (3) ý truyện mở «cửa» cho người lần đầu thấy kênh, xoay vòng cửa."""
import asyncio
import json
import os
import random
import subprocess

import pytest

import config
import prompt_engine
from rmvideo.kids import pitch, render, story
from rmvideo.media import ff
from test_kids import DATA, _png, _wav

T0 = 1_800_000_000.0


def _render(tmp_path, monkeypatch, ending, music=True, n=8, voice=3.2):
    """Dựng nhỏ thật (180x320, 12 fps), ghi lại các lệnh ffmpeg."""
    import kids_auto
    seen: list = []
    real = ff._run_ffmpeg

    async def spy(*args, **kw):
        seen.append(list(args))
        return await real(*args, **kw)
    monkeypatch.setattr(ff, "_run_ffmpeg", spy)
    brief = story.pick(DATA, [], random.Random(2))
    en = brief["words"][0]["en"]
    imgs = [_png(str(tmp_path / f"i{k}.png"), k * 30) for k in range(n)]
    clips = [{"path": _wav(str(tmp_path / f"v{k}.wav"), voice)} for k in range(n)]
    texts = [f"Cảnh {k + 1}: Thỏ Trắng nói {en} với Gấu Nâu. Ôi, nhanh lên nào! Gấu Nâu chạy, Thỏ Trắng cười." for k in range(n)]
    mus = None
    if music:
        mus = str(tmp_path / "m.mp3")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=6", "-c:a",
                        "libmp3lame", mus], check=True)
    out = str(tmp_path / f"out_{ending}.mp4")
    recap = ({"path": _wav(str(tmp_path / "recap.wav"), 3.0)}, story.recap_text(brief, cta="Theo dõi kênh nha!"))
    hook = ({"path": _wav(str(tmp_path / "hook.wav"), 1.2)}, "Ai lấy bàn chải của Gấu Nâu?", "BÀN CHẢI ĐÂU?")
    res = asyncio.run(render.render(imgs, clips, texts, brief, out, str(tmp_path), music=mus, title="T",
                                    channel=kids_auto.channel(), W=180, H=320, fps=12, rnd=random.Random(1), recap=recap,
                                    hook=hook, hook_scene=2, ending=ending))
    main = next(a for a in seen if "-filter_complex" in a and a[-1] == out)
    return res, main, out


# ---------------- (1) kết lặp ----------------

def test_plan_loop_tail_vs_recap_outro():
    durs = [3.0] * 8
    rec = render.plan(durs, random.Random(1), recap_dur=4.0, hook_dur=1.5)
    loop = render.plan(durs, random.Random(1), recap_dur=4.0, hook_dur=1.5, tail=render.LOOP_TAIL)
    assert loop["ending"] == "loop" and rec["ending"] == "recap"
    assert loop["length"] == pytest.approx(loop["outro_at"] + render.LOOP_TAIL, abs=1e-3)
    assert rec["length"] - loop["length"] == pytest.approx(rec["length"] - rec["outro_at"] - render.LOOP_TAIL, abs=1e-3)
    assert rec["length"] - rec["outro_at"] >= render.OUTRO                         # bản cũ: màn kết ≥ 3 giây + câu ôn từ
    assert "drawbox" not in render.overlays(loop, "", [], [], {}, 180, 320, "/tmp")
    assert "drawbox" in render.overlays(rec, "", [], [], {}, 180, 320, "/tmp")
    g = render.card_graph("[a]", "[b]", -1, -1, loop, 180, 320)
    assert g == "[a]null[b]"                                                        # không bảng «Hôm nay bé học»
    assert "afade=t=out:st=" in render.audio_graph(0, 1, -10, 40.0, fade_out=render.LOOP_TAIL)
    assert f"d={render.LOOP_TAIL:.2f}" in render.audio_graph(0, 1, -10, 40.0, fade_out=render.LOOP_TAIL)


def test_loop_ending_render_has_no_recap_no_end_card(tmp_path, monkeypatch):
    res, main, out = _render(tmp_path, monkeypatch, "loop")
    pl = res["plan"]
    assert res["ending"] == "loop" and pl["ending"] == "loop"
    assert res["length"] == pytest.approx(pl["outro_at"] + render.LOOP_TAIL, abs=1e-3)
    assert not any(os.path.basename(a) == "card_end.png" for a in main)             # không bảng từ cuối
    assert "Hôm nay mình học" not in res["srt"] and "Theo dõi" not in res["srt"]   # không đọc ôn từ / lời kêu theo dõi
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                               capture_output=True, text=True).stdout)
    assert dur == pytest.approx(res["length"], abs=0.1)
    # «Ôn từ» (như 1.11): còn bảng kết, màn kết dài hơn
    (tmp_path / "r").mkdir()
    res2, main2, _o = _render(tmp_path / "r", monkeypatch, "recap")
    assert res2["ending"] == "recap" and any(os.path.basename(a) == "card_end.png" for a in main2)
    assert res2["length"] - res2["plan"]["outro_at"] >= render.OUTRO


def test_kids_job_loop_skips_recap_voice(tmp_path, monkeypatch):
    """KIDS_ENDING=loop: job trên Kaggle không đọc câu ôn từ (đỡ giờ đọc giọng), render nhận ending=loop, recap=None."""
    import kaggle_job
    import kids_auto
    from rmvideo.kids import images as images_mod
    from rmvideo.kids import job as kids_job
    from test_kids import _good_story, _qa_small
    brief = story.pick(DATA, [], random.Random(2))
    st = story.normalize(_good_story(brief), DATA)
    monkeypatch.setattr(images_mod, "generate", lambda plist, seeds, out_dir, *a, **kw: [
        _png(os.path.join(os.makedirs(out_dir, exist_ok=True) or out_dir, f"scene_{k + 1:02d}.png"), k * 30)
        for k in range(len(plist))])
    got: dict = {}

    async def fake_render(images, clips, texts, brief, out, tmp, **kw):
        got.update(kw)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=180x320:d=1", "-pix_fmt", "yuv420p",
                        out], check=True)
        return {"length": 1.0, "plan": {}, "srt": "", "ass": "", "music_gain_db": None, "hits": [], "sfx": {},
                "fx": "full", "subs": True, "punches": 0}
    monkeypatch.setattr(render, "render", fake_render)
    monkeypatch.setattr(kids_job, "qa_video", _qa_small)
    spoken: list = []

    def make_synth(spec, ref):
        async def synth(items, tmp):
            spoken.extend(it[1] for it in items)
            return {it[0]: {"path": _wav(os.path.join(tmp, f"v{it[0]}.wav"), 0.5), "words": None} for it in items}
        return synth
    monkeypatch.setattr(kaggle_job, "make_synth", make_synth)
    spec = {"kind": "kids", "brief": brief, "data": DATA, "voice": {"engine": "vieneu", "name": "Thục Đoan", "multi": False,
                                                                   "en": ""},
            "image": {"model": "schnell", "check": False}, "llm": {}, "channel": kids_auto.channel(), "music": None,
            "story": st, "ending": "loop"}
    res = asyncio.run(kids_job.run(spec, str(tmp_path / "w")))
    assert res["ok"] and got["ending"] == "loop" and got["recap"] is None
    assert not any("Hôm nay mình học" in t for t in spoken)
    spec["ending"] = "recap"
    spoken.clear()
    asyncio.run(kids_job.run(spec, str(tmp_path / "w2")))
    assert got["ending"] == "recap" and got["recap"] and any("Hôm nay mình học" in t for t in spoken)


def test_setting_reaches_kaggle_spec(monkeypatch):
    from rmvideo.app import settings as sch
    assert sch.BY_KEY["KIDS_ENDING"].default == "loop" and sch.BY_KEY["KIDS_ENDING"].choices == ("loop", "recap")
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kaggle_worker.py"),
               encoding="utf-8").read()
    assert '"ending": "recap" if str(getattr(config, "KIDS_ENDING", "loop")) == "recap" else "loop"' in src


# ---------------- (2) nhịp hình ----------------

def test_punch_plan_three_or_four_shots_per_scene_at_word_gaps():
    pl = render.plan([4.5] * 8, random.Random(3), hook_dur=1.5, tail=render.LOOP_TAIL)
    words = []
    for i, sc in enumerate(pl["scenes"]):                # mỗi cảnh: 9 từ, hết câu sau từ thứ 3 và 6
        t = sc["voice_at"]
        for k in range(9):
            tok = "chạy." if k in (2, 5) else ("nè," if k == 7 else "bạn")
            words.append((t, t + 0.4, tok, i))
            t += 0.5
    heads = [[("a bear head", [0.2, 0.2, 0.4, 0.4]), ("a cat head", [0.6, 0.3, 0.85, 0.55])]] * 8
    pp = render.punch_plan(pl, words, heads, ["bear"] * 8)
    assert len(pp) == 8
    for k, v in pp.items():
        sc = pl["clips"][k]
        L = min(sc["end"], pl["outro_at"]) - sc["start"]
        assert len(v["cuts"]) + 1 == max(2, min(render.MAX_SHOTS, int(L / render.SHOT_TARGET + 0.5)))
        edges = [sc["start"], *v["cuts"], min(sc["end"], pl["outro_at"])]
        assert all(b - a >= render.PUNCH_SHOT_MIN - 1e-6 for a, b in zip(edges, edges[1:]))
    kinds = [x["kind"] for x in pp[1]["shots"]]
    assert kinds[:3] == ["wide", "close", "medium"]
    if len(kinds) == 4:                                  # cú thứ 4: cận bạn kia (mèo) — phản ứng
        assert (pp[1]["shots"][3]["cx"], pp[1]["shots"][3]["cy"]) == (0.725, 0.425)
    assert (pp[1]["cx"], pp[1]["cy"]) == (0.3, 0.3)       # cú cận: nhân vật chính (gấu)
    shots = sum(len(v["cuts"]) + 1 for v in pp.values())
    assert pl["length"] / (shots + 1) < 2.0              # trung bình mỗi cú máy < 2 giây (1.11: ~3 giây)
    g = render.video_graph(pl, [(1080, 1920)] * 9, 180, 320, 12, {"fade"}, [3.0], "full", punches=pp, shakes=[])
    assert f"concat=n={len(pp[1]['cuts']) + 1}" in g and "2*PI*23" not in g        # nảy nhưng không rung khi shakes=[]
    g2 = render.video_graph(pl, [(1080, 1920)] * 9, 180, 320, 12, {"fade"}, [3.0], "full", punches=pp)
    assert "2*PI*23" in g2                                                           # shakes=None: rung như hits (cũ)


def test_keyword_hits_english_and_exclamations():
    words = [(1.0, 1.3, "Ôi!", 0), (1.4, 1.6, "nhìn", 0), (2.0, 2.3, "kite", 0), (2.5, 2.8, "kìa!", 0),
             (5.0, 5.3, "Kite,", 1), (8.0, 8.3, "đi", 1)]
    assert render.keyword_hits(words, ["kite"]) == [1.0, 2.0, 5.0]                 # «kìa!» gần «kite» quá (< KEY_GAP): bỏ
    assert render.keyword_hits(words, ["kite"], taken=[1.05]) == [2.0, 5.0]        # đã có cú nảy tiếng động ở 1.05
    assert render.keyword_hits(words, []) == [1.0, 2.5]


def test_real_render_pace_and_shots(tmp_path, monkeypatch):
    res, main, _out = _render(tmp_path, monkeypatch, "loop", music=False, voice=3.6)
    assert res["shots"] >= 2 * 8 and res["keys"]                                    # mỗi cảnh ≥ 2 cú máy, có nảy từ khoá
    assert res["pace"] >= 6.0                                                        # ≥ 6 thay đổi / 10 giây (1.11: ~4)
    fc = main[main.index("-filter_complex") + 1]
    assert "concat=n=3" in fc


# ---------------- (3) cửa cho người ngoài ----------------

DOOR_PITCHES = [
    {"kind": "bí ẩn", "door": "giờ đi ngủ", "title": "Ai giấu gối của Gấu Nâu?",
     "premise": "Tới giờ đi ngủ, gối của Gấu Nâu biến mất. Dấu chân nhỏ dẫn ra vườn, hoá ra gió thổi gối lên cành cây.",
     "question": "Ai giấu gối của Gấu Nâu ngay trước giờ đi ngủ?", "answer": "cơn gió", "peek": "góc gối trắng trên cây"},
    {"kind": "đua giờ", "door": "Sinh nhật", "title": "Bánh sinh nhật của Mèo Cam",
     "premise": "Mèo Cam phải làm xong bánh sinh nhật trước khi trời mưa. Bột bay tứ tung, cuối cùng bánh nghiêng mà vẫn ngon.",
     "question": "Mèo Cam có kịp làm xong bánh sinh nhật trước khi mưa không?", "answer": "kịp, nhờ Sóc Nhỏ", "peek": "mây đen"}]


def test_door_of_and_recent_doors():
    assert pitch.door_of("Giờ đi ngủ") == "giờ đi ngủ" and pitch.door_of("sinh nhat") == "sinh nhật, món quà"
    assert pitch.door_of("đánh răng trước khi ngủ") == "đánh răng, tắm rửa"
    assert pitch.door_of("chuyện lạ trong rừng") == "chuyện lạ trong rừng" and pitch.door_of("") == ""
    stories = [{"done_at": 1, "door": "giờ đi ngủ"}, {"done_at": 2}, {"done_at": 3, "door": "ngày đầu đi học"},
               {"title": "đang làm", "door": "bị ốm, uống thuốc"}]
    assert pitch.recent_doors(stories) == ["ngày đầu đi học", "giờ đi ngủ"]


def test_choose_asks_for_doors_and_rotates(monkeypatch):
    calls: list = []

    async def fake(prompt, images=None, schema=None, label="", timeout=60, thinking="", model=""):
        calls.append(prompt)
        if prompt.startswith("Bạn là biên kịch truyện tranh"):
            return json.dumps({"pitches": DOOR_PITCHES}, ensure_ascii=False)
        return json.dumps({"scores": [{"i": 0, "score": 8.5}, {"i": 1, "score": 8.0}], "best": 0})
    monkeypatch.setattr(prompt_engine, "_call_gemini", fake)
    brief = story.pick(DATA, [], random.Random(4))
    stories = [{"created_at": 1, "done_at": 1, "title": "Gối đâu rồi?", "door": "giờ đi ngủ"}]
    got = asyncio.run(pitch.choose(brief, DATA, stories, ["m"], log=lambda s: None))
    assert "giờ đi ngủ; đánh răng, tắm rửa" in calls[0] and "Cửa vừa dùng gần đây (chọn cửa KHÁC): giờ đi ngủ" in calls[0]
    assert '"door": "..."' in calls[0] and "cửa: giờ đi ngủ" in calls[1] and "(5) người LẦN ĐẦU thấy kênh" in calls[1]
    # ý 0 điểm cao hơn 0,5 nhưng cửa «giờ đi ngủ» vừa dùng (-1): chọn ý 1
    assert got["door"] == "sinh nhật, món quà" and got["bonus"] == 0.0
    assert pitch.extra_points({"door": "giờ đi ngủ"}, None, ["giờ đi ngủ"]) == -pitch.DOOR_REPEAT
    from rmvideo.kids import prompts
    brief["pitch"] = {"premise": "x", "title": "T", "door": "sinh nhật, món quà"}
    assert "Chuyện quen thuộc với mọi bé / ba mẹ mà truyện chạm vào: sinh nhật, món quà" in prompts.user_prompt(brief, DATA)


def test_learning_by_door_and_memory(monkeypatch, tmp_path):
    import kids_auto
    from rmvideo.app import yt_insights as yi
    monkeypatch.setattr(config, "KIDS_LEARN", "1", raising=False)

    def rec(door, views):
        return {"title": f"{door} {views}", "kind": "bí ẩn", "slot": "11:00", "main": "orange_cat", "door": door,
                "d3": {"views": views}, "publish": T0}
    rows = [rec("giờ đi ngủ", 3000), rec("giờ đi ngủ", 2500), rec("sinh nhật, món quà", 900), rec("đi lạc, tìm đường về", 20),
            rec("đi lạc, tìm đường về", 10), rec("dọn dẹp đồ chơi", 800), rec("", 700)]
    lr = yi.learn({"videos": {f"V{i}": r for i, r in enumerate(rows)}, "weekly_at": 0, "scope_warned": 0})
    assert lr["doors"]["giờ đi ngủ"]["n"] == 2 and "" not in lr["doors"]
    assert yi.door_bonus("giờ đi ngủ", lr) > 0 > yi.door_bonus("đi lạc, tìm đường về", lr)
    assert yi.door_bonus("bị ốm, uống thuốc", lr) == 0.0 and yi.door_bonus("giờ đi ngủ", None) == 0.0
    assert any("Cửa vào kéo người xem nhiều nhất: «giờ đi ngủ»" in h for h in yi.pitch_hints(lr))
    assert pitch.extra_points({"kind": "bí ẩn", "door": "giờ đi ngủ"}, lr) > yi.kind_bonus("bí ẩn", lr)
    monkeypatch.setattr(kids_auto, "STATE_FILE", str(tmp_path / "k.json"))

    class Job:
        id = 9
    brief = {"lesson": "honesty", "setting": "park", "conflict": "lied", "words": [], "main": "white_rabbit",
             "pitch": {"kind": "bí ẩn", "premise": "Ý.", "title": "T", "door": "giờ đi ngủ"}}
    kids_auto.remember_done(Job, brief, {"title": "T", "scenes": [{"text": "a"}]})
    rec0 = json.load(open(tmp_path / "k.json", encoding="utf-8"))["stories"][-1]
    assert rec0["door"] == "giờ đi ngủ" and pitch.recent_doors([rec0]) == ["giờ đi ngủ"]


# ---------------- phản hồi 01/12: bỏ «ôi chao» ----------------

def test_drop_oi_chao_everywhere():
    cases = {"Ôi chao! Ai nói vậy?": "Ai nói vậy?",
             "Thỏ Trắng reo: «Ôi chao, sách biết nói!»": "Thỏ Trắng reo: «Sách biết nói!»",
             "Bé thấy không, ôi chao, nó lạ quá.": "Bé thấy không, nó lạ quá.",
             "Ôi chao ơi, đẹp quá!": "Đẹp quá!",
             "Thỏ Trắng kêu: «Ôi chao!» Rồi chạy đi.": "Thỏ Trắng kêu: «Ồ!» Rồi chạy đi.",
             "Ôi chao… sách không biết nói.": "Sách không biết nói.",
             "Không có gì cả.": "Không có gì cả.", "Gà ôi chaoxx": "Gà ôi chaoxx"}
    for src, want in cases.items():
        assert story.drop_fillers(src) == want, src
    raw = {"title": "Ôi chao, sách biết nói", "hook": "Ôi chao! Sách biết nói?", "hook_text": "SÁCH BIẾT NÓI",
           "answer_vi": "Sóc Nhỏ", "reveal_scene": 6, "description": "Ôi chao, bé xem nha.",
           "scenes": [{"text": f"Cảnh {i}. Ôi chao, Thỏ Trắng mở sách.", "characters": ["white_rabbit"]} for i in range(8)]}
    st = story.normalize(raw, DATA)
    blob = " ".join([st["title"], st["hook"], st["description"], *[s["text"] for s in st["scenes"]]]).lower()
    assert "ôi chao" not in blob and st["hook"] == "Sách biết nói?" and st["scenes"][0]["text"] == "Cảnh 0. Thỏ Trắng mở sách."
    assert "Ôi chao" not in DATA["characters"]["white_rabbit"]["quirk_vi"]       # câu cửa miệng cũ của Thỏ Trắng


# ---------------- phản hồi 01/12 «xem lại kịch bản, tính cách nhân vật» ----------------

def test_character_profiles_are_full_and_have_no_catchphrases():
    for key, c in DATA["characters"].items():
        for f in ("personality_vi", "quirk_vi", "want_vi", "fear_vi", "speech_vi", "bond_vi"):
            assert len(c.get(f, "")) >= 12, (key, f)
        low = (c["quirk_vi"] + c["personality_vi"]).lower()
        for bad in ("ôi chao", "câu cửa miệng", "hả? sao vậy", "thêm «meo»"):
            assert bad not in low, (key, bad)
    txt = story.cast_text(DATA["characters"])
    assert txt.count("\n") == 3 and "- Thỏ Trắng:" in txt and "thói quen:" in txt and "cách nói:" in txt and "với các bạn:" in txt
    assert story.cast_text(DATA["characters"], ["orange_cat"]).startswith("- Mèo Cam:") and "Gấu Nâu:" not in \
        story.cast_text(DATA["characters"], ["orange_cat"])


def test_profiles_reach_pitch_writer_and_revise_prompts():
    from rmvideo.kids import prompts
    brief = story.pick(DATA, [], random.Random(4))
    u = prompts.user_prompt(brief, DATA)
    assert "HỒ SƠ bốn bạn" in u and "ôm má" in u and "cách nói:" in u and "KHÔNG bịa câu cửa miệng" in u
    assert "không phải tiếng kêu" in u and "KHÔNG bẻ lái sang chuyện khác ở cảnh 7-8" in u and "câu cửa miệng, cử chỉ quen" not in u
    rv = prompts.REVISE_CHECK
    assert "11b. ĐÚNG NGƯỜI" in rv and "Đổi tên nhân vật cho nhau" in rv and "Bạn chính có dùng nét riêng / câu cửa miệng" not in rv
    assert "gọi tên đáp án không" in rv and "Cảnh 7-8 có TIẾP câu chuyện" in rv
    assert "Hồ sơ bốn bạn nhỏ" in pitch.PITCH_PROMPT and "(6) ý có ĐÚNG NGƯỜI" in pitch.JUDGE_PROMPT


def test_guards_on_video_31_script():
    """Truyện video 31 (bản 1.11.1): manh mối gọi tên đáp án ở cảnh 2, câu dạy «book» chen cảnh 5 ngay trước lộ đáp án."""
    texts = ["Xào xạc! Tiếng động lạ phát ra từ cuốn sách. Thỏ Trắng hỏi: «Ai nói vậy?»",
             "Thỏ Trắng nhón chân bước tới gần. Bé có thấy cái đuôi của Sóc Nhỏ ló ra không?",
             "Lách cách! Thỏ Trắng chạm tay, nhảy tưng tưng: «Chắc ai trêu mình đây!»",
             "Bỗng cuốn sách lại thì thầm khe khẽ. Thỏ Trắng run rẩy lấy hết can đảm…",
             "Thỏ Trắng tai cụp xuống: «Sách không biết nói nha.»",
             "Sóc Nhỏ ló đầu ra cười: Sóc Nhỏ trốn sau kệ sách để đọc truyện cho Thỏ Trắng!",
             "Thỏ Trắng reo lên: «Cùng đọc!» Rồi hai bạn lật sách đọc.",
             "Thỏ Trắng và Sóc Nhỏ cùng đọc truyện cười khúc khích."]
    st = {"answer_vi": "Sóc Nhỏ", "reveal_scene": 6, "scenes": [{"text": t} for t in texts]}
    probs = story.suspense_problems(st, texts)
    assert any("bị lộ ở cảnh 2" in p for p in probs)
    texts[1] = "Thỏ Trắng nhón chân bước tới gần. Bé có thấy cái đuôi màu vàng ló ra không?"
    assert story.suspense_problems(dict(st, scenes=[{"text": t} for t in texts]), texts) == []
    # tên bạn là đáp án vẫn được xuất hiện sớm như nhân vật thường; cụm đáp án dài thì cả cụm mới tính là lộ
    assert not story.answer_spoiled("Sóc Nhỏ", "Thỏ Trắng gặp Sóc Nhỏ ngoài sân.")
    assert story.answer_spoiled("Sóc Nhỏ mượn giỏ", "Gấu Nâu gặp Thỏ Trắng. Sóc Nhỏ mượn cái giỏ rồi!")
    assert not story.answer_spoiled("Sóc Nhỏ mượn giỏ", "Gấu Nâu thấy dấu chân nhỏ. Dấu chân của ai vậy?")
    brief = {"words": [{"en": "book", "vi": "cuốn sách"}, {"en": "share", "vi": "chia sẻ"}], "main": "white_rabbit"}
    beats = story.add_beats({"answer_vi": "Sóc Nhỏ", "reveal_scene": 6, "scenes": [{"text": t} for t in texts]}, brief, DATA)
    assert all(i not in (4, 5) for _w, i in beats)                        # không chen vào cảnh 5 (trước lộ) và cảnh 6 (lộ)
