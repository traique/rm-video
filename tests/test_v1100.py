"""1.10.0 — 🎵 TikTok Content Posting API: kết nối (OAuth, refresh token xoay vòng), gửi nháp vào hộp thư, đăng thẳng tự lùi
về nháp khi TikTok chặn, chia khúc, lỗi tách khỏi Facebook, gói đăng TikTok nhường / đỡ, file xác minh URL, web."""
import asyncio
import urllib.parse

import pytest
from aiohttp import web

import config
import prompt_engine
from rmvideo.app import tiktok, tiktok_kit

NOW = 1_800_000_000.0
W = NOW + 3 * 3600                       # giờ vàng (giờ hẹn Fanpage)


@pytest.fixture
def tt(monkeypatch, tmp_path):
    """Cài đặt riêng (settings.json tạm), trạng thái riêng, thông báo admin ghi lại; xong trả cài đặt như cũ."""
    import state
    orig = config.SETTINGS_FILE
    monkeypatch.setattr(config, "SETTINGS_FILE", str(tmp_path / "s.json"))
    monkeypatch.setattr(tiktok, "STATE_FILE", str(tmp_path / "tiktok.json"))
    monkeypatch.setattr(tiktok_kit, "STATE_FILE", str(tmp_path / "tk.json"))
    monkeypatch.setattr(tiktok, "_ACCESS", {})
    monkeypatch.setattr(tiktok, "_PENDING", {})
    monkeypatch.setattr(tiktok, "CHUNK", 100_000)
    config.save_settings({"TIKTOK_CLIENT_KEY": "awkey12345", "TIKTOK_CLIENT_SECRET": "sec",
                          "PUBLIC_URL": "https://bot.example"})
    sent: list = []

    async def notify(msg, *a, **k):
        sent.append(msg)
    monkeypatch.setattr(state, "notify_admin", notify)
    yield sent
    config.SETTINGS_FILE = orig
    config._apply()


def _ok(data: dict) -> dict:
    return {"data": data, "error": {"code": "ok", "message": "", "log_id": "L1"}}


def _err(code: str, status: int) -> web.Response:
    return web.json_response({"data": {}, "error": {"code": code, "message": code, "log_id": "L2"}}, status=status)


