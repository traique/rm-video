"""(Kaggle) Một việc «kids»: đề (Botkeep chọn) -> model chữ viết truyện -> 8 ảnh -> giọng VieNeu -> dựng -> result.json.

Chạy trong kaggle_job.run_one khi spec["kind"] == "kids". Không cần key API. Thứ tự nạp model để VRAM không tràn:
model chữ (giải phóng) -> model ảnh (giải phóng) -> VieNeu (nhỏ). qa_video() dùng cả ở Botkeep sau khi tải video về."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import time
from collections.abc import Callable

from rmvideo.kids import dialogue, images as images_mod, llm, prompts, render, story as story_mod

# 1.7.0: video 45-60 giây (trước 60-88) — render.plan tự co vào MAX_LEN = 62 s; QA chỉ chặn video hỏng (dưới 35 giây: thiếu
# giọng / truyện cụt) và video quá giới hạn Reels (90 s). Trần giữ 88 để phiên Kaggle gửi đi từ bản cũ (video 60-88 s) còn
# đang giữ chỗ lúc cập nhật vẫn thu về được, không bỏ phí giờ GPU.
DUR_MIN, DUR_MAX = 35.0, 88.0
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
    if (w, h) != (images_mod.OUT_W, images_mod.OUT_H):
        problems.append(f"khung {w}x{h}, cần {images_mod.OUT_W}x{images_mod.OUT_H}")
    if not await ff.has_audio(path):
        problems.append("không có tiếng")
    return problems


# 1.11.1: mỗi lệnh (ffmpeg…) của một truyện chạy tối đa CMD_CAP giây thay vì trần chung 4 giờ — video bé ≤ 90 giây, dựng
# bình thường vài phút; lệnh treo không còn giữ máy Kaggle (giờ GPU) hàng giờ. Treo hẳn (không dùng CPU) thì ff tự dừng
# sau FF_STALL giây và chạy lại một lần.
CMD_CAP = 20 * 60


async def run(spec: dict, tmp: str, log: Log | None = None) -> dict:
    from rmvideo.media import proc
    with proc.cap(CMD_CAP):
        return await _run(spec, tmp, log)


async def _run(spec: dict, tmp: str, log: Log | None = None) -> dict:
    log = log or (lambda s: logging.info("Truyện bé: %s", s))
    data = spec.get("data") or story_mod.load()
    brief = spec["brief"]
    t: dict = {}
    os.makedirs(tmp, exist_ok=True)
    t0 = time.time()
    image_model = (spec.get("image") or {}).get("model") or "schnell"
    images_mod.prefetch(image_model, log)           # chép model ảnh (14GB) từ ổ gắn về đĩa cục bộ trong lúc viết truyện
    if spec.get("story"):                           # Botkeep đã viết sẵn (Gemini): bỏ bước model chữ
        st, attempts = spec["story"], list(spec.get("attempts") or [])
        log("Truyện đã viết sẵn trên Botkeep, bỏ bước model chữ")
    else:
        try:
            st, attempts = await asyncio.to_thread(llm.generate_story, spec, data, tmp, log)
        except llm.StoryRejected as e:              # các lượt (kể cả chữ model viết) vào result.json để soát lời nhắc
            return {"ok": False, "kind": "kids", "error": str(e), "attempts": e.attempts,
                    "timings": {"llm": round(time.time() - t0, 1)}}
    t["llm"] = round(time.time() - t0, 1)
    texts = [s["text"] for s in st["scenes"]]
    lora = str((spec.get("image") or {}).get("lora") or "")
    prop = (str(st.get("prop_vi") or ""), str(st.get("prop_en") or ""))
    plist = [prompts.image_prompt(s, brief, data, i, use_lora=bool(lora), prop=prop) for i, s in enumerate(st["scenes"])]
    n_sc = len(plist)
    # 1.7.0: ảnh thứ 9 = cận mặt nhân vật chính đang phản ứng, cho 3 giây đầu + ảnh bìa (khung đầu Shorts là ảnh bìa trên
    # bảng tin); ~35 giây GPU. hook_image=False trong spec để tắt.
    want_hook = bool((spec.get("image") or {}).get("hook_image", True)) and bool((st.get("hook") or "").strip())
    if want_hook:
        plist.append(prompts.hook_image_prompt(st, brief, data, use_lora=bool(lora)))
    seeds = [int(brief.get("seed") or 1) + i for i in range(len(plist))]
    t0 = time.time()
    check = (spec.get("image") or {}).get("check", True)
    expected = [len(sc.get("characters") or []) for sc in st["scenes"]] if check else None
    chars = data["characters"]
    colors = [[f"{chars.get(k, {}).get('name_en', '').split()[-1].lower()}:{prompts.shirt_color(chars.get(k, {}))}"
               for k in sc.get("characters") or [] if k in chars]
              for sc in st["scenes"]] if check else None       # «rabbit:red»: soát cả áo nào dưới đầu nào
    contact = [len(sc.get("characters") or []) >= 2 and any(w.get("contact") for w in story_mod.beat_words(sc["text"], brief, data))
               for sc in st["scenes"]] if check else None       # cảnh dạy «hug» / «help» / «share»: hai bạn phải chạm nhau
    props = [prop[1] if prompts.prop_required(i, sc, prop) else "" for i, sc in enumerate(st["scenes"])] if check else None
    main_key = brief.get("main") if brief.get("main") in chars else ""
    if want_hook and check:                         # ảnh móc: đúng một bạn (nhân vật chính), áo đúng màu, không soát đồ vật
        expected = list(expected or []) + [1]
        colors = list(colors or []) + [[f"{chars.get(main_key, {}).get('name_en', '').split()[-1].lower()}:"
                                        f"{prompts.shirt_color(chars.get(main_key, {}))}"] if main_key else []]
        contact = list(contact or []) + [False]
        props = list(props or []) + [""]
    istats: dict = {}
    imgs = await asyncio.to_thread(images_mod.generate, plist, seeds, os.path.join(tmp, "img"), image_model, log,
                                   expected=expected, stats=istats, colors=colors, lora=lora, contact=contact, props=props)
    heads = list(istats.get("heads") or [])
    hook_img = ""
    if want_hook and len(imgs) > n_sc:              # tách ảnh móc khỏi 8 ảnh cảnh, đổi tên cho dễ soát
        last = imgs[n_sc]
        hook_img = os.path.join(os.path.dirname(last), "hook.png")
        os.replace(last, hook_img)
        if os.path.exists(images_mod.hd_path(last)):
            os.replace(images_mod.hd_path(last), images_mod.hd_path(hook_img))
        imgs, heads = imgs[:n_sc], heads[:n_sc]
    species = []
    for sc in st["scenes"]:                         # nhân vật chính của từng cảnh (cú cận mặt nhắm vào bạn ấy)
        ks = [k for k in sc.get("characters") or [] if k in chars]
        k = main_key if main_key in ks else (ks[0] if ks else main_key)
        species.append(chars.get(k, {}).get("name_en", "").split()[-1].lower() if k else "")
    t["image_checked"], t["image_redo"] = istats.get("checked", 0), istats.get("redo", 0)
    t["hook_image"] = bool(hook_img)
    if lora:
        t["lora"] = istats.get("lora", False)
    t["images"] = round(time.time() - t0, 1)
    notes: list[str] = []
    videos: dict[int, str] = {}
    if str(spec.get("motion") or "off") == "key":  # 03/12: clip móc + cảnh hé lộ ảnh -> video (LTX), 6 cảnh kia Ken Burns
        from rmvideo.kids import motion
        tg = motion.targets(st, imgs, hook_img, story_mod.hook_scene(st))
        videos, mstats, mnotes = await asyncio.to_thread(motion.animate_scenes, tg, os.path.join(tmp, "motion"), log,
                                                         str(spec.get("motion_dtype") or "fp16"))
        notes += mnotes
        t["motion"], t["motion_scenes"], t["motion_dtype"] = mstats["secs"], mstats["clips"], mstats["dtype"]
    import kaggle_job
    t0 = time.time()
    synth = kaggle_job.make_synth(spec, None)
    chan = spec.get("channel") or {}
    # 1.12.0: KIDS_ENDING=loop — không đọc câu ôn từ + lời kêu theo dõi (Short kết ngay, tự lặp; từ học + CTA nằm trong mô tả)
    ending = str(spec.get("ending") or "recap")
    recap = story_mod.recap_text(brief, cta=str(chan.get("cta") or "")) if ending != "loop" else ""
    hook = (st.get("hook") or "").strip()           # câu móc 3 giây đầu (đọc trước truyện)
    narrator = (spec.get("voice") or {}).get("name") or ""
    multi = bool((spec.get("voice") or {}).get("multi", True))
    en_voice = str((spec.get("voice") or {}).get("en", dialogue.EN_VOICE) or "")    # trống: VieNeu đọc cả từ tiếng Anh
    chars = data["characters"]
    # mỗi clip (cảnh 0-7, 90 = ôn từ, 91 = móc) là các đoạn (người nói, lời); từ tiếng Anh trong đoạn đọc bằng giọng Anh
    groups: dict[int, list[tuple[str, str]]] = {}
    for i, text in enumerate(texts):
        groups[i] = dialogue.split(text, chars, brief.get("main", "")) if multi else [("narrator", text)]
    if recap:
        groups[90] = [("narrator", recap)]
    if hook:
        groups[91] = [("narrator", hook)]
    en_words = [w["en"] for w in brief.get("words", [])] if en_voice else []
    en_texts = sorted({p for segs in groups.values() for _, part in segs
                       for is_en, p in dialogue.split_english(part, en_words) if is_en})
    en_clip: dict[str, str] = {}
    if en_texts:
        async def _en(j: int, w: str) -> None:
            try:
                en_clip[w] = await dialogue.english_clip(w, os.path.join(tmp, f"en_{j:02d}.wav"), en_voice)
            except Exception as e:
                notes.append(f"từ «{w}» đọc bằng VieNeu (giọng tiếng Anh lỗi: {str(e)[:100]})")
                logging.warning("Truyện bé: %s", notes[-1])
        await asyncio.gather(*[_en(j, w) for j, w in enumerate(en_texts)])
    items: list = []                                # (khoá, lời, giọng) cho VieNeu; khoá = clip*10000 + đoạn*100 + mẩu
    order: dict[int, list] = {}                     # clip -> các mẩu theo thứ tự đọc: khoá VieNeu hoặc đường dẫn giọng Anh
    for g, segs in groups.items():
        seq: list = []
        for j, (who, part) in enumerate(segs):
            voice = dialogue.voice_for(who, chars, narrator)
            pieces = dialogue.split_english(part, en_words)
            if any(is_en and p not in en_clip for is_en, p in pieces):
                pieces = [(False, part)]            # giọng Anh lỗi: đọc cả đoạn bằng VieNeu như trước
            for q, (is_en, p) in enumerate(pieces):
                if is_en:
                    seq.append(en_clip[p])
                else:
                    k = g * 10000 + j * 100 + q
                    items.append((k, p, voice))
                    seq.append(k)
        order[g] = seq
    voiced = await synth(items, tmp)
    from rmvideo.media import voice_qa
    qa, bad = voice_qa.report(synth)                # Whisper nghe lại mẩu VieNeu (kaggle_job.make_synth)
    t.update(qa)
    notes += bad

    async def _clip(g: int, name: str) -> dict:
        """Nối các mẩu của một clip thành một file (một mẩu thì dùng luôn)."""
        paths = [x if isinstance(x, str) else voiced.get(x, {}).get("path") for x in order.get(g, [])]
        paths = [p for p in paths if p]
        if len(paths) > 1:
            return {"path": await dialogue.merge(paths, os.path.join(tmp, name))}
        return {"path": paths[0] if paths else None}
    clips: list[dict] = [await _clip(i, f"scene_{i:02d}.wav") for i in range(len(texts))]   # phần dựng giữ nguyên
    recap_clip = await _clip(90, "recap.wav") if recap else {"path": None}
    hook_clip = await _clip(91, "hook.wav") if hook else {"path": None}
    if en_clip:
        t["en_voice"] = en_voice
    t["voices"] = sorted({v for _, _, v in items})
    t["tts"] = round(time.time() - t0, 1)
    music = None
    if spec.get("music"):
        try:
            music = await kaggle_job.fetch(spec["music"], tmp, "music")
        except Exception as e:
            notes.append(f"không tải được nhạc nền ({str(e)[:100]}): dựng không nhạc")
            logging.warning("Truyện bé: %s", notes[-1])
    t0 = time.time()
    out = os.path.join(tmp, "output.mp4")
    res = await render.render(images_mod.for_render(imgs), clips, texts, brief, out, tmp, music=music, title=st["title"],
                              channel=spec.get("channel") or {}, rnd=random.Random(int(brief.get("seed") or 0)),
                              recap=(recap_clip, recap) if recap_clip.get("path") else None,
                              fx=str(spec.get("fx") or "full"), subs=bool(spec.get("subs", True)),
                              hook=(hook_clip, hook, st.get("hook_text") or "") if hook_clip.get("path") else None,
                              hook_scene=story_mod.hook_scene(st),
                              hook_image=images_mod.for_render([hook_img])[0] if hook_img else None,
                              heads=heads, species=species, ending=ending, videos=videos or None)
    t["render"] = round(time.time() - t0, 1)
    sj = os.path.join(tmp, "story.json")
    with open(sj, "w", encoding="utf-8") as f:
        json.dump({"story": st, "brief": brief, "prompts": plist, "attempts": attempts, "plan": res["plan"]}, f,
                  ensure_ascii=False, indent=1)
    files = {"story.json": sj}
    for i, p in enumerate(imgs, 1):
        files[f"scene_{i:02d}.png"] = p
    if hook_img:
        files["hook.png"] = hook_img
    for key, vp in videos.items():
        files[os.path.basename(vp)] = vp
    import glob
    for p in sorted(glob.glob(os.path.join(tmp, "img", "raw_*_bad*.png"))):     # ảnh bộ kiểm loại: giữ để soát bộ kiểm
        files[os.path.basename(p).replace("raw_", "scene_")] = p
    bad = await qa_video(out)
    if bad:                     # vẫn trả video + ảnh + kịch bản về /kaggle/working để xem được vì sao hỏng (Botkeep coi là lỗi)
        return {"ok": False, "kind": "kids", "error": "Video dựng ra không đạt: " + "; ".join(bad), "video": out,
                "story": st, "brief": brief, "duration": res["length"], "attempts": attempts, "timings": t, "files": files}
    # ảnh bìa SẠCH (1.7.0, «hình đại diện không nên có phụ đề»): ảnh cận mặt của móc (không có thì ảnh cảnh móc) + chữ móc
    clean = hook_img or (imgs[story_mod.hook_scene(st)] if imgs else "")
    cov, thumb = await render.cover(out, tmp, image=clean, text=str(st.get("hook_text") or ""))
    files.update({"cover.jpg": cov, "thumb.jpg": thumb})
    # brief trả về: Qwen viết trên Kaggle thì từ hôm nay (choose_words) chỉ được chốt ở đây -> Botkeep soạn bài đăng / ghi
    # bộ nhớ từ theo đúng từ đã dạy trong video
    return {"ok": True, "kind": "kids", "video": out, "story": st, "brief": brief, "srt": res["srt"],
            "duration": res["length"], "attempts": attempts, "music": bool(music), "music_gain_db": res.get("music_gain_db"),
            "notes": notes, "timings": t, "files": files}
