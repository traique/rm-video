"""Giọng kể tiếng Anh cho kênh cel. Mỗi câu lời kể -> một WAV 24 kHz mono 16-bit + thời lượng; thời lượng này quyết định
độ dài cảnh (story.build_shots). Engine:

- «chatterbox» (1.19.0, mặc định): Chatterbox Turbo (Resemble AI, MIT, 350M) chạy CPU ~3 giây máy / giây tiếng (đo trên 4
  nhân, Python 3.13, torch 2.15). Đọc có nhấn nhá theo dấu câu và đọc THẺ biểu cảm thành tiếng thật ([sigh], [chuckle],
  [laugh], [clear throat]… — vtags.py). Giọng người kể: bắt chước một đoạn mẫu ~14 giây do Kokoro đọc bằng giọng của người
  kể (am_michael cho Dale, af_heart cho Maya) -> giữ đúng chất giọng nhân vật. Mỗi câu đọc xong được máy nghe
  (faster-whisper base.en) chép lại và so với lời: lệch (nuốt chữ, lặp, lảm nhảm — model lấy mẫu ngẫu nhiên) thì đọc lại
  tới 3 lần, lấy lần khớp nhất. Không nạp được Chatterbox thì cả truyện đọc Kokoro (bỏ thẻ), ghi chú vào job.
- «kokoro»: Kokoro-82M (C3) như trước 1.19.0, bỏ thẻ.
- «silent»: im lặng dài theo số từ, để test / dựng thử không cần model.

Model nạp lười trên Kaggle; Botkeep không bao giờ nạp."""
from __future__ import annotations

import difflib
import functools
import logging
import os
import re
import wave
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from rmvideo.cel import vtags

SR = 24000
ENGINES = ("chatterbox", "kokoro", "silent")
CBX_REPO = "ResembleAI/chatterbox-turbo"
# chỉ các tệp bản Turbo dùng (from_pretrained tải cả s3gen.safetensors 1 GB của bản thường): ~3 GB
CBX_FILES = ["t3_turbo_v1.safetensors", "s3gen_meanflow.safetensors", "ve.safetensors", "conds.pt", "*.json", "*.txt"]
ASR_MODEL = "base.en"
TRIES = 3                             # mỗi câu đọc tối đa chừng này lần khi máy nghe thấy lệch
MATCH_OK = 0.75                       # độ khớp chữ (difflib) từ đây là đạt
MATCH_MIN = 0.5                       # lần tốt nhất vẫn dưới mức này: câu đó đọc Kokoro
# Đoạn mẫu cho Chatterbox bắt chước giọng (Kokoro đọc, ≥ 5 giây; model lấy tối đa 10–15 giây đầu): giọng kể chuyện với bạn.
REF_TEXT = ("Okay, so here's what happened. I keep every receipt, every letter, every email. My buddy Sam says that's "
            "weird. Honestly? It saved me four hundred dollars last spring, and I'm still a little proud of it.")
VOICES = ("am_michael", "af_heart", "am_adam", "af_bella", "bm_george", "af_sarah", "am_fenrir", "bf_emma")
WORDS_PER_SEC = 2.75
Log = Callable[[str], None]

_PIPE: Any = None
_CBX: Any = None
_ASR: Any = None
_REFS: dict[str, Any] = {}


def write_wav(path: str, audio: np.ndarray, sr: int = SR) -> float:
    """float [-1, 1] mono -> WAV 16-bit; trả thời lượng giây."""
    a = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((a * 32767).astype("<i2").tobytes())
    return len(a) / sr


def read_wav(path: str) -> tuple[np.ndarray, int]:
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        raw = w.readframes(n)
        ch = w.getnchannels()
    a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32767.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a, sr


