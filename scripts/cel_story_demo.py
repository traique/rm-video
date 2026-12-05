"""C3: dựng trọn một truyện cel ở máy thường (không Kaggle), giọng Kokoro nếu cài, không thì «silent».

    python scripts/cel_story_demo.py [--tts silent|kokoro|chatterbox] [--fps 30] [--shots 0] [--procs N] [--out samples/cel/story]
    python scripts/cel_story_demo.py --story path/to/story.json

Không có --story: dùng kịch bản mẫu story.example_story()."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rmvideo.cel import job, render, story  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tts", default="silent")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--shots", type=int, default=0)
    ap.add_argument("--procs", type=int, default=render.procs_for())
    ap.add_argument("--story", default="")
    ap.add_argument("--out", default="samples/cel/story")
    a = ap.parse_args()
    st = json.load(open(a.story, encoding="utf-8")) if a.story else story.example_story()
    tmp = os.path.join(a.out, "tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    res = job.run_sync({"story": st, "tts": a.tts, "procs": a.procs, "preview": {"fps": a.fps, "shots": a.shots}}, tmp, print)
    if res.get("video"):
        shutil.move(res["video"], os.path.join(a.out, "output.mp4"))
        for name, p in (res.get("files") or {}).items():
            shutil.move(p, os.path.join(a.out, name))
    print(json.dumps({k: v for k, v in res.items() if k not in ("video", "files")}, ensure_ascii=False, indent=1))
    print(f"tổng {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
