"""DMV / phòng chờ công sở: tường xám xanh, bảng «số đang phục vụ», poster quy định, đồng hồ, cửa có biển; hàng ghế chờ, cột
dây xếp hàng; quầy có kính ở lớp gần."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.sets import Layer
from rmvideo.cel.sets import room as R

DESC_EN = "the DMV: a now-serving number display, rope line, a row of plastic chairs, a clerk window"
LIGHT = R.OFFICE
MARKS = {
    "clerk": R.Mark(900, 1200, flip=True),                      # sau quầy kính
    "citizen": R.Mark(400, 1180),                               # tới lượt, nhìn sang phải
    "waiting": R.Mark(130, 1270, sit=True),                     # ngồi ghế chờ
}
ROOM = R.Room(
    seed=3600, wall=(206, 214, 214), wall_dark=(168, 178, 178), floor=(190, 186, 176), floor_dark=(156, 152, 142),
    floor_kind="tile", light=R.OFFICE,
    far=[R.ceiling_lights(80, 3), R.number_display(680, 280), R.poster(80, 300, 200, 280, C["blue_light"], 4),
         R.poster(320, 330, 200, 250, C["cream_dark"], 3), R.clock(1180, 320, 44, 2.0, 15.0), R.door(1080, R.FLOOR - 30, 200, 520, C["gray"], True)],
    mid=[R.chair(130, seat=C["blue"]), R.chair(-110, seat=C["blue"]), R.rope_stanchions((560, 720))],
    near=[R.counter(600, 1500, h=340, color=C["gray"], top=C["cream_dark"])],
    near_parallax=1.04,
)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return ROOM.build(res, ink)
