"""1.12.2 — tối 01/12 (bản 1.11.1, máy chủ Botkeep hỏng DNS / quá tải): job #34, #35, #37 bỏ video Kaggle đã dựng xong vì
«ffprobe ... timed out after 60 seconds», job #36 bỏ phiên Kaggle đang dựng vì mất DNS 2 phút, rồi truyện bé tự dừng hẳn
(«3 truyện liên tiếp lỗi»); làm tay một truyện xong tốt (#38) vẫn phải gõ kids_resume.
Giờ: lỗi tạm sau khi Kaggle dựng xong -> giữ chỗ, thu lại sau (giãn 10 / 30 phút); mất mạng lúc chờ: chờ 10 phút, truyện
bé thì giữ chỗ; lỗi mạng không tính vào chuỗi lỗi; dừng vì chuỗi lỗi thì một truyện xong tốt là tự chạy lại."""
import asyncio
import json
import subprocess
import time
from types import SimpleNamespace

import pytest

import config
import kaggle_api
import kaggle_worker
import kids_auto
from rmvideo.app import job_factory
from rmvideo.media import proc
from test_kids import _ts
from test_v146 import _spec, clean_parked  # noqa: F401  (clean_parked: fixture)


@pytest.fixture
def kids_on(monkeypatch, tmp_path):
    monkeypatch.setattr(kids_auto, "STATE_FILE", str(tmp_path / "kids.json"))
    monkeypatch.setattr(kids_auto, "_POSTED", {})
    monkeypatch.setattr(config, "KIDS_AUTO", "1")
    monkeypatch.setattr(config, "KIDS_FB_PAGE_ID", "222")
    monkeypatch.setattr(config, "KIDS_FB_PAGE_TOKEN", "tok-kids")
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_x")
    monkeypatch.setattr(config, "MAX_QUEUE", 1000)
    sent = []

    async def notify(text):
        sent.append(text)
    import state
    monkeypatch.setattr(state, "notify_admin", notify)
    return sent


def _timeout(*a, **k):
    raise subprocess.TimeoutExpired(a[0] if a else "ffprobe", k.get("timeout") or 1)


# ---------------- kiểm video tải về ----------------

def test_probe_timeout_is_transient_not_broken_video(monkeypatch, tmp_path):
    vid = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:d=2", "-pix_fmt", "yuv420p",
                    str(vid)], check=True)
    assert 1.9 < kaggle_worker._probe_video(str(vid)) < 2.1
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    assert kaggle_worker._probe_video(str(bad)) == 0.0                     # đọc không ra: video hỏng thật
    calls = []
    monkeypatch.setattr(proc, "run_sync", lambda *a, **k: calls.append(k["timeout"]) or _timeout(*a, **k))
    with pytest.raises(kaggle_api.Transient, match="máy chủ bot quá tải") as ei:
        kaggle_worker._probe_video(str(vid))
    assert calls == [kaggle_worker.PROBE_TIMEOUT] * kaggle_worker.PROBE_TRIES and kaggle_worker.PROBE_TIMEOUT >= 120
    assert kaggle_api.transient(ei.value) and "RAM" in str(ei.value)       # kèm tải máy để biết vì sao


def _done_session(monkeypatch, tmp_path, token="tok7"):
    monkeypatch.setattr(kaggle_api, "quota", lambda: {"gpu_left": 99999})
    monkeypatch.setattr(kaggle_api, "push", lambda *a, **k: {})
    monkeypatch.setattr(kaggle_api, "status", lambda slug: ("COMPLETE", ""))
    monkeypatch.setattr(kaggle_api, "_sleep", lambda s: None)
    monkeypatch.setattr(kaggle_worker, "kernel_text", lambda spec: "x")
    monkeypatch.setattr(kaggle_api, "outputs", lambda slug: {"files": [{"fileName": "result.json", "url": "u1"},
                                                                         {"fileName": "output.mp4", "url": "u2"}]})

    def download(url, dst, max_bytes=0, refresh=None, on_progress=None, parts=1):
        data = json.dumps({"ok": True, "token": token}).encode() if url == "u1" else b"0" * 4000
        with open(dst, "wb") as f:
            f.write(data)
        return len(data)
    monkeypatch.setattr(kaggle_api, "download", download)


