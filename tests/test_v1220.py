"""1.22.0: giọng VieNeu đọc ngay trên Botkeep (vieneu_local.py) khi Kaggle không dùng được.

Tiến trình `vieneu worker` thật cần ~600 MB model nên ở đây thay bằng một kịch bản Python nói cùng giao thức JSON từng
dòng. Phần chạy model thật chỉ chạy khi máy đã `setup_vieneu` và đặt VIENEU_REAL=1 (CI bỏ qua).
"""
import asyncio
import hashlib
import json
import os
import stat
import sys
import wave
from types import SimpleNamespace

import pytest

import config
import metrics
import vieneu_local as vn
from rmvideo.app import commands
from rmvideo.app.flow import remake
from rmvideo.media import proc, tts_engine
from rmvideo.services import kaggle_bundle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FAKE = r'''#!{python}
import json, os, struct, sys, time, wave
log = os.environ["FAKE_LOG"]
mode = os.environ.get("FAKE_MODE", "")
starts = sum(1 for l in open(log) if l.startswith("start")) if os.path.exists(log) else 0
open(log, "a").write("start %d %s\n" % (os.getpid(), " ".join(sys.argv[1:])))
if mode == "die_first" and starts == 0:
    sys.stderr.write("nạp model hỏng\n"); sys.exit(3)
for line in sys.stdin:
    req = json.loads(line)
    rid, sc = req["id"], req["scenes"][0]
    def out(**kw):
        sys.stdout.write(json.dumps(dict(kw, id=rid)) + "\n"); sys.stdout.flush()
    open(log, "a").write("req %s|%s|%s|%s\n" % (req["voice"], req["stream"], req["options"]["threads"], sc["narration"]))
    if req["voice"] == "Không Có":
        out(event="error", message="Unknown preset voice: Không Có"); continue
    if mode == "slow":
        time.sleep(30)
    out(event="loaded", backend="fake")
    out(event="audio", index=0, pcm="A" * 20000)
    p = os.path.join(req["directory"], "scene-%d.wav" % req.get("outputOffset", 0))
    with wave.open(p, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes(struct.pack("<h", 3000) * 24000)
    out(event="scene", index=0, seconds=0.5)
    out(event="complete")
open(log, "a").write("exit %d\n" % os.getpid())
'''


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """Máy «đã cài»: file chạy giả + đủ mọi file bắt buộc (đúng cỡ theo REQUIRED đã thu nhỏ)."""
    home = tmp_path / "vieneu"
    home.mkdir()
    binp = home / "vieneu"
    binp.write_text(FAKE.replace("{python}", sys.executable), encoding="utf-8")
    binp.chmod(binp.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "worker.log"
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.delenv("FAKE_MODE", raising=False)
    monkeypatch.setattr(vn, "HOME", str(home))
    monkeypatch.setattr(vn, "BIN", str(binp))
    monkeypatch.setattr(vn, "REQUIRED", {"vieneu": binp.stat().st_size})
    monkeypatch.setattr(vn, "_free_mb", lambda: 5000)
    monkeypatch.setattr(config, "VIENEU_LOCAL", "1")
    monkeypatch.setattr(metrics, "record", lambda *a, **k: None)
    return SimpleNamespace(home=home, log=log, lines=lambda kind: [x for x in log.read_text().splitlines()
                                                                  if x.startswith(kind)] if log.exists() else [])


def _dur(path) -> float:
    with wave.open(str(path), "rb") as r:
        return r.getnframes() / r.getframerate()


def test_split_text_keeps_normal_clips_whole_and_cuts_long_ones_at_sentences():
    assert vn.split_text("  Xin   chào cả nhà. ") == ["Xin chào cả nhà."] and vn.split_text("  ") == []
    assert vn.split_text("a <|x|> b") == ["a x b"]                       # dấu điều khiển của model không lọt vào lời
    sent = "Bắc chảo dầu nóng, chiên gà lửa vừa đến khi vàng đều hai mặt."
    parts = vn.split_text(" ".join([sent] * 30))
    assert len(parts) > 2 and all(len(p) <= vn.MAX_CHARS for p in parts)
    assert all(p.endswith(".") for p in parts)                           # cắt ở cuối câu, không giữa câu
    assert " ".join(parts) == " ".join([sent] * 30)                      # không mất, không lặp chữ nào
    blob = " ".join(["chữ"] * 400)                                       # không có dấu câu: cắt theo chữ
    assert " ".join(vn.split_text(blob)) == blob and all(len(p) <= vn.MAX_CHARS for p in vn.split_text(blob))


def test_unsupported_machines_are_named(monkeypatch):
    monkeypatch.setattr(vn.sys, "platform", "linux")
    monkeypatch.setattr(vn.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(vn.platform, "libc_ver", lambda: ("glibc", "2.36"))
    assert vn.unsupported() == ""
    monkeypatch.setattr(vn.platform, "libc_ver", lambda: ("glibc", "2.17"))
    assert "glibc 2.17 cũ hơn 2.28" in vn.unsupported()
    monkeypatch.setattr(vn.platform, "libc_ver", lambda: ("", ""))
    assert "không dùng glibc" in vn.unsupported()
    monkeypatch.setattr(vn.platform, "machine", lambda: "aarch64")
    assert "Linux x86_64" in vn.unsupported()


def test_required_files_cover_streaming_decoder_and_skip_clone_models():
    # thiếu codec_browser_onnx_meta.json thì bản Rust lặng lẽ giải mã cả đoạn: đo 2,2 GB RAM thay vì 1,2–1,4 GB
    assert "models/moss-audio-tokenizer-nano/codec_browser_onnx_meta.json" in vn.REQUIRED
    assert not any(x in rel for rel in vn.REQUIRED for x in ("denoiser", "speaker_encoder", "tokenizer_encode"))
    assert 550 <= vn.TOTAL_MB <= 650 and len({rel for *_x, rel, _s in vn.FILES}) == len(vn.FILES)
    for url, sha, _rel, size in vn.FILES:
        assert url.startswith("https://") and len(sha) == 64 and size > 0
        assert "/main/" not in url and "/resolve/main" not in url        # link ghim theo commit / bản phát hành


def test_vendored_binary_matches_pinned_checksums(tmp_path, monkeypatch):
    xz = os.path.join(ROOT, "vendor", vn.BIN_NAME)
    assert os.path.getsize(xz) < 4 << 20
    assert hashlib.sha256(open(xz, "rb").read()).hexdigest() == vn.BIN_XZ_SHA256
    monkeypatch.setattr(vn, "HOME", str(tmp_path))
    monkeypatch.setattr(vn, "BIN", str(tmp_path / "vieneu"))
    vn._install_bin()                                                    # bản nén cạnh mã: không tải mạng
    assert os.path.getsize(tmp_path / "vieneu") == vn.BIN_SIZE and os.access(tmp_path / "vieneu", os.X_OK)
    assert hashlib.sha256(open(tmp_path / "vieneu", "rb").read()).hexdigest() == vn.BIN_SHA256
    assert open(tmp_path / "vieneu", "rb").read(4) == b"\x7fELF"
    assert vn.BIN_NAME in vn.BIN_URL and vn.BIN_COMMIT[:7] in vn.BIN_NAME


def test_session_reads_a_batch_with_one_process_and_frees_ram_lock(fake, tmp_path):
    async def go():
        async with vn.session():
            secs = await asyncio.gather(vn.speak("câu một", "Mỹ Duyên", str(tmp_path / "a.wav")),
                                        vn.speak("câu hai", "Mỹ Duyên", str(tmp_path / "b.mp3")),
                                        vn.speak("câu ba", "Adam", str(tmp_path / "c.wav")))
            assert proc.heavy_lock().locked() and vn._state().w is not None     # đang giữ RAM: tách giọng phải chờ
            pid = vn._state().w.p.pid
        assert not proc.heavy_lock().locked() and vn._state().w is None
        assert not os.path.exists(f"/proc/{pid}/stat") or open(f"/proc/{pid}/stat").read().split()[2] == "Z"
        return secs
    assert asyncio.run(go()) == [0.5, 0.5, 0.5]
    assert len(fake.lines("start")) == 1                                 # nạp model MỘT lần cho cả lô
    assert "worker --cpu --idle-timeout 0 --home" in fake.lines("start")[0]
    reqs = fake.lines("req")
    assert [r.split("|")[0] for r in reqs] == ["req Mỹ Duyên", "req Mỹ Duyên", "req Adam"]
    assert all(r.split("|")[1] == "True" for r in reqs)                  # luôn giải mã cuốn chiếu (RAM 1,2–1,4 GB)
    assert _dur(tmp_path / "a.wav") == pytest.approx(0.5) and os.path.getsize(tmp_path / "b.mp3") > 500
    assert not [f for f in os.listdir(tmp_path) if f.startswith("vn_")]  # thư mục tạm của từng đoạn đã dọn


def test_long_clip_is_cut_then_joined_with_short_gaps(fake, tmp_path):
    text = " ".join(["Bắc chảo dầu nóng, chiên gà lửa vừa đến khi vàng đều hai mặt."] * 20)
    n = len(vn.split_text(text))
    assert n >= 3
    secs = asyncio.run(vn.speak(text, "Mỹ Duyên", str(tmp_path / "long.wav")))
    assert secs == pytest.approx(0.5 * n + vn.GAP_S * (n - 1), abs=0.01) == pytest.approx(_dur(tmp_path / "long.wav"))
    assert len(fake.lines("req")) == n and len(fake.lines("start")) == 1


def test_speak_waits_for_voice_separation_holding_the_ram_lock(fake, tmp_path):
    async def go():
        lock = proc.heavy_lock()
        await lock.acquire()                                             # tách giọng gốc đang chạy (~1,3 GB)
        t = asyncio.create_task(vn.speak("câu một", "Mỹ Duyên", str(tmp_path / "a.wav")))
        await asyncio.sleep(0.4)
        assert not t.done() and not fake.lines("start")                  # chưa bật tiến trình đọc
        lock.release()
        return await t
    assert asyncio.run(go()) == 0.5


def test_not_enough_ram_fails_without_starting(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(vn, "_free_mb", lambda: 900)

    async def go():
        with pytest.raises(vn.Fatal, match="RAM trống 900MB < 1450MB"):
            await vn.speak("câu một", "Mỹ Duyên", str(tmp_path / "a.wav"))
        assert not proc.heavy_lock().locked()
        return vn.counts()
    assert asyncio.run(go()) == (0, 1) and not fake.lines("start")


def test_ram_cap_kills_worker_and_does_not_retry(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(vn, "RSS_CAP_MB", 1)                             # mọi tiến trình đều vượt 1 MB
    monkeypatch.setenv("FAKE_MODE", "slow")
    starts, real = [], vn._start

    async def counting(st):
        starts.append(1)
        return await real(st)
    monkeypatch.setattr(vn, "_start", counting)

    async def go():
        with pytest.raises(vn.Fatal, match="quá mức 1MB"):
            await vn.speak("câu một", "Mỹ Duyên", str(tmp_path / "a.wav"))
        assert not proc.heavy_lock().locked() and vn._state().w is None
    asyncio.run(go())
    assert len(starts) == 1                                              # đọc lại cũng vượt: không bật lần hai


def test_ram_failure_turns_local_off_for_rest_of_batch_only(fake, tmp_path, monkeypatch):
    """Góp ý Codex PR #58: vượt trần RAM ở một đoạn thì các đoạn sau của lô đọc bằng giọng dự phòng luôn, không bật lại
    tiến trình (mỗi lần nạp model rồi lại vượt). Lô sau thử lại."""
    monkeypatch.setattr(vn, "RSS_CAP_MB", 1)
    monkeypatch.setenv("FAKE_MODE", "slow")
    starts, real = [], vn._start

    async def counting(st):
        starts.append(1)
        return await real(st)
    monkeypatch.setattr(vn, "_start", counting)

    async def go():
        async with vn.session():
            with pytest.raises(vn.RamError, match="quá mức 1MB"):
                await vn.speak("câu một", "Mỹ Duyên", str(tmp_path / "a.wav"))
            for k in range(3):
                with pytest.raises(vn.RamError, match="đã tắt cho các đoạn còn lại của lô"):
                    await vn.speak(f"câu {k}", "Mỹ Duyên", str(tmp_path / f"{k}.wav"))
        assert len(starts) == 1 and vn.counts() == (0, 4)
        monkeypatch.setattr(vn, "RSS_CAP_MB", 99999)
        monkeypatch.setenv("FAKE_MODE", "")
        return await vn.speak("lô sau", "Mỹ Duyên", str(tmp_path / "b.wav"))
    assert asyncio.run(go()) == 0.5 and len(starts) == 2


def test_worker_crash_is_retried_once_and_unknown_voice_is_not(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "die_first")
    assert asyncio.run(vn.speak("câu một", "Mỹ Duyên", str(tmp_path / "a.wav"))) == 0.5
    assert len(fake.lines("start")) == 2
    monkeypatch.setenv("FAKE_MODE", "")
    with pytest.raises(vn.Fatal, match="Unknown preset voice"):
        asyncio.run(vn.speak("câu một", "Không Có", str(tmp_path / "x.wav")))
    assert len(fake.lines("start")) == 3


def test_cancel_mid_clip_kills_worker_and_releases_lock(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "slow")

    async def go():
        t = asyncio.create_task(vn.speak("câu một", "Mỹ Duyên", str(tmp_path / "a.wav")))
        for _ in range(100):
            await asyncio.sleep(0.05)
            if fake.lines("req"):
                break
        pid = vn._state().w.p.pid
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t
        assert vn._state().w is None and not proc.heavy_lock().locked()
        assert not os.path.exists(f"/proc/{pid}/stat") or open(f"/proc/{pid}/stat").read().split()[2] == "Z"
        return vn.counts()
    assert asyncio.run(go()) == (0, 0)                                   # huỷ không tính là đoạn lỗi
    assert not [f for f in os.listdir(tmp_path) if f.startswith("vn_")]


def test_tts_engine_reads_vieneu_voices_on_box_and_falls_back_to_edge(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TTS_PROVIDER", "vieneu")
    edge = []

    async def fake_edge(text, path, voice, fallback=False):
        edge.append(voice)
        open(path, "wb").write(b"x")
        return [(0.0, 0.5, "x")]
    monkeypatch.setattr(tts_engine, "_edge_words", fake_edge)
    assert tts_engine.vieneu_on_box("vieneu:Mỹ Duyên") and tts_engine.vieneu_on_box("vieneu:Adam")
    assert not tts_engine.vieneu_on_box("vieneu:clone")                  # giọng nhân bản: không có ở đây
    assert not tts_engine.vieneu_on_box(config.VOICE_FEMALE) and not tts_engine.vieneu_on_box("")
    p = str(tmp_path / "a.mp3")
    assert asyncio.run(tts_engine.synth_clip_ex("Cho 50g đường", "vieneu:Mỹ Duyên", p)) == (None, "vieneu_local")
    assert "năm mươi gam" in fake.lines("req")[0] and not edge           # số / đơn vị đã đổi ra chữ trước khi đọc
    # đoạn lỗi hẳn trên máy: đọc bằng edge đúng giới tính, job không hỏng
    assert asyncio.run(tts_engine.synth_clip_ex("xin chào", "vieneu:Không Có", p))[1] == "edge"
    assert edge == [config.VOICE_FEMALE]
    # tắt trong Cài đặt / chưa cài: như trước 1.22.0
    monkeypatch.setattr(config, "VIENEU_LOCAL", "0")
    assert not tts_engine.vieneu_on_box("vieneu:Adam")
    assert asyncio.run(tts_engine.synth_clip_ex("xin chào", "vieneu:Adam", p))[1] == "edge" and edge[-1] == config.VOICE_MALE
    monkeypatch.setattr(config, "VIENEU_LOCAL", "1")
    monkeypatch.setattr(vn, "REQUIRED", {"vieneu": 1})
    assert vn.status().startswith("chưa cài") and not tts_engine.vieneu_on_box("vieneu:Adam")


def test_cached_clip_is_keyed_by_on_box_voice(fake, tmp_path, monkeypatch):
    import cache
    monkeypatch.setattr(cache, "DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(config, "TTS_PROVIDER", "vieneu")
    a, b = str(tmp_path / "a.mp3"), str(tmp_path / "b.mp3")
    asyncio.run(tts_engine.synth_clip_cached("câu giống nhau", "vieneu:Adam", a))
    asyncio.run(tts_engine.synth_clip_cached("câu giống nhau", "vieneu:Adam", b))
    assert len(fake.lines("req")) == 1 and open(a, "rb").read() == open(b, "rb").read()


def _remake(tmp_path, voice):
    r = object.__new__(remake.Remake)
    notes: list = []
    r.job = SimpleNamespace(note=notes.append, voice=voice, step="")
    r.inp, r.local_only, r.vn_ok, r.vn_bad = str(tmp_path / "src.mp4"), False, 0, 0
    r.local_ambient = lambda: None
    return r, notes


def test_remake_keeps_vieneu_voice_and_its_pace_when_kaggle_is_unusable(fake, tmp_path, monkeypatch):
    rates = []
    monkeypatch.setattr(remake.kaggle_worker, "usable", lambda job, inp=None: "Kaggle đang nghỉ")
    monkeypatch.setattr(remake.prompt_engine, "set_voice_rate", rates.append)
    r, notes = _remake(tmp_path, "vieneu:Mỹ Duyên")
    r.choose_backend()
    assert not r.remote and rates == [pytest.approx(3.08)]               # lời viết theo tốc độ Mỹ Duyên, không phải edge
    assert notes == ["ℹ️ Kaggle chưa dùng được (Kaggle đang nghỉ): giọng VieNeu đọc ngay trên Botkeep. "]
    # chưa cài: ghi chú và tốc độ như trước 1.22.0
    monkeypatch.setattr(vn, "REQUIRED", {"vieneu": 1})
    r, notes = _remake(tmp_path, "vieneu:Mỹ Duyên")
    r.choose_backend()
    assert rates[-1] is None and notes == ["ℹ️ Giọng VieNeu chưa dùng được (Kaggle đang nghỉ): đọc bằng giọng edge. "]


def test_remake_synth_reads_batch_in_one_session_and_counts_fallbacks(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TTS_PROVIDER", "vieneu")
    import cache
    monkeypatch.setattr(cache, "get", lambda *a, **k: None)
    monkeypatch.setattr(cache, "get_json", lambda *a, **k: None)
    monkeypatch.setattr(cache, "put", lambda *a, **k: None)
    monkeypatch.setattr(cache, "put_json", lambda *a, **k: None)
    r, _ = _remake(tmp_path, "vieneu:Adam")
    segs = [{"i": k} for k in range(4)]
    out = asyncio.run(r.synth(segs, [(k, f"câu số {k}") for k in range(4)], str(tmp_path)))
    assert sorted(out) == [0, 1, 2, 3] and all(os.path.getsize(v["path"]) > 500 and v["words"] is None for v in out.values())
    assert len(fake.lines("start")) == 1 and (r.vn_ok, r.vn_bad) == (4, 0)
    assert "Giọng VieNeu đọc 4 đoạn trên Botkeep" in r.job.step


def test_download_checks_sha_and_resumes_partial_file(tmp_path, monkeypatch):
    import http.server
    import threading
    data = os.urandom(300_000)
    (tmp_path / "srv").mkdir()
    (tmp_path / "srv" / "f.bin").write_bytes(data)
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            rng = self.headers.get("Range")
            seen.append(rng)
            start = int(rng.split("=")[1].rstrip("-")) if rng else 0
            self.send_response(206 if rng else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            try:
                self.wfile.write(data[start:])
            except OSError:                                              # bên tải đã đóng kết nối
                pass

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(vn.time, "sleep", lambda s: None)
    url = f"http://127.0.0.1:{srv.server_address[1]}/f.bin"
    sha = hashlib.sha256(data).hexdigest()
    try:
        dst = str(tmp_path / "out" / "f.bin")
        (tmp_path / "out").mkdir()
        open(dst + ".part", "wb").write(data[:100_000])                  # lượt trước rớt mạng ở 100 KB
        vn._download(url, sha, dst)
        assert open(dst, "rb").read() == data and seen == ["bytes=100000-"] and not os.path.exists(dst + ".part")
        with pytest.raises(RuntimeError, match="sai checksum"):
            vn._download(url, "0" * 64, str(tmp_path / "out" / "bad.bin"), tries=2)
        assert not os.path.exists(tmp_path / "out" / "bad.bin") and not os.path.exists(tmp_path / "out" / "bad.bin.part")
    finally:
        srv.shutdown()


@pytest.mark.parametrize("length_header", [True, False])
def test_download_keeps_partial_file_when_connection_closes_early(tmp_path, monkeypatch, length_header):
    """Góp ý Codex PR #58: kết nối đóng giữa chừng thì giữ .part và tải tiếp từ chỗ dở, không xoá rồi tải lại từ đầu.
    Có Content-Length: urllib ném IncompleteRead (không phải OSError — trước đây lọt ra ngoài vòng thử lại). Không có:
    thân thiếu kết thúc êm, phải so với số byte đúng."""
    import http.server
    import threading
    data = os.urandom(400_000)
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            rng = self.headers.get("Range")
            seen.append(rng)
            start = int(rng.split("=")[1].rstrip("-")) if rng else 0
            stop = min(len(data), start + 150_000)                      # mỗi lượt chỉ gửi được 150 KB rồi đứt
            self.send_response(206 if rng else 200)
            if length_header:
                self.send_header("Content-Length", str(len(data) - start))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(data[start:stop])
            except OSError:
                pass
            self.close_connection = True

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(vn.time, "sleep", lambda s: None)
    url = f"http://127.0.0.1:{srv.server_address[1]}/f.bin"
    dst = str(tmp_path / "f.bin")
    try:
        vn._download(url, hashlib.sha256(data).hexdigest(), dst, tries=4, size=len(data))
        assert open(dst, "rb").read() == data and not os.path.exists(dst + ".part")
        assert seen == [None, "bytes=150000-", "bytes=300000-"]
    finally:
        srv.shutdown()


def test_install_refuses_unsupported_machine_and_full_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(vn, "HOME", str(tmp_path / "vieneu"))
    lines: list = []
    monkeypatch.setattr(vn, "unsupported", lambda: "glibc 2.17 cũ hơn 2.28")
    assert asyncio.run(vn.install(lines.append)) is False and "glibc 2.17" in lines[-1]
    monkeypatch.setattr(vn, "unsupported", lambda: "")
    monkeypatch.setattr(vn.shutil, "disk_usage", lambda p: SimpleNamespace(free=300 << 20))
    assert asyncio.run(vn.install(lines.append)) is False and "Ổ đĩa còn 300MB" in lines[-1] and "clean" in lines[-1]
    assert vn.status() == "chưa cài"
    vn.remove(lines.append)
    assert not os.path.exists(tmp_path / "vieneu")


def test_console_commands_zip_and_kaggle_bundle():
    import admin
    for name in ("setup_vieneu", "remove_vieneu", "vieneu_test"):
        assert name in commands.REGISTRY and commands.REGISTRY[name].admin and name in admin.COMMANDS
    assert "vieneu_local" in kaggle_bundle.OPTIONAL and "vieneu_local.py" not in kaggle_bundle.files()
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    try:
        import botkeep_zip
    finally:
        sys.path.pop(0)
    assert not "vieneu_local.py".startswith(botkeep_zip.SKIP)            # mã chạy có trong zip…
    assert f"vendor/{vn.BIN_NAME}".startswith(botkeep_zip.SKIP)          # …file chạy 3,4 MB thì không (zip chỉ 4 MB)
    assert not any(f.startswith("vendor/") for f in botkeep_zip.runtime_files())
    assert config.EDITABLE["VIENEU_LOCAL"] == "1"


@pytest.mark.skipif(not (os.environ.get("VIENEU_REAL") == "1" and vn.available()), reason="cần setup_vieneu + VIENEU_REAL=1")
def test_real_model_reads_within_ram_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "VIENEU_LOCAL", "1")
    r = asyncio.run(vn.selftest())
    assert 2.0 < r["secs"] < 8.0 and 0 < r["peak_mb"] < vn.RSS_CAP_MB
    assert json.dumps(r)
