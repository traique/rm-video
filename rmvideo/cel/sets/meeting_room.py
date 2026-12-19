"""Phòng họp (HR, «cuộc họp cả nhà», hội đồng HOA): bảng trắng, rèm sáo, đồng hồ, đèn trần; bàn dài ở lớp gần với giấy tờ
và loa họp, ghế xoay sau bàn."""
from __future__ import annotations

from rmvideo.cel import INK_W
from rmvideo.cel.sets import Layer
from rmvideo.cel.sets import room as R

DESC_EN = "a conference room: long table with a speakerphone, whiteboard with a half-erased chart, blinds"
LIGHT = R.OFFICE
MARKS = {
    "head": R.Mark(540, 1200, view="front"),                     # đứng đầu bàn, nhìn thẳng
    "left": R.Mark(230, 1235, sit=True),                         # ngồi, nhìn sang phải
    "right": R.Mark(850, 1235, sit=True, flip=True),             # ngồi, quay sang trái
}
ROOM = R.Room(
    seed=3800, wall=(214, 220, 222), wall_dark=(172, 180, 182), floor=(140, 138, 150), floor_dark=(112, 110, 122),
    floor_kind="carpet", light=R.OFFICE,
    far=[R.ceiling_lights(80, 3), R.whiteboard(100, 300, 560, 360), R.blinds(760, 280, 1180, 860), R.clock(1260, 320, 44, 9.0, 5.0)],
    mid=[R.office_chair(230), R.office_chair(850), R.plant(1260, h=360)],
    near=[R.long_table(-120, w=1320, h=300)],
    near_parallax=1.04,
)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return ROOM.build(res, ink)
