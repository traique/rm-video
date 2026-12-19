"""Bộ dựng phòng tham số (C1b): một bối cảnh = `Room` (tường / sàn / ánh sáng / điểm đứng) + danh sách đạo cụ cho ba lớp
parallax. Đạo cụ là hàm vẽ polygon ở toạ độ thế giới (khung 1080×1920 ở zoom 1, sàn ở y = FLOOR); mỗi tệp bối cảnh chỉ
còn là một bảng kê. Ánh sáng theo thời điểm = nhân (multiply) lên bảng màu cơ sở, tính một lần khi dựng lớp (prompt 5.2).

`MARKS` của mỗi bối cảnh đặt tên điểm đứng / ngồi để kịch bản (C2) gọi bằng tên thay vì toạ độ: Mark(x, y, sit, view, flip)
với (x, y) là điểm hông của rig."""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.ink import Canvas
from rmvideo.cel.sets import Layer, mul
from rmvideo.cel.shapes import ellipse, rounded_rect

Pt = tuple[float, float]
Color = tuple[int, int, int]
Light = tuple[float, float, float]

FLOOR = 1480                      # đường sàn thế giới (chân nhân vật đứng ở đây)
STAND_Y = 1180                    # điểm hông khi đứng
SIT_Y = 1270                      # điểm hông khi ngồi ghế thường (đùi gập, ống chân chạm sàn)

DAY = (1.00, 0.98, 0.94)
OFFICE = (0.93, 0.97, 1.00)       # đèn huỳnh quang: hơi lạnh
DINER = (1.00, 0.90, 0.76)        # đèn vàng quán ăn
DUSK = (0.96, 0.82, 0.74)
NEON = (0.90, 0.92, 1.00)
NONE: Light = (1.0, 1.0, 1.0)


@dataclass(frozen=True)
class Mark:
    x: float
    y: float
    sit: bool = False
    view: str = "three_quarter"
    flip: bool = False            # True: quay sang trái
    pose: str = ""                # tư thế mặc định ("" -> sit nếu ngồi, rest nếu đứng)

    @property
    def default_pose(self) -> str:
        return self.pose or ("sit" if self.sit else "rest")


class Ctx:
    """Mặt vẽ của một lớp + đổi toạ độ thế giới -> lớp + ánh sáng."""

    def __init__(self, w: int, h: int, res: float, ink: float, seed: int, light: Light):
        self.cv = Canvas(int(w * res), int(h * res), ss=2)
        self.r = res
        self.k = ink * res
        self.seed = seed
        self.light = light
        self.ox, self.oy = (w * res - 1080 * res) / 2, (h * res - 1920 * res) / 2

    def P(self, x: float, y: float) -> Pt:
        return (self.ox + x * self.r, self.oy + y * self.r)

    def poly(self, pts: list[Pt]) -> list[Pt]:
        return [self.P(x, y) for x, y in pts]

    def rect(self, x0: float, y0: float, x1: float, y1: float, rad: float = 0.0) -> list[Pt]:
        if rad <= 0:
            return self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        return rounded_rect(*self.P(x0, y0), *self.P(x1, y1), rad * self.r)

    def ell(self, cx: float, cy: float, rx: float, ry: float, **kw: float) -> list[Pt]:
        return ellipse(*self.P(cx, cy), rx * self.r, ry * self.r, **kw)      # type: ignore[arg-type]

    def c(self, color: Color, light: Light | None = None) -> Color:
        return mul(color, self.light if light is None else light)

    def shape(self, poly: list[Pt], color: Color, ink: float = 1.0, lit: bool = True) -> None:
        self.seed += 1
        self.cv.shape(poly, self.c(color) if lit else color, self.k * ink if ink else None, self.seed)

    def fill(self, poly: list[Pt], color: Color, lit: bool = True) -> None:
        self.cv.fill(poly, self.c(color) if lit else color)

    def stroke(self, pts: list[Pt], ink: float = 1.0, color: Color | None = None, taper: bool = True) -> None:
        self.seed += 1
        self.cv.stroke(pts, self.k * ink, self.seed, color=color or (23, 11, 8), taper=taper)

    def line(self, x0: float, y0: float, x1: float, y1: float, ink: float = 0.6, color: Color | None = None) -> None:
        self.stroke([self.P(x0, y0), self.P(x1, y1)], ink, color, taper=False)


Prop = Callable[[Ctx], None]