def _fake_tiktok(calls: list, flags: dict) -> web.Application:
    app = web.Application(client_max_size=50 << 20)

    async def token(req):
        f = await req.post()
        calls.append(("token", f["grant_type"], f.get("refresh_token") or f.get("code"), f["client_key"]))
        if f["grant_type"] == "refresh_token":
            if f["refresh_token"] == "bad":
                return web.json_response({"error": "invalid_grant", "error_description": "Refresh token is invalid.",
                                          "log_id": "x"}, status=400)
            # 1.13.1: open_id theo tài khoản của token (token xoay vòng R2-… vẫn cùng tài khoản; RT-new = mã c1)
            base = f["refresh_token"]
            while base.startswith("R2-"):
                base = base[3:]
            oid = flags.get("oid", "OID1") if base == "RT-new" else "OID-" + base
            return web.json_response({"access_token": "AT-" + f["refresh_token"], "expires_in": 86400,
                                      "refresh_token": "R2-" + f["refresh_token"], "refresh_expires_in": 31536000,
                                      "open_id": oid, "scope": "user.info.basic,video.upload", "token_type": "Bearer"})
        if f["code"] != "c1" or f["redirect_uri"] != "https://bot.example/tiktok/callback":
            return web.json_response({"error": "invalid_grant", "error_description": "bad code"}, status=400)
        return web.json_response({"access_token": "AT1", "expires_in": 86400, "refresh_token": "RT-new",
                                  "refresh_expires_in": 31536000, "open_id": flags.get("oid", "OID1"),
                                  "scope": flags.get("scope", "user.info.basic,video.upload"), "token_type": "Bearer"})

    async def revoke(req):
        calls.append(("revoke", (await req.post())["token"]))
        return web.Response(text="")

    async def user(req):
        calls.append(("user", req.headers["Authorization"], req.query["fields"]))
        return web.json_response(_ok({"user": {"open_id": "OID1", "display_name": "Kể Bé Nghe"}}))

    async def creator(req):
        calls.append(("creator", req.headers["Authorization"]))
        opts = ["FOLLOWER_OF_CREATOR", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY"] if flags.get("private") else \
            ["PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY"]
        return web.json_response(_ok({"creator_username": "kebenghenha", "creator_nickname": "Kể Bé Nghe",
                                      "privacy_level_options": opts, "comment_disabled": False,
                                      "duet_disabled": True, "stitch_disabled": False,
                                      "max_video_post_duration_sec": 600}))

    def _upload_url(req, n):
        return str(req.url.with_path(f"/up/{n}").with_query({"upload_id": "u", "upload_token": "t"}))

    async def inbox(req):
        body = await req.json()
        calls.append(("inbox", req.headers["Authorization"], body))
        if flags.get("pending_cap"):
            return _err("spam_risk_too_many_pending_share", 403)
        if flags.get("scope_gone"):
            return _err("scope_not_authorized", 401)
        return web.json_response(_ok({"publish_id": "v_inbox_1", "upload_url": _upload_url(req, 1)}))

    async def direct(req):
        body = await req.json()
        calls.append(("direct", body))
        if flags.get("unaudited"):
            return _err("unaudited_client_can_only_post_to_private_accounts", 403)
        return web.json_response(_ok({"publish_id": "p_pub_1", "upload_url": _upload_url(req, 2)}))

    async def put(req):
        data = await req.read()
        assert req.query["upload_token"] == "t"                    # gửi nguyên upload_url kể cả query
        cr = req.headers["Content-Range"]
        calls.append(("put", req.match_info["n"], cr, len(data), req.headers["Content-Type"]))
        if flags.get("putfail"):
            return web.Response(status=503)
        end, total = cr.split(" ")[1].split("/")
        return web.Response(status=201 if int(end.split("-")[1]) == int(total) - 1 else 206)

    async def status(req):
        body = await req.json()
        calls.append(("status", body["publish_id"]))
        st = flags.get("status", "SEND_TO_USER_INBOX")
        return web.json_response(_ok({"status": st, "fail_reason": flags.get("fail", ""),
                                      "uploaded_bytes": flags.get("uploaded", 0),
                                      "publicaly_available_post_id": flags.get("post_ids", [])}))

    app.router.add_post("/oauth/token/", token)
    app.router.add_post("/oauth/revoke/", revoke)
    app.router.add_get("/v2/user/info/", user)
    app.router.add_post("/v2/post/publish/creator_info/query/", creator)
    app.router.add_post("/v2/post/publish/inbox/video/init/", inbox)
    app.router.add_post("/v2/post/publish/video/init/", direct)
    app.router.add_put("/up/{n}", put)
    app.router.add_post("/v2/post/publish/status/fetch/", status)
    return app


async def _with_tiktok(monkeypatch, coro_fn, flags=None):
    calls: list = []
    runner = web.AppRunner(_fake_tiktok(calls, flags if flags is not None else {}))
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    monkeypatch.setattr(tiktok, "TOKEN_URL", base + "/oauth/token/")
    monkeypatch.setattr(tiktok, "REVOKE_URL", base + "/oauth/revoke/")
    monkeypatch.setattr(tiktok, "API", base + "/v2")
    try:
        return await coro_fn(), calls
    finally:
        await runner.cleanup()


def _job(tmp_path, size=250_000, jid=7):
    vid = tmp_path / f"v{jid}.mp4"
    vid.write_bytes(b"\x00" * size)

    class Job:
        id = jid
        post = prompt_engine.platform_post("Thỏ Trắng tìm diều", "Ai đã lấy chiếc diều đỏ? 🪁", "truyenchobe, kebenghe",
                                           "Giọng đọc AI")
        parts = [{"label": "Video", "path": str(vid), "token": "tok1"}]
    return Job, str(vid)


def test_chunks_caption_and_settings():
    assert tiktok.CHUNK == 10 << 20
    assert tiktok.chunks(3 << 20) == (3 << 20, 1)                  # < 5 MB: một khúc nguyên file
    assert tiktok.chunks(10 << 20) == (10 << 20, 1)
    size = (25 << 20) + 5
    c, n = tiktok.chunks(size)
    assert (c, n) == (10 << 20, 2) and size - (n - 1) * c < 128 << 20     # khúc cuối gộp phần dư (≤ 128 MB)
    assert tiktok.cut16("a" * 3000) == "a" * 2200
    assert tiktok.cut16("🪁" * 1200) == "🪁" * 1100                 # emoji = 2 đơn vị UTF-16
    from rmvideo.app import settings as sch
    for k in ("TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN", "KIDS_TIKTOK_REFRESH_TOKEN"):
        assert k in sch.SECRET_KEYS and k in sch.REAUTH_KEYS
    assert sch.BY_KEY["TIKTOK_POST"].default == "draft"
    assert all(k.startswith(sch.SNAPSHOT_EXCLUDE_PREFIXES) for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_VERIFY",
                                                                     "KIDS_TIKTOK_REFRESH_TOKEN"))


