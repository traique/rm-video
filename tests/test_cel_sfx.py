"""1.18.0: tiếng hiệu ứng cel tổng hợp bằng NumPy (rmvideo/cel/sfx.py) — đúng nhịp hình, nằm dưới giọng, bật / tắt được."""
from __future__ import annotations

import numpy as np
import pytest

from rmvideo.cel import FPS, sfx, story, tts


def test_library_matches_story_catalog_and_sounds_are_sane():
    assert set(sfx.LIB) == (set(story.SFX) - {"none"}) | {"whoosh"} and set(sfx.TRIM) == set(sfx.LIB)
    for name in sfx.LIB:
        c = sfx.clip(name)
        assert np.isfinite(c).all() and 0.1 <= len(c) / sfx.SR <= 1.2, name
        assert abs(sfx._rms(c) - sfx.TRIM[name]) < 1e-3, name
        assert np.abs(c[-int(0.01 * sfx.SR):]).max() < 0.35 * np.abs(c).max(), name   # tắt dần, không cụt đuôi
        spec = np.abs(np.fft.rfft(c))
        f = np.fft.rfftfreq(len(c), 1 / sfx.SR)
        assert (spec[f >= 150] ** 2).sum() > 0.5 * (spec ** 2).sum(), name        # loa điện thoại vẫn nghe
    assert sfx.clip("pop") is sfx.clip("pop") and not sfx.clip("pop").flags.writeable


def test_events_land_on_first_beat_and_whips():
    st = story.example_story()
    durs = story.est_durs(st)
    shots = story.build_shots(st, durs)
    t0s = story.starts(shots, FPS)
    evs = sfx.events(st, shots, FPS)
    assert evs == sorted(evs)
    named = [(name, i) for _t, name, i in evs if name != "whoosh"]
    assert named == [(s["sfx"], i) for i, s in enumerate(st["shots"]) if s["sfx"] != "none"]
    for t, name, i in evs:
        if name == "whoosh":
            assert shots[i].transition_out == "whip"
            whip_mid = t0s[i] + shots[i].dur + story.WHIP_N / FPS / 2
            assert abs(t + 0.225 - whip_mid) < 0.05                               # đỉnh «vút» giữa 5 khung lia
            continue
        first = min(b["at"] for b in st["shots"][i]["beats"])
        beat_t = round(first * shots[i].dur, 2)                                  # mốc đổi tư thế / nét mặt của build_shots
        poses = [x for c in shots[i].chars for x in (*c.poses, *c.faces) if x[0] > 0]
        assert any(abs(pt - beat_t) < 1e-9 for pt, _ in poses)
        assert abs((t - t0s[i]) - beat_t) * FPS <= 1                             # lệch ≤ 1 khung (kế hoạch: ≤ 2)
    assert sum(1 for _t, n, _i in evs if n == "whoosh") == sum(1 for s in shots if s.transition_out == "whip")


@pytest.mark.parametrize("talk", [True, False])
def test_mix_sits_under_voice_and_ducks(tmp_path, talk):
    sr = tts.SR
    t = np.arange(int(4.0 * sr)) / sr
    voice = (0.3 * np.sin(2 * np.pi * 180 * t) * (t < 2.0)).astype(np.float32)   # có lời 0–2 s, im 2–4 s
    path = str(tmp_path / "track.wav")
    tts.write_wav(path, voice, sr)
    at = 1.0 if talk else 3.0
    rep = sfx.mix(path, [(at, "ding", 4), (9.0, "pop", 5)])                     # 9 s: ngoài đường tiếng -> bỏ
    assert rep == [{"t": at, "sfx": "ding", "shot": 5, "duck": talk}]
    out, _ = tts.read_wav(path)
    added = out - voice
    seg = added[int(at * sr): int((at + 0.3) * sr)]
    v_rms = 0.3 / np.sqrt(2)
    want = sfx.SFX_REL * v_rms * (sfx.DUCK if talk else 1.0) * sfx.TRIM["ding"]
    assert 0.3 * want < np.sqrt(np.mean(seg ** 2)) < 1.5 * want                 # dưới giọng ~6 dB (+ duck khi có lời)
    assert np.abs(added[: int((at - 0.01) * sr)]).max() < 2e-3                    # không vang trước mốc
    assert np.abs(out).max() <= 1.0


def test_mix_on_silent_engine_and_clipping_guard(tmp_path):
    sr = tts.SR
    path = str(tmp_path / "silent.wav")
    tts.write_wav(path, np.zeros(int(2.0 * sr), dtype=np.float32), sr)
    rep = sfx.mix(path, [(0.5, "thud", 0)], rel=50.0)                           # mức cực lớn: phải chặn đỉnh
    out, _ = tts.read_wav(path)
    assert rep[0]["duck"] is False and 0.9 < np.abs(out).max() <= 1.0


def test_setting_and_spec_carry_the_switch(monkeypatch):
    import config
    import cel_auto
    import kaggle_worker
    from rmvideo.app import settings as schema

    assert schema.BY_KEY["CEL_SFX"].default == "1" and "CEL_SFX" in schema.DISPLAY_ORDER
    monkeypatch.setattr(config, "CEL_SFX", "0", raising=False)
    assert cel_auto.sfx_on() is False
    monkeypatch.setattr(config, "CEL_SFX", "1", raising=False)
    assert cel_auto.sfx_on() is True

    class J:
        id = 7
    st = story.example_story()
    assert kaggle_worker.cel_spec(J(), st)["sfx"] is True
    assert kaggle_worker.cel_spec(J(), st, sfx=False)["sfx"] is False


def test_job_skips_sfx_when_off(tmp_path):
    import json

    from rmvideo.cel import job
    spec = {"kind": "cel", "story": story.example_story(), "preview": {"fps": 6, "shots": 2}, "tts": "silent", "procs": 1,
            "sfx": False}
    res = job.run_sync(spec, str(tmp_path / "job"), lambda s: None)
    rep = json.load(open(res["files"]["report.json"], encoding="utf-8"))
    assert rep["sfx"] == []
