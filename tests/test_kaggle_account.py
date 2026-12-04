"""1.17.0: tài khoản Kaggle RIÊNG cho kênh hoạt hình cel (CEL_KAGGLE_API_TOKEN). Tài khoản đang dùng là biến ngữ cảnh của
kaggle_api: flow của kênh bọc `with kaggle_api.account("cel")`; số đo hàng chờ, giờ nghỉ GPU, model «sẵn sàng» và bộ nhớ đệm
hạn mức của tài khoản chính không bị phiên của tài khoản riêng đè lên; huỷ phiên (abort từ vòng sự kiện) và làm mới link
tải (luồng tải song song) vẫn đi đúng tài khoản của phiên."""
import asyncio
import os
import threading

import pytest

import config
import kaggle_api
import kaggle_worker
from kaggle_api import KaggleError


@pytest.fixture
def two_accounts(monkeypatch):
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "tok-main")
    monkeypatch.setattr(config, "KAGGLE_USERNAME", "mainuser")
    monkeypatch.setattr(config, "CEL_KAGGLE_API_TOKEN", "tok-cel")
    monkeypatch.setattr(config, "CEL_KAGGLE_USERNAME", "celuser")
    monkeypatch.setattr(kaggle_api, "_OWNER", {})

    def no_owner():
        raise KaggleError("Không gọi được Kaggle (IntrospectToken)")
    monkeypatch.setattr(kaggle_api, "owner", no_owner)          # không hỏi được chủ token: dùng tên đã điền của hồ sơ


def test_account_context_switches_token_and_user(two_accounts, monkeypatch):
    assert kaggle_api.active() == "" and kaggle_api.token() == "tok-main" and kaggle_api.user() == "mainuser"
    with kaggle_api.account("cel"):
        assert kaggle_api.active() == "cel" and kaggle_api.token() == "tok-cel" and kaggle_api.user() == "celuser"
        assert kaggle_api.configured()
        with kaggle_api.account(""):                             # lồng: về tài khoản chính rồi trở lại
            assert kaggle_api.token() == "tok-main"
        assert kaggle_api.token() == "tok-cel"
    assert kaggle_api.token() == "tok-main" and kaggle_api.main_token() == "tok-main"
    monkeypatch.setattr(config, "CEL_KAGGLE_API_TOKEN", "")    # chưa điền token riêng: kênh dùng chung tài khoản chính
    with kaggle_api.account("cel"):
        assert kaggle_api.active() == "" and kaggle_api.token() == "tok-main" and kaggle_api.user() == "mainuser"
    with kaggle_api.account("khong_co_ho_so_nay"):
        assert kaggle_api.active() == "" and kaggle_api.token() == "tok-main"


def test_calls_carry_profile_token_and_owner(two_accounts, monkeypatch):
    seen = []

    class R:
        status_code = 200
        text = "{}"

        def __init__(self, body):
            self.body = body

        def json(self):
            return {"ref": "/code/" + self.body["slug"]}

    def post(url, **kw):
        seen.append((kw["headers"]["Authorization"], kw["json"]["slug"]))
        return R(kw["json"])
    monkeypatch.setattr(kaggle_api.requests, "post", post)
    with kaggle_api.account("cel"):
        kaggle_api.push("rmvideo-cel", "x", "print(1)", gpu=False)
    kaggle_api.push("rmvideo-worker", "x", "print(1)", gpu=False)
    assert seen == [("Bearer tok-cel", "celuser/rmvideo-cel"), ("Bearer tok-main", "mainuser/rmvideo-worker")]
    monkeypatch.setattr(kaggle_api, "quota", lambda: {"gpu_left": 1.0, "gpu_used": 0.0, "refresh": ""})
    monkeypatch.setattr(kaggle_api, "_QCACHE", {})
    kaggle_api.quota_cached()
    monkeypatch.setattr(kaggle_api, "quota", lambda: {"gpu_left": 2.0, "gpu_used": 0.0, "refresh": ""})
    with kaggle_api.account("cel"):                              # bộ nhớ đệm hạn mức riêng từng tài khoản
        assert kaggle_api.quota_cached()["gpu_left"] == 2.0
    assert kaggle_api.quota_cached()["gpu_left"] == 1.0


def test_401_names_the_token_setting_of_the_active_account(two_accounts, monkeypatch):
    """1.18.1 (job #49): tài khoản riêng của kênh hoạt hình bị 401 mà lời báo bảo sửa KAGGLE_API_TOKEN."""
    class R:
        status_code = 401
        text = ""

        def json(self):
            return {}
    monkeypatch.setattr(kaggle_api.requests, "post", lambda url, **kw: R())
    with kaggle_api.account("cel"), pytest.raises(KaggleError) as e:
        kaggle_api.push("rmvideo-cel", "x", "print(1)", gpu=False)
    assert "CEL_KAGGLE_API_TOKEN" in str(e.value) and "kênh hoạt hình cel" in str(e.value)
    with pytest.raises(KaggleError) as e:
        kaggle_api.push("rmvideo-worker", "x", "print(1)", gpu=False)
    assert "dán vào KAGGLE_API_TOKEN" in str(e.value) and "tài khoản chính" in str(e.value)


async def _in_thread():
    return await asyncio.to_thread(kaggle_api.active)