def test_connect_flow_and_rotating_refresh_token(monkeypatch, tt):
    url = tiktok.start("kids", now=NOW)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    assert url.startswith(tiktok.AUTH_URL) and q["client_key"] == "awkey12345" and q["response_type"] == "code"
    assert q["scope"] == "user.info.basic,video.upload" and q["redirect_uri"] == "https://bot.example/tiktok/callback"
    with pytest.raises(tiktok.TTError):                                     # state lạ
        asyncio.run(tiktok.finish("khong-phai", "c1", now=NOW))
    (ch, name, warn), calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.finish(q["state"], "c1", now=NOW)))
    assert (ch, name, warn) == ("kids", "Kể Bé Nghe", "")
    assert config.KIDS_TIKTOK_REFRESH_TOKEN == "RT-new" and config.TIKTOK_REFRESH_TOKEN == ""
    info = tiktok.load_state()["channels"]["kids"]
    assert info["open_id"] == "OID1" and info["rt_exp"] == NOW + 31536000
    assert tiktok.handles("kids") and not tiktok.handles("cook")
    with pytest.raises(tiktok.TTError):
        asyncio.run(tiktok.finish(q["state"], "c1", now=NOW))              # state dùng một lần
    # refresh token xoay vòng: lần làm mới trả token mới -> lưu đè ngay, lần sau dùng token mới
    tiktok._ACCESS.clear()

    async def two():
        async with tiktok._session() as s:
            a = await tiktok.access_token("kids", s)
            b = await tiktok.access_token("kids", s)                       # trong bộ nhớ, không gọi lại
            tiktok._ACCESS.clear()
            c = await tiktok.access_token("kids", s)
            return a, b, c
    (a, b, c), calls = asyncio.run(_with_tiktok(monkeypatch, two))
    assert (a, b, c) == ("AT-RT-new", "AT-RT-new", "AT-R2-RT-new")
    assert [x[2] for x in calls if x[0] == "token"] == ["RT-new", "R2-RT-new"]
    assert config.KIDS_TIKTOK_REFRESH_TOKEN == "R2-R2-RT-new"
    # đăng thẳng xin thêm video.publish; PUBLIC_URL không https: báo lỗi
    config.save_settings({"TIKTOK_POST": "direct"})
    q2 = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(tiktok.start("cook", now=NOW)).query))
    assert q2["scope"].split(",") == ["user.info.basic", "video.upload", "video.publish"]
    (ch, _n, warn), _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.finish(q2["state"], "c1", now=NOW)))
    assert ch == "cook" and "kênh truyện bé" in warn and "video.publish" in warn      # cùng tài khoản + thiếu quyền đăng
    config.save_settings({"PUBLIC_URL": "http://bot.example"})
    with pytest.raises(tiktok.TTError, match="https"):
        tiktok.start("cook")