def normalize(text: str, ampm: bool = True) -> str:
    """Chữ cho máy đọc: dấu gạch dài -> phẩy, «a.m.» -> «AM» (Kokoro), bỏ ngoặc kép lạ."""
    t = text.replace("—", ", ").replace("–", ", ").replace("“", '"').replace("”", '"').replace("’", "'")
    if ampm:
        t = re.sub(r"\b([ap])\.m\.", lambda m: m.group(1).upper() + "M", t)
    return re.sub(r"\s+", " ", t).strip()


def trim_silence(a: np.ndarray, sr: int = SR, thresh: float = 0.01, keep: float = 0.06) -> np.ndarray:
    """Cắt im lặng đầu / cuối (giữ `keep` giây) để nhịp cảnh bám sát lời."""
    idx = np.nonzero(np.abs(a) > thresh)[0]
    if idx.size == 0:
        return a
    k = int(keep * sr)
    return a[max(0, idx[0] - k): min(len(a), idx[-1] + k)]


def _kokoro() -> Any:
    global _PIPE
    if _PIPE is None:
        from kokoro import KPipeline
        _PIPE = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    return _PIPE


def synth_kokoro(text: str, voice: str, speed: float = 1.0) -> np.ndarray:
    pipe = _kokoro()
    parts = []
    for _gs, _ps, audio in pipe(normalize(vtags.spoken(text)), voice=voice, speed=speed, split_pattern=r"\n+"):
        parts.append(np.asarray(audio.detach().cpu().numpy() if hasattr(audio, "detach") else audio, dtype=np.float32))
    if not parts:
        return np.zeros(int(0.4 * SR), dtype=np.float32)
    return trim_silence(np.concatenate(parts))


def synth_silent(text: str) -> np.ndarray:
    n = len(re.findall(r"[A-Za-z0-9$']+", text))
    return np.zeros(int(max(1.0, n / WORDS_PER_SEC) * SR), dtype=np.float32)


def _chatterbox() -> Any:
    global _CBX
    if _CBX is None:
        import torch
        from chatterbox.tts_turbo import ChatterboxTurboTTS
        from huggingface_hub import snapshot_download
        path = snapshot_download(repo_id=CBX_REPO, allow_patterns=CBX_FILES)
        m = ChatterboxTurboTTS.from_local(path, "cuda" if torch.cuda.is_available() else "cpu")
        # librosa / numpy mới: chuẩn độ to của mẫu trả float64 -> phổ mel float32 @ float64 lỗi «expected scalar type Double»
        nl = m.norm_loudness
        m.norm_loudness = lambda wav, sr, target_lufs=-27: np.asarray(nl(wav, sr, target_lufs), dtype=np.float32)
        _CBX = m
    return _CBX


def reference(voice: str, out_dir: str) -> str:
    """Đoạn mẫu giọng người kể cho Chatterbox bắt chước: Kokoro đọc REF_TEXT bằng `voice` (tạo một lần mỗi giọng)."""
    path = os.path.join(out_dir, f"ref_{voice}.wav")
    if not os.path.exists(path):
        pipe = _kokoro()
        parts = [np.asarray(a.detach().cpu().numpy() if hasattr(a, "detach") else a, dtype=np.float32)
                 for _g, _p, a in pipe(REF_TEXT, voice=voice, split_pattern=r"\n+")]
        write_wav(path, np.concatenate(parts))
    return path


def _asr() -> Any:
    """Máy nghe kiểm câu (faster-whisper); không cài / không nạp được thì False (chỉ kiểm thời lượng)."""
    global _ASR
    if _ASR is None:
        try:
            from faster_whisper import WhisperModel
            _ASR = WhisperModel(ASR_MODEL, device="cpu", compute_type="int8")
        except Exception as e:                               # noqa: BLE001 — thiếu gói / không tải được model
            logging.info("TTS cel: không có máy nghe kiểm câu (%s)", str(e)[:120])
            _ASR = False
    return _ASR


