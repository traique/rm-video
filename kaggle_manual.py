"""🖐 Kaggle bán tự động (1.21.0): lúc hàng chờ CHẠY NỀN của Kaggle kẹt (05-07/12/2026: «Save & Run All» bấm tay, gửi
bằng API hay công cụ chính thức đều đứng ở Queued rồi bị huỷ, trên hai tài khoản, CPU lẫn GPU) mà phiên chạy trong TRÌNH
SOẠN THẢO (Edit -> Run All) vẫn được cấp máy ngay.

Bot không tự mở được phiên trong trình soạn thảo (API công khai không có), nên:
1. bot «Quick Save» notebook lên Kaggle (kaggle_api.push quick=True: chỉ lưu, không chạy, ~20 giây) và gửi link qua
   Zoom / Telegram;
2. người dùng mở link, bấm Run All, giữ tab mở tới khi chạy xong;
3. phiên trong trình soạn thảo không để lại phiên bản cho API đọc, nên notebook tự gửi kết quả về bot qua PUBLIC_URL
   (PUT /kout/<mã>/<tên>, kaggle_job.upload_results) vào một «hộp» riêng của lô: mã ngẫu nhiên 32 byte, chỉ nhận đúng
   các tên file của lô, hết hạn sau TTL;
4. bot thấy result_<k>.json trong hộp là việc k đủ bộ: collect() trả kết quả giống kaggle_worker._fetch.

Hộp ghi trên đĩa (DIR/links.json + một thư mục mỗi hộp) nên bot khởi động lại vẫn nhận tiếp."""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
from typing import Any

import config
import kaggle_api
from kaggle_api import KaggleError

BASE = os.path.dirname(os.path.abspath(__file__))
DIR = os.environ.get("KAGGLE_MANUAL_DIR") or os.path.join(BASE, "kaggle_manual")
TTL = 3 * 86400                  # hộp nhận kết quả sống chừng này giây (người dùng có thể bấm Run All muộn)
MAX_FILE = 1 << 30               # mỗi file gửi về tối đa 1GB
_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
_LOCK = threading.Lock()


def why_not() -> str:
    """Lý do chưa dùng được chế độ bán tự động ("" = dùng được)."""
    if not (config.PUBLIC_URL or "").strip():
        return ("thiếu PUBLIC_URL (Cài đặt → Tài khoản & API → «Link web của bot»): notebook chạy tay cần địa chỉ này để "
                "gửi video về bot")
    return ""


def _reg_path() -> str:
    return os.path.join(DIR, "links.json")


def _load() -> dict:
    try:
        with open(_reg_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    os.makedirs(DIR, exist_ok=True)
    tmp = f"{_reg_path()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, _reg_path())


def box_names(n: int, fetch_files: list) -> list[str]:
    """Tên file của lô n việc (kaggle_job.main gắn đuôi _k cho từng việc của lô)."""
    out = []
    for k in range(n):
        out += [f"output_{k}.mp4", f"result_{k}.json"] + [f"{b}_{k}{e}" for b, e in map(os.path.splitext, fetch_files)]
    return out


def open_box(names: list[str], ttl: float = TTL) -> tuple[str, str]:
    """Mở hộp nhận kết quả: (mã, link gốc cho notebook gửi về — PUT <link>/<tên>)."""
    base = (config.PUBLIC_URL or "").strip().rstrip("/")
    if not base:
        raise KaggleError(why_not())
    tok = secrets.token_urlsafe(32)
    with _LOCK:
        d = _prune(_load())
        os.makedirs(os.path.join(DIR, tok), exist_ok=True)
        d[tok] = {"names": list(names), "expires": time.time() + ttl}
        _save(d)
    return tok, f"{base}/kout/{tok}"


def _prune(d: dict) -> dict:
    now = time.time()
    for tok in [t for t, v in d.items() if float(v.get("expires") or 0) < now]:
        d.pop(tok, None)
        shutil.rmtree(os.path.join(DIR, tok), ignore_errors=True)
    return d


def close_box(token: str) -> None:
    """Bỏ hộp và các file trong đó (lô đã thu xong / bỏ)."""
    if not token or not _NAME.match(token[:80]) or "." in token:
        return
    with _LOCK:
        d = _load()
        if d.pop(token, None) is not None:
            _save(d)
    shutil.rmtree(os.path.join(DIR, token), ignore_errors=True)


def box_dir(token: str) -> str | None:
    hit = _load().get(token) if token and "/" not in token and "." not in token else None
    if not hit or float(hit.get("expires") or 0) < time.time():
        return None
    d = os.path.join(DIR, token)
    return d if os.path.isdir(d) else None


def target(token: str, name: str) -> str | None:
    """Đường dẫn file đích cho một lần gửi về (None: mã sai / hết hạn / tên không thuộc lô)."""
    if not _NAME.match(name or "") or name.startswith("."):
        return None
    hit = _load().get(token) if token and "/" not in token and "." not in token else None
    if not hit or float(hit.get("expires") or 0) < time.time() or name not in hit.get("names", []):
        return None
    d = os.path.join(DIR, token)
    return os.path.join(d, name) if os.path.isdir(d) else None


def ready(token: str, k: int) -> bool:
    """Việc k của lô đã gửi về đủ bộ (result_<k>.json gửi sau cùng)."""
    d = box_dir(token)
    return bool(d and os.path.isfile(os.path.join(d, f"result_{k}.json")))


def started(token: str) -> bool:
    """Notebook đã bắt đầu gửi gì đó về chưa (để nhắc người dùng một lần nếu chưa)."""
    d = box_dir(token)
    return bool(d and os.listdir(d))


NET_HINT = ("Bật Internet: bảng bên phải trình soạn thảo → Session options → Internet → On (điện thoại: menu ⋮ → Settings → "
            "Internet), đợi phiên khởi động lại rồi bấm Run All lần nữa.")


def notebook(script: str, hosts: tuple[str, ...] = ("pypi.org",)) -> str:
    """Notebook .ipynb một ô: ghi kịch bản job ra file rồi chạy bằng tiến trình Python riêng (trong trình soạn thảo Kaggle
    đã có vòng sự kiện của Jupyter, kaggle_job gọi asyncio.run sẽ lỗi; sys.exit cũng không làm hỏng phiên).

    1.21.1: phiên trong trình soạn thảo có thể KHÔNG có Internet dù notebook lưu enableInternet=True (07/12, lần chạy tay
    đầu tiên: pypi.org không tra được tên, cả 3 truyện hỏng sau ~16 phút, kết quả cũng không gửi về được). Ô kiểm tên miền
    `hosts` (nơi cài thư viện + bot) trước, thiếu thì dừng ngay và chỉ cách bật Internet."""
    cell = f'''# rm-video (bot tạo, chế độ bán tự động — đừng sửa tay). Bấm Run All, giữ tab mở tới khi in «đã gửi xong».
import socket, subprocess, sys
_bad = []
for _h in {list(hosts)!r}:
    try:
        socket.getaddrinfo(_h, 443)
    except OSError:
        _bad.append(_h)
if _bad:
    print("rm-video: phiên này KHÔNG có Internet (không tra được " + ", ".join(_bad) + "): chưa làm gì.")
    print({NET_HINT!r})
else:
    print("rm-video: Internet OK, bắt đầu làm", flush=True)
    open("/tmp/rm_job.py", "w", encoding="utf-8").write({script!r})
    p = subprocess.Popen([sys.executable, "-u", "/tmp/rm_job.py"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        print(line, end="", flush=True)
    print("rm-video: xong, mã thoát", p.wait())
'''
    nb = {"cells": [{"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": cell}],
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}},
          "nbformat": 4, "nbformat_minor": 4}
    text = json.dumps(nb, ensure_ascii=False)
    if len(text.encode()) >= 1_000_000:
        raise KaggleError(f"notebook làm tay quá lớn ({len(text) // 1024}KB, tối đa 1MB): bớt số truyện mỗi lô")
    return text


