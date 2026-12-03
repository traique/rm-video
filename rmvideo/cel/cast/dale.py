"""Dale — người kể chuyện (nam, đầu 30, mặt hơi mệt, áo sơ mi lam, cà vạt đỏ). Đầu to, ngũ quan nhỏ; bọng mắt nhẹ bằng
nét #4d140a; tóc nâu sẫm có chỏm. Toàn bộ là toạ độ + màu bảng cơ sở; không file ảnh.

Bộ phận (slot): torso (gốc, pivot = giữa hông), head × 5 biểu cảm, arm_l_up / arm_l_lo / hand_l (sau thân), arm_r_up /
arm_r_lo / hand_r (trước thân), leg_l / leg_r, letter (đạo cụ gắn tay phải). Góc: dương = kim đồng hồ."""
from __future__ import annotations

import math

from PIL import Image

from rmvideo.cel import INK, INK_SOFT, INK_W, PALETTE as C
from rmvideo.cel.cast import FACES, VIEWS
from rmvideo.cel.ink import Canvas
from rmvideo.cel.rig import Character, Part
from rmvideo.cel.shapes import bezier, capsule, ellipse, rotate, rounded_rect, scale, superellipse, translate, wave

Pt = tuple[float, float]
SEED = 1100            # seed gốc: (nhân vật, bộ phận) -> seed cố định -> nét không nhấp nháy giữa các khung


def _head_outline(cx: float, cy: float, rx: float, ry: float, v: float, n: int = 72) -> list[Pt]:
    """Đầu: ellipse hơi thon ở hàm; nhìn nghiêng thêm sống mũi ở mép phải (v = 0 trước, 0.5 ba phần tư, 1 ngang)."""
    out = []
    for i in range(n):
        th = math.tau * i / n
        c, s = math.cos(th), math.sin(th)
        jaw = 1.0 - (0.13 - 0.05 * v) * max(0.0, s)       # nửa dưới (y xuống) hẹp hơn (nhìn ngang: bớt, kẻo cằm nhọn)
        x = cx + rx * c * jaw
        y = cy + ry * s
        if v > 0 and c > 0:                                 # mũi nhô ở mép phải, quanh th ≈ 0.18 rad (hơi dưới giữa)
            bump = v * 0.24 * rx * math.exp(-((th - 0.12) / 0.13) ** 2) if th < math.pi / 2 else 0.0
            # th gần 2π cũng là mép phải phía trên (không nhô)
            x += bump
        if v > 0 and c < 0:                                 # gáy tròn hơn khi nhìn nghiêng
            x -= v * 0.06 * rx * max(0.0, -c)
        out.append((x, y))
    return out


def _band(outline: list[Pt], i0: int, i1: int, inset: float, cx: float, cy: float) -> list[Pt]:
    """Dải bóng cạnh cứng dọc theo một đoạn outline (chỉ số i0..i1, vòng), co vào trong `inset` px ở cạnh trong."""
    n = len(outline)
    idx = [(i0 + k) % n for k in range((i1 - i0) % n + 1)]
    outer = [outline[i] for i in idx]
    inner = []
    for x, y in reversed(outer):
        d = math.hypot(x - cx, y - cy) or 1.0
        inner.append((x - (x - cx) / d * inset, y - (y - cy) / d * inset))
    return outer + inner


