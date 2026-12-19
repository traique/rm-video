"""Kiểm tra tự động (prompt 11): % khung có chuyển động (chênh lệch tuyệt đối trung bình ảnh xám giữa khung t và t−1
> 1,0/255), nhấp nháy mực khi nhân vật đứng yên (< 0,5/255 trong vùng nét), phụ đề trong vùng an toàn. Kết quả ghi vào
report.md cùng phần «chưa đạt» nói thật."""
from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterable

import numpy as np
from PIL import Image

from rmvideo.cel import H, W

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
MOTION_T = 1.0 / 255
FLICKER_T = 0.5 / 255


def gray_frames(path: str, w: int = W, h: int = H) -> Iterable[np.ndarray]:
    """Giải mã MP4 thành khung xám 1080×1920 (float 0..1), từng khung một."""
    p = subprocess.Popen([FFMPEG, "-loglevel", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "gray",
                          "-s", f"{w}x{h}", "-"], stdout=subprocess.PIPE)
    assert p.stdout is not None
    n = w * h
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, dtype=np.uint8).reshape(h, w).astype(np.float32) / 255.0
    p.wait()


def motion_ratio(path: str) -> tuple[float, int, list[float]]:
    """(tỷ lệ khung có chuyển động, số khung, chênh lệch từng cặp)."""
    prev = None
    diffs: list[float] = []
    n = 0
    for g in gray_frames(path):
        n += 1
        if prev is not None:
            diffs.append(float(np.abs(g - prev).mean()))
        prev = g
    moving = sum(1 for d in diffs if d > MOTION_T)
    return (moving / len(diffs) if diffs else 0.0), n, diffs


def ink_flicker(frames: list[Image.Image], ink_mask: np.ndarray) -> float:
    """Chênh lệch trung bình trong vùng nét giữa các khung liên tiếp (khung TRƯỚC hậu kỳ, nhân vật và máy đứng yên).
    Nét cache theo seed cố định nên phải ≈ 0; con số này bắt lỗi nếu ai đó vẽ lại nét mỗi khung."""
    if len(frames) < 2 or ink_mask.sum() == 0:
        return 0.0
    arrs = [np.asarray(f.convert("L"), dtype=np.float32) / 255.0 for f in frames]
    return float(max(np.abs(a - b)[ink_mask].mean() for a, b in zip(arrs, arrs[1:])))


def ink_mask_of(frame: Image.Image, dark: int = 60) -> np.ndarray:
    g = np.asarray(frame.convert("L"))
    return g < dark


def changes_per_10s(diffs: list[float], fps: int, thresh: float = 6.0 / 255) -> float:
    """Số «đổi gì đó trên màn hình» mỗi 10 giây: đếm cặp khung chênh lệch lớn (cắt, lia, hành động mạnh) — thước đo của
    nhà tù 1k (bài 3 nhà tù: 13 đổi / 10 giây thay vì 4)."""
    if not diffs:
        return 0.0
    big = sum(1 for d in diffs if d > thresh)
    return big * 10.0 * fps / len(diffs)
