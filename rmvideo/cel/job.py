"""(Kaggle CPU) Một việc «cel» (C3): kịch bản JSON đã viết trên Botkeep (story.py) -> Chatterbox Turbo đọc từng câu có
thẻ biểu cảm (1.19.0; Kokoro dự phòng, tts.py) -> thời lượng câu
quyết định cảnh -> dựng song song từng cảnh (shot.compose + hậu kỳ + phụ đề, pipe vào ffmpeg) -> lia nhanh giữa cảnh ->
nối -> ghép tiếng + tiếng hiệu ứng (sfx.py, 1.18.0), −14 LUFS -> kiểm bằng mã (prompt 11 + 3 nhà tù) -> result.json + cover.jpg + story.json + report.json.

Chạy trong kaggle_job.run_one khi spec["kind"] == "cel" (không cần GPU, không key API). Cũng chạy được ở máy thường
(scripts/cel_story_demo.py) với engine «silent» để thử dựng không cần model giọng."""
from __future__ import annotations

import asyncio
import json
import logging
import multiprocessing as mp
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator

import numpy as np
from PIL import Image

from rmvideo.cel import FPS, H, W, check, render, sfx, story as story_mod, tts
from rmvideo.cel.post import Post
from rmvideo.cel.shot import Shot, Stage, compose
from rmvideo.cel.subtitle import Card, Subtitler, cards_for

Log = Callable[[str], None]
DUR_MIN, DUR_MAX = 30.0, 95.0
# Mục tiêu nhịp hình: hụt thì GHI CHÚ, video vẫn giao. Chỉ dưới mức *_HARD (khung đơ / dựng hỏng) mới bỏ video.
# 1.18.4 (job #53, 04/12): video 58,5 s dựng xong 15 phút bị bỏ vì 89 % khung động (mục tiêu 90 %).
MOTION_MIN, MOTION_HARD = 0.90, 0.75
CHANGES_MIN, CHANGES_HARD = 10.0, 5.0
LOUDNORM = "loudnorm=I=-14:TP=-1.0:LRA=9"
TARGET_LUFS = -14.0
LIMITER = "alimiter=limit=0.891:attack=5:release=60:level=false"     # chặn đỉnh −1 dBFS

# trạng thái dùng chung cho các tiến trình con (fork): đặt TRƯỚC khi tạo Pool
_G: dict = {}


def _render_shot(idx: int) -> dict:
    shots: list[Shot] = _G["shots"]
    cards: list[Card] = _G["cards"]
    fps: int = _G["fps"]
    out_dir: str = _G["dir"]
    shot = shots[idx]
    st: Stage = _G.setdefault("stage", Stage())
    post = Post()
    subs = Subtitler(cards)
    t0g = _G["starts"][idx]
    n = max(1, int(round(shot.dur * fps)))
    keep: dict = {}

    def frames() -> Iterator[np.ndarray]:
        for i in range(n):
            t = i / fps
            fr = compose(shot, t, st)
            arr = post(fr.convert("RGB"), int(t0g * fps) + i)
            if i == 0:
                keep["first"] = arr
            keep["last"] = arr
            im = Image.fromarray(arr).convert("RGBA")
            subs.draw(im, t0g + t)
            arr = np.asarray(im.convert("RGB"))
            if i == n // 2:
                keep["mid"] = arr
            yield arr

    path = os.path.join(out_dir, f"seg_{idx:02d}.mp4")
    t1 = time.time()
    spf = render.encode(frames(), path, fps, log=lambda s: None, total=n)
    return {"idx": idx, "path": path, "spf": spf, "n": n, "secs": round(time.time() - t1, 1), **keep}