def test_draft_flow_end_to_end(monkeypatch, tt, tmp_path):
    sent = tt
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT1"})
    Job, path = _job(tmp_path)
    assert tiktok_kit.after_facebook("kids", Job, path, "fb", W, now=NOW)  # API lo, gói đăng nhường
    assert tiktok_kit.load_state()["items"] == []
    it = tiktok.load_state()["items"][0]
    assert it["send_at"] == W - tiktok.LEAD and it["caption"].startswith("Ai đã lấy chiếc diều đỏ?")
    assert path in tiktok.pending_paths()
    assert asyncio.run(tiktok.tick(now=NOW)) == ""                         # chưa tới giờ

    async def go():
        a = await tiktok.tick(now=W - tiktok.LEAD)
        b = await tiktok.tick(now=W - tiktok.LEAD + 10)                    # chưa tới lượt hỏi trạng thái
        c = await tiktok.tick(now=W - tiktok.LEAD + tiktok.CHECK_EVERY)
        return a, b, c
    (a, b, c), calls = asyncio.run(_with_tiktok(monkeypatch, go))
    assert "gửi nháp" in a and b == "" and "hộp thư" in c
    init = next(x for x in calls if x[0] == "inbox")
    assert init[1] == "Bearer AT-RT1" and init[2] == {"source_info": {
        "source": "FILE_UPLOAD", "video_size": 250_000, "chunk_size": 100_000, "total_chunk_count": 2}}
    puts = [x for x in calls if x[0] == "put"]
    assert [(p[2], p[3]) for p in puts] == [("bytes 0-99999/250000", 100_000), ("bytes 100000-249999/250000", 150_000)]
    assert all(p[4] == "video/mp4" for p in puts)
    it = tiktok.load_state()["items"][0]
    assert it["status"] == "inbox" and it["mode"] == "draft" and it["publish_id"] == "v_inbox_1"
    assert "hộp thư nháp" in sent[0] and "Nội dung do AI tạo" in sent[0] and "đăng lúc" in sent[0]
    assert sent[1] == it["caption"]                                         # tin riêng chỉ có chữ đăng
    assert path not in tiktok.pending_paths()
    # bạn bấm Đăng trong TikTok: lượt hỏi sau thấy PUBLISH_COMPLETE
    r, _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=W + tiktok.INBOX_EVERY),
                                     {"status": "PUBLISH_COMPLETE"}))
    assert "đã đăng từ bản nháp" in r and tiktok.load_state()["items"][0]["status"] == "posted"
    lines = tiktok_kit.status_lines("kids", W + 4000)
    assert lines[0].startswith("🎵 TikTok (API, gửi nháp") and "đã đăng 1" in lines[0]


def test_direct_post_and_fallback_to_draft(monkeypatch, tt, tmp_path):
    sent = tt
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT1", "TIKTOK_POST": "direct"})
    Job, path = _job(tmp_path, size=50_000)
    assert tiktok.after_facebook("kids", Job, path, "fb", W, now=NOW)
    assert tiktok.load_state()["items"][0]["send_at"] == W                  # đăng thẳng đúng giờ vàng

    async def go():
        a = await tiktok.tick(now=W)
        b = await tiktok.tick(now=W + tiktok.CHECK_EVERY)
        return a, b
    (a, b), calls = asyncio.run(_with_tiktok(monkeypatch, go, {"status": "PUBLISH_COMPLETE", "post_ids": [7311]}))
    d = next(x for x in calls if x[0] == "direct")[1]
    assert d["post_info"] == {"title": tiktok.load_state()["items"][0]["caption"], "privacy_level": "PUBLIC_TO_EVERYONE",
                              "disable_comment": False, "disable_duet": True, "disable_stitch": False,
                              "brand_content_toggle": False, "brand_organic_toggle": False, "is_aigc": True}
    assert d["source_info"]["total_chunk_count"] == 1 and not any(x[0] == "inbox" for x in calls)
    assert "đăng thẳng" in a and "đã đăng" in b
    assert "https://www.tiktok.com/@kebenghenha/video/7311" in sent[-1]
    # ứng dụng chưa kiểm duyệt: TikTok chặn đăng thẳng -> gửi nháp video đó, nhớ 7 ngày, báo một lần
    Job2, path2 = _job(tmp_path, size=50_000, jid=8)
    tiktok.after_facebook("kids", Job2, path2, "fb", W + 86400, now=NOW)
    r, calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=W + 86400), {"unaudited": True}))
    assert "gửi nháp" in r and [x[0] for x in calls if x[0] in ("creator", "direct", "inbox")] == \
        ["creator", "direct", "inbox"]
    assert "chưa cho đăng thẳng" in sent[-1] and "unaudited" in sent[-1]
    assert tiktok.load_state()["direct_off"]["kids"]["until"] == W + 86400 + tiktok.DIRECT_OFF
    Job3, path3 = _job(tmp_path, size=50_000, jid=9)
    tiktok.after_facebook("kids", Job3, path3, "fb", W + 2 * 86400, now=NOW)
    n = len(sent)
    r, calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=W + 2 * 86400), {"unaudited": True}))
    assert [x[0] for x in calls if x[0] in ("creator", "direct", "inbox")] == ["inbox"]
    assert not any("chưa cho đăng thẳng" in x for x in sent[n:])          # chỉ báo một lần
    assert any("chưa cho đăng thẳng" in x for x in tiktok.status_lines("kids", W + 2 * 86400))
    # tài khoản để riêng tư: không có tuỳ chọn công khai -> gửi nháp (không đăng «chỉ mình tôi»)
    st = tiktok.load_state()
    st["direct_off"] = {}
    tiktok.save_state(st)
    Job4, path4 = _job(tmp_path, size=50_000, jid=10)
    tiktok.after_facebook("kids", Job4, path4, "fb", W + 3 * 86400, now=W + 3 * 86400 - 3600)
    r, calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=W + 3 * 86400), {"private": True}))
    assert [x[0] for x in calls if x[0] in ("creator", "direct", "inbox")] == ["creator", "inbox"]


