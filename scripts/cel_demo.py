"""Bản dựng thử C0 (docs/KE_HOACH_HOAT_HINH_CEL.md mục 9): 10 giây, một nhân vật (Dale), một bối cảnh (căn hộ đêm), 4 cảnh,
phụ đề Anh, chưa tiếng. Xuất vào samples/cel/: character-sheet.png (3 góc × 5 biểu cảm + toàn thân + silhouette +
bảng màu), set-apartment-night.png, contact-sheet.png, silhouette-check.png, test-10s-1080x1920-30fps.mp4, report.md.

    python scripts/cel_demo.py [--procs N] [--out samples/cel]
"""
from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import platform
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rmvideo.cel import FPS, H, PALETTE, W  # noqa: E402
from rmvideo.cel import check, render  # noqa: E402
from rmvideo.cel.camera import Cam, drift, push  # noqa: E402
from rmvideo.cel.cast import FACES, VIEWS  # noqa: E402
from rmvideo.cel.post import Post  # noqa: E402
from rmvideo.cel.shot import CharSpec, Shot, Stage, compose  # noqa: E402
from rmvideo.cel.subtitle import FONT_PATH, Subtitler, cards_for  # noqa: E402

OUT = "samples/cel"
TITLE = "he-raised-my-rent-400"

# ---- Kịch bản 10 giây (prompt 4: rơi vào cao trào trong 2 giây đầu; câu cuối gọi lại câu đầu) ----
NARRATION = [("My landlord raised my rent", 0.0, 2.5), ("four hundred dollars", 2.6, 3.8),
             ("the day I got laid off.", 3.8, 6.1), ("So I did", 6.3, 7.5), ("something he", 7.5, 8.7),
             ("never saw coming.", 8.7, 10.1)]
TITLES = ["He Raised My Rent $400 — So I Bought His Building",
          "How My Landlord Lost His Building Over $400",
          "He Did It the Day I Got Laid Off"]


LIGHT = (0.97, 0.84, 0.80)      # nhân vật đứng trong vệt đèn cây: ấm, hơi tối (prompt 5.2: lớp ánh sáng phủ lên bảng cơ sở)


def walk_pos(t: float) -> tuple[float, float]:
    return (430.0 + 95.0 * min(t, 2.2), 1180.0 + 4.0 * abs(np.sin(t * 9.0)))


SHOTS = [
    Shot("1 cận mặt — đọc thư", 2.6, "apartment_night",
         cam=lambda t: push(t, 2.6, 2.05, 2.30, cx=575, cy=700, dx=14, dy=-6),
         chars=[CharSpec("dale", "three_quarter", (540, 1180), 1.0, res=2.0, ink=2.3, seed=11, light=LIGHT,
                         poses=[(0.0, "letter_high"), (1.1, "hold_letter")], faces=[(0.0, "surprised"), (1.3, "angry")])],
         blur_bg=6.0, transition_out="whip", whip_dir=1, label="close-up, push-in"),
    Shot("2 trung cảnh — phản ứng", 2.5, "apartment_night",
         cam=lambda t: drift(t, 2.5, 480, 600, y=930, zoom=1.22, zoom_to=1.30),
         chars=[CharSpec("dale", "three_quarter", (540, 1180), 1.0, seed=12, light=LIGHT,
                         poses=[(0.0, "hold_letter"), (0.8, "arms_out"), (1.7, "crumple")],
                         faces=[(0.0, "angry"), (0.9, "surprised"), (1.8, "angry")])],
         transition_out="match", label="medium, drift"),
    Shot("3 toàn cảnh — bước đi", 2.5, "apartment_night",
         cam=lambda t: drift(t, 2.5, 500, 600, y=1000, zoom=1.0, zoom_to=0.95),
         chars=[CharSpec("dale", "three_quarter", walk_pos, 1.0, seed=13, pose_dur=0.32, light=LIGHT,
                         poses=[(0.0, "crumple"), (0.3, "walk_a"), (0.65, "walk_b"), (1.0, "walk_a"), (1.35, "walk_b"),
                                (1.7, "walk_a"), (2.05, "point")],
                         faces=[(0.0, "angry"), (1.5, "neutral")])],
         transition_out="whip", whip_dir=-1, label="wide, pull-out"),
    Shot("4 cận mặt — nụ cười", 2.6, "apartment_night",
         cam=lambda t: push(t, 2.6, 2.10, 2.32, cx=585, cy=700, dx=-10, dy=4),
         chars=[CharSpec("dale", "three_quarter", (540, 1180), 1.0, res=2.0, ink=2.3, seed=14, light=LIGHT,
                         poses=[(0.0, "rest"), (0.5, "fist_up")], faces=[(0.0, "neutral"), (0.8, "smile")])],
         blur_bg=6.0, transition_out="cut", label="close-up, push-in"),
]
WHIP_N = 5


