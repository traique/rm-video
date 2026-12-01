"""1.10.1 — 🎵 nút «📤 Gửi thử video lên TikTok»: gửi ngay video mới nhất của kênh vào hộp thư nháp (thử Sandbox, quay
video demo nộp kiểm duyệt), luôn gửi nháp kể cả khi TIKTOK_POST=direct, không gửi chồng."""
import asyncio

import pytest

import config
from rmvideo.app import tiktok, tiktok_kit, youtube
from test_v1100 import NOW, _job, _with_tiktok, tt  # noqa: F401  (tt: fixture dùng chung)


def test_send_test_picks_latest_video_and_forces_draft(monkeypatch, tt, tmp_path):  # noqa: F811
    sent = tt
    monkeypatch.setattr(youtube, "STATE_FILE", str(tmp_path / "yt.json"))
    from rmvideo.app import kids_weekly
    monkeypatch.setattr(kids_weekly, "STATE_FILE", str(tmp_path / "kw.json"))
    with pytest.raises(tiktok.TTError, match="chưa kết nối"):
        tiktok.send_test("kids", NOW)
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT1", "TIKTOK_POST": "direct"})
    with pytest.raises(tiktok.TTError, match="chưa có video"):
        tiktok.send_test("kids", NOW)
    # video cũ trong gói đăng TikTok, video mới hơn trong kho tổng hợp tuần (file cũ đã xoá thì bỏ qua)
    _J, old = _job(tmp_path, size=40_000, jid=3)
    st = tiktok_kit.load_state()
    st["items"] = [{"key": "kids:3", "ch": "kids", "job": 3, "path": old, "caption": "cũ", "when": NOW - 7200},
                   {"key": "kids:4", "ch": "kids", "job": 4, "path": str(tmp_path / "gone.mp4"), "when": NOW - 60}]
    tiktok_kit.save_state(st)
    _J2, new = _job(tmp_path, size=60_000, jid=5)
    kw = kids_weekly.load_state()
    kw["clips"] = [{"job": 5, "title": "Ai lấy diều đỏ?", "path": new, "added": NOW - 600}]
    kids_weekly.save_state(kw)
    assert tiktok.latest_video("kids") == (new, "Ai lấy diều đỏ?", "truyện #5")
    assert tiktok.latest_video("cook") == ("", "", "")
    msg = tiktok.send_test("kids", NOW)
    assert "video thử (truyện #5)" in msg and "hộp thư nháp" in msg
    with pytest.raises(tiktok.TTError, match="đang gửi thử"):
        tiktok.send_test("kids", NOW + 5)                                   # không gửi chồng

    async def go():
        await tiktok.tick(now=NOW)
        return await tiktok.tick(now=NOW + tiktok.CHECK_EVERY)
    r, calls = asyncio.run(_with_tiktok(monkeypatch, go))
    assert [c[0] for c in calls if c[0] in ("creator", "direct", "inbox")] == ["inbox"]    # luôn gửi nháp
    assert "video thử (truyện #5) đã vào hộp thư nháp" in sent[-2] and sent[-1] == "Ai lấy diều đỏ?"
    it = tiktok.load_state()["items"][0]
    assert it["status"] == "inbox" and it["draft"] is True and it["key"].startswith("kids:test:")
    assert tiktok.latest_video("kids")[0] == new                             # mục gửi thử không tính là video mới
    assert "Đang gửi" in tiktok.send_test("kids", NOW + 300)                # xong rồi thì gửi thử tiếp được
    # kết nối đang dừng: báo bấm Kết nối lại
    st = tiktok.load_state()
    st["paused"]["kids"] = {"why": "invalid_grant", "fp": tiktok.key_fp("kids"), "at": NOW}
    tiktok.save_state(st)
    with pytest.raises(tiktok.TTError, match="đang dừng"):
        tiktok.send_test("kids", NOW + 600)


def test_web_send_test_button(monkeypatch, tt, tmp_path):  # noqa: F811
    from test_security import _client
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT1"})
    _J, path = _job(tmp_path, size=40_000, jid=6)
    st = tiktok_kit.load_state()
    st["items"] = [{"key": "kids:6", "ch": "kids", "job": 6, "path": path, "caption": "c", "when": NOW}]
    tiktok_kit.save_state(st)
    ticks: list = []

    async def fake_tick(now=None, session=None):
        ticks.append(now)
        return ""
    monkeypatch.setattr(tiktok, "tick", fake_tick)

    async def go():
        async with _client(monkeypatch, tmp_path, "pw-123") as c:
            assert (await c.post("/api/tiktok/kids/send_test", json={})).status == 401
            assert (await c.post("/api/login", json={"password": "pw-123"})).status == 200
            j = await (await c.post("/api/tiktok/kids/send_test", json={})).json()
            await asyncio.sleep(0.05)
            assert "📤" in j["text"] and "video #6" in j["text"]
            j = await (await c.post("/api/tiktok/cook/send_test", json={})).json()
            assert j["text"].startswith("❌") and "chưa kết nối" in j["text"]
    asyncio.run(go())
    assert ticks == [None]                                                   # gửi ngay, không chờ vòng 1 phút
    html = open("static/index.html", encoding="utf-8").read()
    assert 'id="tt_kids_send"' in html and 'id="tt_cook_send"' in html
