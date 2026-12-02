"""1.7.0: truyện bé giữ chân người xem Shorts — YouTube Studio 30/11: video 87 giây xem trung bình 0:22 (25,8%), người xem rời
đi từ giây 3,5 (lúc câu móc hết và thẻ tiêu đề hiện); mỗi Short dừng quanh 1.000 lượt sau ngày đầu; ảnh bìa YouTube tự chọn
dính phụ đề («Lúc đó,»). Sửa: mở bằng ảnh cận mặt + chữ móc từ khung đầu, không thẻ tiêu đề, không phụ đề trong móc; cú cận
mặt giữa cảnh; video 45-60 giây, 2 từ, không dạy từ ở cảnh 1-2; ảnh bìa sạch đặt cho Short sau khi YouTube xử lý xong;
tiêu đề YouTube = câu móc; giờ YouTube mặc định 11:00, 17:00."""
import asyncio
import os
import random
import shutil
import subprocess
from types import SimpleNamespace

import pytest
from aiohttp import web

import config
import prompt_engine
from rmvideo.app import settings, youtube
from rmvideo.kids import cards, images as images_mod, job as kids_job, prompts, render, story

DATA = story.load()
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="cần ffmpeg")


# ---------------- độ dài, số từ, cảnh dạy từ ----------------

def test_shorter_video_limits():
    assert (story.WORDS_MIN, story.WORDS_MAX) == (80, 115) and story.N_WORDS == (2,)
    assert render.MAX_LEN == 62.0 and kids_job.DUR_MIN <= 40
    assert kids_job.DUR_MAX == 88.0                                           # phiên Kaggle bản cũ (60-88 s) vẫn thu về được
    assert render.SCENE_MIN == 3.0 and render.PAD < 0.7
    assert story.EARLY_SCENES <= story.AVOID_BEAT_SCENES
    b = story.pick(DATA, [], random.Random(4))
    assert len(b["words"]) == 2
    u = prompts.user_prompt(b, DATA)
    assert "video chỉ 45-60 giây" in u and "1-3 câu ngắn" in u and "60-88" not in u
    assert prompts.schema(DATA)["properties"]["scenes"]["items"]["properties"]["text"]["maxLength"] <= 150
    total = sum(story.word_count(t) for t, _c, _a in prompts.EXAMPLE)
    assert story.WORDS_MIN <= total <= story.WORDS_MAX                     # truyện mẫu cũng ngắn (model học độ dài theo)


def _scenes(texts):
    return {"scenes": [{"text": t, "characters": ["white_rabbit"], "action_en": "White Rabbit plays"} for t in texts]}


def test_teaching_never_in_first_two_scenes():
    texts = ["Thỏ Trắng ôm trái banh chạy ra đồi.", "Trái banh lăn xuống dốc.", "Bịch! Ối!", "Thỏ Trắng đi tìm.",
             "Thỏ Trắng gặp Gấu Nâu.", "Cao trào.", "Hai bạn nói chuyện.", "Kết vui."]
    st = _scenes(texts)
    beats = story.add_beats(st, {"words": [{"en": "ball", "vi": "trái banh"}]}, DATA)
    assert beats == [("ball", 3)] and "trái banh đó tiếng Anh là ball" in st["scenes"][3]["text"]
    assert "ball" not in st["scenes"][0]["text"] + st["scenes"][1]["text"]
    st2 = _scenes(texts)
    g = story.add_beats(st2, {"words": [{"en": "hello", "vi": "xin chào"}]}, DATA)      # lời chào không nhắc: cảnh 4
    assert g[0][1] == 3 and story.GREETING_SCENE["hello"] == 3


# ---------------- mở đầu: móc, thẻ tiêu đề, phụ đề ----------------

