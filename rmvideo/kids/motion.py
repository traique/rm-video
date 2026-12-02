"""(Kaggle) Ảnh -> video 5 giây bằng model mở LTX-Video (Lightricks, 2B) cho vài cảnh then chốt của truyện bé.

Bước 1 (03/12/2026): ĐO THỬ trên T4 — lệnh console `kids_motion_test` gửi một phiên: vẽ 2 ảnh FLUX như truyện thật, cho
mỗi ảnh chạy LTX-Video 5 giây khung dọc, đo giây / clip, VRAM đỉnh, ảnh có đen (fp16 tràn số trên T4) không; trả clip về
để xem bằng mắt. Có số liệu rồi mới nối vào truyện bé (cảnh móc + cảnh hé lộ) sau một cài đặt riêng."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from collections.abc import Callable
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