@dataclass
class Room:
    seed: int
    wall: Color = C["cream"]
    wall_dark: Color = C["cream_dark"]
    floor: Color = C["skin_dark"]
    floor_dark: Color = C["hair_light"]
    floor_kind: str = "wood"      # wood | tile | carpet | lino | grass | asphalt | none
    light: Light = DAY
    pool: tuple[Light, list[Pt]] | None = None     # vùng đèn cạnh cứng trên tường (ánh sáng riêng + đa giác thế giới)
    sky: Color | None = None      # ngoài trời: trời thay tường (màu phẳng)
    floor_y: float = FLOOR
    far: list[Prop] = field(default_factory=list)
    mid: list[Prop] = field(default_factory=list)
    near: list[Prop] = field(default_factory=list)
    near_parallax: float = 1.35   # 1.35: tiền cảnh sát máy; 1.04: quầy / bàn ngay sau nhân vật (vẽ sau, gần như không lệch)

    def build(self, res: float = 1.0, ink: float = INK_W) -> list[Layer]:
        return [self._far(res, ink), self._mid(res, ink), self._near(res, ink)]

    def _far(self, res: float, ink: float) -> Layer:
        g = Ctx(1500, 2300, res, ink, self.seed, self.light)
        wall = self.sky if self.sky else self.wall
        g.cv.fill([(0, 0), (g.cv.w, 0), (g.cv.w, g.cv.h), (0, g.cv.h)], g.c(wall))
        if self.pool:
            g.fill(g.poly(self.pool[1]), mul(wall, self.pool[0]), lit=False)
        if self.sky:
            g.fill(g.rect(-300, self.floor_y - 180, 1400, 2300), self.floor)                      # nền xa dưới chân trời
        else:
            g.shape(g.rect(-300, self.floor_y - 30, 1400, self.floor_y), self.wall_dark, 0.8)      # ván chân tường
        for p in self.far:
            p(g)
        return Layer("far", g.cv.image(), 0.62)

    def _mid(self, res: float, ink: float) -> Layer:
        g = Ctx(1400, 2200, res, ink, self.seed + 1000, self.light)
        fy = self.floor_y
        if self.floor_kind != "none":
            g.fill(g.rect(-400, fy, 1500, 2300), self.floor)
        if self.floor_kind == "wood":
            for j in range(7):
                g.line(-400, fy + j * 110, 1500, fy + j * 110 + 6, 0.5, self.floor_dark)
        elif self.floor_kind in ("tile", "lino"):
            n = 6 if self.floor_kind == "tile" else 4
            for j in range(n):
                g.line(-400, fy + j * 130, 1500, fy + j * 130, 0.45, self.floor_dark)
            for i in range(-2, 9):
                x = 120 + i * 180
                g.stroke([g.P(x, fy), g.P(x + (x - 540) * 0.6, 2300)], 0.45, self.floor_dark, taper=False)
        elif self.floor_kind == "carpet":
            for j in range(40):
                x = -380 + (j * 97) % 1900
                y = fy + 40 + (j * 61) % 760
                g.cv.dot(*g.P(x, y), 3 * g.r, g.c(self.floor_dark))
        elif self.floor_kind == "grass":
            for j in range(60):
                x = -380 + (j * 131) % 1900
                y = fy + 20 + (j * 73) % 760
                g.stroke([g.P(x, y), g.P(x + 6, y - 16), g.P(x + 14, y)], 0.5, self.floor_dark)
        elif self.floor_kind == "asphalt":
            for j in range(3):
                g.shape(g.rect(-300 + j * 560, fy + 420, -120 + j * 560, fy + 450), C["yellow"], 0.0)
        for p in self.mid:
            p(g)
        return Layer("mid", g.cv.image(), 1.0)

    def _near(self, res: float, ink: float) -> Layer:
        g = Ctx(1400, 2200, res, ink, self.seed + 2000, self.light)
        for p in self.near:
            p(g)
        return Layer("near", g.cv.image(), self.near_parallax)


# ----------------------------------------------------------------------------------------------------- đạo cụ: tường (xa)

def window(x0: float, y0: float, x1: float, y1: float, scene: str = "day", frame: Color = C["cream_dark"],
           bars: bool = True) -> Prop:
    """Cửa sổ: scene = day (trời + mây) | suburb (nhà hàng xóm) | parking (bãi xe) | city_night."""
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x0 - 22, y0 - 22, x1 + 22, y1 + 22, 6), frame, 1.0)
        if scene == "city_night":
            g.fill(g.rect(x0, y0, x1, y1), (26, 38, 74), lit=False)
        else:
            g.fill(g.rect(x0, y0, x1, y1), (150, 196, 226), lit=False)
        if scene == "day":
            for cx, cy, s in ((0.25, 0.25, 1.0), (0.7, 0.4, 0.8), (0.5, 0.7, 0.6)):
                x, y = x0 + (x1 - x0) * cx, y0 + (y1 - y0) * cy
                for dx, dy, rr in ((0, 0, 46), (-40, 10, 30), (44, 12, 32)):
                    g.cv.dot(*g.P(x + dx * s, y + dy * s), rr * s * g.r, (246, 240, 232))
        elif scene == "suburb":
            gy = y0 + (y1 - y0) * 0.62
            g.fill(g.rect(x0, gy, x1, y1), (120, 160, 96), lit=False)
            hx = x0 + (x1 - x0) * 0.5
            g.fill(g.poly([(hx - 160, gy), (hx - 160, gy - 140), (hx, gy - 240), (hx + 160, gy - 140), (hx + 160, gy)]),
                   (214, 196, 166), lit=False)
            g.fill(g.poly([(hx - 176, gy - 130), (hx, gy - 256), (hx + 176, gy - 130), (hx + 160, gy - 112), (hx, gy - 232),
                           (hx - 160, gy - 112)]), (140, 40, 28), lit=False)
            g.fill(g.rect(hx - 30, gy - 100, hx + 30, gy), (92, 54, 32), lit=False)
            g.cv.dot(*g.P(x0 + (x1 - x0) * 0.2, y0 + (y1 - y0) * 0.2), 36 * g.r, (246, 240, 232))
        elif scene == "parking":
            gy = y0 + (y1 - y0) * 0.6
            g.fill(g.rect(x0, gy, x1, y1), (110, 112, 120), lit=False)
            for j, cx in enumerate((0.25, 0.7)):
                x = x0 + (x1 - x0) * cx
                col = (201, 65, 43) if j == 0 else (47, 93, 138)
                g.fill(rounded_rect(*g.P(x - 110, gy - 40), *g.P(x + 110, gy + 40), 20 * g.r), col, lit=False)
                g.fill(rounded_rect(*g.P(x - 70, gy - 90), *g.P(x + 60, gy - 30), 16 * g.r), col, lit=False)
                g.fill(g.rect(x - 60, gy - 82, x + 50, gy - 38), (150, 196, 226), lit=False)
                for wx in (x - 70, x + 70):
                    g.cv.dot(*g.P(wx, gy + 40), 22 * g.r, (44, 28, 24))
        elif scene == "city_night":
            for sx, sy in ((0.12, 0.10), (0.30, 0.22), (0.52, 0.08), (0.74, 0.30), (0.88, 0.14), (0.44, 0.38)):
                g.cv.dot(*g.P(x0 + (x1 - x0) * sx, y0 + (y1 - y0) * sy), 2.6 * g.r, C["cream"])
            for j in range(7):
                bx = x0 + j * (x1 - x0) / 7
                bh = (y1 - y0) * (0.25 + 0.3 * ((j * 7) % 5) / 5)
                g.fill(g.rect(bx, y1 - bh, bx + (x1 - x0) / 7, y1), (18, 26, 52), lit=False)
        if bars:
            g.shape(g.rect((x0 + x1) / 2 - 9, y0, (x0 + x1) / 2 + 9, y1), frame, 0.8)
            g.shape(g.rect(x0, (y0 + y1) / 2 - 8, x1, (y0 + y1) / 2 + 8), frame, 0.8)
    return draw


