"""(Kaggle) Dựng video truyện bé: 8 ảnh + 8 đoạn giọng -> 1080x1920, 30 fps.

- Độ dài mỗi cảnh THEO GIỌNG (thời gian đọc đoạn đó + đệm, tối thiểu SCENE_MIN): lời và hình luôn đổi cùng lúc.
- Ken Burns (zoom / lia) và chuyển cảnh xfade êm, dùng lại biểu thức của chế độ 📸 (slideshow.zoompan_expr, _prep).
- Mở bằng câu móc (ảnh cận mặt nhân vật + chữ to ngay khung đầu, 1.7.0: không thẻ tiêu đề, không phụ đề trong móc); thẻ
  «sorry = xin lỗi» 2,6 giây khi từ đó được đọc lần đầu, màn kết «Hôm nay bé học». Thẻ tiêu đề chỉ còn khi không có móc.
- Mỗi cảnh đủ dài có thêm một cú cận mặt nhân vật ở chỗ ngắt câu giữa cảnh (1.7.0): hình đổi mỗi 3-4 giây thay vì 8-10.
- Phụ đề rải theo khoảng có tiếng của từng đoạn giọng (align.spread_voiced, VieNeu không trả mốc từ), từ tiếng Anh tô màu.
- Nhạc nền (nếu có) ~16 dB dưới giọng, tự hạ thêm khi đang đọc (sidechain như nhạc lót kênh bếp), loudness -14 LUFS.
MỘT lệnh FFmpeg cho cả hình lẫn tiếng (8 cảnh = đúng cỡ một khúc của 📸); track giọng ghép trước bằng voiceplan.compose_voice.
"""
from __future__ import annotations

import asyncio
import logging
import math
import os
import random
from collections.abc import Mapping, Sequence
from typing import Any

import align
import slideshow
import subs as subs_mod
from rmvideo.media import ff, filtergraph, renderer, voiceplan

FPS = 30
# 1.7.0 (YouTube Studio 30/11: video 87 giây, xem trung bình 0:22, người xem rời đi từ giây 3,5 — lúc móc hết và thẻ tiêu đề
# hiện): video 45-60 giây, nhịp nhanh hơn — đệm giữa cảnh ngắn lại, cảnh ngắn không bị kéo dài cho đủ 5 giây.
PAD = 0.55             # giây lặng sau mỗi đoạn giọng trước khi sang cảnh kế (trước 0,7)
GAP = 0.2              # giọng bắt đầu sau khi vào cảnh chừng này
INTRO = 1.4            # cảnh 1 khi KHÔNG có câu móc: giọng bắt đầu muộn hơn (thẻ tiêu đề đang hiện)
TITLE_UNTIL = 3.2      # (không có câu móc) thẻ tiêu đề hiện tới giây này
OUTRO = 3.0            # màn kết: các từ hôm nay + tagline (KIDS_ENDING=recap)
# 1.12.0 (bài «3 nhà tù của Shorts» 30/11: Short không cần «cảm ơn đã xem / đăng ký», báo trước «sắp hết» là người xem vuốt đi
# và video không tự lặp): KIDS_ENDING=loop (mặc định) — kết ngay sau câu cuối, không đọc ôn từ + lời kêu theo dõi, không bảng
# «Hôm nay bé học», không làm sáng nền; nhạc tắt nhanh. Từ học + lời kêu theo dõi đã có trong mô tả bài đăng.
LOOP_TAIL = 0.6        # giây sau câu cuối (đủ để câu cuối không bị cắt cụt) rồi hết — video lặp lại từ khung móc
ENDINGS = ("loop", "recap")
SCENE_MIN = 3.0        # (trước 5,0: cảnh 2 giây lời bị kéo thành 5 giây hình đứng)
XFADE = 0.5
GLOSS = 2.6            # thẻ «sorry = xin lỗi» hiện chừng này giây
BGM_BELOW = 16.0       # nhạc nền thấp hơn giọng chừng này dB (trước khi tự hạ thêm lúc đang đọc)
MOTIONS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up")
TRANSITIONS = ("fade", "dissolve", "smoothleft", "smoothright", "smoothup", "circleopen")
STYLE = "kids"
# Hiệu ứng «động» (19/11, FFmpeg thuần): Ken Burns mạnh hơn + nhịp thở, nảy zoom + rung máy khi có tiếng động trong lời
# (Bịch! Rầm!), hạt bokeh bay nhẹ, vignette, phụ đề bật lên (subs), tiếng whoosh khi chuyển cảnh + «ting» khi dạy từ.
SOUND_WORDS = ("bịch", "rầm", "ầm", "bùm", "đùng", "choang", "phịch", "rắc", "bốp", "xoạch", "tùm", "cốc", "ối", "oái",
               "vù", "xoẹt", "bộp", "cạch")
HIT_GAP = 0.45          # hai cú nảy cách nhau ít nhất chừng này giây
HIT_MAX = 14
KEY_GAP = 0.9           # 1.12.0: nảy zoom ở từ khoá (từ tiếng Anh, câu cảm thán) — thưa hơn tiếng động, không rung máy
KEY_MAX = 16
BREATH = (0.010, 4.0)   # biên độ zoom «thở», chu kỳ giây
PARTICLES = 7           # hạt bokeh bay
SFX_WHOOSH_DB, SFX_DING_DB = -21.0, -17.0


RECAP_GAP = 0.5        # câu ôn từ bắt đầu sau khi vào màn kết chừng này
# Mở đầu «móc» (19/11): 3 giây đầu là ảnh cảnh biến cố + câu móc (câu hỏi/câu cảm) đọc ngay + chữ to, zoom nhanh + whoosh;
# thẻ tiêu đề lùi ra sau, ngắn lại; lời kể bắt đầu sớm hơn.
HOOK_LEAD, HOOK_PAD, HOOK_MIN = 0.25, 0.45, 2.6
HOOK_IMAGE = 2         # ảnh cảnh 3 (chuyện xảy ra) dùng cho mở đầu khi không chọn được theo lời (story.hook_scene)
HOOK_STRENGTH = 1.7    # zoom mạnh hơn cảnh thường
HOOK_ZOOM = 0.22       # clip móc cắt chặt hơn cảnh (zoom thêm chừng này): cùng ảnh nhưng không thấy y hệt khung lúc cảnh đó chiếu
HOOK_ZOOM_CLOSE = 0.04  # 1.7.0: clip móc dùng ảnh cận mặt vẽ riêng (images: hook.png) -> đã sát mặt, chỉ đẩy nhẹ
STORY_LEAD = 0.6       # cảnh 1 (sau móc): lời bắt đầu sau chừng này (trước 0,9 — chờ thẻ tiêu đề, giờ không còn thẻ)
TITLE_LEN = 2.2        # (bản cũ) thẻ tiêu đề sau móc; 1.7.0 không còn hiện khi có móc — người xem rời đi đúng lúc thẻ hiện
MAX_LEN = 62.0         # 1.7.0: video 45-60 giây (trước 87); kế hoạch tự co vào mức này (QA job.DUR_MAX vẫn 88 giây)
PAD_MIN, GAP_MIN = 0.35, 0.12  # đệm tối thiểu khi phải co
TEMPO_MAX = 1.15       # co đệm chưa đủ thì giọng đọc nhanh hơn, tối đa chừng này (atempo, nghe vẫn tự nhiên)
TEMPO_HARD = 1.22      # đường cùng (đo thật 19/11: 1,15 vẫn 91,6 s -> QA loại cả job 13 phút GPU): nhanh thêm chút còn hơn hỏng
# Cú cận mặt giữa cảnh (1.7.0): 8 ảnh cho cả video nên mỗi ảnh đứng 6-10 giây — Shorts giữ người xem bằng hình đổi mỗi 2-4
# giây. Cảnh đủ dài được cắt làm hai cú máy: ảnh rộng (Ken Burns như cũ) rồi cắt thẳng vào mặt nhân vật (khung đầu OWLv2 đã
# dò lúc kiểm ảnh), ở chỗ ngắt câu gần giữa cảnh. Không cần vẽ thêm ảnh.
# 1.12.0 (bài «3 nhà tù của Shorts»: video thoát mức 1k đổi thứ trên màn hình 13 lần / 10 giây, video kẹt chỉ 4 — kênh bé
# 1.11 khoảng 3-5): mỗi cảnh cắt thành 2-4 cú máy (rộng -> cận mặt -> trung cảnh -> cận bạn kia), mỗi cú ~SHOT_TARGET giây,
# cắt ở chỗ ngắt câu / dấu phẩy / chỗ ngừng giữa hai từ gần mốc chia đều nhất.
PUNCH_SHOT_MIN = 1.1   # mỗi cú máy ít nhất chừng này giây (1.7.0: 1,5)
PUNCH_SCENE_MIN = 2.4  # cảnh ngắn hơn: giữ một cú máy (1.7.0: 3,4)
SHOT_TARGET = 1.5      # độ dài mong muốn mỗi cú máy
MAX_SHOTS = 4
SHOT_KINDS = ("wide", "close", "medium", "close2")
PUNCH_HEAD = 0.42      # đầu nhân vật chiếm chừng này bề ngang khung sau khi phóng
PUNCH_ZOOM = (1.35, 2.0)   # độ phóng của cú cận (ảnh gốc 768 điểm ngang: quá 2 lần thì nhoè)
PUNCH_EYE = 0.42       # tâm đầu nằm ở chừng này chiều cao khung (chừa trán, thấy vai)
PUNCH_DEFAULT = (0.5, 0.45, 1.35)   # không có khung đầu (tắt kiểm ảnh / OWLv2 lỗi): phóng giữa ảnh


