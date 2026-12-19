"""Tiếng hiệu ứng cel (1.18.0): tổng hợp hoàn toàn bằng NumPy — không tệp tải về, nên không lo bản quyền / Content ID.

Ý từ stickman-video-studio (MIT, © 2026 Duy Khánh; công thức «pop» theo hàm pop() của họ): đa số cảnh im, chỉ vài khoảnh khắc đáng nhấn có tiếng, tiếng nằm dưới lời và nhỏ đi khi
đang có lời. Gemini chọn tiếng cho ≤ story.SFX_MAX cảnh (trường «sfx» của cảnh); tiếng vang đúng nhịp (beat) ĐẦU của cảnh
— cùng mốc build_shots dùng để đổi tư thế / nét mặt, nên tiếng khớp hình tới khung. Lia nhanh (whip) tự có «whoosh».

events(story, shots, fps) -> [(giây, tên, cảnh)]; mix(track.wav, events) trộn vào đường giọng trước khi chuẩn −14 LUFS
(job._mux): mức tiếng = SFX_REL × RMS giọng (−6 dB, kế hoạch mục âm thanh), ×DUCK nếu lúc đó đang có lời."""
from __future__ import annotations

import functools
from collections.abc import Callable, Sequence

import numpy as np

from rmvideo.cel import FPS, story
from rmvideo.cel.shot import Shot

SR = 24000                 # = tts.SR (Kokoro)
SFX_REL = 0.5              # −6 dB dưới giọng (RMS)
DUCK = 0.7                 # đang có lời: nhỏ thêm ~3 dB
WHOOSH_LEAD = 0.14         # whoosh 0,45 s, đỉnh rơi giữa 5 khung lia nhanh
HOP = 0.02                 # cửa sổ đo độ to giọng
TALK = 0.25                # đang có lời khi RMS cửa sổ ≥ chừng này × RMS giọng


def _t(dur: float, sr: int) -> np.ndarray:
    return np.arange(int(dur * sr), dtype=np.float32) / sr


def _noise(n: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).standard_normal(n).astype(np.float32)


def _smooth(x: np.ndarray, k: int) -> np.ndarray:
    """Lọc thông thấp đơn giản (trung bình trượt k mẫu)."""
    return np.convolve(x, np.ones(k, dtype=np.float32) / k, mode="same").astype(np.float32) if k > 1 else x


def _phase(f: np.ndarray, sr: int) -> np.ndarray:
    return 2 * np.pi * np.cumsum(f) / sr


def _sweep(f: np.ndarray, sr: int) -> np.ndarray:
    return np.sin(_phase(f, sr))


def _bell(t: np.ndarray, f0: float, decay: float, partials: Sequence[tuple[float, float]]) -> np.ndarray:
    return sum((a * np.sin(2 * np.pi * f0 * r * t) * np.exp(-t * r ** 0.5 / decay) for r, a in partials),
               np.zeros_like(t))


def pop(sr: int) -> np.ndarray:
    """«Bóp» tròn: sin trượt 640 -> 300 Hz kèm bồi âm, tắt nhanh — nhịp hài nhỏ."""
    t = _t(0.14, sr)
    ph = _phase(300 + 340 * np.exp(-t / 0.022), sr)
    return (np.sin(ph) + 0.18 * np.sin(2 * ph)) * (1 - np.exp(-t / 0.0025)) * np.exp(-t / 0.035)


def ding(sr: int) -> np.ndarray:
    """Chuông nhỏ (E6, bồi âm kiểu chuông) — vỡ lẽ, tìm thấy điều khoản / biên lai."""
    t = _t(1.0, sr)
    return _bell(t, 1318.5, 0.45, ((1.0, 1.0), (2.76, 0.35), (5.4, 0.12))) * (1 - np.exp(-t / 0.002))


def stamp(sr: int) -> np.ndarray:
    """Đóng dấu: thân 250 -> 110 Hz (bồi âm để loa điện thoại nghe) + tiếng «cạch» gỗ — giấy tờ hạ xuống."""
    t = _t(0.3, sr)
    f = 110 + 140 * np.exp(-t / 0.025)
    body = (_sweep(f, sr) + 0.5 * _sweep(2 * f, sr)) * np.exp(-t / 0.05)
    n = _noise(len(t), 3)
    click = (_smooth(n, 3) - _smooth(n, 12)) * np.exp(-t / 0.008)
    return body + 0.9 * click / max(1e-9, float(np.abs(click).max()))


def thud(sr: int) -> np.ndarray:
    """Tiếng «thịch» trầm (130 -> 70 Hz, bồi âm tới 4× để loa điện thoại vẫn nghe) — tin xấu, mặt kẻ xấu chùng xuống."""
    t = _t(0.7, sr)
    ph = _phase(70 + 60 * np.exp(-t / 0.08), sr)
    body = (np.sin(ph) + 0.9 * np.sin(2 * ph) + 0.6 * np.sin(3 * ph) + 0.35 * np.sin(4 * ph)) * np.exp(-t / 0.16)
    n = _noise(len(t), 5)
    knock = (_smooth(n, 8) - _smooth(n, 40)) * np.exp(-t / 0.03)
    return (body + 1.2 * knock / max(1e-9, float(np.abs(knock).max()))) * (1 - np.exp(-t / 0.003))