def test_hook_text_from_first_frame_and_no_title_card():
    pl = render.plan([3.0] * 8, random.Random(1), recap_dur=3.0, hook_dur=2.0)
    ov = render.overlays(pl, "Tên truyện", [], [], {}, 540, 960, "/tmp", "GIỎ TỰ LĂN!")
    assert "between(t,0.0," in ov and "if(gt(t," in ov                        # hiện ngay khung đầu, chỉ mờ ra
    no_title = render.card_graph("[vx]", "[vc]", -1, 12, pl, 540, 960)
    assert "[ct]" not in no_title and "[12:v]" in no_title and no_title.startswith("[12:v]")
    with_title = render.card_graph("[vx]", "[vc]", 11, 12, render.plan([3.0] * 8, random.Random(1)), 540, 960)
    assert "[11:v]" in with_title and "[ct]" in with_title                    # không có móc: thẻ tiêu đề như cũ


def test_punch_plan_cuts_at_sentence_near_middle_and_targets_main_face():
    pl = render.plan([4.0, 1.0, 4.0, 4.0, 4.0, 4.0, 4.0, 4.0], random.Random(2), hook_dur=2.0)
    s0 = pl["scenes"][0]
    mid = (s0["start"] + s0["end"]) / 2
    words = [(s0["voice_at"] + 0.0, s0["voice_at"] + 0.4, "Bịch!", 0), (s0["voice_at"] + 0.5, s0["voice_at"] + 0.9, "Giỏ", 0),
             (s0["voice_at"] + 1.0, s0["voice_at"] + 1.4, "lăn,", 0), (mid + 0.2, mid + 0.5, "lăn.", 0),
             (mid + 0.7, mid + 1.0, "Gấu", 0), (mid + 1.1, mid + 1.4, "chạy.", 0)]
    heads = [[("a rabbit head", [0.6, 0.2, 0.9, 0.5]), ("a bear head", [0.1, 0.3, 0.25, 0.45])]] + [[]] * 7
    pp = render.punch_plan(pl, words, heads, ["bear"] + [""] * 7)
    # 1.12.0: cảnh ~5 giây cắt 3 cú máy (rộng -> cận mặt -> trung cảnh), cảnh 3 giây cũng 2 cú (trước 1.12 không cắt)
    assert 1 in pp and len(pp[1]["cuts"]) >= 2 and 2 in pp and len(pp[2]["cuts"]) == 1
    assert [x["kind"] for x in pp[1]["shots"]][:3] == ["wide", "close", "medium"]
    gaps = [(a[1] + b[0]) / 2 for a, b in zip(words, words[1:])]
    assert all(min(abs(c - g) for g in gaps) < 0.04 for c in pp[1]["cuts"])      # cắt ở chỗ ngừng giữa hai từ, không giữa từ
    cs = [s0["start"], *pp[1]["cuts"], s0["end"]]
    assert all(b - a >= render.PUNCH_SHOT_MIN - 1e-6 for a, b in zip(cs, cs[1:]))   # mỗi cú ≥ PUNCH_SHOT_MIN
    assert (pp[1]["cx"], pp[1]["cy"]) == (0.175, 0.375) and pp[1]["z"] == render.PUNCH_ZOOM[1]   # mặt gấu nhỏ: phóng tối đa
    assert pp[3]["cx"] == render.PUNCH_DEFAULT[0] and pp[3]["z"] == render.PUNCH_DEFAULT[2]     # không có khung đầu
    big = render.head_target([("a cat head", [0.2, 0.1, 0.8, 0.5])])
    assert big[2] == render.PUNCH_ZOOM[0]                                     # mặt đã to: phóng ít nhất
    g = render.video_graph(pl, [(1080, 1920)] * 9, 540, 960, 15, {"fade"}, [], "full", punches=pp, hook_close=True)
    assert f"concat=n={len(pp[1]['cuts']) + 1}" in g and "settb=1/15" in g and f"+{render.HOOK_ZOOM_CLOSE}" in g


def test_norm_heads_maps_raw_boxes_to_output_frame():
    out = images_mod.norm_heads([("a bear head", 0.3, [0, 0, 384, 672]), ("shirt:blue", 0.4, [1, 1, 2, 2]),
                                 ("why:x", 0.0, [0, 0, 1, 1]), ("prop:kite", 0.2, [1, 1, 3, 3])], 768, 1344)
    assert [q for q, _b in out] == ["a bear head"]
    x0, y0, x1, y1 = out[0][1]
    assert y0 == 0 and y1 == pytest.approx(0.5, abs=0.01) and x1 == pytest.approx(0.5, abs=0.02) and x0 == 0


