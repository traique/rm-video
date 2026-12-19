"""Lệnh điều khiển bot qua chat (1.11.0): MỘT bộ lệnh dùng chung cho Telegram («/kids_now»), Zoom («kids_now», không dấu
gạch chéo) và ô console Botkeep (lệnh console không biết thì chuyển sang đây).

Mỗi lệnh = một hàm async (args, ctx) -> chữ trả lời; bọc lại các thao tác đã có trên web / console (tự động đăng, truyện bé,
nhạc nền, YouTube, TikTok, Kaggle, bảo trì) nên chat làm được gần như mọi việc như web. KHÔNG có qua chat: kết nối / ngắt
YouTube, TikTok và sửa cài đặt — các việc đổi nơi video được đăng tới, web bắt nhập lại mật khẩu.

Quyền: help / bot / jobs / version / cancel (job của chính mình) ai được dùng bot cũng gọi được; còn lại là lệnh quản trị,
chỉ người quản trị: Telegram = ADMIN_CHAT_ID (trống thì người đầu tiên trong ALLOWED_USERS, như nơi nhận cảnh báo);
Zoom = ZOOM_ADMIN (trống thì người đầu tiên trong ZOOM_ALLOWED_USERS); console Botkeep = luôn.

Việc chạy lâu (cài gói, cập nhật yt-dlp, chuẩn bị model Kaggle…) chạy nền: trả lời ngay «đã bắt đầu», xong thì ctx.reply
nhắn lại kết quả vào đúng cuộc trò chuyện đó."""
from __future__ import annotations

import asyncio
import logging
import os
import re
import tempfile
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import config

Reply = Callable[[str], Awaitable[Any]]


@dataclass
class Ctx:
    """Ngữ cảnh một lệnh: source «tg» | «zoom» | «console»; admin: người gửi là quản trị; reply: nhắn thêm (việc chạy
    nền xong); mine / cancel_mine: job của chính người gửi; chat_id: Telegram (job truyện bé báo về đúng chat)."""
    source: str
    admin: bool
    reply: Reply
    mine: Callable[[], str] = field(default=lambda: "")
    cancel_mine: Callable[[], str] = field(default=lambda: "Không có job nào của bạn đang chờ / đang chạy.")
    chat_id: int = 0


@dataclass(frozen=True)
class Cmd:
    name: str
    group: str
    help: str
    fn: Callable[[str, Ctx], Awaitable[str]]
    args: str = ""
    admin: bool = True
    aliases: tuple[str, ...] = ()


GROUPS = ("Chung", "🤖 Tự động đăng (kênh bếp)", "🧸 Truyện bé", "🎞️ Hoạt hình cel", "🎵 Nhạc nền", "▶️ YouTube", "🎵 TikTok",
          "☁️ Kaggle", "🔧 Bảo trì")
REGISTRY: dict[str, Cmd] = {}
_ALIAS: dict[str, str] = {}
MAX_CHUNK = 3500                 # Telegram ≤ 4096 ký tự / tin, Zoom ~4000: cắt dài thành nhiều tin


def cmd(name: str, group: str, help: str, args: str = "", admin: bool = True,
        aliases: tuple[str, ...] = ()) -> Callable[[Callable[[str, Ctx], Awaitable[str]]], Callable[[str, Ctx], Awaitable[str]]]:
    def deco(fn: Callable[[str, Ctx], Awaitable[str]]) -> Callable[[str, Ctx], Awaitable[str]]:
        REGISTRY[name] = Cmd(name, group, help, fn, args, admin, aliases)
        for a in (name, *aliases):
            _ALIAS[a] = name
        return fn
    return deco


# ---------------- tách lệnh ----------------

