"""1.13.0 — 🍳 video bếp áp dụng cải tiến của truyện bé (1.12.x): kết lặp (không màn kết / âm hiệu / câu chốt), chữ móc
từ khung đầu, nhịp đổi khung nhanh (~1,2-2,4 giây) với cách dựng ít RAM (chỉnh màu một lần trước khi chia khúc), tự
động đăng bếp không dừng vì lỗi mạng và tự chạy lại sau một video tốt; ghi chú job luôn nói LaMa có xoá chữ không."""
import asyncio
import math
import os
import subprocess
import time
from types import SimpleNamespace

import pytest

import autopost
import config
from queue_manager import Job
from rmvideo.app import brand
from rmvideo.app.flow import remake, style
from rmvideo.media import edl, ff, filtergraph, renderer
from test_autopost import _cfg, _done_job, _pending_for, _ts  # noqa: F401  (_cfg: fixture tự chạy)


@pytest.fixture
def loop(monkeypatch):
    monkeypatch.setattr(config, "BRAND_ENDING", "loop")
    monkeypatch.setattr(config, "BRAND_NAME", "Bếp Đong Đủ")
    monkeypatch.setattr(config, "BRAND_TAGLINE", "Đong đủ, nấu là ngon")
    monkeypatch.setattr(config, "BRAND_CLOSE", "Đong đủ là ngon, cả nhà nấu thử nha")
    return monkeypatch


def _ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, capture_output=True, timeout=120)


# ---------------- kết lặp ----------------

def test_loop_ending_drops_card_close_line_and_tail(loop):
    assert renderer.loop_ending()
    assert brand.tail_len() == 0 and brand.card_len(40.0) == 0 and brand.end_tail(40.0, 90) == 0
    assert brand.close_line() == ""                                  # không đọc «…cả nhà nấu thử nha» báo «hết rồi»
    segs = [{"text": "Rắc hành lên là xong.", "ost": "new"}]
    assert not brand.add_close(segs) and segs[0]["text"] == "Rắc hành lên là xong."
    assert brand.speak_end(40.0) == pytest.approx(40.0 - brand.END_BREATH)   # lời dứt trước khung cuối một nhịp
    # «Màn kết» như trước 1.13
    loop.setattr(config, "BRAND_ENDING", "card")
    assert not renderer.loop_ending()
    assert brand.tail_len() == renderer.OUTRO_DUR and brand.end_tail(40.0, 90) == renderer.OUTRO_DUR
    assert brand.close_line() == "Đong đủ là ngon, cả nhà nấu thử nha."
    assert brand.speak_end(40.0) == pytest.approx(40.0 - renderer.OUTRO_DUR - brand.END_BREATH)


def test_hook_title_shows_from_first_frame():
    f = renderer._brand_filter(1080, 1920, 40.0, ["/tmp/title_0.txt"], None, None)
    assert "between(t,0,3.3)" in f and "(t-0.3)/0.4" not in f       # không còn 0,3 giây trống + mờ vào
    assert "if(gt(t,2.9),(3.3-t)/0.4,1)" in f                         # vẫn mờ ra


def test_render_loop_has_no_end_card_or_sting(loop, tmp_path):
    sting = tmp_path / "sting.mp3"
    _ff("-f", "lavfi", "-i", "sine=f=880:d=1.2", str(sting))
    for k, v in (("BRAND_LOGO", "0"), ("BRAND_STING", "1"), ("BRAND_INTRO", "1"), ("QUALITY", "fast")):
        loop.setattr(config, k, v)
    loop.setattr(ff, "STING_PATH", str(sting))
    src, voice, out = str(tmp_path / "s.mp4"), str(tmp_path / "v.wav"), str(tmp_path / "o.mp4")
    _ff("-f", "lavfi", "-i", "testsrc2=s=360x640:d=8:r=25", "-f", "lavfi", "-i", "sine=d=8", "-shortest", src)
    _ff("-f", "lavfi", "-i", "sine=f=500:d=7.5", voice)
    calls = []
    real = ff._run_ffmpeg

    async def spy(*args, **kw):
        calls.append(args)
        return await real(*args, **kw)
    loop.setattr(ff, "_run_ffmpeg", spy)
    dur = asyncio.run(renderer.render(src, voice, out, "cook", 0, None, None, None, None, tmp=str(tmp_path),
                                      title="Gà chiên giòn rụm"))
    assert dur == pytest.approx(8.0, abs=0.05)                       # không nối thêm màn kết
    final = next(a for a in calls if out in a)
    fc = final[list(final).index("-filter_complex") + 1]
    assert "outro.txt" not in fc and "tagline.txt" not in fc and str(sting) not in final
    assert "between(t,0,3.3)" in fc
    assert not os.path.exists(tmp_path / "outro.txt")


