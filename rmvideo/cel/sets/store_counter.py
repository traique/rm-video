"""Quầy trả hàng (Brenda ở cửa hàng, Maya đứng quầy): kệ hàng sau lưng, poster khuyến mãi, bảng «RETURNS» (vạch), đèn
trần, biển EXIT; túi hàng dưới sàn; quầy xám ở lớp gần với máy tính tiền."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.sets import Layer
from rmvideo.cel.sets import room as R

DESC_EN = "a big-box store returns counter: shelves of products behind, a sign over the counter, a register, shopping bags"
LIGHT = R.NEON
MARKS = {
    "clerk": R.Mark(900, 1200, flip=True),                      # sau quầy
    "customer": R.Mark(330, 1180),                              # trước quầy, nhìn sang phải
    "line": R.Mark(80, 1180),                                   # người xếp hàng sau
}
ROOM = R.Room(
    seed=3500, wall=(228, 230, 226), wall_dark=(190, 192, 188), floor=(205, 200, 190), floor_dark=(170, 166, 156),
    floor_kind="lino", light=R.NEON,
    far=[R.ceiling_lights(80, 3), R.product_shelves(560, w=560), R.product_shelves(-200, w=520), R.sign_board(620, 300, 420, 120, C["blue"], 1),
         R.poster(60, 360, 220, 300, C["yellow"], 3), R.exit_sign(1180, 300)],
    mid=[R.shopping_bags(1120, 1480)],
    near=[R.counter(520, 1500, h=340, color=C["gray"], top=C["cream"]), R.register(1160, 1140)],
    near_parallax=1.04,
)


def build(res: float = 1.0, ink: float = INK_W) -> list[Layer]:
    return ROOM.build(res, ink)
