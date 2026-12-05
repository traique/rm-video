"""1.19.0 (job #56, 05/12): xem video như người Mỹ — lời kể đều như máy đọc danh sách (20 câu 5–9 từ, không câu trích nào),
giọng Kokoro phẳng, câu mở chép nguyên câu mẫu trong lời nhắc, lá thư che mặt / áp tai thay điện thoại, −15,7 LUFS thay vì
−14, phụ đề sát vùng chữ Shorts. Sửa: thẻ biểu cảm + Chatterbox Turbo (máy nghe kiểm từng câu, lệch thì đọc lại, Kokoro dự
phòng), bộ kiểm nhịp, nghỉ giữa câu theo nhịp, đạo cụ theo tư thế, chuẩn âm lượng hai lượt, phụ đề cao hơn."""
from __future__ import annotations

import math
import os
import subprocess
import wave

import numpy as np
import pytest

from rmvideo.cel import H, SUB_BOTTOM, job, story, tts, vtags

JOB56 = """My landlord raised my rent $400 on Tuesday.
Mr. Haskett tapped his paper on my door frame.
He said my lease allowed an immediate adjustment.
I pushed my hair back and nodded slowly.
My bank account showed $300 left.
He laughed one dry ha and walked away.
I sat at my kitchen table with Sam.
Sam drank his coffee and opened my PDF lease.
He scrolled down to page nine.
Clause nine required 60 days written notice.
Mr. Haskett gave me zero days.
I typed a formal demand on my office computer.
I cited municipal tenant code 4.2.
I printed four copies and attached receipts.
I slid the envelope under his office door.
Three days later, my phone buzzed.
Mr. Haskett wiped his forehead with a handkerchief.
He asked if we could negotiate the terms.
I pointed to my printed ledger on his desk.
My rent dropped $400 on Tuesday.""".splitlines()


# ------------------------------------------------------------------------------------------------ thẻ biểu cảm

def test_tags_are_found_stripped_and_checked():
    line = "So I did. [chuckle] All eleven pages."
    assert vtags.found(line) == ["chuckle"] and vtags.unknown(line) == []
    assert vtags.spoken(line) == "So I did. All eleven pages."
    assert vtags.spoken("[sigh] I had $300 left.") == "I had $300 left."
    assert vtags.spoken("He paused [Clear  Throat], then read it.") == "He paused, then read it."
    assert vtags.found("[Clear  Throat] Page nine.") == ["clear throat"]
    assert vtags.unknown("[whispers] fine.") == ["whispers"]
    assert vtags.count(["[sigh] a", "b [laugh] c [gasp]"]) == 3
    assert story.words("[sigh] He gave me twelve.") == ["He", "gave", "me", "twelve"]


def test_tag_rules_in_the_checker():
    st = story.example_story()
    brief = {"door": "landlord_rent", "narrator": "dale", "villain": "haskett"}
    assert story.problems(st, brief) == [] and vtags.count(st["narration"]) == 2
    bad = {**st, "narration": ["[sigh] " + st["narration"][0], *st["narration"][1:]]}
    assert "line 1 must not have a sound tag (the hook starts on the first word)" in story.line_problems(bad, brief)
    bad = {**st, "narration": [*st["narration"][:4], "[whispers] I asked again.", *st["narration"][5:]]}
    assert any("unknown sound tag" in e for e in story.line_problems(bad, brief))
    bad = {**st, "narration": [*st["narration"][:4], "I asked. *sighs* Again.", *st["narration"][5:]]}
    assert any("writes a sound as text" in e for e in story.line_problems(bad, brief))
    many = [x if i in (0, len(st["narration"]) - 1) else ("[sigh] " + x if i % 2 else x)
            for i, x in enumerate(st["narration"])]
    errs = story.line_problems({**st, "narration": many}, brief)
    assert any(e.startswith(f"at most {vtags.MAX_TAGS} sound tags") for e in errs)
    two = list(st["narration"])
    two[3], two[4] = "[sigh] " + two[3], "[gasp] " + two[4]
    errs = story.line_problems({**st, "narration": two}, brief)
    assert "rhythm: sound tags in two lines in a row (lines 4-5)" in errs and story.is_minor("rhythm: x")