def blinds(x0: float, y0: float, x1: float, y1: float, n: int = 9) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x0, y0, x1, y1), C["cream"], 1.0)
        for j in range(n):
            y = y0 + (y1 - y0) * (j + 0.5) / n
            g.line(x0 + 6, y, x1 - 6, y, 0.5, C["cream_dark"])
        g.line((x0 + x1) / 2 + 60, y0, (x0 + x1) / 2 + 60, y1 + 40, 0.5)
    return draw


def door(x: float, y_floor: float, w: float = 220, h: float = 560, color: Color = C["hair_light"], sign: bool = False) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x - 16, y_floor - h - 16, x + w + 16, y_floor, 4), C["cream_dark"], 1.0)
        g.shape(g.rect(x, y_floor - h, x + w, y_floor, 3), color, 1.0)
        g.fill(g.rect(x + 24, y_floor - h + 30, x + w - 24, y_floor - h * 0.55), mul(color, (0.9, 0.9, 0.9)))
        g.fill(g.rect(x + 24, y_floor - h * 0.48, x + w - 24, y_floor - 30), mul(color, (0.9, 0.9, 0.9)))
        g.cv.dot(*g.P(x + w - 40, y_floor - h * 0.5), 9 * g.r, g.c(C["yellow"]))
        if sign:
            g.shape(g.rect(x + 40, y_floor - h - 90, x + w - 40, y_floor - h - 36, 4), C["blue"], 0.8)
    return draw


def frame_picture(x: float, y: float, w: float = 180, h: float = 220, kind: str = "landscape") -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y, x + w, y + h, 4), C["hair_light"], 1.0)
        g.fill(g.rect(x + 18, y + 18, x + w - 18, y + h - 18, 2), C["blue_light"])
        if kind == "landscape":
            g.fill(g.ell(x + w / 2, y + h * 0.6, w * 0.26, h * 0.13), C["blue"])
            g.fill(g.ell(x + w * 0.4, y + h * 0.35, w * 0.1, w * 0.1), C["yellow"])
        elif kind == "portrait":
            g.fill(g.ell(x + w / 2, y + h * 0.42, w * 0.18, w * 0.2), C["skin"])
            g.fill(g.ell(x + w / 2, y + h * 0.82, w * 0.28, h * 0.2), C["red"])
        else:                                                                 # "motivation": chữ = vạch
            for j in range(3):
                g.fill(g.rect(x + 30, y + 50 + j * 36, x + w - 30 - (j * 37) % 60, y + 68 + j * 36), C["blue"])
    return draw


def poster(x: float, y: float, w: float = 220, h: float = 300, color: Color = C["yellow"], lines: int = 4) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y, x + w, y + h, 3), color, 0.9)
        g.fill(g.rect(x + 20, y + 20, x + w - 20, y + h * 0.45), C["cream"])
        for j in range(lines):
            g.fill(g.rect(x + 24, y + h * 0.52 + j * 30, x + w - 24 - (j * 53) % 70, y + h * 0.52 + j * 30 + 14), C["hair"])
    return draw


def clock(x: float, y: float, rad: float = 48, hour: float = 10.0, minute: float = 10.0) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.ell(x, y, rad, rad), C["cream"], 1.0)
        ah = math.radians(hour / 12 * 360 - 90)
        am = math.radians(minute / 60 * 360 - 90)
        g.stroke([g.P(x, y), g.P(x + rad * 0.5 * math.cos(ah), y + rad * 0.5 * math.sin(ah))], 0.9)
        g.stroke([g.P(x, y), g.P(x + rad * 0.78 * math.cos(am), y + rad * 0.78 * math.sin(am))], 0.7)
    return draw


def shelf(x: float, y: float, w: float = 360, items: int = 6, color: Color = C["hair_light"]) -> Prop:
    def draw(g: Ctx) -> None:
        cols = (C["red"], C["blue"], C["yellow"], C["blue_light"], C["cream_dark"], C["hair_light"])
        for j in range(items):
            bx = x + 20 + j * (w - 40) / items
            bw = (w - 40) / items - 10
            bh = 90 + (j * 37) % 50
            g.shape(g.rect(bx, y - bh, bx + bw, y, 3), cols[j % len(cols)], 0.8)
        g.shape(g.rect(x, y, x + w, y + 18), color, 1.0)
    return draw


def sign_board(x: float, y: float, w: float = 420, h: float = 120, color: Color = C["blue"], text_bars: int = 2,
               bar_color: Color = C["cream"]) -> Prop:
    """Bảng hiệu / bảng menu: chữ = vạch (không dùng chữ thật)."""
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y, x + w, y + h, 10), color, 1.0)
        for j in range(text_bars):
            yy = y + h * (j + 1) / (text_bars + 1)
            g.fill(g.rect(x + 36, yy - 12, x + w - 36 - (j * 71) % 90, yy + 12, 6), bar_color)
    return draw


