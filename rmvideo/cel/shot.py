"""Cảnh (shot) = bối cảnh + nhân vật (tư thế / biểu cảm theo mốc giây) + máy quay theo thời gian + chuyển cảnh ra.
`compose(shot, t)` trả khung RGBA 1080×1920 TRƯỚC hậu kỳ, là hàm thuần của t nên render song song theo cảnh. Đây là
«hợp đồng» mà kịch bản cảnh JSON (kế hoạch mục 4) sẽ được dịch sang."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from rmvideo.cel import FPS, H, W
from rmvideo.cel.anim import Blinker, bob, breathe, face_at, pose_at
from rmvideo.cel.camera import Cam
from rmvideo.cel.cast import human
from rmvideo.cel.rig import Character, Mat, blit_layer, mat_mul
from rmvideo.cel.sets import Layer

if TYPE_CHECKING:          # Pillow chỉ nạp lúc dựng hình (Kaggle): Botkeep không cài mà vẫn import story / cel_auto
    from PIL import Image

Pt = tuple[float, float]


@dataclass
class CharSpec:
    cast: str                                  # tên nhân vật trong rmvideo/cel/cast
    view: str = "three_quarter"
    pos: Pt | Callable[[float], Pt] = (540.0, 1180.0)   # điểm hông chạm (thế giới), hoặc hàm của t
    scale: float = 1.0
    poses: Sequence[tuple[float, str]] = (((0.0, "rest"),))
    faces: Sequence[tuple[float, str]] = (((0.0, "neutral"),))
    flip: bool = False
    res: float = 1.0                           # cận cảnh: 2 (bộ phận vẽ 2×)
    ink: float = 4.0
    seed: int = 1
    pose_dur: float = 0.6                      # thời gian chuyển tư thế (≤ 1 s)
    prop: bool = True
    light: tuple[float, float, float] = (1.0, 1.0, 1.0)   # ánh sáng theo thời điểm phủ lên nhân vật (multiply), vd đèn đêm


@dataclass
class Shot:
    name: str
    dur: float
    set: str
    cam: Callable[[float], Cam]
    chars: list[CharSpec] = field(default_factory=list)
    blur_bg: float = 0.0                       # cận cảnh: 4–8 px cho lớp xa + giữa
    transition_out: str = "cut"                # cut | whip | match
    whip_dir: int = 1
    label: str = ""


class Stage:
    """Cache nhân vật + bối cảnh đã dựng (mỗi tiến trình một Stage)."""

    def __init__(self) -> None:
        self.cast: dict[tuple, Character] = {}
        self.poses: dict[str, dict[str, dict[str, float]]] = {}
        self.sets: dict[str, list[Layer]] = {}
        self.blurred: dict[tuple[str, float], list[Image.Image]] = {}

    def character(self, c: CharSpec) -> tuple[Character, dict[str, dict[str, float]]]:
        key = (c.cast, c.view, c.res, c.ink, c.prop, c.light)
        if key not in self.cast:
            import importlib
            mod = importlib.import_module(f"rmvideo.cel.cast.{c.cast}")
            ch = mod.build(c.view, res=c.res, ink=c.ink, prop=c.prop)
            if c.light != (1.0, 1.0, 1.0):
                for parts in ch.slots.values():
                    for p in parts:
                        p.image = tint(p.image, c.light)
            self.cast[key] = ch
            self.poses[c.cast] = mod.POSES
        return self.cast[key], self.poses[c.cast]

    def layers(self, name: str, blur: float = 0.0) -> list[tuple[Layer, Image.Image]]:
        if name not in self.sets:
            import importlib
            self.sets[name] = importlib.import_module(f"rmvideo.cel.sets.{name}").build()
        ls = self.sets[name]
        if blur <= 0:
            return [(L, L.image) for L in ls]
        key = (name, blur)
        if key not in self.blurred:
            self.blurred[key] = [L.blurred(blur) if L.parallax <= 1.0 else L.image for L in ls]
        return list(zip(ls, self.blurred[key]))


def tint(img: Image.Image, f: tuple[float, float, float]) -> Image.Image:
    """Nhân RGB với hệ số ánh sáng (giữ alpha): bảng cơ sở không đổi, chỉ phủ lớp ánh sáng (prompt 5.2)."""
    from PIL import Image
    r, g, b, a = img.split()
    out = Image.merge("RGB", (r.point(lambda v: min(255, int(v * f[0]))), g.point(lambda v: min(255, int(v * f[1]))),
                              b.point(lambda v: min(255, int(v * f[2])))))
    out.putalpha(a)
    return out


def pose_name_at(poses: Sequence[tuple[float, str]], t: float, dur: float) -> str:
    """Tên tư thế đang giữ ở giây t: tư thế mới thay tư thế cũ khi đã chuyển được nửa đường (đổi đạo cụ lúc tay đang
    đi giữa hai tư thế, mắt không bắt được)."""
    name = poses[0][1] if poses else "rest"
    for k, (t0, n) in enumerate(poses):
        if k == 0 or t >= t0 + dur / 2:
            name = n
    return name


def layer_matrix(cam: Cam, layer: Layer, img: Image.Image) -> Mat:
    return mat_mul(cam.matrix(layer.parallax), (1.0, 0.0, W / 2 - img.width / 2, 0.0, 1.0, H / 2 - img.height / 2))


def compose(shot: Shot, t: float, stage: Stage, static: bool = False, silhouette: tuple | None = None,
            no_set: bool = False) -> Image.Image:
    """Khung RGBA trước hậu kỳ tại giây t của cảnh. static: tắt thở / gật / chớp (đo nhấp nháy mực)."""
    from PIL import Image
    cam = shot.cam(0.0 if static else t)
    frame = Image.new("RGBA", (W, H), (34, 38, 64, 255) if not silhouette else (236, 230, 220, 255))
    layers = [] if no_set or silhouette else stage.layers(shot.set, shot.blur_bg)
    for L, img in layers:
        if L.parallax <= 1.0:
            blit_layer(frame, img, layer_matrix(cam, L, img))
    cm = cam.matrix(1.0)
    for i, c in enumerate(shot.chars):
        ch, poses = stage.character(c)
        tt = 0.0 if static else t
        pose = pose_at([(t0, poses[name]) for t0, name in c.poses], tt, c.pose_dur)
        blinker = None if static else Blinker(c.seed * 97 + i, shot.dur, FPS)
        face = face_at(c.faces, tt, blinker)
        if not static:
            pose["head"] = pose.get("head", 0.0) + bob(t, 1.2, 1.3 + 0.2 * i)
        off = {"torso": breathe(tt, 3.0)} if not static else None
        pos = c.pos(tt) if callable(c.pos) else c.pos
        active = {"head": f"head_{face}"}
        if "prop" in ch.slots:          # 1.19.0: đạo cụ theo tư thế (phone_ear cầm điện thoại, facepalm / think tay không)
            default = ch.slots["prop"][0].name.removeprefix("prop_")
            active["prop"] = "prop_" + human.prop_for(pose_name_at(c.poses, tt, c.pose_dur), default)
        ch.draw(frame, pos, pose, c.scale / c.res, flip=c.flip, offsets=off, active=active, cam=cm,
                silhouette=silhouette)                   # bộ phận vẽ ở res× -> chia lại để kích thước thế giới không đổi
    for L, img in layers:
        if L.parallax > 1.0:
            blit_layer(frame, img, layer_matrix(cam, L, img))
    return frame
