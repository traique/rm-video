"""🎞️ Hoạt hình cel trên Botkeep (1.16.0): đề (cửa + người kể, cel_auto.new_brief) -> Gemini viết truyện Mỹ ngay trên Botkeep
(rmvideo/cel/story.write — 1.18.0: viết lời -> biên tập viên -> dựng cảnh, mỗi bước ≤ 2 lượt viết lại theo bộ kiểm) -> MỘT phiên Kaggle CPU đọc giọng Kokoro, vẽ,
dựng, kiểm (rmvideo/cel/job.py) -> tải về -> bài đăng YouTube tiếng Anh -> giao như job thường. Không có đường lùi cho phần
dựng (Botkeep 1,5 vCPU không dựng 2.000 khung nổi): Kaggle lỗi là job lỗi, cel_auto chọn khung giờ khác và báo admin."""
from __future__ import annotations

import asyncio
import logging
import os
import shutil

import config
import kaggle_api
import kaggle_worker
import prompt_engine
from queue_manager import Job
from rmvideo.cel import story as story_mod

YT_TAGS = 12


def _log(s: str) -> None:
    logging.info("%s", s if s.startswith("Hoạt hình cel") else "Hoạt hình cel: " + s)


def models() -> list[str]:
    """Model Gemini theo thứ tự thử: CEL_GEMINI_MODEL (trống = model nháp truyện bé), model dự phòng, GEMINI_MODEL, rồi
    GEMINI_FALLBACK_MODELS — không trùng (1.17.1: log job #47 gọi gemini-3.5-flash-lite hai lần, lần hai dưới tên «model
    mặc định»). 1.18.1: cả ba ô đều là gemini-3.5-flash-lite (mặc định mới) thì quá tải là hết đường, nên thêm các model dự
    phòng chung (3.1-flash-lite, 3.6-flash) — mỗi model một hạn mức riêng."""
    order = [config.CEL_GEMINI_MODEL or config.KIDS_GEMINI_MODEL,
             config.CEL_GEMINI_REVISE_MODEL or config.KIDS_GEMINI_REVISE_MODEL, config.GEMINI_MODEL,
             *prompt_engine.fallback_models()]
    return list(dict.fromkeys(m.strip() for m in order if (m or "").strip())) or [""]


def post_pack(story: dict, channel: dict) -> tuple[str, str, str, str]:
    """(tiêu đề, mô tả, hashtag «a,b,c», tiêu đề YouTube): tiêu đề là tên truyện; YouTube lấy câu móc đầu trong `titles`;
    hashtag cố định của kênh đứng trước thẻ Gemini gợi ý, không trùng, không CTA trong mô tả."""
    fixed = [t.strip().lstrip("#") for t in str(channel.get("hashtags") or "").replace(",", " ").split() if t.strip("#")]
    own = [str(t).strip().lstrip("#") for t in story.get("hashtags") or [] if str(t).strip("#")]
    seen: list[str] = []
    for t in fixed + own:
        if t.lower() not in {x.lower() for x in seen}:
            seen.append(t)
    titles = [str(t).strip() for t in story.get("titles") or [] if str(t).strip()]
    title = str(story.get("title") or titles[0] if titles else "Maple Court story").strip()
    desc = str(story.get("description") or story.get("premise") or "").strip()
    return title, desc, ",".join(seen), (titles[0] if titles else title)


async def process_cel(job: Job, tmp: str) -> str:
    import cel_auto
    if not job.brief:
        job.brief = cel_auto.new_brief(job)
    brief = job.brief
    # 1.17.0: kênh có thể dùng tài khoản Kaggle RIÊNG (CEL_KAGGLE_API_TOKEN); chưa điền thì dùng chung tài khoản chính.
    # Mọi lời gọi Kaggle của job (gửi, chờ, huỷ, tải) trong khối này đi bằng tài khoản ấy.
    with kaggle_api.account("cel"):
        return await _process(job, tmp, brief)