def _plain(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def parse(text: str) -> tuple[Cmd | None, str]:
    """«/kids_now@TenBot abc» / «kids-now abc» / «Kids_Now abc» -> (lệnh, "abc"). Không phải lệnh: (None, "")."""
    head, _sep, rest = (text or "").strip().partition(" ")
    head = _plain(head.lstrip("/").split("@", 1)[0]).replace("-", "_")
    name = _ALIAS.get(head)
    return (REGISTRY[name], rest.strip()) if name else (None, "")


def chunks(text: str, n: int = MAX_CHUNK) -> list[str]:
    """Cắt chữ dài thành các tin ≤ n ký tự, ưu tiên cắt ở xuống dòng."""
    out, cur = [], ""
    for line in (text or "").split("\n"):
        while len(line) > n:
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:n])
            line = line[n:]
        if cur and len(cur) + 1 + len(line) > n:
            out.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        out.append(cur)
    return out or [""]


STATUS_VI = {"queued": "đang chờ", "processing": "đang làm", "review": "chờ duyệt kịch bản trên web",
             "approved": "đã duyệt", "done": "xong", "error": "lỗi", "cancelled": "đã huỷ"}


def jobs_text(jobs: list) -> str:
    """5 job gần nhất (mới trước) kèm bước đang làm / lỗi / link tải khi xong."""
    from rmvideo.app import notifier
    if not jobs:
        return "Bạn chưa có job nào. Gửi link video để bắt đầu."
    lines = []
    for j in sorted(jobs, key=lambda j: j.id, reverse=True)[:5]:
        line = f"#{j.id}: {STATUS_VI.get(j.status, j.status)}"
        if j.status == "processing" and j.step:
            line += f" ({j.step})"
        elif j.status == "error" and j.error:
            line += f" — {j.error[:120]}"
        links = [notifier.part_link(j, p) for p in (j.parts or []) if not p.get("path", "").endswith(".jpg")]
        if j.status == "done" and links and links[0]:
            line += "\n   " + "\n   ".join(x for x in links if x)
        lines.append(line)
    return "\n".join(lines)


def prefix(ctx: Ctx) -> str:
    return "/" if ctx.source == "tg" else ""


async def run(text: str, ctx: Ctx) -> str | None:
    """Chạy lệnh trong `text`; None khi không phải lệnh (Zoom / console xử lý tiếp). Lỗi gì cũng trả câu «❌ …»."""
    c, args = parse(text)
    if c is None:
        return None
    if c.admin and not ctx.admin:
        who = "ADMIN_CHAT_ID" if ctx.source == "tg" else "ZOOM_ADMIN"
        return (f"🔒 «{c.name}» là lệnh quản trị: chỉ người quản trị dùng được ({who} trong Cài đặt; trống thì người đầu "
                "tiên trong danh sách được phép).")
    try:
        return await c.fn(args, ctx)
    except Exception as e:
        logging.warning("Lệnh chat %s lỗi: %s", c.name, str(e)[:200])
        return f"❌ {c.name}: {str(e)[:300]}"


def menu() -> list[tuple[str, str]]:
    """(lệnh, mô tả ≤ 256 ký tự) cho menu lệnh Telegram (set_my_commands, tối đa 100)."""
    return [(c.name, f"{c.help}{' (quản trị)' if c.admin else ''}"[:250]) for c in REGISTRY.values()][:100]


def _background(ctx: Ctx, label: str, work: Callable[[Callable[[str], None]], Awaitable[Any]]) -> str:
    """Chạy việc lâu ở nền; dòng tiến độ ghi log, xong nhắn lại vài dòng cuối vào cuộc trò chuyện."""
    from state import spawn
    lines: list[str] = []

    def log(s: str) -> None:
        logging.info("[%s] %s", label, s)
        lines.append(str(s))

    async def go() -> None:
        try:
            res = await work(log)
            tail = "\n".join(lines[-4:])
            ok = res is not False
            await ctx.reply(f"{'✅' if ok else '❌'} {label}: {'xong' if ok else 'chưa được'}" + (f"\n{tail}" if tail else ""))
        except Exception as e:
            await ctx.reply(f"❌ {label} lỗi: {str(e)[:300]}")
    spawn(go())
    return f"⏳ Đã bắt đầu {label} (chạy nền, xong bot nhắn lại vào đây)."


YT_CHANNELS = ("cook", "kids", "cel")


