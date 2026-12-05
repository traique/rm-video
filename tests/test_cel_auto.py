"""1.16.0 C4: kênh YouTube #3 «cel», vòng tự động cel_auto (giờ Mỹ, chỉ YouTube), flow Botkeep, lệnh, cài đặt."""
from __future__ import annotations

import asyncio
import os
import random
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import cel_auto
import config
from rmvideo.app import commands, job_factory, youtube
from rmvideo.app.flow import cel as cel_flow
from rmvideo.cel import story as story_mod

NY = ZoneInfo("America/New_York")


def _ts(day: int, hm: str, month: int = 12, year: int = 2026) -> float:
    h, m = map(int, hm.split(":"))
    return datetime(year, month, day, h, m, tzinfo=NY).timestamp()


@pytest.fixture(autouse=True)
def _state(monkeypatch, tmp_path):
    monkeypatch.setattr(cel_auto, "STATE_FILE", str(tmp_path / "cel.json"))
    monkeypatch.setattr(cel_auto, "_POSTED", {})
    monkeypatch.setattr(youtube, "STATE_FILE", str(tmp_path / "yt.json"))
    monkeypatch.setattr(config, "MAX_QUEUE", 1000)
    for k in config.EDITABLE:
        if k.startswith("CEL_"):
            monkeypatch.setattr(config, k, config.EDITABLE[k])
    return tmp_path


def _on(monkeypatch):
    monkeypatch.setattr(config, "CEL_AUTO", "1")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "g-key")
    monkeypatch.setattr(config, "CEL_YT_REFRESH_TOKEN", "rt-cel")
    monkeypatch.setattr(config, "YT_CLIENT_ID", "cid")
    monkeypatch.setattr(config, "YT_CLIENT_SECRET", "sec")
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_x")
    monkeypatch.setattr(config, "KAGGLE_USE", "1")


def test_youtube_has_three_channels_and_same_channel_checks_every_pair(monkeypatch):
    assert list(youtube.CHANNELS) == ["cook", "kids", "cel"]
    c = youtube.CHANNELS["cel"]
    assert c["key"] == "CEL_YT_REFRESH_TOKEN" and c["category"] == "1" and c["mfk"] == "" and c["lang"] == "en"
    monkeypatch.setattr(config, "YT_CLIENT_ID", "cid")
    monkeypatch.setattr(config, "YT_CLIENT_SECRET", "sec")
    monkeypatch.setattr(config, "YT_REFRESH_TOKEN", "rt-cook")
    monkeypatch.setattr(config, "KIDS_YT_REFRESH_TOKEN", "rt-kids")
    monkeypatch.setattr(config, "CEL_YT_REFRESH_TOKEN", "rt-cel")
    body = youtube.video_body("cel", "Title", "desc", None, 0)
    assert body["snippet"]["defaultLanguage"] == "en" and body["snippet"]["defaultAudioLanguage"] == "en"
    assert body["status"]["selfDeclaredMadeForKids"] is False and body["snippet"]["categoryId"] == "1"
    assert youtube.video_body("kids", "T", "d", None, 0)["snippet"]["defaultLanguage"] == "vi"
    st = {"channels": {"cook": {"id": "UCX", "title": "Bếp", "fp": youtube.key_fp("cook")},
                       "kids": {"id": "UCK", "title": "Bé", "fp": youtube.key_fp("kids")},
                       "cel": {"id": "UCX", "title": "Bếp", "fp": youtube.key_fp("cel")}}}
    why = youtube.same_channel("cel", st)
    assert "kênh hoạt hình" in why and "kênh bếp" in why and "«Bếp»" in why
    assert "kênh bếp" in youtube.same_channel("cook", st) and youtube.same_channel("kids", st) == ""
    assert youtube._others("kids") == ["cook", "cel"] and youtube._short("cel") == "kênh hoạt hình"
    monkeypatch.setattr(config, "CEL_CHANNEL_NAME", "Maple Court Stories")
    tags = youtube.video_tags("cel", "A story. #storytime #aita")
    assert tags[:2] == ["storytime", "aita"] and "Maple Court Stories" in tags