def heard(audio: np.ndarray, sr: int = SR) -> str | None:
    """Máy nghe chép lại một câu; None nếu không có máy nghe."""
    asr = _asr()
    if not asr:
        return None
    n = int(len(audio) * 16000 / sr)
    a16 = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
    segs, _ = asr.transcribe(a16, language="en", beam_size=1, vad_filter=False, condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segs)


_NUMW = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
            "seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million "
            "dollar dollars cents percent point am pm a.m p.m".split())


def _match_words(s: str) -> list[str]:
    """Chữ để so lời với bản máy nghe: bỏ thẻ, số (chữ số lẫn số viết bằng chữ — máy nghe viết «$400» khi lời là «four
    hundred dollars» và ngược lại), dấu câu."""
    out = []
    for w in re.findall(r"[A-Za-z0-9$'.]+", vtags.spoken(s).lower()):
        w = w.strip(".'")
        if not w or re.search(r"\d|\$", w) or w in _NUMW:
            continue
        out.append(w)
    return out


def match(text: str, got: str) -> float:
    """Độ khớp 0..1 giữa lời và bản máy nghe (thiếu chữ, thừa chữ, lặp đều trừ điểm)."""
    a, b = _match_words(text), _match_words(got)
    if not a:
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def dur_ok(text: str, secs: float) -> bool:
    """Thời lượng hợp lý cho số chữ (bắt câu bị cắt cụt / kéo dài lảm nhảm khi không có máy nghe)."""
    n = len(re.findall(r"[A-Za-z0-9$']+", vtags.spoken(text)))
    exp = max(0.8, n / WORDS_PER_SEC)
    talk = secs - vtags.TAG_SECS * len(vtags.found(text))
    return 0.45 * exp <= talk <= 1.9 * exp + 0.8


def synth_chatterbox(text: str, ref: str, seed: int = 0) -> np.ndarray:
    import torch
    m = _chatterbox()
    if _REFS.get("cur") != ref:
        m.prepare_conditionals(ref)
        _REFS["cur"] = ref
    torch.manual_seed(seed)
    wav = m.generate(normalize(text, ampm=False))
    a = np.asarray(wav.squeeze(0).detach().cpu().numpy(), dtype=np.float32)
    if m.sr != SR:
        n = int(len(a) * SR / m.sr)
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
    return trim_silence(a, thresh=0.005)


def _stretch(a: np.ndarray, speed: float) -> np.ndarray:
    """CEL_SPEED cho Chatterbox (model không có tham số tốc độ): co giãn thời gian giữ cao độ."""
    if abs(speed - 1.0) < 0.01:
        return a
    try:
        import librosa
        return np.asarray(librosa.effects.time_stretch(a, rate=speed), dtype=np.float32)
    except Exception:                                        # noqa: BLE001
        return a


def release() -> None:
    """Bỏ model giọng + máy nghe khỏi bộ nhớ (~3 GB) trước khi tách tiến trình dựng hình (fork chép cả không gian nhớ)."""
    global _CBX, _ASR, _PIPE
    _CBX = _ASR = _PIPE = None
    _REFS.clear()
    import gc
    gc.collect()


def _take(text: str, ref: str, base: int, k: int) -> np.ndarray:
    return synth_chatterbox(text, ref, seed=base + k)


def best_take(text: str, takes: Callable[[int], np.ndarray], tries: int = TRIES) -> tuple[np.ndarray, float, int]:
    """Đọc tới `tries` lần, trả (âm thanh, độ khớp, số lần đã đọc): lần đầu đạt (khớp ≥ MATCH_OK và thời lượng hợp lý)
    thì dừng; không thì lần khớp nhất. Không có máy nghe: độ khớp 1,0 nếu thời lượng hợp lý, 0,6 nếu không."""
    best: tuple[np.ndarray, float] | None = None
    k = 0
    for k in range(1, tries + 1):
        a = takes(k)
        got = heard(a)
        ok_len = dur_ok(text, len(a) / SR)
        score = (match(text, got) if got is not None else 1.0) * (1.0 if ok_len else 0.6)
        if best is None or score > best[1]:
            best = (a, score)
        if score >= MATCH_OK:
            break
    assert best is not None
    return best[0], best[1], k


