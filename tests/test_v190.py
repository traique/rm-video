"""1.9.0: 📈 bot tự theo dõi kênh YouTube truyện bé — đọc số sau 3 / 7 ngày (Data API + Analytics API), báo mỗi video một
dòng + tóm tắt tuần, rút kinh nghiệm theo kiểu truyện / giờ đăng, ưu tiên kiểu truyện xem nhiều khi chọn ý, KIDS_LEARN=2 tự
chọn giờ YouTube. Kèm sửa 1.8.0: câu hỏi / đáp án của ý truyện tới được người viết."""
import asyncio
import json
import random
from datetime import datetime
from types import SimpleNamespace

import pytest
from aiohttp import web

import config
import prompt_engine
from rmvideo.app import settings, youtube, yt_insights as yi
from rmvideo.kids import pitch, story

DATA = story.load()
T0 = 1_800_000_000.0


# ---------------- tiện ích ----------------

def test_helpers():
    assert yi.iso_seconds("PT1M27S") == 87 and yi.iso_seconds("PT52S") == 52 and yi.iso_seconds("xx") == 0
    curve = [1.05, 1.0] + [1.0 - 0.1 * k for k in range(1, 6)] + [0.4] * 93       # rơi mạnh từ điểm 1 tới 6
    at, before, after = yi.drop_point(curve, 50.0)
    assert at == pytest.approx(0.5) and before == 1.0 and after == pytest.approx(0.5)
    assert yi.keep_at(curve, 50.0, 30) == 0.4 and yi.keep_at([], 50, 3) is None and yi.drop_point([1, 1], 50) is None
    assert settings.BY_KEY["KIDS_LEARN"].default == "1" and youtube.SCOPES[-1] == yi.SCOPE


def _item(job, vid, pub, **kw):
    return {"key": f"kids:{job}", "ch": "kids", "job": job, "yt_id": vid, "status": "done", "publish": pub,
            "title": f"Truyện {job}?", **kw}


def test_due_reads_after_3_and_7_days():
    st = {"videos": {"V2": {"d3": {"views": 1}}, "V3": {"d3": {"views": 1}, "d7": {"views": 2}}}}
    items = [_item(1, "V1", T0 - 4 * 86400), _item(2, "V2", T0 - 8 * 86400), _item(3, "V3", T0 - 8 * 86400),
             _item(4, "V4", T0 - 1 * 86400), _item(5, "V5", T0 - 40 * 86400), _item(6, "V6", T0 - 5 * 86400, ch="cook"),
             _item(7, "V7", T0 - 5 * 86400, long=True)]
    assert [i["yt_id"] for i in yi.due(items, st, T0)] == ["V2", "V1"]


# ---------------- đọc số với Google giả ----------------

def _google(calls, flags):
    app = web.Application()

    async def token(req):
        return web.json_response({"access_token": "AT", "expires_in": 3599})

    async def videos(req):
        calls.append(("videos", req.query["part"], req.query["id"]))
        items = [{"id": v, "statistics": {"viewCount": str(flags.get("views", {}).get(v, 0)), "likeCount": "3",
                                          "commentCount": "1"},
                  "status": {"madeForKids": v in flags.get("mfk", ()), "privacyStatus": "public"},
                  "contentDetails": {"duration": "PT50S"}} for v in req.query["id"].split(",") if v not in flags.get("gone", ())]
        return web.json_response({"items": items})

    async def reports(req):
        q = dict(req.query)
        calls.append(("report", q.get("dimensions", ""), q["filters"], q["ids"]))
        if flags.get("api_off"):
            return web.json_response({"error": {"code": 403, "message": "YouTube Analytics API has not been used in project",
                                                "errors": [{"reason": "accessNotConfigured"}]}}, status=403)
        if flags.get("no_scope"):
            return web.json_response({"error": {"code": 403, "message": "Request had insufficient authentication scopes.",
                                                "errors": [{"reason": "insufficientPermissions"}]}}, status=403)
        if q.get("dimensions") == "elapsedVideoTimeRatio":
            rows = [[round((k + 1) / 100, 2), 1.0 if k < 13 else 0.35, 0.4] for k in range(100)]     # rơi ở giây 4
            return web.json_response({"rows": rows})
        names = q["metrics"].split(",")
        vals = {"views": 1000, "engagedViews": 900, "averageViewDuration": 21.5, "averageViewPercentage": 43.0,
                "subscribersGained": 2, "likes": 5, "shares": 1, "comments": 1}
        return web.json_response({"columnHeaders": [{"name": n} for n in names], "rows": [[vals[n] for n in names]]})
    app.router.add_post("/token", token)
    app.router.add_get("/yt/videos", videos)
    app.router.add_get("/an/reports", reports)
    return app