def _channels(args: str, default: tuple[str, ...] = ("cook", "kids"),
              allowed: tuple[str, ...] = ("cook", "kids")) -> tuple[str, ...]:
    """«be» / «kids» / «truyen» -> kênh bé; «bep» / «cook» / «nau» -> kênh bếp; «cel» / «hoathinh» / «toon» -> kênh hoạt hình
    (1.16.0, chỉ YouTube: allowed=YT_CHANNELS; lệnh TikTok không nhận); không ghi (hoặc kênh không được phép) -> default."""
    w = set(re.findall(r"\w+", _plain(args)))
    out = tuple(ch for ch, keys in (("cook", {"bep", "cook", "nau"}), ("kids", {"be", "kids", "kid", "truyen", "tre"}),
                                    ("cel", {"cel", "hoathinh", "hoat", "toon", "toons", "us", "my"}))
                if w & keys and ch in allowed)
    return out or default


def _url(args: str) -> str:
    m = re.search(r"https?://\S+", args or "")
    if not m:
        raise ValueError("thiếu link (vd: … https://www.tiktok.com/@kenh)")
    return m.group(0).rstrip(".,;)")


def _delete(args: str) -> bool:
    return bool(set(re.findall(r"\w+", _plain(args))) & {"xoa", "bo", "delete", "remove", "del"})


# ---------------- Chung ----------------

@cmd("help", "Chung", "Danh sách lệnh", admin=False, aliases=("lenh", "tro_giup", "huong_dan", "commands"))
async def _help(args: str, ctx: Ctx) -> str:
    p = prefix(ctx)
    out = ["📋 Lệnh điều khiển bot" + (" (gõ không cần dấu /)" if ctx.source == "zoom" else "") + ":"]
    for g in GROUPS:
        cs = [c for c in REGISTRY.values() if c.group == g and (ctx.admin or not c.admin)]
        if not cs:
            continue
        out.append(f"\n{g}")
        out += [f"{p}{c.name}{' ' + c.args if c.args else ''} — {c.help}" for c in cs]
    if not ctx.admin:
        out.append("\n🔒 Các lệnh quản trị (đăng bài, truyện bé, YouTube, TikTok…) chỉ người quản trị thấy.")
    out.append("\nKết nối / ngắt YouTube, TikTok và sửa cài đặt: làm trên web (cần mật khẩu).")
    if ctx.source != "console":
        out.append("Gửi link video để bot làm lại video như trước.")
    return "\n".join(out)


@cmd("bot", "Chung", "Tổng quan: hàng đợi, job đang chạy, ổ đĩa, phiên bản", admin=False,
     aliases=("tong_quan", "tinh_trang", "overview"))
async def _bot(args: str, ctx: Ctx) -> str:
    import ytdlp_update
    from rmvideo.version import VERSION
    from state import current, queue
    from storage import disk_report
    cur = current.get("job")
    lines = [f"🤖 Bot phiên bản {VERSION}",
             f"Hàng đợi: {queue.pending} job chờ | đang chạy: {f'#{cur.id} {cur.step}' if cur else 'không'}",
             disk_report(), f"yt-dlp {ytdlp_update.installed_version()}"]
    if ctx.admin:
        import metrics
        lines.append("Dịch vụ ngoài 24 giờ qua:\n" + metrics.summary(24))
    return "\n".join(lines)


@cmd("jobs", "Chung", "5 job gần nhất của bạn", admin=False, aliases=("job", "cua_toi"))
async def _jobs(args: str, ctx: Ctx) -> str:
    return ctx.mine() or "Bạn chưa có job nào. Gửi link video để bắt đầu."


@cmd("cancel", "Chung", "Huỷ job của bạn đang chạy; quản trị: «cancel 12» huỷ job #12", args="[số job]",
     admin=False, aliases=("huy", "stop"))
async def _cancel(args: str, ctx: Ctx) -> str:
    m = re.search(r"\d+", args or "")
    if not m:
        return ctx.cancel_mine()
    if not ctx.admin:
        return "🔒 Huỷ job theo số là lệnh quản trị; gõ cancel (không số) để huỷ job của bạn."
    from jobs import cancel_job
    return cancel_job(int(m.group(0)))


