"""(Kaggle) Ảnh -> video 5 giây bằng model mở LTX-Video (Lightricks, 2B) cho HAI cảnh then chốt của truyện bé (03/12/2026):
clip móc 3 giây đầu và cảnh hé lộ đáp án (reveal_scene). 6 cảnh còn lại vẫn Ken Burns (rmvideo/kids/render.py): người xem
cảm nhận «video có chuyển động» chủ yếu ở 3 giây đầu và ở cú hé lộ; 8 cảnh ảnh -> video trên T4 tốn thêm 30-40 phút GPU
mỗi truyện, quỹ 30 giờ / tuần không chịu nổi, và model video mở hay làm méo nhân vật (kênh bé cần 4 bạn luôn giống nhau).

KIDS_MOTION = key (mặc định) | off. Lỗi / quá chậm thì cảnh đó quay về Ken Burns, truyện không hỏng (ghi chú về Botkeep).
Lệnh console `kids_motion_test` đo riêng: 2 ảnh FLUX -> 2 clip, giây / clip, VRAM, ảnh đen (fp16 tràn số trên T4 -> bf16)."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from collections.abc import Callable, Sequence
from typing import Any

MODEL = "Lightricks/LTX-Video"
SECONDS, FPS = 5.0, 24
W, H = 512, 896                    # bội số 32, ~9:16; LTX hợp 512-768 cạnh ngắn; dọc lớn hơn T4 không đủ VRAM
STEPS = 30
NEG = "worst quality, inconsistent motion, blurry, jittery, distorted, text, watermark"
Log = Callable[[str], None]
PROMPTS = [     # 2 cảnh mẫu đúng kiểu truyện bé: móc (câu hỏi) + hé lộ
    ("A small white rabbit with big eyes stands in a sunny meadow looking at an empty spot where its red ball used to be, "
     "surprised, Pixar style 3D animation, cute children's storybook, vertical 9:16, no text",
     "the rabbit's ears perk up and it looks around, gentle breeze moves the grass, soft camera push in"),
    ("A brown bear cub proudly holds up a red ball under a big oak tree while a white rabbit and an orange cat cheer, "
     "Pixar style 3D animation, cute children's storybook, bright cheerful colors, vertical 9:16, no text",
     "the bear lifts the ball higher and laughs, the rabbit hops with joy, leaves sway, slow camera orbit"),
]


def _frames_to_mp4(frames: list, out: str, fps: int = FPS) -> None:
    import numpy as np
    arr = [np.asarray(f) for f in frames]
    h, w = arr[0].shape[:2]
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
                          "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    assert p.stdin is not None
    for a in arr:
        p.stdin.write(a.astype("uint8").tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg không ghi được clip")


def _is_dark(frames: list) -> bool:
    import numpy as np
    m = [float(np.asarray(f, dtype=np.float32).mean()) for f in frames[:: max(1, len(frames) // 8)]]
    return max(m) < 12 or any(x != x for x in m)


def load(dtype_name: str, log: Log) -> Any:
    """Pipeline LTX ảnh -> video; chuyển từng phần lên GPU khi dùng (T5-XXL ~9.5GB fp16, transformer 2B ~4GB: T4 16GB không
    chứa cả hai cùng lúc)."""
    import torch
    from diffusers import LTXImageToVideoPipeline
    dtype = {"fp16": torch.float16, "bf16": torch.bfloat16}[dtype_name]
    t0 = time.time()
    pipe = LTXImageToVideoPipeline.from_pretrained(MODEL, torch_dtype=dtype)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    log(f"nạp LTX-Video ({dtype_name}) {time.time() - t0:.0f}s")
    return pipe


def animate(pipe: Any, image_path: str, prompt: str, out: str, seed: int = 1, seconds: float = SECONDS, fps: int = FPS,
            w: int = W, h: int = H, steps: int = STEPS) -> dict:
    """Một clip từ một ảnh. Trả {"secs", "vram_gb", "dark", "frames"}."""
    import torch
    from PIL import Image
    img = Image.open(image_path).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
    n = int(round(seconds * fps))
    n = (n // 8) * 8 + 1                              # LTX: số khung = 8k + 1
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    g = torch.Generator(device="cuda").manual_seed(seed)
    frames = pipe(image=img, prompt=prompt, negative_prompt=NEG, width=w, height=h, num_frames=n, num_inference_steps=steps,
                  generator=g).frames[0]
    secs = time.time() - t0
    _frames_to_mp4(frames, out, fps)
    return {"secs": round(secs, 1), "vram_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2), "dark": _is_dark(frames),
            "frames": n}


async def test_run(spec: dict, tmp: str, log: Log | None = None) -> dict:
    """Việc «kids_motion_test»: 2 ảnh FLUX -> 2 clip LTX (fp16, đen thì thử bf16) -> output.mp4 (nối) + clip_XX.mp4 +
    scene_XX.png + report.json."""
    import asyncio
    log = log or (lambda s: logging.info("Motion test: %s", s))
    from rmvideo.kids import images as images_mod
    os.makedirs(tmp, exist_ok=True)
    rep: dict[str, Any] = {"model": MODEL, "size": [W, H], "seconds": SECONDS, "fps": FPS, "steps": STEPS, "clips": []}
    t0 = time.time()
    images_mod.prefetch(str((spec.get("image") or {}).get("model") or "schnell"), log)
    imgs = await asyncio.to_thread(images_mod.generate, [p for p, _ in PROMPTS], [11, 12], os.path.join(tmp, "img"),
                                   str((spec.get("image") or {}).get("model") or "schnell"), log)
    rep["images_secs"] = round(time.time() - t0, 1)
    import gc
    import torch
    gc.collect()
    torch.cuda.empty_cache()
    files: dict[str, str] = {}
    for i, p in enumerate(imgs, 1):
        files[f"scene_{i:02d}.png"] = p
    dtype = str(spec.get("dtype") or "fp16")
    pipe = await asyncio.to_thread(load, dtype, log)
    clips: list[str] = []
    for i, (img, (_, motion)) in enumerate(zip(imgs, PROMPTS), 1):
        out = os.path.join(tmp, f"clip_{i:02d}.mp4")
        r = await asyncio.to_thread(animate, pipe, img, motion, out, i)
        if r["dark"] and dtype == "fp16":               # fp16 tràn số trên T4: thử bf16 (chậm hơn, nhưng đúng)
            log(f"clip {i} đen với fp16 -> thử bf16")
            del pipe
            gc.collect()
            torch.cuda.empty_cache()
            dtype = "bf16"
            pipe = await asyncio.to_thread(load, dtype, log)
            r = await asyncio.to_thread(animate, pipe, img, motion, out, i)
        r["dtype"] = dtype
        rep["clips"].append(r)
        files[f"clip_{i:02d}.mp4"] = out
        clips.append(out)
        log(f"clip {i}: {r['secs']:.0f}s, VRAM {r['vram_gb']}GB, {dtype}" + (", ĐEN" if r["dark"] else ""))
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{c}'\n" for c in clips)
    video = os.path.join(tmp, "output.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-f", "lavfi", "-i",
                    "anullsrc=r=44100:cl=mono", "-shortest", "-c:v", "copy", "-c:a", "aac", video], check=True)
    rep["total_secs"] = round(time.time() - t0, 1)
    rj = os.path.join(tmp, "report.json")
    with open(rj, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    files["report.json"] = rj
    return {"ok": True, "kind": "kids_motion_test", "video": video, "report": rep, "files": files,
            "duration": SECONDS * len(clips), "timings": {"images": rep["images_secs"], "motion": rep["total_secs"]}}


MOTION_MAX = 12 * 60             # tổng giây cho bước chuyển động trong một truyện: quá thì bỏ cảnh còn lại (giữ giờ GPU)
HOOK_MOTION = ("the character reacts with surprise, blinks and turns the head slightly, ears and hair move gently, "
               "soft slow camera push in, smooth natural motion")
SCENE_MOTION = "gentle natural movement, characters breathe and blink, leaves and grass sway softly, slow camera push in"


def targets(story: dict, imgs: Sequence[str], hook_img: str, hook_scene: int) -> list[tuple[int, str, str]]:
    """[(khoá, ảnh, prompt chuyển động)]: khoá -1 = clip móc (ảnh cận mặt hook_img, không có thì ảnh cảnh móc), khoá i = cảnh
    hé lộ đáp án (reveal_scene 1-based của truyện; không hợp lệ thì cảnh 6). Truyện không có câu móc: chỉ cảnh hé lộ."""
    scenes = story.get("scenes") or []
    n = min(len(scenes), len(imgs))
    if n == 0:
        return []
    out: list[tuple[int, str, str]] = []
    if (story.get("hook") or "").strip():
        hs = min(max(0, int(hook_scene)), n - 1)
        act = str(scenes[hs].get("action_en") or "").strip().rstrip(".")
        out.append((-1, hook_img or imgs[hs], (HOOK_MOTION if hook_img else f"{act}, {SCENE_MOTION}" if act else SCENE_MOTION)))
    rv = int(story.get("reveal_scene") or 0) - 1
    if not 0 <= rv < n:
        rv = max(0, n - 3)
    act = str(scenes[rv].get("action_en") or "").strip().rstrip(".")
    out.append((rv, imgs[rv], f"{act}, {SCENE_MOTION}" if act else SCENE_MOTION))
    return out


def animate_scenes(items: Sequence[tuple[int, str, str]], tmp: str, log: Log, dtype: str = "fp16",
                   max_secs: float = MOTION_MAX, pipe_factory: Callable[[str, Log], Any] | None = None) -> tuple[dict, dict, list]:
    """Chạy LTX cho từng mục của targets(). Trả ({khoá: mp4}, số đo {secs, dtype, vram_gb}, ghi chú). Clip đen với fp16 ->
    nạp lại bf16 (chậm hơn nhưng đúng). Quá max_secs thì bỏ các cảnh còn lại. Lỗi một cảnh: ghi chú, cảnh đó Ken Burns."""
    out: dict[int, str] = {}
    notes: list[str] = []
    stats: dict[str, Any] = {"secs": 0.0, "dtype": dtype, "vram_gb": 0.0, "clips": 0}
    if not items:
        return out, stats, notes
    factory = pipe_factory or load
    os.makedirs(tmp, exist_ok=True)
    t0 = time.time()
    pipe = None
    try:
        pipe = factory(dtype, log)
        for key, img, prompt in items:
            if time.time() - t0 > max_secs:
                notes.append(f"chuyển động: quá {max_secs / 60:.0f} phút, cảnh {'móc' if key < 0 else key + 1} dùng Ken Burns")
                break
            name = "motion_hook.mp4" if key < 0 else f"motion_scene_{key + 1:02d}.mp4"
            dst = os.path.join(tmp, name)
            try:
                r = animate(pipe, img, prompt, dst, seed=7 + key)
                if r["dark"] and dtype == "fp16":
                    log("clip chuyển động đen với fp16 -> nạp lại bf16")
                    pipe = None
                    _free()
                    dtype = stats["dtype"] = "bf16"
                    pipe = factory(dtype, log)
                    r = animate(pipe, img, prompt, dst, seed=7 + key)
                if r["dark"]:
                    notes.append(f"chuyển động: clip {'móc' if key < 0 else 'cảnh ' + str(key + 1)} đen, dùng Ken Burns")
                    continue
                out[key] = dst
                stats["clips"] += 1
                stats["vram_gb"] = max(stats["vram_gb"], r["vram_gb"])
                log(f"chuyển động {'móc' if key < 0 else 'cảnh ' + str(key + 1)}: {r['secs']:.0f}s ({dtype})")
            except Exception as e:                  # hết VRAM, model lỗi: cảnh này Ken Burns
                notes.append(f"chuyển động {'móc' if key < 0 else 'cảnh ' + str(key + 1)} lỗi ({str(e)[:100]}): dùng Ken Burns")
                logging.warning("Truyện bé: %s", notes[-1])
    except Exception as e:                          # không nạp được model: cả bước bỏ
        notes.append(f"không nạp được LTX-Video ({str(e)[:120]}): mọi cảnh Ken Burns")
        logging.warning("Truyện bé: %s", notes[-1])
    finally:
        pipe = None
        _free()
    stats["secs"] = round(time.time() - t0, 1)
    return out, stats, notes


def _free() -> None:
    import gc
    gc.collect()
    try:
        import torch
        torch.cuda.empty_cache()
    except Exception:
        pass


def report_text(rep: dict) -> str:
    cl = rep.get("clips") or []
    if not cl:
        return "chưa có clip nào"
    avg = sum(c["secs"] for c in cl) / len(cl)
    lines = [f"LTX-Video {rep.get('size')} {rep.get('seconds')}s: trung bình {avg:.0f}s / clip ({cl[-1].get('dtype')}), "
             f"VRAM đỉnh {max(c['vram_gb'] for c in cl)}GB, vẽ ảnh {rep.get('images_secs')}s, tổng {rep.get('total_secs')}s"]
    if any(c.get("dark") for c in cl):
        lines.append("⚠️ có clip đen (fp16 tràn số trên T4) — cần bf16 hoặc model khác")
    est = avg * 2 / 60
    lines.append(f"Ước tính nối vào truyện bé (2 cảnh móc + hé lộ): thêm ~{est:.0f} phút GPU mỗi truyện"
                 + (" — chấp nhận được" if est <= 8 else " — nặng, chỉ nên 1 cảnh hoặc giảm bước"))
    return "\n".join(lines)
