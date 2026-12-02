"""(Kaggle) Dựng video học: kế hoạch cảnh theo giọng -> khung do Chromium chụp -> FFmpeg ghép khung + giọng + phụ đề + nhạc nền.

Khác truyện bé: không Ken Burns / xfade trong FFmpeg (mọi chuyển động đã nằm trong khung chụp), FFmpeg chỉ ghép ảnh tuần tự
(image2) với tiếng. Dùng lại: compose_voice, phụ đề rải theo khoảng có tiếng (kids.render.subtitle_words), audio_graph nhạc
nền tự hạ khi đang đọc, loudness 2 lượt, encode_args."""
from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Sequence

import subs as subs_mod
from rmvideo.edu import frames
from rmvideo.kids import render as kids_render
from rmvideo.media import ff, renderer, voiceplan

FPS = 30
W, H = 1080, 1920
MAX_LEN = 85.0          # Reels / Shorts ≤ 90 giây; co đệm rồi đọc nhanh hơn khi dài
PAD, GAP = 0.55, 0.25   # lặng sau lời trước khi sang cảnh / lời bắt đầu sau khi vào cảnh
HOOK_GAP = 0.35         # cảnh móc: lời đọc gần như ngay
PAD_MIN, GAP_MIN = 0.3, 0.12
SCENE_MIN = 2.6
TAIL = 0.7              # sau câu cuối (kết lặp, như truyện bé 1.12.0)
TEMPO_MAX, TEMPO_HARD = 1.15, 1.22
BGM_BELOW = 17.0
STYLE = "kids"
ACCENTS = ("teal", "blue", "green", "purple", "orange")


def plan(durs: Sequence[float], max_len: float = MAX_LEN) -> dict:
    """durs: độ dài tiếng nói từng cảnh -> {"scenes": [{start, end, voice_at}], "length", "factor", "pad", "gap"}.
    Dài quá max_len: co đệm, vẫn quá thì giọng đọc nhanh hơn (factor; compose_voice dùng atempo)."""
    def lay(pad: float, gap: float, f: float) -> dict:
        t = 0.0
        out = []
        for i, d in enumerate(durs):
            lead = HOOK_GAP if i == 0 else gap
            length = max(SCENE_MIN, lead + d / f + pad)
            out.append({"start": round(t, 3), "end": round(t + length, 3), "voice_at": round(t + lead, 3)})
            t += length
        if out:
            out[-1]["end"] = round(out[-1]["end"] + TAIL, 3)
        return {"scenes": out, "length": round(out[-1]["end"] if out else 0.0, 3), "factor": round(f, 4), "pad": pad, "gap": gap}
    pl = lay(PAD, GAP, 1.0)
    if pl["length"] > max_len:
        pl = lay(PAD_MIN, GAP_MIN, 1.0)
    f = 1.0
    for _ in range(4):
        if pl["length"] <= max_len or f >= TEMPO_MAX:
            break
        spoken = sum(durs) / f
        fixed = pl["length"] - spoken
        f = min(TEMPO_MAX, f * spoken / max(1.0, max_len - fixed) + 0.002)
        pl = lay(PAD_MIN, GAP_MIN, f)
    if pl["length"] > max_len:
        spoken = sum(durs) / f
        fixed = pl["length"] - spoken
        f = min(TEMPO_HARD, f * spoken / max(1.0, max_len - fixed) + 0.002)
        pl = lay(PAD_MIN, GAP_MIN, f)
    return pl


def scene_payloads(script_scenes: Sequence[dict], pl: dict, durs: Sequence[float], images: Sequence[str | None],
                   channel: dict, lesson_label: str, accent: str) -> list[dict]:
    """Dữ liệu từng cảnh cho scene.html: mẫu + chữ + mốc thời gian (tương đối trong cảnh) + ảnh (file://)."""
    out = []
    n = len(script_scenes)
    f = float(pl["factor"])
    for i, (sc, p) in enumerate(zip(script_scenes, pl["scenes"])):
        img = images[i] if i < len(images) and images[i] else ""
        out.append({"idx": i, "n": n, "template": sc.get("template") or "list", "title": sc.get("title") or "",
                    "items": list(sc.get("items") or []), "pairs": list(sc.get("pairs") or []), "answer": int(sc.get("answer") or 0),
                    "image": frames.file_url(img) if img else "", "start": p["start"], "end": p["end"],
                    "len": round(p["end"] - p["start"], 3), "voice_at": round(p["voice_at"] - p["start"], 3),
                    "voice_dur": round(durs[i] / f, 3), "channel": {"name": channel.get("name") or ""},
                    "lesson_label": lesson_label, "accent": accent})
    return out


