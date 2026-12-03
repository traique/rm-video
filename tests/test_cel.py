"""Hoạt hình cel vẽ bằng code (rmvideo/cel): kiểm nhanh các hợp đồng mà prompt đạo diễn đặt ra — nét mực không nhấp nháy
(cùng seed -> cùng nét), lò xo vượt quá 8–12%, máy quay parallax, phụ đề ≤ 3 từ / 1,1–2,5 giây trong vùng an toàn, rig
nhân vật ghép đúng và cận cảnh res=2 không đổi kích thước thế giới. Không dựng MP4 (ffmpeg) để CI nhanh."""
from __future__ import annotations

import numpy as np
from PIL import Image

from rmvideo.cel import FPS, H, SUB_BOTTOM, SUB_MARGIN, SUB_MAX, SUB_MIN, W
from rmvideo.cel.anim import Blinker, spring
from rmvideo.cel.camera import Cam, push
from rmvideo.cel.check import changes_per_10s, ink_flicker, ink_mask_of
from rmvideo.cel.ink import Canvas, ink_stroke
from rmvideo.cel.post import Post
from rmvideo.cel.rig import mat_apply, mat_inv, mat_mul, mat_trs
from rmvideo.cel.shot import CharSpec, Shot, Stage, compose
from rmvideo.cel.subtitle import Subtitler, cards_for, split_words


def test_ink_stroke_is_deterministic_per_seed():
    pts = [(10.0, 10.0), (120.0, 40.0), (200.0, 150.0)]
    a = ink_stroke(pts, width=4, seed=7)
    b = ink_stroke(pts, width=4, seed=7)
    c = ink_stroke(pts, width=4, seed=8)
    assert a == b                                 # cùng seed -> cùng polygon (không nhấp nháy khi cache)
    assert a != c
    assert len(a) >= 2 * len(pts)                 # polygon hai mép


def test_spring_overshoots_8_to_12_percent_then_settles():
    peak = max(spring(i / 200) for i in range(300))
    assert 1.08 <= peak <= 1.12
    assert abs(spring(1.4) - 1.0) < 1e-6
    assert spring(0.0) == 0.0


def test_camera_parallax_matrix():
    cam = Cam(W / 2, H / 2, 1.0)
    assert cam.matrix(1.0) == (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)          # máy đứng giữa, zoom 1: đồng nhất
    cam = push(1.0, 1.0, 1.0, 2.0, cx=600, cy=700)
    # điểm ngắm (cx, cy) luôn về giữa màn hình ở lớp parallax 1
    assert mat_apply(cam.matrix(1.0), (600, 700)) == (W / 2, H / 2)
    # lớp xa (parallax 0.5) phóng ít hơn lớp giữa
    assert cam.matrix(0.5)[0] < cam.matrix(1.0)[0]


def test_matrix_helpers_invert():
    m = mat_mul(mat_trs(100, 50, 30, 1.5), mat_trs(-20, 10, -10))
    p = (33.0, 77.0)
    q = mat_apply(mat_inv(m), mat_apply(m, p))
    assert abs(q[0] - p[0]) < 1e-6 and abs(q[1] - p[1]) < 1e-6


def test_subtitles_three_words_and_duration_bounds():
    cards = split_words("My landlord raised my rent four hundred dollars, the day I got laid off.")
    assert all(len(c.split()) <= 3 for c in cards)
    assert cards[0] == "My landlord raised"
    cs = cards_for([("My landlord raised my rent four hundred dollars.", 0.0, 3.0), ("Then he smiled.", 3.0, 4.5)])
    for c in cs:
        assert SUB_MIN - 1e-9 <= c.t1 - c.t0 <= SUB_MAX + 1e-9
        assert len(c.text.split()) <= 3
    sub = Subtitler(cs)
    assert sub.safe_violations() == []
    for c in cs:
        im, (x, y) = sub._render(c.text)
        assert x >= SUB_MARGIN - 20 and x + im.width <= W - SUB_MARGIN + 20
        assert y + im.height <= H - SUB_BOTTOM + 40


def test_blinker_two_to_four_seconds_apart():
    b = Blinker(5, 30.0, FPS)
    starts = [t0 for t0, _ in b.closed]
    gaps = [b_ - a for a, b_ in zip(starts, starts[1:])]
    assert gaps and all(2.0 - 1e-6 <= g <= 4.0 + 1e-6 for g in gaps)
    assert any(b.is_closed(t0 + 0.5 / FPS) for t0, _ in b.closed)


def test_changes_per_10s_counts_big_diffs():
    diffs = [0.0] * 29 + [0.1] + [0.0] * 29 + [0.1]        # 2 đổi lớn trong 60 cặp (2 giây) -> 10 / 10 giây
    assert abs(changes_per_10s(diffs, 30) - 10.0) < 1e-9


