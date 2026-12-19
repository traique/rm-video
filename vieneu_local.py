"""Giọng VieNeu-TTS v3 Turbo đọc NGAY TRÊN BOTKEEP (cài bằng lệnh `setup_vieneu`, gỡ bằng `remove_vieneu`), ~600MB.

Cùng model + cùng 8 giọng miền Nam bot vẫn đọc trên Kaggle (Mỹ Duyên, Adam…), nhưng chạy bằng bản Rust + ONNX Runtime CPU
(https://github.com/vuisme/VieNeu-TTS-Rust, Apache-2.0): không Python, không PyTorch. Dùng làm đường lùi của remake khi
Kaggle kẹt / hết giờ GPU / lỗi — trước đây lúc đó video đổi sang giọng edge (Hoài My / Nam Minh).

Đo 19/12/2026 (Xeon 2.3GHz, giọng Mỹ Duyên, 5 câu = 30 giây giọng):
- 1 lõi: 35 giây (1,15 giây máy / giây giọng); 2 lõi: 26 giây.
- RAM KHI giải mã cuốn chiếu (`stream`): 1,2 GB ở đoạn đầu, lên 1,26–1,39 GB sau vài đoạn rồi
  đứng yên (đo một phiên 25 đoạn = 150 giây giọng: không tăng tiếp, không cần bật lại tiến trình giữa lô). Giải mã cả
  đoạn thì câu 55 chữ lên 2,45 GB — quá máy Botkeep 2 GB.
  Thiếu file `codec_browser_onnx_meta.json` thì bản Rust LẶNG LẼ rơi về giải mã cả đoạn (đo: 2,2 GB), nên file này nằm
  trong danh sách bắt buộc, và tiến trình đọc luôn có canh RAM: vượt RSS_CAP_MB là dừng, đoạn đó đọc bằng edge.

Cách chạy: MỘT tiến trình `vieneu worker` (JSON từng dòng qua stdin / stdout) nạp model một lần cho cả lô đoạn, sống trong
`session()` và bị dừng ngay khi lô xong để trả RAM cho bước dựng hình. Tiến trình này và việc tách giọng gốc (~1,3 GB)
không chạy cùng lúc: cả hai giữ `proc.heavy_lock()`.

File chạy: bản phát hành của dự án gốc đòi glibc 2.43 (không chạy được trên Ubuntu 24.04 / Debian 12), nên bot dùng bản
tự biên dịch cho glibc >= 2.28 từ đúng commit BIN_COMMIT (scripts/build_vieneu.sh), lưu ở vendor/ trên nhánh chính và tải
về lúc cài (zip Botkeep chỉ được 4 MB). Mọi file tải về đều kiểm SHA-256. Không hỗ trợ giọng nhân bản (clone) ở đây.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import http.client
import json
import logging
import lzma
import math
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import wave
import weakref
from collections import deque
from collections.abc import AsyncIterator, Callable
from typing import Any

import config
from rmvideo.media import ff, proc

BASE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.join(os.environ.get("OFFLINE_MODELS") or os.path.join(BASE, "models"), "vieneu")
BIN = os.path.join(HOME, "vieneu")

BIN_VERSION, BIN_COMMIT = "0.1.2", "617999fdecdeca3f331b3c804c74e8a6ba2a7558"
BIN_NAME = f"vieneu-{BIN_VERSION}-{BIN_COMMIT[:7]}-linux-x86_64.xz"
BIN_URL = f"https://raw.githubusercontent.com/traique/rm-video/ccr-0f4ff082-rshcy5/vendor/{BIN_NAME}"
BIN_XZ_SHA256 = "5248a5199c62da3bc76731835a9061716a1dd96dca897d5b10a55c15005d9bd7"
BIN_SHA256 = "3afdc5d00d1a0cfc00948ece42cb46d7cf7ac905bec9a4ecf3d3fe87b2efd3af"
BIN_SIZE = 11289792
MIN_GLIBC = (2, 28)                    # bản biên dịch và ONNX Runtime 1.31.1 đều cần glibc >= 2.28

ORT_VERSION = "1.31.1"
ORT_URL = f"https://github.com/microsoft/onnxruntime/releases/download/v{ORT_VERSION}/onnxruntime-linux-x64-{ORT_VERSION}.tgz"
ORT_TGZ_SHA256 = "c849e36a1ef3e22d4ff217b9d1ce4a3cf5b9467b975610913ae959ad5b16bdc9"
ORT_LIB = f"libonnxruntime.so.{ORT_VERSION}"
ORT_LIB_SIZE = 29345384

_HF = "https://huggingface.co"
_BASE = f"{_HF}/pnnbao-ump/VieNeu-TTS-v3-Turbo/resolve/61b85e3d937fbbacb387714180e8182823512523"
_CODEC = f"{_HF}/OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX/resolve/ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae"
_M, _C = "models/vieneu-tts-v3-turbo", "models/moss-audio-tokenizer-nano"
# (link, SHA-256, đường dẫn trong HOME, số byte). Chỉ các file giọng dựng sẵn cần: bỏ denoiser / speaker_encoder / bộ mã
# hoá codec (115 MB, chỉ dùng khi nhân bản giọng).
FILES: tuple[tuple[str, str, str, int], ...] = (
    (f"{_BASE}/config.json", "eee8e032cb936a60312f594a8156c086173a9c0255a545bd11a448f22a7c77ae",
     f"{_M}/config.json", 1553),
    (f"{_BASE}/onnx_update/config.json", "17d89d414ee302a82db7b330bf57b4cdf8541569392119c81f552178cafcb79b",
     f"{_M}/onnx_update/config.json", 2152),
    (f"{_BASE}/onnx_update/tokenizer.json", "6cc6bcbe380b8c37bd9f2514e37c5dfa3e00e122c6e3125dae5c4afe48e39158",
     f"{_M}/onnx_update/tokenizer.json", 22320),
    (f"{_BASE}/onnx_update/vieneu_acoustic_cached.onnx", "f631e3387c788c3d8b9a5ac5df94952af5bc4c4d1049ff8a751e76a246fff2d4",
     f"{_M}/onnx_update/vieneu_acoustic_cached.onnx", 7207223),
    (f"{_BASE}/onnx_update/vieneu_decode_step.onnx", "bedc379cea61ea5d616312750d95ad3924e055856662d19187a889a5edc24ceb",
     f"{_M}/onnx_update/vieneu_decode_step.onnx", 306134),
    (f"{_BASE}/onnx_update/vieneu_prefill.onnx", "27f8b064f6b57b5448e95d095f1959588c005d614678045c2b97ecccf3b7a0f7",
     f"{_M}/onnx_update/vieneu_prefill.onnx", 324499),
    (f"{_BASE}/onnx_update/vieneu_v3_heads.npz", "fb22484baa424bbb775133a6e5f0d00d6299b2b256fbe3312a864b85b9aed01e",
     f"{_M}/onnx_update/vieneu_v3_heads.npz", 52219622),
    (f"{_CODEC}/codec_browser_onnx_meta.json", "3e291c883bb7d11ff2fe8e964e3e495519760358859f35c951254c7741592731",
     f"{_C}/codec_browser_onnx_meta.json", 17036),
    (f"{_CODEC}/moss_audio_tokenizer_decode_full.onnx", "0fbbafe3fd4afa2a019af5c5ced204af6e2d1db044fa40f021525d2aee95b4ac",
     f"{_C}/moss_audio_tokenizer_decode_full.onnx", 681902),
    (f"{_CODEC}/moss_audio_tokenizer_decode_step.onnx", "9527c86a29e1837edec1f74db57d5eeaadb3a715af3382703566460afed25855",
     f"{_C}/moss_audio_tokenizer_decode_step.onnx", 351400),
    (f"{_CODEC}/moss_audio_tokenizer_decode_shared.data", "e69d52e0f4e84ca27850557ee54face46632d3a5a16c89bd246c7c408466dcad",
     f"{_C}/moss_audio_tokenizer_decode_shared.data", 44198912),
    (f"https://raw.githubusercontent.com/vuisme/VieNeu-TTS-Rust/{BIN_COMMIT}/assets/voices_v3_turbo.json",
     "e1f13cd2c2e0d29fdab5e15bfd7a30f3d7b768e6132bb43dd2b853f8efefdce9", "models/voices_v3_turbo.json", 180332),
    ("https://github.com/pnnbao97/sea-g2p/releases/download/v0.11.0/sea_g2p.bin",
     "4346e690d0711ebc5231e7a42c5c88aaf6e40377e894b4617c018fd81c6f4096", "models/sea_g2p.bin", 62829820),
    (f"{_BASE}/onnx_update/vieneu_backbone_shared.data", "c7c072193db33d0542457e2612c7272c44c4279d1cafaf0aa4c379964911db2f",
     f"{_M}/onnx_update/vieneu_backbone_shared.data", 415319040),
)
# file -> số byte đúng: có mặt đủ cỡ mới coi là đã cài (SHA-256 đã kiểm lúc tải, trước khi đổi tên từ .part)
REQUIRED: dict[str, int] = {**{rel: size for _u, _s, rel, size in FILES},
                            "vieneu": BIN_SIZE, f"runtime/{ORT_LIB}": ORT_LIB_SIZE}
TOTAL_MB = sum(REQUIRED.values()) >> 20

NEED_MB = int(os.environ.get("VIENEU_NEED_MB", "1450"))        # RAM trống tối thiểu để bật tiến trình đọc (đỉnh đo 1,4 GB)
RSS_CAP_MB = int(os.environ.get("VIENEU_RSS_CAP_MB", "1550"))  # tiến trình đọc vượt mức này là dừng (máy Botkeep 2 GB)
MAX_CHARS = 550                        # worker nhận tối đa 600 ký tự một lượt: đoạn dài hơn cắt theo câu rồi nối
GAP_S = 0.18                           # khoảng lặng giữa hai mẩu của một đoạn bị cắt
SR = 48000
TEST_LINE = "Xin chào, đây là giọng đọc thử ngay trên máy của bot."


class Fatal(RuntimeError):
    """Lỗi đọc lại cũng vậy (giọng lạ, chưa cài, thiếu RAM): không thử lần hai."""


class RamError(Fatal):
    """Thiếu RAM / vượt trần RAM: các đoạn còn lại của lô đọc bằng giọng dự phòng luôn, không bật lại tiến trình."""


# ---------------- có dùng được không ----------------

def unsupported() -> str:
    """'' nếu máy này chạy được file `vieneu`; không thì lý do."""
    if not sys.platform.startswith("linux") or platform.machine().lower() not in ("x86_64", "amd64"):
        return f"chỉ có bản cho Linux x86_64 (máy này: {sys.platform} {platform.machine()})"
    lib, ver = platform.libc_ver()
    if lib != "glibc":
        return "hệ điều hành không dùng glibc (vd Alpine): file chạy và ONNX Runtime đều cần glibc"
    try:
        got = tuple(int(x) for x in ver.split(".")[:2])
    except ValueError:
        return f"không đọc được phiên bản glibc ({ver!r})"
    if got < MIN_GLIBC:
        return f"glibc {ver} cũ hơn {MIN_GLIBC[0]}.{MIN_GLIBC[1]}"
    return ""


def missing() -> list[str]:
    out = []
    for rel, size in REQUIRED.items():
        try:
            if os.path.getsize(os.path.join(HOME, rel)) != size:
                out.append(rel)
        except OSError:
            out.append(rel)
    return out


def available() -> bool:
    return not missing()


def enabled() -> bool:
    """Đã cài và chưa tắt trong Cài đặt (VIENEU_LOCAL=0)."""
    return getattr(config, "VIENEU_LOCAL", "1") != "0" and available()


def can_read(voice: str) -> bool:
    """Giọng `vieneu:<tên>` đọc được ở đây? Giọng nhân bản thì không (cần thêm 115 MB model + đoạn mẫu)."""
    from rmvideo.domain import voices
    name = voices.voice_name(voice or "")
    return bool(name) and name != voices.CLONE and enabled()


def status() -> str:
    if available():
        return "đã cài" + ("" if enabled() else " (đang tắt: VIENEU_LOCAL=0)")
    return "chưa cài" if len(missing()) == len(REQUIRED) else f"cài dở (thiếu {len(missing())} file, gõ setup_vieneu)"


def threads() -> int:
    """Số luồng ONNX: theo số lõi container, làm tròn lên (1,5 vCPU -> 2), tối đa 4."""
    return max(1, min(4, math.ceil(ff.cgroup_cpus() - 0.01)))


# ---------------- tiến trình đọc ----------------

class _Worker:
    def __init__(self, p: asyncio.subprocess.Process, rid: int):
        self.p, self.rid = p, rid
        self.peak_mb = 0
        self.killed_why = ""
        self.err: deque[str] = deque(maxlen=8)
        self.tasks: list[asyncio.Task] = []


class _State:
    def __init__(self) -> None:
        self.req = asyncio.Lock()            # worker đọc tuần tự: một yêu cầu một lúc
        self.users = 0
        self.w: _Worker | None = None
        self.heavy: asyncio.Lock | None = None
        self.peak_mb = 0                     # RAM đỉnh của phiên gần nhất (lệnh vieneu_test / log)
        self.n = 0
        self.ok = self.failed = 0            # số đoạn đọc được / lỗi hẳn (caller đọc bằng giọng dự phòng)
        # lý do tắt đọc trên máy cho tới hết phiên (thiếu / vượt RAM): mỗi đoạn sau bật lại tiến trình cũng sẽ vượt, chỉ
        # tốn thời gian nạp model (góp ý Codex PR #58). Xoá khi phiên kết thúc: lô sau thử lại.
        self.off_why = ""


_STATES: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, _State] = weakref.WeakKeyDictionary()


def _state() -> _State:
    loop = asyncio.get_running_loop()
    st = _STATES.get(loop)
    if st is None:
        st = _STATES[loop] = _State()
    return st


def _free_mb() -> int:
    v = ff.mem_available_mb()
    return 99999 if v is None else v


async def _watch(w: _Worker) -> None:
    """Canh RAM: giải mã cả đoạn (thay vì cuốn chiếu) hay câu quá dài có thể đẩy RSS quá 2 GB và hệ thống giết cả bot."""
    while w.p.returncode is None:
        rss = ff._rss_mb(w.p.pid)
        w.peak_mb = max(w.peak_mb, rss)
        if rss > RSS_CAP_MB:
            w.killed_why = f"dùng {rss}MB RAM, quá mức {RSS_CAP_MB}MB"
            logging.warning("VieNeu trên máy: %s -> dừng tiến trình đọc", w.killed_why)
            with contextlib.suppress(ProcessLookupError):
                w.p.kill()
            return
        await asyncio.sleep(0.4)


async def _stderr(w: _Worker) -> None:
    assert w.p.stderr is not None
    while line := await w.p.stderr.readline():
        w.err.append(line.decode(errors="ignore").strip()[:300])


async def _start(st: _State) -> _Worker:
    if not available():
        raise Fatal("chưa cài giọng VieNeu trên máy (lệnh setup_vieneu)")
    heavy = proc.heavy_lock()
    await heavy.acquire()                    # chờ tách giọng gốc (~1,3 GB) xong đã
    try:
        free = _free_mb()
        if free < NEED_MB:
            raise RamError(f"RAM trống {free}MB < {NEED_MB}MB")
        p = await asyncio.create_subprocess_exec(
            BIN, "worker", "--cpu", "--idle-timeout", "0", "--home", HOME,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            start_new_session=True, limit=1 << 20, cwd=HOME, env={**os.environ, "VIENEU_HOME": HOME})
    except BaseException:
        heavy.release()
        raise
    w = _Worker(p, proc._register(p.pid, p.kill))        # đăng ký theo job: bấm Huỷ là tiến trình dừng
    w.tasks = [asyncio.create_task(_watch(w)), asyncio.create_task(_stderr(w))]
    st.w, st.heavy = w, heavy
    return w


async def _stop(st: _State, grace: float = 0.0) -> None:
    """Dừng tiến trình đọc và trả khoá RAM. grace > 0: đóng stdin cho nó tự thoát trước."""
    w, heavy = st.w, st.heavy
    st.w = st.heavy = None
    try:
        if w is not None:
            st.peak_mb = max(st.peak_mb, w.peak_mb)
            with contextlib.suppress(Exception):
                if w.p.stdin is not None:
                    w.p.stdin.close()
            if grace and w.p.returncode is None:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(asyncio.shield(w.p.wait()), grace)
            kill = proc._unregister(w.rid)
            if w.p.returncode is None:
                (kill or w.p.kill)()
                with contextlib.suppress(Exception):
                    await asyncio.shield(w.p.wait())
            for t in w.tasks:
                t.cancel()
            await asyncio.gather(*w.tasks, return_exceptions=True)
    finally:
        if heavy is not None and heavy.locked():
            heavy.release()


@contextlib.asynccontextmanager
async def session() -> AsyncIterator[None]:
    """Giữ tiến trình đọc sống suốt một lô đoạn (nạp model một lần). Ra khỏi khối ngoài cùng là dừng, trả RAM."""
    st = _state()
    st.users += 1
    try:
        yield
    finally:
        st.users -= 1
        if st.users == 0:
            st.off_why = ""
            await _stop(st, grace=1.5)


async def _request(st: _State, text: str, voice: str, out_dir: str, index: int) -> None:
    w = st.w or await _start(st)
    st.n += 1
    rid = f"r{st.n}"
    req = {"id": rid, "directory": out_dir, "voice": voice, "stream": True, "outputOffset": index,
           "options": {"threads": threads()}, "scenes": [{"narration": text}]}
    assert w.p.stdin is not None and w.p.stdout is not None
    with contextlib.suppress(BrokenPipeError, ConnectionResetError):    # tiến trình đã chết: vòng đọc bên dưới nói lý do
        w.p.stdin.write((json.dumps(req, ensure_ascii=False) + "\n").encode())
        await w.p.stdin.drain()
    deadline = time.monotonic() + 180 + 2.0 * len(text)        # lượt đầu gồm cả nạp model từ ổ đĩa
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            raise RuntimeError(f"đọc quá {180 + 2 * len(text)} giây chưa xong")
        try:
            line = await asyncio.wait_for(w.p.stdout.readline(), left)
        except asyncio.TimeoutError:
            raise RuntimeError(f"đọc quá {180 + 2 * len(text)} giây chưa xong") from None
        if not line:
            await asyncio.sleep(0.05)                           # cho _watch kịp ghi lý do
            if w.killed_why:                                    # vượt trần RAM: đọc lại cũng vượt
                raise RamError("tiến trình đọc bị dừng: " + w.killed_why)
            raise RuntimeError("tiến trình đọc dừng giữa chừng: " + (w.err[-1] if w.err else f"mã {w.p.returncode}"))
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict) or ev.get("id") != rid:
            continue
        kind = ev.get("event")
        if kind == "error":
            msg = str(ev.get("message") or "lỗi không rõ")[:300]
            raise (Fatal if msg.startswith(("Unknown preset voice", "Invalid narration")) else RuntimeError)(msg)
        if kind == "complete":
            return


def split_text(text: str, limit: int | None = None) -> list[str]:
    """Cắt đoạn dài quá `limit` ký tự theo câu (rồi theo dấu phẩy, rồi theo chữ). Đoạn bình thường: nguyên một mẩu."""
    limit = limit or MAX_CHARS
    text = " ".join(text.replace("<|", " ").replace("|>", " ").split())
    if len(text) <= limit:
        return [text] if text else []
    out: list[str] = []
    cur = ""
    for word in text.split(" "):
        if cur and len(cur) + 1 + len(word) > limit:
            cut = max(cur.rfind(". "), cur.rfind("! "), cur.rfind("? "))
            if cut < limit // 3:
                cut = cur.rfind(", ")
            if cut >= limit // 3:
                out.append(cur[:cut + 1].strip())
                cur = cur[cut + 1:].strip()
            else:
                out.append(cur)
                cur = ""
        cur = f"{cur} {word}".strip()
    if cur:
        out.append(cur)
    return [p[:limit] for p in out if p]


def _join_wavs(paths: list[str], dst: str) -> float:
    frames: list[bytes] = []
    params = None
    for i, p in enumerate(paths):
        with wave.open(p, "rb") as r:
            params = params or r.getparams()
            if i:
                frames.append(b"\0" * (int(GAP_S * r.getframerate()) * r.getsampwidth() * r.getnchannels()))
            frames.append(r.readframes(r.getnframes()))
    assert params is not None
    with wave.open(dst, "wb") as wr:
        wr.setparams(params)
        for f in frames:
            wr.writeframes(f)
    with wave.open(dst, "rb") as r:
        return r.getnframes() / float(r.getframerate() or SR)


async def _speak_once(st: _State, text: str, voice: str, out_path: str) -> float:
    pieces = split_text(text)
    if not pieces:
        raise Fatal("không có chữ để đọc")
    tmp = tempfile.mkdtemp(prefix="vn_", dir=os.path.dirname(os.path.abspath(out_path)))
    try:
        for i, piece in enumerate(pieces):
            await _request(st, piece, voice, tmp, i)
        wav = os.path.join(tmp, "all.wav")
        secs = await asyncio.to_thread(_join_wavs, [os.path.join(tmp, f"scene-{i}.wav") for i in range(len(pieces))], wav)
        if secs < 0.1:
            raise RuntimeError("file giọng rỗng")
        if out_path.lower().endswith(".wav"):
            shutil.move(wav, out_path)
        else:                                 # caller đặt đuôi .mp3 (cache giọng): nén chất lượng cao, giữ 48 kHz
            await ff._run_ffmpeg("-y", "-i", wav, "-vn", "-c:a", "libmp3lame", "-q:a", "2", out_path)
        return secs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def speak(text: str, voice: str, out_path: str) -> float:
    """Đọc `text` bằng giọng dựng sẵn `voice` (tên có dấu, vd «Mỹ Duyên») vào out_path (.wav giữ nguyên, đuôi khác thì
    nén mp3). Trả số giây giọng. Lỗi tạm thì bật lại tiến trình đọc và thử thêm một lần; vẫn lỗi thì ném ra để caller
    đọc bằng giọng dự phòng."""
    async with session():
        st = _state()
        async with st.req:
            if st.off_why:
                st.failed += 1
                raise RamError(st.off_why + " (đã tắt cho các đoạn còn lại của lô)")
            for attempt in (1, 2):
                try:
                    secs = await _speak_once(st, text, voice, out_path)
                    st.ok += 1
                    return secs
                except BaseException as e:    # kể cả huỷ job: giao thức đang dở, tiến trình không dùng lại được
                    await _stop(st)
                    if attempt == 2 or not isinstance(e, Exception) or isinstance(e, (Fatal, FileNotFoundError)):
                        st.failed += isinstance(e, Exception)
                        if isinstance(e, RamError):
                            st.off_why = str(e)
                        raise
                    logging.warning("VieNeu trên máy lỗi (%s), thử lại một lần", str(e)[:160])
    raise AssertionError("không tới được")


def counts() -> tuple[int, int]:
    """(số đoạn đã đọc được, số đoạn lỗi hẳn) từ lúc bot chạy — caller lấy hiệu trước / sau một lô để ghi chú."""
    st = _state()
    return st.ok, st.failed


async def selftest(text: str = TEST_LINE, voice: str = "Mỹ Duyên") -> dict:
    """Đọc thử một câu: {'secs' giây giọng, 'took' giây máy, 'peak_mb' RAM đỉnh}. Ném lỗi nếu không đọc được."""
    st = _state()
    st.peak_mb = 0
    tmp = tempfile.mkdtemp(prefix="vieneu_test_")
    t0 = time.monotonic()
    try:
        secs = await speak(text, voice, os.path.join(tmp, "t.wav"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"secs": round(secs, 1), "took": round(time.monotonic() - t0, 1), "peak_mb": st.peak_mb}


# ---------------- cài / gỡ ----------------

def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, sha: str, dst: str, tries: int = 4, size: int = 0) -> None:
    """Tải có kiểm SHA-256, nối tiếp phần đã tải (.part) khi mạng rớt giữa chừng — file model chính 415 MB.
    size: số byte đúng (0 = không biết). Kết nối đóng sớm (thân thiếu, IncompleteRead) thì GIỮ phần đã tải để lượt sau tải
    tiếp; chỉ xoá khi đã đủ / thừa byte mà sai checksum (góp ý Codex PR #58: trước đây xoá và tải lại từ đầu)."""
    part = dst + ".part"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    last: Exception | None = None
    for k in range(tries):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        req = urllib.request.Request(url, headers={"User-Agent": "rm-video-bot", **({"Range": f"bytes={have}-"} if have else {})})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                resume = have > 0 and r.status == 206
                with open(part, "ab" if resume else "wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
        except urllib.error.HTTPError as e:
            if e.code == 416 and have:                   # .part đã đủ (hoặc hỏng): kiểm checksum bên dưới
                pass
            else:
                last = e
                time.sleep(2 + 3 * k)
                continue
        except (OSError, EOFError, http.client.HTTPException) as e:     # IncompleteRead không phải OSError
            last = e
            time.sleep(2 + 3 * k)
            continue
        if size and os.path.exists(part) and os.path.getsize(part) < size:
            last = RuntimeError(f"kết nối đóng sớm ({os.path.getsize(part) >> 20}/{size >> 20} MB)")
            time.sleep(2 + 3 * k)
            continue
        got = _sha256(part)
        if got == sha:
            os.replace(part, dst)
            return
        os.remove(part)
        last = RuntimeError(f"{os.path.basename(dst)} sai checksum ({got[:12]}…), đã xoá")
    raise RuntimeError(f"không tải được {os.path.basename(dst)}: {last}")


def _local_bin_xz() -> str | None:
    """Bản nén nằm sẵn cạnh mã (bản git đầy đủ / máy phát triển): khỏi tải."""
    p = os.path.join(BASE, "vendor", BIN_NAME)
    return p if os.path.exists(p) else None


def _install_bin() -> None:
    xz = _local_bin_xz()
    tmp = None
    if xz is None:
        tmp = xz = os.path.join(HOME, BIN_NAME)
        _download(BIN_URL, BIN_XZ_SHA256, xz)
    try:
        if _sha256(xz) != BIN_XZ_SHA256:
            raise RuntimeError(f"{BIN_NAME} sai checksum")
        with lzma.open(xz, "rb") as src, open(BIN + ".part", "wb") as out:
            shutil.copyfileobj(src, out, 1 << 20)
        if _sha256(BIN + ".part") != BIN_SHA256:
            os.remove(BIN + ".part")
            raise RuntimeError("file chạy vieneu sai checksum sau khi giải nén")
        os.chmod(BIN + ".part", 0o755)
        os.replace(BIN + ".part", BIN)
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


def _install_ort() -> None:
    tgz = os.path.join(HOME, "ort.tgz")
    dst = os.path.join(HOME, "runtime", ORT_LIB)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    _download(ORT_URL, ORT_TGZ_SHA256, tgz)
    try:
        with tarfile.open(tgz, "r:gz") as tf:
            src = tf.extractfile(f"onnxruntime-linux-x64-{ORT_VERSION}/lib/{ORT_LIB}")
            if src is None:
                raise RuntimeError("gói ONNX Runtime thiếu thư viện")
            with open(dst + ".part", "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
        os.chmod(dst + ".part", 0o755)
        os.replace(dst + ".part", dst)
    finally:
        os.remove(tgz)


async def install(log: Callable[[str], Any] = logging.info) -> bool:
    why = unsupported()
    if why:
        log(f"❌ Máy này không chạy được giọng VieNeu: {why}.")
        return False
    todo = missing()
    need = (sum(REQUIRED[r] for r in todo) >> 20) + 30
    os.makedirs(HOME, exist_ok=True)
    free = shutil.disk_usage(HOME).free >> 20
    if todo and free < need + 150:
        log(f"❌ Ổ đĩa còn {free}MB, cần ≥ {need + 150}MB trống (còn phải tải ~{need}MB). Gõ clean, hoặc gỡ gói không "
            "dùng: remove_offline, remove_potoken, remove_youtube.")
        return False
    try:
        left = [f for f in FILES if f[2] in todo]
        for i, (url, sha, rel, size) in enumerate(left, 1):
            log(f"{i}/{len(left) + 2} Tải {os.path.basename(rel)} ({max(1, size >> 20)} MB)…")
            await asyncio.to_thread(_download, url, sha, os.path.join(HOME, rel), 4, size)
        if f"runtime/{ORT_LIB}" in todo:
            log(f"{len(left) + 1}/{len(left) + 2} Tải ONNX Runtime {ORT_VERSION} (11 MB)…")
            await asyncio.to_thread(_install_ort)
        if "vieneu" in todo:
            log(f"{len(left) + 2}/{len(left) + 2} Tải file chạy vieneu {BIN_VERSION} (3 MB)…")
            await asyncio.to_thread(_install_bin)
    except Exception as e:
        log(f"❌ {e}. Gõ lại setup_vieneu để tải tiếp (file đã tải xong được giữ).")
        return False
    if missing():
        log(f"❌ Cài chưa đủ, còn thiếu: {', '.join(missing())[:300]}")
        return False
    log("Đã tải đủ, đọc thử một câu…")
    try:
        r = await selftest()
    except Exception as e:
        log(f"❌ Đã cài nhưng đọc thử lỗi: {str(e)[:300]}. Bot vẫn đọc bằng edge như cũ; gõ vieneu_test để thử lại.")
        return False
    log(f"✅ Giọng VieNeu chạy được trên máy: {r['secs']} giây giọng đọc trong {r['took']} giây, RAM đỉnh {r['peak_mb']}MB "
        f"({threads()} luồng). Từ giờ Kaggle kẹt / lỗi thì remake đọc giọng VieNeu ngay trên máy thay vì giọng edge "
        "(tắt: VIENEU_LOCAL=0 trong Cài đặt).")
    return True


def remove(log: Callable[[str], Any] = logging.info) -> None:
    had = os.path.isdir(HOME)
    shutil.rmtree(HOME, ignore_errors=True)
    log(f"Đã gỡ giọng VieNeu trên máy (~{TOTAL_MB}MB)." if had else "Chưa cài giọng VieNeu trên máy.")
