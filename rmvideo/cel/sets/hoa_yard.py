"""Sân trước ngõ cụt có HOA (Brenda vs hàng xóm): trời xanh phẳng, nhà ngoại ô + cây ở xa, hàng rào gỗ trắng, cỏ, hộp
thư, biển cắm cỏ (thông báo HOA), bụi cây ở lớp gần."""
from __future__ import annotations

from rmvideo.cel import INK_W
from rmvideo.cel.sets import Layer
from rmvideo.cel.sets import room as R

DESC_EN = "a cul-de-sac front yard: white picket fence, suburban house, mailbox, an HOA sign stuck in the lawn"
LIGHT = R.DAY
MARKS = {
    "homeowner": R.Mark(320, 1180),                             # chủ nhà, nhìn sang phải
    "karen": R.Mark(800, 1180, flip=True),                      # Brenda, quay sang trái
    "driveway": R.Mark(560, 1180),
}
ROOM = R.Room(
    seed=3400, sky=(150, 196, 226), floor=(120, 160, 96), floor_dark=(86, 124, 70), floor_kind="grass", light=R.DAY,
    far=[R.house(520, 1300, 560), R.house(-240, 1300, 420, (200, 210, 220), (70, 64, 78)), R.tree(60, 1310, 560),
         R.tree(1180, 1310, 480), R.fence(1310, h=150), R.bush(380, 1320, 200), R.bush(1000, 1320, 160)],
    mid=[R.mailbox(1000), R.lawn_sign(140)],
    near=[R.bush(-20, 1900, 520, (86, 124, 70)), R.bush(1160, 1930, 420, (86, 124, 70))],
)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return ROOM.build(res, ink)
