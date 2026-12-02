"""Đo thử ảnh -> video LTX-Video cho truyện bé (03/12/2026): spec / kernel không bí mật, việc Kaggle với pipeline giả,
báo cáo, lệnh console."""
import asyncio
import os
import subprocess

import config
import kaggle_job
import kaggle_worker
from rmvideo.kids import images as images_mod, motion


class _FakePipe:
    class _Out:
        def __init__(self, n, w, h, dark):
            import numpy as np
            v = 0 if dark else 120
            self.frames = [[np.full((h, w, 3), v, dtype="uint8") for _ in range(n)]]

    def __init__(self, dark=False):
        self.dark, self.calls = dark, []

    def __call__(self, **kw):
        self.calls.append(kw)
        return self._Out(kw["num_frames"], kw["width"], kw["height"], self.dark)


def _png(path, hue):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=180x320:d=1", "-frames:v", "1",
                    "-vf", f"hue=h={hue}", path], check=True)
    return path


def test_motion_test_job_with_fake_pipe(tmp_path, monkeypatch):
    import sys
    import types
    torch = types.SimpleNamespace(cuda=types.SimpleNamespace(reset_peak_memory_stats=lambda: None, empty_cache=lambda: None,
                                                             max_memory_allocated=lambda: 7.5 * 2**30),
                                  Generator=lambda device="": types.SimpleNamespace(manual_seed=lambda s: None))
    monkeypatch.setitem(sys.modules, "torch", torch)
    loads = []

    def fake_load(dtype, log):
        loads.append(dtype)
        return _FakePipe(dark=(dtype == "fp16"))            # fp16 ra ảnh đen -> phải chuyển bf16
    monkeypatch.setattr(motion, "load", fake_load)
    monkeypatch.setattr(images_mod, "prefetch", lambda model, log=None: None)
    monkeypatch.setattr(images_mod, "generate", lambda plist, seeds, out_dir, model="schnell", log=None, **kw:
                        (os.makedirs(out_dir, exist_ok=True) or [_png(os.path.join(out_dir, f"scene_{k + 1:02d}.png"), k * 90)
                                                                 for k in range(len(plist))]))
    monkeypatch.setattr(motion, "W", 64)
    monkeypatch.setattr(motion, "H", 96)
    spec = {"kind": "kids_motion_test", "image": {"model": "schnell"}, "dtype": "fp16", "token": "m1"}
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    monkeypatch.setattr(kaggle_job, "JOB_TMP", str(tmp_path / "rm_job"))
    res = kaggle_job.main(spec, str(out_dir))[0]
    assert res["ok"] and res["kind"] == "kids_motion_test" and res["token"] == "m1", res.get("error")
    rep = res["report"]
    assert loads == ["fp16", "bf16"] and rep["clips"][0]["dtype"] == "bf16" and not rep["clips"][0]["dark"]
    assert rep["clips"][1]["dtype"] == "bf16" and rep["clips"][0]["frames"] == 121 and rep["clips"][0]["vram_gb"] == 7.5
    assert all((out_dir / n).exists() for n in ("output.mp4", "clip_01.mp4", "clip_02.mp4", "scene_01.png", "report.json"))
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(out_dir / "output.mp4")], capture_output=True, text=True).stdout
    assert 9.5 <= float(probe) <= 10.6
    txt = motion.report_text(rep)
    assert "trung bình" in txt and "bf16" in txt and "2 cảnh" in txt


def test_motion_spec_and_kernel_without_secrets(monkeypatch):
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_bi_mat")
    spec = kaggle_worker.motion_test_spec("bf16")
    assert spec["kind"] == "kids_motion_test" and spec["dtype"] == "bf16" and spec["slug"] == "rmvideo-kids"
    assert kaggle_worker.is_kids(spec) and kaggle_worker.needs_gpu(spec) and "logo_b64" not in spec
    assert kaggle_worker.pip_for(spec).startswith(kaggle_worker.PIP_KIDS) and spec["kernel_sources"] == ["rmvideo-kids-models"]
    text = kaggle_worker.kernel_text(spec)
    compile(text, "kernel.py", "exec")
    from rmvideo.services import kaggle_bundle
    assert "bi_mat" not in text and "rmvideo/kids/motion.py" in kaggle_bundle.files()


def test_console_command_requires_kaggle(monkeypatch):
    from rmvideo.app import commands
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "")

    async def reply(s):
        pass
    ctx = commands.Ctx(source="console", admin=True, reply=reply)
    out = asyncio.run(commands.REGISTRY["kids_motion_test"].fn("", ctx))
    assert out.startswith("❌") and "KAGGLE_API_TOKEN" in out