def test_kids_session_done_but_probe_times_out_is_held(monkeypatch, tmp_path, clean_parked):  # noqa: F811
    """Job #37: Kaggle dựng xong 29 phút, ffprobe quá giờ trên máy chủ bot -> trước đây bỏ cả kết quả."""
    _done_session(monkeypatch, tmp_path)
    monkeypatch.setattr(proc, "run_sync", _timeout)
    t0 = time.time()
    res = kaggle_worker._run_sync(_spec(), str(tmp_path), lambda s: None)
    assert len(res) == 1 and isinstance(res[0], kaggle_api.Parked) and "chưa thu được kết quả" in str(res[0])
    p = kids_auto.parked_info(7)
    assert p and p["token"] == "tok7" and p["retry_at"] >= t0 + kaggle_worker.HOLD_RETRY - 1
    # video thường (không giữ chỗ được): vẫn là lỗi như trước
    _done_session(monkeypatch, tmp_path, token="tok8")
    spec = {k: v for k, v in _spec(8).items() if k != "park"}
    res = kaggle_worker._run_sync(spec, str(tmp_path), lambda s: None)
    assert isinstance(res[0], kaggle_api.Transient) and not isinstance(res[0], kaggle_api.Parked)


def test_kids_download_cut_and_listing_error_are_held(monkeypatch, tmp_path, clean_parked):  # noqa: F811
    _done_session(monkeypatch, tmp_path)

    def cut(*a, **k):
        raise kaggle_api.Transient("tải output Kaggle đứt sau 9 lần thử (3.0/45.0 MB): Temporary failure in name resolution")
    monkeypatch.setattr(kaggle_api, "download", cut)
    assert isinstance(kaggle_worker._run_sync(_spec(), str(tmp_path), lambda s: None)[0], kaggle_api.Parked)
    kids_auto.unpark(7)

    def no_dns(slug):
        raise kaggle_api.KaggleError("Không gọi được Kaggle (ListKernelSessionOutput): NameResolutionError")
    monkeypatch.setattr(kaggle_api, "outputs", no_dns)
    assert isinstance(kaggle_worker._run_sync(_spec(), str(tmp_path), lambda s: None)[0], kaggle_api.Parked)
    assert kids_auto.parked_info(7)
    # lỗi thật của notebook: không giữ chỗ
    kids_auto.unpark(7)
    _done_session(monkeypatch, tmp_path, token="khác")
    res = kaggle_worker._run_sync(_spec(), str(tmp_path), lambda s: None)
    assert "không phải của việc này" in str(res[0]) and not isinstance(res[0], kaggle_api.Parked)


# ---------------- mất mạng lúc chờ phiên ----------------

def test_wait_tolerates_long_outage_then_parks_kids(monkeypatch):
    """Job #36: «Không gọi được Kaggle (GetKernelSessionStatus) ... NameResolutionError» sau ~2 phút -> bỏ phiên 34 phút."""
    clock = {"t": 1000.0}
    monkeypatch.setattr(kaggle_api, "time", SimpleNamespace(time=lambda: clock["t"]))

    def dns(slug):
        raise kaggle_api.KaggleError("Không gọi được Kaggle (GetKernelSessionStatus): NameResolutionError")
    monkeypatch.setattr(kaggle_api, "status", dns)
    asks = []

    def sleep(secs):
        asks.append(secs)
        clock["t"] += secs
    with pytest.raises(kaggle_api.KaggleError, match="Không gọi được") as ei:
        kaggle_api.wait("s", 3600, every=20, sleep=sleep)
    assert not isinstance(ei.value, kaggle_api.Parked) and sum(asks) >= kaggle_api.WAIT_NET_MAX
    asks.clear()
    with pytest.raises(kaggle_api.Parked, match="mất mạng tới Kaggle 10 phút"):
        kaggle_api.wait("s", 3600, every=20, sleep=sleep, park=lambda secs: False)
    # Kaggle quá tải (503) lúc hỏi: cũng là lỗi tạm, chờ tiếp
    seq = iter([kaggle_api.KaggleError("Kaggle lỗi 503 ở GetKernelSessionStatus: {}"), ("COMPLETE", "")])

    def flaky(slug):
        x = next(seq)
        if isinstance(x, Exception):
            raise x
        return x
    monkeypatch.setattr(kaggle_api, "status", flaky)
    assert kaggle_api.wait("s", 3600, every=20, sleep=sleep) == "COMPLETE"


