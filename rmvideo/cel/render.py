"""Chạy và ghi (prompt 9.5, 10): không ghi PNG từng khung — khung thô rgb24 pipe vào ffmpeg qua stdin; mỗi cảnh một MP4
rồi nối bằng concat; bị ngắt thì chạy tiếp từ cảnh dở; số tiến trình = số nhân CPU − 1 (≥1), cảnh chia đều; in giây / khung
sau 30 khung đầu và ước tính tổng. Xuất H.264 yuv420p CRF 17, +faststart."""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterable

import numpy as np
from PIL import Image, ImageFilter

from rmvideo.cel import FPS, H, W

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"


def procs_for(cpu: int | None = None) -> int:
    n = cpu or os.cpu_count() or 1
    return max(1, n - 1)


def preset_for(cpu: int | None = None) -> str:
    """Preset x264 cho đoạn TRUNG GIAN (từng cảnh, ghi trong tiến trình dựng): veryfast + crf 16 gần như không mất gì, nhường
    CPU cho việc vẽ; bản ra cuối mới nén kỹ (job._mux: medium, crf 23, tune animation). Trước 1.16.0 là «slow» crf 17 trên
    máy > 2 nhân: hạt phim làm bản 71 s nặng 408 MB (46 Mb/s) — Botkeep tải về từ Kaggle không nổi."""
    return "veryfast"


FINAL = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "23", "-tune", "animation", "-maxrate", "12M",
         "-bufsize", "24M", "-g", "60"]


class Encoder:
    """Mở ffmpeg nhận rawvideo rgb24 qua stdin."""

    def __init__(self, path: str, fps: int = FPS, w: int = W, h: int = H, crf: int = 16, preset: str | None = None):
        self.path = path
        cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
               "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), "-preset", preset or preset_for(),
               "-movflags", "+faststart", path]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def write(self, frame: np.ndarray) -> None:
        assert self.p.stdin is not None
        self.p.stdin.write(np.ascontiguousarray(frame, dtype=np.uint8).tobytes())

    def close(self) -> None:
        assert self.p.stdin is not None
        self.p.stdin.close()
        err = self.p.stderr.read().decode("utf-8", "replace") if self.p.stderr else ""
        if self.p.wait() != 0:
            raise RuntimeError(f"ffmpeg lỗi khi ghi {self.path}: {err[-400:]}")


def encode(frames: Iterable[np.ndarray], path: str, fps: int = FPS, log: Callable[[str], None] = print,
           total: int | None = None, label: str = "") -> float:
    """Ghi dãy khung; trả giây / khung trung bình. In tốc độ sau 30 khung đầu + ước tính."""
    enc = Encoder(path, fps)
    t0 = time.time()
    n = 0
    try:
        for fr in frames:
            enc.write(fr)
            n += 1
            if n == 30:
                spf = (time.time() - t0) / n
                est = f", ước tính {spf * total:.0f}s cho {total} khung" if total else ""
                log(f"{label}{spf:.3f} giây/khung sau 30 khung{est}")
    finally:
        enc.close()
    return (time.time() - t0) / max(1, n)


def concat(paths: list[str], out: str) -> None:
    lst = out + ".txt"
    with open(lst, "w", encoding="utf-8") as f:
        for p in paths:
            f.write(f"file '{os.path.abspath(p)}'\n")
    r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                        "-movflags", "+faststart", out], capture_output=True, text=True)
    os.remove(lst)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg concat lỗi: " + r.stderr[-400:])


def whip_pan(a: Image.Image, b: Image.Image, n: int = 5, direction: int = 1, blur: int = 48) -> list[Image.Image]:
    """Lia nhanh (prompt 6): `n` khung (4–6) có motion blur ngang, khung cuối cảnh A trượt ra, khung đầu cảnh B trượt vào."""
    out = []
    w = a.width
    for i in range(n):
        u = (i + 1) / (n + 1)
        off = int(direction * u * w)
        fr = Image.new("RGB", a.size)
        fr.paste(a, (-off, 0))
        fr.paste(b, (w - off if direction > 0 else -w - off, 0))
        k = int(blur * (1 - abs(2 * u - 1)) ** 0.5) + 6
        fr = fr.filter(ImageFilter.BoxBlur((k, 0)))
        out.append(fr)
    return out


def contact_sheet(frames: list[Image.Image], cols: int = 4, cell: tuple[int, int] = (270, 480),
                  labels: list[str] | None = None) -> Image.Image:
    """Lưới khung có đánh số (prompt bước 3)."""
    from PIL import ImageDraw, ImageFont

    from rmvideo.cel.subtitle import FONT_PATH
    rows = (len(frames) + cols - 1) // cols
    pad = 16
    sheet = Image.new("RGB", (cols * (cell[0] + pad) + pad, rows * (cell[1] + pad + 28) + pad), (34, 30, 28))
    font = ImageFont.truetype(FONT_PATH, 22)
    d = ImageDraw.Draw(sheet)
    for i, fr in enumerate(frames):
        r, c = divmod(i, cols)
        x = pad + c * (cell[0] + pad)
        y = pad + r * (cell[1] + pad + 28)
        sheet.paste(fr.convert("RGB").resize(cell, Image.Resampling.LANCZOS), (x, y + 28))
        d.text((x, y + 2), f"{i + 1}. {labels[i] if labels and i < len(labels) else ''}", font=font, fill=(240, 230, 210))
    return sheet