async def _serve(monkeypatch, make, fn):
    runner = web.AppRunner(make())
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    monkeypatch.setattr(youtube, "TOKEN_URL", base + "/token")
    monkeypatch.setattr(youtube, "API", base + "/yt")
    monkeypatch.setattr(yi, "ANALYTICS", base + "/an/reports")
    try:
        return await fn()
    finally:
        await runner.cleanup()


@pytest.fixture
def env(monkeypatch, tmp_path):
    import state
    monkeypatch.setattr(youtube, "STATE_FILE", str(tmp_path / "youtube.json"))
    monkeypatch.setattr(yi, "STATE_FILE", str(tmp_path / "yt_insights.json"))
    monkeypatch.setattr(youtube, "missing", lambda ch: "")
    monkeypatch.setattr(youtube, "_ACCESS", {})
    monkeypatch.setattr(youtube, "refresh_token", lambda ch: "RT-kids" if ch == "kids" else "")   # chỉ kênh bé
    monkeypatch.setattr(youtube, "client", lambda: ("id", "sec"))
    monkeypatch.setattr(config, "KIDS_LEARN", "1", raising=False)
    sent: list = []

    async def notify(msg, *a, **k):
        sent.append(msg)
    monkeypatch.setattr(state, "notify_admin", notify)
    st = youtube.load_state()
    st["items"] = [_item(11, "V11", T0 - 4 * 86400), _item(12, "V12", T0 - 4 * 86400), _item(13, "V13", T0 - 3.5 * 86400)]
    youtube.save_state(st)
    stories = [{"job": 11, "kind": "bí ẩn", "main": "orange_cat", "answer": "Sóc Nhỏ", "title": "Ai lấy giỏ"},
               {"job": 5, "video_job": 12, "kind": "hài", "main": "brown_bear"}]
    return sent, stories


def test_collect_reads_numbers_notes_and_mfk(env, monkeypatch):
    sent, stories = env
    calls: list = []
    flags = {"views": {"V11": 1077, "V12": 3, "V13": 40}, "mfk": {"V12"}}
    app = lambda: _google(calls, flags)          # noqa: E731
    notes = asyncio.run(_serve(monkeypatch, app, lambda: _collect(T0, stories)))
    st = yi.load_state()
    v11, v12 = st["videos"]["V11"], st["videos"]["V12"]
    assert v11["d3"]["views"] == 1077 and v11["d3"]["avp"] == 43.0 and v11["d3"]["engaged"] == 900
    assert len(v11["d3"]["retention"]) == 100 and v11["kind"] == "bí ẩn" and v11["main"] == "orange_cat"
    assert v12["kind"] == "hài" and v12["mfk"] and v11["dur"] == 50 and v11["slot"] == yi._slot(T0 - 4 * 86400)
    assert any("«Truyện 11?»" in n and "1.077 lượt" in n and "bỏ đi nhiều nhất ở giây 4 (100% → 35%)" in n for n in notes)
    assert sum("dành cho trẻ em" in n for n in notes) == 1
    assert ("videos", "statistics,status,contentDetails", "V11,V12,V13") in calls
    assert ("report", "elapsedVideoTimeRatio", "video==V11", "channel==MINE") in calls
    again = asyncio.run(_serve(monkeypatch, app, lambda: _collect(T0 + 3600, stories)))
    assert again == []                                                        # đã đọc lần 1, chưa tới 7 ngày
    asyncio.run(_serve(monkeypatch, app, lambda: _collect(T0 + 4 * 86400, stories)))
    assert "d7" in yi.load_state()["videos"]["V11"]


async def _collect(now, stories):
    s = youtube._session()
    try:
        return await yi.collect(now, s, stories)
    finally:
        await s.close()


def test_collect_without_analytics_scope_warns_once(env, monkeypatch):
    sent, stories = env
    calls: list = []
    app = lambda: _google(calls, {"views": {"V11": 500}, "no_scope": True})          # noqa: E731
    notes = asyncio.run(_serve(monkeypatch, app, lambda: _collect(T0, stories)))
    st = yi.load_state()
    assert st["videos"]["V11"]["d3"]["views"] == 500 and "avp" not in st["videos"]["V11"]["d3"]
    assert sum("Kết nối YouTube kênh bé" in n for n in notes) == 1
    assert sum(1 for c in calls if c[0] == "report") == 1                     # quyền thiếu: không hỏi tiếp từng video
    st["videos"]["V11"].pop("d3")
    yi.save_state(st)
    notes2 = asyncio.run(_serve(monkeypatch, app, lambda: _collect(T0 + 60, stories)))
    assert not any("Kết nối YouTube" in n for n in notes2)                      # nhắc tối đa mỗi tuần một lần


