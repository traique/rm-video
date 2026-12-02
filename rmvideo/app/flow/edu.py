"""📚 Video học trên Botkeep: bài (sách + số bài trong job.brief) -> Gemini đọc trang (cache) -> chọn ý -> Gemini viết kịch bản
theo mẫu cảnh + kiểm bám sách -> một phiên Kaggle (FLUX vẽ ảnh, VieNeu đọc, Chromium chụp khung, FFmpeg) -> tải về -> kiểm
-> bài đăng -> giao như job thường. Không có đường lùi cho phần dựng (Chromium + VieNeu trên GPU): Kaggle lỗi là job lỗi."""
from __future__ import annotations

import asyncio
import logging
import os
import random
import shutil

import config
import kaggle_worker
import prompt_engine
from queue_manager import Job
from rmvideo.edu import ground, job as edu_job, reader, script as script_mod

FB_TAGS, YT_TAGS = 6, 12


def _log(s: str) -> None:
    logging.info("%s", s if s.startswith("Video học") else "Video học: " + s)


async def process_edu(job: Job, tmp: str) -> str:
    import edu_auto
    brief = job.brief or {}
    slug, no = str(brief.get("book") or ""), int(brief.get("lesson") or 0)
    if not slug or not no:
        raise RuntimeError("Video học: job thiếu sách / số bài")
    why = kaggle_worker.enabled()
    if why:
        raise RuntimeError(f"Video học cần Kaggle (GPU): {why}")
    if config.EDU_IMAGE_MODEL != "off":
        why = await asyncio.to_thread(kaggle_worker.kids_ready)      # FLUX nằm trong notebook rmvideo-kids-models
        if why:
            raise RuntimeError(f"Video học (ảnh minh hoạ FLUX): {why} — hoặc đặt EDU_IMAGE_MODEL=off")
    job.step = f"Video học: đọc bài {no}"
    lesson = await reader.lesson(slug, no, _log)
    st = edu_auto.load_state()
    want = brief.get("idea")
    idx, idea = edu_auto.pick_idea(lesson, edu_auto.used_ideas(st, slug, no), int(want) if want is not None else None,
                                   random.Random(int(brief.get("seed") or 0)))
    brief["idea"], brief["idea_title"] = idx, idea.get("title") or ""
    job.note(f"ℹ️ Bài {no} «{lesson.get('title')}» ({len(lesson.get('pdf_pages') or [])} trang, đọc bằng {lesson.get('read_model')}); "
             f"ý {idx + 1}/{len(lesson.get('ideas') or [])}: «{idea.get('title')}». ")
    job.step = f"Video học: Gemini viết kịch bản — {idea.get('title')}"
    channel = edu_auto.channel()
    try:
        script, attempts = await script_mod.write(lesson, idea, channel, _log)
    except script_mod.ScriptRejected as e:
        job.note("⚠️ Kịch bản không qua bộ kiểm bám sách: " + "; ".join(e.attempts[-1].get("problems") or [])[:300] + " ")
        raise RuntimeError(f"Video học: {e}") from None
    job.script = _script_text(script, lesson, idea, attempts)
    job.hook = script.get("title") or idea.get("title") or ""
    job.step = "Video học: gửi Kaggle (vẽ ảnh, đọc giọng, chụp khung, dựng)"
    music = edu_auto.pick_music(random.Random(int(brief.get("seed") or 0)))
    spec = kaggle_worker.edu_spec(job, brief, lesson, script, attempts, music)
    res = await kaggle_worker.produce(spec, tmp, on_step=lambda s: setattr(job, "step", s))
    return await _finish(job, brief, res, script, lesson, attempts)


def _script_text(script: dict, lesson: dict, idea: dict, attempts: list) -> str:
    return (f"📚 {script.get('title')}\n{lesson.get('book')} — bài {lesson.get('no')}: {lesson.get('title')} | ý: {idea.get('title')}\n\n"
            + ground.script_text(script) + (f"\n\n(model viết {len(attempts)} lượt)" if len(attempts) > 1 else ""))


async def _finish(job: Job, brief: dict, res: dict, script: dict, lesson: dict, attempts: list) -> str:
    import edu_auto
    video = res["video"]
    job.step = "Video học: kiểm video"
    bad = await edu_job.qa_video(video)
    if bad:
        raise RuntimeError("Video Kaggle trả về không đạt: " + "; ".join(bad))
    files = res.get("files") or {}
    for name in ("cover.jpg", "thumb.jpg"):
        if files.get(name) and os.path.exists(files[name]):
            shutil.move(files[name], os.path.join(os.path.dirname(video), name))
    title, desc, tags = script_mod.post_pack(script, lesson, edu_auto.channel())
    job.post = prompt_engine.platform_post(title, desc, tags, fb_tags=FB_TAGS, yt_tags=YT_TAGS, yt_title=title)
    job.srt = res.get("srt") or ""
    job.out_dur = float(res.get("duration") or 0.0)
    t = res.get("timings") or {}
    job.note("ℹ️ Kaggle (GPU): " + (f"vẽ {t.get('image_scenes', 0)} ảnh {t.get('images', 0):.0f}s, " if t.get("image_scenes") else "")
             + f"đọc {t.get('tts', 0):.0f}s, chụp {t.get('frames', 0)} khung + dựng {t.get('render', 0):.0f}s"
             + ("; nhạc nền có" if res.get("music") else "; không nhạc nền") + ". ")
    for n in res.get("notes") or []:
        job.note(f"ℹ️ {n} ")
    edu_auto.remember(job, brief, script, lesson)
    logging.info("Video học job %s: «%s» %.1fs, %s", job.id, title, job.out_dur, t)
    return video
