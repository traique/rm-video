"""Diễn hoạt (prompt 6): easing lò xo vượt quá 8–12%, chớp mắt ngẫu nhiên 2–4 giây (seed), đổi biểu cảm, thở. Mọi hàm
là hàm của THỜI GIAN (giây) nên khung nào cũng tính đúng, chạy song song theo cảnh không lệch."""
from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping, Sequence

Pose = dict[str, float]

_ZETA = 0.59                     # vượt quá ≈ e^(-ζπ/√(1-ζ²)) ≈ 10%
_WN = 7.0
_WD = _WN * math.sqrt(1 - _ZETA * _ZETA)


def spring(t: float) -> float:
    """0 -> 1 trong ~1 đơn vị thời gian, vượt quá ~10% ở t≈0.56 rồi ổn định."""
    if t <= 0:
        return 0.0
    if t >= 1.4:
        return 1.0
    return 1.0 - math.exp(-_ZETA * _WN * t) * (math.cos(_WD * t) + (_ZETA / math.sqrt(1 - _ZETA * _ZETA)) * math.sin(_WD * t))


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_pose(a: Mapping[str, float], b: Mapping[str, float], t: float) -> Pose:
    keys = set(a) | set(b)
    return {k: lerp(a.get(k, 0.0), b.get(k, 0.0), t) for k in keys}


def pose_at(keys: Sequence[tuple[float, Mapping[str, float]]], t: float, dur: float = 0.6) -> Pose:
    """Tư thế tại t từ danh sách (thời điểm, tư thế): chuyển bằng lò xo trong `dur` giây (≤ 1 giây)."""
    cur = dict(keys[0][1])
    for i in range(1, len(keys)):
        t0, p = keys[i]
        if t < t0:
            break
        cur = lerp_pose(cur, p, spring((t - t0) / dur))
    return cur


def value_at(keys: Sequence[tuple[float, float]], t: float, dur: float = 0.6,
             ease: Callable[[float], float] = spring) -> float:
    v = keys[0][1]
    for i in range(1, len(keys)):
        t0, x = keys[i]
        if t < t0:
            break
        v = lerp(v, x, ease((t - t0) / dur))
    return v


class Blinker:
    """Chớp mắt ngẫu nhiên mỗi 2–4 giây, mỗi lần 5 khung (2 khung nhắm). Seed theo nhân vật + cảnh."""

    def __init__(self, seed: int, length: float, fps: int, first: float | None = None):
        rnd = random.Random(seed)
        self.closed: list[tuple[float, float]] = []
        t = rnd.uniform(0.6, 1.8) if first is None else first
        while t < length:
            self.closed.append((t + 1.5 / fps, t + 3.5 / fps))
            t += rnd.uniform(2.0, 4.0)

    def is_closed(self, t: float) -> bool:
        return any(a <= t < b for a, b in self.closed)


def face_at(keys: Sequence[tuple[float, str]], t: float, blinker: Blinker | None = None) -> str:
    """Biểu cảm tại t (đổi tức thì theo mốc), chớp mắt chèn đè nếu đang nhắm."""
    if blinker is not None and blinker.is_closed(t):
        return "blink"
    face = keys[0][1]
    for t0, f in keys[1:]:
        if t >= t0:
            face = f
    return face


def breathe(t: float, amp: float = 3.0, period: float = 3.2) -> tuple[float, float]:
    """Thở: thân nhấp nhẹ (dx, dy) px."""
    return (0.0, -amp * 0.5 * (1 + math.sin(math.tau * t / period)))


def bob(t: float, amp: float = 1.5, period: float = 1.1) -> float:
    """Đầu gật nhẹ (deg) khi nói."""
    return amp * math.sin(math.tau * t / period)
