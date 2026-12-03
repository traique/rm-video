"""Văn phòng (sếp / HR / «quản lý khu vực» Haskett): rèm sáo nhìn ra bãi xe, khung «động lực», đồng hồ 4:55; bàn có màn
hình + giấy tờ, ghế xoay, tủ hồ sơ, cây, bình nước; mặt bàn ở lớp gần che chân người ngồi sau. Đèn huỳnh quang hơi lạnh."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.sets import Layer
from rmvideo.cel.sets import room as R

DESC_EN = "a manager's office: blinds over a parking lot, a desk with a monitor and a stack of paper, a filing cabinet"
LIGHT = R.OFFICE
MARKS = {
    "boss": R.Mark(760, 1235, sit=True, flip=True),            # ngồi sau bàn, quay sang trái
    "visitor": R.Mark(300, 1180),                               # đứng trước bàn, nhìn sang phải
    "visitor_sit": R.Mark(330, 1270, sit=True),                 # ngồi ghế khách
}
ROOM = R.Room(
    seed=3200, wall=(222, 226, 222), wall_dark=(180, 186, 184), floor=(150, 142, 160), floor_dark=(118, 110, 128),
    floor_kind="carpet", light=R.OFFICE,
    far=[R.ceiling_lights(90, 3), R.blinds(120, 330, 640, 900), R.frame_picture(760, 420, 220, 170, "motivation"),
         R.clock(960, 300, 46, 4.0, 55.0), R.filing_cabinet(1040), R.plant(-40, h=380)],
    mid=[R.office_chair(760), R.chair(330, seat=C["gray"]), R.water_cooler(1230)],
    near=[R.desk(480, w=620, h=300), R.desk_front(480, w=620, h=300)],
    near_parallax=1.04,
)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return ROOM.build(res, ink)