# ---------------- thu lại phiên giữ chỗ ----------------

def test_recollect_is_spaced_out(monkeypatch, clean_parked):  # noqa: F811
    from state import queue
    now = time.time()
    monkeypatch.delitem(queue.jobs, 9, raising=False)            # hàng đợi dùng chung: job #9 của test khác không được «bận»
    kids_auto.park_record({"job": 9, "slug": "rmvideo-kids", "token": "t9", "since": now - 3600, "expires_at": now + 9000,
                           "retry_at": now + 300})
    put = []
    monkeypatch.setattr(queue, "put", lambda job, force=False: put.append(job) or 1)
    monkeypatch.setattr(kaggle_api, "status", lambda slug: ("COMPLETE", ""))
    assert asyncio.run(kids_auto.watch_parked(now)) == [] and not put               # vừa giữ chỗ vì lỗi tạm: chờ 5 phút
    assert "thu lại từ" in kids_auto.status_text(now)
    assert "thu kết quả truyện #9" in asyncio.run(kids_auto.watch_parked(now + 301))[0]
    p = kids_auto.parked_info(9)
    assert p["collects"] == 1 and p["retry_at"] == now + 301 + kids_auto.COLLECT_GAP
    put[0].status = "error"
    monkeypatch.setitem(queue.jobs, put[0].id, put[0])
    assert asyncio.run(kids_auto.watch_parked(now + 400)) == [] and len(put) == 1
    asyncio.run(kids_auto.watch_parked(now + 301 + kids_auto.COLLECT_GAP))
    assert len(put) == 2 and kids_auto.parked_info(9)["retry_at"] == now + 301 + kids_auto.COLLECT_GAP * 4  # +30 phút
    kids_auto.unpark(9)


# ---------------- vòng tự động truyện bé ----------------

def _fail_job(monkeypatch, error, day=20):
    from state import queue
    job = job_factory.kids(brief={}, source="auto")
    job.status, job.error = "error", error
    monkeypatch.setitem(queue.jobs, job.id, job)
    st = kids_auto.load_state()
    st["pending"] = {"job": job.id, "slot_ts": _ts(day, "19:00"), "slot": "19:00"}
    kids_auto.save_state(st)
    return job


def test_network_errors_do_not_pause(monkeypatch, kids_on):
    from state import queue
    sent = kids_on
    monkeypatch.setattr(queue, "pending", 0)
    now = _ts(20, "10:00")
    errs = ["Không gọi được Kaggle (SaveKernel): HTTPSConnectionPool(host='api.kaggle.com', port=443): Max retries "
            "exceeded (Caused by NameResolutionError)",
            "Kaggle đã dựng xong nhưng chưa thu được kết quả (máy chủ bot quá tải: kiểm video tải về (ffprobe) quá 120 giây)",
            "Gemini: Cannot connect to host generativelanguage.googleapis.com:443 ssl:default [Temporary failure in name "
            "resolution]"]
    for k, e in enumerate(errs):
        _fail_job(monkeypatch, e)
        asyncio.run(kids_auto.tick(now))
        st = kids_auto.load_state()
        assert not st["paused"] and st["streak"] == 0 and st["net_fails"] == k + 1
        assert st["next_try"] == now + min(kids_auto.NET_MAX_WAIT, kids_auto.NET_WAIT * 2 ** k)
    assert len([m for m in sent if "lỗi do mạng" in m]) == 1                      # báo một lần (lần 2)
    msg = asyncio.run(kids_auto._tick(now, None, False))
    assert msg.startswith("truyện trước lỗi do mạng / máy chủ bot: làm truyện mới lúc")
    # lỗi mạng mãi (~4 giờ): mới dừng
    for _ in range(kids_auto.NET_PAUSE - len(errs)):
        _fail_job(monkeypatch, errs[0])
        asyncio.run(kids_auto.tick(now))
    st = kids_auto.load_state()
    assert st["paused"].startswith(f"{kids_auto.NET_PAUSE} truyện liên tiếp lỗi mạng") and st["pause_kind"] == "streak"
    # lỗi thật vẫn tính chuỗi lỗi như trước
    kids_auto.save_state({**st, "paused": "", "pause_kind": "", "net_fails": 0, "next_try": 0})
    _fail_job(monkeypatch, "Video Kaggle trả về không đạt: thiếu tiếng")
    asyncio.run(kids_auto.tick(now))
    st = kids_auto.load_state()
    assert st["streak"] == 1 and st["net_fails"] == 0 and st["next_try"] == 0


