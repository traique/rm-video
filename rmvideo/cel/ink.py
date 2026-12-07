"""Nét mực vẽ tay giả lập (prompt 9.2): Catmull-Rom làm mượt → độ dày theo đường cong áp lực (dày giữa, nhọn hai đầu) →
run nhẹ bằng nhiễu có seed → polygon tô đặc. Seed cố định theo (nhân vật, bộ phận) nên nét giống hệt giữa các khung
(không nhấp nháy). Mọi hình đều đi qua `Canvas`: vẽ ở SS× rồi `reduce` về 1× (khử răng cưa), không dùng stroke của SVG."""
from __future__ import annotations

import math
import random
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:          # Pillow chỉ nạp lúc dựng hình (Kaggle): Botkeep không cài mà vẫn import story / cel_auto
    from PIL import Image

from rmvideo.cel import INK, INK_W, SS

Pt = tuple[float, float]


def densify(points: Sequence[Pt], closed: bool, gap: float) -> list[Pt]:
    """Chèn điểm thẳng hàng để hai điểm kề nhau cách ≤ gap px: Catmull-Rom sau đó không bung ra ở góc nhọn / hình ít
    điểm (hình chữ nhật 4 điểm mà nội suy thẳng sẽ thành oval)."""
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 2:
        return pts
    seq = pts + [pts[0]] if closed else pts
    out: list[Pt] = []
    for a, b in zip(seq, seq[1:]):
        k = max(1, int(math.dist(a, b) / gap))
        out += [(a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k) for j in range(k)]
    if not closed:
        out.append(pts[-1])
    return out


def catmull_rom(points: Sequence[Pt], closed: bool = False, step: float = 2.0) -> list[Pt]:
    """Nội suy Catmull-Rom qua các điểm điều khiển (đã chèn điểm thẳng cách ≤ 6 px), ~`step` px một điểm."""
    pts = densify(points, closed, 6.0)
    if len(pts) < 2:
        return pts
    if closed:
        pts = pts + [pts[0]]
    n = len(pts)
    uniq = n - 1 if closed else n

    def P(i: int) -> Pt:
        return pts[i % uniq] if closed else pts[max(0, min(n - 1, i))]

    out: list[Pt] = []
    for i in range(n - 1):
        p0, p1, p2, p3 = P(i - 1), P(i), P(i + 1), P(i + 2)
        k = max(1, int(math.dist(p1, p2) / step))
        for j in range(k):
            t = j / k
            t2, t3 = t * t, t * t * t
            x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    if not closed:
        out.append(pts[-1])
    return out


def _smooth_noise(n: int, rnd: random.Random) -> list[float]:
    """Nhiễu mượt (random walk lọc thấp), biên độ ~1."""
    v = a = 0.0
    out = []
    for _ in range(n):
        a = a * 0.86 + rnd.uniform(-1.0, 1.0) * 0.22
        v = v * 0.93 + a
        out.append(v)
    m = max(1e-6, max(abs(x) for x in out))
    return [x / m for x in out]


def ink_stroke(points: Sequence[Pt], width: float = INK_W, seed: int = 0, closed: bool = False,
               taper: bool = True, wobble: float = 1.0) -> list[Pt]:
    """Polygon của một nét mực đi qua `points`. `width` = độ dày lớn nhất (px ở 1×). Nét kín: không thu nhọn, hai đầu
    chồng lên nhau một đoạn để không hở mối."""
    dense = catmull_rom(points, closed=closed)
    if len(dense) < 2:
        return []
    if closed:
        dense = dense + dense[: max(3, len(dense) // 20)]
    m = len(dense)
    rnd = random.Random(seed)
    ph1, ph2 = rnd.uniform(0, math.tau), rnd.uniform(0, math.tau)
    noise = _smooth_noise(m, rnd)
    left: list[Pt] = []
    right: list[Pt] = []
    for i, (x, y) in enumerate(dense):
        t = i / (m - 1)
        x0, y0 = dense[max(0, i - 1)]
        x1, y1 = dense[min(m - 1, i + 1)]
        tx, ty = x1 - x0, y1 - y0
        L = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / L, tx / L
        prof = 1.0 if (closed or not taper) else max(0.10, math.sin(math.pi * t) ** 0.55)
        pressure = 1.0 + 0.16 * math.sin(math.tau * 1.5 * t + ph1) + 0.09 * math.sin(math.tau * 3.7 * t + ph2)
        w = width * prof * pressure
        j = noise[i] * 0.45 * wobble
        if not closed and t < 0.10:                        # run nhẹ ở đầu nét
            j += 0.7 * wobble * math.sin(t * 70.0) * (1.0 - t / 0.10)
        cx, cy = x + nx * j, y + ny * j
        left.append((cx + nx * w / 2, cy + ny * w / 2))
        right.append((cx - nx * w / 2, cy - ny * w / 2))
    return left + right[::-1]


class Canvas:
    """Mặt vẽ RGBA ở SS×; `image()` thu về 1×. Thứ tự vẽ = thứ tự chồng (tô đặc, không trộn alpha)."""

    def __init__(self, w: int, h: int, ss: int = SS, bg: tuple = (0, 0, 0, 0)):
        from PIL import Image, ImageDraw
        self.w, self.h, self.ss = int(w), int(h), ss
        self.im = Image.new("RGBA", (self.w * ss, self.h * ss), bg)
        self.d = ImageDraw.Draw(self.im)

    def _xy(self, poly: Sequence[Pt]) -> list[Pt]:
        s = self.ss
        return [(x * s, y * s) for x, y in poly]

    def fill(self, poly: Sequence[Pt], color: tuple) -> None:
        if len(poly) >= 3:
            self.d.polygon(self._xy(poly), fill=color if len(color) == 4 else (*color, 255))

    def stroke(self, points: Sequence[Pt], width: float = INK_W, seed: int = 0, closed: bool = False, color: tuple = INK,
               taper: bool = True, wobble: float = 1.0) -> None:
        self.fill(ink_stroke(points, width, seed, closed=closed, taper=taper, wobble=wobble), color)

    def shape(self, poly: Sequence[Pt], color: tuple, ink: float | None = INK_W, seed: int = 0, ink_color: tuple = INK,
              wobble: float = 1.0) -> None:
        """Tô phẳng rồi viền mực kín (ink=None: không viền)."""
        self.fill(poly, color)
        if ink:
            self.stroke(poly, ink, seed, closed=True, color=ink_color, wobble=wobble)

    def dot(self, cx: float, cy: float, r: float, color: tuple) -> None:
        s = self.ss
        self.d.ellipse([(cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s],
                       fill=color if len(color) == 4 else (*color, 255))

    def glow(self, cx: float, cy: float, r: float, color: tuple, blur: float = 30.0, alpha: int = 160) -> None:
        """Quầng sáng mềm (chỉ cho trăng / đèn — prompt cho phép gradient ở đây)."""
        from PIL import Image, ImageDraw, ImageFilter
        s = self.ss
        pad = int((r + blur * 3) * s)
        layer = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse([pad - r * s, pad - r * s, pad + r * s, pad + r * s], fill=(*color[:3], alpha))
        layer = layer.filter(ImageFilter.GaussianBlur(blur * s))
        self.im.alpha_composite(layer, dest=(max(0, int(cx * s) - pad), max(0, int(cy * s) - pad)))

    def image(self) -> Image.Image:
        return self.im.reduce(self.ss) if self.ss > 1 else self.im