def test_free_slots_in_us_time_and_tick_makes_a_cel_job(monkeypatch):
    from state import queue
    _on(monkeypatch)
    monkeypatch.setattr(config, "CEL_TIMES", "06:30,17:30")
    st = cel_auto.load_state()
    now = _ts(20, "10:00")
    got = cel_auto.free_slots(st, now, 36 * 3600)
    assert got[0] == (_ts(20, "17:30"), "17:30") and got[1] == (_ts(21, "06:30"), "06:30") and len(got) == 3
    got = cel_auto.free_slots(st, now)                                  # mặc định CEL_AHEAD_DAYS=4: 8 khung
    assert len(got) == 8 and got[-1] == (_ts(24, "06:30"), "06:30")
    monkeypatch.setattr(config, "CEL_AHEAD_DAYS", "14")
    assert len(cel_auto.free_slots(st, now)) == 28 and cel_auto.free_slots(st, now)[-1][0] == _ts(3, "06:30", 1, 2027)
    for bad, want in (("0", 1), ("99", 14), ("x", 4)):
        monkeypatch.setattr(config, "CEL_AHEAD_DAYS", bad)
        assert cel_auto.ahead_days() == want
    monkeypatch.setattr(config, "CEL_AHEAD_DAYS", "4")
    assert cel_auto._at(got[0][0]).endswith("EST")
    monkeypatch.setattr(config, "CEL_TZ", "America/Los_Angeles")
    assert cel_auto.free_slots(st, now)[0][0] == _ts(20, "17:30") + 3 * 3600         # bờ Tây: muộn hơn 3 giờ
    monkeypatch.setattr(config, "CEL_TZ", "America/New_York")
    st["posts"].append({"time": _ts(20, "17:30")})
    assert cel_auto.free_slots(st, now)[0] == (_ts(21, "06:30"), "06:30")
    assert cel_auto.enabled() == ""
    monkeypatch.setattr(queue, "pending", 0)
    put: list = []
    monkeypatch.setattr(queue, "put", lambda job, force=False: put.append(job) or 1)
    msg = asyncio.run(cel_auto.tick(now, random.Random(1)))
    assert put and put[0].mode == "cel" and put[0].source == "auto" and "17:30" in msg
    st = cel_auto.load_state()
    assert st["pending"]["job"] == put[0].id and st["stories"][-1]["job"] == put[0].id
    assert st["stories"][-1]["door"] == put[0].brief["door"] and put[0].title_hint.startswith(("Dale", "Maya"))
    monkeypatch.setitem(queue.jobs, put[0].id, put[0])
    assert asyncio.run(cel_auto.tick(now, random.Random(1))) == f"đang làm job #{put[0].id}"
    monkeypatch.setattr(config, "CEL_AUTO", "0")
    assert "CEL_AUTO" in cel_auto.enabled() and "CEL_AUTO" in asyncio.run(cel_auto.tick(now))


