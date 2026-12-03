"""Giọng kể tiếng Anh cho kênh cel: Kokoro-82M chạy CPU (C3). Mỗi câu lời kể -> một WAV 24 kHz mono 16-bit + thời lượng;
thời lượng này quyết định độ dài cảnh (story.build_shots). Engine «silent» (im lặng dài theo số từ) để test / dựng thử không
cần model. Kokoro nạp lười (torch + model ~330 MB tải từ HF hub lần đầu trên Kaggle); Botkeep không bao giờ nạp."""
from __future__ import annotations

import logging
import os
import re
import wave
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

SR = 24000
VOICES = ("am_michael", "af_heart", "am_adam", "af_bella", "bm_george", "af_sarah", "am_fenrir", "bf_emma")
WORDS_PER_SEC = 2.75
Log = Callable[[str], None]

_PIPE: Any = None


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


def normalize(text: str) -> str:
    """Chữ cho máy đọc: dấu gạch dài -> phẩy, «a.m.» -> «AM», bỏ ngoặc kép lạ."""
    t = text.replace("—", ", ").replace("–", ", ").replace("“", '"').replace("”", '"').replace("’", "'")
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
    for _gs, _ps, audio in pipe(normalize(text), voice=voice, speed=speed, split_pattern=r"\n+"):
        parts.append(np.asarray(audio.detach().cpu().numpy() if hasattr(audio, "detach") else audio, dtype=np.float32))
    if not parts:
        return np.zeros(int(0.4 * SR), dtype=np.float32)
    return trim_silence(np.concatenate(parts))


def synth_silent(text: str) -> np.ndarray:
    n = len(re.findall(r"[A-Za-z0-9$']+", text))
    return np.zeros(int(max(1.0, n / WORDS_PER_SEC) * SR), dtype=np.float32)


def synth_lines(lines: Sequence[str], voice: str, out_dir: str, engine: str = "kokoro", speed: float = 1.0,
                log: Log | None = None) -> list[tuple[str, float]]:
    """Từng câu -> (đường dẫn WAV, giây). engine: kokoro | silent."""
    log = log or (lambda s: logging.info("TTS cel: %s", s))
    os.makedirs(out_dir, exist_ok=True)
    if voice not in VOICES:
        log(f"giọng «{voice}» lạ, dùng am_michael")
        voice = "am_michael"
    out: list[tuple[str, float]] = []
    for i, line in enumerate(lines):
        path = os.path.join(out_dir, f"line_{i + 1:02d}.wav")
        audio = synth_silent(line) if engine == "silent" else synth_kokoro(line, voice, speed)
        dur = write_wav(path, audio)
        out.append((path, round(dur, 3)))
        if engine != "silent" and (i == 0 or (i + 1) % 5 == 0):
            log(f"câu {i + 1}/{len(lines)}: {dur:.2f}s")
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