def wall_stripe(y0: float, y1: float, color: Color) -> Prop:
    def draw(g: Ctx) -> None:
        g.fill(g.rect(-300, y0, 1400, y1), color)
        g.line(-300, y0, 1400, y0, 0.5)
        g.line(-300, y1, 1400, y1, 0.5)
    return draw


def tiles_wall(y0: float, y1: float, color: Color = C["cream"], line: Color = C["cream_dark"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.fill(g.rect(-300, y0, 1400, y1), color)
        for j in range(int((y1 - y0) // 90) + 1):
            g.line(-300, y0 + j * 90, 1400, y0 + j * 90, 0.4, line)
        for i in range(-2, 12):
            g.line(i * 150, y0, i * 150, y1, 0.4, line)
    return draw


def exit_sign(x: float, y: float) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y, x + 120, y + 50, 4), C["red"], 0.8)
        g.fill(g.rect(x + 20, y + 16, x + 100, y + 34), C["cream"])
    return draw


def ceiling_lights(y: float = 120, n: int = 3) -> Prop:
    def draw(g: Ctx) -> None:
        for j in range(n):
            x = 540 + (j - (n - 1) / 2) * 380
            g.shape(g.rect(x - 150, y, x + 150, y + 36, 6), C["cream"], 0.7)
            g.fill(g.rect(x - 140, y + 8, x + 140, y + 28, 4), (255, 252, 236))
    return draw


def fence(y: float = FLOOR, x0: float = -300, x1: float = 1400, h: float = 170, color: Color = C["cream"]) -> Prop:
    """Hàng rào gỗ trắng kiểu Mỹ."""
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x0, y - h * 0.75, x1, y - h * 0.62), color, 0.8)
        g.shape(g.rect(x0, y - h * 0.3, x1, y - h * 0.17), color, 0.8)
        x = x0 + 20
        while x < x1:
            g.shape(g.poly([(x, y), (x, y - h), (x + 22, y - h - 22), (x + 44, y - h), (x + 44, y)]), color, 0.9)
            x += 72
    return draw


def house(x: float, y: float, w: float = 520, color: Color = C["cream_dark"], roof: Color = C["red_dark"]) -> Prop:
    """Nhà ngoại ô (xa): tường + mái + cửa + hai cửa sổ."""
    def draw(g: Ctx) -> None:
        h = w * 0.55
        g.shape(g.rect(x, y - h, x + w, y), color, 1.0)
        g.shape(g.poly([(x - 30, y - h), (x + w / 2, y - h - w * 0.36), (x + w + 30, y - h)]), roof, 1.0)
        g.shape(g.rect(x + w * 0.42, y - h * 0.62, x + w * 0.58, y, 4), C["hair_light"], 0.9)
        for wx in (x + w * 0.12, x + w * 0.70):
            g.shape(g.rect(wx, y - h * 0.72, wx + w * 0.18, y - h * 0.38, 3), C["blue_light"], 0.8)
        g.shape(g.rect(x + w * 0.1, y - h * 0.06, x + w * 0.9, y + 10), C["cream"], 0.0)   # bậc thềm
    return draw


def tree(x: float, y: float, h: float = 520, leaf: Color = (96, 150, 80), trunk: Color = C["hair_light"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x - 22, y - h * 0.45, x + 22, y, 8), trunk, 0.9)
        g.shape(g.ell(x, y - h * 0.68, h * 0.30, h * 0.32), leaf, 1.0)
        g.fill(g.ell(x - h * 0.08, y - h * 0.76, h * 0.14, h * 0.12), (126, 180, 104))
    return draw


def bush(x: float, y: float, w: float = 200, leaf: Color = (96, 150, 80)) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.ell(x, y - w * 0.22, w / 2, w * 0.26), leaf, 0.9)
        g.fill(g.ell(x - w * 0.14, y - w * 0.32, w * 0.18, w * 0.12), (126, 180, 104))
    return draw


def mailbox(x: float, y: float = FLOOR) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x - 10, y - 240, x + 10, y), C["hair_light"], 0.9)
        g.shape(rounded_rect(*g.P(x - 70, y - 330), *g.P(x + 70, y - 240), 30 * g.r), C["blue"], 1.0)
        g.shape(g.rect(x + 60, y - 360, x + 72, y - 300), C["red"], 0.7)
    return draw


def lawn_sign(x: float, y: float = FLOOR, color: Color = C["cream"], text_bars: int = 3) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x - 8, y - 260, x + 8, y), C["hair_light"], 0.8)
        g.shape(g.rect(x - 130, y - 420, x + 130, y - 250, 6), color, 1.0)
        for j in range(text_bars):
            g.fill(g.rect(x - 100, y - 400 + j * 44, x + 100 - (j * 61) % 80, y - 384 + j * 44), C["red"] if j == 0 else C["hair"])
    return draw


# ----------------------------------------------------------------------------------------------------- đạo cụ: sàn (giữa)

