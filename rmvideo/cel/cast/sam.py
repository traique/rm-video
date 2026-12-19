"""Sam — đồng minh (nam, 30, bạn thân của Dale, làm IT, biết luật thuê nhà hơn luật sư): hoodie xám, râu, tóc rối, cốc cà phê."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.cast import human
from rmvideo.cel.rig import Character

LOOK = human.Look(
    key="sam", seed=1500,
    head_rx=150, head_ry=170, jaw=0.12, eye_bags=0.4,
    hair="messy", hair_color=C["black"], hair_light=C["black_light"], beard=0.8,
    width=1.06, height=1.06,
    top="hoodie", top_color=C["gray"], top_dark=C["gray_dark"], inner=C["cream"], tie=None, tie_dark=None,
    sleeve=C["gray"], sleeve_dark=C["gray_dark"], cuff=False,
    pants=C["slate"], pants_dark=C["slate_dark"], shoes=C["cream_dark"], shoes_light=C["cream"],
    prop="coffee",
)
POSES = human.POSES


def build(view: str = "front", res: float = 1.0, ink: float = INK_W, prop: bool = True) -> Character:
    return human.build(LOOK, view, res, ink, prop)
