"""Trong xe, máy quay ở táp-lô nhìn về hai ghế trước (cảnh bị chặn xe, mua xe cũ, cãi nhau trên đường): kính sau với đường
ngoại ô lùi xa, hai ghế + tựa đầu ở giữa, vô-lăng + táp-lô ở lớp gần che chân. Nhân vật nhìn thẳng (view front)."""
from __future__ import annotations

from rmvideo.cel import INK_W
from rmvideo.cel.sets import Layer
from rmvideo.cel.sets import room as R

DESC_EN = "inside a car, dash-cam angle: driver and passenger seats, suburban road through the rear window"
LIGHT = R.DAY
MARKS = {
    "driver": R.Mark(290, 1120, sit=True, view="front", pose="rest"),       # chân khuất sau táp-lô
    "passenger": R.Mark(800, 1120, sit=True, view="front", pose="rest"),
}
ROOM = R.Room(
    seed=3700, floor_kind="none", light=R.DAY,
    far=[R.windshield("suburb", mirror=False)],
    mid=[R.car_seats()],
    near=[R.dashboard()],
    near_parallax=1.04,
)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return ROOM.build(res, ink)