def desk(x: float, y: float = FLOOR, w: float = 560, h: float = 300, color: Color = C["cream_dark"], monitor: bool = True,
         papers: bool = True, mug: bool = True) -> Prop:
    """Bàn làm việc (mặt bàn ở y - h). Nhân vật ngồi sau bàn: mark sit, lớp near che chân (dùng `desk_front`)."""
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x + 20, y - h + 30, x + 60, y, 4), mul(color, (0.8, 0.8, 0.8)), 0.9)
        g.shape(g.rect(x + w - 60, y - h + 30, x + w - 20, y, 4), mul(color, (0.8, 0.8, 0.8)), 0.9)
        g.shape(g.rect(x, y - h, x + w, y - h + 34, 8), color, 1.1)
        if monitor:
            mx = x + w * 0.62
            g.shape(g.rect(mx - 30, y - h - 60, mx + 30, y - h), C["gray_dark"], 0.8)
            g.shape(g.rect(mx - 150, y - h - 260, mx + 150, y - h - 60, 8), C["gray_dark"], 1.0)
            g.fill(g.rect(mx - 136, y - h - 246, mx + 136, y - h - 74, 4), (150, 196, 226))
            for j in range(4):
                g.fill(g.rect(mx - 120, y - h - 226 + j * 34, mx + 120 - (j * 67) % 110, y - h - 214 + j * 34), C["cream"])
        if papers:
            g.shape(g.rect(x + 60, y - h - 8, x + 250, y - h, 2), C["cream"], 0.8)
            g.shape(g.rect(x + 80, y - h - 16, x + 270, y - h - 6, 2), C["cream"], 0.8)
        if mug:
            g.shape(g.rect(x + 300, y - h - 70, x + 360, y - h - 4, 8), C["red"], 1.0)
    return draw


def desk_front(x: float, y: float = FLOOR, w: float = 560, h: float = 300, color: Color = C["cream_dark"]) -> Prop:
    """Mặt trước bàn (lớp gần) để che chân người ngồi sau."""
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - h + 20, x + w, y - 30, 6), color, 1.1)
        g.fill(g.rect(x + 40, y - h + 60, x + w / 2 - 20, y - 70, 4), mul(color, (0.86, 0.86, 0.86)))
        g.fill(g.rect(x + w / 2 + 20, y - h + 60, x + w - 40, y - 70, 4), mul(color, (0.86, 0.86, 0.86)))
        g.cv.dot(*g.P(x + w * 0.25, y - h / 2), 9 * g.r, g.c(C["yellow"]))
        g.cv.dot(*g.P(x + w * 0.75, y - h / 2), 9 * g.r, g.c(C["yellow"]))
    return draw


def office_chair(x: float, y: float = FLOOR, color: Color = C["gray_dark"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.ell(x, y - 10, 90, 18), color, 0.9)
        g.shape(g.rect(x - 12, y - 240, x + 12, y - 20), color, 0.8)
        g.shape(g.rect(x - 110, y - 270, x + 110, y - 220, 16), color, 1.0)
        g.shape(g.rect(x - 100, y - 520, x + 100, y - 260, 24), color, 1.0)
    return draw


def chair(x: float, y: float = FLOOR, color: Color = C["hair_light"], seat: Color = C["blue"]) -> Prop:
    """Ghế thường (ngồi: hông ở y - 210)."""
    def draw(g: Ctx) -> None:
        for lx in (x - 90, x + 70):
            g.shape(g.rect(lx, y - 200, lx + 20, y), color, 0.8)
        g.shape(g.rect(x - 110, y - 230, x + 110, y - 190, 8), seat, 1.0)
        g.shape(g.rect(x - 100, y - 480, x + 100, y - 220, 14), seat, 1.0)
    return draw


def sofa(x: float, y: float = FLOOR, w: float = 480, color: Color = C["blue"], dark: Color = C["blue_dark"],
         light: Color = C["blue_light"], pillow: Color = C["yellow"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - 430, x + w, y - 280, 36), dark, 1.0)
        g.shape(g.rect(x, y - 300, x + w, y, 30), color, 1.0)
        g.shape(g.rect(x + 30, y - 270, x + w / 2 - 10, y - 150, 24), light, 0.8)
        g.shape(g.rect(x + w / 2 + 10, y - 270, x + w - 30, y - 150, 24), light, 0.8)
        g.shape(g.rect(x - 20, y - 180, x + 50, y, 26), dark, 1.0)
        g.shape(g.rect(x + w - 50, y - 180, x + w + 20, y, 26), dark, 1.0)
        g.shape(g.ell(x + 160, y - 360, 70, 50), pillow, 0.8)
    return draw


def floor_lamp(x: float, y: float = FLOOR, on: bool = True) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.ell(x, y - 2, 60, 14), (40, 30, 26), 0.8)
        g.shape(g.rect(x - 8, y - 440, x + 8, y - 10), (40, 30, 26), 0.8)
        g.shape(g.poly([(x - 90, y - 420), (x + 90, y - 420), (x + 62, y - 550), (x - 62, y - 550)]), C["yellow"], 1.0)
        if on:
            g.fill(g.poly([(x - 72, y - 440), (x + 72, y - 440), (x + 50, y - 530), (x - 50, y - 530)]), (250, 232, 150))
    return draw


def plant(x: float, y: float = FLOOR, h: float = 420, pot: Color = C["red_dark"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.poly([(x - 70, y - 150), (x + 70, y - 150), (x + 56, y), (x - 56, y)]), pot, 1.0)
        for j, (dx, rot) in enumerate(((0, 0), (-70, -30), (70, 30), (-40, -60), (40, 60))):
            leaf = g.ell(x + dx * 0.6, y - 150 - h * 0.5, 40, h * 0.42)
            cx, cy = g.P(x, y - 150)
            a = math.radians(rot)
            leaf = [(cx + (px - cx) * math.cos(a) - (py - cy) * math.sin(a), cy + (px - cx) * math.sin(a) + (py - cy) * math.cos(a))
                    for px, py in leaf]
            g.shape(leaf, (96, 150, 80) if j % 2 else (126, 180, 104), 0.8)
    return draw


def water_cooler(x: float, y: float = FLOOR) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x - 60, y - 460, x + 60, y, 10), C["cream"], 1.0)
        g.shape(g.rect(x - 56, y - 720, x + 56, y - 460, 40), C["blue_light"], 1.0)
        g.fill(g.rect(x - 40, y - 700, x - 16, y - 500, 10), (170, 206, 230))
        g.shape(g.rect(x - 20, y - 470, x + 20, y - 430, 4), C["blue"], 0.7)
    return draw


