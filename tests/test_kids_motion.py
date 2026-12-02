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


# ---------------- nối vào truyện bé: cảnh móc + cảnh hé lộ ----------------

def _story(hook=True):
    return {"title": "Banh đâu rồi", "hook": "Banh của Thỏ đâu rồi?" if hook else "", "reveal_scene": 7,
            "scenes": [{"text": f"Cảnh {k + 1}", "action_en": f"scene {k + 1} action", "characters": ["rabbit"]} for k in range(8)]}


def test_targets_hook_and_reveal():
    imgs = [f"s{k}.png" for k in range(8)]
    tg = motion.targets(_story(), imgs, "hook.png", 3)
    assert [k for k, _, _ in tg] == [-1, 6] and tg[0][1] == "hook.png" and tg[0][2] == motion.HOOK_MOTION
    assert tg[1][1] == "s6.png" and tg[1][2].startswith("scene 7 action, ")
    tg = motion.targets(_story(hook=False), imgs, "", 3)            # không câu móc: chỉ cảnh hé lộ
    assert [k for k, _, _ in tg] == [6]
    st = _story()
    st["reveal_scene"] = 0                                           # reveal_scene không hợp lệ: cảnh 6
    tg = motion.targets(st, imgs, "", 3)
    assert [k for k, _, _ in tg] == [-1, 5] and tg[0][1] == "s3.png" and "scene 4 action" in tg[0][2]
    assert motion.targets(st, [], "", 3) == []


def test_animate_scenes_fallbacks(tmp_path, monkeypatch):
    loads, calls = [], []

    class _P:
        def __init__(self, dtype):
            self.dtype = dtype

    def factory(dtype, log):
        loads.append(dtype)
        return _P(dtype)

    def fake_animate(pipe, img, prompt, dst, seed=1, **kw):
        calls.append((pipe.dtype, img, seed))
        if img == "boom.png":
            raise RuntimeError("CUDA out of memory")
        open(dst, "wb").write(b"x" * 10)
        return {"secs": 100.0, "vram_gb": 6.0, "dark": pipe.dtype == "fp16", "frames": 121}
    monkeypatch.setattr(motion, "animate", fake_animate)
    items = [(-1, "hook.png", "p1"), (6, "boom.png", "p2"), (2, "s2.png", "p3")]
    out, stats, notes = motion.animate_scenes(items, str(tmp_path / "m"), lambda s: None, "fp16", pipe_factory=factory)
    assert loads == ["fp16", "bf16"] and sorted(out) == [-1, 2] and stats["dtype"] == "bf16" and stats["clips"] == 2
    assert os.path.basename(out[-1]) == "motion_hook.mp4" and os.path.basename(out[2]) == "motion_scene_03.mp4"
    assert len(notes) == 1 and "cảnh 7" in notes[0] and "Ken Burns" in notes[0]
    # quá giờ: bỏ cảnh còn lại
    out, stats, notes = motion.animate_scenes(items[:1] + items[2:], str(tmp_path / "m2"), lambda s: None, "bf16",
                                              max_secs=-1, pipe_factory=factory)
    assert out == {} and any("quá" in n for n in notes)
    # không nạp được model: cả bước bỏ, không ném
    def bad_factory(dtype, log):
        raise RuntimeError("no diffusers")
    out, stats, notes = motion.animate_scenes(items, str(tmp_path / "m3"), lambda s: None, pipe_factory=bad_factory)
    assert out == {} and "không nạp được" in notes[0]


def test_video_fit():
    from rmvideo.kids import render
    assert render.video_fit(5.04, 3.2) == (1.0, 0)                 # cảnh ngắn hơn clip: chiếu thường, cắt
    r, n = render.video_fit(5.04, 7.0)
    assert r == round(7.0 / 5.04, 4) and n == 0                     # chậm 1.39 lần vừa khít
    r, n = render.video_fit(5.04, 12.0)
    assert r == render.VIDEO_SLOW_MAX and n == 1                    # chậm tối đa 1.6 rồi lặp thêm 1 lần
    assert render.video_fit(0, 5.0) == (1.0, 0)


def _wav(path, dur=1.0):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}", "-af",
                    "apad=pad_dur=0.3", "-ar", "24000", "-ac", "1", path], check=True)
    return path


def _clip(path, dur=2.0, hue=0):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=96x160:d={dur}:r=24", "-vf",
                    f"hue=h={hue}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path], check=True)
    return path


def test_render_with_motion_clips(tmp_path):
    import random

    import kids_auto
    from rmvideo.kids import render, story
    data = story.load()
    brief = story.pick(data, [], random.Random(2))
    imgs = [_png(str(tmp_path / f"i{k}.png"), k * 40) for k in range(8)]
    clips = [{"path": _wav(str(tmp_path / f"v{k}.wav"), 1.2)} for k in range(8)]
    texts = [f"Cảnh {k + 1}: Thỏ Trắng nói {brief['words'][0]['en']} với Gấu Nâu nha!" for k in range(8)]
    hook = ({"path": _wav(str(tmp_path / "hook.wav"), 1.2)}, "Banh đâu rồi?", "BANH ĐÂU RỒI!")
    videos = {-1: _clip(str(tmp_path / "m_hook.mp4"), 2.0, 90), 6: _clip(str(tmp_path / "m_7.mp4"), 2.0, 200),
              3: str(tmp_path / "missing.mp4")}                     # clip thiếu: cảnh đó Ken Burns như thường
    out = str(tmp_path / "out.mp4")
    res = asyncio.run(render.render(imgs, clips, texts, brief, out, str(tmp_path), title="x", channel=kids_auto.channel(),
                                    W=180, H=320, fps=12, rnd=random.Random(1), hook=hook, hook_scene=3,
                                    hook_image=imgs[2], videos=videos, ending="loop"))
    assert res["motion"] == 2 and res["plan"]["motion_clips"] == [0, 7]         # clip 0 = móc, cảnh 7 (0-based 6) = clip 7
    assert "0" not in res["plan"]["punches"] and "7" not in res["plan"]["punches"]
    assert os.path.getsize(out) > 10_000 and res["length"] > 10
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "csv=p=0",
                            out], capture_output=True, text=True).stdout
    assert "video,180,320" in probe and "audio" in probe
    # không clip nào: như cũ
    res2 = asyncio.run(render.render(imgs, clips, texts, brief, str(tmp_path / "o2.mp4"), str(tmp_path), title="x",
                                     channel=kids_auto.channel(), W=180, H=320, fps=12, rnd=random.Random(1), ending="loop"))
    assert res2["motion"] == 0 and res2["plan"]["motion_clips"] == []


def test_kids_spec_carries_motion(monkeypatch):
    import random

    from rmvideo.app import job_factory
    from rmvideo.kids import story
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_x")
    data = story.load()
    job = job_factory.kids(brief=story.pick(data, [], random.Random(1)), source="web")
    assert kaggle_worker.kids_spec(job, job.brief)["motion"] == "key"
    monkeypatch.setattr(config, "KIDS_MOTION", "off")
    assert kaggle_worker.kids_spec(job, job.brief)["motion"] == "off"
