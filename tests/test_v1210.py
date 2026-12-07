"""1.21.0 — 05-07/12/2026 hàng chờ CHẠY NỀN của Kaggle kẹt (API, công cụ chính thức, cả Save & Run All bấm tay) nhưng phiên
trong trình soạn thảo (Run All) vẫn có máy ngay.
🎞 cel: bán tự động — bot Quick Save notebook một lô truyện, gửi link qua Zoom / Telegram, notebook tự gửi video về bot
(PUT /kout/...), bot thu từng video và hẹn YouTube; hàng chờ chạy nền chỉ thử lại mỗi ngày.
🧸 truyện bé: Kaggle không cấp máy thì không tính lỗi, không dừng kênh, nghỉ KIDS_KAGGLE_RETRY_DAYS ngày rồi thử lại."""
from __future__ import annotations

import asyncio
import json
import os
import random
import subprocess
import sys
import time

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

import cel_auto
import config
import kaggle_api
import kaggle_job
import kaggle_manual
import kids_auto
from rmvideo.app import job_factory, youtube
from rmvideo.app.flow import cel as cel_flow
from rmvideo.interfaces.web import routes_media
from test_cel_auto import _on, _ts
from test_kids import _ts as _vn_ts
from test_v146 import clean_parked  # noqa: F401  (fixture)

STORY = {"title": "Rent Trap", "narration": ["a", "b"], "shots": [], "titles": ["My landlord tried it."]}


@pytest.fixture(autouse=True)
def _iso(monkeypatch, tmp_path):
    monkeypatch.setattr(kaggle_manual, "DIR", str(tmp_path / "manual"))
    monkeypatch.setattr(cel_auto, "STATE_FILE", str(tmp_path / "cel.json"))
    monkeypatch.setattr(cel_auto, "_POSTED", {})
    monkeypatch.setattr(youtube, "STATE_FILE", str(tmp_path / "yt.json"))
    monkeypatch.setattr(config, "MAX_QUEUE", 1000)
    for k in config.EDITABLE:
        if k.startswith("CEL_"):
            monkeypatch.setattr(config, k, config.EDITABLE[k])
    monkeypatch.setattr(config, "PUBLIC_URL", "https://bot.example")


def _video(path) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:d=2", "-pix_fmt", "yuv420p",
                    str(path)], check=True)


# ---------------- Kaggle: Quick Save notebook ----------------

def test_push_quick_save_sends_notebook_kind(monkeypatch):
    calls = []
    monkeypatch.setattr(kaggle_api, "user", lambda: "quetrai")
    monkeypatch.setattr(kaggle_api, "call", lambda m, body, *a, **k: calls.append((m, body)) or {})
    nb = kaggle_manual.notebook("print('hi')")
    kaggle_api.push("rmvideo-cel-manual", "t", nb, gpu=False, quick=True)
    body = calls[0][1]
    assert body["kernelType"] == "notebook" and body["kernelExecutionType"] == "QUICK_SAVE" and not body["enableGpu"]
    assert body["enableInternet"] is True and body["text"] == nb
    kaggle_api.push("rmvideo-cel", "t", "print(1)", gpu=False)
    assert calls[1][1]["kernelType"] == "script" and "kernelExecutionType" not in calls[1][1]
    assert kaggle_manual.edit_link("rmvideo-cel-manual") == "https://www.kaggle.com/code/quetrai/rmvideo-cel-manual/edit"


def test_notebook_cell_runs_script_in_its_own_process(tmp_path):
    """Trong trình soạn thảo Kaggle đã có vòng sự kiện Jupyter: kịch bản job (asyncio.run, sys.exit) chạy ở tiến trình riêng."""
    nb = json.loads(kaggle_manual.notebook("import asyncio, sys\nasyncio.run(asyncio.sleep(0))\nprint('rm ok')\nsys.exit(0)",
                                           hosts=("localhost",)))
    assert nb["nbformat"] == 4 and len(nb["cells"]) == 1 and nb["cells"][0]["cell_type"] == "code"
    code = nb["cells"][0]["source"]
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert "rm ok" in out.stdout and "mã thoát 0" in out.stdout
    with pytest.raises(kaggle_api.KaggleError, match="quá lớn"):
        kaggle_manual.notebook("x" * 1_000_000)


