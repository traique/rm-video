"""Tiến trình con (ffmpeg / ffprobe / python con tách giọng...) có giới hạn, huỷ được THEO TỪNG JOB.

Trước đây mỗi module tự gọi subprocess theo một kiểu (4 bản "spawn + RUNNING + kill"), phần lớn lời gọi đồng bộ
trong luồng phụ KHÔNG đăng ký nên bấm Huỷ không dừng được; `core_video.kill_running()` lại giết MỌI tiến trình kể
cả ffprobe của request web đang chạy cùng lúc (C9), và chỉ giết con chứ không giết cháu (python con -> ffmpeg).

Ở đây:
- mọi tiến trình chạy trong phiên riêng (start_new_session) và bị giết CẢ NHÓM (killpg) khi huỷ / quá giờ;
- mỗi tiến trình ghi tên "chủ" = job đang chạy (contextvar, tự truyền vào task con và asyncio.to_thread);
  kill_owner(job_id) chỉ giết tiến trình của job đó, kèm cờ huỷ (threading.Event) cho vòng lặp đồng bộ như yt-dlp;
- `run` (async) đọc stderr có trần mặc định (ffmpeg in hàng MB log không làm phình RAM), lỗi là ProcError có mã thoát;
- `run_sync` dùng trong luồng phụ, cùng cách gọi với subprocess.run (CompletedProcess, check, input, text).

Không dùng `run_sync`/`popen` trong TIẾN TRÌNH CON tự gọi ffmpeg (vocal_sep / offline chạy như python con): phiên
riêng sẽ đưa ffmpeg cháu ra khỏi nhóm của con, killpg của cha không với tới nữa.
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import itertools
import os
import signal
import subprocess
import threading
import time
import weakref
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

STDERR_KEEP = 16_000                   # giữ ~16KB cuối stderr để báo lỗi
DEFAULT_TIMEOUT = 4 * 3600.0           # trần an toàn: dài hơn mọi ngân sách job (tối đa 3 giờ + chờ Kaggle)
STALL_POLL = 5.0                       # 1.11.1: hỏi CPU tiến trình mỗi 5 giây khi có canh «đứng yên» (stall)
STALL_CPU = 0.01                       # dưới 1% một lõi suốt `stall` giây = đứng yên (ffmpeg kẹt chéo vẫn nhích lẻ tẻ 1 tick)
try:
    _CLK = os.sysconf("SC_CLK_TCK") or 100
except (ValueError, OSError, AttributeError):
    _CLK = 100

_OWNER: contextvars.ContextVar[Any] = contextvars.ContextVar("proc_owner", default=None)
# 1.11.1: trần thời gian MỖI lệnh của việc đang chạy (vd truyện bé trên Kaggle: 20 phút thay vì 4 giờ), tự truyền vào task
# con và asyncio.to_thread như _OWNER. None = DEFAULT_TIMEOUT / timeout của từng lời gọi.
CAP: contextvars.ContextVar[float | None] = contextvars.ContextVar("proc_cap", default=None)
_LOCK = threading.Lock()
_IDS = itertools.count(1)
_LIVE: dict[int, tuple[Any, Callable[[], None]]] = {}      # mã đăng ký -> (chủ, hàm giết cả nhóm)
_CANCEL: dict[Any, threading.Event] = {}                    # chủ -> cờ huỷ


class ProcError(RuntimeError):
    """Tiến trình thoát mã khác 0. `stderr`: đuôi stderr (đã cắt theo trần)."""

    def __init__(self, cmd: Sequence[str], code: int | None, stderr: str):
        # bị giết bằng tín hiệu (mã âm / 128+n): ffmpeg không kịp in lỗi, đuôi stderr chỉ còn dòng tiến độ -> nói rõ
        # (bản 48: "ffmpeg lỗi: frame= 2062 fps=6.6 ..." không biết vì sao; thật ra bị giết vì hết RAM)
        sig = -code if code is not None and code < 0 else (code - 128 if code is not None and 128 < code < 160 else 0)
        why = (f"bị hệ thống dừng (tín hiệu {sig}{', thường do máy hết RAM' if sig == 9 else ''}): "
               if sig else f"lỗi (mã {code}): ")
        super().__init__(f"{os.path.basename(str(cmd[0]))} {why}" + stderr[-400:])
        self.cmd, self.code, self.stderr = list(cmd), code, stderr


class StallError(TimeoutError):
    """Tiến trình đứng yên (không dùng chút CPU nào) quá `stall` giây: treo chứ không phải đang chạy chậm -> đã giết."""


def cpu_ticks(pid: int) -> int | None:
    """Tổng thời gian CPU (tick, mọi luồng + con đã thu) của tiến trình từ /proc; None khi không đọc được (không phải
    Linux, tiến trình đã mất)."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            data = f.read()
    except OSError:
        return None
    rest = data[data.rfind(b")") + 2:].split()          # tên tiến trình có thể chứa dấu cách: cắt sau dấu «)» cuối
    try:
        return sum(int(x) for x in rest[11:15])           # trường 14-17: utime, stime, cutime, cstime
    except (ValueError, IndexError):
        return None


