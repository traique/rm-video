"""(Kaggle) Chụp từng khung của mẫu cảnh HTML bằng Chromium (Playwright): mỗi khung = seek(t) rồi screenshot JPEG.

Không quay màn hình thời gian thực (giật, lệch giọng): mọi chuyển động trong scene.html là hàm của t, nên khung thứ f luôn
là đúng thời điểm f/fps — lời, hình, phụ đề khớp tuyệt đối, dựng lại ra y hệt. Đo trên 4 lõi: ~40 ms/khung 1080×1920 JPEG
-> video 75 giây (2250 khung) ≈ 1,5 phút; chia cảnh cho WORKERS trình duyệt chạy song song.
Chromium: EDU_CHROMIUM (đường dẫn) > bản Playwright tự cài (`python -m playwright install chromium`) > bản ở
/opt/pw-browsers. Thiếu thư viện hệ thống thì cài một lần bằng `playwright install --with-deps chromium`."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from rmvideo.media import ff

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "scene.html")
FONT = os.path.join(ff.ASSETS_DIR, "BeVietnamPro-ExtraBold.ttf")
JPEG_Q = 88
WORKERS = 2
FALLBACK_BIN = ("/opt/pw-browsers/chromium_headless_shell", "/opt/pw-browsers/chromium")
Log = Callable[[str], None]
_INSTALLED = {"deps": False}
_LOCK = threading.Lock()


def available() -> bool:
    try:
        import playwright  # noqa: F401
        return True
    except ImportError:
        return False


def file_url(path: str) -> str:
    from urllib.request import pathname2url
    return "file://" + pathname2url(os.path.abspath(path))


def scene_html(scene: dict, zoom: float = 1.0, template: str = TEMPLATE, font: str = FONT) -> str:
    """HTML của một cảnh: mẫu + dữ liệu cảnh (JSON) + font + zoom (dựng cỡ nhỏ để test)."""
    with open(template, encoding="utf-8") as f:
        html = f.read()
    data = json.dumps(scene, ensure_ascii=False).replace("</", "<\\/")
    return (html.replace("__FONT__", file_url(font) if os.path.isfile(font) else "")
                .replace("__ZOOM__", f"{zoom:.5f}").replace("__DATA__", data))


def _launch(p: Any, log: Log) -> Any:
    args = ["--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--font-render-hinting=none"]
    cands: list[str | None] = []
    env_bin = os.environ.get("EDU_CHROMIUM")
    if env_bin:
        cands.append(env_bin)
    cands.append(None)                                   # bản Playwright tự quản
    cands += [b for b in FALLBACK_BIN if os.path.exists(b)]
    last: Exception | None = None
    for b in cands:
        try:
            return p.chromium.launch(executable_path=b, args=args) if b else p.chromium.launch(args=args)
        except Exception as e:                           # thiếu trình duyệt / thiếu thư viện hệ thống
            last = e
            msg = str(e)
            if b is None and not _INSTALLED["deps"] and ("Executable doesn't exist" in msg or "install" in msg
                                                          or "error while loading shared libraries" in msg):
                with _LOCK:
                    if not _INSTALLED["deps"]:
                        _INSTALLED["deps"] = True
                        log("Chromium: cài Playwright chromium (+ thư viện hệ thống) một lần")
                        for cmd in ([sys.executable, "-m", "playwright", "install", "chromium"],
                                    [sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"]):
                            r = subprocess.run(cmd, capture_output=True, text=True)
                            if r.returncode == 0:
                                break
                try:
                    return p.chromium.launch(args=args)
                except Exception as e2:
                    last = e2
    raise RuntimeError(f"Không chạy được Chromium: {str(last)[:300]}")


def _capture_group(scenes: Sequence[dict], out_dir: str, W: int, H: int, fps: int, log: Log, keys: dict, work: str) -> int:
    from playwright.sync_api import sync_playwright
    n = 0
    zoom = W / 1080.0
    with sync_playwright() as p:
        browser = _launch(p, log)
        try:
            page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            for sc in scenes:
                path = os.path.join(work, f"scene_{sc['idx']:02d}.html")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(scene_html(sc, zoom))
                page.goto(file_url(path), wait_until="load")
                page.evaluate("() => window.ready")
                page.evaluate("() => window.setup()")
                f0, f1 = int(round(sc["start"] * fps)), int(round(sc["end"] * fps))
                key_f = int(round((sc["start"] + float(sc.get("key_at") or min(sc["len"] * 0.45, sc["voice_at"] + 1.2))) * fps))
                key_f = min(max(key_f, f0), max(f0, f1 - 1))
                for fr in range(f0, f1):
                    t = fr / fps - sc["start"]
                    page.evaluate("t => window.seek(t)", round(t, 4))
                    dst = os.path.join(out_dir, f"f_{fr:06d}.jpg")
                    page.screenshot(path=dst, type="jpeg", quality=JPEG_Q)
                    n += 1
                    if fr == key_f:
                        kp = os.path.join(out_dir, f"key_{sc['idx']:02d}.jpg")
                        page.screenshot(path=kp, type="jpeg", quality=92)
                        keys[int(sc["idx"])] = kp
        finally:
            browser.close()
    return n


def capture(scenes: Sequence[dict], out_dir: str, W: int = 1080, H: int = 1920, fps: int = 30,
            log: Log = logging.info, workers: int = WORKERS) -> dict:
    """scenes: mỗi cảnh có idx, start, end, len, voice_at, voice_dur + dữ liệu mẫu (template, title, items, pairs, image...).
    Ghi f_000000.jpg … liên tục theo thời gian cả video, và key_<idx>.jpg (khung chính từng cảnh). Trả {"frames", "keys"}."""
    os.makedirs(out_dir, exist_ok=True)
    work = os.path.join(out_dir, "html")
    os.makedirs(work, exist_ok=True)
    keys: dict = {}
    workers = max(1, min(int(workers), len(scenes)))
    groups: list[list[dict]] = [[] for _ in range(workers)]
    for i, sc in enumerate(sorted(scenes, key=lambda s: s["start"])):     # chia xen kẽ cho các worker nặng đều nhau
        groups[i % workers].append(sc)
    if workers == 1:
        total = _capture_group(groups[0], out_dir, W, H, fps, log, keys, work)
    else:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            total = sum(ex.map(lambda g: _capture_group(g, out_dir, W, H, fps, log, keys, work), groups))
    return {"frames": total, "keys": [keys[k] for k in sorted(keys)]}
