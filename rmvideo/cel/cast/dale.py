"""Dale — người kể 1 (nam, 32, nhân viên văn phòng, mặt hơi mệt, dễ thương): vest lam, cà vạt đỏ, tóc nâu có chỏm, cầm thư.
Mọi nhân vật là một `Look` trên cùng rig `human` (cùng xương, cùng kho tư thế, cùng nét)."""
from __future__ import annotations

from rmvideo.cel import INK_W
from rmvideo.cel.cast import human
from rmvideo.cel.rig import Character

LOOK = human.Look(key="dale", seed=1100)
POSES = human.POSES


def build(view: str = "front", res: float = 1.0, ink: float = INK_W, prop: bool = True) -> Character:
    return human.build(LOOK, view, res, ink, prop)