def filing_cabinet(x: float, y: float = FLOOR, color: Color = C["gray"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - 560, x + 200, y, 6), color, 1.0)
        for j in range(3):
            g.shape(g.rect(x + 16, y - 540 + j * 180, x + 184, y - 400 + j * 180, 4), mul(color, (0.9, 0.9, 0.9)), 0.7)
            g.fill(g.rect(x + 70, y - 480 + j * 180, x + 130, y - 466 + j * 180, 4), C["cream"])
    return draw


def counter(x0: float, x1: float, y: float = FLOOR, h: float = 330, color: Color = C["red"], top: Color = C["cream"],
            kick: Color | None = None) -> Prop:
    """Quầy (quán ăn / cửa hàng / DMV): đặt ở lớp near để che chân người đứng sau; mặt quầy ở y - h."""
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x0, y - h + 24, x1, y, 4), color, 1.1)
        g.fill(g.rect(x0, y - 60, x1, y), kick or mul(color, (0.7, 0.7, 0.7)))
        g.shape(g.rect(x0 - 16, y - h, x1 + 16, y - h + 40, 8), top, 1.1)
    return draw


def stool(x: float, y: float = FLOOR, color: Color = C["red"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x - 14, y - 220, x + 14, y), C["gray"], 0.8)
        g.shape(g.ell(x, y - 4, 70, 14), C["gray"], 0.8)
        g.shape(g.ell(x, y - 230, 80, 26), color, 1.0)
    return draw


def booth(x: float, y: float = FLOOR, w: float = 520, color: Color = C["red"], table: Color = C["cream"]) -> Prop:
    """Ghế băng quán ăn (hai lưng ghế + bàn giữa); ngồi: hông ở y - 200 tại x + 120 và x + w - 120."""
    def draw(g: Ctx) -> None:
        for bx in (x, x + w - 90):
            g.shape(g.rect(bx, y - 520, bx + 90, y, 16), color, 1.0)
            g.fill(g.rect(bx + 14, y - 500, bx + 76, y - 260, 10), mul(color, (0.8, 0.8, 0.8)))
        g.shape(g.rect(x + 90, y - 230, x + w - 90, y - 190, 6), color, 0.9)
        g.shape(g.rect(x + 150, y - 300, x + w - 150, y - 270, 6), table, 1.0)
        g.shape(g.rect(x + w / 2 - 14, y - 270, x + w / 2 + 14, y - 20), C["gray"], 0.8)
    return draw


def register(x: float, y: float) -> Prop:
    """Máy tính tiền trên mặt quầy (y = mặt quầy)."""
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x - 80, y - 90, x + 80, y, 8), C["gray_dark"], 1.0)
        g.shape(g.rect(x - 50, y - 180, x + 50, y - 90, 6), C["gray_dark"], 0.9)
        g.fill(g.rect(x - 40, y - 170, x + 40, y - 110, 4), (150, 196, 226))
        for j in range(3):
            for i in range(3):
                g.fill(g.rect(x - 56 + i * 40, y - 70 + j * 20, x - 30 + i * 40, y - 58 + j * 20, 3), C["cream"])
    return draw


def pie_case(x: float, y: float) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - 160, x + 220, y, 10), C["cream"], 0.9)
        g.fill(g.rect(x + 12, y - 148, x + 208, y - 12, 8), (210, 230, 240))
        for j in range(2):
            g.shape(g.ell(x + 60 + j * 100, y - 60, 40, 22), C["yellow"], 0.7)
            g.fill(g.ell(x + 60 + j * 100, y - 66, 30, 12), C["red"])
    return draw


def napkins_ketchup(x: float, y: float) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - 70, x + 70, y, 6), C["gray"], 0.8)
        g.fill(g.rect(x + 8, y - 62, x + 62, y - 40), C["cream"])
        g.shape(g.rect(x + 90, y - 110, x + 130, y, 12), C["red"], 0.9)
        g.shape(g.rect(x + 100, y - 136, x + 120, y - 108, 4), C["red_dark"], 0.7)
        g.shape(g.rect(x + 150, y - 110, x + 190, y, 12), C["yellow"], 0.9)
    return draw


def rope_stanchions(xs: tuple[float, ...], y: float = FLOOR) -> Prop:
    """Cột dây xếp hàng (DMV / sân bay)."""
    def draw(g: Ctx) -> None:
        for x in xs:
            g.shape(g.ell(x, y - 4, 44, 12), C["gray_dark"], 0.8)
            g.shape(g.rect(x - 9, y - 330, x + 9, y - 10), C["gray"], 0.8)
            g.shape(g.ell(x, y - 336, 16, 10), C["gray_dark"], 0.7)
        for a, b in zip(xs, xs[1:]):
            g.stroke([g.P(a, y - 320), g.P((a + b) / 2, y - 250), g.P(b, y - 320)], 1.6, C["red"], taper=False)
    return draw


def number_display(x: float, y: float) -> Prop:
    """Bảng «số đang phục vụ»: ô đỏ với vạch số."""
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y, x + 220, y + 110, 8), C["gray_dark"], 1.0)
        g.fill(g.rect(x + 16, y + 16, x + 204, y + 94, 4), (40, 20, 18))
        for j in range(3):
            g.fill(g.rect(x + 40 + j * 54, y + 36, x + 70 + j * 54, y + 80, 2), C["red"])
    return draw


