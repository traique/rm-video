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


# ---------------- gốc lỗi: đầu vào lặp vô hạn làm FFmpeg ≥ 7 kẹt chéo ----------------

def _loops_ok(args: list) -> list:
    """Các đầu vào lặp (-loop 1 / -stream_loop -1) KHÔNG có -t trước -i của chính nó."""
    bad = []
    for i, a in enumerate(args):
        if a in ("-loop", "-stream_loop") and str(args[i + 1]) in ("1", "-1"):
            j = args.index("-i", i)
            if "-t" not in args[i:j]:
                bad.append(args[j + 1])
    return bad


def test_no_unbounded_looped_input_in_source():
    """Chặn tái phát: mọi «-loop 1» / «-stream_loop -1» trong mã đều có «-t» trước «-i» kế tiếp."""
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bad = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("tests", ".git", "__pycache__", "tools", ".cache", ".local", "golden")]
        for fn in files:
            if not fn.endswith(".py"):
                continue
            src = open(os.path.join(dirpath, fn), encoding="utf-8").read()
            for m in re.finditer(r'"-loop", "1"|"-stream_loop", "-1"', src):
                nxt = src.find('"-i"', m.end())
                if '"-t"' not in src[m.end():nxt]:
                    bad.append(f"{fn}:{src.count(chr(10), 0, m.start()) + 1}")
    assert bad == [], bad


def test_kids_render_inputs_are_finite_and_length_unchanged(monkeypatch, tmp_path):
    import random
    import subprocess

    from rmvideo.kids import render, story
    from test_kids import DATA, _png, _wav
    import kids_auto
    seen: list = []
    real = ff._run_ffmpeg

    async def spy(*args, **kw):
        seen.append(list(args))
        return await real(*args, **kw)
    monkeypatch.setattr(ff, "_run_ffmpeg", spy)
    brief = story.pick(DATA, [], random.Random(2))
    imgs = [_png(str(tmp_path / f"i{k}.png"), k * 40) for k in range(8)]
    clips = [{"path": _wav(str(tmp_path / f"v{k}.wav"))} for k in range(8)]
    texts = [f"Cảnh {k + 1}: Thỏ Trắng nói {brief['words'][0]['en']} với Gấu Nâu nha!" for k in range(8)]
    music = str(tmp_path / "m.mp3")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=6", "-c:a",
                    "libmp3lame", music], check=True)
    out = str(tmp_path / "out.mp4")
    recap = ({"path": _wav(str(tmp_path / "recap.wav"), 2.0)}, story.recap_text(brief))
    res = asyncio.run(render.render(imgs, clips, texts, brief, out, str(tmp_path), music=music, title="Thỏ Trắng học nói",
                                    channel=kids_auto.channel(), W=180, H=320, fps=12, rnd=random.Random(1), recap=recap))
    main = next(a for a in seen if "-filter_complex" in a and a[-1] == out)
    assert main.count("-loop") >= 3 and main.count("-stream_loop") == 1          # hạt bokeh, thẻ, nhạc nền lặp
    assert _loops_ok(main) == []
    t_in = [float(main[i + 1]) for i, a in enumerate(main[:main.index("-filter_complex")]) if a == "-t"]
    out_t = float(main[main.index("-t", main.index("-filter_complex")) + 1])
    assert t_in and all(v == out_t == pytest.approx(res["length"], abs=1e-3) for v in t_in)   # dừng ĐÚNG lúc đầu ra dừng
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                               capture_output=True, text=True).stdout)
    assert dur == pytest.approx(res["length"], abs=0.1)                          # đầu ra vẫn đúng độ dài truyện


@pytest.mark.skipif(not os.path.exists("/proc/self/stat"), reason="canh đứng yên cần /proc (Linux)")
def test_stall_ignores_tiny_cpu_blips(fast):
    """ffmpeg kẹt chéo vẫn nhích lẻ tẻ (1 tick / vài giây): vẫn tính là đứng yên. Mô phỏng: thức dậy làm việc rất nhỏ."""
    blip = [sys.executable, "-c", "import time\nwhile True:\n    time.sleep(0.5)\n    sum(range(2000))"]
    t0 = time.monotonic()
    with pytest.raises(proc.StallError):
        asyncio.run(proc.run(blip, stall=1.5))
    assert time.monotonic() - t0 < 8