def test_finish_pending_enqueues_youtube_with_us_slot(monkeypatch, tmp_path):
    from state import queue
    _on(monkeypatch)
    vid = tmp_path / "v.mp4"
    vid.write_bytes(b"0" * 2000)
    cov = tmp_path / "cover.jpg"
    cov.write_bytes(b"1" * 100)
    job = job_factory.cel(brief={"door": "landlord_rent", "narrator": "dale", "villain": "haskett"}, source="auto")
    job.status, job.out_dur = "done", 70.0
    job.post = ("📌 Rent Trap\n\n▶ TikTok:\nx\n\n▶ Facebook:\ny\n\n▶ YouTube Shorts:\nMy landlord tried to double my rent.\n\n"
                "He had not read the lease.\n\n#shorts #storytime")
    job.parts = [{"label": "Video", "path": str(vid), "token": "t"}, {"label": "Ảnh bìa", "path": str(cov), "token": "c"}]
    monkeypatch.setitem(queue.jobs, job.id, job)
    monkeypatch.setattr(queue, "pending", 0)
    sent: list = []

    async def notify(text):
        sent.append(text)
    import state
    monkeypatch.setattr(state, "notify_admin", notify)
    st = cel_auto.load_state()
    st["pending"] = {"job": job.id, "slot_ts": _ts(20, "17:30"), "slot": "17:30"}
    cel_auto.save_state(st)
    now = _ts(20, "10:00")
    msg = asyncio.run(cel_auto.tick(now))
    assert "17:30" in msg and "EST" in msg
    it = next(i for i in youtube.load_state()["items"] if i["key"] == f"cel:{job.id}")
    assert it["ch"] == "cel" and it["when"] == _ts(20, "17:30") and it["path"] == str(vid) and it["thumb"] == str(cov)
    assert it["title"] == "My landlord tried to double my rent." and it["desc"].startswith("He had not read")
    assert "storytime" in it["tags"] and "Maple Court Stories" in it["tags"]
    st = cel_auto.load_state()
    assert st["pending"] is None and st["posts"][-1]["job"] == job.id and st["streak"] == 0
    assert sent and "YouTube" in sent[0] and "còn 1 video đã hẹn" in cel_auto.status_text(now)
    # trễ khung: sang khung trống kế tiếp
    st["pending"] = {"job": job.id, "slot_ts": _ts(20, "09:50"), "slot": "09:50"}
    cel_auto._POSTED.clear()
    youtube.save_state({**youtube.load_state(), "items": []})
    cel_auto.save_state(st)
    asyncio.run(cel_auto.tick(now))
    it = next(i for i in youtube.load_state()["items"] if i["key"] == f"cel:{job.id}")
    assert it["when"] == _ts(21, "06:30")


def test_streak_pauses_then_resume_and_net_errors_wait(monkeypatch):
    from state import queue
    _on(monkeypatch)
    sent: list = []

    async def notify(text):
        sent.append(text)
    import state
    monkeypatch.setattr(state, "notify_admin", notify)
    for _ in range(3):
        job = job_factory.cel(brief={}, source="auto")
        job.status, job.error = "error", "Kaggle trả về video không đạt"
        monkeypatch.setitem(queue.jobs, job.id, job)
        st = cel_auto.load_state()
        st["pending"] = {"job": job.id, "slot_ts": _ts(20, "17:30"), "slot": "17:30"}
        cel_auto.save_state(st)
        asyncio.run(cel_auto.tick(_ts(20, "10:00")))
    assert cel_auto.load_state()["paused"] and any("đã dừng" in s for s in sent)
    assert asyncio.run(cel_auto.resume()).startswith("Đã chạy lại")
    assert not cel_auto.load_state()["paused"]
    job = job_factory.cel(brief={}, source="auto")
    job.status, job.error = "error", "Không gọi được Kaggle: name resolution"
    monkeypatch.setitem(queue.jobs, job.id, job)
    st = cel_auto.load_state()
    st["pending"] = {"job": job.id, "slot_ts": _ts(20, "17:30"), "slot": "17:30"}
    cel_auto.save_state(st)
    asyncio.run(cel_auto.tick(_ts(20, "10:00")))
    st = cel_auto.load_state()
    assert st["net_fails"] == 1 and st["streak"] == 0 and st["next_try"] > _ts(20, "10:00") and not st["paused"]
    assert "lỗi do mạng" in asyncio.run(cel_auto.tick(_ts(20, "10:01")))