def product_shelves(x: float, y: float = FLOOR, w: float = 500, rows: int = 3, color: Color = C["gray"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - 640, x + w, y, 4), mul(color, (0.9, 0.9, 0.9)), 1.0)
        cols = (C["red"], C["blue"], C["yellow"], C["blue_light"], C["pink"], C["cream"])
        for rr in range(rows):
            sy = y - 600 + rr * 200
            for j in range(6):
                bx = x + 20 + j * (w - 40) / 6
                g.shape(g.rect(bx, sy + 40, bx + (w - 40) / 6 - 12, sy + 160, 4), cols[(j + rr) % 6], 0.7)
            g.shape(g.rect(x + 8, sy + 160, x + w - 8, sy + 180), color, 0.8)
    return draw


def shopping_bags(x: float, y: float) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - 150, x + 120, y, 6), C["cream_dark"], 0.9)
        g.stroke(g.ell(x + 60, y - 150, 36, 30, start=math.pi, end=math.tau), 0.9)
        g.shape(g.rect(x + 100, y - 120, x + 200, y, 6), C["blue_light"], 0.9)
    return draw


def whiteboard(x: float, y: float, w: float = 560, h: float = 360) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y, x + w, y + h, 6), C["cream"], 1.0)
        g.fill(g.rect(x, y + h, x + w, y + h + 18), C["gray"])
        for j in range(4):
            g.stroke([g.P(x + 40, y + 60 + j * 60), g.P(x + 60 + (w - 100) * (0.5 + 0.5 * ((j * 7) % 3) / 3), y + 64 + j * 60)],
                     0.7, C["blue"] if j % 2 else C["red"], taper=False)
        g.stroke(g.ell(x + w - 110, y + 120, 60, 40), 0.7, C["red"])
    return draw


def long_table(x: float, y: float = FLOOR, w: float = 900, h: float = 300, color: Color = C["hair_light"]) -> Prop:
    def draw(g: Ctx) -> None:
        for lx in (x + 40, x + w - 80):
            g.shape(g.rect(lx, y - h + 30, lx + 40, y, 4), mul(color, (0.8, 0.8, 0.8)), 0.9)
        g.shape(g.rect(x, y - h, x + w, y - h + 34, 10), color, 1.1)
        for j in range(3):
            px = x + 90 + j * (w - 180) / 3
            g.shape(g.rect(px, y - h - 8, px + 140, y - h, 2), C["cream"], 0.7)
        g.shape(g.ell(x + w / 2, y - h - 20, 60, 16), C["gray_dark"], 0.8)             # loa họp
    return draw


def coffee_table(x: float, y: float = FLOOR, w: float = 1200, with_items: bool = True) -> Prop:
    """Mép bàn cà phê ở lớp gần (như apartment_night)."""
    def draw(g: Ctx) -> None:
        wood = C["skin_dark"]
        g.shape(g.rect(x, y + 180, x + w, y + 280, 14), wood, 1.2)
        g.fill(g.rect(x, y + 260, x + w, y + 280), C["hair_light"])
        g.shape(g.rect(x + 120, y + 280, x + 180, y + 520, 8), C["hair"], 1.0)
        g.shape(g.rect(x + w - 180, y + 280, x + w - 120, y + 520, 8), C["hair"], 1.0)
        if with_items:
            g.shape(g.rect(x + 310, y + 80, x + 400, y + 190, 10), C["cream"], 1.1)
            g.fill(g.ell(x + 355, y + 82, 42, 9), (120, 80, 60))
            g.shape(g.rect(x + 700, y + 120, x + 940, y + 188, 4), C["cream"], 1.0)
            g.stroke([g.P(x + 700, y + 120), g.P(x + 820, y + 166), g.P(x + 940, y + 120)], 0.9)
    return draw


def dashboard() -> Prop:
    """Nội thất xe: táp-lô + vô-lăng (lớp gần), nhìn từ ghế sau về phía trước."""
    def draw(g: Ctx) -> None:
        g.shape(g.poly([(-200, 1240), (1300, 1240), (1300, 2300), (-200, 2300)]), C["slate"], 1.1)
        g.fill(g.poly([(-200, 1240), (1300, 1240), (1300, 1300), (-200, 1300)]), C["slate_dark"])
        g.shape(g.rect(420, 1300, 660, 1500, 12), C["slate_dark"], 0.9)                      # màn hình giữa
        g.fill(g.rect(436, 1316, 644, 1440, 6), (150, 196, 226))
        for j in range(3):
            g.cv.dot(*g.P(470 + j * 70, 1470), 12 * g.r, g.c(C["gray"]))
        wx, wy = 270, 1560
        g.shape(ellipse(*g.P(wx, wy), 250 * g.r, 180 * g.r), C["slate_dark"], 1.2)
        g.fill(ellipse(*g.P(wx, wy), 190 * g.r, 128 * g.r), g.c(C["slate"]))
        g.shape(g.poly([(wx - 190, wy - 20), (wx + 190, wy - 20), (wx + 60, wy + 60), (wx - 60, wy + 60)]), C["slate_dark"], 0.9)
        g.shape(g.ell(wx, wy + 10, 60, 40), C["gray_dark"], 0.8)
        g.shape(g.rect(wx - 170, 1300, wx + 170, 1420, 16), C["slate_dark"], 0.9)               # cụm đồng hồ
        for j in range(2):
            g.stroke(g.ell(wx - 80 + j * 160, 1360, 48, 48), 0.6, C["cream"])
            g.stroke([g.P(wx - 80 + j * 160, 1360), g.P(wx - 60 + j * 160, 1330)], 0.7, C["red"])
    return draw


