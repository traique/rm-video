"""C1b: bảng duyệt bối cảnh — mỗi bối cảnh một khung dựng thật (nhân vật đứng / ngồi ở MARKS, ánh sáng, hậu kỳ).

    python scripts/cel_sets_sheet.py [--out samples/cel/sets] [--only diner,office]

Xuất: <set>.png từng bối cảnh (1080×1920) và contact.png (lưới thu nhỏ cả bộ)."""
from __future__ import annotations

import argparse
import os
import sys
import time

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rmvideo.cel import H, PALETTE, W                                   # noqa: E402
from rmvideo.cel.camera import Cam                                      # noqa: E402
from rmvideo.cel.post import Post                                       # noqa: E402
from rmvideo.cel.sets import SETS, info                                 # noqa: E402
from rmvideo.cel.shot import CharSpec, Shot, Stage, compose             # noqa: E402
from rmvideo.cel.subtitle import FONT_PATH                              # noqa: E402

# bối cảnh -> [(mark, cast, pose, face)]
CASTING = {
    "apartment_night": [("left", "dale", "cross_arms", "neutral"), ("right", "haskett", "point", "angry")],
    "apartment_day": [("sofa", "dale", "sit", "neutral"), ("right", "maya", "phone_ear", "smile")],
    "office": [("boss", "haskett", "point", "angry"), ("visitor", "dale", "hold_prop", "surprised")],
    "diner": [("server", "maya", "hands_hips", "angry"), ("customer", "brenda", "sit", "angry"), ("walk_in", "sam", "rest", "neutral")],
    "hoa_yard": [("homeowner", "dale", "shrug", "neutral"), ("karen", "brenda", "point", "angry")],
    "store_counter": [("clerk", "maya", "rest", "neutral"), ("customer", "brenda", "point", "angry")],
    "dmv": [("clerk", "haskett", "rest", "neutral"), ("citizen", "dale", "hold_prop", "neutral"), ("waiting", "sam", "sit", "neutral")],
    "car_interior": [("driver", "dale", "rest", "surprised"), ("passenger", "sam", "rest", "neutral")],
    "meeting_room": [("head", "brenda", "arms_out", "angry"), ("left", "dale", "sit", "neutral"), ("right", "maya", "sit", "smile")],
}


def render(name: str, stage: Stage) -> Image.Image:
    si = info(name)
    chars = []
    for i, (mark, cast, pose, face) in enumerate(CASTING[name]):
        m = si.marks[mark]
        chars.append(CharSpec(cast, m.view, (m.x, m.y), 1.0, poses=((0.0, pose),), faces=((0.0, face),), flip=m.flip,
                              seed=30 + i, light=si.light))
    shot = Shot(name, 2.0, name, lambda t: Cam(540, 1000, 1.06), chars)
    frame = compose(shot, 0.8, stage)
    return Image.fromarray(Post(W, H)(frame.convert("RGB"), 0))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="samples/cel/sets")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    names = [n for n in SETS if not args.only or n in args.only.split(",")]
    stage = Stage()
    t0 = time.time()
    tiles = []
    for name in names:
        im = render(name, stage)
        im.save(os.path.join(args.out, f"{name}.png"))
        tiles.append((name, im.resize((360, 640), Image.Resampling.LANCZOS)))
        print("set:", name, f"{time.time() - t0:.0f}s")
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 380 + 20, rows * 690 + 20), PALETTE["cream"])
    d = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(FONT_PATH, 26)
    for i, (name, im) in enumerate(tiles):
        x, y = 20 + (i % cols) * 380, 20 + (i // cols) * 690
        sheet.paste(im, (x, y + 36))
        d.text((x, y + 4), name, font=font, fill=(60, 40, 30))
    sheet.save(os.path.join(args.out, "contact.png"))
    print("contact:", os.path.join(args.out, "contact.png"), f"xong {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