def test_hook_image_prompt_close_up_main_character():
    b = {"main": "orange_cat", "setting": DATA["settings"][0]["id"]}
    p = prompts.hook_image_prompt({"hook": "Hộp bánh của Mèo Cam cứ kêu lục cục!", "prop_en": "cookie box"}, b, DATA,
                                  use_lora=True)
    q = prompts.hook_image_prompt({"hook": "Ai đã ăn sạch hộp bánh của Mèo Cam?", "prop_en": "cookie box"}, b, DATA)
    assert "holding" not in q and prompts.HOOK_FACE_EN in q                  # 1.8.0: câu hỏi -> chỉ gương mặt
    assert p.startswith("Exactly one character in the picture, alone: extreme close-up portrait of Orange Cat")
    assert "meocam Orange Cat" in p and prompts.HOOK_FACE_EN in p and "holding the cookie box" in p
    assert "standing on two legs" not in p and len(p.split()) <= prompts.PROMPT_WORDS_MAX
    sad = prompts.hook_image_prompt({"hook": "Mèo Cam buồn thiu, cái nón đâu rồi?", "prop_en": "hat"}, b, DATA)
    assert "sad face" in sad and "holding" not in sad                        # đồ đang mất: không ép vẽ trong tay


# ---------------- dựng thật (ffmpeg) ----------------

def _png(path, hue):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=180x320:d=1", "-frames:v", "1",
                    "-vf", f"hue=h={hue}", path], check=True)
    return path


def _wav(path, dur=1.0):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}", "-af",
                    "apad=pad_dur=0.3", "-ar", "24000", "-ac", "1", path], check=True)
    return path


@needs_ffmpeg
def test_render_with_close_up_hook_punches_and_clean_cover(tmp_path):
    import kids_auto
    brief = story.pick(DATA, [], random.Random(2))
    imgs = [_png(str(tmp_path / f"i{k}.png"), k * 40) for k in range(8)]
    hook_img = _png(str(tmp_path / "hook.png"), 200)
    clips = [{"path": _wav(str(tmp_path / f"v{k}.wav"), 3.0)} for k in range(8)]
    texts = [f"Cảnh {k + 1} có chuyện. Thỏ Trắng chạy theo." for k in range(8)]
    hook = ({"path": _wav(str(tmp_path / "hook.wav"), 1.2)}, "Ai làm giỏ tự lăn?", "GIỎ TỰ LĂN!")
    out = str(tmp_path / "out.mp4")
    heads = [[("a rabbit head", [0.3, 0.2, 0.6, 0.45])]] * 8
    res = asyncio.run(render.render(imgs, clips, texts, brief, out, str(tmp_path), title="Thỏ Trắng và cái giỏ",
                                    channel=kids_auto.channel(), W=180, H=320, fps=12, rnd=random.Random(1), hook=hook,
                                    hook_image=hook_img, heads=heads, species=["rabbit"] * 8))
    pl = res["plan"]
    assert pl["hook"]["scene"] == -1 and res["punches"] >= 6 and pl["punches"]
    ass = open(res["ass"], encoding="utf-8").read()
    assert "tự lăn?" in res["srt"] and "lăn?" not in ass                     # .srt có câu móc, phụ đề in thì không
    assert os.path.getsize(out) > 10_000
    cov, thumb = asyncio.run(render.cover(out, str(tmp_path), image=hook_img, text="GIỎ TỰ LĂN!"))
    from PIL import Image
    assert Image.open(cov).size == (cards.COVER_W, cards.COVER_H) and os.path.getsize(thumb) > 500
    off = asyncio.run(render.render(imgs, clips, texts, brief, str(tmp_path / "o2.mp4"), str(tmp_path), title="x",
                                    channel=kids_auto.channel(), W=180, H=320, fps=12, rnd=random.Random(1), fx="off",
                                    heads=heads))
    assert off["punches"] == 0                                                # fx=off: không cắt


@needs_ffmpeg
def test_cover_falls_back_to_video_frame(tmp_path):
    v = str(tmp_path / "v.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=180x320:d=2", "-pix_fmt", "yuv420p", v],
                   check=True)
    cov, thumb = asyncio.run(render.cover(v, str(tmp_path), image=str(tmp_path / "khong_co.png"), text="X"))
    assert os.path.getsize(cov) > 1000 and os.path.getsize(thumb) > 300


