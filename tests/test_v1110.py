"""1.11.0 — lệnh điều khiển bot qua chat: MỘT bộ lệnh (rmvideo/app/commands.py) cho Telegram («/kids_now»), Zoom
(«kids_now») và console; quyền quản trị; việc chạy nền nhắn lại; chữ dài cắt nhiều tin."""
import asyncio

import pytest

import config
from rmvideo.app import commands
from test_tg_bot import _msg, tg  # noqa: F401  (tg: fixture bot Telegram thật, mạng giả)
from test_v100 import _client as _zoom_client
from test_v100 import _event, _sign, zoomcfg  # noqa: F401  (zoomcfg: fixture Zoom)


def _ctx(admin=True, source="tg", replies=None, **kw):
    async def say(t):
        (replies if replies is not None else []).append(t)
    return commands.Ctx(source=source, admin=admin, reply=say, **kw)


def test_parse_names_aliases_and_registry():
    assert commands.parse("/Kids-Now@TenBot  abc")[0].name == "kids_now"
    c, args = commands.parse("tiktok_gửi bé")
    assert c.name == "tiktok_send" and args == "bé"
    assert commands.parse("auto_link https://x.y/z xoa") == (commands.REGISTRY["auto_link"], "https://x.y/z xoa")
    assert commands.parse("Hướng_dẫn")[0].name == "help" and commands.parse("huỷ")[0].name == "cancel"
    assert commands.parse("xin chào") == (None, "") and commands.parse("") == (None, "")
    # mọi lệnh có nhóm hiển thị, tên hợp lệ cho menu Telegram ([a-z0-9_], ≤ 32), đủ các việc trên web / console
    import re
    for c in commands.REGISTRY.values():
        assert c.group in commands.GROUPS and re.fullmatch(r"[a-z0-9_]{1,32}", c.name), c.name
    for need in ("auto", "auto_now", "auto_resume", "fb_test", "auto_source", "auto_link", "kids", "kids_now",
                 "kids_tick", "kids_resume", "kids_fb_test", "kids_setup", "kids_setup_status", "kids_weekly",
                 "kids_weekly_now", "kids_bgm", "cook_bgm", "bgm_kaggle", "youtube", "youtube_test", "tiktok",
                 "tiktok_test", "tiktok_send", "kaggle_test", "kaggle_check", "health", "update_ytdlp", "yt_test",
                 "clean", "setup_offline", "remove_offline", "setup_youtube", "remove_youtube", "setup_potoken",
                 "remove_potoken", "help", "bot", "jobs", "cancel", "version"):
        assert need in commands.REGISTRY, need
    assert {c.name for c in commands.REGISTRY.values() if not c.admin} == {"help", "bot", "jobs", "cancel", "version"}
    assert len(commands.menu()) == len(commands.REGISTRY) <= 100
    assert commands._channels("bé") == ("kids",) and commands._channels("bếp") == ("cook",)
    assert commands._channels("") == ("cook", "kids") and commands._channels("x", ("kids",)) == ("kids",)


def test_chunks_split_long_text():
    text = "\n".join(f"dòng {i} " + "x" * 50 for i in range(200))
    parts = commands.chunks(text, 1000)
    assert all(len(p) <= 1000 for p in parts) and "\n".join(parts) == text
    assert commands.chunks("a" * 2500, 1000) == ["a" * 1000, "a" * 1000, "a" * 500]
    assert commands.chunks("") == [""]


def test_admin_gate_help_and_errors(monkeypatch):
    out = asyncio.run(commands.run("/kids_now", _ctx(admin=False)))
    assert out.startswith("🔒") and "ADMIN_CHAT_ID" in out
    h = asyncio.run(commands.run("help", _ctx(admin=False, source="zoom")))
    assert "kids_now" not in h and "jobs" in h and "/jobs" not in h and "🔒" in h
    h = asyncio.run(commands.run("/help", _ctx()))
    for g in commands.GROUPS:
        assert g in h
    assert "/tiktok_send [be|bep]" in h and "/auto_link <link video> [xoa]" in h

    import kids_auto

    def boom(*a, **k):
        raise RuntimeError("truyện #5 đang giữ chỗ trên Kaggle")
    monkeypatch.setattr(kids_auto, "make_now", boom)
    out = asyncio.run(commands.run("/kids_now", _ctx()))
    assert out.startswith("❌ kids_now:") and "giữ chỗ" in out


