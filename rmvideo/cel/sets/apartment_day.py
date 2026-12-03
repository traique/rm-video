"""Căn hộ ban ngày (the Birchwood): cửa sổ trời xanh + mây, khung ảnh, kệ sách; sofa lam, cây, TV; mép bàn cà phê ở lớp
gần. Cùng căn hộ với `apartment_night`, bảng màu cơ sở không đổi, chỉ ánh sáng khác (prompt 5.2)."""
from __future__ import annotations

from rmvideo.cel import INK_W
from rmvideo.cel.sets import Layer
from rmvideo.cel.sets import room as R

DESC_EN = "Dale's one-bedroom apartment by day: window with clouds, blue sofa, a TV, bookshelf, coffee table with a mug"
LIGHT = R.DAY
MARKS = {
    "left": R.Mark(300, 1200),
    "right": R.Mark(800, 1190, flip=True),
    "sofa": R.Mark(260, 1250, sit=True),
    "door": R.Mark(960, 1180, flip=True),                       # vừa vào cửa
}
ROOM = R.Room(
    seed=3900, light=R.DAY,
    far=[R.window(200, 300, 820, 1020, "day"), R.frame_picture(900, 560, 180, 220, "landscape"), R.shelf(880, 1000, 360, 6),
         R.door(1080, R.FLOOR - 30, 220, 560)],
    mid=[R.sofa(40, w=480), R.plant(620, h=420), R.tv(700, 1100, 360, 220)],
    near=[R.coffee_table(-60, 1480, 1200)],
)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return ROOM.build(res, ink)