@cmd("version", "Chung", "Phiên bản đang chạy và thay đổi chính", admin=False, aliases=("phien_ban", "v"))
async def _version(args: str, ctx: Ctx) -> str:
    from rmvideo.app import release
    return release.message()


@cmd("health", "Chung", "Kiểm tra ngay các dịch vụ ngoài (Gemini, Kaggle, Telegram, Facebook…)", aliases=("kiem_tra",))
async def _health(args: str, ctx: Ctx) -> str:
    import admin
    return await admin.monitor.tick(force=True) or "Không có gì để kiểm tra."


# ---------------- 🤖 Tự động đăng ----------------

@cmd("auto", "🤖 Tự động đăng (kênh bếp)", "Trạng thái tự động đăng Facebook / YouTube / TikTok kênh bếp",
     aliases=("auto_status", "tu_dong"))
async def _auto(args: str, ctx: Ctx) -> str:
    import autopost
    return autopost.status_text()


@cmd("auto_now", "🤖 Tự động đăng (kênh bếp)", "Lấy video nguồn và làm ngay một bài")
async def _auto_now(args: str, ctx: Ctx) -> str:
    import autopost
    return "🤖 " + (await autopost.tick(force=True) or "không có việc gì để làm")


@cmd("auto_resume", "🤖 Tự động đăng (kênh bếp)", "Chạy lại tự động đăng sau khi dừng vì lỗi")
async def _auto_resume(args: str, ctx: Ctx) -> str:
    import autopost
    return "🤖 " + await autopost.resume()


@cmd("fb_test", "🤖 Tự động đăng (kênh bếp)", "Thử token Fanpage kênh bếp")
async def _fb_test(args: str, ctx: Ctx) -> str:
    import autopost
    return "✅ Token dùng được cho Fanpage: " + await autopost.check_token()


@cmd("auto_source", "🤖 Tự động đăng (kênh bếp)", "Thêm kênh nguồn Facebook / TikTok (thêm chữ «xoa» để bỏ)",
     args="<link kênh> [xoa]")
async def _auto_source(args: str, ctx: Ctx) -> str:
    import autopost
    url = _url(args)
    if _delete(args):
        return "✅ Đã bỏ kênh" if autopost.remove_source(url) else "Không thấy kênh này trong danh sách"
    plat, norm = autopost.add_source(url)
    return f"✅ Đã thêm kênh {'TikTok' if plat == 'tiktok' else 'Facebook'}: {norm}"


@cmd("auto_link", "🤖 Tự động đăng (kênh bếp)", "Xếp một video vào lượt làm kế tiếp (thêm chữ «xoa» để bỏ)",
     args="<link video> [xoa]")
async def _auto_link(args: str, ctx: Ctx) -> str:
    import autopost
    url = _url(args)
    if _delete(args):
        return "✅ Đã bỏ link khỏi hàng chờ" if await autopost.remove_link(url) else "Không thấy link này"
    m = await autopost.queue_link(url)
    return (f"✅ Đã xếp «{m['title'] or m['url']}» ({m['dur']}s) vào lượt kế tiếp, xong đăng vào khung giờ vàng còn trống. "
            "Gõ auto_now để làm luôn.")


# ---------------- 🧸 Truyện bé ----------------

@cmd("kids", "🧸 Truyện bé", "Trạng thái kênh truyện bé (lịch, Facebook, YouTube, TikTok)", aliases=("kids_status", "truyen"))
async def _kids(args: str, ctx: Ctx) -> str:
    import kids_auto
    return kids_auto.status_text()


@cmd("kids_now", "🧸 Truyện bé", "Làm ngay 1 truyện (không tự đăng; xong báo link tải)", aliases=("truyen_moi",))
async def _kids_now(args: str, ctx: Ctx) -> str:
    import kids_auto
    job = kids_auto.make_now("tg" if ctx.source == "tg" else "web", chat_id=ctx.chat_id)
    return f"🧸 Đã xếp job #{job.id}: {job.title_hint}"