def test_commands_call_existing_actions(monkeypatch):
    import autopost
    import jobs
    import kids_auto
    from rmvideo.app import tiktok
    calls: list = []

    class J:
        id, title_hint = 41, "Thỏ Trắng tìm diều"
    monkeypatch.setattr(kids_auto, "make_now", lambda src, chat_id=0: calls.append(("kids", src, chat_id)) or J())

    async def queue_link(u):
        calls.append(("link", u))
        return {"title": "Bò kho", "url": u, "dur": 62}

    async def remove_link(u):
        calls.append(("unlink", u))
        return True
    monkeypatch.setattr(autopost, "queue_link", queue_link)
    monkeypatch.setattr(autopost, "remove_link", remove_link)
    monkeypatch.setattr(autopost, "add_source", lambda u: ("tiktok", u))
    monkeypatch.setattr(jobs, "cancel_job", lambda i: f"huỷ {i}")
    monkeypatch.setattr(tiktok, "send_test", lambda ch: calls.append(("tt", ch)) or "📤 Đang gửi")

    async def tick(now=None, session=None):
        calls.append(("tick",))
        return ""
    monkeypatch.setattr(tiktok, "tick", tick)

    async def go():
        out = [await commands.run("/kids_now", _ctx(chat_id=777)),
               await commands.run("kids_now", _ctx(source="zoom")),
               await commands.run("/auto_link https://www.tiktok.com/@a/video/1.", _ctx()),
               await commands.run("/auto_link https://www.tiktok.com/@a/video/1 xoá", _ctx()),
               await commands.run("/auto_source https://www.tiktok.com/@bep", _ctx()),
               await commands.run("/auto_link", _ctx()),
               await commands.run("/cancel 12", _ctx()),
               await commands.run("/cancel 12", _ctx(admin=False)),
               await commands.run("/cancel", _ctx(admin=False, cancel_mine=lambda: "huỷ job của tôi")),
               await commands.run("/tiktok_send bếp", _ctx()),
               await commands.run("/tiktok_send", _ctx())]
        await asyncio.sleep(0.01)                     # lượt gửi TikTok chạy nền
        return out
    out = asyncio.run(go())
    assert out[0] == "🧸 Đã xếp job #41: Thỏ Trắng tìm diều" and ("kids", "tg", 777) in calls and ("kids", "web", 0) in calls
    assert "«Bò kho» (62s)" in out[2] and ("link", "https://www.tiktok.com/@a/video/1") in calls
    assert out[3] == "✅ Đã bỏ link khỏi hàng chờ" and out[4] == "✅ Đã thêm kênh TikTok: https://www.tiktok.com/@bep"
    assert out[5].startswith("❌") and "thiếu link" in out[5]
    assert out[6] == "huỷ 12" and out[7].startswith("🔒") and out[8] == "huỷ job của tôi"
    assert out[9] == out[10] == "📤 Đang gửi" and [c for c in calls if c[0] == "tt"] == [("tt", "cook"), ("tt", "kids")]
    assert calls.count(("tick",)) == 2


def test_background_command_replies_when_done(monkeypatch):
    import ytdlp_update
    replies: list = []

    async def update(log):
        log("đang tải 2026.11.30")
        log("thử YouTube: OK")
        return True
    monkeypatch.setattr(ytdlp_update, "update", update)

    async def go():
        out = await commands.run("/update_ytdlp", _ctx(replies=replies))
        await asyncio.sleep(0.05)
        return out
    out = asyncio.run(go())
    assert out.startswith("⏳ Đã bắt đầu cập nhật yt-dlp")
    assert replies and replies[0].startswith("✅ cập nhật yt-dlp: xong") and "thử YouTube: OK" in replies[0]


def test_status_commands_use_real_modules(monkeypatch, tmp_path):
    from rmvideo.app import tiktok, youtube
    monkeypatch.setattr(youtube, "STATE_FILE", str(tmp_path / "yt.json"))
    monkeypatch.setattr(tiktok, "STATE_FILE", str(tmp_path / "tt.json"))
    out = asyncio.run(commands.run("/youtube bé", _ctx()))
    assert out.startswith("kênh truyện bé:") and "YouTube" in out and "kênh bếp" not in out
    out = asyncio.run(commands.run("/tiktok", _ctx()))
    assert "kênh bếp:" in out and "kênh truyện bé:" in out and "TikTok" in out
    out = asyncio.run(commands.run("/tiktok_test bé", _ctx()))
    assert out.startswith("❌ TikTok kênh truyện bé:") and "chưa kết nối" in out
    out = asyncio.run(commands.run("/version", _ctx(admin=False)))
    from rmvideo.version import VERSION
    assert VERSION in out
    out = asyncio.run(commands.run("/bot", _ctx(admin=False)))
    assert "Hàng đợi" in out and "Dịch vụ ngoài" not in out


