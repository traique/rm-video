"""Căn hộ ban đêm: xa = tường + cửa sổ (trăng, thành phố) + khung ảnh + vệt đèn; giữa = sàn, thảm, ghế sofa, đèn cây, bàn
nhỏ; gần = mép bàn cà phê + cốc (làm mờ ở cận cảnh). Ánh sáng đêm: bảng cơ sở × lam; quanh đèn × cá hồi; quầng trăng là
gradient duy nhất."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.ink import Canvas
from rmvideo.cel.sets import LAMP, NIGHT, Layer, mul
from rmvideo.cel.sets.room import Mark
from rmvideo.cel.shapes import ellipse, rounded_rect

SEED = 3100
DESC_EN = "Dale's apartment at night: lamp on, moon and city lights through the window, blue sofa, coffee table with a letter"
LIGHT = (0.97, 0.84, 0.80)                      # ánh đèn đêm phủ lên nhân vật
MARKS = {
    "left": Mark(300, 1200),
    "right": Mark(800, 1190, flip=True),
    "sofa": Mark(260, 1250, sit=True),
}


def far(res: float = 1.0, ink: float = INK_W) -> Layer:
    r = res
    w, h = int(1500 * r), int(2300 * r)
    cv = Canvas(w, h, ss=2)
    k = ink * r
    ox, oy = (w - 1080 * r) / 2, (h - 1920 * r) / 2          # gốc thế giới trong lớp

    def P(x: float, y: float) -> tuple[float, float]:
        return (ox + x * r, oy + y * r)

    wall = mul(C["cream"], NIGHT)
    cv.fill([(0, 0), (w, 0), (w, h), (0, h)], wall)
    # vệt đèn cây trên tường (phải), cạnh cứng
    pool = [P(640, 540), P(1300, 300), P(1300, 1500), P(700, 1500), P(600, 1100)]
    cv.fill(pool, mul(C["cream"], LAMP))
    # ván chân tường
    cv.shape([P(-300, 1470), P(1400, 1470), P(1400, 1500), P(-300, 1500)], mul(C["cream_dark"], NIGHT), k * 0.8, SEED + 1)
    # cửa sổ
    fx0, fy0, fx1, fy1 = 200, 300, 820, 1020
    cv.shape(rounded_rect(*P(fx0 - 22, fy0 - 22), *P(fx1 + 22, fy1 + 22), 6 * r), mul(C["cream_dark"], NIGHT), k, SEED + 2)
    cv.fill(rounded_rect(*P(fx0, fy0), *P(fx1, fy1), 3 * r), (26, 38, 74))
    sky_pts = [(0.12, 0.10), (0.30, 0.22), (0.52, 0.08), (0.74, 0.30), (0.88, 0.14), (0.44, 0.38), (0.66, 0.52), (0.20, 0.46)]
    for sx, sy in sky_pts:
        cv.dot(*P(fx0 + (fx1 - fx0) * sx, fy0 + (fy1 - fy0) * sy), 2.6 * r, C["cream"])
    mx, my = P(fx0 + 470, fy0 + 150)
    cv.glow(mx, my, 62 * r, C["cream"], blur=38 * r, alpha=130)
    cv.shape(ellipse(mx, my, 62 * r, 62 * r), (250, 240, 205), k * 0.6, SEED + 3)
    cv.dot(mx + 18 * r, my + 12 * r, 9 * r, (228, 216, 178))
    cv.dot(mx - 24 * r, my + 20 * r, 6 * r, (228, 216, 178))
    # thành phố
    city = (18, 26, 52)
    xs = [fx0, fx0 + 70, fx0 + 70, fx0 + 150, fx0 + 150, fx0 + 230, fx0 + 230, fx0 + 290, fx0 + 290, fx0 + 380, fx0 + 380,
          fx0 + 450, fx0 + 450, fx0 + 540, fx0 + 540, fx1]
    ys = [fy1, fy1, fy1 - 230, fy1 - 230, fy1 - 330, fy1 - 330, fy1 - 180, fy1 - 180, fy1 - 420, fy1 - 420, fy1 - 260,
          fy1 - 260, fy1 - 340, fy1 - 340, fy1 - 150, fy1 - 150]
    cv.fill([P(x, y) for x, y in zip(xs, ys)] + [P(fx1, fy1)], city)
    for j, (wx, wy) in enumerate(((80, 160), (110, 200), (170, 280), (250, 120), (310, 300), (400, 200), (420, 260),
                                  (470, 300), (560, 100), (590, 130))):
        cv.fill(rounded_rect(*P(fx0 + wx, fy1 - wy), *P(fx0 + wx + 14, fy1 - wy + 18), 2 * r),
                C["yellow"] if j % 3 else C["cream"])
    # thanh cửa sổ
    cv.shape([P(fx0 + 300, fy0), P(fx0 + 318, fy0), P(fx0 + 318, fy1), P(fx0 + 300, fy1)], mul(C["cream_dark"], NIGHT), k * 0.8,
             SEED + 4)
    cv.shape([P(fx0, fy0 + 350), P(fx1, fy0 + 350), P(fx1, fy0 + 366), P(fx0, fy0 + 366)], mul(C["cream_dark"], NIGHT), k * 0.8,
             SEED + 5)
    # khung ảnh bên phải (trong vệt đèn)
    cv.shape(rounded_rect(*P(900, 560), *P(1080, 780), 4 * r), mul(C["hair_light"], LAMP), k, SEED + 6)
    cv.fill(rounded_rect(*P(918, 578), *P(1062, 762), 2 * r), mul(C["blue_light"], LAMP))
    cv.fill(ellipse(*P(990, 690), 46 * r, 28 * r), mul(C["blue"], LAMP))
    cv.fill(ellipse(*P(970, 640), 20 * r, 20 * r), mul(C["yellow"], LAMP))
    return Layer("far", cv.image(), 0.62)


def mid(res: float = 1.0, ink: float = INK_W) -> Layer:
    r = res
    w, h = int(1400 * r), int(2200 * r)
    cv = Canvas(w, h, ss=2)
    k = ink * r
    ox, oy = (w - 1080 * r) / 2, (h - 1920 * r) / 2

    def P(x: float, y: float) -> tuple[float, float]:
        return (ox + x * r, oy + y * r)

    # sàn gỗ
    floor = mul(C["skin_dark"], NIGHT)
    cv.fill([P(-400, 1480), P(1500, 1480), P(1500, 2300), P(-400, 2300)], floor)
    cv.fill([P(620, 1480), P(1500, 1480), P(1500, 2300), P(900, 2300)], mul(C["skin_dark"], LAMP))      # sáng gần đèn
    for j in range(7):
        y = 1480 + j * 110
        cv.stroke([P(-400, y), P(1500, y + 6)], k * 0.5, SEED + 10 + j, color=(60, 36, 28), taper=False)
    # thảm
    cv.shape(ellipse(*P(520, 1760), 420 * r, 150 * r), mul(C["red_dark"], NIGHT), k * 0.8, SEED + 20)
    cv.fill(ellipse(*P(520, 1760), 340 * r, 110 * r), mul(C["red"], NIGHT))
    # sofa (trái)
    sofa = mul(C["blue"], NIGHT)
    sofa_d = mul(C["blue_dark"], NIGHT)
    cv.shape(rounded_rect(*P(40, 1050), *P(520, 1200), 36 * r), sofa_d, k, SEED + 21)                  # lưng
    cv.shape(rounded_rect(*P(40, 1180), *P(520, 1480), 30 * r), sofa, k, SEED + 22)                    # thân
    cv.shape(rounded_rect(*P(70, 1210), *P(290, 1330), 24 * r), mul(C["blue_light"], NIGHT), k * 0.8, SEED + 23)
    cv.shape(rounded_rect(*P(290, 1210), *P(500, 1330), 24 * r), mul(C["blue_light"], NIGHT), k * 0.8, SEED + 24)
    cv.shape(rounded_rect(*P(20, 1300), *P(90, 1480), 26 * r), sofa_d, k, SEED + 25)                   # tay vịn
    cv.shape(rounded_rect(*P(470, 1300), *P(540, 1480), 26 * r), sofa_d, k, SEED + 26)
    cv.shape(ellipse(*P(200, 1120), 70 * r, 50 * r), mul(C["yellow"], NIGHT), k * 0.8, SEED + 27)       # gối
    # đèn cây (phải) + bàn nhỏ
    cv.shape(rounded_rect(*P(830, 1380), *P(990, 1480), 10 * r), mul(C["hair_light"], LAMP), k, SEED + 30)
    cv.shape([P(900, 1380), P(916, 1380), P(916, 1040), P(900, 1040)], (40, 30, 26), k * 0.8, SEED + 31)
    cv.shape([P(818, 1060), P(998, 1060), P(970, 930), P(846, 930)], C["yellow"], k, SEED + 32)          # chụp đèn (đang sáng)
    cv.fill([P(836, 1040), P(980, 1040), P(958, 950), P(858, 950)], (250, 232, 150))
    cv.shape(ellipse(*P(908, 1478), 60 * r, 14 * r), (40, 30, 26), k * 0.8, SEED + 33)
    return Layer("mid", cv.image(), 1.0)


def near(res: float = 1.0, ink: float = INK_W) -> Layer:
    r = res
    w, h = int(1400 * r), int(2200 * r)
    cv = Canvas(w, h, ss=2)
    k = ink * r
    ox, oy = (w - 1080 * r) / 2, (h - 1920 * r) / 2

    def P(x: float, y: float) -> tuple[float, float]:
        return (ox + x * r, oy + y * r)

    wood = mul(C["skin_dark"], LAMP)
    cv.shape(rounded_rect(*P(-60, 1660), *P(1140, 1760), 14 * r), wood, k * 1.2, SEED + 40)              # mặt bàn cà phê
    cv.fill([P(-60, 1740), P(1140, 1740), P(1140, 1760), P(-60, 1760)], mul(C["hair_light"], LAMP))
    cv.shape(rounded_rect(*P(60, 1760), *P(120, 2000), 8 * r), mul(C["hair"], LAMP), k, SEED + 41)       # chân bàn
    cv.shape(rounded_rect(*P(960, 1760), *P(1020, 2000), 8 * r), mul(C["hair"], LAMP), k, SEED + 42)
    cv.shape(rounded_rect(*P(250, 1560), *P(340, 1670), 10 * r), mul(C["cream"], LAMP), k * 1.1, SEED + 43)   # cốc
    cv.stroke(ellipse(*P(352, 1610), 22 * r, 26 * r, start=-1.4, end=1.4), k * 1.1, SEED + 44)
    cv.fill(ellipse(*P(295, 1562), 42 * r, 9 * r), (120, 80, 60))
    cv.shape(rounded_rect(*P(640, 1600), *P(880, 1668), 4 * r), mul(C["cream"], LAMP), k, SEED + 45)        # phong bì
    cv.stroke([P(640, 1600), P(760, 1646), P(880, 1600)], k * 0.9, SEED + 46)
    cv.fill(rounded_rect(*P(820, 1610), *P(862, 1640), 3 * r), C["red"])
    return Layer("near", cv.image(), 1.35)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return [far(res, ink), mid(res, ink), near(res, ink)]
