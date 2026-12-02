"""(Kaggle) Một việc «edu»: kịch bản (Botkeep viết + kiểm) -> FLUX vẽ ảnh các cảnh có image_en -> VieNeu đọc -> Chromium
chụp khung mẫu cảnh -> FFmpeg -> output.mp4 + script.json + key_XX.jpg + cover.jpg.

Chạy trong kaggle_job.run_one khi spec["kind"] == "edu". Không cần key API. qa_video() dùng cả ở Botkeep sau khi tải về."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections.abc import Callable

from rmvideo.edu import prompts, render

DUR_MIN, DUR_MAX = 30.0, 92.0
CMD_CAP = 20 * 60
Log = Callable[[str], None]


async def qa_video(path: str) -> list[str]:
    """Kiểm video bằng mã: tồn tại, dài DUR_MIN-DUR_MAX giây, 1080x1920, có tiếng. Trả danh sách lỗi (rỗng = đạt)."""
    from rmvideo.media import ff, renderer
    problems = []
    if not path or not os.path.exists(path) or os.path.getsize(path) < 100_000:
        return ["không có file video"]
    dur = await ff.probe_duration(path)
    if not DUR_MIN <= dur <= DUR_MAX:
        problems.append(f"dài {dur:.1f}s, cần {DUR_MIN:.0f}-{DUR_MAX:.0f}s")
    w, h, _ = await renderer.source_info(path)
    if (w, h) != (render.W, render.H):
        problems.append(f"khung {w}x{h}, cần {render.W}x{render.H}")
    if not await ff.has_audio(path):
        problems.append("không có tiếng")
    return problems


async def run(spec: dict, tmp: str, log: Log | None = None) -> dict:
    from rmvideo.media import proc
    with proc.cap(CMD_CAP):
        return await _run(spec, tmp, log)


def image_scenes(script: dict) -> list[int]:
    return [i for i, sc in enumerate(script.get("scenes") or [])
            if sc.get("template") in prompts.IMAGE_TEMPLATES and str(sc.get("image_en") or "").strip()]


async def _run(spec: dict, tmp: str, log: Log | None = None) -> dict:
    log = log or (lambda s: logging.info("Video học: %s", s))
    script = spec["script"]
    scenes = script["scenes"]
    lesson = spec.get("lesson") or {}
    chan = spec.get("channel") or {}
    t: dict = {}
    notes: list[str] = []
    os.makedirs(tmp, exist_ok=True)
    image_model = str((spec.get("image") or {}).get("model") or "schnell")
    want = image_scenes(script) if image_model != "off" else []
    images: list[str | None] = [None] * len(scenes)
    t0 = time.time()
    if want:
        from rmvideo.kids import images as images_mod
        images_mod.prefetch(image_model, log)
        plist = [prompts.image_prompt(scenes[i]) for i in want]
        seeds = [int(spec.get("seed") or 1) * 100 + i for i in want]
        try:
            paths = await asyncio.to_thread(images_mod.generate, plist, seeds, os.path.join(tmp, "img"), image_model, log)
            for i, p in zip(want, paths):
                images[i] = p
        except Exception as e:                      # FLUX lỗi: cảnh ảnh dựng bằng nền màu, job không hỏng
            notes.append(f"không vẽ được ảnh minh hoạ ({str(e)[:120]}): cảnh ảnh dùng nền màu")
            logging.warning("Video học: %s", notes[-1])
    t["images"] = round(time.time() - t0, 1)
    t["image_scenes"] = len(want)
    import kaggle_job
    t0 = time.time()
    synth = kaggle_job.make_synth(spec, None)
    voice = (spec.get("voice") or {}).get("name") or ""
    items = [(i, str(sc.get("narration") or ""), voice) for i, sc in enumerate(scenes)]
    voiced = await synth(items, tmp)
    from rmvideo.media import voice_qa
    qa, bad = voice_qa.report(synth)
    t.update(qa)
    notes += bad
    clips = [{"path": voiced.get(i, {}).get("path")} for i in range(len(scenes))]
    t["tts"] = round(time.time() - t0, 1)
    music = None
    if spec.get("music"):
        try:
            music = await kaggle_job.fetch(spec["music"], tmp, "music")
        except Exception as e:
            notes.append(f"không tải được nhạc nền ({str(e)[:100]}): dựng không nhạc")
            logging.warning("Video học: %s", notes[-1])
    t0 = time.time()
    out = os.path.join(tmp, "output.mp4")
    label = f"Bài {lesson.get('no')}" if lesson.get("no") else ""
    accent = str(spec.get("accent") or render.ACCENTS[int(spec.get("seed") or 0) % len(render.ACCENTS)])
    res = await render.render(scenes, clips, images, out, tmp, music=music, channel=chan, lesson_label=label, accent=accent,
                              subs=bool(spec.get("subs", True)))
    t["render"] = round(time.time() - t0, 1)
    t["frames"] = res["frames"]
    sj = os.path.join(tmp, "script.json")
    with open(sj, "w", encoding="utf-8") as f:
        json.dump({"script": script, "lesson": lesson, "plan": res["plan"], "attempts": spec.get("attempts") or [],
                   "images": [os.path.basename(p) if p else "" for p in images]}, f, ensure_ascii=False, indent=1)
    files: dict[str, str] = {"script.json": sj}
    for k, kp in enumerate(res["keys"]):
        files[f"key_{k:02d}.jpg"] = kp
    for i, ip in enumerate(images):
        if ip:
            files[f"scene_{i + 1:02d}.png"] = ip
    bad = await qa_video(out)
    if bad:
        return {"ok": False, "kind": "edu", "error": "Video dựng ra không đạt: " + "; ".join(bad), "video": out,
                "duration": res["length"], "timings": t, "files": files, "notes": notes}
    from rmvideo.kids import render as kids_render
    first = res["keys"][0] if res["keys"] else None
    cov, thumb = await kids_render.cover(out, tmp, at=1.3, image=first, text="")
    files.update({"cover.jpg": cov, "thumb.jpg": thumb})
    return {"ok": True, "kind": "edu", "video": out, "srt": res["srt"], "duration": res["length"], "music": bool(music),
            "music_gain_db": res.get("music_gain_db"), "notes": notes, "timings": t, "files": files,
            "plan": res["plan"], "accent": accent}
