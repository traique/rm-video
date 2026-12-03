"""Bối cảnh: mỗi tệp một bối cảnh, `build(res)` trả list `Layer` (xa / giữa / gần) để parallax (prompt 5.4). Ánh sáng
theo thời điểm (đêm / ngày) phủ lên bảng màu cơ sở dạng nhân (multiply) — tính một lần khi dựng lớp, không gradient.

Mỗi tệp còn khai `DESC_EN` (mô tả cho người viết truyện), `LIGHT` (ánh sáng phủ lên nhân vật) và `MARKS` (điểm đứng /
ngồi có tên, xem `room.Mark`); `info(name)` gom lại cho kịch bản (C2)."""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:          # Pillow chỉ nạp lúc dựng hình (Kaggle): Botkeep không cài mà vẫn đọc info() cho kịch bản
    from PIL import Image

Color = tuple[int, int, int]

NIGHT = (0.56, 0.60, 0.88)           # bóng đêm: lam
LAMP = (1.00, 0.80, 0.66)            # vùng đèn: cá hồi
MOON = (0.80, 0.82, 1.00)


def mul(c: Color, f: tuple[float, float, float]) -> Color:
    return (min(255, int(c[0] * f[0])), min(255, int(c[1] * f[1])), min(255, int(c[2] * f[2])))


@dataclass
class Layer:
    name: str
    image: Image.Image            # RGBA, đặt tâm ở (W/2, H/2) thế giới
    parallax: float               # xa < 1 < gần
    blur: float = 0.0             # cận cảnh: làm mờ nhẹ 4–8 px (prompt 5.4)

    def blurred(self, px: float) -> Image.Image:
        if px <= 0:
            return self.image
        from PIL import Image, ImageFilter
        im = self.image.filter(ImageFilter.GaussianBlur(px))
        return Image.blend(im, Image.new("RGBA", im.size, (90, 95, 130, 255)), 0.12)    # giảm tương phản


SETS = ("apartment_night", "apartment_day", "office", "diner", "hoa_yard", "store_counter", "dmv", "car_interior", "meeting_room")


@dataclass(frozen=True)
class SetInfo:
    name: str
    desc_en: str
    light: tuple[float, float, float]
    marks: dict[str, Any]                       # tên -> room.Mark


def info(name: str) -> SetInfo:
    if name not in SETS:
        raise KeyError(name)
    mod = importlib.import_module(f"rmvideo.cel.sets.{name}")
    return SetInfo(name, mod.DESC_EN, tuple(mod.LIGHT), dict(mod.MARKS))