def starts() -> list[float]:
    """Giây bắt đầu (toàn cục) của từng cảnh, kể cả khung lia nhanh chèn giữa."""
    out, t = [], 0.0
    for s in SHOTS:
        out.append(t)
        t += s.dur + (WHIP_N / FPS if s.transition_out == "whip" else 0.0)
    return out


_STAGE: Stage | None = None


def stage() -> Stage:
    global _STAGE
    if _STAGE is None:
        _STAGE = Stage()
    return _STAGE


def render_shot(args: tuple[int, str]) -> dict:
    """Một cảnh -> MP4 riêng (pipe rawvideo). Trả giây/khung, khung đầu / cuối / giữa (đã hậu kỳ + phụ đề) để lia nhanh
    và contact sheet."""
    idx, out_dir = args
    shot = SHOTS[idx]
    st = stage()
    post = Post()
    subs = Subtitler(cards_for(NARRATION))
    t0g = starts()[idx]
    n = int(round(shot.dur * FPS))
    keep: dict[str, np.ndarray] = {}

    def frames():
        for i in range(n):
            t = i / FPS
            fr = compose(shot, t, st)
            arr = post(fr.convert("RGB"), int(t0g * FPS) + i)
            if i == 0:
                keep["first"] = arr                      # chưa phụ đề: lia nhanh vẽ phụ đề sau khi làm mờ
            keep["last"] = arr
            im = Image.fromarray(arr).convert("RGBA")
            subs.draw(im, t0g + t)
            arr = np.asarray(im.convert("RGB"))
            if i == n // 2:
                keep["mid"] = arr
            yield arr

    path = os.path.join(out_dir, f"seg_{idx:02d}.mp4")
    spf = render.encode(frames(), path, FPS, total=n, label=f"[cảnh {idx + 1}] ")
    return {"idx": idx, "path": path, "spf": spf, "n": n, **{k: v for k, v in keep.items()}}