def test_door_scores_bonus_and_hints_from_youtube_views():
    st = cel_auto.load_state()
    for jid, door, views in ((1, "landlord_rent", 9000), (2, "landlord_rent", 12000), (3, "hoa_neighbor", 200),
                             (4, "boss_hr", 1500), (5, "hoa_neighbor", 100)):
        st["stories"].append({"job": jid, "video_job": jid, "door": door, "title": f"t{jid}", "done_at": 1.0})
    items = [{"ch": "cel", "job": j, "views": v} for j, v in ((1, 9000), (2, 12000), (3, 200), (4, 1500), (5, 100))]
    items.append({"ch": "kids", "job": 1, "views": 999999})                   # kênh khác: không tính
    sc = cel_auto.door_scores(st, items)
    assert sc["n"] == 5 and sc["best"] == "landlord_rent" and sc["worst"] == "hoa_neighbor"
    assert sc["doors"]["landlord_rent"]["n"] == 2 and sc["doors"]["landlord_rent"]["views"] == 10500
    assert cel_auto.door_scores(st, items[:3])["doors"] == {}               # chưa đủ MIN_LEARN video
    cel_auto.save_state(st)
    youtube.save_state({**youtube.load_state(), "items": items})
    bonus = cel_auto.door_bonus(st)
    assert bonus is not None
    assert bonus("landlord_rent") > 0 > bonus("hoa_neighbor") and bonus("dmv") == 0.3
    assert abs(bonus("landlord_rent")) <= cel_auto.BONUS_MAX and abs(bonus("hoa_neighbor")) <= cel_auto.BONUS_MAX
    h = cel_auto.hints(st)
    assert len(h) == 2 and "Most watched" in h[0] and "10,500" in h[0] and "Least watched" in h[1]
    b = story_mod.brief_for([], bonus, random.Random(3))
    assert b["door"] in {d["id"] for d in story_mod.available_doors()}


def test_make_now_checks_door_and_records_brief(monkeypatch):
    from state import queue
    put: list = []
    monkeypatch.setattr(queue, "put", lambda job, force=False: put.append(job) or 1)
    with pytest.raises(ValueError, match="không có cửa"):
        cel_auto.make_now("web", door="moon_landing")
    job = cel_auto.make_now("tg", chat_id=5, door="HOA-neighbor")
    assert put == [job] and job.brief["door"] == "hoa_neighbor" and job.brief["villain"] == "brenda" and job.chat_id == 5
    assert job.mode == "cel" and job.voice.startswith("kokoro:") and cel_auto.load_state()["stories"][-1]["job"] == job.id
    assert cel_auto.voice_for(job.brief) in ("am_michael", "af_heart")
    monkeypatch.setattr(config, "CEL_VOICE", "bm_george")
    assert cel_auto.voice_for(job.brief) == "bm_george"
    monkeypatch.setattr(config, "CEL_SPEED", "1.1")
    assert cel_auto.speed() == 1.1