def test_tick_sends_notes_and_weekly(env, monkeypatch):
    sent, stories = env
    import kids_auto
    monkeypatch.setattr(kids_auto, "load_state", lambda: {"stories": stories})
    calls: list = []
    app = lambda: _google(calls, {"views": {"V11": 1077, "V12": 3, "V13": 40}})          # noqa: E731
    monday = datetime(2027, 1, 4, 9, 0, tzinfo=yi.VN).timestamp()
    st = youtube.load_state()
    for it in st["items"]:
        it["publish"] = monday - 4 * 86400
    youtube.save_state(st)
    msg = asyncio.run(_serve(monkeypatch, app, lambda: yi.tick(monday)))
    assert msg and any(m.startswith("📈 «") for m in sent)
    assert any(m.startswith("📈 Kênh YouTube truyện bé") and "Theo giờ đăng" in m for m in sent)
    monkeypatch.setattr(config, "KIDS_LEARN", "0", raising=False)
    assert asyncio.run(yi.tick(monday + 60)) == ""


# ---------------- rút kinh nghiệm ----------------

def _rec(kind, slot, views, avp=None, main="orange_cat"):
    d = {"views": views}
    if avp:
        d["avp"] = avp
    return {"title": f"{kind} {views}", "kind": kind, "slot": slot, "main": main, "d3": d, "publish": T0}


def _state(rows):
    return {"videos": {f"V{i}": r for i, r in enumerate(rows)}, "weekly_at": 0, "scope_warned": 0}


ROWS = [_rec("bí ẩn", "07:30", 1000, 40), _rec("bí ẩn", "07:30", 900, 38), _rec("bí ẩn", "11:00", 1100, 42),
        _rec("hài", "20:30", 5, 15), _rec("hài", "20:30", 20, 18), _rec("tình bạn", "20:30", 3, 12),
        _rec("đua giờ", "07:30", 800, 35)]


def test_learn_kind_bonus_and_hints(monkeypatch):
    monkeypatch.setattr(config, "KIDS_LEARN", "1", raising=False)
    assert yi.learn(_state(ROWS[:5])) is None                                  # chưa đủ MIN_LEARN
    lr = yi.learn(_state(ROWS))
    assert lr["n"] == 7 and lr["kinds"]["bí ẩn"]["n"] == 3 and lr["kinds"]["bí ẩn"]["score"] > 0 > lr["kinds"]["hài"]["score"]
    assert yi.kind_bonus("bí ẩn", lr) > 0 > yi.kind_bonus("hài", lr) and abs(yi.kind_bonus("bí ẩn", lr)) <= yi.BONUS_MAX
    assert yi.kind_bonus("khám phá", lr) == yi.EXPLORE and yi.kind_bonus("bí ẩn", None) == 0
    hints = yi.pitch_hints(lr)
    assert "«bí ẩn»" in hints[0] and "«hài»" in hints[0] and any("gần như không ai xem" in h for h in hints)
    assert lr["slots"]["07:30"]["score"] > lr["slots"]["20:30"]["score"]
    monkeypatch.setattr(config, "KIDS_LEARN", "0", raising=False)
    assert yi.learn(_state(ROWS)) is None


def test_auto_slots_prefers_good_hours_and_explores(monkeypatch):
    monkeypatch.setattr(config, "KIDS_LEARN", "2", raising=False)
    lr = yi.learn(_state(ROWS))
    normal_day = 86400 * 5 + 100                                               # 5 % 4 != 0
    got = yi.auto_slots(2, normal_day, lr, ["07:30", "20:30"])
    assert "20:30" not in got and "07:30" in got and len(got) == 2
    explore_day = 86400 * 8 + 100                                              # 8 % 4 == 0: thử giờ ít mẫu nhất
    ex = yi.auto_slots(2, explore_day, lr, ["07:30", "20:30"])
    assert "07:30" in ex and any(lr["slots"].get(c, {}).get("n", 0) == 0 for c in ex if c != "07:30")
    assert yi.auto_slots(2, normal_day, None) == []


def test_slot_for_uses_auto_slots_in_mode_2(monkeypatch):
    monkeypatch.setattr(config, "KIDS_TIMES", "11:30,19:30", raising=False)
    monkeypatch.setattr(config, "KIDS_YT_TIMES", "11:00,17:00", raising=False)
    monkeypatch.setattr(config, "KIDS_LEARN", "2", raising=False)
    monkeypatch.setattr(yi, "auto_slots", lambda n, now=None, learned=None, configured=(): ["07:30", "16:30"])
    fb = datetime(2027, 1, 5, 19, 30, tzinfo=yi.VN).timestamp()
    got = youtube.slot_for("kids", fb, now=fb - 86400)
    assert datetime.fromtimestamp(got, yi.VN).strftime("%H:%M") == "16:30"
    monkeypatch.setattr(config, "KIDS_LEARN", "1", raising=False)
    got1 = youtube.slot_for("kids", fb, now=fb - 86400)
    assert datetime.fromtimestamp(got1, yi.VN).strftime("%H:%M") == "17:00"