def test_job56_narration_is_flagged_as_flat_and_example_is_not():
    errs = story.rhythm_problems(JOB56)
    assert "rhythm: needs at least 2 short punch lines of 2-4 words" in errs
    assert any(e.startswith("rhythm: lines 1-4 are all the same length") for e in errs)
    assert "rhythm: quote someone at least once (He said, \"...\")" in errs
    assert all(story.is_minor(e) for e in errs)                  # nhịp là lỗi nhỏ: xin sửa, không bỏ truyện
    assert story.rhythm_problems(story.example_story()["narration"]) == []


def test_pauses_follow_the_rhythm_and_the_last_line_loops_fast():
    lines = ["My rent went up $400 on a Tuesday.", "Why would he do that?", "He gave me zero.",
             "I read the lease twice, every single page of it...", "Page nine had the answer for me.",
             "My rent went down $400 on a Tuesday."]
    assert story.tails(lines) == [story.TAIL, story.PAUSE_MID, story.PAUSE_MID, story.PAUSE_LONG, story.PAUSE_SETUP,
                                  story.TAIL]
    st = story.example_story()
    secs = story.est_seconds(st)
    assert secs > sum(story.est_durs(st)) + story.TAIL * len(st["narration"])


def test_subtitles_never_show_tags():
    st = story.example_story()
    durs = story.est_durs(st)
    shots = story.build_shots(st, durs)
    rows = story.narration_lines(st, shots, durs)
    assert all("[" not in r[0] for r in rows) and rows[7][0] == "He gave me twelve."


def test_prompts_carry_the_new_craft_rules():
    brief = {"door": "landlord_rent", "narrator": "dale", "villain": "haskett"}
    p = story.prompt_for(brief)
    assert "My landlord raised my rent $400" not in p                 # không đưa câu mẫu của chính cửa đang viết
    assert "RHYTHM (checked by code)" in p and "[clear throat]" in p and "COST the villain" in p
    assert "Quote people" in p and "actually SAY out loud" in p and "phone call" in p
    for door in story.HOOK_EXAMPLES:
        for _ in range(10):
            assert story.hook_example(door) != story.HOOK_EXAMPLES[door]
    e = story.edit_prompt_for(story.example_story(), brief)
    assert "WHY the villain folds" in e and "a phrase no American would say" in e and "jump in place or time" in e


# ------------------------------------------------------------------------------------------------ giọng đọc

def test_match_ignores_numbers_tags_and_punctuation():
    assert tts.match("So I did. All eleven pages.", "So I did. All 11 pages.") == 1.0
    assert tts.match("[sigh] I had $300 in the bank.", "I had three hundred dollars in the bank.") == 1.0
    assert tts.match("He gave me zero days.", "He gave me zero days. He gave me zero days.") < tts.MATCH_OK   # lặp
    assert tts.match("Sixty days written notice. He gave me zero.", "on a Tuesday") < tts.MATCH_MIN       # nuốt câu
    assert tts.dur_ok("He gave me zero.", 1.4) and not tts.dur_ok("He gave me zero.", 9.0)
    assert tts.dur_ok("[sigh] He gave me zero.", 2.0) and not tts.dur_ok("My landlord raised my rent today.", 0.4)