# ---------------- nhịp đổi khung ----------------

def _talky(end: float):
    """Người gốc nói gần như liền mạch (câu 3-4 giây, nghỉ 0,4 giây): kiểu video bếp hay gặp."""
    segs, t = [], 0.3
    while t < end - 4:
        segs.append((round(t, 2), round(t + 3.4, 2), "cho thêm chút nước mắm vào đảo đều tay nha"))
        t += 3.8
    return segs


def _mains(plan):
    return [p for p in plan.pieces if p.role == "main" and p.tag != "skip"]


def test_fast_pace_changes_shot_every_1_2_to_2_4_seconds(monkeypatch):
    end = 60.0
    mot = [1.0] * int(end * style.FPS)
    monkeypatch.setattr(config, "REMAKE_PACE", "normal")
    slow = style.plan_light(end, _talky(end), [], mot)
    monkeypatch.setattr(config, "REMAKE_PACE", "fast")
    fast = style.plan_light(end, _talky(end), [], mot)
    assert not fast.validate()
    body = _mains(fast)[:-1]
    assert len(_mains(fast)) >= 1.8 * len(_mains(slow))              # gần gấp đôi số lần đổi khung
    assert all(1.2 - 1e-6 <= p.b - p.a <= style.PACES["fast"]["max"] + 1e-6 for p in body)
    assert sum(p.b - p.a for p in body) / len(body) <= 2.4
    # cỡ khung liền nhau chênh rõ (≥ 6%), không như máy giật
    zs = [p.zoom for p in body]
    assert all(abs(a - b) >= 0.06 for a, b in zip(zs, zs[1:]))
    assert max(zs) >= 1.28
    # cảnh cuối: một cú đẩy cận liền ≥ 3 giây (video kết rồi lặp về đầu trên món)
    last = fast.pieces[-1]
    assert last.push > 0 and last.b - last.a >= 3.0 and last.b == end
    assert all(p.b - p.a >= 2.5 - 1e-6 for p in _mains(slow)[:-1])  # nhịp «Vừa» như trước


def test_fast_pace_stays_under_piece_cap_on_long_videos(monkeypatch):
    monkeypatch.setattr(config, "REMAKE_PACE", "fast")
    end = 300.0
    plan = style.plan_light(end, _talky(end), [], [1.0] * int(end * style.FPS))
    assert not plan.validate() and len(plan.pieces) <= edl.MAX_PIECES
    assert max(p.b - p.a for p in _mains(plan)[:-1]) <= style.SHOT_MAX + 1e-6   # quá trần: quãng đó về nhịp vừa


# ---------------- dựng ít RAM ----------------