def test_telegram_commands_end_to_end(tg, monkeypatch):  # noqa: F811
    import kids_auto
    feed, session = tg

    class J:
        id, title_hint = 52, "Gấu Nâu và chiếc ô"
    monkeypatch.setattr(kids_auto, "make_now", lambda src, chat_id=0: J())

    async def go():
        a = await feed(_msg(111, "/help"))
        b = await feed(_msg(111, "/kids_now"))
        c = await feed(_msg(111, "/khong_co_lenh_nay"))
        d = await feed(_msg(111, "/auto_link"))                      # có «/» -> lệnh, không bị hiểu là link
        return a, b, c, d
    a, b, c, d = asyncio.run(go())
    assert any("/tiktok_send" in x for x in a)
    assert any("Đã xếp job #52" in x for x in b)
    assert any("Không hiểu lệnh «/khong_co_lenh_nay»" in x for x in c)
    assert any("thiếu link" in x for x in d)

    # người được dùng bot nhưng không phải quản trị (ADMIN_CHAT_ID = người khác): bị chặn lệnh quản trị
    monkeypatch.setattr(config, "ALLOWED_USERS", "111,222")
    monkeypatch.setattr(config, "ADMIN_CHAT_ID", "111")
    calls = asyncio.run(feed(_msg(222, "/kids_now")))
    assert any("🔒" in x for x in calls[-1:])
    calls = asyncio.run(feed(_msg(222, "/jobs")))
    assert "🔒" not in calls[-1]


def test_zoom_commands_and_admin(zoomcfg, monkeypatch, tmp_path):  # noqa: F811
    import kids_auto
    from rmvideo.interfaces.web import routes_zoom
    from rmvideo.services import zoom
    pending: list = []
    monkeypatch.setattr(routes_zoom, "spawn", lambda coro: pending.append(coro))
    monkeypatch.setattr(routes_zoom, "_seen", {})
    monkeypatch.setattr(config, "ZOOM_ALLOWED_USERS", "me@xmpp.zoom.us,other@xmpp.zoom.us")

    class J:
        id, title_hint = 61, "Mèo Cam tìm chuông"
    monkeypatch.setattr(kids_auto, "make_now", lambda src, chat_id=0: J())
    assert zoom.is_admin("ME@xmpp.zoom.us") and not zoom.is_admin("other@xmpp.zoom.us")

    async def go():
        async with _zoom_client(monkeypatch, tmp_path) as c:
            for cmd, user in (("kids_now", "me@xmpp.zoom.us"), ("kids_now", "other@xmpp.zoom.us"), ("help", "me@xmpp.zoom.us"),
                              ("xin chào", "me@xmpp.zoom.us")):
                body = _event(cmd, user)
                assert (await c.post("/zoom/events", data=body, headers=_sign(body))).status == 200
                for co in pending:
                    await co
                pending.clear()
    asyncio.run(go())
    texts = [t for _, t in zoomcfg]
    assert texts[0] == "🧸 Đã xếp job #61: Mèo Cam tìm chuông"
    assert texts[1].startswith("🔒") and "ZOOM_ADMIN" in texts[1]
    assert "Gửi link video" in texts[2] and "tiktok_send" in texts[2] and "/tiktok_send" not in texts[2]
    assert "Gõ «help» để xem mọi lệnh" in texts[-1]


def test_console_falls_back_to_chat_commands():
    import admin
    assert "commands" in admin.CONSOLE_HELP and "tiktok_send" in admin.CONSOLE_HELP
    assert commands.parse("commands")[0].name == "help"


@pytest.mark.parametrize("name", sorted(commands.REGISTRY))
def test_every_command_has_help_text(name):
    c = commands.REGISTRY[name]
    assert c.help and len(c.help) <= 120 and c.help in dict(commands.menu())[name]