def test_best_take_retries_until_the_listener_agrees(monkeypatch):
    line = "Sixty days written notice. He gave me zero."
    heard = {1: "on a Tuesday", 2: "Sixty days written notice. He gave me zero."}
    takes = {k: np.full(int(3.2 * tts.SR), 0.1 * k, dtype=np.float32) for k in (1, 2, 3)}
    monkeypatch.setattr(tts, "heard", lambda a, sr=tts.SR: heard.get(int(round(a[0] * 10)), ""))
    a, score, n = tts.best_take(line, lambda k: takes[k])
    assert n == 2 and score == 1.0 and a[0] == pytest.approx(0.2)
    monkeypatch.setattr(tts, "heard", lambda a, sr=tts.SR: "nothing like it")
    a, score, n = tts.best_take(line, lambda k: takes[k])
    assert n == tts.TRIES and score < tts.MATCH_MIN
    monkeypatch.setattr(tts, "heard", lambda a, sr=tts.SR: None)          # không có máy nghe: chỉ xét thời lượng
    assert tts.best_take(line, lambda k: takes[k])[1:] == (1.0, 1)


def test_chatterbox_missing_falls_back_to_kokoro_with_a_note(tmp_path, monkeypatch):
    def broken():
        raise ModuleNotFoundError("No module named 'chatterbox'")
    monkeypatch.setattr(tts, "reference", lambda v, d: str(tmp_path / "ref.wav"))
    monkeypatch.setattr(tts, "_chatterbox", broken)
    said: list[str] = []
    monkeypatch.setattr(tts, "synth_kokoro", lambda text, voice, speed=1.0: said.append(text) or np.zeros(tts.SR, np.float32))
    stats: dict = {}
    clips = tts.synth_lines(["[sigh] He gave me zero.", "Page nine."], "am_michael", str(tmp_path), "chatterbox",
                            log=lambda s: None, stats=stats)
    assert len(clips) == 2 and stats["engine"] == "kokoro" and "Chatterbox không nạp được" in stats["fallback"]
    assert said == ["[sigh] He gave me zero.", "Page nine."]           # synth_kokoro tự bỏ thẻ (normalize(vtags.strip))


def test_chatterbox_lines_are_checked_and_bad_ones_go_to_kokoro(tmp_path, monkeypatch):
    monkeypatch.setattr(tts, "reference", lambda v, d: str(tmp_path / "ref.wav"))
    monkeypatch.setattr(tts, "_chatterbox", lambda: object())
    monkeypatch.setattr(tts, "_asr", lambda: True)
    monkeypatch.setattr(tts, "synth_chatterbox", lambda text, ref, seed=0: np.full(int(2.0 * tts.SR), 0.05, np.float32))
    monkeypatch.setattr(tts, "heard", lambda a, sr=tts.SR: "He gave me zero.")
    monkeypatch.setattr(tts, "synth_kokoro", lambda text, voice, speed=1.0: np.zeros(int(1.5 * tts.SR), np.float32))
    stats: dict = {}
    clips = tts.synth_lines(["He gave me zero.", "Clause nine required sixty days written notice."], "am_michael",
                            str(tmp_path), "chatterbox", log=lambda s: None, stats=stats)
    assert stats["engine"] == "chatterbox" and stats["kokoro_lines"] == [2] and stats["retries"] == tts.TRIES - 1
    assert stats["match"][0] == 1.0 and clips[0][1] == pytest.approx(2.0, abs=0.01) and clips[1][1] == pytest.approx(1.5, abs=0.01)


def test_engine_comes_from_the_setting_and_reaches_kaggle(monkeypatch):
    import cel_auto
    import config
    import kaggle_worker
    from rmvideo.app import settings
    assert settings.BY_KEY["CEL_TTS"].default == "chatterbox"
    for v, want in (("", "chatterbox"), ("kokoro", "kokoro"), ("weird", "chatterbox")):
        monkeypatch.setattr(config, "CEL_TTS", v, raising=False)
        assert cel_auto.tts() == want
    pip = kaggle_worker.PIP_CEL
    assert "chatterbox-tts==0.1.7" in pip and "faster-whisper" in pip and "'transformers>=5.2'" in pip
    assert pip.index("kokoro==0.9.4") < pip.index("; pip install -q --no-deps chatterbox-tts")   # hỏng Chatterbox không chặn Kokoro

    class J:
        id = 7
    monkeypatch.setattr(kaggle_worker, "_common", lambda spec: spec)
    assert kaggle_worker.cel_spec(J(), {"narration": []}, tts="kokoro")["tts"] == "kokoro"
    assert kaggle_worker.cel_spec(J(), {"narration": []})["tts"] == "chatterbox"