def paper(sr: int) -> np.ndarray:
    """Giấy sột soạt: 4 đợt nhiễu cao tần — tờ giấy luồn, vẫy, lật."""
    t = _t(0.42, sr)
    n = _noise(len(t), 7)
    hi = n - _smooth(n, 6)
    env = np.zeros_like(t)
    for k, at in enumerate((0.0, 0.09, 0.2, 0.3)):
        d = np.clip(t - at, 0, None)
        env += np.where(t >= at, (1 - np.exp(-d / 0.005)) * np.exp(-d / (0.035 + 0.01 * k)), 0.0)
    return hi * env


def cash(sr: int) -> np.ndarray:
    """«Ka-ching»: tiếng cạch kim loại rồi chuông sáng — tiền đổi tay."""
    t = _t(0.8, sr)
    n = _noise(len(t), 11)
    click = (n - _smooth(n, 4)) * np.exp(-t / 0.004)
    d = np.clip(t - 0.06, 0, None)
    bell = np.where(t >= 0.06, _bell(d, 2093.0, 0.3, ((1.0, 1.0), (1.5, 0.6), (2.0, 0.35))) * (1 - np.exp(-d / 0.002)), 0.0)
    return 0.7 * click / max(1e-9, float(np.abs(click).max())) + bell / max(1e-9, float(np.abs(bell).max()))


def whoosh(sr: int) -> np.ndarray:
    """«Vút» khi lia nhanh: nhiễu trượt từ trầm lên sáng rồi tắt, đỉnh giữa."""
    t = _t(0.45, sr)
    n = _noise(len(t), 13)
    lo = _smooth(n, 40)
    mid = _smooth(n, 6) - lo
    s = np.sin(np.pi * t / t[-1])
    return (lo * (1 - s) * 2.5 + mid * s) * s ** 2


LIB: dict[str, Callable[[int], np.ndarray]] = {"ding": ding, "stamp": stamp, "thud": thud, "pop": pop, "paper": paper,
                                               "cash": cash, "whoosh": whoosh}
TRIM = {"ding": 0.6, "stamp": 1.0, "thud": 1.3, "pop": 0.8, "paper": 0.7, "cash": 0.6, "whoosh": 0.7}   # độ to cảm nhận


def _rms(x: np.ndarray) -> float:
    """RMS phần có tiếng (mẫu ≥ 10 % đỉnh) — tiếng ngắn không bị khoảng tắt kéo thấp."""
    a = np.abs(x)
    on = x[a >= 0.1 * float(a.max())] if a.size and a.max() > 0 else x
    return float(np.sqrt(np.mean(on.astype(np.float64) ** 2))) if on.size else 0.0


@functools.lru_cache(maxsize=32)
def clip(name: str, sr: int = SR) -> np.ndarray:
    """Tiếng `name` ở sr, RMS phần có tiếng = TRIM[name] (mix() nhân thêm theo độ to giọng)."""
    x = np.asarray(LIB[name](sr), dtype=np.float32)
    x = x / max(1e-9, _rms(x)) * TRIM[name]
    x.setflags(write=False)
    return x


def events(st: dict, shots: Sequence[Shot], fps: int = FPS) -> list[tuple[float, str, int]]:
    """[(giây toàn cục, tên tiếng, chỉ số cảnh)] đã sắp: tiếng cảnh ở nhịp đầu (cùng phép làm tròn với build_shots),
    whoosh trước mỗi lia nhanh."""
    t0s = story.starts(shots, fps)
    out: list[tuple[float, str, int]] = []
    for i, (sh, s) in enumerate(zip(st["shots"], shots)):
        name = str(sh.get("sfx") or "none")
        if name in LIB and name != "whoosh":
            ats = sorted(float(b["at"]) for b in sh.get("beats") or [])
            at = round(ats[0] * s.dur, 2) if ats else 0.08
            out.append((round(t0s[i] + at, 3), name, i))
        if s.transition_out == "whip":
            out.append((round(t0s[i] + s.dur - WHOOSH_LEAD, 3), "whoosh", i))
    return sorted(out)


def envelope(a: np.ndarray, sr: int, hop: float = HOP) -> np.ndarray:
    k = max(1, int(hop * sr))
    n = len(a) // k
    if n == 0:
        return np.zeros(1, dtype=np.float32)
    return np.sqrt(np.mean(a[: n * k].reshape(n, k).astype(np.float64) ** 2, axis=1)).astype(np.float32)


def mix(path: str, evs: Sequence[tuple[float, str, int]], rel: float = SFX_REL, duck: float = DUCK) -> list[dict]:
    """Trộn tiếng vào đường giọng WAV `path` (ghi đè). Trả [{"t", "sfx", "shot", "duck"}] cho report.json."""
    from rmvideo.cel import tts
    a, sr = tts.read_wav(path)
    env = envelope(a, sr)
    on = env[env > 0.005]
    voice = float(np.sqrt(np.mean(on.astype(np.float64) ** 2))) if on.size >= 10 else 0.1   # engine «silent»: mức giả
    out: list[dict] = []
    for t, name, idx in evs:
        i0 = int(round(t * sr))
        if not 0 <= i0 < len(a):
            continue
        talking = bool(env[min(len(env) - 1, int(t / HOP))] >= TALK * voice)
        c = clip(name, sr) * (rel * voice * (duck if talking else 1.0))
        n = min(len(c), len(a) - i0)
        a[i0:i0 + n] += c[:n]
        out.append({"t": round(t, 3), "sfx": name, "shot": idx + 1, "duck": talking})
    peak = float(np.abs(a).max()) if a.size else 0.0
    if peak > 0.99:                                         # loudnorm phía sau đưa độ to về −14 LUFS
        a *= 0.99 / peak
    tts.write_wav(path, a, sr)
    return out
