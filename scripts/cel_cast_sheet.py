"""C1: bảng duyệt dàn nhân vật, render bằng chính pipeline (kế hoạch mục 2: duyệt MỘT lần khi dựng kho).

    python scripts/cel_cast_sheet.py [--out samples/cel/cast]

Xuất: <key>.png (3 góc × 5 biểu cảm + toàn thân 3 góc + silhouette) cho từng người, lineup.png (cả dàn đứng cạnh nhau, cùng
tỷ lệ), poses.png (kho tư thế dùng chung trên 2 người), two-shot.png (Dale đối mặt Haskett trong căn hộ đêm, có hậu kỳ)."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import time

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rmvideo.cel import H, PALETTE, W                                   # noqa: E402
from rmvideo.cel.camera import Cam                                      # noqa: E402
from rmvideo.cel.cast import FACES, VIEWS, human                        # noqa: E402
from rmvideo.cel.post import Post                                       # noqa: E402
from rmvideo.cel.shot import CharSpec, Shot, Stage, compose             # noqa: E402
from rmvideo.cel.subtitle import FONT_PATH                              # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rmvideo", "cel", "data.json")
TXT = (60, 40, 30)


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size)


def body_crop(ch, pose: dict, face: str = "neutral", silhouette: tuple | None = None, flip: bool = False) -> Image.Image:
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ch.draw(im, (540, 1180), pose, 1.0, flip=flip, active={"head": f"head_{face}"}, silhouette=silhouette)
    return im.crop((120, 380, 960, 1580))


def character_sheet(key: str, info: dict, out_dir: str) -> str:
    mod = importlib.import_module(f"rmvideo.cel.cast.{key}")
    heads = {v: mod.build(v, prop=False) for v in VIEWS}
    hw = max(heads[v].part("head").image.width for v in VIEWS) + 10
    hh = max(heads[v].part("head").image.height for v in VIEWS) + 10
    sheet = Image.new("RGB", (5 * hw + 60, 3 * hh + 1000), PALETTE["cream"])
    d = ImageDraw.Draw(sheet)
    d.text((30, 10), f"{info['name']} — {info['role']}, {info['age']}: {info['look_vi']}", font=font(28), fill=TXT)
    for vi, v in enumerate(VIEWS):
        for fi, f in enumerate(FACES):
            p = heads[v].part("head", {"head": f"head_{f}"})
            sheet.paste(p.image, (30 + fi * hw, 60 + vi * hh), p.image)
            d.text((40 + fi * hw, 60 + vi * hh), f"{v} / {f}", font=font(26), fill=TXT)
    y0 = 3 * hh + 80
    for vi, v in enumerate(VIEWS):
        ch = mod.build(v)
        body = body_crop(ch, mod.POSES["rest"]).resize((420, 600), Image.Resampling.LANCZOS)
        sil = body_crop(ch, mod.POSES["rest"], silhouette=(20, 12, 10)).resize((420, 600), Image.Resampling.LANCZOS)
        x = 30 + vi * (hw * 5 // 3)
        sheet.paste(body, (x, y0 + 40), body)
        sheet.paste(sil, (x + 300, y0 + 40), sil)
        d.text((x, y0), f"{v}: toàn thân + silhouette", font=font(26), fill=TXT)
    d.text((30, y0 + 660), f"giọng Kokoro: {info['voice']} · đạo cụ: {info['prop']} · cửa: {', '.join(info['doors']) or '(phản ứng)'}",
           font=font(24), fill=TXT)
    d.text((30, y0 + 700), info["personality_vi"], font=font(24), fill=TXT)
    path = os.path.join(out_dir, f"{key}.png")
    sheet.save(path)
    return path


def lineup(keys: list[str], data: dict, out_dir: str) -> str:
    """Cả dàn đứng cạnh nhau, cùng tỷ lệ thế giới: so chiều cao, bề ngang, silhouette, màu nhận diện."""
    cw, chh = 560, 820
    sheet = Image.new("RGB", (cw * len(keys) + 40, chh * 2 + 120), PALETTE["cream"])
    d = ImageDraw.Draw(sheet)
    for row, v in enumerate(("three_quarter", "front")):
        for i, key in enumerate(keys):
            mod = importlib.import_module(f"rmvideo.cel.cast.{key}")
            ch = mod.build(v)
            pose = {"dale": "hold_prop", "maya": "phone_ear", "haskett": "point", "brenda": "hands_hips", "sam": "rest"}.get(key, "rest")
            face = {"dale": "neutral", "maya": "smile", "haskett": "angry", "brenda": "angry", "sam": "neutral"}.get(key, "neutral")
            im = body_crop(ch, mod.POSES[pose], face)
            im = im.resize((im.width * 2 // 3, im.height * 2 // 3), Image.Resampling.LANCZOS)
            sheet.paste(im, (20 + i * cw, 60 + row * chh), im)
            if row == 0:
                info = data["characters"][key]
                d.text((30 + i * cw, 10), f"{info['name']} ({info['role']}, {info['age']})", font=font(30), fill=TXT)
    d.text((30, chh * 2 + 70), "Cùng rig `human`, cùng nét, cùng tỷ lệ thế giới. Hàng trên: ba phần tư + tư thế riêng; hàng dưới: nhìn thẳng.",
           font=font(24), fill=TXT)
    path = os.path.join(out_dir, "lineup.png")
    sheet.save(path)
    return path


def poses_sheet(keys: list[str], out_dir: str) -> str:
    names = [n for n in human.POSES if n not in ("hold_letter", "letter_high")]
    cw, chh = 300, 430
    sheet = Image.new("RGB", (cw * len(names) + 40, (chh + 40) * len(keys) + 40), PALETTE["cream"])
    d = ImageDraw.Draw(sheet)
    for row, key in enumerate(keys):
        mod = importlib.import_module(f"rmvideo.cel.cast.{key}")
        ch = mod.build("three_quarter")
        for i, n in enumerate(names):
            im = body_crop(ch, human.POSES[n]).resize((280, 400), Image.Resampling.LANCZOS)
            sheet.paste(im, (20 + i * cw, 40 + row * (chh + 40)), im)
            if row == 0:
                d.text((24 + i * cw, 8), n, font=font(24), fill=TXT)
    path = os.path.join(out_dir, "poses.png")
    sheet.save(path)
    return path


def two_shot(out_dir: str) -> str:
    """Dale đối mặt Haskett trong căn hộ đêm: khung dựng thật (bối cảnh + ánh sáng + hậu kỳ) để xem hai người chung khung."""
    st = Stage()
    light = (0.97, 0.84, 0.80)
    shot = Shot("two-shot", 2.0, "apartment_night", lambda t: Cam(540, 1000, 1.08), [
        CharSpec("haskett", "three_quarter", (300, 1200), 1.0, poses=((0.0, "point"),), faces=((0.0, "angry"),), seed=21,
                 light=light),
        CharSpec("dale", "three_quarter", (800, 1190), 1.0, poses=((0.0, "cross_arms"),), faces=((0.0, "neutral"),), flip=True,
                 seed=22, light=light),
    ])
    frame = compose(shot, 0.8, st)
    post = Post(W, H)
    out = Image.fromarray(post(frame.convert("RGB"), 0))
    path = os.path.join(out_dir, "two-shot.png")
    out.save(path)
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="samples/cel/cast")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    data = json.load(open(DATA, encoding="utf-8"))
    keys = [k for k in data["characters"] if not args.only or k in args.only.split(",")]
    t0 = time.time()
    for key in keys:
        print("sheet:", character_sheet(key, data["characters"][key], args.out))
    print("lineup:", lineup(keys, data, args.out))
    print("poses:", poses_sheet([k for k in ("dale", "haskett") if k in keys], args.out))
    if {"dale", "haskett"} <= set(keys):
        print("two-shot:", two_shot(args.out))
    print(f"xong {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
