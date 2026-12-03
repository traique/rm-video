"""Rig nhân vật (prompt 9.3): mỗi nhân vật = các bộ phận (ảnh RGBA cache sẵn, vẽ một lần) + điểm xoay + điểm gắn con;
mỗi khung tính ma trận khớp (xoay, dịch, tỷ lệ) rồi affine bằng Pillow, ghép theo z. Không vẽ lại bộ phận trong vòng lặp.

Toạ độ: ảnh bộ phận có `pivot` (điểm xoay, px trong ảnh) và `attach` (tên -> điểm gắn con, px trong ảnh). Góc độ (deg)
dương = quay theo chiều kim đồng hồ trên màn hình (y hướng xuống). Một `slot` có thể có nhiều biến thể (đầu theo biểu cảm);
`active` chọn biến thể lúc vẽ."""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:          # Pillow chỉ nạp lúc dựng hình (Kaggle): Botkeep không cài mà vẫn import story / cel_auto
    from PIL import Image

Pt = tuple[float, float]
Mat = tuple[float, float, float, float, float, float]      # (a, b, c, d, e, f): x' = a x + b y + c ; y' = d x + e y + f


def mat_mul(m: Mat, n: Mat) -> Mat:
    a, b, c, d, e, f = m
    g, h, i, j, k, l_ = n
    return (a * g + b * j, a * h + b * k, a * i + b * l_ + c, d * g + e * j, d * h + e * k, d * i + e * l_ + f)


def mat_apply(m: Mat, p: Pt) -> Pt:
    a, b, c, d, e, f = m
    return (a * p[0] + b * p[1] + c, d * p[0] + e * p[1] + f)


def mat_inv(m: Mat) -> Mat:
    a, b, c, d, e, f = m
    det = a * e - b * d or 1e-9
    ia, ib, id_, ie = e / det, -b / det, -d / det, a / det
    return (ia, ib, -(ia * c + ib * f), id_, ie, -(id_ * c + ie * f))


def mat_trs(tx: float, ty: float, deg: float = 0.0, sx: float = 1.0, sy: float | None = None) -> Mat:
    sy = sx if sy is None else sy
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (c * sx, -s * sy, tx, s * sx, c * sy, ty)


@dataclass
class Part:
    name: str
    image: Image.Image
    pivot: Pt
    z: int = 0
    attach: dict[str, Pt] = field(default_factory=dict)


@dataclass
class Bone:
    slot: str                  # tên khớp / slot
    parent: str | None         # slot cha
    at: str | None             # tên điểm gắn trên cha


class Character:
    def __init__(self, name: str):
        self.name = name
        self.slots: dict[str, list[Part]] = {}
        self.bones: dict[str, Bone] = {}
        self.order: list[str] = []

    def add(self, slot: str, part: Part, parent: str | None = None, at: str | None = None) -> None:
        if slot not in self.slots:
            self.slots[slot] = []
            self.bones[slot] = Bone(slot, parent, at)
            self.order.append(slot)
        self.slots[slot].append(part)

    def part(self, slot: str, active: Mapping[str, str] | None = None) -> Part:
        want = (active or {}).get(slot)
        for p in self.slots[slot]:
            if want is None or p.name == want:
                return p
        return self.slots[slot][0]

    def matrices(self, root: Pt, pose: Mapping[str, float], scale: float = 1.0, flip: bool = False,
                 offsets: Mapping[str, Pt] | None = None, active: Mapping[str, str] | None = None) -> dict[str, Mat]:
        """Ma trận thuận (ảnh bộ phận -> khung) cho mọi slot. `pose`: slot -> góc (deg) quanh pivot. `offsets`: slot ->
        (dx, dy) dịch thêm trong hệ cha (thở, nhún). `flip`: lật trái-phải quanh root."""
        out: dict[str, Mat] = {}
        base: Mat = (-scale if flip else scale, 0.0, root[0], 0.0, scale, root[1])
        for slot in self.order:                      # cha luôn được thêm trước con (thứ tự add)
            b = self.bones[slot]
            p = self.part(slot, active)
            off = (offsets or {}).get(slot, (0.0, 0.0))
            if b.parent is None:
                parent_m, anchor = base, (off[0], off[1])
            else:
                parent_m = out[b.parent]
                pp = self.part(b.parent, active)
                ax, ay = pp.attach[b.at or slot]
                anchor = (ax + off[0], ay + off[1])
            local = mat_mul(mat_trs(anchor[0], anchor[1], pose.get(slot, 0.0)),
                            (1.0, 0.0, -p.pivot[0], 0.0, 1.0, -p.pivot[1]))
            out[slot] = mat_mul(parent_m, local)
        return out

    def draw(self, canvas: Image.Image, root: Pt, pose: Mapping[str, float], scale: float = 1.0, flip: bool = False,
             offsets: Mapping[str, Pt] | None = None, active: Mapping[str, str] | None = None, cam: Mat | None = None,
             silhouette: tuple | None = None) -> None:
        """Vẽ nhân vật lên `canvas` (RGBA, kích thước khung). `cam`: ma trận máy quay (thế giới -> màn hình) áp sau cùng.
        `silhouette`: màu -> tô đặc theo alpha (kiểm silhouette)."""
        ms = self.matrices(root, pose, scale, flip, offsets, active)
        items = sorted(((self.part(s, active).z, s) for s in self.order))
        for _, slot in items:
            m = ms[slot]
            if cam is not None:
                m = mat_mul(cam, m)
            blit(canvas, self.part(slot, active).image, m, silhouette)


def blit(canvas: Image.Image, img: Image.Image, m: Mat, silhouette: tuple | None = None,
         resample: Image.Resampling | None = None) -> None:
    """Affine `img` theo ma trận thuận `m` rồi ghép alpha lên `canvas`, chỉ trong hộp bao (nhanh hơn transform cả khung).
    Bộ phận nhân vật: BICUBIC (nét sắc, mặc định); lớp nền lớn: BILINEAR (nhanh gấp đôi, mắt không phân biệt được)."""
    from PIL import Image
    w, h = img.size
    xs, ys = zip(*(mat_apply(m, p) for p in ((0, 0), (w, 0), (0, h), (w, h))))
    x0, y0 = max(0, int(math.floor(min(xs)))), max(0, int(math.floor(min(ys))))
    x1, y1 = min(canvas.width, int(math.ceil(max(xs)))), min(canvas.height, int(math.ceil(max(ys))))
    if x1 <= x0 or y1 <= y0:
        return
    inv = mat_inv(m)
    a, b, c, d, e, f = inv
    data = (a, b, a * x0 + b * y0 + c, d, e, d * x0 + e * y0 + f)
    piece = img.transform((x1 - x0, y1 - y0), Image.Transform.AFFINE, data,
                          resample=Image.Resampling.BICUBIC if resample is None else resample)
    if silhouette is not None:
        solid = Image.new("RGBA", piece.size, (*silhouette[:3], 255))
        solid.putalpha(piece.getchannel("A"))
        piece = solid
    canvas.alpha_composite(piece, dest=(x0, y0))


def blit_layer(canvas: Image.Image, img: Image.Image, m: Mat) -> None:
    from PIL import Image
    blit(canvas, img, m, resample=Image.Resampling.BILINEAR)
