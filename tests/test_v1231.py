"""1.23.1: tăng tốc FFmpeg (đo thật 19/12/2026) + phiên Kaggle nạp giọng trong lúc tải nguồn.

- Dải che chữ gốc làm mờ ở cỡ 1/4 rồi phóng lại (boxblur cỡ thật ngốn ~16% thời gian lọc hình 1080p cho MỘT dải).
- Kế hoạch dựng chỉnh màu trước khi chia khúc (look_mode «pre»): khung sẽ bị cắt bỏ không đi qua khử nhiễu + màu nữa.
- Phiên Kaggle: model giọng VieNeu + Whisper nghe lại nạp ở luồng phụ trong lúc tải video nguồn / tách giọng gốc.
- Ghi chú job kể giây từng khâu của phiên Kaggle (cài thư viện, tải nguồn, nạp giọng, tách giọng gốc)."""
import asyncio
import os
import re
import subprocess
import sys
import threading
import time
import types

import pytest

import config
from rmvideo.media import edl, ff, filtergraph, renderer


# ---------------- dải che chữ ----------------

def test_band_blur_runs_small_and_keeps_low_bands_as_before():
    assert filtergraph.band_blur(1080, 207, 30) == "scale=270:50:flags=bilinear,boxblur=8:4,scale=1080:206:flags=bilinear"
    assert filtergraph.band_blur(720, 96, 20) == "scale=180:24:flags=bilinear,boxblur=5:4,scale=720:96:flags=bilinear"
    assert filtergraph.band_blur(720, 40, 9) == "boxblur=9:4"            # dải quá thấp: bán kính thu nhỏ < 2 -> cỡ thật
    for h in range(8, 400, 3):                                            # boxblur: bán kính sắc độ ≤ (cao / 2) / 2
        m = re.search(r"scale=\d+:(\d+):flags=bilinear,boxblur=(\d+):4", filtergraph.band_blur(1080, h, 30))
        if m:
            assert 2 <= int(m.group(2)) <= int(m.group(1)) // 4 - 1 and int(m.group(1)) % 2 == 0


def _psnr(a: str, b: str, crop: str = "") -> float:
    pre = f"[0:v]{crop}[x];[1:v]{crop}[y];[x][y]" if crop else "[0:v][1:v]"
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", a, "-i", b, "-lavfi", pre + "psnr", "-f", "null", "-"],
                       capture_output=True, text=True, check=True)
    v = re.findall(r"average:([\d.]+|inf)", r.stderr)[-1]
    return 99.0 if v == "inf" else float(v)


def _lossless(src_args: list, vf: str, out: str) -> str:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *src_args, "-vf", vf, "-c:v", "libx264", "-qp", "0", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", out], check=True)
    return out


def test_cover_band_looks_the_same_as_full_size_blur(tmp_path):
    """Dựng thật: dải che làm mờ kiểu mới so với kiểu cũ (boxblur cỡ thật) trên hình nhiều chi tiết."""
    src = ["-f", "lavfi", "-i", "testsrc2=s=720x1280:r=10:d=1"]
    new = filtergraph._cover_filter([(0.70, 0.80)], 720, 1280)
    assert "scale=180:" in new and new.count("boxblur=") == 1
    old = re.sub(r"scale=\d+:\d+:flags=bilinear,boxblur=\d+:4,scale=\d+:\d+:flags=bilinear", "boxblur=20:4", new)
    assert "scale=" not in old
    a = _lossless(src, "null" + new, str(tmp_path / "new.mkv"))
    b = _lossless(src, "null" + old, str(tmp_path / "old.mkv"))
    y, h = filtergraph.band_to_output(0.70, 0.80)
    assert _psnr(a, b, f"crop=720:{h}:0:{y}") > 38          # trên dải: gần như y hệt (video thật đo 55,6 dB)
    assert _psnr(a, b, f"crop=720:{y - 2}:0:0") > 90        # ngoài dải: không đổi một điểm ảnh nào


# ---------------- khung bị cắt không qua chỉnh màu ----------------

def _reel_plan(n: int = 14, span: float = 28.0, keep: float = 0.85):
    step = span / n
    return edl.EditPlan(pieces=[edl.Piece(1 + k * step, 1 + k * step + keep, zoom=1.12 if k % 2 else 1.0)
                                for k in range(n)], level="short")