def test_errors_pause_cap_and_kit_fallback(monkeypatch, tt, tmp_path):
    sent = tt
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "bad"})
    Job, path = _job(tmp_path)
    tiktok.after_facebook("kids", Job, path, "fb", None, now=NOW)
    r, _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=NOW)))
    assert "dừng" in r and "invalid_grant" in sent[-1] and "Kết nối TikTok" in sent[-1]
    assert tiktok.paused("kids") and not tiktok.handles("kids") and tiktok.connected("kids")
    # kết nối đang dừng: video mới đi gói đăng qua Telegram như cũ, trạng thái nói rõ
    Job2, path2 = _job(tmp_path, jid=8)
    assert tiktok_kit.after_facebook("kids", Job2, path2, "fb", W, now=NOW)
    assert [i["job"] for i in tiktok_kit.load_state()["items"]] == [8]
    lines = tiktok_kit.status_lines("kids", NOW)
    assert "DỪNG" in lines[0] and any("gửi gói đăng" in x for x in lines[1:])
    assert asyncio.run(tiktok.tick(now=NOW + 60)) == ""                     # dừng: không gọi TikTok
    # kết nối lại (token mới) -> chạy tiếp; quá 5 bản nháp chờ: thử lại sau 6 giờ, nhắc dọn hộp thư
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT2"})
    r, _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=NOW + 120), {"pending_cap": True}))
    it = tiktok.load_state()["items"][0]
    assert it["status"] == "pending" and it["next_try"] >= NOW + 120 + tiktok.LATER and "5 bản chờ" in sent[-1]
    # lỗi mạng khi gửi file: thử lại có lùi giờ; lỗi xử lý video: bỏ, báo đăng tay kèm link + chữ đăng
    st = tiktok.load_state()
    st["items"][0]["next_try"] = 0
    tiktok.save_state(st)
    r, _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=NOW + 200), {"putfail": True}))
    it = tiktok.load_state()["items"][0]
    assert it["status"] == "pending" and it["tries"] == 1 and it["next_try"] > NOW + 200

    async def fail():
        await tiktok.tick(now=NOW + 1000)
        return await tiktok.tick(now=NOW + 1000 + tiktok.CHECK_EVERY)
    r, _c = asyncio.run(_with_tiktok(monkeypatch, fail, {"status": "FAILED", "fail": "frame_rate_check_failed"}))
    it = tiktok.load_state()["items"][0]
    assert it["status"] == "failed" and "frame_rate_check_failed" in sent[-2] and "/download/7/0?t=tok1" in sent[-2]
    assert sent[-1] == it["caption"]


def test_stale_upload_resumes_without_duplicate(monkeypatch, tt, tmp_path):
    """Bot dừng giữa lúc gửi file: lượt sau hỏi publish_id, TikTok đã nhận đủ thì không mở lượt tải mới."""
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT1"})
    Job, path = _job(tmp_path)
    tiktok.after_facebook("kids", Job, path, "fb", None, now=NOW)
    st = tiktok.load_state()
    st["items"][0].update(status="uploading", publish_id="v_inbox_0")
    tiktok.save_state(st)
    r, calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=NOW),
                                        {"status": "PROCESSING_UPLOAD", "uploaded": 250_000}))
    assert "đã nhận từ lượt trước" in r and not any(x[0] in ("inbox", "put") for x in calls)
    assert tiktok.load_state()["items"][0]["status"] == "processing"
    # chưa nhận đủ: tải lại từ đầu (lượt cũ chưa thành bản nháp nên không trùng)
    st = tiktok.load_state()
    st["items"][0].update(status="uploading", publish_id="v_inbox_0")
    tiktok.save_state(st)
    r, calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=NOW + 5),
                                        {"status": "PROCESSING_UPLOAD", "uploaded": 100_000}))
    assert [x[0] for x in calls if x[0] in ("inbox", "put")] == ["inbox", "put", "put"]