# ---------------- tiêu đề YouTube, giờ đăng ----------------

def test_youtube_title_is_the_hook():
    st = {"hook": "Ai làm chiếc giỏ của Gấu Nâu tự lăn đi?", "title": "Gấu Nâu và chiếc giỏ tự chuyển động trên đồi cỏ non"}
    assert prompts.yt_title(st) == st["hook"]
    long_hook = dict(st, hook="Ôi " * 30 + "?")
    assert prompts.yt_title(long_hook) == st["title"]
    post = prompt_engine.platform_post("Gấu Nâu và chiếc giỏ | Truyện kể bé nghe, học tiếng Anh", "Mô tả", "#a #b",
                                       fb_tags=6, yt_tags=12, yt_title=prompts.yt_title(st))
    t, d = youtube.texts(post)
    assert t == st["hook"] and "Truyện kể bé nghe" not in t and "Mô tả" in d
    assert post.startswith("📌 Gấu Nâu và chiếc giỏ | Truyện kể bé nghe")      # Facebook giữ tiêu đề có đuôi từ khoá
    assert prompt_engine.platform_post("T", "C", "#a").split("▶ YouTube Shorts:\n", 1)[1].startswith("T\n")


def test_default_youtube_times_for_kids():
    assert settings.BY_KEY["KIDS_YT_TIMES"].default == "11:00,17:00"
    assert "88 giây" not in settings.BY_KEY["KIDS_CTA"].help


# ---------------- ảnh bìa Shorts trên YouTube ----------------

def _google(calls, flags):
    app = web.Application(client_max_size=50 << 20)

    async def token(req):
        return web.json_response({"access_token": "AT", "expires_in": 3599})

    async def init(req):
        calls.append(("init",))
        return web.json_response({}, headers={"Location": str(req.url.with_path("/up/session/1").with_query({}))})

    async def put(req):
        await req.read()
        calls.append(("put",))
        return web.json_response({"id": "VID9", "status": {"uploadStatus": "uploaded", "privacyStatus": "private"}})

    async def videos(req):
        calls.append(("videos", req.query["part"]))
        return web.json_response({"items": [{"status": {"uploadStatus": flags.get("up", "processed")}}]})

    async def thumb(req):
        calls.append(("thumb", req.query["videoId"]))
        if flags.get("deny"):
            return web.json_response({"error": {"code": 403, "message": "no permission", "errors": [{"reason": "forbidden"}]}},
                                     status=403)
        return web.json_response({"items": [{}]})
    app.router.add_post("/token", token)
    app.router.add_post("/up/videos", init)
    app.router.add_put("/up/session/1", put)
    app.router.add_get("/yt/videos", videos)
    app.router.add_post("/up/thumb", thumb)
    return app


async def _serve(monkeypatch, make, fn):
    runner = web.AppRunner(make())
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    for name, path in (("TOKEN_URL", "/token"), ("API", "/yt"), ("UPLOAD", "/up/videos"), ("THUMB_URL", "/up/thumb")):
        monkeypatch.setattr(youtube, name, base + path)
    try:
        return await fn()
    finally:
        await runner.cleanup()


@pytest.fixture
def yt(monkeypatch, tmp_path):
    import state
    monkeypatch.setattr(youtube, "STATE_FILE", str(tmp_path / "youtube.json"))
    monkeypatch.setattr(youtube, "missing", lambda ch: "")
    monkeypatch.setattr(youtube, "_ACCESS", {})
    monkeypatch.setattr(youtube, "refresh_token", lambda ch: "RT-kids" if ch == "kids" else "")   # chỉ kênh bé
    monkeypatch.setattr(youtube, "client", lambda: ("id", "sec"))
    sent: list = []

    async def notify(msg, *a, **k):
        sent.append(msg)
    monkeypatch.setattr(state, "notify_admin", notify)
    v, j = tmp_path / "s.mp4", tmp_path / "cover.jpg"
    v.write_bytes(b"v" * 2000)
    j.write_bytes(b"\xff\xd8jpg")
    return sent, str(v), str(j)