def test_good_story_resumes_streak_pause(monkeypatch, kids_on):
    """«Tôi chạy lệnh kids thì ra video ok, sau đó dùng lệnh kids_tick thì lỗi: đang dừng vì lỗi: 3 truyện liên tiếp lỗi»."""
    from state import queue
    sent = kids_on
    monkeypatch.setattr(queue, "pending", 0)
    monkeypatch.setattr(kids_auto, "watch_parked", lambda now: asyncio.sleep(0, []))
    now = _ts(20, "10:00")
    for _ in range(kids_auto.STREAK_PAUSE):
        _fail_job(monkeypatch, "Video Kaggle trả về không đạt: hình đứng yên")
        asyncio.run(kids_auto.tick(now))
    st = kids_auto.load_state()
    assert st["pause_kind"] == "streak" and st["paused_at"] == now
    assert any("tự chạy lại" in m and "kids_resume" in m for m in sent)
    msg = asyncio.run(kids_auto._tick(now + 60, None, True))
    assert msg.startswith("đang dừng vì lỗi: 3 truyện liên tiếp lỗi") and "kids_resume" in msg and "Chạy lại sau lỗi" in msg
    assert "kids_resume" in kids_auto.status_text(now)
    # làm tay một truyện (nút web / kids_now), xong tốt -> lượt sau tự chạy lại
    job = job_factory.kids(brief={}, source="web")
    job.id = 38
    kids_auto.remember_done(job, {"lesson": "x", "words": []}, {"title": "Thỏ Trắng và cái cây biết đi"})   # giờ thật > now
    msg = asyncio.run(kids_auto._tick(now + 1000, None, True))
    st = kids_auto.load_state()
    assert not st["paused"] and st["streak"] == 0 and "đang dừng" not in msg
    assert any(m.startswith("▶️ Truyện bé tự chạy lại: truyện #38 vừa làm xong tốt") for m in sent)


def test_legacy_pause_from_older_version_resumes(monkeypatch, kids_on):
    """Trạng thái đã dừng từ bản 1.11.1 (chưa có pause_kind / paused_at) + truyện #38 xong sau đó: cập nhật là chạy lại."""
    sent = kids_on
    st = kids_auto.load_state()
    st["paused"] = ("3 truyện liên tiếp lỗi, lần cuối: job #37 error: Command '['ffprobe', '-v', 'error', '-show_entries', "
                    "'format=duration', '-of', 'csv=p=0', '/home/container/work/rmv_36tn4wid/output.mp4']' timed out af")
    st["streak"] = 3
    st["stories"] = [{"job": 30, "done_at": 1.0, "video_job": 30, "title": "cũ"}]
    kids_auto.save_state(st)
    assert kids_auto._resumed_by(kids_auto.load_state()) == 0                      # chưa có truyện nào sau job #37
    st["stories"].append({"job": 38, "done_at": 2.0, "video_job": 38, "title": "Thỏ Trắng và cái cây biết đi"})
    kids_auto.save_state(st)
    assert kids_auto._resumed_by(kids_auto.load_state()) == 38
    # dừng vì Facebook (token / quyền): làm tay xong tốt cũng không tự chạy lại
    st["paused"], st["pause_kind"] = "(#200) Permissions error", "facebook"
    kids_auto.save_state(st)
    assert kids_auto._resumed_by(kids_auto.load_state()) == 0
    assert not sent


def test_net_error_classifier():
    assert kids_auto.net_error("Không gọi được Kaggle (GetKernelSessionStatus): HTTPSConnectionPool(...)")
    assert kids_auto.net_error("tải output Kaggle đứt (3.0/45.0 MB, đoạn 0-5 MB): Read timed out")
    assert kids_auto.net_error("Kaggle lỗi 503 ở SaveKernel: {}")
    assert not kids_auto.net_error("Notebook Kaggle lỗi (ERROR): CUDA out of memory")
    assert not kids_auto.net_error("Video Kaggle trả về không đạt: thiếu tiếng")
    assert not kids_auto.net_error(None)  # type: ignore[arg-type]