def plan(durs: Sequence[float], rnd: random.Random | None = None, recap_dur: float = 0.0,
         max_len: float = MAX_LEN, hook_dur: float = 0.0, tail: float | None = None) -> dict:
    """durs: độ dài TIẾNG NÓI từng cảnh -> {"scenes": [{start, end, voice_at, motion}], "transitions": [{start, dur,
    type}], "length", "outro_at", "recap_at", "factor", "pad", "gap"}. Chuyển cảnh j nằm giữa ranh giới cảnh j và
    j+1 (lấn mỗi bên XFADE/2). recap_dur: câu ôn từ đọc trong màn kết -> màn kết dài ra cho vừa.
    Dài quá max_len thì co đệm (PAD/GAP xuống PAD_MIN/GAP_MIN), vẫn quá thì giọng đọc nhanh hơn (factor ≤ TEMPO_MAX;
    compose_voice dùng atempo=factor, độ dài giọng trong kế hoạch là d/factor). tail (1.12.0, KIDS_ENDING=loop): màn kết chỉ
    dài chừng này giây (không có câu ôn từ), thay cho OUTRO."""
    seed = (rnd or random.Random(0)).random()   # cùng hạt -> cùng chuyển động dù xếp lại mấy lần
    voice = [float(d) for d in durs]
    hd = float(hook_dur or 0.0)
    pl = _lay(voice, seed, float(recap_dur), PAD, GAP, 1.0, hd, tail)
    if pl["length"] > max_len:
        pl = _lay(voice, seed, float(recap_dur), PAD_MIN, GAP_MIN, 1.0, hd, tail)
    f = 1.0
    for _ in range(4):                      # cảnh ngắn bị chặn dưới SCENE_MIN nên tính lặp vài vòng cho đúng
        if pl["length"] <= max_len or f >= TEMPO_MAX:
            break
        spoken = (sum(voice) + float(recap_dur) + hd) / f
        fixed = pl["length"] - spoken
        f = min(TEMPO_MAX, f * spoken / max(1.0, max_len - fixed) + 0.002)
        pl = _lay(voice, seed, float(recap_dur), PAD_MIN, GAP_MIN, f, hd, tail)
    if pl["length"] > max_len:              # vẫn dài: nhanh tới TEMPO_HARD (một lần, đủ thì thôi)
        spoken = (sum(voice) + float(recap_dur) + hd) / f
        fixed = pl["length"] - spoken
        f = min(TEMPO_HARD, f * spoken / max(1.0, max_len - fixed) + 0.002)
        pl = _lay(voice, seed, float(recap_dur), PAD_MIN, GAP_MIN, f, hd, tail)
    return pl


def _lay(voice: list[float], seed: float, recap_dur: float, pad: float, gap: float, f: float,
         hook_dur: float = 0.0, tail: float | None = None) -> dict:
    """clips = [móc?] + 8 cảnh; scenes = 8 cảnh truyện; hook = clip móc (ảnh cảnh 3, zoom nhanh) hoặc None."""
    rnd = random.Random(seed)
    outro = max(OUTRO, RECAP_GAP + recap_dur / f + 1.0) if recap_dur else OUTRO
    if tail is not None:
        outro = float(tail)
    clips: list[dict] = []
    t = 0.0
    prev = ""
    hook: dict | None = None
    hook_end = 0.0
    if hook_dur > 0:
        hook_end = round(max(HOOK_MIN, HOOK_LEAD + hook_dur / f + HOOK_PAD), 3)
        hook = {"start": 0.0, "end": hook_end, "voice_at": HOOK_LEAD, "motion": "zoom_in", "hook": True}
        clips.append(hook)
        t = hook_end
        prev = "zoom_in"
    for i, d in enumerate(voice):
        lead = (STORY_LEAD if hook else INTRO) if i == 0 else gap
        length = max(SCENE_MIN, lead + d / f + pad)
        motion = rnd.choice([m for m in MOTIONS if m != prev])
        prev = motion
        clips.append({"start": round(t, 3), "end": round(t + length, 3), "voice_at": round(t + lead, 3),
                      "motion": motion})
        t += length
    clips[-1]["end"] = round(t + outro, 3)                       # màn kết đè lên cảnh cuối (ảnh cảnh 8 giữ nguyên)
    trans = [{"start": round(c["end"] - XFADE / 2, 3), "dur": XFADE, "type": rnd.choice(TRANSITIONS)}
             for c in clips[:-1]]
    if hook:
        trans[0] = {"start": round(hook_end - 0.15, 3), "dur": 0.3, "type": "smoothup"}   # vào truyện dứt khoát
    scenes = clips[1:] if hook else clips
    return {"scenes": scenes, "clips": clips, "hook": hook, "title_at": hook_end,
            "transitions": trans, "length": round(t + outro, 3), "outro_at": round(t, 3),
            "recap_at": round(t + RECAP_GAP, 3), "factor": round(f, 4), "pad": pad, "gap": gap,
            "ending": "loop" if tail is not None else "recap"}


def _clip_bounds(pl: dict) -> list[tuple[float, float]]:
    """[(đầu, cuối)] của từng clip ([móc?] + 8 cảnh) trên trục video: lấn sang chuyển cảnh hai bên."""
    out = []
    tr = pl["transitions"]
    clips = pl.get("clips") or pl["scenes"]
    for j, s in enumerate(clips):
        a = 0.0 if j == 0 else tr[j - 1]["start"]
        b = pl["length"] if j == len(clips) - 1 else tr[j]["start"] + tr[j]["dur"]
        out.append((a, b))
    return out


