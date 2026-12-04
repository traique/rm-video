"""1.18.4 (job #53, 04/12): video hoạt hình 58,5 s dựng xong 15 phút trên Kaggle bị bỏ vì «chỉ 89% khung có chuyển động
(cần ≥ 90%)». Khung «đứng yên» dồn ở cảnh máy đẩy / kéo (đổi dưới 1 điểm ảnh mỗi khung, cảnh rộng còn 11 % khung động);
phụ đề «employment was terminated» rộng 1196 px tràn khung 1080 px."""
from __future__ import annotations

import os

import pytest

from rmvideo.cel import FPS, SUB_MARGIN, W, job, story
from rmvideo.cel.subtitle import SUB_FIT, Subtitler, cards_for, split_words, text_width

ZOOM = {"close_up": 2.05, "medium": 1.20, "wide": 0.96}          # zoom nhỏ nhất của máy đẩy / kéo từng cỡ cảnh


@pytest.mark.parametrize("size", ["close_up", "medium", "wide"])
@pytest.mark.parametrize("move", ["push_in", "pull_out"])
@pytest.mark.parametrize("dur", [2.2, 3.4, 4.0, 6.0])
def test_push_and_pull_drift_about_a_pixel_per_frame(size, move, dur):
    cam = story._camera(size, move, (540.0, 1500.0), dur, False)
    a, b = cam(0.0), cam(dur)
    travel = abs(b.cx - a.cx)
    assert travel == pytest.approx(min(story.PUSH_SPEED[size] * dur, story.PUSH_MAX[size]))
    if story.PUSH_SPEED[size] * dur <= story.PUSH_MAX[size]:           # cảnh thường (≤ ~3,3–4,8 s): ≥ 1 điểm ảnh / khung
        assert travel * ZOOM[size] / (dur * FPS) >= 0.9
    drift = story._camera(size, "drift_right", (540.0, 1500.0), dur, False)
    span = abs(drift(dur).cx - drift(0.0).cx)
    assert travel <= span + 1e-6                                       # không lộ mép bối cảnh xa hơn máy lia
    assert (a.cx + b.cx) / 2 == pytest.approx((drift(0.0).cx + drift(dur).cx) / 2)   # cân hai bên tâm như máy lia


def _fake_video(tmp_path, monkeypatch, ratio: float, changes: float) -> str:
    path = str(tmp_path / "output.mp4")
    with open(path, "wb") as fh:
        fh.write(os.urandom(200_000))
    monkeypatch.setattr(job, "_probe", lambda p: {"dur": 58.5, "w": W, "h": 1920, "audio": True})
    monkeypatch.setattr(job.check, "motion_ratio", lambda p: (ratio, 1755, [0.0] * 1754))
    monkeypatch.setattr(job.check, "changes_per_10s", lambda d, fps: changes)
    return path


def test_motion_near_miss_is_a_warning_not_a_lost_video(tmp_path, monkeypatch):
    measures, probs, warns = job.qa(_fake_video(tmp_path, monkeypatch, 0.89, 14.9))     # đúng số đo job #53
    assert probs == [] and len(warns) == 1 and "89%" in warns[0] and measures["motion"] == 0.89
    measures, probs, warns = job.qa(_fake_video(tmp_path, monkeypatch, 0.6, 3.0))      # khung đơ / dựng hỏng: vẫn bỏ
    assert len(probs) == 2 and warns == []
    measures, probs, warns = job.qa(_fake_video(tmp_path, monkeypatch, 0.97, 14.9))
    assert probs == [] and warns == []


def test_wide_subtitle_cards_are_split_and_long_words_shrink():
    line = "The letter said my employment was terminated effective immediately."
    parts = split_words(line)
    assert " ".join(parts) == line and all(text_width(p) <= SUB_FIT for p in parts), parts
    assert text_width("employment was terminated") > SUB_FIT                      # thẻ cũ của job #53 thật sự tràn
    cs = cards_for([(line, 0.0, 4.0), ("Incomprehensibilities everywhere.", 4.0, 6.0)])
    sub = Subtitler(cs)
    assert sub.safe_violations() == []
    im, (x, _y) = sub._render("Incomprehensibilities")                            # một từ quá rộng: thu chữ
    assert text_width("Incomprehensibilities") > SUB_FIT and x >= SUB_MARGIN and x + im.width <= W - SUB_MARGIN
    assert split_words("My landlord raised my rent four hundred dollars, the day I got laid off.")[0] == "My landlord raised"


def test_subtitles_never_drift_behind_the_voice():
    """Job #53: 19 câu ~3 từ/giây, «Mr.» / «a.m.» thành thẻ riêng, thẻ ngắn kéo tới 1,1 s rồi dồn thẻ sau -> câu cuối (55,7 s)
    hiện phụ đề ở 72 s, sau khi video (58,5 s) đã hết. Giờ mỗi câu chỉ dùng cửa sổ của nó."""
    from rmvideo.cel import SUB_MIN
    from rmvideo.cel.subtitle import SUB_FLASH
    ex = story.example_story()
    lines, t = [], 0.0
    for k in range(19):
        text = "Mr. Haskett fired me at 9 a.m. on a Tuesday." if k % 3 == 0 else ex["narration"][k % len(ex["narration"])]
        dur = len(text.split()) / 3.0                                 # đọc nhanh hơn 2,75 từ/giây
        lines.append((text, t, t + dur))
        t += dur + 0.25
    cs = cards_for(lines, end=t)
    k = 0
    for i, (text, t0, t1) in enumerate(lines):
        stop = lines[i + 1][1] if i + 1 < len(lines) else t
        got, mine = "", []
        while k < len(cs) and len(got) < len(text):
            mine.append(cs[k])
            got = (got + " " + cs[k].text).strip()
            k += 1
        assert got == text and mine[0].t0 == pytest.approx(t0)                     # thẻ đầu đúng lúc câu bắt đầu
        assert all(t0 - 1e-9 <= c.t0 < c.t1 <= stop + 1e-9 for c in mine)          # không tràn sang câu sau
        assert all(a.t1 <= b.t0 + 1e-9 for a, b in zip(mine, mine[1:]))
    assert k == len(cs) and all(c.t1 - c.t0 >= SUB_FLASH for c in cs) and Subtitler(cs).safe_violations() == []
    assert not [c for c in cs if c.text in ("Mr.", "a.m.")]                       # viết tắt không thành thẻ riêng
    slow = cards_for([("He slid one sheet across my desk.", 0.0, 4.0)], end=4.25)  # đọc chậm: thẻ vẫn ≥ SUB_MIN
    assert all(c.t1 - c.t0 >= SUB_MIN - 1e-9 for c in slow)
