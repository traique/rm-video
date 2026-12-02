"""1.13.1 — Kênh bếp và kênh truyện bé đăng ở hai nơi riêng: hai kết nối YouTube trỏ cùng một kênh, hai kết nối TikTok cùng
một tài khoản, hay Fanpage bé trùng Fanpage bếp thì bot giữ video (báo admin), sửa xong tự đăng tiếp; ảnh bìa YouTube kênh
bếp lấy đúng ảnh bìa của bản đăng."""
import asyncio
import os
import urllib.parse

import pytest

import config
import kids_auto
from rmvideo.app import tiktok, youtube
from test_v1100 import _with_tiktok, tt  # noqa: F401  (tt: fixture TikTok dùng chung)
from test_youtube import _with_google, yt  # noqa: F401  (yt: fixture YouTube dùng chung)

NOW = 1_800_000_000.0


def _vid(tmp_path, name="v.mp4"):
    p = tmp_path / name
    p.write_bytes(b"x" * 1000)
    return str(p)


# ---------------- YouTube ----------------

def test_youtube_same_channel_holds_both_until_fixed(monkeypatch, yt, tmp_path):  # noqa: F811
    sent = yt
    config.save_settings({"YT_REFRESH_TOKEN": "RT1", "KIDS_YT_REFRESH_TOKEN": "RTK"})
    path = _vid(tmp_path)
    assert youtube.enqueue("cook", 1, path, "Canh chua", "d", None, now=NOW)
    assert youtube.enqueue("kids", 2, path, "Thỏ trắng", "d", None, now=NOW)
    flags = {"chan": "UCX", "title": "Kênh Chung"}           # chọn nhầm: cả hai token cùng một kênh YouTube

    async def two():
        a = await youtube.tick(now=NOW)
        b = await youtube.tick(now=NOW + 1)
        return a, b
    (a, b), calls = asyncio.run(_with_google(monkeypatch, two, flags))
    st = youtube.load_state()
    assert not [c for c in calls if c[0] == "init"]           # không tải video nào lên
    assert [i["status"] for i in st["items"]] == ["pending", "pending"]
    assert st["paused"]["cook"]["same"] and st["paused"]["kids"]["same"]
    assert {st["channels"][c]["id"] for c in ("cook", "kids")} == {"UCX"}
    assert any(m.startswith("⛔ YouTube (kênh bếp) chưa tải lên") and "«Kênh Chung»" in m for m in sent)
    assert any(m.startswith("⛔ YouTube (kênh truyện bé) chưa tải lên") for m in sent)
    assert "⛔" in youtube.status_lines("cook", now=NOW)[0] and "cùng kết nối một kênh YouTube" in \
        youtube.status_lines("kids", now=NOW)[0]
    assert asyncio.run(youtube.tick(now=NOW + 2)) == ""       # đang giữ: không gọi Google
    # «Thử YouTube» cũng báo trùng
    with pytest.raises(youtube.YTError, match="cùng kết nối"):
        asyncio.run(_with_google(monkeypatch, lambda: youtube.check("kids"), flags))
    # bấm «Kết nối YouTube kênh bé» lại, chọn đúng kênh: token đổi -> hai bên tự chạy tiếp, mỗi bên lên kênh của mình
    config.save_settings({"KIDS_YT_REFRESH_TOKEN": "RTK2"})
    flags.clear()

    async def again():
        a = await youtube.tick(now=NOW + 10)
        b = await youtube.tick(now=NOW + 11)
        return a, b
    (a, b), calls = asyncio.run(_with_google(monkeypatch, again, flags))
    st = youtube.load_state()
    assert st["paused"] == {} and [i["status"] for i in st["items"]] == ["done", "done"]
    assert st["channels"]["kids"]["id"] == "UC-RTK2" and st["channels"]["cook"]["id"] == "UCX"
    puts = [c[1] for c in calls if c[0] == "put"]
    assert puts == ["Bearer AT-RT1", "Bearer AT-RTK2"]        # video bếp bằng token bếp, truyện bé bằng token bé


def test_youtube_channel_lookup_failure_does_not_block(monkeypatch, yt, tmp_path):  # noqa: F811
    """Không hỏi được kênh (mạng, token cũ): dùng thông tin đã lưu, không chặn nhầm."""
    config.save_settings({"YT_REFRESH_TOKEN": "RT1"})
    assert youtube.enqueue("cook", 1, _vid(tmp_path), "Canh chua", "d", None, now=NOW)

    async def boom(*a, **k):
        raise youtube.YTError("mạng chập chờn")
    monkeypatch.setattr(youtube, "channel_info", boom)
    _m, calls = asyncio.run(_with_google(monkeypatch, lambda: youtube.tick(now=NOW)))
    assert youtube.load_state()["items"][0]["status"] == "done" and any(c[0] == "init" for c in calls)