def _plan(n: int, side: bool = False):
    zs = style.PACES["fast"]["zooms"]
    pieces = [edl.Piece(round(k * 0.6, 3), round(k * 0.6 + 0.6, 3), zoom=zs[k % 4]) for k in range(n)]
    if side:
        pieces.insert(n // 2, edl.Piece(0.0, 0.6, zoom=1.12, role="side", tag="montage"))
    return edl.EditPlan(pieces=pieces, stretch=1.0, level="light")


def test_many_pieces_colour_once_before_split(monkeypatch):
    """Đo 02/12 (nguồn 1080x1920 -> 1080x1920, khúc cận phải phóng): mỗi khúc một chuỗi màu = 30 khúc 1,1 GB, 60 khúc
    2,2 GB RAM (Botkeep 2 GB: hệ thống giết ffmpeg); chỉnh màu một lần trước khi chia khúc = 0,36 / 0,61 GB, nhanh như cũ."""
    monkeypatch.setattr(config, "BRAND_LOOK", "dien_anh")
    plan = _plan(30)
    assert filtergraph.look_mode(plan, 1080, 1920, 1080, 1920) == "pre"
    g = filtergraph._plan_video(plan, "cook", 1080, 1920, 1080, 1920, 30, {}, None)
    assert g.count("hqdn3d") == 1 and g.index("hqdn3d") < g.index("split=30") and g.startswith("[0:v]hqdn3d")
    assert g.count("unsharp") == 1 and g.index("concat") < g.index("unsharp")
    assert g.count("vignette") == 1 and g.index("concat") < g.index("vignette")  # viền tối theo khung ra
    assert filtergraph.side_part(plan, 1080, 1920, 1080, 1920) == "nosharp"
    side = filtergraph.look_chain("cook", 1080, 1920, 1080, 1920, zoom=1.12, part="nosharp")
    assert "hqdn3d" in side and "unsharp" not in side and "vignette" not in side
    # ít khúc: mỗi khúc đủ chuỗi như trước; nguồn lớn: màu chung sau khi ghép như trước
    few = _plan(filtergraph.PRE_COLOR_MIN - 1)
    assert filtergraph.look_mode(few, 1080, 1920, 1080, 1920) == "piece"
    assert filtergraph.look_mode(plan, 720, 1280, 1080, 1920) == "shared"
    assert filtergraph.look_mode(None, 720, 1280, 1080, 1920) == ""


def test_pre_colour_render_with_side_clip_and_teaser(tmp_path, monkeypatch):
    for k, v in (("BRAND_LOGO", "0"), ("BRAND_STING", "0"), ("BRAND_INTRO", "0"), ("QUALITY", "fast"),
                 ("BRAND_NAME", "")):
        monkeypatch.setattr(config, k, v)
    src, voice, out = str(tmp_path / "s.mp4"), str(tmp_path / "v.wav"), str(tmp_path / "o.mp4")
    _ff("-f", "lavfi", "-i", "testsrc2=s=360x640:d=9:r=25", "-f", "lavfi", "-i", "sine=d=9", "-shortest", src)
    plan = _plan(14, side=True)
    assert filtergraph.look_mode(plan, 720, 1280, 360, 640) == "pre"
    _ff("-f", "lavfi", "-i", "sine=f=500:d=6", voice)
    dur = asyncio.run(renderer.render(src, voice, out, "cook", 0, None, None, None, None, tmp=str(tmp_path),
                                      edit=plan.to_dict(), teaser={"a": 2.0, "dur": 1.0}))
    want = plan.out_dur() + 1.0
    assert dur == pytest.approx(want, abs=0.05)
    assert asyncio.run(ff.probe_duration(out)) == pytest.approx(want, abs=0.2)


# ---------------- tự động đăng kênh bếp ----------------

def _admin(monkeypatch):
    import state
    sent = []

    async def admin(text):
        sent.append(text)
    monkeypatch.setattr(state, "notify_admin", admin)
    return sent


def test_network_errors_do_not_pause_or_burn_the_video(monkeypatch, tmp_path):
    import state
    sent = _admin(monkeypatch)
    monkeypatch.setattr(state.queue, "pending", 0)
    t = _ts(12, "09:00")
    waits = []
    for k in range(autopost.NET_PAUSE - 1):
        job = Job(url="u", mode="cook", duration=0, voice="", source="auto", status="error",
                  error="Không gọi được Kaggle (GetKernelSessionStatus): NameResolutionError")
        monkeypatch.setattr(state.queue, "jobs", {job.id: job})
        _pending_for(job)
        r = asyncio.run(autopost.tick(now=t))
        st = autopost.load_state()
        assert not st["paused"] and st["streak"] == 0 and "555" not in st["used"] and "555" not in st["fails"]
        waits.append(round(st["next_try"] - t))
        # chưa tới giờ: không lấy video mới
        st["pending"] = None
        autopost.save_state(st)
        r = asyncio.run(autopost.tick(now=t + 1))
        assert "lỗi do mạng" in r and "auto_now" in r
        t = st["next_try"] + 1
    assert waits == [900, 1800, 3600, 3600, 3600]
    assert len([m for m in sent if "lỗi do mạng" in m]) == 1           # báo một lần (lần thứ 2)
    st = autopost.load_state()
    st["next_try"] = time.time() + 600
    autopost.save_state(st)
    assert "lỗi do mạng" in autopost.status_text()
    # lần thứ NET_PAUSE: dừng, kiểu dừng tự chạy lại được
    job = Job(url="u", mode="cook", duration=0, voice="", source="auto", status="error", error="máy chủ bot quá tải")
    monkeypatch.setattr(state.queue, "jobs", {job.id: job})
    _pending_for(job)
    asyncio.run(autopost.tick(now=t))
    st = autopost.load_state()
    assert st["paused"].startswith(f"{autopost.NET_PAUSE} video liên tiếp lỗi mạng") and st["pause_kind"] == "streak"


def test_good_cook_job_resumes_streak_pause(monkeypatch, tmp_path):
    import state
    sent = _admin(monkeypatch)
    monkeypatch.setattr(state.queue, "pending", 1)
    t = _ts(12, "09:00")
    bad = []
    for k in range(autopost.STREAK_PAUSE):
        job = Job(url="u", mode="cook", duration=0, voice="", source="auto", status="error", error="Ổ đĩa đầy")
        bad.append(job)
        monkeypatch.setattr(state.queue, "jobs", {job.id: job})
        _pending_for(job)
        asyncio.run(autopost.tick(now=t + k))
    st = autopost.load_state()
    assert st["pause_kind"] == "streak" and "auto_resume" in sent[-1] and "tự chạy lại" in sent[-1]
    r = asyncio.run(autopost.tick(now=t + 10))
    assert r.startswith("đang dừng vì lỗi") and "auto_resume" in r
    # video bếp làm tay xong tốt SAU lúc dừng: tự chạy lại
    good = _done_job(tmp_path)
    good.finished_at = st["paused_at"] + 60
    old = _done_job(tmp_path)
    old.finished_at = st["paused_at"] - 60                             # xong trước lúc dừng: không tính
    monkeypatch.setattr(state.queue, "jobs", {j.id: j for j in bad + [old]})
    asyncio.run(autopost.tick(now=t + 20))
    assert autopost.load_state()["paused"]
    monkeypatch.setattr(state.queue, "jobs", {j.id: j for j in bad + [old, good]})
    asyncio.run(autopost.tick(now=t + 30))
    st = autopost.load_state()
    assert not st["paused"] and st["streak"] == 0 and any(f"video #{good.id}" in m and "tự chạy lại" in m for m in sent)


def test_legacy_and_facebook_pauses(monkeypatch, tmp_path):
    import state
    _admin(monkeypatch)
    good = _done_job(tmp_path)
    monkeypatch.setattr(state.queue, "jobs", {good.id: good})
    monkeypatch.setattr(state.queue, "pending", 1)
    st = autopost.load_state()
    st["paused"] = f"3 video liên tiếp không đăng được, lần cuối: job #{good.id - 1} error: Ổ đĩa đầy"   # bản trước 1.13
    autopost.save_state(st)
    asyncio.run(autopost.tick(now=_ts(12, "09:00")))
    assert not autopost.load_state()["paused"]
    st = autopost.load_state()
    st["paused"], st["pause_kind"] = "Token hết hạn (190)", "facebook"
    autopost.save_state(st)
    asyncio.run(autopost.tick(now=_ts(12, "09:10")))
    assert autopost.load_state()["paused"] == "Token hết hạn (190)"    # Facebook: phải auto_resume
    assert "auto_resume" in autopost.status_text()


# ---------------- LaMa: ghi chú ----------------

def _remake(tmp_path, bands, inpainted, why=""):
    r = object.__new__(remake.Remake)
    notes = []
    r.job = SimpleNamespace(note=notes.append)
    r.inp = str(tmp_path / "src.mp4")
    r.bands, r.inpainted = list(bands), list(inpainted)
    r.cover_bands = remake.uncovered(r.bands, r.inpainted)
    r.render_src = str(tmp_path / "clean.mp4") if inpainted else r.inp
    r.lama_why = why
    return r, notes


def test_lama_notes_say_why_text_was_only_blurred(tmp_path, monkeypatch):
    r, _ = _remake(tmp_path, [(0.7, 0.8)], [], "xoá chữ bằng LaMa đang tắt (Cài đặt → Xoá chữ in cứng bằng AI)")
    assert "che mờ 1 dải" in r.bands_note() and "chưa xoá bằng LaMa: xoá chữ bằng LaMa đang tắt" in r.bands_note()
    # Kaggle đã xoá chữ nhưng không có PUBLIC_URL để phiên dựng lấy về: ghi chú cuối job phải nói là che mờ
    monkeypatch.setattr(config, "PUBLIC_URL", "")
    r, notes = _remake(tmp_path, [(0.7, 0.8)], [(0.7, 0.8)])
    (tmp_path / "clean.mp4").write_bytes(b"x")
    assert "bằng LaMa (Kaggle)" in r.bands_note()
    src, cover = r.kaggle_source()
    assert src == r.inp and cover == [(0.7, 0.8)]
    assert "Đã xoá" not in r.bands_note() and "PUBLIC_URL" in r.bands_note()
    r, _ = _remake(tmp_path, [], [])
    assert r.bands_note() == ""


def test_new_settings_are_editable():
    for k, v in (("BRAND_ENDING", "loop"), ("REMAKE_PACE", "fast")):
        assert k in config.EDITABLE
    from rmvideo.app import settings
    keys = {s.key: s for s in settings.SCHEMA}
    assert keys["BRAND_ENDING"].default == "loop" and keys["REMAKE_PACE"].default == "fast"
    assert math.isclose(style.PACES["normal"]["max"], style.SHOT_MAX)
