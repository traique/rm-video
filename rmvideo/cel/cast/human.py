"""Rig người tham số hoá: MỘT bộ toạ độ cho cả dàn (kế hoạch mục 5, C1). Mỗi nhân vật là một `Look` (dáng đầu, cằm xệ, bọng
mắt, tóc, kính, râu, bề ngang, bụng, áo, màu, đạo cụ) — cùng xương (torso, head × 5 biểu cảm, 2 tay × 3 khúc, 2 chân, prop)
nên kho tư thế `POSES` dùng chung, cùng nét mực và bảng màu nên cả dàn cùng một «chữ ký» thương hiệu.

Bộ phận (slot): torso (gốc, pivot = giữa hông), head × FACES, arm_l_up / arm_l_lo / hand_l (sau thân), arm_r_up / arm_r_lo /
hand_r (trước thân), leg_l / leg_r, prop (gắn tay phải). Góc: dương = kim đồng hồ trên màn hình; tay trái dương = ra ngoài,
tay phải âm = ra ngoài."""
from __future__ import annotations

import math
from dataclasses import dataclass

from rmvideo.cel import INK, INK_SOFT, INK_W, PALETTE as C
from rmvideo.cel.cast import FACES, VIEWS
from rmvideo.cel.ink import Canvas
from rmvideo.cel.rig import Character, Part
from rmvideo.cel.shapes import bezier, capsule, ellipse, rotate, rounded_rect, scale, superellipse, translate, wave

Pt = tuple[float, float]
RGB = tuple[int, int, int]


@dataclass(frozen=True)
class Look:
    key: str
    seed: int
    # đầu
    head_rx: float = 150.0
    head_ry: float = 165.0
    jaw: float = 0.13            # thon hàm: 0 tròn, 0.2 nhọn
    jowls: float = 0.0           # cằm xệ 0..1 (tuổi / béo)
    eye_bags: float = 0.3        # bọng mắt 0..1
    wrinkles: float = 0.0        # nếp trán, chân chim, rãnh mũi má 0..1
    lashes: bool = False
    lips: bool = False           # môi tô (red_dark)
    blush: bool = False
    hair: str = "quiff"          # quiff | ponytail | bob | combover | messy | bun | none
    hair_color: RGB = C["hair"]
    hair_light: RGB = C["hair_light"]
    brow_color: RGB | None = None
    glasses: str | None = None   # round | square | sun_up
    beard: float = 0.0           # 0..1
    earrings: bool = False
    # thân
    width: float = 1.0           # bề ngang vai / thân
    height: float = 1.0          # chiều dài chân
    belly: float = 0.0           # bụng 0..1
    waist: float = 0.0           # eo thắt 0..1
    top: str = "shirt_tie"       # shirt_tie | cardigan | vest | blazer | hoodie
    top_color: RGB = C["blue"]
    top_dark: RGB = C["blue_dark"]
    inner: RGB = C["cream"]      # áo trong / cổ áo
    tie: RGB | None = C["red"]
    tie_dark: RGB | None = C["red_dark"]
    sleeve: RGB = C["blue"]
    sleeve_dark: RGB = C["blue_dark"]
    cuff: bool = True
    pants: RGB = C["blue_dark"]
    pants_dark: RGB = (22, 44, 68)
    shoes: RGB = C["hair"]
    shoes_light: RGB = C["hair_light"]
    prop: str | None = "letter"  # letter | phone | coffee | None


# ----------------------------------------------------------------------------------------------------------- đầu

def _head_outline(cx: float, cy: float, rx: float, ry: float, v: float, jaw: float, jowls: float, n: int = 72) -> list[Pt]:
    """Đầu: ellipse thon ở hàm; nhìn nghiêng thêm sống mũi mép phải (v = 0 trước, 0.5 ba phần tư, 1 ngang); cằm xệ = hai
    bầu ở góc hàm (th ≈ 0,3π và 0,7π; y hướng xuống)."""
    out = []
    for i in range(n):
        th = math.tau * i / n
        c, s = math.cos(th), math.sin(th)
        taper = 1.0 - (jaw - 0.05 * v) * max(0.0, s)
        bulge = 1.0 + jowls * 0.11 * (math.exp(-((th - 0.30 * math.pi) / 0.16) ** 2)
                                      + math.exp(-((th - 0.70 * math.pi) / 0.16) ** 2))
        x = cx + rx * c * taper * bulge
        y = cy + ry * s * (1.0 + (bulge - 1.0) * 0.5)
        if v > 0 and c > 0 and th < math.pi / 2:
            x += v * 0.24 * rx * math.exp(-((th - 0.12) / 0.13) ** 2)         # mũi
        if v > 0 and c < 0:
            x -= v * 0.06 * rx * max(0.0, -c)                                  # gáy tròn
        out.append((x, y))
    return out


def _band(outline: list[Pt], i0: int, i1: int, inset: float, cx: float, cy: float) -> list[Pt]:
    """Dải bóng cạnh cứng dọc đoạn outline (chỉ số i0..i1, vòng), co vào trong `inset` px."""
    n = len(outline)
    idx = [(i0 + k) % n for k in range((i1 - i0) % n + 1)]
    outer = [outline[i] for i in idx]
    inner = []
    for x, y in reversed(outer):
        d = math.hypot(x - cx, y - cy) or 1.0
        inner.append((x - (x - cx) / d * inset, y - (y - cy) / d * inset))
    return outer + inner


def _cap(outline: list[Pt], cx: float, cy: float, rx: float, ry: float, v: float, spiky: float = 0.0) -> list[Pt]:
    """Mũ tóc: nửa trên outline phóng nhẹ, dịch về gáy khi nghiêng; spiky > 0: mép trên răng cưa."""
    n = len(outline)
    top = [p for i, p in enumerate(outline) if math.pi * 1.10 <= math.tau * i / n <= math.tau * 0.95]
    cap = scale(top, 1.035, 1.06, cx, cy - 0.02 * ry)
    if spiky:
        out = []
        for i, (x, y) in enumerate(cap):
            f = 1.0 + (spiky if i % 3 == 1 else 0.0)
            out.append((cx + (x - cx) * f, cy + (y - cy) * f))
        cap = out
    return translate(cap, -0.10 * rx * v, 0)