@cmd("kids_tick", "🧸 Truyện bé", "Chạy ngay một lượt tự động (làm truyện cho khung giờ sắp tới)")
async def _kids_tick(args: str, ctx: Ctx) -> str:
    import kids_auto
    return "🧸 " + (await kids_auto.tick(force=True) or "không có việc gì để làm")


@cmd("kids_resume", "🧸 Truyện bé", "Chạy lại truyện bé sau khi dừng vì lỗi")
async def _kids_resume(args: str, ctx: Ctx) -> str:
    import kids_auto
    return "🧸 " + await kids_auto.resume()


# ---------------- 🎞️ Hoạt hình cel ----------------

@cmd("cel", "🎞️ Hoạt hình cel", "Trạng thái kênh hoạt hình cel (lịch giờ Mỹ, YouTube, số liệu theo cửa)",
     aliases=("cel_status", "hoathinh"))
async def _cel(args: str, ctx: Ctx) -> str:
    import cel_auto
    return cel_auto.status_text()


@cmd("cel_now", "🎞️ Hoạt hình cel", "Làm ngay 1 truyện hoạt hình (không tự đăng; thêm tên cửa để ép, vd landlord_rent)",
     args="[cửa]", aliases=("hoathinh_moi",))
async def _cel_now(args: str, ctx: Ctx) -> str:
    import cel_auto
    job = cel_auto.make_now("tg" if ctx.source == "tg" else "web", chat_id=ctx.chat_id, door=args.strip())
    return f"🎞️ Đã xếp job #{job.id}: {job.title_hint}"


@cmd("cel_tick", "🎞️ Hoạt hình cel", "Chạy ngay một lượt tự động (làm truyện cho khung giờ Mỹ sắp tới)")
async def _cel_tick(args: str, ctx: Ctx) -> str:
    import cel_auto
    return "🎞️ " + (await cel_auto.tick(force=True) or "không có việc gì để làm")


@cmd("cel_resume", "🎞️ Hoạt hình cel", "Chạy lại hoạt hình cel sau khi dừng vì lỗi")
async def _cel_resume(args: str, ctx: Ctx) -> str:
    import cel_auto
    return "🎞️ " + await cel_auto.resume()


@cmd("kids_fb_test", "🧸 Truyện bé", "Thử token Fanpage truyện bé")
async def _kids_fb_test(args: str, ctx: Ctx) -> str:
    import autopost
    return "✅ Token dùng được cho Fanpage truyện bé: " + await autopost.check_token(
        page=config.KIDS_FB_PAGE_ID, token=config.KIDS_FB_PAGE_TOKEN)


@cmd("kids_setup", "🧸 Truyện bé", "Chuẩn bị model trên Kaggle (một lần, ~1 giờ GPU)")
async def _kids_setup(args: str, ctx: Ctx) -> str:
    import kaggle_worker
    return "🧸 " + await asyncio.to_thread(kaggle_worker.kids_setup)


@cmd("kids_setup_status", "🧸 Truyện bé", "Tiến độ chuẩn bị model trên Kaggle")
async def _kids_setup_status(args: str, ctx: Ctx) -> str:
    import kaggle_worker
    return "🧸 " + await asyncio.to_thread(kaggle_worker.kids_setup_status)


@cmd("kids_weekly", "🧸 Truyện bé", "Trạng thái video tổng hợp tuần (YouTube)")
async def _kids_weekly(args: str, ctx: Ctx) -> str:
    from rmvideo.app import kids_weekly
    return "\n".join(kids_weekly.status_lines())


@cmd("kids_weekly_now", "🧸 Truyện bé", "Ghép ngay các truyện đã đăng thành video tổng hợp, đăng YouTube luôn")
async def _kids_weekly_now(args: str, ctx: Ctx) -> str:
    from rmvideo.app import kids_weekly
    return "📼 " + await kids_weekly.build_now()


# ---------------- 🎵 Nhạc nền ----------------

@cmd("kids_motion_test", "🧸 Truyện bé", "Đo thử ảnh -> video LTX-Video trên Kaggle (2 clip 5s, ~20-30 phút GPU; chạy nền)",
     args="[fp16|bf16]")