def test_short_thumbnail_waits_for_processing_then_sets(yt, monkeypatch):
    sent, v, j = yt
    now = 1_800_000_000.0
    assert youtube.enqueue("kids", 7, v, "Ai làm giỏ tự lăn?", "mô tả", now + 6 * 3600, now=now, thumb=j)
    calls: list = []
    flags = {"up": "uploaded"}
    app = lambda: _google(calls, flags)          # noqa: E731 — mỗi vòng sự kiện một app
    asyncio.run(_serve(monkeypatch, app, lambda: youtube.tick(now=now)))
    it = youtube.load_state()["items"][0]
    assert it["status"] == "done" and it["thumb_wait"] and not any(c[0] == "thumb" for c in calls)   # chưa đặt ngay
    asyncio.run(_serve(monkeypatch, app, lambda: youtube.tick(now=now + 60)))
    assert not any(c[0] == "videos" for c in calls)                          # chưa tới THUMB_WAIT
    t1 = now + youtube.THUMB_WAIT + 5
    asyncio.run(_serve(monkeypatch, app, lambda: youtube.tick(now=t1)))
    it = youtube.load_state()["items"][0]
    assert ("videos", "status") in calls and not any(c[0] == "thumb" for c in calls) and it["thumb_tries"] == 1
    flags["up"] = "processed"
    msg = asyncio.run(_serve(monkeypatch, app, lambda: youtube.tick(now=t1 + youtube.THUMB_RETRY + 1)))
    it = youtube.load_state()["items"][0]
    assert ("thumb", "VID9") in calls and it["thumb_done"] and not it["thumb_wait"] and "ảnh bìa" in msg


def test_short_thumbnail_denied_turns_off_channel_once(yt, monkeypatch):
    sent, v, j = yt
    now = 1_800_000_000.0
    for jid in (1, 2):
        youtube.enqueue("kids", jid, v, f"Truyện {jid}", "mô tả", now + 6 * 3600, now=now, thumb=j)
    calls: list = []
    app = lambda: _google(calls, {"deny": True})          # noqa: E731
    asyncio.run(_serve(monkeypatch, app, lambda: youtube.tick(now=now)))
    asyncio.run(_serve(monkeypatch, app, lambda: youtube.tick(now=now + 1)))
    t1 = now + youtube.THUMB_WAIT + 5
    asyncio.run(_serve(monkeypatch, app, lambda: youtube.tick(now=t1)))
    st = youtube.load_state()
    assert st["thumb_off"]["kids"]["until"] > t1 and sum(1 for c in calls if c[0] == "thumb") == 1
    assert sum("chưa đặt được ảnh bìa riêng cho Short" in m for m in sent) == 1 and "khung ĐẦU" in sent[-1]
    asyncio.run(_serve(monkeypatch, app, lambda: youtube.tick(now=t1 + 60)))   # video 2: kênh đang tắt ảnh bìa -> không gọi
    assert sum(1 for c in calls if c[0] == "thumb") == 1
    assert all(i["status"] == "done" for i in youtube.load_state()["items"])  # video vẫn lên bình thường


def test_after_facebook_passes_kids_cover(yt, monkeypatch, tmp_path):
    _sent, v, j = yt
    job = SimpleNamespace(id=5, post="📌 T\n\n▶ YouTube Shorts:\nAi làm giỏ lăn?\n\nmô tả",
                          parts=[{"label": "Video", "path": v}, {"label": "Ảnh bìa", "path": j}])
    monkeypatch.setattr(config, "KIDS_YT_TIMES", "", raising=False)
    assert youtube.after_facebook("kids", job, v, "T", "d", None)
    it = youtube.load_state()["items"][0]
    assert it["thumb"] == j and it["title"] == "Ai làm giỏ lăn?"
    job2 = SimpleNamespace(id=6, post="", parts=[{"label": "Ảnh bìa", "path": j}])
    assert youtube.after_facebook("cook", job2, v, "T", "d", None)
    assert youtube.load_state()["items"][-1]["thumb"] == j                   # 1.13.1: kênh bếp cũng đặt ảnh bìa