def test_notebook_stops_at_once_without_internet():
    """1.21.1: lần chạy tay đầu (07/12) phiên trong trình soạn thảo không có Internet: pip lỗi, 3 truyện hỏng sau ~16 phút,
    kết quả không gửi về được. Giờ ô kiểm tên miền trước, thiếu thì dừng ngay và chỉ cách bật Internet."""
    code = json.loads(kaggle_manual.notebook("print('ran job')", hosts=("localhost", "no-such-host.invalid")))["cells"][0]["source"]
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert "KHÔNG có Internet" in out.stdout and "no-such-host.invalid" in out.stdout and "Session options" in out.stdout
    assert "ran job" not in out.stdout


def test_cel_manual_drops_a_story_when_notebook_too_big(monkeypatch):
    _on(monkeypatch)
    _notify(monkeypatch)
    now = _ts(20, "10:00")
    st = cel_auto.load_state()
    st.update(busy_fails=1, next_try=now + 86400, manual={"id": "ab", "since": now, "fails": 0, "items": [
        {"k": k, "brief": {"narrator": "dale"}, "story": {**STORY, "title": f"S{k}"}, "slot_ts": _ts(20 + k, "17:30"),
         "slot": "17:30"} for k in range(3)]})
    cel_auto.save_state(st)
    sizes = []

    def push(slug, script, **k):
        sizes.append(script.count("kaggle_job.main"))
        if len(sizes) == 1:
            raise kaggle_api.KaggleError("việc quá lớn cho một notebook Kaggle (1100KB, tối đa 1MB)")
        return "https://k/edit"
    monkeypatch.setattr(kaggle_manual, "push", push)
    monkeypatch.setattr(config, "CEL_MANUAL_BATCH", "3")
    assert "bớt còn 2" in asyncio.run(cel_auto.tick(now))
    msg = asyncio.run(cel_auto.tick(now + 60))
    assert "đã đẩy 2 truyện" in msg and [it["k"] for it in cel_auto.load_state()["manual"]["items"]] == [0, 1]


# ---------------- hộp nhận kết quả: notebook gửi về, bot thu ----------------

async def _serve(fn):
    app = web.Application(client_max_size=1 << 20)
    routes_media.add_routes(app, None, {})
    server = TestServer(app)
    await server.start_server()
    try:
        return await fn(str(server.make_url("")).rstrip("/"))
    finally:
        await server.close()