def test_context_reaches_threads_only_when_bound(two_accounts):
    got = {}

    def probe(key):
        got[key] = kaggle_api.active()
    with kaggle_api.account("cel"):
        for key, target in (("raw", probe), ("bound", kaggle_api.bind(probe)), ("main", kaggle_api.bind(probe, ""))):
            t = threading.Thread(target=target, args=(key,))
            t.start()
            t.join()
        assert asyncio.run(_in_thread()) == "cel"                # asyncio.to_thread mang ngữ cảnh theo
    assert got == {"raw": "", "bound": "cel", "main": ""}
    assert kaggle_api.bind(kaggle_api.active, "cel")() == "cel" and kaggle_api.active() == ""


def test_queue_and_cooldown_are_per_account(two_accounts, monkeypatch):
    monkeypatch.setattr(kaggle_worker, "_COOL", {"until": 0.0, "why": ""})
    monkeypatch.setattr(kaggle_worker, "_ACCT", {"tok": "tok-main"})
    monkeypatch.setattr(kaggle_worker, "_READY", {"kids": "ok"})
    kaggle_worker.note_queue(600, "got")
    with kaggle_api.account("cel"):
        assert kaggle_worker._qstate()["waits"] == []            # số đo riêng, không thấy / không đè của tài khoản chính
        kaggle_worker.note_queue(50, "gave_up")
        kaggle_worker._cool(3600, "Kaggle lâu không cấp máy GPU")
        assert kaggle_worker.gpu_cool() == ""
        kaggle_worker._sync_account()                           # token đang dùng khác token chính: KHÔNG phải «đổi tài khoản»
        assert kaggle_worker._qfile().endswith("_cel.json") and os.path.exists(kaggle_worker._qfile())
    assert [w["how"] for w in kaggle_worker._qstate()["waits"]] == ["got"]
    assert kaggle_worker.gpu_cool() == "" and kaggle_worker._READY == {"kids": "ok"} and kaggle_worker._ACCT["tok"] == "tok-main"


def test_cancel_session_uses_the_sessions_account(two_accounts, monkeypatch):
    seen, done = [], threading.Event()
    monkeypatch.setattr(kaggle_api, "status", lambda slug: ("RUNNING", ""))

    def delete_kernel(slug):
        seen.append((slug, kaggle_api.active()))
        done.set()
        return {}
    monkeypatch.setattr(kaggle_api, "delete_kernel", delete_kernel)
    monkeypatch.setattr(kaggle_worker, "_slug_parked", lambda slug: False)
    with kaggle_api.account("cel"):
        run = kaggle_worker._watch("rmvideo-cel")
    assert run["acct"] == "cel"
    try:
        kaggle_worker.abort()                                   # từ vòng sự kiện (ngoài ngữ cảnh job): huỷ bằng tài khoản cel
        assert done.wait(5) and seen == [("rmvideo-cel", "cel")]
    finally:
        kaggle_worker._unwatch(run)


@pytest.mark.parametrize("main_tok, cel_tok, want", [("", "tok-cel", "cel"), ("tok-main", "", "")])
def test_process_cel_runs_kaggle_under_channel_account(two_accounts, monkeypatch, tmp_path, main_tok, cel_tok, want):
    from rmvideo.app import job_factory
    from rmvideo.app.flow import cel as flow_cel
    from rmvideo.cel import story as story_mod
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", main_tok)   # chỉ có token riêng của kênh: vẫn đủ để chạy
    monkeypatch.setattr(config, "CEL_KAGGLE_API_TOKEN", cel_tok)
    monkeypatch.setattr(config, "KAGGLE_USE", "1")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    ex = story_mod.example_story()

    async def write(brief, models=("",), stories=(), hints=(), log=None):
        return dict(ex, est_secs=70.0)
    monkeypatch.setattr(story_mod, "write", write)
    seen = {}

    async def produce(spec, tmp, on_step=None):
        seen.update(acct=kaggle_api.active(), kind=spec["kind"], enabled=kaggle_worker.enabled())
        return {"ok": True, "video": str(tmp_path / "v.mp4")}
    monkeypatch.setattr(kaggle_worker, "produce", produce)
    monkeypatch.setattr(flow_cel, "finish_cel", lambda job, brief, story, res: res["video"])
    job = job_factory.cel(brief={"door": ex["door"], "narrator": ex["narrator"], "villain": ex["villain"]}, source="auto")
    assert asyncio.run(flow_cel.process_cel(job, str(tmp_path))) == str(tmp_path / "v.mp4")
    assert seen == {"acct": want, "kind": "cel", "enabled": ""} and kaggle_api.active() == ""
    assert ("tài khoản riêng" in job.step) == bool(want)


def test_status_and_kaggle_test_mention_the_channel_account(two_accounts, monkeypatch):
    import cel_auto
    from rmvideo.app import commands
    monkeypatch.setattr(kaggle_api, "owner", lambda: "whoever")
    monkeypatch.setattr(kaggle_api, "quota", lambda: {"gpu_left": 3600.0, "gpu_used": 0.0, "refresh": ""})
    assert "Kaggle: tài khoản riêng" in cel_auto.status_text()
    out = asyncio.run(commands.run("kaggle_test", commands.Ctx(source="console", admin=True, reply=lambda *a: None)))
    assert "✅ Kaggle riêng kênh hoạt hình cel: tài khoản whoever" in out
    monkeypatch.setattr(config, "CEL_KAGGLE_API_TOKEN", "")
    assert "Kaggle: dùng chung" in cel_auto.status_text() and kaggle_api.profiles_report() == []