# ---------------- ý truyện dùng số liệu kênh ----------------

PITCHES = [{"kind": "hài", "title": "Chiếc nón biết bay của Mèo Cam", "premise": "Gió thổi bay chiếc nón đi khắp đồi cỏ non.",
            "question": "Chiếc nón bay đi đâu?", "answer": "lên đầu Gấu Nâu", "mood": "playful"},
           {"kind": "bí ẩn", "title": "Ai lấy giỏ của Gấu Nâu?", "premise": "Giỏ biến mất, chỉ còn dấu chân nhỏ dẫn ra vườn.",
            "question": "Ai lấy chiếc giỏ?", "answer": "Sóc Nhỏ mượn giỏ", "peek": "đuôi vàng", "mood": "curious"}]


def test_choose_uses_channel_numbers(monkeypatch):
    monkeypatch.setattr(config, "KIDS_LEARN", "1", raising=False)
    calls = []

    async def fake(prompt, images=None, schema=None, label="", timeout=60, thinking="", model=""):
        calls.append(prompt)
        if prompt.startswith("Bạn là biên kịch truyện tranh"):
            return json.dumps({"pitches": PITCHES}, ensure_ascii=False)
        return json.dumps({"scores": [{"i": 0, "score": 8.5}, {"i": 1, "score": 8.0}], "best": 0})
    monkeypatch.setattr(prompt_engine, "_call_gemini", fake)
    brief = story.pick(DATA, [], random.Random(4))
    plain = asyncio.run(pitch.choose(brief, DATA, [], ["m"], log=lambda s: None))
    assert plain["kind"] == "hài" and plain["bonus"] == 0                      # không số liệu: theo điểm chấm như cũ
    lr = yi.learn(_state(ROWS))
    got = asyncio.run(pitch.choose(brief, DATA, [], ["m"], log=lambda s: None, insights=lr))
    assert got["kind"] == "bí ẩn" and got["bonus"] > 0                         # «hài» kênh ít xem -> «bí ẩn» thắng
    gen = calls[-2]
    assert "Số liệu kênh YouTube" in gen and gen.index("Số liệu kênh YouTube") < gen.index("Trả về DUY NHẤT JSON")


def test_flow_passes_question_answer_to_writer(monkeypatch):
    """Sửa 1.8.0: flow chỉ chép kind/title/premise/mood của ý truyện — câu hỏi / đáp án / chỗ bé thấy trước bị rơi mất."""
    from rmvideo.app.flow import kids as flow
    from rmvideo.kids import llm
    monkeypatch.setattr(config, "KIDS_LLM_PROVIDER", "auto", raising=False)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k", raising=False)

    async def fake_choose(brief, data, stories, models, log=None, insights=None):
        return dict(PITCHES[1], things=["cái giỏ"], score=9, n=2, bonus=0.0)
    monkeypatch.setattr(pitch, "choose", fake_choose)
    seen = {}

    def fake_generate(spec, data, tmp, log=None, srv=None):
        seen.update(spec["brief"]["pitch"])
        raise RuntimeError("dừng ở đây")
    monkeypatch.setattr(llm, "generate_story", fake_generate)
    job = SimpleNamespace(id=1, step="", notes=[])
    job.note = lambda s: job.notes.append(s)
    brief = story.pick(DATA, [], random.Random(4))
    assert asyncio.run(flow.write_on_botkeep(job, brief, DATA)) == (None, [])
    assert seen["question"] == "Ai lấy chiếc giỏ?" and seen["answer"] == "Sóc Nhỏ mượn giỏ" and seen["peek"] == "đuôi vàng"
    assert seen["things"] == ["cái giỏ"] and "score" not in seen


def test_collect_with_analytics_api_disabled_says_enable_it(env, monkeypatch):
    sent, stories = env
    calls: list = []
    app = lambda: _google(calls, {"views": {"V11": 9}, "api_off": True})          # noqa: E731
    notes = asyncio.run(_serve(monkeypatch, app, lambda: _collect(T0, stories)))
    assert sum("YouTube Analytics API" in n and "Enable" in n for n in notes) == 1
    assert yi.load_state()["videos"]["V11"]["d3"]["views"] == 9