@contextlib.contextmanager
def cap(seconds: float | None) -> Iterator[None]:
    """Trong khối này mỗi lệnh `run` chạy tối đa `seconds` giây (lấy giá trị nhỏ hơn timeout của lời gọi)."""
    token = CAP.set(seconds)
    try:
        yield
    finally:
        CAP.reset(token)


@dataclass(frozen=True)
class ProcResult:
    stdout: bytes
    stderr: str
    seconds: float
    code: int = 0


# ---------------- chủ sở hữu (job) và huỷ ----------------

@contextlib.contextmanager
def owned_by(owner: Any) -> Iterator[threading.Event]:
    """Mọi tiến trình tạo ra trong khối này (kể cả trong task con / luồng to_thread) thuộc về `owner`."""
    ev = threading.Event()
    with _LOCK:
        _CANCEL[owner] = ev
    token = _OWNER.set(owner)
    try:
        yield ev
    finally:
        _OWNER.reset(token)
        with _LOCK:
            if _CANCEL.get(owner) is ev:
                del _CANCEL[owner]


def current_owner() -> Any:
    return _OWNER.get()


def cancelled() -> bool:
    """Job hiện tại đã bị huỷ chưa (cho vòng lặp đồng bộ dài, vd hook tiến độ của yt-dlp)."""
    with _LOCK:
        ev = _CANCEL.get(_OWNER.get())
    return bool(ev and ev.is_set())


def kill_owner(owner: Any) -> int:
    """Huỷ job: bật cờ huỷ và giết cả nhóm mọi tiến trình của job đó. Trả số tiến trình đã giết."""
    with _LOCK:
        ev = _CANCEL.get(owner)
        victims = [kill for o, kill in _LIVE.values() if o == owner]
    if ev:
        ev.set()
    for kill in victims:
        kill()
    return len(victims)


def kill_all() -> int:
    """Tắt bot: giết mọi tiến trình đang theo dõi."""
    with _LOCK:
        victims = [kill for _, kill in _LIVE.values()]
        events = list(_CANCEL.values())
    for ev in events:
        ev.set()
    for kill in victims:
        kill()
    return len(victims)


def running(owner: Any = None) -> int:
    """Số tiến trình đang chạy (của `owner`, hoặc tất cả khi None)."""
    with _LOCK:
        return sum(1 for o, _ in _LIVE.values() if owner is None or o == owner)


def _register(pid: int, fallback: Callable[[], None]) -> int:
    def kill() -> None:
        try:
            os.killpg(pid, signal.SIGKILL)        # start_new_session: pgid == pid -> giết cả cháu
        except ProcessLookupError:
            pass
        except OSError:
            with contextlib.suppress(Exception):
                fallback()
    rid = next(_IDS)
    with _LOCK:
        _LIVE[rid] = (_OWNER.get(), kill)
    return rid


def _unregister(rid: int) -> Callable[[], None] | None:
    with _LOCK:
        item = _LIVE.pop(rid, None)
    return item[1] if item else None


# ---------------- việc ngốn RAM chạy lần lượt ----------------

_HEAVY: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = weakref.WeakKeyDictionary()


def heavy_lock() -> asyncio.Lock:
    """Khoá chung cho việc ngốn hơn 1 GB RAM trên Botkeep (máy 2 GB): tách giọng gốc (~1,3 GB) và giọng VieNeu đọc trên
    máy (~1,4 GB) chạy lần lượt, không chồng lên nhau. Mỗi vòng sự kiện một khoá (test chạy nhiều vòng)."""
    loop = asyncio.get_running_loop()
    lock = _HEAVY.get(loop)
    if lock is None:
        lock = _HEAVY[loop] = asyncio.Lock()
    return lock


# ---------------- bất đồng bộ ----------------

async def _drain(stream: asyncio.StreamReader | None, keep: int | None) -> bytes:
    """Đọc hết một luồng; keep=None giữ tất cả, không thì chỉ giữ `keep` byte cuối."""
    if stream is None:
        return b""
    buf = bytearray()
    while chunk := await stream.read(1 << 16):
        buf += chunk
        if keep is not None and len(buf) > 2 * keep:
            del buf[: len(buf) - keep]
    return bytes(buf if keep is None else buf[-keep:])


