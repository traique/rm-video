"""Máy quay (prompt 6): đẩy / kéo, trôi ngang, zoom nhẹ liên tục, parallax 3 lớp; không đứng yên quá 1 giây. Thế giới =
toạ độ khung ở zoom 1 (máy quay ở (W/2, H/2)). Lớp có hệ số parallax k: dịch của máy quay nhân k, zoom nhân k (lớp xa
chuyển ít hơn, lớp gần nhiều hơn)."""
from __future__ import annotations

from dataclasses import dataclass

from rmvideo.cel import H, W
from rmvideo.cel.anim import ease_in_out, lerp
from rmvideo.cel.rig import Mat


@dataclass
class Cam:
    cx: float = W / 2
    cy: float = H / 2
    zoom: float = 1.0

    def matrix(self, parallax: float = 1.0) -> Mat:
        """Ma trận thế giới -> màn hình cho lớp có hệ số parallax."""
        z = 1.0 + (self.zoom - 1.0) * parallax
        ecx = W / 2 + (self.cx - W / 2) * parallax
        ecy = H / 2 + (self.cy - H / 2) * parallax
        return (z, 0.0, W / 2 - ecx * z, 0.0, z, H / 2 - ecy * z)


def push(t: float, dur: float, z0: float, z1: float, cx: float = W / 2, cy: float = H / 2,
         dx: float = 0.0, dy: float = 0.0) -> Cam:
    """Đẩy / kéo máy đều (tuyến tính, cảm giác «đang tiến») kèm trôi nhẹ (dx, dy) suốt cảnh."""
    u = max(0.0, min(1.0, t / dur))
    return Cam(cx + dx * u, cy + dy * u, lerp(z0, z1, u))


def drift(t: float, dur: float, x0: float, x1: float, y: float = H / 2, zoom: float = 1.0, zoom_to: float | None = None) -> Cam:
    """Trôi ngang mượt (ease in-out) từ x0 tới x1, zoom nhẹ dần nếu cho."""
    u = ease_in_out(t / dur)
    return Cam(lerp(x0, x1, u), y, lerp(zoom, zoom if zoom_to is None else zoom_to, t / dur if dur else 1.0))
