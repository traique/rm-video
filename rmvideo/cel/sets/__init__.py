"""Bối cảnh: mỗi tệp một bối cảnh, `build(res)` trả list `Layer` (xa / giữa / gần) để parallax (prompt 5.4). Ánh sáng
theo thời điểm (đêm / ngày) phủ lên bảng màu cơ sở dạng nhân (multiply) — tính một lần khi dựng lớp, không gradient."""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageFilter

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
        im = self.image.filter(ImageFilter.GaussianBlur(px))
        return Image.blend(im, Image.new("RGBA", im.size, (90, 95, 130, 255)), 0.12)    # giảm tương phản