async def run(cmd: Sequence[str], *, timeout: float = DEFAULT_TIMEOUT, stdout: bool = False,
              stderr_keep: int | None = STDERR_KEEP, check: bool = True, stall: float | None = None) -> ProcResult:
    """Chạy `cmd` (không qua shell). stdout=True: trả stdout nhị phân, không thì bỏ. stderr_keep=None: giữ toàn bộ
    stderr (cần khi phân tích log của ffmpeg, vd ebur128 / silencedetect). Quá giờ: TimeoutError, cả nhóm bị giết.
    stall (1.11.1): tiến trình dùng dưới STALL_CPU (1%) một lõi suốt `stall` giây -> StallError, cả nhóm bị giết (ffmpeg
    treo từng giữ job tới 4 giờ). Trần CAP của việc đang chạy (nếu có) thắng `timeout` dài hơn."""
    t0 = time.monotonic()
    c = CAP.get()
    limit = min(timeout, c) if c else timeout
    p = await asyncio.create_subprocess_exec(
        *cmd, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE if stdout else asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE, start_new_session=True)
    rid = _register(p.pid, p.kill)

    async def _collect() -> tuple:
        out_t = asyncio.ensure_future(_drain(p.stdout, None)) if stdout else None
        try:
            err_b = await _drain(p.stderr, stderr_keep)
            out_b = await out_t if out_t else b""
        finally:
            if out_t and not out_t.done():
                out_t.cancel()
        return out_b, err_b, await p.wait()
    task = asyncio.ensure_future(_collect())
    name = os.path.basename(str(cmd[0]))
    try:
        try:
            # vòng chờ có hạn (không dùng asyncio.timeout của 3.11: mã này cũng chạy trong notebook Kaggle); có `stall`
            # thì cứ STALL_POLL giây xem CPU tiến trình có tăng không
            deadline = t0 + limit
            last = cpu_ticks(p.pid) if stall else None
            quiet = time.monotonic()
            busy = max(1, int((stall or 0) * _CLK * STALL_CPU))      # tick cần dùng trong một cửa sổ để tính là «đang chạy»
            while True:
                left = deadline - time.monotonic()
                done, _ = await asyncio.wait({task}, timeout=max(0.0, min(left, STALL_POLL) if last is not None else left))
                if done:
                    out, err, code = task.result()
                    break
                now = time.monotonic()
                if now >= deadline:
                    raise TimeoutError(f"{name} quá {limit:.0f}s")
                if stall and last is not None:
                    cur = cpu_ticks(p.pid)
                    if cur is not None and cur - last >= busy:
                        last, quiet = cur, now
                    elif cur is not None and now - quiet >= stall:
                        raise StallError(f"{name} đứng yên {stall:.0f}s (gần như không dùng CPU, bị treo): đã dừng")
        finally:
            if not task.done():
                task.cancel()
    except BaseException:
        kill = _unregister(rid)
        if kill and p.returncode is None:
            kill()
        with contextlib.suppress(Exception):
            await asyncio.shield(p.wait())
        raise
    _unregister(rid)
    text = err.decode("utf-8", errors="replace")
    if check and code != 0:
        raise ProcError(cmd, code, text)
    return ProcResult(out, text, time.monotonic() - t0, code)


@contextlib.asynccontextmanager
async def spawn(cmd: Sequence[str], **kw: Any) -> Any:
    """Tiến trình async tự quản lý vào/ra (vd python con tách giọng): đăng ký theo job, ra khỏi khối mà còn chạy
    (lỗi / huỷ / quá giờ) thì giết cả nhóm."""
    kw.setdefault("stdin", asyncio.subprocess.DEVNULL)
    p = await asyncio.create_subprocess_exec(*cmd, start_new_session=True, **kw)
    rid = _register(p.pid, p.kill)
    try:
        yield p
    finally:
        kill = _unregister(rid)
        if kill and p.returncode is None:
            kill()
            with contextlib.suppress(Exception):
                await asyncio.shield(p.wait())


# ---------------- đồng bộ (trong luồng phụ) ----------------

def run_sync(args: Sequence[str], *, input: bytes | None = None, timeout: float | None = None, check: bool = False,
             text: bool = False, capture_output: bool = True) -> subprocess.CompletedProcess:
    """Như subprocess.run(capture_output=True) nhưng: phiên riêng + giết cả nhóm, đăng ký theo job (bấm Huỷ là dừng),
    luôn có trần thời gian. Quá giờ: subprocess.TimeoutExpired; check=True + mã khác 0: CalledProcessError."""
    del capture_output                                   # luôn bắt stdout/stderr (tham số giữ cho giống subprocess.run)
    p = subprocess.Popen(list(args), stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, text=text)
    rid = _register(p.pid, p.kill)
    try:
        try:
            out, err = p.communicate(input, timeout=timeout or DEFAULT_TIMEOUT)
        except subprocess.TimeoutExpired:
            kill = _unregister(rid)
            if kill:
                kill()
            out, err = p.communicate()
            raise subprocess.TimeoutExpired(p.args, timeout or DEFAULT_TIMEOUT, out, err) from None
    except BaseException:
        kill = _unregister(rid)
        if kill and p.poll() is None:
            kill()
            p.wait()
        raise
    _unregister(rid)
    if check and p.returncode:
        raise subprocess.CalledProcessError(p.returncode, p.args, out, err)
    return subprocess.CompletedProcess(p.args, p.returncode, out, err)


@contextlib.contextmanager
def popen(args: Sequence[str], **kw: Any) -> Iterator[subprocess.Popen]:
    """subprocess.Popen đăng ký theo job (đọc luồng ra từng phần); ra khỏi khối mà còn chạy thì giết cả nhóm."""
    p = subprocess.Popen(list(args), start_new_session=True, **kw)
    rid = _register(p.pid, p.kill)
    try:
        yield p
    finally:
        kill = _unregister(rid)
        if kill and p.poll() is None:
            kill()
            p.wait()