def test_keep_select_windows_pad_merge_and_skip_when_nothing_to_save():
    plan = edl.EditPlan(pieces=[edl.Piece(2.0, 3.0), edl.Piece(3.1, 4.0), edl.Piece(10.0, 11.0),
                                edl.Piece(5.0, 6.0, role="side"), edl.Piece(20.0, 21.5)])
    # 2-3 và 3,1-4 gộp (cách nhau dưới 0,2 giây sau khi đệm); khúc phụ (dựng riêng từ file gốc) không tính
    assert filtergraph.keep_select(plan) == "select='between(t,1.900,4.100)+between(t,9.900,11.100)+between(t,19.900,21.600)',"
    assert filtergraph.keep_select(edl.EditPlan(pieces=[edl.Piece(0.0, 9.5), edl.Piece(9.8, 20.0)])) == ""   # giữ gần hết
    assert filtergraph.keep_select(edl.EditPlan(pieces=[edl.Piece(0.05, 9.0), edl.Piece(40.0, 41.0)])).startswith(
        "select='between(t,0.000,9.100)+")                    # không lùi quá giây 0
    assert filtergraph.keep_select(edl.EditPlan(pieces=[edl.Piece(1.0, 2.0, role="side")])) == ""


def test_pre_mode_selects_before_colour_other_modes_untouched():
    plan = _reel_plan()
    assert filtergraph.look_mode(plan, 1080, 1920, 1080, 1920) == "pre"
    v = filtergraph._plan_video(plan, "cook", 1080, 1920, 1080, 1920, 30.0, {}, None)
    assert v.startswith("[0:v]select='between(t,0.900,1.950)+") and v.index("select=") < v.index("hqdn3d") < v.index("split=14")
    few = _reel_plan(n=6)                                     # ít khúc: mỗi khúc tự chỉnh màu trên khung của nó
    assert filtergraph.look_mode(few, 1080, 1920, 1080, 1920) == "piece"
    assert "select=" not in filtergraph._plan_video(few, "cook", 1080, 1920, 1080, 1920, 30.0, {}, None)
    flat = edl.EditPlan(pieces=[edl.Piece(1 + 2 * k, 1 + 2 * k + 0.85) for k in range(14)])   # không cận: màu sau khi ghép
    assert filtergraph.look_mode(flat, 1080, 1920, 1080, 1920) == "shared"
    assert "select=" not in filtergraph._plan_video(flat, "cook", 1080, 1920, 1080, 1920, 30.0, {}, None)


def test_render_with_select_gives_the_same_video(tmp_path, monkeypatch):
    """Dựng thật kế hoạch 12 khúc (look_mode «pre») có và không có select: cùng số khung, hình gần như y hệt."""
    monkeypatch.setattr(config, "QUALITY", "fast")
    monkeypatch.setattr(config, "BRAND_LOGO", "0")
    src = str(tmp_path / "src.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=26", "-f", "lavfi",
                    "-i", "sine=frequency=300:duration=26", "-c:v", "libx264", "-preset", "ultrafast", "-g", "30",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", src], check=True)
    voice = str(tmp_path / "voice.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=500:duration=5", "-ar", "24000",
                    "-ac", "1", voice], check=True)
    plan = edl.EditPlan(pieces=[edl.Piece(1 + 2 * k, 1 + 2 * k + 0.5, zoom=1.12 if k % 2 else 1.0) for k in range(12)],
                        level="short")
    assert not plan.validate() and filtergraph.look_mode(plan, 720, 1280, 360, 640) == "pre"
    seen = []
    real = ff._run_ffmpeg_full

    async def spy(*a, **k):
        seen.append(" ".join(a))
        return await real(*a, **k)
    monkeypatch.setattr(ff, "_run_ffmpeg_full", spy)
    outs = {}
    for name, min_saved in (("new", filtergraph.KEEP_MIN_SAVED), ("old", 2.0)):
        monkeypatch.setattr(filtergraph, "KEEP_MIN_SAVED", min_saved)
        outs[name] = str(tmp_path / f"{name}.mp4")
        asyncio.run(renderer.render(src, voice, outs[name], "cook", 0, None, None, None, None, allow_hd=False,
                                    tmp=str(tmp_path), edit=plan.to_dict()))
    finals = [c for c in seen if c.endswith(".mp4") and "-filter_complex" in c and "split=12" in c]
    assert len(finals) == 2 and "select='between(t,0.900,1.600)+" in finals[0] and "select=" not in finals[1]

    def frames(p):
        return int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                                   "stream=nb_read_frames", "-of", "csv=p=0", p], capture_output=True, text=True).stdout)
    assert frames(outs["new"]) == frames(outs["old"]) == pytest.approx(plan.out_dur() * 30, abs=2)
    assert _psnr(outs["new"], outs["old"]) > 35


