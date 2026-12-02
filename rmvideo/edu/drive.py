"""📚 Lấy PDF sách từ link Google Drive (1.14.1): web / Telegram dán link «Bất kỳ ai có đường liên kết», Botkeep tự tải về.

Vì sao: nginx đứng trước bot trên Botkeep chặn request lớn (413 Request Entity Too Large) nên sách scan 50-100MB không tải
lên thẳng được; link Drive thì điện thoại khỏi phải tải lên lại. Chỉ nhận link Google Drive (tên miền cố định, không phải tải
URL bất kỳ -> không mở đường SSRF), tải thẳng file bằng drive.usercontent.google.com, đọc theo khúc, có trần dung lượng."""
from __future__ import annotations

import os
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import unquote, urlsplit

HOSTS = ("drive.google.com", "docs.google.com", "drive.usercontent.google.com")
FINAL_HOSTS = ("google.com", "googleusercontent.com")
DOWNLOAD = "https://drive.usercontent.google.com/download?id={id}&export=download&confirm=t"
_ID = re.compile(r"[\w-]{20,}")
Progress = Callable[[int, int], None]


class DriveError(ValueError):
    """Thông điệp đọc được cho người dùng."""


def file_id(url: str) -> str:
    """Mã file trong link Drive (…/file/d/<id>/view, …/open?id=<id>, …/uc?id=<id>). Link khác: DriveError."""
    url = (url or "").strip()
    parts = urlsplit(url if "://" in url else "https://" + url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or host not in HOSTS:
        raise DriveError("Chỉ nhận link Google Drive (drive.google.com/file/d/…)")
    m = re.search(r"/(?:file/)?d/([\w-]{20,})", parts.path) or re.search(r"(?:^|&)id=([\w-]{20,})", parts.query)
    if not m or not _ID.fullmatch(m.group(1)):
        raise DriveError("Link Google Drive không có mã file (mở file trên Drive → Chia sẻ → Sao chép đường liên kết)")
    return m.group(1)


def _filename(cd: str) -> str:
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd or "", re.I)
    if m:
        return unquote(m.group(1)).strip().strip('"')
    m = re.search(r'filename="?([^";]+)"?', cd or "", re.I)
    return m.group(1).strip() if m else ""


async def download(fid: str, dst: str, limit: int, progress: Progress | None = None, session: Any = None) -> str:
    """Tải file Drive `fid` về `dst` (tối đa `limit` byte, phải là PDF). Trả tên file gốc (có thể rỗng)."""
    import aiohttp
    own = session is None
    if own:
        session = aiohttp.ClientSession(trust_env=True, timeout=aiohttp.ClientTimeout(total=20 * 60, sock_read=90))
    try:
        async with session.get(DOWNLOAD.format(id=fid), allow_redirects=True) as r:
            host = (r.url.host or "").lower()
            if not any(host == h or host.endswith("." + h) for h in FINAL_HOSTS):
                raise DriveError("Google Drive chuyển hướng tới nơi lạ, đã dừng")
            if r.status == 404:
                raise DriveError("Không thấy file trên Google Drive (link sai hoặc file đã xoá)")
            if r.status in (401, 403):
                raise DriveError("File Drive chưa chia sẻ công khai: Chia sẻ → Quyền truy cập chung → «Bất kỳ ai có đường liên kết»")
            if r.status != 200:
                raise DriveError(f"Google Drive trả lỗi {r.status}")
            total = int(r.headers.get("Content-Length") or 0)
            if total > limit:
                raise DriveError(f"File {total >> 20}MB, quá trần {limit >> 20}MB")
            name = _filename(r.headers.get("Content-Disposition", ""))
            got = 0
            first = True
            with open(dst, "wb") as f:
                async for chunk in r.content.iter_chunked(1 << 20):
                    if first:
                        first = False
                        if not chunk.startswith(b"%PDF"):
                            if b"<html" in chunk[:2000].lower() or "text/html" in r.headers.get("Content-Type", ""):
                                raise DriveError("Drive không cho tải file: kiểm tra đã chia sẻ «Bất kỳ ai có đường liên kết» "
                                                 "và file là PDF (không phải thư mục / Google Docs)")
                            raise DriveError("File trên Drive không phải PDF")
                    got += len(chunk)
                    if got > limit:
                        raise DriveError(f"File quá trần {limit >> 20}MB")
                    f.write(chunk)
                    if progress:
                        progress(got, total)
            if got == 0:
                raise DriveError("Google Drive trả file rỗng")
            return name
    except BaseException:
        if os.path.exists(dst):
            os.remove(dst)
        raise
    finally:
        if own:
            await session.close()
