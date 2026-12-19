"""Maya — người kể 2 (nữ, 29, y tá ca đêm kiêm chạy bàn cuối tuần): cardigan vàng, tóc đuôi ngựa đen, kính tròn, cầm điện thoại."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.cast import human
from rmvideo.cel.rig import Character

LOOK = human.Look(
    key="maya", seed=1200,
    head_rx=142, head_ry=158, jaw=0.10, eye_bags=0.2, lashes=True, lips=True,
    hair="ponytail", hair_color=C["black"], hair_light=C["black_light"], glasses="round", earrings=True,
    width=0.90, height=0.96, waist=0.6,
    top="cardigan", top_color=C["yellow"], top_dark=C["yellow_dark"], inner=C["cream"], tie=None, tie_dark=None,
    sleeve=C["yellow"], sleeve_dark=C["yellow_dark"], cuff=False,
    pants=C["blue_dark"], pants_dark=(22, 44, 68), shoes=C["hair"], shoes_light=C["hair_light"],
    prop="phone",
)
POSES = human.POSES


def build(view: str = "front", res: float = 1.0, ink: float = INK_W, prop: bool = True) -> Character:
    return human.build(LOOK, view, res, ink, prop)