def test_character_rig_composes_and_res2_keeps_world_size():
    stage = Stage()
    base = CharSpec("dale", "three_quarter", (540, 1180), 1.0, poses=((0.0, "rest"),), faces=((0.0, "neutral"),))
    big = CharSpec("dale", "three_quarter", (540, 1180), 1.0, res=2.0, ink=2.3, poses=((0.0, "rest"),))
    shot = Shot("t", 1.0, "apartment_night", lambda t: Cam(), [base])
    f1 = compose(shot, 0.0, stage, static=True, silhouette=(0, 0, 0), no_set=True)
    shot.chars = [big]
    f2 = compose(shot, 0.0, stage, static=True, silhouette=(0, 0, 0), no_set=True)
    a1 = np.asarray(f1.convert("L")) < 128
    a2 = np.asarray(f2.convert("L")) < 128
    ys1, xs1 = np.nonzero(a1)
    ys2, xs2 = np.nonzero(a2)
    assert ys1.size and ys2.size
    # cùng hộp bao (± vài px): bộ phận vẽ 2× được chia lại tỷ lệ khi ghép
    assert abs(ys1.min() - ys2.min()) <= 4 and abs(ys1.max() - ys2.max()) <= 4
    assert abs(xs1.min() - xs2.min()) <= 4 and abs(xs1.max() - xs2.max()) <= 4
    assert ys1.min() < 1180 < ys1.max()                # pos là điểm hông: đầu ở trên, chân ở dưới


def test_static_character_has_no_ink_flicker():
    stage = Stage()
    c = CharSpec("dale", "front", (540, 1180), 1.0)
    shot = Shot("t", 1.0, "apartment_night", lambda t: Cam(), [c])
    frames = [compose(shot, t / FPS, stage, static=True, no_set=True) for t in range(3)]
    mask = ink_mask_of(frames[0])
    assert mask.sum() > 0
    assert ink_flicker(frames, mask) < 0.5 / 255


def test_post_chain_returns_uint8_rgb_and_lifts_black():
    post = Post(W, H)
    img = Image.new("RGB", (W, H), (0, 0, 0))
    out = post(img, 0)
    assert out.dtype == np.uint8 and out.shape == (H, W, 3)
    px = out[H // 2, W // 2].astype(int)
    assert px[0] >= 20 and px.min() >= 6                 # đen nâng lên #1a0f0b ± hạt phim 3/255 (không có đen tuyệt đối)


def test_canvas_supersample_reduces_to_requested_size():
    cv = Canvas(100, 80, ss=3)
    cv.shape([(10, 10), (90, 10), (90, 70), (10, 70)], (200, 100, 50), 3.0, 1)
    im = cv.image()
    assert im.size == (100, 80) and im.mode == "RGBA"
    assert im.getpixel((50, 40))[3] == 255


def test_cast_builds_on_shared_rig_with_shared_poses():
    """C1: cả dàn dựng từ rig `human`, 3 góc × 5 biểu cảm, cùng kho tư thế ≥ 12; hồ sơ data.json khớp mã."""
    import importlib
    import json
    from pathlib import Path

    from rmvideo.cel.cast import FACES, VIEWS, human

    data = json.loads(Path("rmvideo/cel/data.json").read_text(encoding="utf-8"))
    keys = list(data["characters"])
    assert keys == ["dale", "maya", "haskett", "brenda", "sam"]
    assert len([n for n in human.POSES if n not in ("hold_letter", "letter_high")]) >= 12
    door_ids = {d["id"] for d in data["doors"]}
    for key in keys:
        info = data["characters"][key]
        mod = importlib.import_module(f"rmvideo.cel.cast.{key}")
        assert mod.LOOK.key == key and mod.LOOK.prop == info["prop"] and mod.POSES is human.POSES
        assert set(info["doors"]) <= door_ids
        for v in VIEWS:
            ch = mod.build(v, prop=False)
            assert {p.name for p in ch.slots["head"]} == {f"head_{f}" for f in FACES}
            assert "prop" not in ch.slots
        ch = mod.build("three_quarter")
        assert ("prop" in ch.slots) == bool(info["prop"])
    for d in data["doors"]:
        assert d["villain"] in ("haskett", "brenda", "guest")
        assert all(n in ("dale", "maya") for n in d["narrators"])


def test_sets_build_three_parallax_layers_with_named_marks():
    """C1b: mọi bối cảnh dựng được 3 lớp xa/giữa/gần (parallax tăng dần), có DESC_EN / LIGHT / MARKS; điểm đứng nằm trong khung."""
    from rmvideo.cel.sets import SETS, info
    from rmvideo.cel.sets.room import Mark

    assert len(SETS) >= 8
    for name in SETS:
        si = info(name)
        assert si.desc_en and len(si.light) == 3 and si.marks
        for m in si.marks.values():
            assert isinstance(m, Mark) and 0 <= m.x <= W and 900 <= m.y <= 1300
            assert m.default_pose in ("sit", "rest")
    stage = Stage()
    layers = stage.layers("diner")
    assert [L.name for L, _ in layers] == ["far", "mid", "near"]
    ps = [L.parallax for L, _ in layers]
    assert ps[0] < ps[1] == 1.0 < ps[2]
    assert all(img.width > W and img.height > H for _, img in layers)