async def _kids_motion_test(args: str, ctx: Ctx) -> str:
    import shutil

    import kaggle_worker
    why = kaggle_worker.enabled() or await asyncio.to_thread(kaggle_worker.kids_ready)
    if why:
        return f"❌ {why}"
    dtype = "bf16" if "bf16" in args.lower() else "fp16"

    async def work(log: Callable[[str], None]) -> str:
        from rmvideo.kids import motion
        tmp = tempfile.mkdtemp(prefix="motion_")
        try:
            res = await kaggle_worker.produce(kaggle_worker.motion_test_spec(dtype), tmp, on_step=log)
            from state import BASE_DIR
            keep = os.path.join(BASE_DIR, "samples", "kids_motion")
            os.makedirs(keep, exist_ok=True)
            for name, path in {**(res.get("files") or {}), "output.mp4": res["video"]}.items():
                shutil.move(path, os.path.join(keep, name))
            log(motion.report_text(res.get("report") or {}))
            log(f"Clip + ảnh + report.json ở {keep} trên máy bot, và ở tab Output của notebook "
                f"{kaggle_worker.SLUG_KIDS} trên kaggle.com (xem bằng mắt)")
            return "ok"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return _background(ctx, "đo thử ảnh -> video truyện bé", work)


@cmd("kids_bgm", "🎵 Nhạc nền", "Làm đủ kho nhạc Lyria cho truyện bé (chạy nền)")
async def _kids_bgm(args: str, ctx: Ctx) -> str:
    from rmvideo.media import lyria_kaggle
    if lyria_kaggle.proven():
        return "🎵 " + (lyria_kaggle.start_later(force=True) or "không có gì để làm")
    from rmvideo.kids import bgm

    async def work(log: Callable[[str], None]) -> str:
        return await bgm.build(log=log)
    return _background(ctx, "kho nhạc truyện bé", work)


@cmd("cook_bgm", "🎵 Nhạc nền", "Làm đủ kho nhạc Lyria cho kênh bếp (chạy nền)")
async def _cook_bgm(args: str, ctx: Ctx) -> str:
    from rmvideo.media import lyria_kaggle
    if lyria_kaggle.proven():
        return "🎵 " + (lyria_kaggle.start_later(force=True) or "không có gì để làm")
    import bgm
    return "🎵 " + bgm.build_lyria_later()


@cmd("bgm_kaggle", "🎵 Nhạc nền", "Tạo kho nhạc bé + bếp bằng Lyria trên Kaggle CPU (chạy nền)")
async def _bgm_kaggle(args: str, ctx: Ctx) -> str:
    from rmvideo.media import lyria_kaggle
    return "🎵 " + (lyria_kaggle.start_later(force=True) or "không có gì để làm")


# ---------------- ▶️ YouTube ----------------

@cmd("youtube", "▶️ YouTube", "Trạng thái YouTube (thêm «be» / «bep» / «cel» để xem một kênh)", args="[be|bep|cel]",
     aliases=("yt",))
async def _youtube(args: str, ctx: Ctx) -> str:
    from rmvideo.app import youtube
    return "\n\n".join(f"{youtube.CHANNELS[ch]['vi']}:\n" + "\n".join(youtube.status_lines(ch))
                       for ch in _channels(args, YT_CHANNELS, YT_CHANNELS))


@cmd("youtube_test", "▶️ YouTube", "Thử kết nối YouTube (kênh tiếp tục chạy nếu đang dừng)", args="[be|bep|cel]",
     aliases=("yt_check",))
async def _youtube_test(args: str, ctx: Ctx) -> str:
    from rmvideo.app import youtube
    out = []
    for ch in _channels(args, YT_CHANNELS, YT_CHANNELS):
        vi = youtube.CHANNELS[ch]["vi"]
        try:
            out.append(f"✅ YouTube {vi}: kênh «{await youtube.check(ch)}»")
        except youtube.YTError as e:
            out.append(f"❌ YouTube {vi}: {e}")
    return "\n".join(out)


# ---------------- 🎵 TikTok ----------------