async def _process(job: Job, tmp: str, brief: dict) -> str:
    import cel_auto
    m = brief.get("manual")
    if m:                       # 🖐 1.21.0: video của lô làm tay đã gửi về hộp nhận (kaggle_manual.py): chỉ thu + đóng gói
        import kaggle_manual
        story = brief["story"]
        job.step = f"Hoạt hình cel: nhận video làm tay «{str(story.get('title'))[:60]}»"
        res = await asyncio.to_thread(kaggle_manual.collect, m["token"], int(m["k"]), tmp,
                                      list(kaggle_worker.CEL_FETCH), str(m.get("spec_token") or ""))
        return await asyncio.to_thread(finish_cel, job, brief, story, res)
    why = kaggle_worker.enabled()
    if why:
        raise RuntimeError(f"Hoạt hình cel cần Kaggle (CPU): {why}")
    if not (config.GEMINI_API_KEY or "").strip():
        raise RuntimeError("Hoạt hình cel: thiếu GEMINI_API_KEY (Gemini viết truyện trên Botkeep)")
    st_auto = cel_auto.load_state()
    job.step = "Hoạt hình cel: Gemini viết truyện — " + cel_auto.describe(brief)
    story = await story_mod.write(brief, models(), st_auto["stories"], hints=cel_auto.hints(st_auto), log=_log)
    job.note(f"ℹ️ Gemini viết «{story['title']}»: {len(story['narration'])} câu, {len(story['shots'])} cảnh, "
             f"ước {story.get('est_secs', 0):.0f}s. ")
    voice = cel_auto.voice_for(brief)
    engine = cel_auto.tts()
    spec = kaggle_worker.cel_spec(job, story, voice=voice, channel=cel_auto.channel(), speed=cel_auto.speed(),
                                  sfx=cel_auto.sfx_on(), tts=engine)
    acct = " tài khoản riêng" if kaggle_api.active() else ""
    who = f"Chatterbox giọng mẫu {voice}" if engine == "chatterbox" else f"Kokoro {voice}"
    job.step = (f"Hoạt hình cel: gửi Kaggle CPU{acct} ({who} đọc {len(story['narration'])} câu, dựng "
                f"{len(story['shots'])} cảnh) — {cel_auto.describe(brief)}")
    res = await kaggle_worker.produce(spec, tmp, on_step=lambda s: setattr(job, "step", s))
    return await asyncio.to_thread(finish_cel, job, brief, story, res)


def finish_cel(job: Job, brief: dict, story: dict, res: dict) -> str:
    """Kết quả Kaggle đã về máy: kiểm đạt chưa, ảnh bìa cạnh video, bài đăng, kịch bản, bộ nhớ truyện. Trả đường dẫn video."""
    import cel_auto
    if not res.get("ok"):
        raise RuntimeError("Kaggle trả về video không đạt: " + str(res.get("error") or "không rõ lỗi")[:300])
    video = res["video"]
    files = res.get("files") or {}
    out_dir = os.path.dirname(video)
    for name in ("cover.jpg", "contact.jpg"):               # delivery tìm ảnh bìa cạnh file video; contact: bảng cảnh để soát
        if files.get(name) and os.path.exists(files[name]) and os.path.dirname(files[name]) != out_dir:
            shutil.move(files[name], os.path.join(out_dir, name))
    title, desc, tags, yt_title = post_pack(story, cel_auto.channel())
    job.post = prompt_engine.platform_post(title, desc, tags, fb_tags=6, yt_tags=YT_TAGS, yt_title=yt_title)
    job.hook = yt_title
    qa = res.get("qa") or {}
    job.out_dur = float(qa.get("dur") or 0.0)
    job.script = (f"🎞️ {title}\n{cel_auto.describe(brief)}\n\n" + "\n".join(story["narration"])
                  + "\n\n" + "\n".join(f"{s['no']}. {s['set']} / {s['size']} / {s['move']}: "
                                        + ", ".join(f"{c['id']}@{c['mark']} {c['pose']} {c['face']}" for c in s["chars"])
                                        for s in story["shots"]))
    t = res.get("timings") or {}
    job.note(f"ℹ️ Kaggle (CPU): đọc {t.get('tts', 0):.0f}s, dựng {t.get('render', 0):.0f}s ({t.get('spf', 0):.2f} s/khung), "
             f"tiếng {t.get('audio', 0):.0f}s; video {qa.get('dur', 0):.0f}s, {qa.get('motion', 0) * 100:.0f}% khung động, "
             f"{qa.get('changes_10s', 0):.0f} đổi/10s. ")
    for n in res.get("notes") or []:
        job.note(f"ℹ️ {n} ")
    cel_auto.remember_done(job, brief, story, res)
    logging.info("Hoạt hình cel job %s: «%s» %.1fs, %s", job.id, title, job.out_dur, t)
    return video