# ---------------- phiên Kaggle: nạp giọng trong lúc tải nguồn ----------------

class _FakeTTS:
    def infer_batch(self, texts, voice):
        return [b"x"] * len(texts)

    def save(self, a, p):
        open(p, "wb").write(a)


def _fake_vieneu(monkeypatch, loads: list, wait: threading.Event | None = None):
    import kaggle_job

    class Vieneu(_FakeTTS):
        def __init__(self):
            loads.append(threading.current_thread().name)
            if wait is not None:
                assert wait.wait(10), "nạp giọng không chạy song song với phần còn lại"
            time.sleep(0.05)
    monkeypatch.setitem(sys.modules, "vieneu", types.SimpleNamespace(Vieneu=Vieneu))
    monkeypatch.setattr(kaggle_job, "_VIENEU", {})
    return kaggle_job


def test_voice_model_loads_once_even_when_two_threads_ask(monkeypatch):
    loads: list = []
    kaggle_job = _fake_vieneu(monkeypatch, loads)
    got = []
    ts = [threading.Thread(target=lambda: got.append(kaggle_job._vieneu())) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(loads) == 1 and len({id(x) for x in got}) == 1 and kaggle_job._VIENEU["load_s"] >= 0.0


def test_make_synth_does_not_load_until_it_reads(monkeypatch, tmp_path):
    loads: list = []
    kaggle_job = _fake_vieneu(monkeypatch, loads)
    monkeypatch.setattr(config, "VOICE_QA", "0")
    synth = kaggle_job.make_synth({"voice": {"engine": "vieneu", "name": "Mỹ Duyên"}}, None)
    assert loads == []                                        # trước đây nạp ngay ở đây, chặn cả vòng lặp
    out = asyncio.run(synth([(0, "Cho cá vô")], str(tmp_path)))
    assert len(loads) == 1 and os.path.exists(out[0]["path"])


def test_run_one_loads_the_voice_while_the_source_downloads(monkeypatch, tmp_path):
    """Tải nguồn chỉ xong SAU KHI model giọng đã bắt đầu nạp: nạp tuần tự như trước thì tải nguồn chờ mãi (test quá giờ)."""
    loads: list = []
    started = threading.Event()
    kaggle_job = _fake_vieneu(monkeypatch, loads)
    orig_vieneu = kaggle_job._vieneu

    def vieneu():
        started.set()
        return orig_vieneu()
    monkeypatch.setattr(kaggle_job, "_vieneu", vieneu)
    monkeypatch.setattr(config, "VOICE_QA", "0")
    order = []

    async def fetch(ref, tmp, name):
        assert await asyncio.to_thread(started.wait, 10), "model giọng chưa nạp trong lúc tải nguồn"
        order.append("fetched")
        return "src.mp4"

    async def produce(spec, inp, tmp, synth):
        await synth([(0, "Cho cá vô")], tmp)
        return {"ok": True, "timings": {"tts": 1.0, "render": 2.0}}
    monkeypatch.setattr(kaggle_job, "fetch", fetch)
    monkeypatch.setattr(kaggle_job, "produce", produce)
    spec = {"kind": "remake", "src": {"url": "x"}, "voice": {"engine": "vieneu", "name": "Mỹ Duyên"}}
    res = asyncio.run(kaggle_job.run_one(spec, str(tmp_path / "k")))
    assert order == ["fetched"] and len(loads) == 1 and "load_tts" in res["timings"] and "download" in res["timings"]
    res2 = asyncio.run(kaggle_job.run_one(spec, str(tmp_path / "k")))          # việc sau trong cùng phiên: không nạp lại
    assert len(loads) == 1 and res2["timings"]["load_tts"] == 0.0


def test_network_voices_do_not_load_vieneu(monkeypatch, tmp_path):
    loads: list = []
    kaggle_job = _fake_vieneu(monkeypatch, loads)

    async def fetch(ref, tmp, name):
        return "src.mp4"

    async def produce(spec, inp, tmp, synth):
        return {"ok": True, "timings": {"tts": 1.0, "render": 2.0}}
    monkeypatch.setattr(kaggle_job, "fetch", fetch)
    monkeypatch.setattr(kaggle_job, "produce", produce)
    asyncio.run(kaggle_job.run_one({"kind": "remake", "src": {"url": "x"},
                                    "voice": {"engine": "edge", "id": config.VOICE_FEMALE}}, str(tmp_path / "k")))
    assert loads == []


def test_warm_voice_failure_is_not_fatal(monkeypatch):
    import kaggle_job
    monkeypatch.setitem(sys.modules, "vieneu", types.SimpleNamespace())      # thiếu lớp Vieneu: import lỗi
    monkeypatch.setattr(kaggle_job, "_VIENEU", {})
    kaggle_job.warm_voice()                                                   # không ném
    with pytest.raises(ImportError):                                          # bước đọc giọng vẫn báo lỗi thật
        kaggle_job._vieneu()


def test_voice_qa_whisper_waits_for_a_load_in_progress(monkeypatch):
    """Luồng nạp sẵn đang nạp Whisper mà bước nghe lại gọi tới: phải đợi rồi nhận model, không nhận None (bỏ kiểm giọng)."""
    from rmvideo.media import voice_qa
    import asr_local
    inside, release = threading.Event(), threading.Event()

    class WhisperModel:
        def __init__(self, *a, **k):
            inside.set()
            assert release.wait(10)
    monkeypatch.setitem(sys.modules, "ctranslate2", types.SimpleNamespace(get_cuda_device_count=lambda: 1))
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=WhisperModel))
    monkeypatch.setattr(asr_local, "preload_cuda", lambda: [])
    monkeypatch.setattr(voice_qa, "_W", {})
    got = []
    t1 = threading.Thread(target=lambda: got.append(voice_qa._whisper()))
    t1.start()
    assert inside.wait(10)
    t2 = threading.Thread(target=lambda: got.append(voice_qa._whisper()))
    t2.start()
    time.sleep(0.1)
    assert got == []                                           # lời gọi thứ hai đang đợi, chưa trả None
    release.set()
    t1.join(10)
    t2.join(10)
    assert len(got) == 2 and got[0] is got[1] and isinstance(got[0], WhisperModel)