@cmd("tiktok", "🎵 TikTok", "Trạng thái TikTok (API / gói đăng qua Telegram)", args="[be|bep]", aliases=("tt",))
async def _tiktok(args: str, ctx: Ctx) -> str:
    from rmvideo.app import tiktok, tiktok_kit
    return "\n\n".join(f"{tiktok.CHANNELS[ch]['vi']}:\n" + "\n".join(tiktok_kit.status_lines(ch)) for ch in _channels(args))


@cmd("tiktok_test", "🎵 TikTok", "Thử kết nối TikTok (tên tài khoản đang kết nối)", args="[be|bep]")
async def _tiktok_test(args: str, ctx: Ctx) -> str:
    from rmvideo.app import tiktok
    out = []
    for ch in _channels(args):
        vi = tiktok.CHANNELS[ch]["vi"]
        try:
            out.append(f"✅ TikTok {vi}: tài khoản «{await tiktok.check(ch)}»")
        except tiktok.TTError as e:
            out.append(f"❌ TikTok {vi}: {e}")
    return "\n".join(out)


@cmd("tiktok_send", "🎵 TikTok", "Gửi ngay video mới nhất vào hộp thư nháp TikTok (thử / quay demo)", args="[be|bep]",
     aliases=("tiktok_gui",))
async def _tiktok_send(args: str, ctx: Ctx) -> str:
    from rmvideo.app import tiktok
    from state import spawn
    ch = _channels(args, ("kids",))[0]
    msg = tiktok.send_test(ch)
    spawn(tiktok.tick())                          # gửi ngay, không chờ vòng 1 phút
    return msg


# ---------------- ☁️ Kaggle ----------------

@cmd("kaggle_test", "☁️ Kaggle", "Thử token Kaggle + giờ GPU còn lại trong tuần")
async def _kaggle_test(args: str, ctx: Ctx) -> str:
    import kaggle_api
    if not kaggle_api.configured():
        return "❌ Chưa điền KAGGLE_API_TOKEN trong Cài đặt"
    who = await asyncio.to_thread(kaggle_api.owner)
    q = await asyncio.to_thread(kaggle_api.quota)
    out = f"✅ Kaggle dùng được: tài khoản {who or '?'}, {kaggle_api.quota_text(q)}"
    typed = kaggle_api.clean_user(config.KAGGLE_USERNAME)
    if who and typed and typed != who:
        out += f"\nℹ️ KAGGLE_USERNAME đang điền «{typed}» nhưng token là của «{who}» — bot tự dùng «{who}»"
    for line in await asyncio.to_thread(kaggle_api.profiles_report):   # 1.17.0: tài khoản riêng của kênh (hoạt hình cel)
        out += "\n" + line
    return out


@cmd("kaggle_check", "☁️ Kaggle", "Kiểm model / LoRA / kho nhạc trên Kaggle (tự đẩy lại kho nhạc bị mất)")
async def _kaggle_check(args: str, ctx: Ctx) -> str:
    import kaggle_worker
    return "\n".join(await asyncio.to_thread(kaggle_worker.resources_report))


# ---------------- 🔧 Bảo trì ----------------

@cmd("update_ytdlp", "🔧 Bảo trì", "Cập nhật yt-dlp (tự quay lại bản cũ nếu hỏng; xong khởi động lại bot)")
async def _update_ytdlp(args: str, ctx: Ctx) -> str:
    import ytdlp_update
    return _background(ctx, "cập nhật yt-dlp", ytdlp_update.update)


@cmd("yt_test", "🔧 Bảo trì", "Thử xem + tải thật một video YouTube", args="[link]")
async def _yt_test(args: str, ctx: Ctx) -> str:
    from rmvideo.media import fetch
    url = (re.search(r"https?://\S+", args or "") or [None])[0] or "https://www.youtube.com/watch?v=jNQXAC9IVRw"
    with tempfile.TemporaryDirectory() as td:
        try:
            d = await fetch.probe_formats(url, td)
            p, _ = await fetch.download_format(url, td, "360")
            return f"✅ YouTube dùng được: «{d['title'][:50]}», tải thật {os.path.getsize(p) >> 10} KB"
        except Exception as e:
            return f"❌ YouTube vẫn lỗi: {str(e)[:300]}"