def test_upload_roundtrip_then_collect(monkeypatch, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    _video(work / "output_0.mp4")
    (work / "cover_0.jpg").write_bytes(os.urandom(3000))
    (work / "result_0.json").write_text(json.dumps({"ok": True, "token": "tk0", "qa": {"dur": 2.0}}))
    monkeypatch.setattr(kaggle_job, "UP_CHUNK", 1000)          # nhiều đoạn
    tok, url = kaggle_manual.open_box(kaggle_manual.box_names(1, ["cover.jpg", "story.json"]))
    assert url == f"https://bot.example/kout/{tok}" and not kaggle_manual.ready(tok, 0) and not kaggle_manual.started(tok)

    async def go(base):
        await asyncio.to_thread(kaggle_job.upload_results, f"{base}/kout/{tok}", str(work), "_0", ["cover.jpg", "story.json"])
        import aiohttp
        async with aiohttp.ClientSession() as s:
            r1 = await s.put(f"{base}/kout/{tok}/evil.sh?off=0", data=b"x")            # tên không thuộc lô
            r2 = await s.put(f"{base}/kout/wrong/output_0.mp4?off=0", data=b"x")       # mã sai
            r3 = await s.put(f"{base}/kout/{tok}/output_0.mp4?off=50", data=b"x")      # lệch chỗ: bot báo đang có bao nhiêu
            return r1.status, r2.status, r3.status, await r3.json()
    s1, s2, s3, j3 = asyncio.run(_serve(go))
    assert (s1, s2, s3) == (404, 404, 409) and j3 == {"size": 0}
    d = kaggle_manual.box_dir(tok)
    assert sorted(os.listdir(d)) == ["cover_0.jpg", "output_0.mp4", "result_0.json"]
    assert open(os.path.join(d, "cover_0.jpg"), "rb").read() == (work / "cover_0.jpg").read_bytes()
    assert kaggle_manual.ready(tok, 0) and kaggle_manual.started(tok)
    out = tmp_path / "tmp"
    out.mkdir()
    res = kaggle_manual.collect(tok, 0, str(out), ["cover.jpg", "story.json"], "tk0")
    assert res["ok"] and os.path.isfile(res["video"]) and list(res["files"]) == ["cover.jpg"] and res["gpu"] is False
    with pytest.raises(kaggle_api.KaggleError, match="không phải của việc này"):
        kaggle_manual.collect(tok, 0, str(out), [], "other")
    kaggle_manual.close_box(tok)
    assert kaggle_manual.box_dir(tok) is None and not os.path.exists(d)


def test_upload_resends_after_lost_reply_and_shrinks_chunk_on_413(monkeypatch, tmp_path):
    """Phản hồi mất (bot đã ghi đoạn đó) thì gửi lại đúng đoạn: bot ghi đè từ off. Proxy trước bot chặn đoạn lớn (413) thì
    chia đôi đoạn."""
    work = tmp_path / "w"
    work.mkdir()
    data = os.urandom(5000)
    (work / "output_0.mp4").write_bytes(data)
    tok, _url = kaggle_manual.open_box(kaggle_manual.box_names(1, []))
    monkeypatch.setattr(kaggle_job, "UP_CHUNK", 4096)
    monkeypatch.setattr(kaggle_job, "UP_MIN_CHUNK", 512)
    monkeypatch.setattr(kaggle_job.time, "sleep", lambda s: None)

    async def go(base):
        seen = {"n": 0}

        @web.middleware
        async def flaky(request, handler):
            body_len = request.content_length or 0
            if body_len > 1024:                                        # «proxy» chỉ cho đoạn ≤ 1KB
                await request.read()
                raise web.HTTPRequestEntityTooLarge(max_size=1024, actual_size=body_len)
            resp = await handler(request)
            seen["n"] += 1
            if seen["n"] == 2:                                          # đoạn thứ hai: bot đã ghi nhưng phản hồi mất
                raise web.HTTPBadGateway()
            return resp
        app = web.Application(middlewares=[flaky])
        routes_media.add_routes(app, None, {})
        server = TestServer(app)
        await server.start_server()
        try:
            await asyncio.to_thread(kaggle_job._put_file, str(server.make_url(f"/kout/{tok}")), "output_0.mp4",
                                    str(work / "output_0.mp4"))
        finally:
            await server.close()
    asyncio.run(go(""))
    assert open(os.path.join(kaggle_manual.box_dir(tok), "output_0.mp4"), "rb").read() == data


def test_upload_resumes_from_what_bot_kept_after_mid_chunk_drop(monkeypatch, tmp_path):
    """07/12: mạng Kaggle -> Botkeep 15-40 KB/giây, đoạn 4MB đứt giữa chừng thì gửi lại từ đầu đoạn. Giờ hỏi bot đã giữ bao
    nhiêu (bot ghi phần đã nhận vào .part) rồi gửi tiếp từ đó; còn tiến thì không tính là lỗi."""
    import io
    import urllib.error
    import urllib.parse
    data = os.urandom(10_000)
    src = tmp_path / "output_0.mp4"
    src.write_bytes(data)
    store = {"part": b"", "final": None}
    sent = {"bytes": 0, "drops": 0}
    monkeypatch.setattr(kaggle_job, "UP_CHUNK", 4000)
    monkeypatch.setattr(kaggle_job, "UP_MIN_CHUNK", 500)
    monkeypatch.setattr(kaggle_job.time, "sleep", lambda s: None)

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=None):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(req.full_url).query)
        off, body = int(q["off"][0]), req.data or b""
        have = len(store["part"])
        if off > have:
            raise urllib.error.HTTPError(req.full_url, 409, "lệch", {}, io.BytesIO(json.dumps({"size": have}).encode()))
        sent["bytes"] += len(body)
        if len(body) > 1500 and sent["drops"] < 3:             # đứt giữa đoạn: bot đã ghi được một nửa
            sent["drops"] += 1
            store["part"] = store["part"][:off] + body[:len(body) // 2]
            raise urllib.error.URLError("Connection reset by peer")
        store["part"] = store["part"][:off] + body
        if "total" in q:
            store["final"] = store["part"]
        return Resp(json.dumps({"size": len(store["part"])}).encode())
    monkeypatch.setattr(kaggle_job.urllib.request, "urlopen", urlopen)
    kaggle_job._put_file("https://bot/kout/t", "output_0.mp4", str(src))
    assert store["final"] == data and sent["drops"] == 2          # đoạn 4000 -> 2000 (đứt) -> 1000
    assert sent["bytes"] < len(data) + 3 * 4000                 # không gửi lại cả đoạn đã về


# ---------------- cel: lô làm tay ----------------

def _notify(monkeypatch) -> list:
    sent: list = []

    async def notify(text):
        sent.append(text)
    import state
    monkeypatch.setattr(state, "notify_admin", notify)
    return sent


def _busy_job(monkeypatch, slot_ts: float):
    from state import queue
    job = job_factory.cel(brief={}, source="auto")
    job.status, job.error = "error", "Kaggle chờ máy quá 35 phút"
    monkeypatch.setitem(queue.jobs, job.id, job)
    st = cel_auto.load_state()
    st["pending"] = {"job": job.id, "slot_ts": slot_ts, "slot": "17:30"}
    cel_auto.save_state(st)
    return job


def test_cel_busy_switches_to_manual_batch_and_collects(monkeypatch, tmp_path):
    from state import queue
    _on(monkeypatch)
    monkeypatch.setattr(config, "CEL_MANUAL_BATCH", "2")
    sent = _notify(monkeypatch)
    now = _ts(20, "10:00")
    _busy_job(monkeypatch, _ts(20, "17:30"))
    asyncio.run(cel_auto.tick(now))
    st = cel_auto.load_state()
    assert st["next_try"] == now + cel_auto.API_RETRY and st["busy_fails"] == 1 and st["streak"] == 0
    assert "chuyển sang làm tay" in sent[-1] and "2 truyện" in sent[-1]
    wrote: list = []

    async def write(brief, models, stories, hints=(), log=None):
        wrote.append(brief)
        return {**STORY, "title": f"Story {len(wrote)}"}
    monkeypatch.setattr(cel_auto.story_mod, "write", write)
    pushed: list = []
    monkeypatch.setattr(kaggle_manual, "push", lambda slug, script, **k: pushed.append((slug, script, k)) or "https://k/edit")
    monkeypatch.setattr(queue, "pending", 3)                    # hàng đợi bận: lô làm tay vẫn viết (không dùng hàng đợi)
    msg = asyncio.run(cel_auto.tick(now + 120, random.Random(1)))
    assert "1/2" in msg and len(wrote) == 1 and wrote[0]["key"].startswith("m")
    st = cel_auto.load_state()
    first = st["manual"]["items"][0]
    assert first["slot_ts"] == _ts(20, "17:30")
    assert all(ts != _ts(20, "17:30") for ts, _ in cel_auto.free_slots(st, now + 120))   # khung đã giữ cho lô
    asyncio.run(cel_auto.tick(now + 240, random.Random(2)))
    msg = asyncio.run(cel_auto.tick(now + 360))
    assert "đã đẩy 2 truyện" in msg and pushed[0][0] == cel_auto.SLUG_MANUAL
    assert "https://k/edit" in sent[-1] and "Run All" in sent[-1] and "Story 1" in sent[-1] and "Story 2" in sent[-1]
    script = pushed[0][1]
    assert "kaggle_job.main" in script and '"upload"' not in script                 # spec nằm trong base64
    assert "Internet phải On" in sent[-1] and pushed[0][2]["hosts"] == ("pypi.org", "bot.example")
    st = cel_auto.load_state()
    m = st["manual"]
    assert m["link"] == "https://k/edit" and kaggle_manual.box_dir(m["token"]) and all(it.get("token") for it in m["items"])
    msg = asyncio.run(cel_auto.tick(now + 480))
    assert msg.startswith("chờ bạn bấm Run All") and msg.startswith(cel_auto.QUIET)
    assert "Lô làm tay: 2 truyện" in cel_auto.status_text(now + 480)
    # video thứ hai về trước: thu nó trước, giữ đúng khung của nó
    open(os.path.join(kaggle_manual.box_dir(m["token"]), "result_1.json"), "w").write("{}")
    put: list = []
    monkeypatch.setattr(queue, "put", lambda job, force=False: put.append(job) or 1)
    msg = asyncio.run(cel_auto.tick(now + 600))
    st = cel_auto.load_state()
    assert put and put[0].brief["manual"] == {"token": m["token"], "k": 1, "spec_token": m["items"][1]["token"]}
    assert put[0].brief["story"]["title"] == "Story 2" and st["pending"]["manual"] is True
    assert st["pending"]["slot_ts"] == m["items"][1]["slot_ts"]
    # thu lỗi: tính chuỗi lỗi như truyện hỏng, nhưng không xoá đếm «Kaggle kẹt»
    put[0].status, put[0].error = "error", "Kaggle trả về video không đạt"
    monkeypatch.setitem(queue.jobs, put[0].id, put[0])
    asyncio.run(cel_auto.tick(now + 660))
    st = cel_auto.load_state()
    assert st["streak"] == 1 and st["busy_fails"] == 1 and st["manual"]
    # video đầu về: thu, xong cả lô thì đóng hộp
    open(os.path.join(kaggle_manual.box_dir(m["token"]), "result_0.json"), "w").write("{}")
    asyncio.run(cel_auto.tick(now + 720))
    assert len(put) == 2 and put[1].brief["manual"]["k"] == 0
    put[1].status, put[1].error = "error", "x"
    monkeypatch.setitem(queue.jobs, put[1].id, put[1])
    asyncio.run(cel_auto.tick(now + 780))                       # job thu lỗi
    asyncio.run(cel_auto.tick(now + 840, random.Random(3)))     # đóng lô, mở lô mới (vẫn chưa tới giờ thử hàng chờ)
    st = cel_auto.load_state()
    assert kaggle_manual.box_dir(m["token"]) is None
    assert st["manual"] and st["manual"]["id"] != m["id"] and len(wrote) == 3


def test_cel_manual_success_keeps_busy_and_old_backoff_without_public_url(monkeypatch, tmp_path):
    from state import queue
    _on(monkeypatch)
    sent = _notify(monkeypatch)
    vid = tmp_path / "v.mp4"
    vid.write_bytes(b"0" * 2000)
    job = job_factory.cel(brief={"door": "landlord_rent", "narrator": "dale", "villain": "haskett"}, source="auto")
    job.status, job.out_dur = "done", 70.0
    job.post = "📌 T\n\n▶ YouTube Shorts:\nTitle here.\n\nDesc.\n\n#shorts"
    job.parts = [{"label": "Video", "path": str(vid), "token": "t"}]
    monkeypatch.setitem(queue.jobs, job.id, job)
    now = _ts(20, "10:00")
    st = cel_auto.load_state()
    st.update(busy_fails=2, next_try=now + 3600,
              pending={"job": job.id, "slot_ts": _ts(20, "17:30"), "slot": "17:30", "manual": True})
    cel_auto.save_state(st)
    asyncio.run(cel_auto.tick(now))
    st = cel_auto.load_state()
    assert st["posts"][-1]["job"] == job.id and st["busy_fails"] == 2 and st["streak"] == 0
    # không có PUBLIC_URL (hoặc CEL_MANUAL=0): như 1.20.0, chỉ chờ Kaggle
    monkeypatch.setattr(config, "PUBLIC_URL", "")
    assert "PUBLIC_URL" in cel_auto.manual_why()
    st.update(busy_fails=0, next_try=0, pending=None)
    cel_auto.save_state(st)
    _busy_job(monkeypatch, _ts(21, "06:30"))
    asyncio.run(cel_auto.tick(now))
    st = cel_auto.load_state()
    assert st["next_try"] == now + cel_auto.BUSY_WAIT and "chuyển sang làm tay" not in sent[-1]
    assert asyncio.run(cel_auto.tick(now + 60)).startswith("Kaggle chưa cấp máy") and not st["manual"]
    monkeypatch.setattr(config, "PUBLIC_URL", "https://bot.example")
    monkeypatch.setattr(config, "CEL_MANUAL", "0")
    assert cel_auto.manual_why() == "CEL_MANUAL=0"


def test_cel_manual_retries_gemini_and_push_then_expires(monkeypatch):
    _on(monkeypatch)
    monkeypatch.setattr(config, "CEL_MANUAL_BATCH", "1")
    sent = _notify(monkeypatch)
    now = _ts(20, "10:00")
    st = cel_auto.load_state()
    st.update(busy_fails=1, next_try=now + 86400)
    cel_auto.save_state(st)
    n = {"w": 0}

    async def bad(*a, **k):
        n["w"] += 1
        raise RuntimeError("Gemini 503")
    monkeypatch.setattr(cel_auto.story_mod, "write", bad)
    for k in range(4):
        msg = asyncio.run(cel_auto.tick(now + 60 * k))
    assert n["w"] == 3 and "thử lại lúc" in msg                  # 3 lần liền lỗi: nghỉ một giờ, không gọi Gemini liên tục
    asyncio.run(cel_auto.tick(now + 600))
    assert n["w"] == 3

    async def good(*a, **k):
        return dict(STORY)
    monkeypatch.setattr(cel_auto.story_mod, "write", good)
    asyncio.run(cel_auto.tick(now + 3790))
    assert len(cel_auto.load_state()["manual"]["items"]) == 1

    def boom(slug, script, **k):
        raise kaggle_api.KaggleError("Kaggle lỗi 500")
    monkeypatch.setattr(kaggle_manual, "push", boom)
    for k in range(3):
        asyncio.run(cel_auto.tick(now + 3900 + 60 * k))
    m = cel_auto.load_state()["manual"]
    assert m["wait"] > now + 7000 and not m.get("link") and sum("không đẩy được" in s for s in sent) == 1
    assert not os.listdir(kaggle_manual.DIR) or os.listdir(kaggle_manual.DIR) == ["links.json"]  # hộp hỏng đã đóng
    monkeypatch.setattr(kaggle_manual, "push", lambda slug, script, **k: "https://k/edit")
    t = m["wait"] + 1
    asyncio.run(cel_auto.tick(t))
    m = cel_auto.load_state()["manual"]
    assert m["link"] == "https://k/edit"
    asyncio.run(cel_auto.tick(t + cel_auto.MANUAL_REMIND + 1))
    assert "Nhắc" in sent[-1]
    asyncio.run(cel_auto.tick(t + cel_auto.MANUAL_REMIND + 61))
    assert sum("Nhắc" in s for s in sent) == 1
    asyncio.run(cel_auto.tick(t + cel_auto.MANUAL_TTL + 1))
    assert "bỏ 1 truyện" in sent[-1] and kaggle_manual.box_dir(m["token"]) is None


def test_flow_collects_manual_video_without_gemini_or_kaggle(monkeypatch, tmp_path):
    job = job_factory.cel(brief={"door": "landlord_rent", "narrator": "dale", "villain": "haskett", "story": STORY,
                                 "manual": {"token": "tk", "k": 2, "spec_token": "st"}}, source="auto")
    calls = []
    monkeypatch.setattr(kaggle_manual, "collect", lambda tok, k, tmp, files, want: calls.append((tok, k, files, want))
                        or {"ok": True, "video": "/v.mp4"})
    monkeypatch.setattr(cel_flow, "finish_cel", lambda job, brief, story, res: f"done {story['title']} {res['video']}")
    monkeypatch.setattr(cel_flow.story_mod, "write", None)                  # không được gọi Gemini
    out = asyncio.run(cel_flow._process(job, str(tmp_path), job.brief))
    assert out == "done Rent Trap /v.mp4" and calls == [("tk", 2, list(cel_flow.kaggle_worker.CEL_FETCH), "st")]


def test_remember_done_finds_manual_story_by_key(monkeypatch):
    b = cel_auto.new_brief(None, random.Random(1), key="mab_0")
    assert b["key"] == "mab_0"
    job = job_factory.cel(brief=b, source="auto")
    job.id = 4321
    cel_auto.remember_done(job, b, STORY, {"qa": {"dur": 61}})
    rows = [s for s in cel_auto.load_state()["stories"] if s.get("key") == "mab_0"]
    assert len(rows) == 1 and rows[0]["title"] == "Rent Trap" and rows[0]["video_job"] == 4321


# ---------------- truyện bé: Kaggle kẹt thì thử lại theo ngày ----------------

@pytest.fixture
def kids_on(monkeypatch, tmp_path, clean_parked):  # noqa: F811
    monkeypatch.setattr(kids_auto, "_POSTED", {})
    monkeypatch.setattr(config, "KIDS_AUTO", "1")
    monkeypatch.setattr(config, "KIDS_FB_PAGE_ID", "222")
    monkeypatch.setattr(config, "KIDS_FB_PAGE_TOKEN", "tok-kids")
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_x")
    monkeypatch.setattr(config, "KIDS_KAGGLE_RETRY_DAYS", "1")
    monkeypatch.setattr(kids_auto, "watch_parked", lambda now: asyncio.sleep(0, []))
    return _notify(monkeypatch)


def _kids_fail(monkeypatch, err: str, now: float):
    from state import queue
    job = job_factory.kids(brief={}, source="auto")
    job.status, job.error = "error", err
    monkeypatch.setitem(queue.jobs, job.id, job)
    st = kids_auto.load_state()
    st["pending"] = {"job": job.id, "slot_ts": _vn_ts(20, "19:30"), "slot": "19:30"}
    kids_auto.save_state(st)
    asyncio.run(kids_auto.tick(now))
    return job


def test_kids_busy_waits_days_without_streak_or_pause(monkeypatch, kids_on):
    now = _vn_ts(20, "10:00")
    errs = ("Kaggle chờ máy quá 75 phút", "hết giờ GPU tuần này: truyện bé chờ tới khi Kaggle làm mới giờ GPU",
            "Kaggle không nhận notebook: Maximum batch GPU session count of 2 reached")
    for k, err in enumerate(errs):
        if k == 1:
            monkeypatch.setattr(config, "KIDS_KAGGLE_RETRY_DAYS", "2")
        _kids_fail(monkeypatch, err, now)
        st = kids_auto.load_state()
        assert st["next_try"] == now + (1 if k == 0 else 2) * 86400 and st["busy_fails"] == k + 1
    assert not st["paused"] and st["streak"] == 0 and len(kids_on) == 3 and "không dừng kênh" in kids_on[0]
    msg = asyncio.run(kids_auto.tick(now + 3600))
    assert msg.startswith("Kaggle không cấp máy: thử lại lúc") and "kids_tick" in msg
    assert "Kaggle không cấp máy 3 lần liền" in kids_auto.status_text(now + 3600)
    # lỗi thật vẫn tính chuỗi lỗi; lỗi mạng vẫn theo nhịp phút
    st.update(next_try=0)
    kids_auto.save_state(st)
    _kids_fail(monkeypatch, "Việc trên Kaggle lỗi: Traceback ... CUDA out of memory", now)
    assert kids_auto.load_state()["streak"] == 1
    assert asyncio.run(kids_auto.resume()) and kids_auto.load_state()["busy_fails"] == 0


def test_kids_park_expired_while_queued_counts_as_busy(monkeypatch, clean_parked):  # noqa: F811
    from state import queue
    monkeypatch.setattr(kids_auto, "_POSTED", {})
    monkeypatch.setattr(config, "KIDS_AUTO", "1")
    monkeypatch.setattr(config, "KIDS_FB_PAGE_ID", "222")
    monkeypatch.setattr(config, "KIDS_FB_PAGE_TOKEN", "tok-kids")
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_x")
    monkeypatch.setattr(config, "KIDS_KAGGLE_RETRY_DAYS", "1")
    sent = _notify(monkeypatch)
    now = time.time()
    for jid, status in ((901, "QUEUED"), (902, "ERROR"), (903, "CANCEL_ACKNOWLEDGED")):
        job = job_factory.kids(brief={}, source="auto")
        job.id, job.status, job.error = jid, "error", "Kaggle chưa xong: phiên vẫn giữ chỗ, bot theo dõi và tự thu kết quả"
        monkeypatch.setitem(queue.jobs, jid, job)
        kids_auto.park_record({"job": jid, "slug": "rmvideo-kids", "token": "t", "since": now - 5 * 3600,
                               "expires_at": now - 3600})
        monkeypatch.setattr(kaggle_api, "status", lambda slug, s=status: (s, ""))
        asyncio.run(kids_auto.watch_parked(now))
        assert kids_auto.parked_info(jid) is None
    st = kids_auto.load_state()
    assert st["busy_jobs"] == [901, 903]
    assert kids_auto.kaggle_busy(st, queue.jobs[901]) and not kids_auto.kaggle_busy(st, queue.jobs[902])
    st["pending"] = {"job": 901, "slot_ts": now + 3600, "slot": "19:30"}
    kids_auto.save_state(st)
    asyncio.run(kids_auto._tick(now, None, False))
    st = kids_auto.load_state()
    assert st["busy_fails"] == 1 and st["streak"] == 0 and any("Không tính là lỗi" in s for s in sent)


# ---------------- cài đặt ----------------

def test_settings_validate_new_keys(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SETTINGS_FILE", str(tmp_path / "s.json"))
    for k, bad in (("CEL_MANUAL_BATCH", "5"), ("KIDS_KAGGLE_RETRY_DAYS", "0"), ("CEL_MANUAL", "2")):
        with pytest.raises(ValueError, match=k):
            config.save_settings({k: bad})
    config.save_settings({"CEL_MANUAL_BATCH": "4", "KIDS_KAGGLE_RETRY_DAYS": "2", "CEL_MANUAL": "0"})
    assert cel_auto.manual_batch() == 4 and kids_auto.retry_days() == 2