def head(face: str, view: float, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    W_, H_ = int(400 * r), int(450 * r)
    cv = Canvas(W_, H_)
    cx, cy, rx, ry = 200 * r, 215 * r, 150 * r, 165 * r
    k = ink * r
    sd = SEED + 10
    shift = view * 0.26 * rx
    outline = _head_outline(cx, cy, rx, ry, view)
    # tai (trước: hai tai; nghiêng: tai xa phía trái; ngang: tai nằm trong mặt)
    ear_y = cy + 0.03 * ry
    ears = []
    if view < 0.25:
        ears = [(cx - rx * 0.98, ear_y), (cx + rx * 0.98, ear_y)]
    elif view < 0.75:
        ears = [(cx - rx * 0.96, ear_y)]
    else:
        ears = [(cx - rx * 0.30, ear_y)]
    for ex, ey in ears:
        e = ellipse(ex, ey, 22 * r, 34 * r)
        cv.shape(e, C["skin"], k, sd + 1)
        cv.stroke(ellipse(ex, ey + 2 * r, 10 * r, 16 * r, start=-1.2, end=1.6), k * 0.6, sd + 2, color=INK_SOFT)
    # mặt
    cv.shape(outline, C["skin"], None)
    n = len(outline)
    cv.fill(_band(outline, int(n * 0.30), int(n * 0.70), 34 * r, cx, cy), C["skin_dark"])           # bóng dưới cằm
    if view > 0.25:
        cv.fill(_band(outline, int(n * 0.62), int(n * 0.88), 22 * r, cx, cy), C["skin_dark"])       # bóng má xa
    # mắt
    eye_y = cy - 0.05 * ry
    if view < 0.75:
        spacing = 0.40 * rx * (1 - 0.32 * view)
        eyes = [(cx + shift - spacing, 1 - 0.55 * view, "far"), (cx + shift + spacing, 1 + 0.04 * view, "near")]
    else:
        eyes = [(cx + 0.50 * rx, 0.78, "near")]
    for ex, wsc, _side in eyes:
        exr, eyr = 27 * r * wsc, 23 * r
        if face == "blink":
            cv.stroke([(ex - exr, eye_y + 2 * r), (ex, eye_y + 9 * r), (ex + exr, eye_y + 2 * r)], k * 0.9, sd + 3)
        else:
            open_ = {"surprised": 1.25, "angry": 0.62, "smile": 0.72}.get(face, 1.0)
            cv.shape(ellipse(ex, eye_y, exr, eyr * open_), C["cream"], k * 0.8, sd + 4)
            px, py = ex + 2 * r * (1 - view), eye_y + 3 * r * open_
            cv.dot(px, py, 10.5 * r * open_ ** 0.5, INK)
            cv.dot(px - 3.5 * r, py - 3.5 * r, 3.2 * r, C["skin_light"])
            if face == "smile":                                                      # mí dưới cong lên khi cười
                cv.stroke([(ex - exr, eye_y + 8 * r), (ex, eye_y + 16 * r), (ex + exr, eye_y + 8 * r)], k * 0.7, sd + 5)
        cv.stroke([(ex - 17 * r, eye_y + 23 * r), (ex, eye_y + 28 * r), (ex + 17 * r, eye_y + 23 * r)], k * 0.5, sd + 6,
                  color=INK_SOFT)                                                     # bọng mắt nhẹ
        # lông mày
        by = eye_y - 40 * r
        inner = 1 if ex >= cx + shift else -1                                          # phía trong (gần mũi)
        if face == "angry":                                                            # hạ thấp, dốc vào trong
            pts = [(ex - inner * 30 * r, by + 30 * r), (ex, by + 14 * r), (ex + inner * 26 * r, by + 2 * r)]
        elif face == "surprised":
            pts = [(ex - 30 * r, by - 14 * r), (ex, by - 26 * r), (ex + 30 * r, by - 14 * r)]
        elif face == "smile":
            pts = [(ex - 30 * r, by - 4 * r), (ex, by - 12 * r), (ex + 30 * r, by - 4 * r)]
        else:
            pts = [(ex - 30 * r, by), (ex, by - 6 * r), (ex + 30 * r, by + 1 * r)]
        cv.stroke(pts, k * 1.9, sd + 7 + inner, color=C["hair"])
    # mũi
    nx = cx + shift + (0.30 * rx * view if view < 0.75 else 0.0)
    ny = cy + 0.10 * ry
    if view < 0.75:
        cv.stroke([(nx - 2 * r, ny - 6 * r), (nx + 9 * r, ny + 14 * r), (nx - 8 * r, ny + 17 * r)], k * 0.85, sd + 9)
    else:
        cv.stroke([(cx + rx * 1.02, ny + 16 * r), (cx + rx * 0.92, ny + 20 * r)], k * 0.8, sd + 9)         # cánh mũi
    # miệng
    mx, my = cx + shift * 0.9 + (0.25 * rx if view >= 0.75 else 0.0), cy + 0.42 * ry
    if face == "smile":
        arc_ = bezier((mx - 46 * r, my - 8 * r), (mx - 20 * r, my + 26 * r), (mx + 20 * r, my + 26 * r), (mx + 46 * r, my - 10 * r))
        cv.fill(arc_ + [(mx + 40 * r, my - 6 * r), (mx - 40 * r, my - 5 * r)], C["cream"])              # răng
        cv.stroke(arc_, k, sd + 11)
        cv.stroke([(mx - 40 * r, my - 5 * r), (mx + 40 * r, my - 6 * r)], k * 0.6, sd + 12, color=INK_SOFT)
        for bx in (mx - 70 * r, mx + 70 * r):
            cv.fill(ellipse(bx, my - 26 * r, 17 * r, 10 * r), (236, 170, 150, 255))                      # ửng má
    elif face == "angry":
        cv.stroke(bezier((mx - 40 * r, my + 10 * r), (mx - 14 * r, my - 12 * r), (mx + 14 * r, my - 12 * r), (mx + 40 * r, my + 8 * r)),
                  k * 1.1, sd + 11)
        cv.stroke([(mx - 16 * r, my + 1 * r), (mx + 16 * r, my)], k * 0.6, sd + 12, color=INK_SOFT)    # răng nghiến
    elif face == "surprised":
        o = ellipse(mx, my + 6 * r, 24 * r, 32 * r)
        cv.shape(o, C["red_dark"], k * 0.9, sd + 11)
        cv.fill(ellipse(mx, my - 22 * r, 16 * r, 7 * r), C["cream"])                                     # răng trên
    else:
        cv.stroke(bezier((mx - 32 * r, my - 2 * r), (mx - 10 * r, my + 6 * r), (mx + 10 * r, my + 6 * r), (mx + 32 * r, my - 4 * r)),
                  k * 0.9, sd + 11)
    # tóc: mũ tóc trên nửa đầu + mép lượn sóng + chỏm
    top = [p for i, p in enumerate(outline) if math.pi * 1.10 <= math.tau * i / n <= math.tau * 0.95]
    cap = scale(top, 1.035, 1.06, cx, cy - 0.02 * ry)
    cap = translate(cap, -0.10 * rx * view, 0)
    fringe_y = cy - 0.50 * ry
    x_r, x_l = cap[-1][0] + 2 * r, cap[0][0] - 2 * r
    fr = wave(x_r, x_l, fringe_y, 11 * r, 4, phase=0.4)
    hair = cap + fr
    qx = -0.1 * rx * view                                                                            # chỏm thấp, liền mũ tóc
    tuft = [(cx - 10 * r + qx, cy - ry * 0.98), (cx + 24 * r + qx, cy - ry * 1.11), (cx + 62 * r + qx, cy - ry * 1.14),
            (cx + 100 * r + qx, cy - ry * 1.05), (cx + 104 * r + qx, cy - ry * 0.96)]
    cv.shape(tuft, C["hair"], k, sd + 14)
    cv.shape(hair, C["hair"], k, sd + 13)
    shine = [(cx - 92 * r, cy - 0.86 * ry), (cx - 40 * r, cy - 1.0 * ry), (cx + 10 * r, cy - 1.02 * ry),
             (cx - 30 * r, cy - 0.94 * ry), (cx - 80 * r, cy - 0.78 * ry)]
    cv.fill(translate(shine, -0.1 * rx * view, 0), C["hair_light"])                                       # vệt sáng
    for j, (dx, dy) in enumerate(((-60, -20), (-20, -40), (30, -34))):
        x0, y0 = cx + dx * r, cy - 0.78 * ry + dy * r
        cv.stroke([(x0, y0), (x0 + 18 * r, y0 + 32 * r), (x0 + 10 * r, y0 + 62 * r)], k * 0.5, sd + 20 + j, color=INK_SOFT)
    # viền mặt (sau tóc để tóc đè lên trán nhưng viền cằm / má vẫn rõ)
    cv.stroke(outline, k * 1.05, sd, closed=True)
    pivot = (cx, cy + ry * 0.97)
    return Part(f"head_{face}", cv.image(), pivot, z=20)


def torso(view: float, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(340 * r), int(360 * r))
    k = ink * r
    sd = SEED + 40
    sx = 1.0 - 0.10 * view
    cx = 170 * r

    def X(x: float) -> float:
        return cx + (x * r - cx) * sx

    # cổ (trong bóng)
    cv.shape([(X(146), 0), (X(194), 0), (X(196), 84 * r), (X(144), 84 * r)], C["skin_dark"], k * 0.8, sd + 1)
    # áo
    body = (bezier((X(28), 118 * r), (X(28), 80 * r), (X(50), 70 * r), (X(84), 66 * r)) + [(X(256), 66 * r)]
            + bezier((X(256), 66 * r), (X(290), 70 * r), (X(312), 80 * r), (X(312), 118 * r)) + [(X(306), 352 * r), (X(34), 352 * r)])
    cv.shape(body, C["blue"], None)
    cv.fill([(X(28), 118 * r), (X(34), 352 * r), (X(96), 352 * r), (X(92), 96 * r), (X(60), 72 * r)], C["blue_dark"])   # bóng trái
    cv.fill([(X(118), 70 * r), (X(222), 70 * r), (X(222), 96 * r), (X(118), 96 * r)], C["blue_dark"])                # bóng dưới cổ áo
    # cổ áo + cà vạt
    tx = 14 * r * view
    cv.fill([(X(116), 46 * r), (X(224), 46 * r), (X(226), 70 * r), (X(114), 70 * r)], C["cream"])
    cv.shape([(X(118), 60 * r), (X(170) + tx, 100 * r), (X(126), 112 * r)], C["cream"], k * 0.8, sd + 2)
    cv.shape([(X(222), 60 * r), (X(170) + tx, 100 * r), (X(214), 112 * r)], C["cream"], k * 0.8, sd + 3)
    knot = [(X(158) + tx, 94 * r), (X(182) + tx, 94 * r), (X(187) + tx, 110 * r), (X(153) + tx, 110 * r)]
    blade = [(X(160) + tx, 110 * r), (X(180) + tx, 110 * r), (X(191) + tx, 250 * r), (X(170) + tx, 270 * r), (X(149) + tx, 250 * r)]
    cv.shape(blade, C["red"], k * 0.9, sd + 4)
    cv.fill([(X(160) + tx, 110 * r), (X(166) + tx, 110 * r), (X(156) + tx, 250 * r), (X(149) + tx, 250 * r)], C["red_dark"])
    cv.shape(knot, C["red"], k * 0.9, sd + 5)
    # thắt lưng
    cv.shape([(X(34), 330 * r), (X(306), 330 * r), (X(306), 352 * r), (X(34), 352 * r)], C["hair"], k * 0.8, sd + 6)
    cv.shape(rounded_rect(X(156) + tx, 331 * r, X(184) + tx, 351 * r, 4 * r), C["yellow"], k * 0.6, sd + 7)
    cv.stroke(body, k, sd, closed=True)
    # nếp áo
    cv.stroke([(X(100), 140 * r), (X(104), 200 * r), (X(98), 260 * r)], k * 0.35, sd + 8, color=INK_SOFT)
    p = Part("torso", cv.image(), (cx, 352 * r), z=10)
    p.attach = {"neck": (X(170), 62 * r), "shoulder_l": (X(70), 104 * r), "shoulder_r": (X(270), 104 * r),
                "hip_l": (X(104), 346 * r), "hip_r": (X(236), 346 * r)}
    return p


def upper_arm(side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(100 * r), int(210 * r))
    k = ink * r
    sd = SEED + (60 if side == "l" else 70)
    cap = capsule(50 * r, 105 * r, 62 * r, 190 * r)
    cv.shape(cap, C["blue"], None)
    cv.fill(scale(cap, 0.38, 0.97, 19 * r, 105 * r), C["blue_dark"])
    cv.stroke(cap, k, sd, closed=True)
    p = Part(f"arm_{side}_up", cv.image(), (50 * r, 32 * r), z=3 if side == "l" else 30)
    p.attach = {"elbow": (50 * r, 184 * r)}
    return p


def forearm(side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(90 * r), int(200 * r))
    k = ink * r
    sd = SEED + (62 if side == "l" else 72)
    cap = capsule(45 * r, 100 * r, 54 * r, 180 * r)
    cv.shape(cap, C["blue"], None)
    cv.fill(scale(cap, 0.36, 0.97, 18 * r, 100 * r), C["blue_dark"])
    cv.stroke(cap, k, sd, closed=True)
    cv.shape(rounded_rect(20 * r, 152 * r, 70 * r, 188 * r, 8 * r), C["cream"], k * 0.8, sd + 1)        # cổ tay áo
    p = Part(f"arm_{side}_lo", cv.image(), (45 * r, 30 * r), z=4 if side == "l" else 31)
    p.attach = {"wrist": (45 * r, 180 * r)}
    return p


def hand(side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(110 * r), int(125 * r))
    k = ink * r
    sd = SEED + (64 if side == "l" else 74)
    for j, (fx, fy, ang) in enumerate(((34, 90, 8), (50, 96, 3), (66, 96, -3), (80, 88, -9))):
        f = rotate(capsule(fx * r, fy * r, 22 * r, 50 * r), ang, fx * r, fy * r - 20 * r)
        cv.shape(f, C["skin"], k * 0.8, sd + 1 + j)
    th = rotate(capsule(24 * r, 60 * r, 22 * r, 46 * r), 38, 24 * r, 42 * r)
    cv.shape(th, C["skin"], k * 0.8, sd + 5)
    palm = ellipse(56 * r, 56 * r, 34 * r, 38 * r)
    cv.fill(palm, C["skin"])
    cv.fill(_band(palm, 12, 30, 12 * r, 56 * r, 56 * r), C["skin_dark"])
    cv.stroke(ellipse(56 * r, 56 * r, 34 * r, 38 * r, n=48, start=math.pi * 0.95, end=math.tau * 1.02), k * 0.95, sd, taper=True)
    cv.stroke([(28 * r, 82 * r), (56 * r, 90 * r), (84 * r, 80 * r)], k * 0.45, sd + 6, color=INK_SOFT)      # đốt ngón
    p = Part(f"hand_{side}", cv.image(), (56 * r, 16 * r), z=5 if side == "l" else 32)
    p.attach = {"grip": (56 * r, 72 * r)}
    return p


def leg(side: str, res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(130 * r), int(360 * r))
    k = ink * r
    sd = SEED + (80 if side == "l" else 90)
    shoe = superellipse(70 * r, 322 * r, 50 * r, 24 * r, p=3.2)
    cv.shape(shoe, C["hair"], k, sd + 2)
    cv.fill([(22 * r, 332 * r), (118 * r, 332 * r), (118 * r, 342 * r), (22 * r, 342 * r)], C["hair_light"])
    cap = capsule(60 * r, 160 * r, 78 * r, 300 * r)
    cv.shape(cap, C["blue_dark"], None)
    cv.fill(scale(cap, 0.34, 0.98, 21 * r, 160 * r), (22, 44, 68, 255))
    cv.stroke(cap, k, sd, closed=True)
    cv.stroke([(60 * r, 60 * r), (64 * r, 150 * r), (58 * r, 240 * r)], k * 0.35, sd + 3, color=INK_SOFT)      # ly quần
    return Part(f"leg_{side}", cv.image(), (60 * r, 28 * r), z=1 if side == "l" else 2)


def letter(res: float = 1.0, ink: float = INK_W) -> Part:
    r = res
    cv = Canvas(int(190 * r), int(240 * r))
    k = ink * r
    sd = SEED + 99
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
    return Part("letter", cv.image(), (96 * r, 60 * r), z=33)


def build(view: str = "front", res: float = 1.0, ink: float = INK_W, prop: bool = True) -> Character:
    v = VIEWS[view]
    ch = Character(f"dale_{view}")
    ch.add("torso", torso(v, res, ink))
    for f in FACES:
        ch.add("head", head(f, v, res, ink), parent="torso", at="neck")
    for side in ("l", "r"):
        ch.add(f"arm_{side}_up", upper_arm(side, res, ink), parent="torso", at=f"shoulder_{side}")
        ch.add(f"arm_{side}_lo", forearm(side, res, ink), parent=f"arm_{side}_up", at="elbow")
        ch.add(f"hand_{side}", hand(side, res, ink), parent=f"arm_{side}_lo", at="wrist")
        ch.add(f"leg_{side}", leg(side, res, ink), parent="torso", at=f"hip_{side}")
    if prop:
        ch.add("letter", letter(res, ink), parent="hand_r", at="grip")
    return ch


# Kho tư thế (deg quanh pivot; chưa có = 0). Tay phải ở trước thân.
POSES: dict[str, dict[str, float]] = {
    "rest":        {"arm_l_up": 9, "arm_l_lo": 5, "arm_r_up": -9, "arm_r_lo": -5, "leg_l": 2, "leg_r": -2},
    "hold_letter": {"arm_l_up": 12, "arm_l_lo": 18, "arm_r_up": -4, "arm_r_lo": 118, "hand_r": 6, "letter": -8,
                    "leg_l": 2, "leg_r": -2},
    "letter_high": {"arm_l_up": 14, "arm_l_lo": 22, "arm_r_up": -40, "arm_r_lo": 142, "hand_r": 4, "letter": -14,
                    "leg_l": 2, "leg_r": -2},
    "crumple":     {"arm_l_up": -8, "arm_l_lo": -128, "hand_l": -6, "arm_r_up": -10, "arm_r_lo": 140, "hand_r": 10,
                    "letter": -20, "leg_l": 2, "leg_r": -2},
    "arms_out":    {"arm_l_up": 52, "arm_l_lo": 44, "arm_r_up": -50, "arm_r_lo": -42, "letter": 30, "leg_l": 4, "leg_r": -4},
    "point":       {"arm_l_up": 10, "arm_l_lo": 6, "arm_r_up": -96, "arm_r_lo": -8, "letter": 70, "leg_l": 2, "leg_r": -2},
    "fist_up":     {"arm_l_up": 10, "arm_l_lo": 6, "arm_r_up": -150, "arm_r_lo": -40, "hand_r": -10, "letter": 120,
                    "leg_l": 2, "leg_r": -2},
    "walk_a":      {"arm_l_up": -18, "arm_l_lo": 10, "arm_r_up": 18, "arm_r_lo": -12, "leg_l": 16, "leg_r": -14, "letter": 60},
    "walk_b":      {"arm_l_up": 18, "arm_l_lo": 6, "arm_r_up": -18, "arm_r_lo": -8, "leg_l": -14, "leg_r": 16, "letter": 60},
}


def part_image(part: Part) -> Image.Image:
    return part.image