def windshield(road: str = "suburb", mirror: bool = True) -> Prop:
    """Kính lái (lớp xa): đường + trời + gương chiếu hậu."""
    def draw(g: Ctx) -> None:
        sky = (150, 196, 226)
        g.fill(g.rect(-300, -300, 1400, 1000), sky, lit=False)
        g.fill(g.rect(-300, 1000, 1400, 1300), (120, 160, 96), lit=False)
        g.fill(g.poly([(-300, 1300), (1400, 1300), (760, 1000), (420, 1000)]), (110, 112, 120), lit=False)
        for j in range(4):
            t = j / 4
            y0, y1 = 1300 - 300 * t, 1300 - 300 * (t + 0.12)
            g.fill(g.poly([(540 - 14 * (1 - t), y0), (540 + 14 * (1 - t), y0), (540 + 14 * (1 - t - 0.12), y1),
                           (540 - 14 * (1 - t - 0.12), y1)]), C["yellow"], lit=False)
        if road == "suburb":
            for hx in (-100, 1000):
                house(hx, 1010, 300)(g)
            tree(150, 1020, 300)(g)
            tree(900, 1030, 260)(g)
        for cx, cy in ((200, 200), (700, 320)):
            for dx, dy, rr in ((0, 0, 60), (-50, 14, 40), (56, 16, 42)):
                g.cv.dot(*g.P(cx + dx, cy + dy), rr * g.r, (246, 240, 232))
        if mirror:
            g.shape(g.rect(380, 300, 700, 400, 14), C["slate_dark"], 1.0)                          # gương chiếu hậu
            g.fill(g.rect(396, 314, 684, 386, 8), (110, 130, 150))
        g.shape(g.poly([(-300, -300), (1400, -300), (1400, 60), (-300, 60)]), C["slate"], 0.0)   # trần xe
        g.fill(g.poly([(-300, 60), (-300, 130), (-100, 100), (-200, 70)]), C["slate_dark"])
    return draw


def car_seats(color: Color = (196, 170, 126), dark: Color = (160, 134, 92)) -> Prop:
    """Hai ghế trước bọc da nâu nhạt (lớp giữa): nhân vật ngồi ở mark `driver` / `passenger`."""
    def draw(g: Ctx) -> None:
        for sx in (270, 810):
            g.shape(g.rect(sx - 170, 900, sx + 170, 1500, 40), dark, 1.0)
            g.fill(g.rect(sx - 130, 940, sx + 130, 1380, 30), color)
            g.shape(g.rect(sx - 70, 780, sx + 70, 920, 30), dark, 0.9)
    return draw


def tv(x: float, y: float, w: float = 420, h: float = 250) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y, x + w, y + h, 8), C["gray_dark"], 1.0)
        g.fill(g.rect(x + 14, y + 14, x + w - 14, y + h - 14, 4), (60, 70, 100))
        g.fill(g.ell(x + w * 0.5, y + h * 0.55, w * 0.2, h * 0.22), (150, 196, 226))
    return draw


def kitchen_counter(x0: float, x1: float, y: float = FLOOR, color: Color = C["cream_dark"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x0, y - 380, x1, y, 4), color, 1.0)
        g.shape(g.rect(x0 - 12, y - 410, x1 + 12, y - 380, 6), C["gray"], 1.0)
        n = max(1, int((x1 - x0) // 220))
        for j in range(n):
            cx0 = x0 + 20 + j * (x1 - x0 - 40) / n
            g.shape(g.rect(cx0, y - 360, cx0 + (x1 - x0 - 40) / n - 16, y - 40, 4), mul(color, (0.88, 0.88, 0.88)), 0.7)
            g.fill(g.rect(cx0 + 40, y - 300, cx0 + (x1 - x0 - 40) / n - 56, y - 288, 3), C["gray"])
        g.shape(g.rect(x0 + 200, y - 450, x0 + 300, y - 410, 6), C["gray"], 0.8)              # vòi nước
        g.shape(g.rect(x0 + 160, y - 408, x0 + 340, y - 396), C["gray_dark"], 0.0)
    return draw


def fridge(x: float, y: float = FLOOR) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - 760, x + 260, y, 14), C["cream"], 1.0)
        g.line(x + 10, y - 500, x + 250, y - 500, 0.6)
        g.shape(g.rect(x + 210, y - 700, x + 226, y - 540, 6), C["gray"], 0.7)
        g.shape(g.rect(x + 210, y - 460, x + 226, y - 300, 6), C["gray"], 0.7)
        for j, col in enumerate((C["red"], C["yellow"], C["blue"])):
            g.fill(g.rect(x + 40 + j * 60, y - 680, x + 80 + j * 60, y - 640, 4), col)           # nam châm
    return draw


def sidewalk(y: float = FLOOR, color: Color = C["cream_dark"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(-400, y, 1500, y + 170), color, 0.6)
        for i in range(-2, 12):
            g.line(i * 160, y, i * 160 + 40, y + 170, 0.4, C["gray"])
    return draw


def storefront(x: float, y: float = FLOOR, w: float = 700, color: Color = C["blue"], awning: Color = C["red"]) -> Prop:
    def draw(g: Ctx) -> None:
        g.shape(g.rect(x, y - 900, x + w, y), color, 1.0)
        g.fill(g.rect(x + 40, y - 700, x + w - 40, y - 60, 6), (150, 196, 226))
        g.shape(g.rect(x + w / 2 - 110, y - 560, x + w / 2 + 110, y, 4), C["hair_light"], 0.9)
        for j in range(5):
            g.shape(g.poly([(x - 20 + j * (w + 40) / 5, y - 720), (x - 20 + (j + 1) * (w + 40) / 5, y - 720),
                            (x - 20 + (j + 1) * (w + 40) / 5, y - 660), (x - 20 + j * (w + 40) / 5, y - 660)]),
                    awning if j % 2 == 0 else C["cream"], 0.8)
        g.shape(g.rect(x + 100, y - 860, x + w - 100, y - 760, 8), C["cream"], 0.9)
        g.fill(g.rect(x + 150, y - 830, x + w - 150 - 120, y - 790, 4), color)
    return draw