def synth_lines(lines: Sequence[str], voice: str, out_dir: str, engine: str = "kokoro", speed: float = 1.0,
                log: Log | None = None, stats: dict | None = None) -> list[tuple[str, float]]:
    """Từng câu -> (đường dẫn WAV, giây). engine: chatterbox | kokoro | silent. stats (nếu đưa): điền engine thật đã dùng,
    số lần đọc lại, câu phải đọc Kokoro, độ khớp từng câu, lý do lùi về Kokoro."""
    log = log or (lambda s: logging.info("TTS cel: %s", s))
    st = stats if stats is not None else {}
    os.makedirs(out_dir, exist_ok=True)
    if voice not in VOICES:
        log(f"giọng «{voice}» lạ, dùng am_michael")
        voice = "am_michael"
    ref = ""
    if engine == "chatterbox":
        try:
            ref = reference(voice, out_dir)
            _chatterbox()
        except Exception as e:                               # noqa: BLE001 — thiếu gói / tải model hỏng: vẫn ra video
            st["fallback"] = f"Chatterbox không nạp được ({type(e).__name__}: {str(e)[:160]}), đọc Kokoro"
            log(st["fallback"])
            engine = "kokoro"
    st.update({"engine": engine, "retries": 0, "kokoro_lines": [], "match": []})
    if engine == "chatterbox":
        log("máy nghe kiểm câu: " + ("faster-whisper " + ASR_MODEL if _asr() else "không có (chỉ kiểm thời lượng)"))
    out: list[tuple[str, float]] = []
    for i, line in enumerate(lines):
        path = os.path.join(out_dir, f"line_{i + 1:02d}.wav")
        if engine == "silent":
            audio = synth_silent(vtags.spoken(line))
        elif engine == "kokoro":
            audio = synth_kokoro(line, voice, speed)
        else:
            audio, score, n = best_take(line, functools.partial(_take, line, ref, (i + 1) * 1000))
            st["retries"] += n - 1
            st["match"].append(round(score, 2))
            if score < MATCH_MIN:                            # 3 lần vẫn lệch nặng: câu này đọc Kokoro (cùng chất giọng mẫu)
                log(f"câu {i + 1}: Chatterbox đọc lệch (khớp {score:.2f} sau {n} lần), đọc Kokoro")
                st["kokoro_lines"].append(i + 1)
                audio = synth_kokoro(line, voice, speed)
            else:
                audio = _stretch(audio, speed)
        dur = write_wav(path, audio)
        out.append((path, round(dur, 3)))
        if engine != "silent" and (i == 0 or (i + 1) % 5 == 0):
            log(f"câu {i + 1}/{len(lines)}: {dur:.2f}s" + (f", đọc lại {st['retries']} lần tới giờ" if st["retries"] else ""))
    return out


def assemble(clips: Sequence[tuple[str, float]], starts: Sequence[float], total: float, path: str, sr: int = SR) -> str:
    """Ghép các câu vào một đường tiếng dài `total` giây, câu i bắt đầu ở starts[i] (mốc toàn cục của cảnh)."""
    track = np.zeros(int(total * sr) + sr, dtype=np.float32)
    for (p, _), t0 in zip(clips, starts):
        a, s = read_wav(p)
        if s != sr:
            idx = (np.arange(int(len(a) * sr / s)) * s / sr).astype(np.int64)
            a = a[np.clip(idx, 0, len(a) - 1)]
        i0 = int(t0 * sr)
        n = min(len(a), len(track) - i0)
        if n > 0:
            track[i0:i0 + n] += a[:n]
    write_wav(path, track[: int(total * sr)], sr)
    return path
