"""Quán ăn Mỹ (tips, khách Karen, Sam ngồi làm việc): tường ốp gạch, cửa sổ ra bãi xe, bảng menu, đồng hồ; ghế băng đỏ
ở xa; ghế xoay trước quầy; quầy đỏ ở lớp gần (che chân người đứng sau) với máy tính tiền, tủ bánh, khăn giấy + tương."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.sets import Layer
from rmvideo.cel.sets import room as R

DESC_EN = "a small-town diner: red counter with stools, pie case, menu board, a booth by the window"
LIGHT = R.DINER
MARKS = {
    "server": R.Mark(880, 1200, flip=True),                     # đứng sau quầy, quay sang trái
    "customer": R.Mark(420, 1240, sit=True),                    # ngồi ghế xoay trước quầy, nhìn sang phải
    "walk_in": R.Mark(260, 1180),                               # vừa bước vào
}
ROOM = R.Room(
    seed=3300, wall=(236, 214, 170), wall_dark=(200, 176, 130), floor=(60, 64, 72), floor_dark=(230, 222, 200),
    floor_kind="tile", light=R.DINER,
    far=[R.tiles_wall(900, 1450), R.window(80, 260, 560, 760, "parking"), R.sign_board(680, 240, 380, 150, C["red"], 3),
         R.clock(1180, 300, 44, 11.0, 40.0), R.booth(-80, w=440), R.pie_case(1120, 1150)],
    mid=[R.stool(420), R.stool(120)],
    near=[R.counter(600, 1500, h=330, color=C["red"], top=C["cream"]), R.register(1180, 1150), R.napkins_ketchup(660, 1150)],
    near_parallax=1.04,
)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return ROOM.build(res, ink)