def test_disconnect_and_scope_removed(monkeypatch, tt, tmp_path):
    sent = tt
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT1"})
    Job, path = _job(tmp_path)
    tiktok.after_facebook("kids", Job, path, "fb", None, now=NOW)
    r, _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=NOW), {"scope_gone": True}))
    assert "dừng" in r and "scope_not_authorized" in sent[-1]
    _r, calls = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.disconnect("kids")))
    assert ("revoke", "AT-R2-RT1") in calls and config.KIDS_TIKTOK_REFRESH_TOKEN == ""
    assert not tiktok.connected("kids") and "kids" not in tiktok.load_state()["paused"]
    monkeypatch.setitem(config._ENV, "KIDS_TIKTOK_REFRESH_TOKEN", "envtok")
    with pytest.raises(tiktok.TTError, match="biến môi trường"):
        asyncio.run(tiktok.disconnect("kids"))


def test_verify_file_and_web_routes(monkeypatch, tt, tmp_path):
    from test_security import _client
    config.save_settings({"TIKTOK_VERIFY": "tiktok-developers-site-verification=AbC123 "
                                           "tiktok-developers-site-verification=Sbx999"})
    assert tiktok.verify_text("tiktokSbx999.txt") == "tiktok-developers-site-verification=Sbx999"
    assert tiktok.verify_text("tiktokZZZ.txt") == "tiktok-developers-site-verification=AbC123"
    with pytest.raises(ValueError):
        config.save_settings({"TIKTOK_VERIFY": "<script>"})

    async def go():
        async with _client(monkeypatch, tmp_path, "pw-123") as c:
            r = await c.get("/tiktokAbC123.txt")                                # công khai, không cần đăng nhập
            assert r.status == 200 and await r.text() == "tiktok-developers-site-verification=AbC123"
            assert r.content_type == "text/plain"
            assert (await c.get("/tiktok../x.txt")).status == 404
            assert (await c.get("/api/tiktok")).status == 401
            assert (await c.post("/api/login", json={"password": "pw-123"})).status == 200
            j = await (await c.get("/api/tiktok")).json()
            assert set(j) == {"cook", "kids"} and "chưa kết nối" in j["cook"][0]
            r = await c.post("/api/tiktok/kids/connect", json={})               # phiên đăng nhập chưa đủ
            assert r.status == 403 and (await r.json())["need_password"]
            r = await c.post("/api/tiktok/kids/connect", json={"_password": "pw-123"})
            assert (await r.json())["url"].startswith(tiktok.AUTH_URL) and len(tiktok._PENDING) == 1
            r = await c.post("/api/tiktok/kids/test", json={})
            assert "❌" in (await r.json())["text"] and "chưa kết nối" in (await r.json())["text"]
            c.session.cookie_jar.clear()
            r = await c.get("/tiktok/callback", params={"state": "<script>", "code": "x"})
            t = await r.text()
            assert r.status == 200 and "❌" in t and "<script>" not in t and r.headers["Cache-Control"] == "no-store"
            r = await c.get("/tiktok/callback", params={"error": "access_denied", "error_description": "User denied",
                                                        "state": "s"})
            assert "User denied" in await r.text() and "Target users" in await r.text()
        config.save_settings({"TIKTOK_VERIFY": "-"})
        async with _client(monkeypatch, tmp_path, "pw-123") as c:
            assert (await c.get("/tiktokAbC123.txt")).status == 404
    asyncio.run(go())


def test_privacy_page_mentions_tiktok_scopes():
    import os
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "privacy.html")
    t = open(p, encoding="utf-8").read()
    for s in ("user.info.basic", "video.upload", "video.publish", "tiktok.com/legal/terms-of-service"):
        assert s in t
