"""Hậu kỳ (prompt 9.4), đúng thứ tự: (1 thu về 1080×1920 — khung đã ghép ở 1× nên bỏ qua) 2 Gaussian 1 px, 3 unsharp
(bán kính 5, 60%), 4 quang sai màu (R +2 px, B −2 px, tăng dần về mép), 5 bloom (vùng > 200, blur 24 px ở nửa phân giải,
cộng 25%), 6 ngả ấm (R ×1,04, B ×0,97), 7 đen nâu #1a0f0b, 8 vignette 18% ở góc, 9 hạt phim 3/255 seed theo khung.
Giữ uint8, chỉ đổi float32 cục bộ từng bước, một khung trong RAM."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

from rmvideo.cel import BLACK_LIFT, H, W

_CA_PX = 2
_BLOOM_T = 200
_BLOOM_GAIN = 0.25
_VIGNETTE = 0.18
_GRAIN = 3.0


class Post:
    def __init__(self, w: int = W, h: int = H):
        self.w, self.h = w, h
        xs = (np.arange(w, dtype=np.float32) - w / 2) / (w / 2)
        ys = (np.arange(h, dtype=np.float32) - h / 2) / (h / 2)
        self.ca_w = np.clip(np.abs(xs), 0, 1) ** 2                              # 0 giữa -> 1 mép (theo trục ngang)
        r2 = (xs[None, :] ** 2 + ys[:, None] ** 2) / 2.0                        # góc = 1
        self.vig = (1.0 - _VIGNETTE * r2).astype(np.float32)[:, :, None]
        lift = np.array(BLACK_LIFT, dtype=np.float32)
        self.lift = lift[None, None, :]
        self.lift_k = ((255.0 - lift) / 255.0)[None, None, :]

    def __call__(self, img: Image.Image, frame: int) -> np.ndarray:
        """PIL RGB -> ndarray uint8 (H, W, 3) đã hậu kỳ."""
        img = img.filter(ImageFilter.GaussianBlur(1.0))                                   # 2
        img = img.filter(ImageFilter.UnsharpMask(radius=5, percent=60, threshold=0))      # 3
        a = np.asarray(img, dtype=np.uint8)
        f = a.astype(np.float32)
        # 4 quang sai màu
        r_sh = np.roll(f[:, :, 0], _CA_PX, axis=1)
        b_sh = np.roll(f[:, :, 2], -_CA_PX, axis=1)
        w = self.ca_w[None, :]
        f[:, :, 0] = f[:, :, 0] * (1 - w) + r_sh * w
        f[:, :, 2] = f[:, :, 2] * (1 - w) + b_sh * w
        # 5 bloom ở nửa phân giải
        half = Image.fromarray(np.clip(f, 0, 255).astype(np.uint8)).reduce(2)
        hb = np.asarray(half, dtype=np.float32)
        bright = np.clip((hb.max(axis=2) - _BLOOM_T) / (255 - _BLOOM_T), 0, 1)
        bl = Image.fromarray((bright * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(12))
        bloom = np.asarray(bl.resize((self.w, self.h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
        f += (bloom * _BLOOM_GAIN * 255.0)[:, :, None]
        # 6 ngả ấm
        f[:, :, 0] *= 1.04
        f[:, :, 2] *= 0.97
        # 7 đen nâu
        f = self.lift + np.clip(f, 0, 255) * self.lift_k
        # 8 vignette
        f *= self.vig
        # 9 hạt phim
        rnd = np.random.default_rng(frame + 1)
        f += rnd.normal(0.0, _GRAIN, size=(self.h, self.w)).astype(np.float32)[:, :, None]
        return np.clip(f, 0, 255).astype(np.uint8)
