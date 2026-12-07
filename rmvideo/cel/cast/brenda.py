"""Brenda — kẻ xấu kiểu Karen (nữ, 45, trưởng ban HOA kiêm khách hàng khó chịu): tóc bob vàng, kính râm cài đầu, blazer hồng,
khuyên tai to, điện thoại luôn trên tay (để quay)."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.cast import human
from rmvideo.cel.rig import Character

LOOK = human.Look(
    key="brenda", seed=1400,
    head_rx=146, head_ry=160, jaw=0.15, eye_bags=0.35, wrinkles=0.0, lashes=True, lips=True,
    hair="bob", hair_color=C["blond"], hair_light=C["blond_light"], brow_color=(140, 100, 50), glasses="sun_up", earrings=True,
    width=0.96, height=0.98, waist=0.4,
    top="blazer", top_color=C["pink"], top_dark=C["pink_dark"], inner=C["cream"], tie=None, tie_dark=None,
    sleeve=C["pink"], sleeve_dark=C["pink_dark"], cuff=True,
    pants=C["cream"], pants_dark=C["cream_dark"], shoes=C["red"], shoes_light=C["red_dark"],
    prop="phone",
)
POSES = human.POSES


def build(view: str = "front", res: float = 1.0, ink: float = INK_W, prop: bool = True) -> Character:
    return human.build(LOOK, view, res, ink, prop)