# ---------------- số đo từng khâu ----------------

def test_kernel_times_the_install_and_first_job_carries_it(monkeypatch, tmp_path):
    import kaggle_job
    import kaggle_worker
    text = kaggle_worker.kernel_text({"kind": "remake", "need_gpu": False})
    assert text.index("_t0 = time.time()") < text.index("r = subprocess.run(") < text.index('os.environ["RM_PIP_S"]') \
        < text.index("import kaggle_job")
    assert len(text.encode()) < 990_000

    async def run_one(spec, tmp):
        return {"ok": True, "timings": {"render": 3.0}}
    monkeypatch.setattr(kaggle_job, "run_one", run_one)
    monkeypatch.setattr(kaggle_job, "prepare_env", lambda spec, app=None: None)
    monkeypatch.setattr(kaggle_job, "JOB_TMP", str(tmp_path / "rm_job"))
    monkeypatch.setenv("RM_PIP_S", "47.3")
    res = kaggle_job.main({"kind": "batch", "jobs": [{}, {}]}, str(tmp_path))
    assert res[0]["timings"] == {"render": 3.0, "pip": 47.3} and res[1]["timings"] == {"render": 3.0}


def test_job_note_lists_kaggle_stages_only_when_measured():
    from rmvideo.app.flow import common
    assert common.kaggle_stages({"tts": 4, "render": 60}) == ""                 # kết quả cũ / thiếu số: ghi chú như trước
    assert common.kaggle_stages({"pip": 47.3, "download": 30.2, "load_tts": 0.0, "sep": 0.4, "tts": 9}) \
        == ", cài thư viện 47s, tải nguồn 30s"
    assert common.kaggle_stages({"load_tts": 35, "sep": 118.6, "pip": "?"}) == ", nạp giọng 35s, tách giọng gốc 119s"
