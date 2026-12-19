"""Hình cơ bản trả về list điểm (đi vào `Canvas.shape` / `ink_stroke`). Toạ độ px ở 1×, y hướng xuống."""
from __future__ import annotations

import math
from collections.abc import Sequence

Pt = tuple[float, float]


def ellipse(cx: float, cy: float, rx: float, ry: float, n: int = 48, start: float = 0.0, end: float = math.tau) -> list[Pt]:
    return [(cx + rx * math.cos(start + (end - start) * i / n), cy + ry * math.sin(start + (end - start) * i / n))
            for i in range(n + (1 if end - start < math.tau - 1e-9 else 0))]


def superellipse(cx: float, cy: float, rx: float, ry: float, p: float = 2.6, n: int = 64) -> list[Pt]:
    out = []
    for i in range(n):
        t = math.tau * i / n
        c, s = math.cos(t), math.sin(t)
        out.append((cx + rx * math.copysign(abs(c) ** (2 / p), c), cy + ry * math.copysign(abs(s) ** (2 / p), s)))
    return out


def capsule(cx: float, cy: float, w: float, h: float, n: int = 14) -> list[Pt]:
    """Viên thuốc đứng: rộng w, cao h (kể cả hai đầu tròn)."""
    r = w / 2
    top, bot = cy - h / 2 + r, cy + h / 2 - r
    pts = [(cx + r * math.cos(math.pi + math.pi * i / n), top + r * math.sin(math.pi + math.pi * i / n)) for i in range(n + 1)]
    pts += [(cx + r * math.cos(math.pi * i / n), bot + r * math.sin(math.pi * i / n)) for i in range(n + 1)]
    return pts


def rounded_rect(x0: float, y0: float, x1: float, y1: float, r: float, n: int = 6) -> list[Pt]:
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    pts: list[Pt] = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -math.pi / 2), (x1 - r, y1 - r, 0.0), (x0 + r, y1 - r, math.pi / 2),
                       (x0 + r, y0 + r, math.pi)):
        pts += [(cx + r * math.cos(a0 + math.pi / 2 * i / n), cy + r * math.sin(a0 + math.pi / 2 * i / n)) for i in range(n + 1)]
    return pts


def bezier(p0: Pt, p1: Pt, p2: Pt, p3: Pt, n: int = 24) -> list[Pt]:
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def arc(cx: float, cy: float, rx: float, ry: float, a0: float, a1: float, n: int = 16) -> list[Pt]:
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def translate(poly: Sequence[Pt], dx: float, dy: float) -> list[Pt]:
    return [(x + dx, y + dy) for x, y in poly]


def scale(poly: Sequence[Pt], sx: float, sy: float, cx: float = 0.0, cy: float = 0.0) -> list[Pt]:
    return [(cx + (x - cx) * sx, cy + (y - cy) * sy) for x, y in poly]


def rotate(poly: Sequence[Pt], deg: float, cx: float, cy: float) -> list[Pt]:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in poly]


def mirror(poly: Sequence[Pt], cx: float) -> list[Pt]:
    return [(2 * cx - x, y) for x, y in poly]


def wave(x0: float, x1: float, y: float, amp: float, bumps: int, n_per: int = 8, phase: float = 0.0) -> list[Pt]:
    """Đường lượn sóng (mép tóc, ren)."""
    n = bumps * n_per
    return [(x0 + (x1 - x0) * i / n, y + amp * math.sin(math.pi * bumps * i / n + phase)) for i in range(n + 1)]