# ------------------------------------------------------------------------------------------------ hình + tiếng

def test_props_follow_the_pose():
    from rmvideo.cel.cast import dale, human, maya
    from rmvideo.cel.shot import pose_name_at
    ch = dale.build("three_quarter")
    assert [p.name for p in ch.slots["prop"]] == ["prop_letter", "prop_phone", "prop_coffee", "prop_none"]
    assert ch.part("prop").name == "prop_letter"                         # mặc định: đạo cụ riêng của nhân vật
    assert human.prop_for("phone_ear", "letter") == "phone" and human.prop_for("sit_phone_ear", "letter") == "phone"
    assert human.prop_for("facepalm", "letter") == "none" and human.prop_for("think", "coffee") == "none"
    assert human.prop_for("hold_prop", "letter") == "letter"
    assert maya.build("front").part("prop").name == "prop_phone"
    poses = [(0.0, "hold_prop"), (1.0, "phone_ear")]
    assert pose_name_at(poses, 1.2, 0.6) == "hold_prop" and pose_name_at(poses, 1.31, 0.6) == "phone_ear"


def _face_overlap(key: str, pose: str) -> float:
    import importlib

    from PIL import Image

    from rmvideo.cel.cast import human
    from rmvideo.cel.rig import blit
    mod = importlib.import_module(f"rmvideo.cel.cast.{key}")
    ch = mod.build("three_quarter")
    default = ch.slots["prop"][0].name.removeprefix("prop_")
    act = {"head": "head_neutral", "prop": "prop_" + human.prop_for(pose, default)}
    ms = ch.matrices((540, 1300), mod.POSES[pose], 1.0, False, None, act)
    masks = {}
    for slot in ("head", "prop"):
        c = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        blit(c, ch.part(slot, act).image, ms[slot])
        masks[slot] = np.asarray(c.getchannel("A")) > 128
    return float((masks["head"] & masks["prop"]).sum() / max(1, masks["head"].sum()))


@pytest.mark.parametrize("key,pose", [("dale", "phone_ear"), ("dale", "facepalm"), ("dale", "think"),
                                      ("haskett", "phone_ear"), ("haskett", "facepalm")])
def test_props_never_cover_the_face(key, pose):
    assert _face_overlap(key, pose) < 0.05          # trước 1.19.0: lá thư che 16 % / 32 % / 21 % mặt


def _tone(path: str, lufs_off: float) -> None:
    sr = 24000
    t = np.arange(int(sr * 6)) / sr
    env = (np.sin(2 * math.pi * 3 * t) > -0.3).astype(np.float32)          # «câu» và «nghỉ» xen kẽ như lời kể
    a = 0.2 * env * np.sin(2 * math.pi * 220 * t) * 10 ** (lufs_off / 20)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


@pytest.mark.parametrize("off", [-14.0, 0.0, 8.0])
def test_two_pass_loudness_hits_minus_14(tmp_path, off):
    src = str(tmp_path / "track.wav")
    _tone(src, off)
    out = job.normalize_track(src, str(tmp_path / "norm"))
    assert out and os.path.exists(out)
    st = str(tmp_path / "st.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-af", "aresample=48000:ochl=stereo", st], check=True)
    lufs, tp = job.measure_lufs(st) or (0.0, 0.0)
    assert lufs == pytest.approx(job.TARGET_LUFS, abs=0.6) and tp <= -0.5


def test_subtitles_sit_above_the_shorts_caption_area():
    assert SUB_BOTTOM >= 480 and H - SUB_BOTTOM <= 1440