def edit_link(slug: str) -> str:
    return f"https://www.kaggle.com/code/{kaggle_api.user()}/{kaggle_api.real_slug(slug)}/edit"


def push(slug: str, script: str, hosts: tuple[str, ...] = ("pypi.org",)) -> str:
    """Quick Save notebook (không chạy) rồi trả link mở trình soạn thảo. Gọi trong kaggle_api.account(...) đúng tài khoản."""
    kaggle_api.push(slug, kaggle_api.title_for(slug), notebook(script, hosts), gpu=False, quick=True)
    return edit_link(slug)


def collect(token: str, k: int, tmp: str, fetch_files: list, want_token: str = "") -> dict:
    """Kết quả việc k từ hộp (giống kaggle_worker._fetch): {"ok", "video", "files", ...}. Chép ra `tmp` (hộp giữ bản gốc
    tới khi cả lô xong: job thu lỗi giữa chừng thì thu lại được)."""
    import kaggle_worker
    d = box_dir(token)
    if not d:
        raise KaggleError("hộp nhận kết quả của notebook làm tay đã hết hạn / đã bỏ")
    tag = f"_{k}"
    rj = os.path.join(d, f"result{tag}.json")
    if not os.path.isfile(rj):
        raise KaggleError("notebook làm tay chưa gửi kết quả về")
    with open(rj, encoding="utf-8") as f:
        res: dict[str, Any] = json.load(f)
    if not res.get("ok"):
        raise KaggleError("Việc trên Kaggle (làm tay) lỗi: " + str(res.get("error") or "?")[-600:])
    if want_token and res.get("token") and res["token"] != want_token:
        raise KaggleError("kết quả gửi về không phải của việc này")
    src = os.path.join(d, f"output{tag}.mp4")
    if not os.path.isfile(src):
        raise KaggleError("notebook làm tay không gửi video về")
    vid = os.path.join(tmp, f"output{tag}.mp4")
    shutil.copyfile(src, vid)
    if kaggle_worker._probe_video(vid) < 1:
        raise KaggleError("video notebook làm tay gửi về hỏng")
    res["video"], res["gpu"] = vid, False
    got: dict = {}
    for name in fetch_files:
        base, ext = os.path.splitext(name)
        p = os.path.join(d, f"{base}{tag}{ext}")
        if os.path.isfile(p):
            dst = os.path.join(tmp, f"kaggle_{base}{tag}{ext}")
            shutil.copyfile(p, dst)
            got[name] = dst
    if got:
        res["files"] = got
    logging.info("Kaggle làm tay: thu việc %s của hộp %s… (%s)", k, token[:6], ", ".join(got) or "chỉ video")
    return res