def character_sheet(out_dir: str) -> str:
    """Bảng nhân vật render bằng chính pipeline: 3 góc × 5 biểu cảm, toàn thân 3 góc, silhouette, bảng màu."""
    from rmvideo.cel.cast import dale
    font = ImageFont.truetype(FONT_PATH, 30)
    sheet = Image.new("RGB", (5 * 400 + 60, 3 * 450 + 1250), PALETTE["cream"])
    d = ImageDraw.Draw(sheet)
    for vi, v in enumerate(VIEWS):
        ch = dale.build(v, prop=False)
        for fi, f in enumerate(FACES):
            p = ch.part("head", {"head": f"head_{f}"})
            sheet.paste(p.image, (30 + fi * 400, 20 + vi * 450), p.image)
            d.text((40 + fi * 400, 20 + vi * 450), f"{v} / {f}", font=font, fill=(60, 40, 30))
    y0 = 3 * 450 + 40
    for vi, v in enumerate(VIEWS):
        ch = dale.build(v)
        body = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ch.draw(body, (540, 1180), dale.POSES["rest"], 1.0, active={"head": "head_neutral"})
        sil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ch.draw(sil, (540, 1180), dale.POSES["rest"], 1.0, active={"head": "head_neutral"}, silhouette=(20, 12, 10))
        for k, im in enumerate((body, sil)):
            crop = im.crop((200, 400, 880, 1560)).resize((340, 580), Image.Resampling.LANCZOS)
            sheet.paste(crop, (30 + vi * 700 + k * 345, y0 + 40), crop)
        d.text((30 + vi * 700, y0), f"{v}: toàn thân + silhouette", font=font, fill=(60, 40, 30))
    # bảng màu khoá
    y1 = y0 + 660
    d.text((30, y1), "Bảng màu cơ sở (tô phẳng + 2 bậc) · mực #170b08 / #4d140a · phụ đề #ffe21a", font=font, fill=(60, 40, 30))
    for i, (name, col) in enumerate(PALETTE.items()):
        x = 30 + (i % 7) * 290
        y = y1 + 50 + (i // 7) * 120
        d.rectangle([x, y, x + 270, y + 70], fill=col, outline=(23, 11, 8), width=3)
        d.text((x + 8, y + 74), f"{name} #{col[0]:02x}{col[1]:02x}{col[2]:02x}", font=ImageFont.truetype(FONT_PATH, 22),
               fill=(60, 40, 30))
    path = os.path.join(out_dir, "character-sheet.png")
    sheet.save(path)
    return path


def set_frame(out_dir: str) -> str:
    st = stage()
    shot = Shot("set", 1.0, "apartment_night", cam=lambda t: Cam(540, 960, 1.0))
    fr = compose(shot, 0.0, st)
    path = os.path.join(out_dir, "set-apartment-night.png")
    Image.fromarray(Post()(fr.convert("RGB"), 0)).save(path)
    return path


def silhouette_check(out_dir: str) -> str:
    st = stage()
    frames = []
    for s in SHOTS:
        im = compose(s, s.dur / 2, st, silhouette=(20, 12, 10)).convert("RGB")
        frames.append(im)
    sheet = render.contact_sheet(frames, cols=4, labels=[s.name for s in SHOTS])
    path = os.path.join(out_dir, "silhouette-check.png")
    sheet.save(path)
    return path


def flicker_test() -> float:
    """12 khung cảnh 2 với nhân vật + máy đứng yên (trước hậu kỳ): chênh lệch trong vùng nét phải ≈ 0."""
    st = stage()
    frames = [compose(SHOTS[1], i / FPS, st, static=True) for i in range(12)]
    return check.ink_flicker(frames, check.ink_mask_of(frames[0]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=render.procs_for())
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    t_all = time.time()
    print(f"máy: {os.cpu_count()} nhân, {platform.machine()}, tiến trình {a.procs}")
    print("bảng nhân vật:", character_sheet(a.out))
    print("khung bối cảnh:", set_frame(a.out))
    print("silhouette:", silhouette_check(a.out))
    subs = Subtitler(cards_for(NARRATION))
    sub_bad = subs.safe_violations()
    flick = flicker_test()

    ctx = mp.get_context("fork")
    with ctx.Pool(a.procs) as pool:
        results = pool.map(render_shot, [(i, a.out) for i in range(len(SHOTS))])
    results.sort(key=lambda r: r["idx"])
    # chuyển cảnh: lia nhanh giữa cảnh i và i+1 (khung cuối / khung đầu đã hậu kỳ)
    segs: list[str] = []
    for r in results:
        segs.append(r["path"])
        s = SHOTS[r["idx"]]
        if s.transition_out == "whip" and r["idx"] + 1 < len(results):
            nxt = results[r["idx"] + 1]
            frs = render.whip_pan(Image.fromarray(r["last"]), Image.fromarray(nxt["first"]), WHIP_N, s.whip_dir)
            t_w = starts()[r["idx"]] + s.dur
            for k, f in enumerate(frs):                                      # phụ đề đè lên sau khi làm mờ
                fa = f.convert("RGBA")
                subs.draw(fa, t_w + k / FPS)
                frs[k] = fa.convert("RGB")
            p = os.path.join(a.out, f"seg_{r['idx']:02d}_whip.mp4")
            render.encode((np.asarray(f) for f in frs), p, FPS)
            segs.append(p)
    final = os.path.join(a.out, f"{TITLE}-1080x1920-30fps.mp4")
    render.concat(segs, final)
    for p in segs:
        os.remove(p)
    sheet = render.contact_sheet([Image.fromarray(r["mid"]) for r in results], cols=4, labels=[s.label for s in SHOTS])
    sheet.save(os.path.join(a.out, "contact-sheet.png"))

    ratio, nfr, diffs = check.motion_ratio(final)
    changes = check.changes_per_10s(diffs, FPS)
    cuts = len(SHOTS) - 1
    beats = sum(len(c.poses) - 1 + len(c.faces) - 1 for s in SHOTS for c in s.chars)
    length = sum(s.dur for s in SHOTS) + WHIP_N / FPS * sum(1 for s in SHOTS if s.transition_out == "whip")
    events = (cuts + beats) * 10.0 / length
    spf = sum(r["spf"] * r["n"] for r in results) / sum(r["n"] for r in results)
    total = time.time() - t_all
    lines = [
        f"# Báo cáo bản dựng thử C0 — {TITLE}", "",
        f"Máy: {os.cpu_count()} nhân CPU ({platform.machine()}), {a.procs} tiến trình. Tổng {total:.0f}s; "
        f"{spf:.3f} giây/khung mỗi tiến trình (chưa tính dựng cache); ước tính video 75 giây ≈ "
        f"{spf * 75 * FPS / a.procs / 60:.1f} phút trên máy này.", "",
        "## Kiểm tra tự động (prompt 11)", "",
        f"- Khung có chuyển động (chênh lệch xám > 1,0/255): **{ratio * 100:.1f}%** / mục tiêu ≥ 95% ({nfr} khung).",
        f"- «Đổi gì đó trên màn hình» (bài 3 nhà tù: ≥ 13 / 10 giây): theo kịch bản **{events:.0f} / 10 giây** "
        f"({cuts} cắt + {beats} beat tư thế / biểu cảm, chưa kể máy quay chuyển động liên tục); theo pixel (cặp khung "
        f"chênh > 6/255): {changes:.0f} / 10 giây.",
        f"- Nhấp nháy mực khi đứng yên (vùng nét, trước hậu kỳ): **{flick * 255:.3f}/255** / ngưỡng 0,5.",
        f"- Phụ đề: {len(subs.cards)} thẻ; vi phạm vùng an toàn / thời lượng: {'; '.join(sub_bad) if sub_bad else 'không'}.",
        f"- Font phụ đề: Be Vietnam Pro ExtraBold (OFL) — `{os.path.relpath(FONT_PATH)}`.",
        "- Âm thanh: CHƯA (bản này câm, phụ đề theo mốc tính từ 2,75 từ/giây). Kokoro vào giai đoạn C3.", "",
        "## Cảnh", "",
    ]
    t = 0.0
    for s in SHOTS:
        lines.append(f"- {s.name}: {t:.2f}–{t + s.dur:.2f}s, {s.label}, ra: {s.transition_out}")
        t += s.dur + (WHIP_N / FPS if s.transition_out == "whip" else 0.0)
    lines += ["", "## Tiêu đề đề xuất", ""] + [f"- {x}" for x in TITLES]
    lines += ["", "## Chưa đạt — nói thật", "",
              "- Chỉ một nhân vật: chưa có cảnh «phản ứng của nhân vật khác» (prompt 6: ≥ 1/4 số cảnh).",
              "- Chuyển cảnh: 2 lia nhanh + 1 cắt khớp (thư) + 1 cắt thẳng; chưa đủ 4 cảnh để đo tỷ lệ 40/40/20.",
              "- Hoạt hình kiểu cắt dán: khuỷu / vai lộ khớp khi gập mạnh; chưa có khớp môi (sẽ mấp máy theo giọng).",
              "- Góc nhìn ngang (side) của đầu còn thô (cằm / mũi), chưa dùng trong 4 cảnh này.",
              "- Bối cảnh vẽ bằng hình cơ bản; cận cảnh dựa vào làm mờ nền để che đơn giản.",
              "- Chưa có SFX / nhạc nền; chưa đo LUFS."]
    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("video:", final)


if __name__ == "__main__":
    main()