def _dt(textfile: str, fontsize: int, y: str, enable: str, color: str = "white", box: str = "",
        alpha: str = "") -> str:
    return (f",drawtext=fontfile={ff.FONT_PATH}:textfile={textfile}:expansion=none:fontsize={fontsize}:fontcolor={color}:"
            f"borderw={max(2, fontsize // 16)}:bordercolor=black@0.55{box}:x=(w-text_w)/2:y={y}:enable='{enable}'"
            + (f":alpha='{alpha}'" if alpha else ""))


def _fade_alpha(t0: float, t1: float, d: float = 0.35) -> str:
    return f"if(lt(t-{t0:.2f},{d}),(t-{t0:.2f})/{d},if(gt(t,{t1 - d:.2f}),({t1:.2f}-t)/{d},1))"


def overlays(pl: dict, title: str, words: Sequence[dict], glosses: Sequence[tuple[float, str, str]], channel: dict,
             W: int, H: int, work: str, hook_text: str = "") -> str:
    """Chuỗi bộ lọc chữ (drawtext): chữ móc to (3 giây đầu), thẻ nghĩa từ, sáng nhẹ nền lúc màn kết. Thẻ tiêu đề và
    bảng «Hôm nay bé học» là ảnh PNG (cards.py) overlay trong render(). glosses: [(giây, en, vi)]."""
    k = H / 1280
    out = ""
    hook = pl.get("hook")
    if hook and hook_text:
        hl, hfs = renderer.title_layout(hook_text, W, H)
        hfs = int(min(hfs * 1.25, 92 * k))
        hfiles = renderer.write_lines("\n".join(hl), work, "khk")
        # 1.7.0: hiện NGAY khung đầu, không mờ vào — trên Shorts khung đầu là ảnh bìa (bài viết Vida de Bloco: «khung đầu
        # là gương mặt đang phản ứng, tiêu đề viết đè lên»); chỉ mờ ra lúc hết móc
        a, b = 0.0, round(hook["end"] - 0.1, 2)
        al = f"if(gt(t,{b - 0.2:.2f}),({b:.2f}-t)/0.2,1)"
        y0 = int(H * 0.17)
        for i, p in enumerate(hfiles):
            out += _dt(p, hfs, str(y0 + i * int(hfs * 1.2)), f"between(t,{a},{b})", "0xFFE082", "", al)
    # thẻ nghĩa «sorry = xin lỗi» là ảnh PNG (cards.gloss_pill) overlay trong render()
    # màn kết: KHÔNG phủ tối (19/11: nhìn như màn hình đen) — chỉ sáng nhẹ nền, bảng «Hôm nay bé học» là ảnh PNG overlay
    if pl.get("ending") != "loop":                      # 1.12.0: kết lặp — không có màn kết để làm sáng
        o = pl["outro_at"]
        out += f",drawbox=x=0:y=0:w=iw:h=ih:color=white@0.14:t=fill:enable='gte(t,{o:.2f})'"
    return out


def hits_from_words(words: Sequence[tuple], gap: float = HIT_GAP, limit: int = HIT_MAX) -> list[float]:
    """Mốc giây các từ tượng thanh / thán từ trong phụ đề (Bịch! Rầm! Ối!) -> nảy zoom + rung máy lúc đó."""
    import re
    out: list[float] = []
    for start, _end, tok, *_ in words:
        t = re.sub(r"[^\w]", "", str(tok).lower())            # chữ phụ đề còn nguyên dấu: chỉ bỏ dấu câu, hạ chữ thường
        if t in SOUND_WORDS and (not out or start - out[-1] >= gap):
            out.append(round(float(start), 3))
    return out[:limit]


def keyword_hits(words: Sequence[tuple], keys: Sequence[str] = (), taken: Sequence[float] = (), gap: float = KEY_GAP,
                 limit: int = KEY_MAX) -> list[float]:
    """1.12.0: mốc giây từ khoá -> nảy zoom nhẹ (không rung): từ tiếng Anh của bài (keys, chữ thường) và từ kết câu cảm thán
    «!». Bỏ mốc gần (< gap) mốc đã có (taken: tiếng động) hay mốc trước đó."""
    import re
    keyset = {str(k).lower() for k in keys}
    out: list[float] = []
    for start, _end, tok, *_ in words:
        raw = str(tok).rstrip("»\"”’'")
        t = re.sub(r"[^\w]", "", raw.lower())
        if not (t in keyset or raw.endswith("!")):
            continue
        at = round(float(start), 3)
        if all(abs(at - x) >= gap for x in (*taken, *out)):
            out.append(at)
    return out[:limit]


