"""Haskett — kẻ xấu kiểu sếp / chủ nhà (nam, 58): béo, cằm xệ, bọng mắt, tóc bạc vuốt che hói, gi-lê nâu, cà vạt vàng,
luôn cầm một tờ giấy (hợp đồng, thông báo, hoá đơn)."""
from __future__ import annotations

from rmvideo.cel import INK_W, PALETTE as C
from rmvideo.cel.cast import human
from rmvideo.cel.rig import Character

LOOK = human.Look(
    key="haskett", seed=1300,
    head_rx=162, head_ry=158, jaw=0.06, jowls=1.0, eye_bags=1.0, wrinkles=1.0,
    hair="combover", hair_color=C["silver"], hair_light=C["silver_light"], brow_color=(120, 112, 104),
    width=1.28, height=0.94, belly=1.0,
    top="vest", top_color=C["hair_light"], top_dark=C["hair"], inner=C["cream"], tie=C["yellow"], tie_dark=C["yellow_dark"],
    sleeve=C["cream"], sleeve_dark=C["cream_dark"], cuff=False,
    pants=C["hair"], pants_dark=(36, 20, 12), shoes=C["black"], shoes_light=C["black_light"],
    prop="letter",
)
POSES = human.POSES


def build(view: str = "front", res: float = 1.0, ink: float = INK_W, prop: bool = True) -> Character:
    return human.build(LOOK, view, res, ink, prop)
