"""1.11.1 — ffmpeg treo không còn giữ job tới 4 giờ: canh «đứng yên» (CPU không tăng suốt FF_STALL giây -> dừng, chạy lại
một lần), trần thời gian mỗi lệnh theo việc đang chạy (truyện bé: 20 phút)."""
import asyncio
import os
import sys
import time

import pytest

from rmvideo.media import ff, proc


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(proc, "STALL_POLL", 0.2)


def test_cpu_ticks_reads_proc_stat():
    if not os.path.exists(f"/proc/{os.getpid()}/stat"):
        pytest.skip("không có /proc")
    a = proc.cpu_ticks(os.getpid())
    sum(i * i for i in range(2_000_000))                  # đốt CPU một chút
    assert isinstance(a, int) and proc.cpu_ticks(os.getpid()) > a
    assert proc.cpu_ticks(999_999_999) is None


@pytest.mark.skipif(not os.path.exists("/proc/self/stat"), reason="canh đứng yên cần /proc (Linux)")
def test_stalled_process_is_killed_busy_one_is_not(fast):
    t0 = time.monotonic()
    with pytest.raises(proc.StallError, match="đứng yên 1s"):
        asyncio.run(proc.run(["sleep", "30"], stall=1))
    assert time.monotonic() - t0 < 6 and proc.running() == 0         # đã giết, không còn trong sổ
    # đang chạy (dùng CPU liên tục) lâu hơn `stall`: không bị dừng nhầm
    busy = [sys.executable, "-c", "import time\nt=time.time()\nwhile time.time()-t<2.5: pass\nprint('ok')"]
    r = asyncio.run(proc.run(busy, stall=1, stdout=True))
    assert r.stdout.strip() == b"ok"


def test_cap_limits_each_command_and_resets():
    assert proc.CAP.get() is None
    t0 = time.monotonic()
    with proc.cap(1), pytest.raises(TimeoutError, match="quá 1s"):
        asyncio.run(proc.run(["sleep", "5"]))
    assert time.monotonic() - t0 < 4 and proc.CAP.get() is None
    with proc.cap(60):                                    # timeout của lời gọi ngắn hơn trần: dùng timeout
        with pytest.raises(TimeoutError, match="quá 1s"):
            asyncio.run(proc.run(["sleep", "5"], timeout=1))


@pytest.mark.skipif(not os.path.exists("/proc/self/stat"), reason="canh đứng yên cần /proc (Linux)")
def test_hung_ffmpeg_is_stopped_and_retried_once(fast, monkeypatch, tmp_path, caplog):
    """ffmpeg đọc một FIFO không ai ghi: đứng chờ mãi, không dùng CPU — y như lệnh treo ở CI 01/12."""
    monkeypatch.setattr(ff, "FF_STALL", 1.0)
    fifo = str(tmp_path / "in.wav")
    os.mkfifo(fifo)
    t0 = time.monotonic()
    with pytest.raises(proc.StallError):
        asyncio.run(ff._run_ffmpeg("-y", "-i", fifo, str(tmp_path / "out.wav")))
    assert time.monotonic() - t0 < 10
    logs = [r.getMessage() for r in caplog.records if "đứng yên" in r.getMessage()]
    assert len(logs) == 2 and "chạy lại một lần" in logs[0] and fifo in logs[0]      # ghi lệnh nào treo


def test_retry_succeeds_after_one_stall(monkeypatch):
    calls: list = []
    stalls = [1]                                          # treo đúng một lần

    async def flaky(cmd, **kw):
        calls.append(kw.get("stall"))
        if stalls:
            stalls.pop()
            raise proc.StallError("ffmpeg đứng yên 120s")
        return proc.ProcResult(b"xong", "", 0.1)
    monkeypatch.setattr(proc, "run", flaky)
    assert asyncio.run(ff._run_ffmpeg("-y", "-i", "a.wav", "b.wav")) == "xong"
    assert calls == [ff.FF_STALL, ff.FF_STALL] and ff.FF_STALL == 120.0
    monkeypatch.setattr(ff, "FF_STALL", 0.0)                # FF_STALL=0: tắt canh
    calls.clear()
    asyncio.run(ff._run_ffmpeg("-y", "-i", "a.wav", "b.wav"))
    assert calls == [None]


def test_kids_job_runs_under_20_minute_cap(monkeypatch):
    from rmvideo.kids import job as kids_job
    seen: list = []

    async def inner(spec, tmp, log=None):
        seen.append(proc.CAP.get())
        return {"ok": True}
    monkeypatch.setattr(kids_job, "_run", inner)
    assert asyncio.run(kids_job.run({}, "/tmp/x")) == {"ok": True}
    assert seen == [20 * 60] and kids_job.CMD_CAP == 1200 and proc.CAP.get() is None