def head(look: Look, face: str, view: float, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    rx, ry = look.head_rx * r, look.head_ry * r
    W_, H_ = int((rx * 2 + 120 * r)), int((ry * 2 + 140 * r))
    cv = Canvas(W_, H_)
    cx, cy = W_ / 2, 60 * r + ry
    k = ink * r
    sd = look.seed + 10
    v = view
    shift = v * 0.26 * rx
    hc, hl = look.hair_color, look.hair_light
    brow_c = look.brow_color or hc
    outline = _head_outline(cx, cy, rx, ry, v, look.jaw, look.jowls)
    n = len(outline)
    # ---- tóc phía sau (trước mặt)
    if look.hair == "ponytail":
        tx = cx - rx * (1.10 - 0.30 * v)
        tail = rotate(capsule(tx, cy - 0.05 * ry, 44 * r, 150 * r), 10 - 6 * v, tx, cy - 0.7 * ry)
        cv.shape(tail, hc, k, sd + 30)
        cv.fill(scale(tail, 0.35, 0.8, tx - 8 * r, cy - 0.05 * ry), hl)
        cv.shape(rounded_rect(tx - 20 * r, cy - 0.66 * ry, tx + 20 * r, cy - 0.52 * ry, 5 * r), C["yellow"], k * 0.7, sd + 31)
        cv.fill(ellipse(cx - 0.06 * rx * v, cy - 0.15 * ry, rx * 1.07, ry * 0.95), hc)   # tóc ôm sau tai
    elif look.hair == "bob":
        bx = cx - 0.08 * rx * v
        cv.fill(ellipse(bx, cy - 0.20 * ry, rx * 1.12, ry * 0.78), hc)                   # tóc ôm sau đầu
    elif look.hair == "bun":
        bx, by = cx - rx * (0.55 + 0.35 * v), cy - ry * 0.75
        cv.shape(ellipse(bx, by, 48 * r, 44 * r), hc, k, sd + 30)
        cv.fill(ellipse(bx - 10 * r, by - 10 * r, 18 * r, 14 * r), hl)
        cv.fill(scale(outline, 1.08, 1.0, cx, cy), hc)
    # ---- tai
    ear_y = cy + 0.03 * ry
    if v < 0.25:
        ears = [(cx - rx * 0.98, ear_y), (cx + rx * 0.98, ear_y)]
    elif v < 0.75:
        ears = [(cx - rx * 0.96, ear_y)]
    else:
        ears = [(cx - rx * 0.30, ear_y)]
    for ex, ey in ears:
        cv.shape(ellipse(ex, ey, 22 * r, 34 * r), C["skin"], k, sd + 1)
        cv.stroke(ellipse(ex, ey + 2 * r, 10 * r, 16 * r, start=-1.2, end=1.6), k * 0.6, sd + 2, color=INK_SOFT)
        if look.earrings:
            cv.shape(ellipse(ex, ey + 44 * r, 11 * r, 11 * r), C["yellow"], k * 0.6, sd + 3)
    # ---- mặt
    cv.shape(outline, C["skin"], None)
    cv.fill(_band(outline, int(n * 0.30), int(n * 0.70), 34 * r, cx, cy), C["skin_dark"])          # bóng dưới cằm
    if v > 0.25:
        cv.fill(_band(outline, int(n * 0.62), int(n * 0.88), 22 * r, cx, cy), C["skin_dark"])      # bóng má xa
    if look.jowls > 0.3:                                                                             # cằm đôi
        cv.fill(ellipse(cx + shift * 0.5, cy + ry * 0.92, rx * 0.46, 16 * r * look.jowls), C["skin_dark"])
        cv.stroke(ellipse(cx + shift * 0.5, cy + ry * 0.78, rx * 0.40, 12 * r, start=0.3, end=2.8), k * 0.6, sd + 4,
                  color=INK_SOFT)
    if look.beard > 0:                                                                               # râu quanh cằm
        bd = _band(outline, int(n * 0.08), int(n * 0.42), (40 + 26 * look.beard) * r, cx, cy)
        cv.fill(bd, hc)
        cv.stroke(bd[len(bd) // 2:], k * 0.7, sd + 5, color=INK_SOFT)
        if v < 0.75:                                                                                  # ria
            cv.stroke(bezier((cx + shift - 34 * r, cy + 0.34 * ry), (cx + shift - 12 * r, cy + 0.27 * ry),
                             (cx + shift + 12 * r, cy + 0.27 * ry), (cx + shift + 34 * r, cy + 0.34 * ry)), k * 1.6, sd + 6, color=hc)
    # ---- mắt
    eye_y = cy - 0.05 * ry
    if v < 0.75:
        spacing = 0.40 * rx * (1 - 0.32 * v)
        eyes = [(cx + shift - spacing, 1 - 0.55 * v), (cx + shift + spacing, 1 + 0.04 * v)]
    else:
        eyes = [(cx + 0.50 * rx, 0.78)]
    for ex, wsc in eyes:
        exr, eyr = 27 * r * wsc, 23 * r
        if face == "blink":
            cv.stroke([(ex - exr, eye_y + 2 * r), (ex, eye_y + 9 * r), (ex + exr, eye_y + 2 * r)], k * 0.9, sd + 3)
        else:
            open_ = {"surprised": 1.25, "angry": 0.62, "smile": 0.72}.get(face, 1.0)
            cv.shape(ellipse(ex, eye_y, exr, eyr * open_), C["cream"], k * 0.8, sd + 4)
            px, py = ex + 2 * r * (1 - v), eye_y + 3 * r * open_
            cv.dot(px, py, 10.5 * r * open_ ** 0.5, INK)
            cv.dot(px - 3.5 * r, py - 3.5 * r, 3.2 * r, C["skin_light"])
            if face == "smile":
                cv.stroke([(ex - exr, eye_y + 8 * r), (ex, eye_y + 16 * r), (ex + exr, eye_y + 8 * r)], k * 0.7, sd + 5)
            if look.lashes:
                outer = 1 if ex >= cx + shift else -1
                for j in range(2):
                    x0 = ex + outer * (exr - 4 * r - j * 9 * r)
                    y0 = eye_y - eyr * open_ * (0.55 + 0.2 * j)
                    cv.stroke([(x0, y0), (x0 + outer * 9 * r, y0 - 11 * r)], k * 0.6, sd + 40 + j)
        # bọng mắt
        bw = 0.25 + 0.9 * look.eye_bags
        cv.stroke([(ex - 17 * r, eye_y + 23 * r), (ex, eye_y + 28 * r), (ex + 17 * r, eye_y + 23 * r)], k * bw, sd + 6,
                  color=INK_SOFT)
        if look.eye_bags > 0.6:
            cv.fill(ellipse(ex, eye_y + 30 * r, 20 * r, 7 * r), C["skin_dark"])
            cv.stroke([(ex - 22 * r, eye_y + 36 * r), (ex, eye_y + 42 * r), (ex + 22 * r, eye_y + 36 * r)], k * 0.5, sd + 7,
                      color=INK_SOFT)
        # lông mày
        by = eye_y - 40 * r
        inner = 1 if ex >= cx + shift else -1
        if face == "angry":
            pts = [(ex - inner * 30 * r, by + 30 * r), (ex, by + 14 * r), (ex + inner * 26 * r, by + 2 * r)]
        elif face == "surprised":
            pts = [(ex - 30 * r, by - 14 * r), (ex, by - 26 * r), (ex + 30 * r, by - 14 * r)]
        elif face == "smile":
            pts = [(ex - 30 * r, by - 4 * r), (ex, by - 12 * r), (ex + 30 * r, by - 4 * r)]
        else:
            pts = [(ex - 30 * r, by), (ex, by - 6 * r), (ex + 30 * r, by + 1 * r)]
        cv.stroke(pts, k * (1.9 if not look.lashes else 1.4), sd + 8 + inner, color=brow_c)
        if look.wrinkles > 0.4:                                                                        # chân chim
            outer = 1 if ex >= cx + shift else -1
            for j in range(2):
                x0 = ex + outer * (exr + 8 * r)
                y0 = eye_y - 4 * r + j * 12 * r
                cv.stroke([(x0, y0), (x0 + outer * 16 * r, y0 + (j - 0.5) * 14 * r)], k * 0.45, sd + 44 + j, color=INK_SOFT)
    if look.glasses in ("round", "square"):
        for ex, wsc in eyes:
            exr = 27 * r * wsc
            g = (ellipse(ex, eye_y + 2 * r, exr + 14 * r, 30 * r) if look.glasses == "round"
                 else rounded_rect(ex - exr - 14 * r, eye_y - 26 * r, ex + exr + 14 * r, eye_y + 30 * r, 10 * r))
            cv.stroke(g, k * 0.8, sd + 50, closed=True)
        if len(eyes) == 2:
            (e0, w0), (e1, w1) = eyes
            cv.stroke([(e0 + 27 * r * w0 + 14 * r, eye_y - 4 * r), (e1 - 27 * r * w1 - 14 * r, eye_y - 4 * r)], k * 0.8, sd + 51)
        elif v >= 0.75:
            cv.stroke([(eyes[0][0] - 27 * r * 0.78 - 14 * r, eye_y - 4 * r), (cx - rx * 0.25, eye_y)], k * 0.7, sd + 52)
    if look.wrinkles > 0.4:                                                                            # nếp trán
        for j in range(2):
            y0 = cy - ry * (0.52 - 0.09 * j)
            cv.stroke(wave(cx + shift - 0.34 * rx, cx + shift + 0.34 * rx, y0, 3 * r, 2, phase=0.5), k * 0.4, sd + 46 + j,
                      color=INK_SOFT, taper=False)
    # ---- mũi
    nx = cx + shift + (0.30 * rx * v if v < 0.75 else 0.0)
    ny = cy + 0.10 * ry
    if v < 0.75:
        cv.stroke([(nx - 2 * r, ny - 6 * r), (nx + 9 * r, ny + 14 * r), (nx - 8 * r, ny + 17 * r)], k * 0.85, sd + 9)
    else:
        cv.stroke([(cx + rx * 1.02, ny + 16 * r), (cx + rx * 0.92, ny + 20 * r)], k * 0.8, sd + 9)
    if look.wrinkles > 0.4 and v < 0.75:                                                               # rãnh mũi má
        for sgn in (-1, 1):
            cv.stroke([(nx + sgn * 14 * r, ny + 20 * r), (nx + sgn * 30 * r, ny + 56 * r)], k * 0.45, sd + 48, color=INK_SOFT)
    # ---- miệng
    mx, my = cx + shift * 0.9 + (0.25 * rx if v >= 0.75 else 0.0), cy + 0.42 * ry
    mc = C["red_dark"] if look.lips else INK
    if face == "smile":
        arc_ = bezier((mx - 46 * r, my - 8 * r), (mx - 20 * r, my + 26 * r), (mx + 20 * r, my + 26 * r), (mx + 46 * r, my - 10 * r))
        cv.fill(arc_ + [(mx + 40 * r, my - 6 * r), (mx - 40 * r, my - 5 * r)], C["cream"])
        cv.stroke(arc_, k, sd + 11, color=mc)
        cv.stroke([(mx - 40 * r, my - 5 * r), (mx + 40 * r, my - 6 * r)], k * 0.6, sd + 12, color=INK_SOFT)
        if look.blush or True:
            for bx in (mx - 70 * r, mx + 70 * r):
                cv.fill(ellipse(bx, my - 26 * r, 17 * r, 10 * r), (236, 170, 150, 255))
    elif face == "angry":
        cv.stroke(bezier((mx - 40 * r, my + 10 * r), (mx - 14 * r, my - 12 * r), (mx + 14 * r, my - 12 * r), (mx + 40 * r, my + 8 * r)),
                  k * 1.1, sd + 11, color=mc)
        cv.stroke([(mx - 16 * r, my + 1 * r), (mx + 16 * r, my)], k * 0.6, sd + 12, color=INK_SOFT)
    elif face == "surprised":
        cv.shape(ellipse(mx, my + 6 * r, 24 * r, 32 * r), C["red_dark"], k * 0.9, sd + 11, ink_color=mc)
        cv.fill(ellipse(mx, my - 22 * r, 16 * r, 7 * r), C["cream"])
    else:
        if look.lips:
            cv.fill(ellipse(mx, my + 4 * r, 24 * r, 8 * r), C["red"])
        cv.stroke(bezier((mx - 32 * r, my - 2 * r), (mx - 10 * r, my + 6 * r), (mx + 10 * r, my + 6 * r), (mx + 32 * r, my - 4 * r)),
                  k * 0.9, sd + 11, color=mc)
        if look.blush:
            for bx in (mx - 70 * r, mx + 70 * r):
                cv.fill(ellipse(bx, my - 30 * r, 15 * r, 8 * r), (236, 170, 150, 255))
    # ---- tóc phía trước
    if look.hair in ("quiff", "ponytail", "bob", "messy", "bun"):
        spiky = 0.09 if look.hair == "messy" else 0.0
        cap = _cap(outline, cx, cy, rx, ry, v, spiky)
        fringe_y = cy - 0.50 * ry
        x_r, x_l = cap[-1][0] + 2 * r, cap[0][0] - 2 * r
        if look.hair == "quiff":
            fr = wave(x_r, x_l, fringe_y, 11 * r, 4, phase=0.4)
        elif look.hair == "messy":
            fr = wave(x_r, x_l, fringe_y + 8 * r, 17 * r, 5, phase=1.1)
        elif look.hair == "bob":
            fr = wave(x_r, x_l, fringe_y + 0.16 * ry, 5 * r, 3, phase=0.2)
        else:                                                                     # ponytail / bun: ngôi lệch
            fr = [(x_r, fringe_y + 10 * r), (x_r - 0.3 * (x_r - x_l), fringe_y - 14 * r), (x_l + 0.3 * (x_r - x_l), fringe_y + 6 * r),
                  (x_l, fringe_y - 4 * r)]
        hair = cap + fr
        if look.hair == "quiff":
            qx = -0.1 * rx * v
            tuft = [(cx - 10 * r + qx, cy - ry * 0.98), (cx + 24 * r + qx, cy - ry * 1.11), (cx + 62 * r + qx, cy - ry * 1.14),
                    (cx + 100 * r + qx, cy - ry * 1.05), (cx + 104 * r + qx, cy - ry * 0.96)]
            cv.shape(tuft, hc, k, sd + 14)
        cv.shape(hair, hc, k, sd + 13)
        shine = [(cx - 92 * r, cy - 0.86 * ry), (cx - 40 * r, cy - 1.0 * ry), (cx + 10 * r, cy - 1.02 * ry),
                 (cx - 30 * r, cy - 0.94 * ry), (cx - 80 * r, cy - 0.78 * ry)]
        cv.fill(translate(shine, -0.1 * rx * v, 0), hl)
        for j, (dx, dy) in enumerate(((-60, -20), (-20, -40), (30, -34))):
            x0, y0 = cx + dx * r, cy - 0.78 * ry + dy * r
            cv.stroke([(x0, y0), (x0 + 18 * r, y0 + 32 * r), (x0 + 10 * r, y0 + 62 * r)], k * 0.5, sd + 20 + j, color=INK_SOFT)
    elif look.hair == "combover":
        # hói đỉnh: hai mảng tóc trên tai + vài sợi vuốt ngang
        for i0, i1 in ((int(n * 0.50), int(n * 0.68)), (int(n * 0.82), int(n * 1.00))):
            if v >= 0.75 and i0 < n * 0.7:
                pass
            band = _band(outline, i0, i1, 30 * r, cx, cy)
            cv.shape(band, hc, k * 0.9, sd + 13 + i0 // 10)
        for j in range(4):
            y0 = cy - ry * (0.80 - 0.07 * j)
            pts = bezier((cx + shift - 0.78 * rx, y0 + 8 * r), (cx + shift - 0.3 * rx, y0 - 10 * r),
                         (cx + shift + 0.3 * rx, y0 - 12 * r), (cx + shift + 0.72 * rx, y0 + 4 * r))
            cv.stroke(pts, k * 1.3, sd + 20 + j, color=hc, taper=True)
    if look.glasses == "sun_up":                                                           # kính râm cài trên đầu
        gy = cy - ry * 0.70
        for sgn in (-1, 1):
            lens = rotate(rounded_rect(cx + shift + sgn * 62 * r - 48 * r, gy - 20 * r, cx + shift + sgn * 62 * r + 48 * r,
                                       gy + 24 * r, 18 * r), -6 * sgn, cx + shift + sgn * 62 * r, gy)
            cv.shape(lens, (30, 24, 28), k * 0.8, sd + 60 + sgn)
            cv.fill(scale(lens, 0.35, 0.3, cx + shift + sgn * 62 * r - 20 * r, gy - 8 * r), (110, 104, 112))
        cv.stroke([(cx + shift - 14 * r, gy + 2 * r), (cx + shift + 14 * r, gy + 2 * r)], k * 0.8, sd + 63)
    # ---- viền mặt (sau tóc để tóc đè trán nhưng viền cằm / má vẫn rõ)
    cv.stroke(outline, k * 1.05, sd, closed=True)
    if look.hair == "bob":                                                                # hai mảng tóc ôm má, che tai
        yt, yb = cy - 0.46 * ry, cy + 0.40 * ry
        sh = -0.06 * rx * v
        panels: list[list[Pt]] = []
        p_out = ellipse(cx + sh, cy - 0.02 * ry, rx * 1.06, ry * 1.04, n=64, start=math.pi * 0.87, end=math.pi * 1.26)
        x_in = cx + sh - rx * 0.70 + rx * 0.85 * v
        p_in = bezier((x_in - 0.05 * rx, yb), (x_in + 0.02 * rx, yb - 0.3 * ry), (x_in - 0.03 * rx, cy - 0.1 * ry), (x_in, yt))
        panels.append(list(reversed(p_out)) + [(p_out[0][0] + 0.05 * rx, yb + 0.01 * ry)] + p_in)
        if v < 0.95:
            p_out = ellipse(cx + sh, cy - 0.02 * ry, rx * 1.06, ry * 1.04, n=64, start=math.pi * 1.74, end=math.pi * 2.13)
            x_in = p_out[-1][0] - rx * 0.44 * (1 - v)
            p_in = bezier((x_in + 0.05 * rx, yb), (x_in - 0.02 * rx, yb - 0.3 * ry), (x_in + 0.03 * rx, cy - 0.1 * ry), (x_in, yt))
            panels.append(p_out + [(p_out[-1][0] - 0.05 * rx, yb + 0.01 * ry)] + p_in)
        for j, pn in enumerate(panels):
            cv.fill(pn, hc)
            cv.stroke(pn, k, sd + 70 + j)                                                   # hở mép trên (nằm trong mũ tóc)
            cv.fill(scale(pn, 0.4, 0.5, pn[0][0] * 0.35 + pn[-1][0] * 0.65, cy - 0.15 * ry), hl)
        if look.earrings:
            for ex, ey in ears:
                cv.shape(ellipse(ex, ey + 44 * r, 11 * r, 11 * r), C["yellow"], k * 0.6, sd + 3)
    pivot = (cx, cy + ry * 0.97)
    return Part(f"head_{face}", cv.image(), pivot, z=20)


# ----------------------------------------------------------------------------------------------------------- thân

def torso(look: Look, view: float, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    wf = look.width
    W_ = int((340 * max(1.0, wf * 1.08) + 90 * look.belly) * r)
    cv = Canvas(W_, int(360 * r))
    k = ink * r
    sd = look.seed + 40
    sx = (1.0 - 0.10 * view) * wf
    cx = W_ / 2

    def X(x: float) -> float:
        return cx + (x * r - 170 * r) * sx

    b, wst = look.belly, look.waist
    if look.top == "hoodie":                                                                  # mũ áo sau cổ
        cv.shape(bezier((X(96), 96 * r), (X(100), 10 * r), (X(240), 10 * r), (X(244), 96 * r)) + [(X(244), 100 * r), (X(96), 100 * r)],
                 look.top_dark, k, sd + 20)
    cv.shape([(X(146), 0), (X(194), 0), (X(196), 84 * r), (X(144), 84 * r)], C["skin_dark"], k * 0.8, sd + 1)       # cổ
    left = bezier((X(28), 118 * r), (X(28 + wst * 26 - b * 24), 200 * r), (X(8 - b * 46 + wst * 10), 300 * r), (X(34 - b * 22), 352 * r))
    right = bezier((X(312 - b * 22), 352 * r), (X(332 + b * 46 - wst * 10), 300 * r), (X(312 - wst * 26 + b * 24), 200 * r),
                   (X(312), 118 * r))
    body = (bezier((X(28), 118 * r), (X(28), 80 * r), (X(50), 70 * r), (X(84), 66 * r)) + [(X(256), 66 * r)]
            + bezier((X(256), 66 * r), (X(290), 70 * r), (X(312), 80 * r), (X(312), 118 * r)) + right + left[::-1])
    tx = 14 * r * view
    base = look.inner if look.top in ("vest",) else look.top_color
    base_dark = C["cream_dark"] if look.top in ("vest",) else look.top_dark
    cv.shape(body, base, None)
    cv.fill(left[::-1] + [(X(96), 352 * r), (X(92), 96 * r), (X(60), 72 * r)], base_dark)                       # bóng trái
    cv.fill([(X(118), 70 * r), (X(222), 70 * r), (X(222), 96 * r), (X(118), 96 * r)], base_dark)                 # bóng dưới cổ áo
    if look.top in ("shirt_tie", "vest"):
        cv.fill([(X(116), 46 * r), (X(224), 46 * r), (X(226), 70 * r), (X(114), 70 * r)], look.inner)
        cv.shape([(X(118), 60 * r), (X(170) + tx, 100 * r), (X(126), 112 * r)], look.inner, k * 0.8, sd + 2)
        cv.shape([(X(222), 60 * r), (X(170) + tx, 100 * r), (X(214), 112 * r)], look.inner, k * 0.8, sd + 3)
    if look.top == "vest":
        vest = ([(X(40), 112 * r), (X(100), 74 * r)] + bezier((X(100), 74 * r), (X(150), 150 * r), (X(170) + tx, 200 * r), (X(170) + tx, 220 * r))
                + bezier((X(170) + tx, 220 * r), (X(190) + tx, 200 * r), (X(240), 150 * r), (X(240), 74 * r))
                + [(X(300), 112 * r), (X(306 - b * 10), 340 * r), (X(34 + b * 10), 340 * r)])
        cv.shape(vest, look.top_color, k, sd + 10)
        cv.fill([(X(40), 112 * r), (X(100), 74 * r), (X(104), 110 * r), (X(60), 340 * r), (X(34 + b * 10), 340 * r)], look.top_dark)
        for j in range(3):
            cv.dot(X(170) + tx, (236 + j * 32) * r, 5 * r, C["yellow"])
    if look.tie and look.top in ("shirt_tie", "vest"):
        blade = [(X(160) + tx, 110 * r), (X(180) + tx, 110 * r), (X(191) + tx, 250 * r), (X(170) + tx, 270 * r), (X(149) + tx, 250 * r)]
        if look.top == "vest":
            blade = [(X(160) + tx, 110 * r), (X(180) + tx, 110 * r), (X(188) + tx, 200 * r), (X(170) + tx, 216 * r), (X(152) + tx, 200 * r)]
        cv.shape(blade, look.tie, k * 0.9, sd + 4)
        cv.fill([(X(160) + tx, 110 * r), (X(166) + tx, 110 * r), (X(156) + tx, blade[2][1] - 8 * r), (X(150) + tx, blade[2][1] - 8 * r)],
                look.tie_dark or look.tie)
        cv.shape([(X(158) + tx, 94 * r), (X(182) + tx, 94 * r), (X(187) + tx, 110 * r), (X(153) + tx, 110 * r)], look.tie, k * 0.9, sd + 5)
    if look.top == "cardigan":
        cv.fill([(X(112), 66 * r), (X(228), 66 * r), (X(182) + tx, 250 * r), (X(158) + tx, 250 * r)], look.inner)      # cổ V sâu
        cv.stroke([(X(112), 66 * r), (X(158) + tx, 250 * r), (X(158) + tx, 352 * r)], k * 0.8, sd + 10)
        cv.stroke([(X(228), 66 * r), (X(182) + tx, 250 * r), (X(182) + tx, 352 * r)], k * 0.8, sd + 11)
        for j in range(3):
            cv.shape(ellipse(X(186) + tx, (268 + j * 28) * r, 6 * r, 6 * r), look.inner, k * 0.5, sd + 12 + j)
        cv.stroke([(X(40), 336 * r), (X(300), 336 * r)], k * 0.5, sd + 16, color=INK_SOFT, taper=False)            # gấu áo
    if look.top == "blazer":
        cv.fill([(X(116), 66 * r), (X(224), 66 * r), (X(178) + tx, 230 * r), (X(162) + tx, 230 * r)], look.inner)
        for sgn, x0 in ((1, 116), (-1, 224)):
            lapel = [(X(x0), 66 * r), (X(x0 + sgn * 48), 66 * r), (X(x0 + sgn * 54), 120 * r), (X(170) + tx - sgn * 4 * r, 230 * r),
                     (X(170) + tx - sgn * 4 * r, 300 * r), (X(x0 + sgn * 10), 300 * r)]
            cv.shape(lapel, look.top_dark, k * 0.8, sd + 10 + sgn)
        cv.shape(ellipse(X(170) + tx, 262 * r, 7 * r, 7 * r), C["yellow"], k * 0.5, sd + 13)
        cv.stroke([(X(40), 340 * r), (X(300), 340 * r)], k * 0.5, sd + 16, color=INK_SOFT, taper=False)
    if look.top == "hoodie":
        cv.shape(bezier((X(110), 80 * r), (X(130), 130 * r), (X(210), 130 * r), (X(230), 80 * r)) + [(X(230), 66 * r), (X(110), 66 * r)],
                 look.top_dark, k * 0.8, sd + 10)                                                                   # cổ mũ
        for xs in (X(150), X(190)):
            cv.stroke([(xs, 112 * r), (xs + 4 * r, 200 * r)], k * 0.7, sd + 11, color=look.inner, taper=False)      # dây rút
            cv.dot(xs + 4 * r, 204 * r, 5 * r, look.inner)
        cv.shape(rounded_rect(X(70), 250 * r, X(270), 340 * r, 14 * r), look.top_dark, k * 0.7, sd + 12)             # túi
        cv.stroke([(X(40), 344 * r), (X(300), 344 * r)], k * 0.5, sd + 16, color=INK_SOFT, taper=False)
    if look.top in ("shirt_tie", "vest"):                                                                             # thắt lưng
        cv.shape([(X(34 - b * 22), 330 * r), (X(306 + b * 22), 330 * r), (X(312 - b * 22), 352 * r), (X(34 - b * 22), 352 * r)],
                 look.shoes, k * 0.8, sd + 6)
        cv.shape(rounded_rect(X(156) + tx, 331 * r, X(184) + tx, 351 * r, 4 * r), C["yellow"], k * 0.6, sd + 7)
    cv.stroke(body, k, sd, closed=True)
    cv.stroke([(X(100), 140 * r), (X(104), 200 * r), (X(98), 260 * r)], k * 0.35, sd + 8, color=INK_SOFT)             # nếp áo
    p = Part("torso", cv.image(), (cx, 352 * r), z=10)
    p.attach = {"neck": (X(170), 62 * r), "shoulder_l": (X(70), 104 * r), "shoulder_r": (X(270), 104 * r),
                "hip_l": (X(104), 346 * r), "hip_r": (X(236), 346 * r)}
    return p


def upper_arm(look: Look, side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    wf = look.width ** 0.5
    W_ = int(100 * r * wf)
    cv = Canvas(W_, int(210 * r))
    k = ink * r
    sd = look.seed + (60 if side == "l" else 70)
    cx = W_ / 2
    cap = capsule(cx, 105 * r, 62 * r * wf, 190 * r)
    cv.shape(ellipse(cx, 32 * r, 30 * r * wf, 30 * r * wf), look.sleeve, k * 0.8, sd + 2)       # đĩa khớp vai
    cv.shape(cap, look.sleeve, None)
    cv.fill(scale(cap, 0.38, 0.97, cx - 31 * r * wf, 105 * r), look.sleeve_dark)
    cv.stroke(cap, k, sd, closed=True)
    p = Part(f"arm_{side}_up", cv.image(), (cx, 32 * r), z=3 if side == "l" else 30)
    p.attach = {"elbow": (cx, 184 * r)}
    return p


def forearm(look: Look, side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    wf = look.width ** 0.5
    W_ = int(96 * r * wf)
    cv = Canvas(W_, int(200 * r))
    k = ink * r
    sd = look.seed + (62 if side == "l" else 72)
    cx = W_ / 2
    cap = capsule(cx, 100 * r, 54 * r * wf, 180 * r)
    cv.shape(ellipse(cx, 30 * r, 34 * r * wf, 34 * r * wf), look.sleeve, k * 0.8, sd + 2)       # đĩa khớp khuỷu
    cv.shape(cap, look.sleeve, None)
    cv.fill(scale(cap, 0.36, 0.97, cx - 27 * r * wf, 100 * r), look.sleeve_dark)
    cv.stroke(cap, k, sd, closed=True)
    if look.cuff:
        cv.shape(rounded_rect(cx - 25 * r * wf, 152 * r, cx + 25 * r * wf, 188 * r, 8 * r), look.inner, k * 0.8, sd + 1)
    elif look.top == "hoodie":
        cv.shape(rounded_rect(cx - 25 * r * wf, 160 * r, cx + 25 * r * wf, 188 * r, 6 * r), look.sleeve_dark, k * 0.7, sd + 1)
    p = Part(f"arm_{side}_lo", cv.image(), (cx, 30 * r), z=4 if side == "l" else 31)
    p.attach = {"wrist": (cx, 180 * r)}
    return p


def hand(look: Look, side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(110 * r), int(125 * r))
    k = ink * r
    sd = look.seed + (64 if side == "l" else 74)
    for j, (fx, fy, ang) in enumerate(((34, 90, 8), (50, 96, 3), (66, 96, -3), (80, 88, -9))):
        f = rotate(capsule(fx * r, fy * r, 22 * r, 50 * r), ang, fx * r, fy * r - 20 * r)
        cv.shape(f, C["skin"], k * 0.8, sd + 1 + j)
    th = rotate(capsule(24 * r, 60 * r, 22 * r, 46 * r), 38, 24 * r, 42 * r)
    cv.shape(th, C["skin"], k * 0.8, sd + 5)
    palm = ellipse(56 * r, 56 * r, 34 * r, 38 * r)
    cv.fill(palm, C["skin"])
    cv.fill(_band(palm, 12, 30, 12 * r, 56 * r, 56 * r), C["skin_dark"])
    cv.stroke(ellipse(56 * r, 56 * r, 34 * r, 38 * r, n=48, start=math.pi * 0.95, end=math.tau * 1.02), k * 0.95, sd, taper=True)
    cv.stroke([(28 * r, 82 * r), (56 * r, 90 * r), (84 * r, 80 * r)], k * 0.45, sd + 6, color=INK_SOFT)
    p = Part(f"hand_{side}", cv.image(), (56 * r, 16 * r), z=5 if side == "l" else 32)
    p.attach = {"grip": (56 * r, 72 * r)}
    return p


def thigh(look: Look, side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    wf = look.width ** 0.5
    hg = look.height
    W_, H_ = int(130 * r * wf), int(220 * hg * r)
    cv = Canvas(W_, H_)
    k = ink * r
    sd = look.seed + (80 if side == "l" else 90)
    cx = W_ / 2
    L = 150 * hg * r
    cap = capsule(cx, 28 * r + L / 2, 78 * r * wf, L + 60 * r)
    cv.shape(cap, look.pants, None)
    cv.fill(scale(cap, 0.34, 0.98, cx - 39 * r * wf, 28 * r + L / 2), look.pants_dark)
    cv.stroke(cap, k, sd, closed=True)
    cv.stroke([(cx, 50 * r), (cx + 4 * r, 28 * r + L * 0.55), (cx - 2 * r, 28 * r + L * 0.95)], k * 0.35, sd + 3, color=INK_SOFT)
    p = Part(f"leg_{side}_up", cv.image(), (cx, 28 * r), z=1 if side == "l" else 2)
    p.attach = {"knee": (cx, 28 * r + L)}
    return p


def shin(look: Look, side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    wf = look.width ** 0.5
    hg = look.height
    L = 140 * hg * r
    W_, H_ = int(130 * r * wf), int(28 * r + L + 60 * r)
    cv = Canvas(W_, H_)
    k = ink * r
    sd = look.seed + (82 if side == "l" else 92)
    cx = W_ / 2
    foot_y = 28 * r + L + 18 * r
    shoe = superellipse(cx + 10 * r, foot_y, 50 * r, 24 * r, p=3.2)
    cv.shape(shoe, look.shoes, k, sd + 2)
    cv.fill([(cx - 38 * r, foot_y + 10 * r), (cx + 58 * r, foot_y + 10 * r), (cx + 58 * r, foot_y + 20 * r), (cx - 38 * r, foot_y + 20 * r)],
            look.shoes_light)
    cap = capsule(cx, 28 * r + L / 2 - 6 * r, 70 * r * wf, L + 44 * r)
    cv.shape(ellipse(cx, 28 * r, 36 * r * wf, 36 * r * wf), look.pants, k * 0.8, sd + 4)       # đĩa khớp gối
    cv.shape(cap, look.pants, None)
    cv.fill(scale(cap, 0.34, 0.98, cx - 35 * r * wf, 28 * r + L / 2), look.pants_dark)
    cv.stroke(cap, k, sd, closed=True)
    p = Part(f"leg_{side}_lo", cv.image(), (cx, 28 * r), z=1 if side == "l" else 2)
    return p


# ----------------------------------------------------------------------------------------------------------- đạo cụ

def prop_letter(seed: int, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(190 * r), int(240 * r))
    k = ink * r
    sd = seed + 99
    paper = rotate(rounded_rect(28 * r, 20 * r, 164 * r, 214 * r, 6 * r), -6, 96 * r, 117 * r)
    cv.shape(paper, C["cream"], k * 0.9, sd)
    head_ = rotate([(40 * r, 34 * r), (150 * r, 34 * r), (150 * r, 54 * r), (40 * r, 54 * r)], -6, 96 * r, 117 * r)
    cv.fill(head_, C["red"])
    for j in range(6):
        y = (76 + j * 20) * r
        ln = rotate([(44 * r, y), ((150 - (28 if j % 3 == 2 else 0)) * r, y + 1 * r)], -6, 96 * r, 117 * r)
        cv.stroke(ln, k * 0.5, sd + 1 + j, color=INK_SOFT, taper=False)
    st = rotate(rounded_rect(96 * r, 160 * r, 156 * r, 196 * r, 4 * r), 12, 126 * r, 178 * r)
    cv.shape(st, C["cream"], k * 0.7, sd + 20, ink_color=C["red"])
    return Part("prop_letter", cv.image(), (96 * r, 60 * r), z=33)


def prop_phone(seed: int, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(110 * r), int(190 * r))
    k = ink * r
    sd = seed + 99
    body = rotate(rounded_rect(28 * r, 14 * r, 92 * r, 176 * r, 12 * r), -8, 60 * r, 95 * r)
    cv.shape(body, (38, 34, 44), k * 0.9, sd)
    screen = rotate(rounded_rect(36 * r, 28 * r, 84 * r, 160 * r, 6 * r), -8, 60 * r, 95 * r)
    cv.fill(screen, C["blue_light"])
    cv.fill(rotate(rounded_rect(44 * r, 40 * r, 76 * r, 70 * r, 4 * r), -8, 60 * r, 95 * r), C["cream"])
    for j in range(3):
        ln = rotate([(44 * r, (84 + j * 18) * r), ((76 - 10 * (j % 2)) * r, (84 + j * 18) * r)], -8, 60 * r, 95 * r)
        cv.stroke(ln, k * 0.45, sd + 1 + j, color=C["blue_dark"], taper=False)
    return Part("prop_phone", cv.image(), (60 * r, 110 * r), z=33)


def prop_coffee(seed: int, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(130 * r), int(150 * r))
    k = ink * r
    sd = seed + 99
    cup = [(30 * r, 44 * r), (100 * r, 44 * r), (90 * r, 138 * r), (40 * r, 138 * r)]
    cv.shape(cup, C["cream"], k * 0.9, sd)
    cv.fill([(30 * r, 44 * r), (44 * r, 44 * r), (50 * r, 138 * r), (40 * r, 138 * r)], C["cream_dark"])
    cv.shape([(34 * r, 70 * r), (96 * r, 70 * r), (92 * r, 104 * r), (38 * r, 104 * r)], C["hair_light"], k * 0.7, sd + 1)   # bao giấy
    cv.shape(rounded_rect(24 * r, 30 * r, 106 * r, 48 * r, 6 * r), C["hair"], k * 0.8, sd + 2)                                # nắp
    cv.fill(ellipse(65 * r, 30 * r, 40 * r, 6 * r), C["hair_light"])
    return Part("prop_coffee", cv.image(), (65 * r, 100 * r), z=33)


def prop_none(seed: int, res: float = 1.0, ink: float = INK_W) -> Part:
    from PIL import Image
    return Part("prop_none", Image.new("RGBA", (2, 2), (0, 0, 0, 0)), (1.0, 1.0), z=33)


PROPS = {"letter": prop_letter, "phone": prop_phone, "coffee": prop_coffee}

# 1.19.0 (job #56, 05/12): đạo cụ theo TƯ THẾ, không chỉ theo nhân vật. Dale / Haskett luôn cầm lá thư nên «my phone
# buzzed» (phone_ear) áp lá thư lên tai che nửa mặt, «wiped his forehead» (facepalm) và «think» đè lá thư lên mặt. Đo bằng
# mặt nạ (đầu ∩ đạo cụ / đầu, góc ba phần tư): lá thư che mặt 32 % ở facepalm, 21 % think, 16 % phone_ear; điện thoại của Maya
# ở phone_ear < 3 %. phone_ear -> điện thoại; facepalm / think (bàn tay đã chạm mặt) -> tay không.
POSE_PROP: dict[str, str] = {"phone_ear": "phone", "facepalm": "none", "think": "none"}


def prop_for(pose: str, default: str) -> str:
    """Đạo cụ cầm ở tư thế `pose` (kể cả biến thể ngồi sit_*): «none» = tay không; còn lại là đạo cụ riêng của nhân vật."""
    base = pose[4:] if pose.startswith("sit_") else pose
    return POSE_PROP.get(base, default)


# ----------------------------------------------------------------------------------------------------------- dựng

def build(look: Look, view: str = "front", res: float = 1.0, ink: float = INK_W, prop: bool = True) -> Character:
    v = VIEWS[view]
    ch = Character(f"{look.key}_{view}")
    ch.add("torso", torso(look, v, res, ink))
    for f in FACES:
        ch.add("head", head(look, f, v, res, ink), parent="torso", at="neck")
    for side in ("l", "r"):
        ch.add(f"arm_{side}_up", upper_arm(look, side, res, ink), parent="torso", at=f"shoulder_{side}")
        ch.add(f"arm_{side}_lo", forearm(look, side, res, ink), parent=f"arm_{side}_up", at="elbow")
        ch.add(f"hand_{side}", hand(look, side, res, ink), parent=f"arm_{side}_lo", at="wrist")
        ch.add(f"leg_{side}_up", thigh(look, side, res, ink), parent="torso", at=f"hip_{side}")
        ch.add(f"leg_{side}_lo", shin(look, side, res, ink), parent=f"leg_{side}_up", at="knee")
    if prop and look.prop:          # biến thể đầu tiên = đạo cụ riêng (mặc định); các biến thể khác chọn theo tư thế (prop_for)
        for kind in (look.prop, *(k for k in PROPS if k != look.prop)):
            ch.add("prop", PROPS[kind](look.seed, res, ink), parent="hand_r", at="grip")
        ch.add("prop", prop_none(look.seed, res, ink), parent="hand_r", at="grip")
    return ch


# Kho tư thế dùng chung (deg quanh pivot; chưa có = 0). Tay phải ở trước thân; `prop` gắn tay phải.
_LEGS = {"leg_l_up": 2, "leg_r_up": -2}
POSES: dict[str, dict[str, float]] = {
    "rest":        {"arm_l_up": 9, "arm_l_lo": 5, "arm_r_up": -9, "arm_r_lo": -5, **_LEGS},
    "hold_prop":   {"arm_l_up": 12, "arm_l_lo": 18, "arm_r_up": -4, "arm_r_lo": 118, "hand_r": 6, "prop": -8, **_LEGS},
    "prop_high":   {"arm_l_up": 14, "arm_l_lo": 22, "arm_r_up": -40, "arm_r_lo": 142, "hand_r": 4, "prop": -14, **_LEGS},
    "crumple":     {"arm_l_up": -8, "arm_l_lo": -128, "hand_l": -6, "arm_r_up": -10, "arm_r_lo": 140, "hand_r": 10, "prop": -20,
                    **_LEGS},
    "arms_out":    {"arm_l_up": 52, "arm_l_lo": 44, "arm_r_up": -50, "arm_r_lo": -42, "prop": 30, "leg_l_up": 4, "leg_r_up": -4},
    "point":       {"arm_l_up": 10, "arm_l_lo": 6, "arm_r_up": -96, "arm_r_lo": -8, "prop": 70, **_LEGS},
    "fist_up":     {"arm_l_up": 10, "arm_l_lo": 6, "arm_r_up": -150, "arm_r_lo": -40, "hand_r": -10, "prop": 120, **_LEGS},
    "walk_a":      {"arm_l_up": -18, "arm_l_lo": 10, "arm_r_up": 18, "arm_r_lo": -12, "prop": 60,
                    "leg_l_up": 22, "leg_l_lo": -30, "leg_r_up": -16, "leg_r_lo": 4},
    "walk_b":      {"arm_l_up": 18, "arm_l_lo": 6, "arm_r_up": -18, "arm_r_lo": -8, "prop": 60,
                    "leg_l_up": -16, "leg_l_lo": 4, "leg_r_up": 22, "leg_r_lo": -30},
    "cross_arms":  {"arm_l_up": -25, "arm_l_lo": -75, "hand_l": -30, "arm_r_up": 25, "arm_r_lo": 75, "hand_r": 30, "prop": 90,
                    **_LEGS},
    "facepalm":    {"arm_l_up": 10, "arm_l_lo": 6, "arm_r_up": -150, "arm_r_lo": -101, "hand_r": -30, "prop": 120, **_LEGS},
    "shrug":       {"arm_l_up": 30, "arm_l_lo": 95, "hand_l": 20, "arm_r_up": -30, "arm_r_lo": -95, "hand_r": -20, "prop": 40,
                    "head": 6, **_LEGS},
    "phone_ear":   {"arm_l_up": 10, "arm_l_lo": 6, "arm_r_up": -30, "arm_r_lo": -158, "hand_r": 0, "prop": -10, **_LEGS},
    "slam":        {"arm_l_up": 28, "arm_l_lo": -60, "hand_l": -10, "arm_r_up": -28, "arm_r_lo": 60, "hand_r": 10, "prop": 60,
                    **_LEGS},
    "hands_hips":  {"arm_l_up": 45, "arm_l_lo": -112, "hand_l": -40, "arm_r_up": -45, "arm_r_lo": 112, "hand_r": 40, "prop": 90,
                    **_LEGS},
    "think":       {"arm_l_up": 12, "arm_l_lo": -80, "hand_l": -30, "arm_r_up": -20, "arm_r_lo": 167, "hand_r": -20, "prop": 60,
                    **_LEGS},
    # ngồi (ghế / bàn / xe): đùi đưa ra trước (sang phải, hướng mặt), cẳng chân thả xuống; tay đặt lên bàn
    "sit":         {"arm_l_up": 14, "arm_l_lo": -70, "hand_l": -20, "arm_r_up": -14, "arm_r_lo": 70, "hand_r": 20, "prop": 60,
                    "leg_l_up": -78, "leg_l_lo": 76, "leg_r_up": -84, "leg_r_lo": 82},
    "sit_slump":   {"arm_l_up": 10, "arm_l_lo": -40, "arm_r_up": -10, "arm_r_lo": 40, "head": 10, "prop": 60,
                    "leg_l_up": -78, "leg_l_lo": 76, "leg_r_up": -84, "leg_r_lo": 82},
}
POSES["hold_letter"] = POSES["hold_prop"]           # tên cũ (C0)
POSES["letter_high"] = POSES["prop_high"]
# C2: biến thể ngồi của mọi tư thế tay (sit_point, sit_facepalm…): chân như `sit`, tay / đầu / đạo cụ như tư thế gốc
_SIT_LEGS = {k: v for k, v in POSES["sit"].items() if k.startswith("leg_")}
SIT_OF = {n: f"sit_{n}" for n in list(POSES) if not n.startswith("sit") and n not in ("hold_letter", "letter_high")}
for _n, _sn in SIT_OF.items():
    POSES[_sn] = {**POSES[_n], **_SIT_LEGS}
SIT_OF["sit"] = "sit"
SIT_OF["sit_slump"] = "sit_slump"
STAND_POSES = tuple(n for n in POSES if n not in ("hold_letter", "letter_high") and not n.startswith("sit"))