def test_youtube_cook_cover_matches_posted_version(tmp_path):
    full, short = _vid(tmp_path, "full.mp4"), _vid(tmp_path, "short.mp4")
    c1, c2 = _vid(tmp_path, "c1.jpg"), _vid(tmp_path, "c2.jpg")

    class Job:
        id = 5
        parts = [{"label": "Video", "path": full}, {"label": "Bản ngắn", "path": short},
                 {"label": "Ảnh bìa", "path": c1}, {"label": "Ảnh bìa Bản ngắn", "path": c2}]
    assert youtube.cover_for(Job, full) == c1 and youtube.cover_for(Job, short) == c2

    class NoShortCover(Job):
        parts = Job.parts[:3]
    assert youtube.cover_for(NoShortCover, short) == c1       # bản ngắn chưa có ảnh riêng: dùng ảnh bìa chính

    class NoCover(Job):
        parts = Job.parts[:2]
    assert youtube.cover_for(NoCover, full) == ""


# ---------------- TikTok ----------------

def _same_tiktok(oid="OIDX", name="Bếp Đong Đủ"):
    config.save_settings({"TIKTOK_REFRESH_TOKEN": "RTC", "KIDS_TIKTOK_REFRESH_TOKEN": "RTK"})
    st = tiktok.load_state()
    for ch in ("cook", "kids"):
        st["channels"][ch] = {"open_id": oid, "name": name, "fp": tiktok.key_fp(ch), "at": NOW}
    tiktok.save_state(st)


def test_tiktok_same_account_holds_until_fixed(monkeypatch, tt, tmp_path):  # noqa: F811
    sent = tt
    _same_tiktok()
    assert tiktok.same_account("cook") and tiktok.same_account("kids")
    assert not tiktok.handles("cook")                          # gói đăng qua Telegram lo trong lúc chờ
    path = _vid(tmp_path)
    assert tiktok.enqueue("cook", 1, path, "Canh chua", None, NOW, now=NOW)
    r, calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=NOW)))
    assert "giữ lại" in r and not [c for c in calls if c[0] in ("inbox", "token")]
    st = tiktok.load_state()
    assert st["paused"]["cook"]["same"] and st["items"][0]["status"] == "pending"
    assert any(m.startswith("⛔ TikTok (kênh bếp) chưa gửi") and "«Bếp Đong Đủ»" in m for m in sent)
    assert "⛔" in tiktok.status_lines("cook", now=NOW)[0]
    assert asyncio.run(tiktok.tick(now=NOW + 60)) == ""        # đang giữ
    # kết nối lại kênh bé bằng đúng tài khoản (open_id khác): kênh bếp tự gửi tiếp
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(tiktok.start("kids", now=NOW)).query))
    (_ch, _n, warn), _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.finish(q["state"], "c1", now=NOW),
                                                   {"oid": "OID-KIDS"}))
    assert warn == "" and not tiktok.same_account("cook") and tiktok.handles("cook")
    r, calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=NOW + 120)))
    inbox = [c for c in calls if c[0] == "inbox"]
    assert inbox and inbox[0][1] == "Bearer AT-RTC" and tiktok.load_state()["paused"] == {}


def test_tiktok_finish_and_check_warn_on_same_account(monkeypatch, tt):  # noqa: F811
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RTK"})
    st = tiktok.load_state()
    st["channels"]["kids"] = {"open_id": "OID1", "name": "Kể Bé Nghe", "fp": tiktok.key_fp("kids")}
    tiktok.save_state(st)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(tiktok.start("cook", now=NOW)).query))
    (ch, _n, warn), _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.finish(q["state"], "c1", now=NOW)))
    assert ch == "cook" and "KHÔNG gửi video" in warn
    with pytest.raises(tiktok.TTError, match="cùng kết nối một tài khoản TikTok"):
        asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.check("cook")))


def test_tiktok_pasted_token_makes_old_account_info_stale(tt):  # noqa: F811
    """Dán token khác tay (không qua nút kết nối): thông tin tài khoản cũ không còn chặn."""
    _same_tiktok()
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RTK-khac"})
    assert tiktok.same_account("cook") == ""


# ---------------- Facebook ----------------

def test_kids_fanpage_must_differ_from_cook(monkeypatch):
    monkeypatch.setattr(config, "KIDS_AUTO", "1")
    monkeypatch.setattr(config, "KIDS_FB_PAGE_TOKEN", "tok")
    monkeypatch.setattr(config, "KIDS_FB_PAGE_ID", "1234567")
    monkeypatch.setattr(config, "FB_PAGE_ID", " 1234567 ")
    assert "trùng FB_PAGE_ID" in kids_auto.enabled()
    monkeypatch.setattr(config, "FB_PAGE_ID", "7654321")
    assert "trùng" not in kids_auto.enabled()


def test_youtube_and_tiktok_route_by_channel(monkeypatch, yt, tmp_path):  # noqa: F811
    """after_facebook của kênh bếp chỉ xếp vào hàng kênh bếp (token bếp), không bao giờ sang kênh bé."""
    config.save_settings({"YT_REFRESH_TOKEN": "RT1", "KIDS_YT_REFRESH_TOKEN": "RTK"})
    path = _vid(tmp_path)

    class Job:
        id = 9
        post = ""
        parts = [{"label": "Video", "path": path}]
    assert youtube.after_facebook("cook", Job, path, "Canh chua", "d", None)
    it = youtube.load_state()["items"][-1]
    assert it["ch"] == "cook" and it["key"].startswith("cook:")
    assert os.path.isfile(it["path"])