def measure_lufs(path: str) -> tuple[float, float] | None:
    """(độ to tích hợp LUFS, đỉnh thật dBTP) của tệp tiếng — lượt 1 của chuẩn âm lượng hai lượt. None nếu đo hỏng / im lặng."""
    r = subprocess.run([render.FFMPEG, "-hide_banner", "-nostats", "-i", path, "-af",
                        "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    txt = r.stderr or ""
    i = txt.rfind("{")
    try:
        d = json.loads(txt[i: txt.index("}", i) + 1])
        lufs, tp = float(d["input_i"]), float(d["input_tp"])
    except (ValueError, KeyError):
        return None
    return (lufs, tp) if -70.0 < lufs < 0.0 else None


def normalize_track(track: str, out: str, target: float = TARGET_LUFS) -> str | None:
    """Đưa đường tiếng (mono) về đúng `target` LUFS, đỉnh ≤ −1 dBFS; trả đường dẫn tệp mới, None nếu đo hỏng.

    1.19.0 (job #56, 05/12): loudnorm một lượt (động) đoán khi chưa nghe hết bài, video ra −15,7 LUFS thay vì −14 — YouTube
    chỉ hạ video to, không nâng video nhỏ, nên video nhỏ tiếng hơn video bên cạnh. Giờ: đo (lượt 1) -> cộng đúng chừng ấy dB
    + chặn đỉnh -> đo lại, còn lệch quá 0,4 dB (bộ chặn đỉnh ăn bớt khi phải nâng nhiều) thì bù thêm một lần. Ghép sang
    stereo (aresample, mỗi kênh −3 dB) giữ nguyên độ to đo được của bản mono."""
    src = track
    for k in range(3):
        m = measure_lufs(src)
        if m is None:
            return None
        gain = max(-20.0, min(30.0, target - m[0]))
        if k and abs(gain) <= 0.4:
            return src
        dst = f"{out}.{k}.wav"
        r = subprocess.run([render.FFMPEG, "-y", "-loglevel", "error", "-i", src, "-af",
                            f"volume={gain:.2f}dB,{LIMITER}", "-c:a", "pcm_s16le", dst], capture_output=True, text=True)
        if r.returncode != 0:
            return None
        src = dst
    return src


def _mux(video: str, track: str, out: str) -> None:
    """Ghép tiếng (−14 LUFS đo hai lượt, 48 kHz stereo) và nén bản ra cuối (render.FINAL: medium, crf 23, tune animation,
    ≤ 12 Mb/s): đoạn trung gian ghi veryfast gần như không mất gì; bản 71 s đo 03/12: 21 MB (89 s nén trên 4 nhân) thay vì
    408 MB."""
    norm = normalize_track(track, os.path.splitext(track)[0] + "_norm")
    af = "anull" if norm else LOUDNORM          # đo hỏng: loudnorm một lượt như trước 1.19.0
    cmd = [render.FFMPEG, "-y", "-loglevel", "error", "-i", video, "-i", norm or track, "-filter_complex",
           f"[1:a]{af},aresample=48000:ochl=stereo[a]", "-map", "0:v", "-map", "[a]", *render.FINAL,
           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg ghép tiếng lỗi: " + r.stderr[-400:])


def _probe(path: str) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                        "-of", "json", path], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    info = {"dur": float((d.get("format") or {}).get("duration") or 0), "w": 0, "h": 0, "audio": False}
    for s in d.get("streams") or []:
        if s.get("codec_type") == "video":
            info["w"], info["h"] = int(s.get("width") or 0), int(s.get("height") or 0)
        elif s.get("codec_type") == "audio":
            info["audio"] = True
    return info


def qa(path: str, fps: int = FPS) -> tuple[dict, list[str], list[str]]:
    """Kiểm bằng mã: dài 30–95 s, 1080×1920, có tiếng (lỗi), ≥ 90 % khung chuyển động, ≥ 10 «đổi» / 10 s (mục tiêu: hụt
    là cảnh báo, chỉ dưới MOTION_HARD / CHANGES_HARD mới là lỗi). Trả (số đo, lỗi, cảnh báo)."""
    probs: list[str] = []
    warns: list[str] = []
    if not os.path.exists(path) or os.path.getsize(path) < 100_000:
        return {}, ["không có file video"], []
    info = _probe(path)
    if not DUR_MIN <= info["dur"] <= DUR_MAX:
        probs.append(f"dài {info['dur']:.1f}s, cần {DUR_MIN:.0f}-{DUR_MAX:.0f}s")
    if (info["w"], info["h"]) != (W, H):
        probs.append(f"khung {info['w']}x{info['h']}, cần {W}x{H}")
    if not info["audio"]:
        probs.append("không có tiếng")
    ratio, nfr, diffs = check.motion_ratio(path)
    changes = check.changes_per_10s(diffs, fps)
    if ratio < MOTION_MIN:
        (probs if ratio < MOTION_HARD else warns).append(
            f"chỉ {ratio * 100:.0f}% khung có chuyển động (mục tiêu ≥ {MOTION_MIN * 100:.0f}%, dưới {MOTION_HARD * 100:.0f}% là hỏng)")
    if changes < CHANGES_MIN:
        (probs if changes < CHANGES_HARD else warns).append(
            f"chỉ {changes:.0f} đổi / 10 giây (mục tiêu ≥ {CHANGES_MIN:.0f}, dưới {CHANGES_HARD:.0f} là hỏng)")
    return ({"dur": round(info["dur"], 2), "frames": nfr, "motion": round(ratio, 3), "changes_10s": round(changes, 1)},
            probs, warns)


def pip_error() -> str:
    """Dòng «ERROR» cuối của lệnh pip đầu notebook (kaggle_worker.kernel_text ghi vào RM_PIP_ERR khi pip lỗi): job #51
    chỉ báo «No module named 'kokoro'», lý do thật (spacy biên dịch hỏng) nằm trong log Kaggle mà bot không đọc."""
    lines = [s.strip() for s in (os.environ.get("RM_PIP_ERR") or "").splitlines() if s.strip()]
    errs = [s for s in lines if s.startswith("ERROR")]
    return (errs or lines or [""])[-1][:300]


async def run(spec: dict, tmp: str, log: Log | None = None) -> dict:
    return await asyncio.to_thread(run_sync, spec, tmp, log)


def run_sync(spec: dict, tmp: str, log: Log | None = None) -> dict:
    log = log or (lambda s: logging.info("Truyện cel: %s", s))
    os.makedirs(tmp, exist_ok=True)
    st = spec["story"]
    errs = [e for e in story_mod.problems(st) if not story_mod.is_minor(e)]   # lỗi nhỏ Botkeep đã chấp nhận (1.17.2)
    if errs:
        return {"ok": False, "kind": "cel", "error": "kịch bản không đạt bộ kiểm: " + "; ".join(errs[:5])}
    preview = spec.get("preview") or {}
    fps = int(preview.get("fps") or FPS)
    n_shots = int(preview.get("shots") or 0)
    engine = str(spec.get("tts") or "chatterbox")
    if engine not in tts.ENGINES:
        engine = "chatterbox"
    voice = str(spec.get("voice") or story_mod.data()["characters"][st["narrator"]]["voice"])
    procs = int(spec.get("procs") or render.procs_for())
    t: dict = {}
    notes: list[str] = []
    lines = list(st["narration"])
    if n_shots:
        lines = lines[:n_shots]
    # ---- giọng
    t0 = time.time()
    who = {"chatterbox": f"Chatterbox (giọng mẫu {voice})", "kokoro": f"Kokoro giọng {voice}"}.get(engine, "")
    log(f"{who} đọc {len(lines)} câu" if engine != "silent" else f"im lặng thay giọng ({len(lines)} câu)")
    vstats: dict = {}
    try:
        clips = tts.synth_lines(lines, voice, os.path.join(tmp, "tts"), engine, float(spec.get("speed") or 1.0), log,
                                stats=vstats)
    except Exception as e:
        pe = pip_error() if isinstance(e, ImportError) else ""
        what = "Kokoro" if engine == "kokoro" else "giọng đọc"
        return {"ok": False, "kind": "cel", "error": f"{what} lỗi: {str(e)[:300]}" + (f" — cài gói trên Kaggle hỏng: {pe}" if pe else "")}
    finally:
        tts.release()
    durs = [d for _, d in clips]
    t["tts"] = round(time.time() - t0, 1)
    if vstats.get("fallback"):
        notes.append("giọng: " + vstats["fallback"])
    if vstats.get("kokoro_lines"):
        notes.append(f"giọng: câu {', '.join(map(str, vstats['kokoro_lines']))} Chatterbox đọc lệch 3 lần, đọc bằng Kokoro")
    if vstats.get("engine") == "chatterbox":
        log(f"giọng xong {t['tts']:.0f}s, đọc lại {vstats.get('retries', 0)} lần, khớp thấp nhất "
            f"{min(vstats.get('match') or [1.0]):.2f}")
    # ---- cảnh
    sub_st = {**st, "narration": lines, "shots": st["shots"][:len(lines)]}
    shots = story_mod.build_shots(sub_st, durs)
    starts = story_mod.starts(shots, fps)
    cards = cards_for(story_mod.narration_lines(sub_st, shots, durs, fps), end=starts[-1] + shots[-1].dur)
    bad_subs = Subtitler(cards).safe_violations()
    if bad_subs:
        notes.append("phụ đề: " + "; ".join(bad_subs[:3]))
    seg_dir = os.path.join(tmp, "seg")
    os.makedirs(seg_dir, exist_ok=True)
    _G.clear()
    _G.update({"shots": shots, "cards": cards, "fps": fps, "dir": seg_dir, "starts": starts})
    total_frames = sum(max(1, int(round(s.dur * fps))) for s in shots)
    log(f"dựng {len(shots)} cảnh, {total_frames} khung ở {fps} fps, {procs} tiến trình")
    t0 = time.time()
    results: list[dict] = []
    if procs > 1:
        ctx = mp.get_context("fork")
        with ctx.Pool(procs) as pool:
            for k, r in enumerate(pool.imap_unordered(_render_shot, range(len(shots)))):
                results.append(r)
                if k == 0 or (k + 1) % 5 == 0 or k + 1 == len(shots):
                    done = sum(x["n"] for x in results)
                    el = time.time() - t0
                    log(f"cảnh {k + 1}/{len(shots)} xong ({done}/{total_frames} khung, {el:.0f}s, ước tính còn "
                        f"{el / max(1, done) * (total_frames - done):.0f}s)")
    else:
        for i in range(len(shots)):
            results.append(_render_shot(i))
    results.sort(key=lambda r: r["idx"])
    t["render"] = round(time.time() - t0, 1)
    t["spf"] = round(sum(r["spf"] * r["n"] for r in results) / max(1, total_frames), 3)
    # ---- lia nhanh + nối
    subs = Subtitler(cards)
    segs: list[str] = []
    for r in results:
        segs.append(r["path"])
        s = shots[r["idx"]]
        if s.transition_out == "whip" and r["idx"] + 1 < len(results):
            nxt = results[r["idx"] + 1]
            frs = render.whip_pan(Image.fromarray(r["last"]), Image.fromarray(nxt["first"]), story_mod.WHIP_N, s.whip_dir)
            t_w = starts[r["idx"]] + s.dur
            for k, f in enumerate(frs):
                fa = f.convert("RGBA")
                subs.draw(fa, t_w + k / fps)
                frs[k] = fa.convert("RGB")
            p = os.path.join(seg_dir, f"seg_{r['idx']:02d}_whip.mp4")
            render.encode((np.asarray(f) for f in frs), p, fps, log=lambda s: None)
            segs.append(p)
    silent = os.path.join(tmp, "video_silent.mp4")
    render.concat(segs, silent)
    # ---- tiếng
    t0 = time.time()
    total = starts[-1] + shots[-1].dur
    track = tts.assemble(clips, starts, total, os.path.join(tmp, "track.wav"))
    sounds: list[dict] = []
    if spec.get("sfx", True):                                    # CEL_SFX (1.18.0): tiếng ở vài nhịp + whoosh khi lia
        sounds = sfx.mix(track, sfx.events(sub_st, shots, fps))
        where = ", ".join(f"{x['sfx']}@{x['t']:.1f}s" for x in sounds[:8])
        log(f"tiếng hiệu ứng: {len(sounds)} ({where})" if sounds else "tiếng hiệu ứng: không cảnh nào có")
    out = os.path.join(tmp, "output.mp4")
    _mux(silent, track, out)
    t["audio"] = round(time.time() - t0, 1)
    shutil.rmtree(seg_dir, ignore_errors=True)
    # ---- kiểm + tệp phụ
    t0 = time.time()
    measures, probs, warns = qa(out, fps)
    if n_shots and probs:
        probs = [p for p in probs if not p.startswith("dài")]       # bản xem thử cố ý ngắn
    notes += [f"nhịp hình dưới mục tiêu: {w}" for w in warns]
    t["qa"] = round(time.time() - t0, 1)
    cover = os.path.join(tmp, "cover.jpg")
    Image.fromarray(results[0]["mid"]).convert("RGB").save(cover, quality=90)
    sheet = render.contact_sheet([Image.fromarray(r["mid"]) for r in results], cols=6, labels=[s.label for s in shots])
    contact = os.path.join(tmp, "contact.jpg")
    sheet.convert("RGB").save(contact, quality=85)
    report = {"title": st["title"], "voice": voice, "engine": vstats.get("engine", engine), "voice_stats": vstats,
              "fps": fps, "durs": durs, "starts": starts,
              "qa": measures, "problems": probs, "warnings": warns, "timings": t, "notes": notes, "shots": [s.label for s in shots],
              "sfx": sounds, "edit_notes": st.get("edit_notes") or []}
    rep_path = os.path.join(tmp, "report.json")
    with open(rep_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    story_path = os.path.join(tmp, "story.json")
    with open(story_path, "w", encoding="utf-8") as fh:
        json.dump({**st, "durs": durs, "voice": voice}, fh, ensure_ascii=False, indent=1)
    res = {"ok": not probs, "kind": "cel", "video": out, "files": {"cover.jpg": cover, "story.json": story_path,
                                                                    "report.json": rep_path, "contact.jpg": contact},
           "timings": t, "qa": measures, "notes": notes, "title": st["title"], "titles": st.get("titles") or [],
           "description": st.get("description") or "", "hashtags": st.get("hashtags") or []}
    if probs:
        res["error"] = "video không đạt kiểm: " + "; ".join(probs)
    log(f"xong: {measures} {'ĐẠT' if not probs else 'LỖI ' + res['error']}")
    return res


def summary(res: dict) -> str:
    q, t = res.get("qa") or {}, res.get("timings") or {}
    return (f"{q.get('dur', 0):.0f}s, {q.get('motion', 0) * 100:.0f}% khung động, {q.get('changes_10s', 0):.0f} đổi/10s; "
            f"giọng {t.get('tts', 0):.0f}s, dựng {t.get('render', 0):.0f}s ({t.get('spf', 0):.2f} s/khung)")