def test_flow_finish_cel_builds_post_and_remembers(monkeypatch, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    vid = out / "output.mp4"
    vid.write_bytes(b"v")
    cov = tmp_path / "cover.jpg"
    cov.write_bytes(b"c")
    st = story_mod.example_story()
    job = job_factory.cel(brief={"door": st["door"], "narrator": st["narrator"], "villain": st["villain"]}, source="web")
    res = {"ok": True, "video": str(vid), "files": {"cover.jpg": str(cov)}, "qa": {"dur": 71.1, "motion": 1.0, "changes_10s": 49},
           "timings": {"tts": 40, "render": 700, "spf": 0.33, "audio": 2}, "notes": ["phụ đề: ok"]}
    monkeypatch.setattr(config, "CEL_HASHTAGS", "#shorts,#storytime,#aita")
    path = cel_flow.finish_cel(job, job.brief, st, res)
    assert path == str(vid) and os.path.exists(out / "cover.jpg") and not cov.exists()
    assert "▶ YouTube Shorts:\n" + st["titles"][0] in job.post and "#shorts #storytime #aita" in job.post
    yt_title, yt_desc = youtube.texts(job.post)
    assert yt_title == st["titles"][0] and st["description"][:30] in yt_desc
    assert job.hook == st["titles"][0] and job.out_dur == 71.1 and st["narration"][0] in job.script
    assert any("Kaggle (CPU)" in n for n in job.notes) if hasattr(job, "notes") else True
    rec = cel_auto.load_state()["stories"][-1]
    assert rec["job"] == job.id and rec["title"] == st["title"] and rec["secs"] == 71.1 and rec["done_at"]
    with pytest.raises(RuntimeError, match="không đạt"):
        cel_flow.finish_cel(job, job.brief, st, {"ok": False, "error": "dài 120s"})
    ms = cel_flow.models()                               # 1.17.1: GEMINI_MODEL ghi tên thật, không trùng
    assert ms[0] == config.KIDS_GEMINI_MODEL and config.GEMINI_MODEL in ms and len(ms) == len(set(ms))


def test_commands_and_settings_for_cel(monkeypatch):
    assert commands.parse("/cel_now landlord_rent")[0].name == "cel_now"
    assert commands.parse("hoathinh")[0].name == "cel" and "🎞️ Hoạt hình cel" in commands.GROUPS
    assert commands._channels("youtube cel", commands.YT_CHANNELS, commands.YT_CHANNELS) == ("cel",)
    assert commands._channels("cel") == ("cook", "kids")                      # lệnh TikTok: không có kênh hoạt hình
    calls: list = []

    class J:
        id, title_hint = 7, "Dale vs Mr. Haskett — landlord and rent"
    monkeypatch.setattr(cel_auto, "make_now", lambda src, chat_id=0, door="": calls.append((src, chat_id, door)) or J())

    async def go():
        return [await commands.run("/cel_now landlord_rent", commands.Ctx(source="tg", admin=True, reply=lambda *a: None,
                                                                             chat_id=9)),
                await commands.run("cel", commands.Ctx(source="console", admin=True, reply=lambda *a: None))]
    out = asyncio.run(go())
    assert out[0] == "🎞️ Đã xếp job #7: Dale vs Mr. Haskett — landlord and rent" and calls == [("tg", 9, "landlord_rent")]
    assert out[1].startswith("🎞️ Hoạt hình cel")
    from rmvideo.app import settings as schema
    assert schema.BY_KEY["CEL_SPEED"].check("1.10") == "1.1"
    with pytest.raises(ValueError):
        schema.BY_KEY["CEL_SPEED"].check("2")
    with pytest.raises(ValueError):
        schema.BY_KEY["CEL_TZ"].check("Mars/Olympus")
    with pytest.raises(ValueError):
        schema.BY_KEY["CEL_VOICE"].check("robot")
    snap = schema.snapshot({k: config.EDITABLE[k] for k in config.EDITABLE})
    assert not [k for k in snap if k.startswith("CEL_")]                     # không gửi sang Kaggle qua cài đặt chung
    assert any(g[0] == "cel" for g in schema.GROUPS)


def test_kaggle_busy_backs_off_without_pausing_and_keeps_making_ahead(monkeypatch):
    """1.20.0: Kaggle không cấp máy (05/12: hàng chờ đứng cả buổi chiều) không tính vào chuỗi lỗi, không dừng kênh; thử lại
    sau 30, 60, 120, 180, 180 phút; báo admin lần đầu kèm kho video còn lại. Làm được thì xoá đếm."""
    from state import queue
    _on(monkeypatch)
    sent: list = []

    async def notify(text):
        sent.append(text)
    import state
    monkeypatch.setattr(state, "notify_admin", notify)
    now = _ts(20, "10:00")
    st = cel_auto.load_state()
    st["posts"] += [{"job": 90, "time": _ts(20, "17:30")}, {"job": 91, "time": _ts(21, "06:30")}]
    cel_auto.save_state(st)
    errors = ("Kaggle chờ máy quá 35 phút",
              "Quá thời gian cho phép (55 phút) ở bước «Kaggle: đang chờ máy (54 phút)», đã hủy.",
              "Kaggle không nhận notebook: Maximum batch CPU session count of 5 reached",
              "Kaggle chờ máy quá 35 phút", "Kaggle chờ máy quá 35 phút", "Kaggle chờ máy quá 35 phút")
    waits = []
    for err in errors:
        job = job_factory.cel(brief={}, source="auto")
        job.status, job.error = "error", err
        monkeypatch.setitem(queue.jobs, job.id, job)
        st = cel_auto.load_state()
        st["pending"] = {"job": job.id, "slot_ts": _ts(21, "17:30"), "slot": "17:30"}
        cel_auto.save_state(st)
        asyncio.run(cel_auto.tick(now))
        st = cel_auto.load_state()
        waits.append(round((st["next_try"] - now) / 60))
    assert waits == [30, 60, 120, 180, 180, 180]
    assert not st["paused"] and st["streak"] == 0 and st["net_fails"] == 0 and st["busy_fails"] == 6
    assert len(sent) == 1 and "Kaggle chưa cấp máy" in sent[0] and "còn 2 video đã hẹn" in sent[0]
    msg = asyncio.run(cel_auto.tick(now + 60))
    assert msg.startswith("Kaggle chưa cấp máy") and "còn 2 video đã hẹn" in msg and msg.startswith(cel_auto.QUIET)
    assert "Kaggle chưa cấp máy 6 lần liền" in cel_auto.status_text(now + 60)
    assert cel_auto.kaggle_busy("Kaggle chờ máy quá 35 phút") and not cel_auto.kaggle_busy("Kaggle trả về video không đạt")
    # hết giờ chờ: tạo job cho khung trống SỚM nhất (khung đã có video thì bỏ qua)
    monkeypatch.setattr(queue, "pending", 0)
    put: list = []
    monkeypatch.setattr(queue, "put", lambda job, force=False: put.append(job) or 1)
    msg = asyncio.run(cel_auto.tick(now + 4 * 3600, random.Random(2)))
    assert put and cel_auto.load_state()["pending"]["slot_ts"] == _ts(21, "17:30")
    # hết kho mà Kaggle vẫn bận: báo admin lần nữa
    st = cel_auto.load_state()
    st["posts"] = []
    st["pending"]["job"] = put[0].id
    cel_auto.save_state(st)
    put[0].status, put[0].error = "error", "Kaggle chờ máy quá 35 phút"
    monkeypatch.setitem(queue.jobs, put[0].id, put[0])
    asyncio.run(cel_auto.tick(now + 4 * 3600 + 60))
    assert len(sent) == 2 and "KHÔNG còn video nào đã hẹn" in sent[1]


def test_net_error_wins_over_busy_and_success_clears_busy_count(monkeypatch, tmp_path):
    from state import queue
    _on(monkeypatch)

    async def notify(text):
        return None
    import state
    monkeypatch.setattr(state, "notify_admin", notify)
    now = _ts(20, "10:00")
    job = job_factory.cel(brief={}, source="auto")
    job.status, job.error = "error", "Kaggle: đang chờ máy — Không gọi được Kaggle: Connection reset"
    monkeypatch.setitem(queue.jobs, job.id, job)
    st = cel_auto.load_state()
    st["pending"] = {"job": job.id, "slot_ts": _ts(20, "17:30"), "slot": "17:30"}
    st["busy_fails"] = 3
    cel_auto.save_state(st)
    asyncio.run(cel_auto.tick(now))
    st = cel_auto.load_state()
    assert st["net_fails"] == 1 and st["busy_fails"] == 3
    vid = tmp_path / "v.mp4"
    vid.write_bytes(b"0" * 2000)
    ok = job_factory.cel(brief={"door": "landlord_rent", "narrator": "dale", "villain": "haskett"}, source="auto")
    ok.status, ok.post = "done", "📌 T\n\n▶ YouTube Shorts:\nTitle here.\n\nDesc.\n\n#shorts"
    ok.parts = [{"label": "Video", "path": str(vid), "token": "t"}]
    monkeypatch.setitem(queue.jobs, ok.id, ok)
    st["pending"] = {"job": ok.id, "slot_ts": _ts(20, "17:30"), "slot": "17:30"}
    cel_auto.save_state(st)
    asyncio.run(cel_auto.tick(now))
    st = cel_auto.load_state()
    assert st["busy_fails"] == 0 and st["net_fails"] == 0 and st["posts"][-1]["job"] == ok.id