async def render(script_scenes: Sequence[dict], clips: Sequence[dict], images: Sequence[str | None], out: str, tmp: str,
                 music: str | None = None, channel: dict | None = None, lesson_label: str = "", accent: str = "teal",
                 subs: bool = True, W: int = W, H: int = H, fps: int = FPS, workers: int = frames.WORKERS) -> dict:
    """clips: [{"path": wav}] theo thứ tự cảnh; images[i]: ảnh FLUX của cảnh i hoặc None. Trả {"length", "plan", "srt", "ass",
    "keys", "frames", "music_gain_db"}."""
    channel = channel or {}
    work = os.path.join(tmp, "edu_render")
    os.makedirs(work, exist_ok=True)
    durs = [await voiceplan.speech_duration(c["path"]) if c.get("path") else 0.0 for c in clips]
    pl = plan(durs)
    f = pl["factor"]
    for c, d in zip(clips, durs):
        c["dur"] = d / f
    total = pl["length"]
    if f > 1.0 or pl["pad"] < PAD:
        logging.info("Video học: lời dài, co đệm còn %.2fs và đọc nhanh hơn x%.3f để vừa %.0fs", pl["pad"], f, MAX_LEN)
    vplan = [{"start": s["voice_at"], "factor": f, "end": s["voice_at"] + d / f} for s, d in zip(pl["scenes"], durs)]
    voice = os.path.join(work, "voice.wav")
    await voiceplan.compose_voice(list(clips), vplan, voice, total)
    texts = [str(sc.get("narration") or "") for sc in script_scenes]
    words = await kids_render.subtitle_words(list(clips), pl, texts)
    ass = os.path.join(work, "subs.ass")
    burn = [w for w in words if w[3] != 0]               # cảnh móc: chữ to đã đủ, khung đầu sạch làm ảnh bìa
    subs_mod.write_ass(burn, ass, None, STYLE, None, pop=True)
    srt = subs_mod.to_srt(words)
    payloads = scene_payloads(script_scenes, pl, durs, images, channel, lesson_label, accent)
    fdir = os.path.join(work, "frames")
    cap = await asyncio.to_thread(frames.capture, payloads, fdir, W, H, fps, logging.info, workers)
    inputs = ["-framerate", str(fps), "-i", os.path.join(fdir, "f_%06d.jpg"), "-i", voice]
    voice_idx, next_idx = 1, 2
    fc = "[0:v]" + (f"subtitles=filename={ass}:fontsdir={ff.ASSETS_DIR}," if subs else "") + "format=yuv420p[v];"
    music_idx = None
    gain = 0.0
    if music and os.path.exists(music):
        music_idx = next_idx
        music_in = ["-stream_loop", "-1", "-t", f"{total:.3f}", "-i", music]
        inputs += music_in
        vo_db = await renderer._mean_db(["-i", voice])
        mu_db = await renderer._mean_db(["-t", f"{total:.2f}", "-i", music], "highpass=f=150,lowpass=f=9000,")
        if mu_db is None or mu_db < -70:
            music_idx = None
            inputs = inputs[:-len(music_in)]
        else:
            gain = max(-45.0, min(6.0, ((vo_db if vo_db is not None and vo_db > -70 else -20.0) - BGM_BELOW) - mu_db))
    fc += kids_render.audio_graph(voice_idx, music_idx, gain, total, sfx=False, fade_out=TAIL)
    fc = await renderer.two_pass_loudness(fc, inputs, total)
    logging.info("Video học: dựng %d cảnh, %d khung, %.1fs, nhạc nền %s", len(payloads), cap["frames"], total,
                 f"{gain:+.0f} dB" if music_idx is not None else "không")
    await ff._run_ffmpeg("-y", *ff.thread_args(), *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                         *renderer.encode_args(H, fps, quality="kids"), "-t", f"{total:.3f}", out)
    return {"length": total, "plan": pl, "srt": srt, "ass": ass, "keys": cap["keys"], "frames": cap["frames"],
            "music_gain_db": gain if music_idx is not None else None}