def head_target(heads: Sequence | None, species: str = "") -> tuple[float, float, float]:
    """(tâm x, tâm y, độ phóng) cho cú cận mặt từ các khung đầu của một ảnh ([(câu hỏi, khung [x0,y0,x1,y1] tỉ lệ 0-1)]):
    đầu của nhân vật chính (theo loài, «bear») nếu thấy, không thì đầu to nhất; không có khung nào thì PUNCH_DEFAULT."""
    boxes = [(str(q), [float(v) for v in b]) for q, b in (heads or []) if b and len(b) == 4 and b[2] > b[0] and b[3] > b[1]]
    if not boxes:
        return PUNCH_DEFAULT
    mine = [b for q, b in boxes if species and q == f"a {species} head"]
    x0, y0, x1, y1 = max(mine or [b for _q, b in boxes], key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    z = min(PUNCH_ZOOM[1], max(PUNCH_ZOOM[0], PUNCH_HEAD / max(0.05, x1 - x0)))
    return round((x0 + x1) / 2, 4), round((y0 + y1) / 2, 4), round(z, 3)


def head_targets(heads: Sequence | None, species: str = "") -> list[tuple[float, float, float]]:
    """Mọi đầu nhân vật trong ảnh dạng (cx, cy, z) — nhân vật chính (theo loài) trước, rồi đầu to tới nhỏ; rỗng khi không có."""
    boxes = [(str(q), [float(v) for v in b]) for q, b in (heads or []) if b and len(b) == 4 and b[2] > b[0] and b[3] > b[1]]
    boxes.sort(key=lambda qb: (0 if species and qb[0] == f"a {species} head" else 1,
                               -(qb[1][2] - qb[1][0]) * (qb[1][3] - qb[1][1])))
    out: list[tuple[float, float, float]] = []
    for _q, (x0, y0, x1, y1) in boxes:
        z = min(PUNCH_ZOOM[1], max(PUNCH_ZOOM[0], PUNCH_HEAD / max(0.05, x1 - x0)))
        t = (round((x0 + x1) / 2, 4), round((y0 + y1) / 2, 4), round(z, 3))
        if all(abs(t[0] - o[0]) > 0.08 or abs(t[1] - o[1]) > 0.08 for o in out):   # cùng một đầu dò hai lần: bỏ
            out.append(t)
    return out


def _cut_points(s0: float, s1: float, gaps: Sequence[tuple[int, float]], n: int, grid: float = 1.0 / FPS) -> list[float]:
    """n-1 mốc cắt trong (s0, s1): mỗi mốc là chỗ ngừng (hạng 0 hết câu, 1 dấu phẩy, 2 giữa hai từ) gần mốc chia đều nhất,
    cách nhau và cách hai đầu ≥ PUNCH_SHOT_MIN; không có chỗ ngừng hợp lệ thì lấy đúng mốc chia đều. Mốc khớp lưới khung
    hình (grid) mà vẫn nằm trong khoảng cho phép (làm tròn không đẩy cú máy xuống dưới PUNCH_SHOT_MIN)."""
    L = s1 - s0
    cuts: list[float] = []
    for k in range(1, n):
        ideal = s0 + L * k / n
        lo = (cuts[-1] if cuts else s0) + PUNCH_SHOT_MIN
        hi = s1 - PUNCH_SHOT_MIN * (n - k)
        if lo > hi:
            break
        win = 0.45 * L / n
        ok = [(r, t) for r, t in gaps if lo <= t <= hi and abs(t - ideal) <= win]
        t = min(ok, key=lambda rt: (rt[0], abs(rt[1] - ideal)))[1] if ok else min(max(ideal, lo), hi)
        snap = s0 + round((t - s0) / grid) * grid
        if snap > hi:
            snap -= grid
        if snap < lo:
            snap += grid
        cuts.append(round(snap, 4) if lo - 1e-9 <= snap <= hi + 1e-9 else round(t, 4))
    return cuts


def punch_plan(pl: dict, words: Sequence[tuple], heads: Sequence | None = None, species: Sequence[str] = ()) -> dict:
    """{chỉ số clip: {"at": mốc cắt đầu, "cuts": [mốc cắt], "shots": [{"kind", "cx", "cy", "z"}], "cx", "cy", "z"}} — cảnh dài
    ≥ PUNCH_SCENE_MIN được cắt làm 2-MAX_SHOTS cú máy (~SHOT_TARGET giây mỗi cú) ở chỗ ngắt câu: rộng (Ken Burns của cảnh) ->
    cận mặt nhân vật chính -> trung cảnh -> cận bạn kia (không có thì cận chặt hơn). Cảnh cuối tính tới lúc vào màn kết.
    heads[i]: khung đầu của ảnh cảnh i; species[i]: loài nhân vật chính cảnh đó."""
    out: dict[int, dict] = {}
    off = 1 if pl.get("hook") else 0
    fps_grid = 1.0 / FPS
    for i, sc in enumerate(pl["scenes"]):
        s0 = float(sc["start"])
        s1 = min(float(sc["end"]), float(pl["outro_at"]))
        L = s1 - s0
        if L < PUNCH_SCENE_MIN:
            continue
        n = max(2, min(MAX_SHOTS, int(L / SHOT_TARGET + 0.5)))
        while n > 2 and L / n < PUNCH_SHOT_MIN:
            n -= 1
        mine = [w for w in words if len(w) > 3 and w[3] == i]
        gaps: list[tuple[int, float]] = []
        for w, nxt in zip(mine, mine[1:]):
            tok = str(w[2]).rstrip("»\"”’'")
            rank = 0 if tok.endswith((".", "!", "?", "…")) else (1 if tok.endswith((",", ";", ":")) else 2)
            gaps.append((rank, (float(w[1]) + float(nxt[0])) / 2))
        cuts = _cut_points(s0, s1, gaps, n, fps_grid)
        if not cuts:
            continue
        spc = species[i] if i < len(species) else ""
        hs = head_targets(heads[i] if heads and i < len(heads) else None, spc)
        cx, cy, z = hs[0] if hs else PUNCH_DEFAULT
        shots: list[dict[str, Any]] = [{"kind": "wide"}]
        for k in range(1, len(cuts) + 1):
            kind = SHOT_KINDS[k % len(SHOT_KINDS)]
            if kind == "close":
                shots.append({"kind": "close", "cx": cx, "cy": cy, "z": z})
            elif kind == "medium":                  # trung cảnh: thấy nhân vật + quanh đó, khác hẳn cú rộng lẫn cú cận
                shots.append({"kind": "medium", "cx": cx, "cy": cy, "z": round(max(1.12, min(1.4, z * 0.72)), 3)})
            elif len(hs) > 1:                       # cận bạn kia (phản ứng) khi ảnh có hai nhân vật
                ox, oy, oz = hs[1]
                shots.append({"kind": "close2", "cx": ox, "cy": oy, "z": oz})
            else:
                shots.append({"kind": "close2", "cx": cx, "cy": cy, "z": round(min(PUNCH_ZOOM[1], z * 1.15), 3)})
        out[i + off] = {"at": cuts[0], "cuts": cuts, "shots": shots, "cx": cx, "cy": cy, "z": z}
    return out


def _close_xy(cx: float, cy: float) -> tuple[str, str]:
    """Góc trên trái của khung cận (zoompan x, y) để đầu ở giữa ngang và ở PUNCH_EYE chiều cao, không ra ngoài ảnh."""
    x = f"max(0,min(iw-iw/zoom,iw*{cx:.4f}-iw/zoom/2))"
    y = f"max(0,min(ih-ih/zoom,ih*{cy:.4f}-ih/zoom*{PUNCH_EYE}))"
    return x, y


VIDEO_SLOW_MAX = 1.6             # clip ảnh -> video (5 s) được chiếu chậm tối đa 1.6 lần cho vừa cảnh; vẫn thiếu thì lặp


def video_fit(clip_dur: float, scene_len: float) -> tuple[float, int]:
    """(hệ số chậm, số lần lặp thêm cho -stream_loop) để clip dài clip_dur phủ hết scene_len giây."""
    if clip_dur <= 0:
        return 1.0, 0
    ratio = min(VIDEO_SLOW_MAX, max(1.0, scene_len / clip_dur))
    eff = clip_dur * ratio
    return round(ratio, 4), max(0, math.ceil(scene_len / eff - 1e-6) - 1)


def video_graph(pl: dict, sizes: Sequence[tuple[int, int]], W: int, H: int, fps: int, avail: set,
                hits: Sequence[float] = (), fx: str = "full", punches: dict | None = None,
                hook_close: bool = False, shakes: Sequence[float] | None = None,
                videos: Mapping[int, float] | None = None) -> str:
    """[0..n-1:v] ảnh -> zoompan từng cảnh (Ken Burns + thở + nảy/rung theo tiếng động) -> xfade chuỗi -> [vx].
    punches (punch_plan): clip nào cắt làm hai cú máy (rộng -> cận mặt, cắt thẳng). hook_close: clip móc là ảnh cận mặt vẽ
    riêng (chỉ đẩy nhẹ HOOK_ZOOM_CLOSE thay vì HOOK_ZOOM). shakes (1.12.0): mốc rung máy (tiếng động); None = như hits.
    videos {j: hệ số chậm}: clip j là VIDEO (ảnh -> video LTX, rmvideo/kids/motion.py) đã lặp sẵn ở input: chiếu chậm theo
    hệ số, cắt vừa cảnh, không zoompan / không cú cận."""
    parts = []
    bounds = _clip_bounds(pl)
    motion_on = fx != "off"
    clips = pl.get("clips") or pl["scenes"]
    punches = punches or {}
    videos = videos or {}

    def breath(z: str, a: float) -> str:
        return f"({z})+{BREATH[0]}*sin(2*PI*({a:.4f}+on/{fps})/{BREATH[1]})" if motion_on else z

    for j, (a, b) in enumerate(bounds):
        if j in videos:
            parts.append(f"[{j}:v]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
                         f"setpts=PTS*{videos[j]:.4f},fps={fps},trim=duration={b - a:.4f},setpts=PTS-STARTPTS,"
                         f"settb=1/{fps},setpts=N/{fps}/TB,format=yuv420p,setsar=1[c{j}]")
            continue
        w, h = sizes[j]
        pulses = list(hits) if motion_on else []
        jolts = (list(hits) if shakes is None else list(shakes)) if motion_on else []
        strength = HOOK_STRENGTH if clips[j].get("hook") else (1.25 if motion_on else 1.0)
        pu = punches.get(j)
        cuts: list[float] = []
        if pu and not clips[j].get("hook"):
            for t in [float(x) for x in (pu.get("cuts") or [pu["at"]])]:
                if a + PUNCH_SHOT_MIN / 2 < t < b - PUNCH_SHOT_MIN / 2 and (not cuts or t - cuts[-1] >= PUNCH_SHOT_MIN / 2):
                    cuts.append(t)
        if pu and cuts:
            edges = [a, *cuts, b]
            n = len(edges) - 1
            shots = list(pu.get("shots") or [])
            shots += [{"kind": "close" if k % 2 else "wide", "cx": pu["cx"], "cy": pu["cy"], "z": pu["z"]}
                      for k in range(len(shots), n)]
            parts.append(f"{slideshow._prep(j, w, h, W, H)},split={n}" + "".join(f"[p{j}_{k}]" for k in range(n)))
            alt = [m for m in MOTIONS if m != clips[j]["motion"]]
            for k in range(n):
                t0, t1 = edges[k], edges[k + 1]
                nk = max(2, int(round((t1 - t0) * fps)) + 1)
                sh = shots[k]
                if sh.get("kind", "wide") == "wide":
                    motion = clips[j]["motion"] if k == 0 else alt[(j + k) % len(alt)]
                    zk, xk, yk = slideshow.zoompan_expr(motion, "calm", nk, t0, pulses, jolts, t1, strength)
                else:                               # cận / trung cảnh: đẩy nhẹ vào mặt nhân vật
                    z2, _x, _y = slideshow.zoompan_expr("zoom_in", "calm", nk, t0, pulses, [], t1, 0.5)
                    zk = f"{float(sh['z']):.3f}*({z2})"
                    xk, yk = _close_xy(float(sh["cx"]), float(sh["cy"]))
                parts.append(f"[p{j}_{k}]zoompan=z='{breath(zk, t0)}':x='{xk}':y='{yk}':d={nk}:s={W}x{H}:fps={fps},"
                             f"trim=duration={t1 - t0:.4f},setpts=PTS-STARTPTS,format=yuv420p,setsar=1[s{j}_{k}]")
            # concat trả timebase 1/1000000, xfade cần cùng timebase với các clip zoompan (1/fps)
            parts.append("".join(f"[s{j}_{k}]" for k in range(n))
                         + f"concat=n={n}:v=1:a=0,settb=1/{fps},setpts=N/{fps}/TB,setsar=1[c{j}]")
            continue
        nf = max(2, int(round((b - a) * fps)) + 1)
        z, x, y = slideshow.zoompan_expr(clips[j]["motion"], "calm", nf, a, pulses, jolts, b, strength)
        if clips[j].get("hook"):
            z = f"({z})+{HOOK_ZOOM_CLOSE if hook_close else HOOK_ZOOM}"
        parts.append(f"{slideshow._prep(j, w, h, W, H)},zoompan=z='{breath(z, a)}':x='{x}':y='{y}':d={nf}:s={W}x{H}:fps={fps},"
                     f"trim=duration={b - a:.4f},setpts=PTS-STARTPTS,format=yuv420p,setsar=1[c{j}]")
    cur = "[c0]"
    for j, tr in enumerate(pl["transitions"]):
        typ = tr["type"] if tr["type"] in avail else "fade"
        parts.append(f"{cur}[c{j + 1}]xfade=transition={typ}:duration={tr['dur']:.3f}:offset={tr['start']:.3f}[x{j}]")
        cur = f"[x{j}]"
    tail = ",vignette=angle=PI/5.5" if motion_on else ""
    return ";".join(parts) + f";{cur}null{tail}[vx]"


def card_graph(src: str, dst: str, title_idx: int, end_idx: int, pl: dict, W: int, H: int,
               pills: Sequence[tuple[int, float]] = ()) -> str:
    """[src] + thẻ tiêu đề (hiện t0..t1, mờ vào/ra; title_idx < 0 = không có thẻ — 1.7.0: video có câu móc) + thẻ nghĩa
    từng từ (input, mốc giây; hiện GLOSS giây ở 11% chiều cao) + bảng kết (từ outro_at, mờ vào; end_idx < 0 = không có — 1.12.0
    KIDS_ENDING=loop) -> [dst]. Ảnh thẻ là input loop."""
    o = float(pl["outro_at"])
    parts: list[str] = []
    cur = src
    if title_idx >= 0:
        t0 = float(pl.get("title_at") or 0.0)
        t1 = round(t0 + (TITLE_LEN if pl.get("hook") else TITLE_UNTIL), 2)
        parts += [f"[{title_idx}:v]format=rgba,fade=t=in:st={t0:.2f}:d=0.3:alpha=1,fade=t=out:st={t1 - 0.3:.2f}:d=0.3:"
                  "alpha=1[ct]",
                  f"{src}[ct]overlay=x=(W-w)/2:y={int(H * 0.27)}-h/2:enable='between(t,{t0:.2f},{t1:.2f})':format=auto[cv1]"]
        cur = "[cv1]"
    for j, (idx, at) in enumerate(pills):
        a, b = round(at, 2), round(at + GLOSS, 2)
        parts.append(f"[{idx}:v]format=rgba,fade=t=in:st={a}:d=0.25:alpha=1,fade=t=out:st={b - 0.25:.2f}:d=0.25:alpha=1[cg{j}]")
        parts.append(f"{cur}[cg{j}]overlay=x=(W-w)/2:y={int(H * 0.11)}-h/2:enable='between(t,{a},{b})':format=auto[cgv{j}]")
        cur = f"[cgv{j}]"
    if end_idx < 0:
        parts.append(f"{cur}null{dst}")
        return ";".join(parts)
    parts.append(f"[{end_idx}:v]format=rgba,fade=t=in:st={o:.2f}:d=0.45:alpha=1[ce]")
    parts.append(f"{cur}[ce]overlay=x=(W-w)/2:y=(H-h)/2-{int(H * 0.04)}:enable='gte(t,{o:.2f})':format=auto{dst}")
    return ";".join(parts)


def sprites(work: str) -> list[str]:
    """Hai hạt bokeh (PNG có alpha, PIL): đĩa mềm và đĩa nhỏ sáng hơn."""
    from PIL import Image, ImageDraw, ImageFilter
    out = []
    for name, size, alpha, blur in (("bokeh_a", 96, 150, 10), ("bokeh_b", 56, 200, 5)):
        im = Image.new("RGBA", (size, size), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        m = size // 6
        d.ellipse((m, m, size - m, size - m), fill=(255, 250, 225, alpha))
        im = im.filter(ImageFilter.GaussianBlur(blur))
        p = os.path.join(work, f"{name}.png")
        im.save(p)
        out.append(p)
    return out


def particle_graph(first_input: int, n_sprites: int, W: int, H: int, rnd: random.Random, n: int = PARTICLES) -> str:
    """[vx] + hạt bokeh bay lên lững lờ, đung đưa ngang -> [vp]. Ảnh hạt là input first_input.. (loop)."""
    k = H / 1920
    parts = []
    per = [0] * n_sprites
    for i in range(n):
        per[i % n_sprites] += 1
    for si in range(n_sprites):
        labels = "".join(f"[s{si}_{m}]" for m in range(per[si]))
        parts.append(f"[{first_input + si}:v]format=rgba,split={per[si]}{labels}")
    cur = "[vx]"
    for i in range(n):
        si, m = i % n_sprites, i // n_sprites
        sc = round(rnd.uniform(0.5, 1.3) * k, 3)
        v = rnd.uniform(22, 48) * k                    # px/giây bay lên
        x0 = rnd.uniform(0.05, 0.9) * W
        amp = rnd.uniform(18, 46) * k
        period = rnd.uniform(3.5, 7.0)
        off = rnd.uniform(0, H)
        ph = rnd.uniform(0, 6.28)
        parts.append(f"[s{si}_{m}]scale=iw*{sc}:ih*{sc}[q{i}]")
        parts.append(f"{cur}[q{i}]overlay=x='{x0:.0f}+{amp:.0f}*sin(2*PI*t/{period:.2f}+{ph:.2f})':"
                     f"y='{H}-mod(t*{v:.1f}+{off:.0f},{H + 160})':eval=frame:format=auto[o{i}]")
        cur = f"[o{i}]"
    return ";".join(parts) + f";{cur}null[vp]"


async def sfx_files(work: str) -> dict[str, str]:
    """Tiếng động tự tạo (không cần file bản quyền): whoosh (nhiễu hồng vuốt) và ting (sine tắt dần + bội âm)."""
    wh = os.path.join(work, "sfx_whoosh.wav")
    await ff._run_ffmpeg("-y", "-f", "lavfi", "-i", "anoisesrc=c=pink:r=44100:d=0.6", "-af",
                         "lowpass=f=1600,highpass=f=180,volume='if(lt(t,0.22),t/0.22,max(0,(0.6-t)/0.38))':eval=frame", wh)
    dg = os.path.join(work, "sfx_ding.wav")
    await ff._run_ffmpeg("-y", "-f", "lavfi", "-i", "sine=f=1318:r=44100:d=0.8", "-f", "lavfi", "-i",
                         "sine=f=2637:r=44100:d=0.8", "-filter_complex",
                         "[0:a]volume='0.6*exp(-4.5*t)':eval=frame[a];[1:a]volume='0.18*exp(-7*t)':eval=frame[b];"
                         "[a][b]amix=inputs=2:normalize=0[o]", "-map", "[o]", dg)
    return {"whoosh": wh, "ding": dg}


def sfx_graph(idx: dict[str, int], events: dict[str, list[float]]) -> str:
    """Các input tiếng động -> [sfx]: mỗi mốc một bản adelay, trộn lại."""
    parts, labels = [], []
    for name, times in events.items():
        if not times or name not in idx:
            continue
        db = SFX_WHOOSH_DB if name == "whoosh" else SFX_DING_DB
        outs = "".join(f"[{name}{i}]" for i in range(len(times)))
        parts.append(f"[{idx[name]}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={db:.1f}dB,"
                     f"asplit={len(times)}{outs}")
        for i, t in enumerate(times):
            ms = int(max(0.0, t) * 1000)
            parts.append(f"[{name}{i}]adelay={ms}|{ms}[{name}d{i}]")
            labels.append(f"[{name}d{i}]")
    if not labels:
        return ""
    return ";".join(parts) + f";{''.join(labels)}amix=inputs={len(labels)}:normalize=0:dropout_transition=0[sfx]"


# 1.11.1: đầu vào lặp (-loop 1 ảnh PNG, -stream_loop -1 nhạc) phải dừng ĐÚNG lúc đầu ra dừng (-t trước -i bằng đúng -t của
# đầu ra). Còn khung hình ở đầu vào khi đầu ra đã đủ `total` làm FFmpeg ≥ 7 (bộ lập lịch đa luồng; Botkeep / CI dùng FFmpeg
# 8) thỉnh thoảng kẹt chéo ở bước kết thúc: 122 luồng đứng chờ, gần 0% CPU, không bao giờ xong. Đo 01/12 với FFmpeg 9, 12
# lệnh dựng song song: lặp vô hạn 5/12 lần treo; -t = total + 1 giây 9/24; -t = total đúng 0/72, hình giống hệt từng điểm
# ảnh. FFmpeg 6.1: 0/12 mọi cách.


def looped(fps: int, total: float, path: str) -> list[str]:
    """Đầu vào ảnh lặp dừng đúng lúc video dừng: -loop 1 -framerate fps -t total -i path."""
    return ["-loop", "1", "-framerate", str(fps), "-t", f"{total:.3f}", "-i", path]


def audio_graph(voice_idx: int, music_idx: int | None, gain_db: float, total: float, sfx: bool = False,
                fade_out: float = 2.5) -> str:
    """[vx] đã có; thêm phần tiếng -> [a]: giọng (+ tiếng động [sfx]) (+ nhạc nền tự hạ khi đang đọc) -> loudnorm.
    fade_out: nhạc nền nhỏ dần chừng này giây cuối (1.12.0 kết lặp: ngắn, nghe không như «hết phim»)."""
    vo = f"[{voice_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo"
    if sfx:
        vo = f"{vo}[vo0];[vo0][sfx]amix=inputs=2:duration=first:normalize=0"
    if music_idx is None:
        return f"{vo},{filtergraph.LOUDNORM},{filtergraph.AOUT},apad=whole_dur={total:.2f},atrim=duration={total:.2f}[a]"
    return (f"{vo},asplit=2[vo][key];"
            f"[{music_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,atrim=0:{total:.2f},asetpts=PTS-STARTPTS,"
            f"highpass=f=150,lowpass=f=9000,volume={gain_db:.1f}dB,afade=t=in:st=0:d=1.5,"
            f"afade=t=out:st={max(0.0, total - fade_out):.2f}:d={fade_out:.2f}[bed0];"
            f"[bed0][key]{filtergraph.VOICE_BED_DUCK}[bed];"
            f"[vo][bed]amix=inputs=2:duration=first:normalize=0,{filtergraph.LOUDNORM},{filtergraph.AOUT},"
            f"apad=whole_dur={total:.2f},atrim=duration={total:.2f}[a]")


async def subtitle_words(clips: Sequence[dict], pl: dict, texts: Sequence[str],
                         recap: tuple[dict, str] | None = None, hook: tuple | None = None) -> list:
    """[(start, end, chữ, cảnh)] rải theo khoảng có tiếng của từng đoạn giọng (đo năng lượng, không cần mốc từ). recap:
    giữ tham số cho tương thích, không rải phụ đề cho câu ôn từ."""
    out = []
    items = [(cl, sc["voice_at"], text) for cl, sc, text in zip(clips, pl["scenes"], texts)]
    # câu ôn từ trong màn kết KHÔNG có phụ đề (bảng «Hôm nay bé học» đã đủ; phản hồi 19/11) — chỉ đọc
    if hook and hook[0].get("path") and pl.get("hook"):
        items.append((hook[0], pl["hook"]["voice_at"], hook[1]))
    f = float(pl.get("factor") or 1.0)        # giọng đọc nhanh hơn: mốc có tiếng cũng dồn lại theo
    for k, (cl, at, text) in enumerate(items):
        if not cl.get("path") or not text.strip():
            continue
        ivs = await voiceplan.voiced_intervals(cl["path"]) or []
        dur = float(cl.get("dur") or 0.0) or (ivs[-1][1] / f if ivs else 2.0)
        shifted = [(a / f + at, b / f + at) for a, b in ivs]
        out += [(a, b, w, k) for a, b, w in align.spread_voiced(sub_tokens(text), shifted, at, at + dur + 0.05)]
    out.sort(key=lambda w: (w[0], w[1]))       # câu móc đọc ở giây 0 nhưng thêm sau cùng: SRT và mốc tiếng động theo thời gian
    return out


QUOTES = "«»\"“”‘’'"


def sub_tokens(text: str) -> list[str]:
    """Chữ để rải phụ đề: bỏ dấu ngoặc kép (model hay viết «...» quanh lời thoại; đo thật: chữ «đi.»» lạc sang cụm sau)."""
    out = []
    for w in text.split():
        w = w.strip(QUOTES)
        if w.strip(".,;:!?…"):
            out.append(w)
        elif out:
            out[-1] += w                  # dấu câu lẻ sau ngoặc («nha.» -> nha.) dính vào chữ trước
    return out


def gloss_times(words_timed: Sequence[tuple], brief_words: Sequence[dict]) -> list[tuple[float, str, str]]:
    """Lúc mỗi từ tiếng Anh được đọc lần đầu (theo mốc phụ đề) -> thẻ nghĩa; không thấy thì không hiện thẻ."""
    out = []
    toks = [(w, [align.norm(p) for p in w["en"].split()]) for w in brief_words]
    seq = [(a, align.norm(t)) for a, _, t, *_ in words_timed]
    for w, parts in toks:
        for i in range(len(seq) - len(parts) + 1):
            if [x for _, x in seq[i:i + len(parts)]] == parts:
                out.append((seq[i][0], w["en"], w["vi"]))
                break
    return sorted(out)


async def render(images: Sequence[str], clips: Sequence[dict], texts: Sequence[str], brief: dict, out: str, tmp: str,
                 music: str | None = None, title: str = "", channel: dict | None = None, W: int = 1080, H: int = 1920,
                 fps: int = FPS, rnd: random.Random | None = None, recap: tuple[dict, str] | None = None,
                 fx: str = "full", hook: tuple[dict, str, str] | None = None, hook_scene: int | None = None,
                 subs: bool = True, hook_image: str | None = None, heads: Sequence | None = None,
                 species: Sequence[str] = (), ending: str = "recap", videos: Mapping[int, str] | None = None) -> dict:
    """clips: [{"path": wav}] theo thứ tự cảnh (độ dài tiếng nói tự đo). recap: (clip, lời) câu ôn từ đọc trong màn
    kết. fx: full (chuyển động + hạt + tiếng động) | motion (chỉ chuyển động, phụ đề bật) | off (như 1.1.0).
    hook: (clip, câu móc đọc, chữ to) -> 3 giây đầu là ảnh cảnh hook_scene (mặc định cảnh 3) zoom chặt + câu móc + chữ to,
    tiêu đề lùi ra sau. subs=False (KIDS_SUBS=0, 1.4.2): không in lời kể lên hình; thẻ từ tiếng Anh, chữ to của câu móc,
    tiêu đề, bảng từ cuối vẫn giữ, file .srt vẫn có (đăng kèm làm phụ đề rời). Trả {"length", "plan", "srt", "ass",
    "hits", "sfx"}.
    1.7.0: hook_image = ảnh cận mặt nhân vật chính vẽ riêng cho móc (không có thì ảnh cảnh hook_scene như cũ); có móc thì
    KHÔNG còn thẻ tiêu đề và không in phụ đề câu móc (chữ to đã đủ, khung đầu sạch làm ảnh bìa; .srt vẫn có câu móc).
    heads[i] / species[i]: khung đầu nhân vật của ảnh cảnh i + loài nhân vật chính cảnh đó -> cú cận mặt giữa cảnh
    (punch_plan; fx=off thì không cắt).
    ending (1.12.0, KIDS_ENDING): «recap» = màn kết đọc ôn từ + bảng «Hôm nay bé học» như cũ; «loop» = kết ngay sau câu cuối
    (LOOP_TAIL giây), bỏ qua `recap`, không bảng kết — Short tự lặp lại thay vì báo «hết rồi».
    videos (03/12): {-1: mp4 của clip móc, i: mp4 của cảnh i} — clip ảnh -> video (rmvideo/kids/motion.py) thay cho Ken Burns ở
    cảnh đó; chiếu chậm ≤ VIDEO_SLOW_MAX rồi lặp cho vừa cảnh."""
    channel = channel or {}
    ending = ending if ending in ENDINGS else "recap"
    if ending == "loop":
        recap = None
    rnd = rnd or random.Random(0)
    fx = fx if fx in ("full", "motion", "off") else "full"
    work = os.path.join(tmp, "kids_render")
    os.makedirs(work, exist_ok=True)
    durs = [await voiceplan.speech_duration(c["path"]) if c.get("path") else 0.0 for c in clips]
    recap_dur = 0.0
    if recap and recap[0].get("path"):
        recap_dur = await voiceplan.speech_duration(recap[0]["path"])
    hook_dur = 0.0
    if hook and hook[0].get("path"):
        hook_dur = await voiceplan.speech_duration(hook[0]["path"])
    else:
        hook = None
    pl = plan(durs, rnd, recap_dur, hook_dur=hook_dur, tail=LOOP_TAIL if ending == "loop" else None)
    f = pl["factor"]
    for c, d in zip(clips, durs):
        c["dur"] = d / f                     # độ dài sau khi đọc nhanh hơn (nếu phải co)
    if recap_dur:
        recap[0]["dur"] = recap_dur / f      # type: ignore[index]
    if hook:
        hook[0]["dur"] = hook_dur / f
    total = pl["length"]
    if f > 1.0 or pl["pad"] < PAD:
        logging.info("Truyện bé: lời dài, co đệm còn %.2fs và đọc nhanh hơn x%.3f để vừa %.0fs", pl["pad"], f, MAX_LEN)
    vplan = [{"start": s["voice_at"], "factor": f, "end": s["voice_at"] + d / f} for s, d in zip(pl["scenes"], durs)]
    all_clips = list(clips)
    if recap_dur:
        all_clips.append(recap[0])  # type: ignore[index]
        vplan.append({"start": pl["recap_at"], "factor": f, "end": pl["recap_at"] + recap_dur / f})
    if hook:
        all_clips.append(hook[0])
        vplan.append({"start": pl["hook"]["voice_at"], "factor": f, "end": pl["hook"]["voice_at"] + hook_dur / f})
    voice = os.path.join(work, "voice.wav")
    await voiceplan.compose_voice(all_clips, vplan, voice, total)
    words = await subtitle_words(clips, pl, texts, recap, hook)
    from rmvideo.kids import story as story_mod
    ass = os.path.join(work, "subs.ass")
    hi = story_mod.english_tokens(brief)
    burn = [w for w in words if not (hook and w[3] == len(clips))]     # câu móc: chữ to đã đủ, khung đầu không phụ đề
    subs_mod.write_ass(burn, ass, None, STYLE, None, highlight=hi, pop=fx != "off")
    srt = subs_mod.to_srt(words)
    glosses = [g for g in gloss_times(words, brief.get("words", [])) if g[0] < pl["outro_at"]]   # màn kết đã có bảng từ
    sizes = [await asyncio.to_thread(slideshow.image_size, p) for p in images]
    avail = await asyncio.to_thread(slideshow.xfade_transitions)
    hits = hits_from_words(words) if fx != "off" else []
    keys = keyword_hits(words, [t for w in brief.get("words", []) for t in str(w.get("en", "")).lower().split()],
                        hits) if fx != "off" else []
    imgs_all = list(images)
    close = bool(hook and hook_image and os.path.isfile(hook_image))
    if hook:                                            # clip móc: ảnh cận mặt vẽ riêng, không có thì ảnh cảnh có chuyện xảy ra
        hidx = min(HOOK_IMAGE if hook_scene is None else max(0, int(hook_scene)), len(images) - 1)
        pl["hook"]["scene"] = -1 if close else hidx
        first = str(hook_image) if close else images[hidx]
        imgs_all = [first] + imgs_all
        sizes = [await asyncio.to_thread(slideshow.image_size, first) if close else sizes[hidx]] + list(sizes)
        if fx != "off":
            hits = sorted(set([0.05] + hits))           # nảy + whoosh ngay giây đầu
    punches = punch_plan(pl, words, heads, species) if fx != "off" else {}
    off = 1 if hook else 0
    vids: dict[int, str] = {}
    for key, vp in (videos or {}).items():            # khoá -1 = clip móc; i = cảnh i -> chỉ số clip trong imgs_all
        j = 0 if int(key) < 0 else int(key) + off
        if (int(key) < 0 and not hook) or not (0 <= j < len(imgs_all)) or not (vp and os.path.isfile(vp)):
            continue
        vids[j] = vp
    for j in vids:
        punches.pop(j, None)                          # cảnh video: không cắt cú cận
    pl["punches"] = {str(k): v for k, v in punches.items()}
    bounds = _clip_bounds(pl)
    vfit: dict[int, float] = {}
    vloops: dict[int, int] = {}
    for j, vp in vids.items():
        vd = await ff.probe_duration(vp)
        vfit[j], vloops[j] = video_fit(vd, bounds[j][1] - bounds[j][0])
        imgs_all[j] = vp
        sizes[j] = await asyncio.to_thread(slideshow.image_size, vp)
    pl["motion_clips"] = sorted(vids)
    fc = video_graph(pl, sizes, W, H, fps, avail, sorted(set(hits + keys)), fx, punches=punches, hook_close=close,
                     shakes=hits, videos=vfit)
    pace = round((sum(len(v.get("cuts") or [v["at"]]) for v in punches.values()) + len(pl["transitions"]) + len(hits)
                  + len(keys) + len(glosses)) / max(1.0, total) * 10, 1)    # số lần hình đổi / nảy / thẻ mới mỗi 10 giây
    inputs: list[str] = []
    for j, p in enumerate(imgs_all):
        inputs += (["-stream_loop", str(vloops[j])] if j in vids else []) + ["-i", p]
    voice_idx = len(imgs_all)
    inputs += ["-i", voice]
    next_idx = voice_idx + 1
    top = "[vx]"
    if fx == "full":                                   # hạt bokeh bay (ảnh PNG loop làm input)
        sp = await asyncio.to_thread(sprites, work)
        for p in sp:
            inputs += looped(fps, total, p)
        fc += ";" + particle_graph(next_idx, len(sp), W, H, rnd)
        next_idx += len(sp)
        top = "[vp]"
    from rmvideo.kids import cards
    cd = await asyncio.to_thread(cards.make_cards, title or "", brief.get("words", []), channel, W, H, work)
    title_idx = end_idx = -1
    if not hook:                                       # 1.7.0: có câu móc thì không thẻ tiêu đề (người xem rời đi lúc thẻ hiện)
        inputs += looped(fps, total, cd["title"])
        title_idx = next_idx
        next_idx += 1
    if ending != "loop":                               # 1.12.0: kết lặp — không bảng «Hôm nay bé học»
        inputs += looped(fps, total, cd["end"])
        end_idx = next_idx
        next_idx += 1
    pills: list[tuple[int, float]] = []
    for j, (at, en, vi) in enumerate(glosses):
        pp = await asyncio.to_thread(cards.gloss_pill, en, vi, W, H, os.path.join(work, f"pill_{j}.png"))
        inputs += looped(fps, total, pp)
        pills.append((next_idx, at))
        next_idx += 1
    fc += ";" + card_graph(top, "[vc]", title_idx, end_idx, pl, W, H, pills)
    ov = overlays(pl, title, brief.get("words", []), glosses, channel, W, H, work, hook[2] if hook else "").strip(",")
    # không mờ từ đen / về đen: khung đầu là cảnh móc, khung cuối là bảng kết sáng (Reels lặp lại không lộ màn đen).
    # Không có lớp chữ nào (ov rỗng) thì không để lại dấu phẩy thừa ("[vc],subtitles": ffmpeg báo «Filter not found»).
    fc += ";[vc]" + ",".join(x for x in (ov, f"subtitles=filename={ass}:fontsdir={ff.ASSETS_DIR}" if subs else "",
                                         "format=yuv420p") if x) + "[v];"
    events: dict[str, list[float]] = {}
    if fx == "full":                                   # whoosh lúc chuyển cảnh, ting lúc dạy từ
        sf = await sfx_files(work)
        sidx = {}
        for name, p in sf.items():
            inputs += ["-i", p]
            sidx[name] = next_idx
            next_idx += 1
        events = {"whoosh": ([0.0] if hook else []) + [tr["start"] for tr in pl["transitions"]],
                  "ding": [g[0] for g in glosses]}
        sg = sfx_graph(sidx, events)
        if sg:
            fc += sg + ";"
        else:
            events = {}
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
    fc += audio_graph(voice_idx, music_idx, gain, total, sfx=bool(events), fade_out=LOOP_TAIL if ending == "loop" else 2.5)
    fc = await renderer.two_pass_loudness(fc, inputs, total)
    logging.info("Truyện bé: dựng %d cảnh, %.1fs, nhạc nền %s, hiệu ứng %s (%d cú nảy, %d nảy từ khoá, %d tiếng động, %d "
                 "cảnh cắt nhiều cú máy%s), nhịp %.1f thay đổi / 10 giây, kết %s",
                 len(imgs_all), total, f"{gain:+.0f} dB" if music_idx is not None else "không", fx, len(hits), len(keys),
                 sum(len(v) for v in events.values()), len(punches), ", móc cận mặt" if close else "", pace,
                 "lặp" if ending == "loop" else "ôn từ")
    await ff._run_ffmpeg("-y", *ff.thread_args(), *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                         *renderer.encode_args(H, fps, quality="kids"), "-t", f"{total:.3f}", out)
    return {"length": total, "plan": pl, "srt": srt, "ass": ass, "music_gain_db": gain if music_idx is not None else None,
            "hits": hits, "sfx": {k: len(v) for k, v in events.items()}, "fx": fx, "subs": subs, "punches": len(punches),
            "ending": ending, "keys": keys, "pace": pace, "motion": len(vids),
            "shots": sum(len(v.get("cuts") or [v["at"]]) + 1 for v in punches.values())}


async def cover(video: str, out_dir: str, at: float = 1.6, image: str | None = None, text: str = "") -> tuple[str, str]:
    """Ảnh bìa + ảnh thu nhỏ cho Telegram; cùng tên file mà delivery tìm. 1.7.0 (yêu cầu 30/11: «hình đại diện không nên có
    phụ đề» — YouTube tự chọn một khung giữa video, dính phụ đề «Lúc đó,»): image = ảnh sạch (ảnh cận mặt của móc / ảnh
    cảnh móc) -> vẽ chữ to `text` (chữ móc) lên bằng PIL, cùng kiểu với khung đầu video, không phụ đề. Không có ảnh thì cắt
    khung `at` của video như cũ (khung móc: từ 1.7.0 không còn phụ đề)."""
    cov, thumb = os.path.join(out_dir, "cover.jpg"), os.path.join(out_dir, "thumb.jpg")
    made = False
    if image and os.path.isfile(image):
        from rmvideo.kids import cards
        try:
            await asyncio.to_thread(cards.cover_image, image, text, cov)
            made = True
        except Exception as e:                       # PIL / font lỗi: ảnh bìa từ video như cũ, không hỏng job
            logging.warning("Truyện bé: ảnh bìa riêng lỗi (%s), cắt khung video", str(e)[:150])
    if not made:
        await ff._run_ffmpeg("-y", "-ss", f"{at:.2f}", "-i", video, "-frames:v", "1", "-q:v", "3", cov)
    await ff._run_ffmpeg("-y", "-i", cov, "-vf", "scale=360:-2", "-q:v", "5", thumb)
    return cov, thumb