@cmd("clean", "🔧 Bảo trì", "Dọn bộ nhớ đệm pip + cache")
async def _clean(args: str, ctx: Ctx) -> str:
    import storage
    from state import current
    lines: list[str] = []
    await asyncio.to_thread(storage.clean, lambda s: lines.append(str(s)), bool(current["job"]))
    return "🧹 " + ("\n".join(lines[-6:]) or "xong")


@cmd("setup_offline", "🔧 Bảo trì", "Cài gói offline ~185MB (tách giọng nhanh, giọng Piper, dò chữ)")
async def _setup_offline(args: str, ctx: Ctx) -> str:
    import offline
    return _background(ctx, "cài gói offline", offline.install)


@cmd("remove_offline", "🔧 Bảo trì", "Gỡ gói offline")
async def _remove_offline(args: str, ctx: Ctx) -> str:
    import offline
    lines: list[str] = []
    offline.remove(lambda s: lines.append(str(s)))
    return "🔧 " + ("\n".join(lines[-4:]) or "đã gỡ")


@cmd("setup_vieneu", "🔧 Bảo trì", "Cài giọng VieNeu đọc ngay trên máy (~600MB), dùng khi Kaggle kẹt / lỗi")
async def _setup_vieneu(args: str, ctx: Ctx) -> str:
    import vieneu_local
    return _background(ctx, "cài giọng VieNeu trên máy", vieneu_local.install)


@cmd("remove_vieneu", "🔧 Bảo trì", "Gỡ giọng VieNeu trên máy")
async def _remove_vieneu(args: str, ctx: Ctx) -> str:
    import vieneu_local
    lines: list[str] = []
    vieneu_local.remove(lambda s: lines.append(str(s)))
    return "🔧 " + ("\n".join(lines[-4:]) or "đã gỡ")


@cmd("vieneu_test", "🔧 Bảo trì", "Đọc thử một câu bằng giọng VieNeu trên máy (báo thời gian + RAM)")
async def _vieneu_test(args: str, ctx: Ctx) -> str:
    import vieneu_local
    if not vieneu_local.available():
        return f"Giọng VieNeu trên máy: {vieneu_local.status()}. Gõ setup_vieneu để cài (~{vieneu_local.TOTAL_MB}MB)."

    async def work(log: Callable[[str], None]) -> bool:
        r = await vieneu_local.selftest(args.strip() or vieneu_local.TEST_LINE)
        log(f"{r['secs']} giây giọng đọc trong {r['took']} giây (gồm nạp model), RAM đỉnh {r['peak_mb']}MB, "
            f"{vieneu_local.threads()} luồng. Trạng thái: {vieneu_local.status()}.")
        return True
    return _background(ctx, "đọc thử giọng VieNeu trên máy", work)


@cmd("setup_youtube", "🔧 Bảo trì", "Cài deno cho YouTube (~100MB)")
async def _setup_youtube(args: str, ctx: Ctx) -> str:
    import potoken_setup
    return _background(ctx, "cài deno cho YouTube", potoken_setup.install_deno)


@cmd("remove_youtube", "🔧 Bảo trì", "Gỡ deno của YouTube")
async def _remove_youtube(args: str, ctx: Ctx) -> str:
    import potoken_setup
    lines: list[str] = []
    potoken_setup.remove_deno(lambda s: lines.append(str(s)))
    return "🔧 " + ("\n".join(lines[-4:]) or "đã gỡ")


@cmd("setup_potoken", "🔧 Bảo trì", "Cài PO token cho YouTube (~300MB, vài phút)")
async def _setup_potoken(args: str, ctx: Ctx) -> str:
    import potoken_setup
    return _background(ctx, "cài PO token", potoken_setup.install)


@cmd("remove_potoken", "🔧 Bảo trì", "Gỡ PO token")
async def _remove_potoken(args: str, ctx: Ctx) -> str:
    import potoken_setup
    lines: list[str] = []
    potoken_setup.remove(lambda s: lines.append(str(s)))
    return "🔧 " + ("\n".join(lines[-4:]) or "đã gỡ")
