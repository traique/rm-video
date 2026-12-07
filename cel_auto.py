"""🎞️ Hoạt hình cel «Maple Court» cho khán giả Mỹ (1.16.0, docs/KE_HOACH_HOAT_HINH_CEL.md): truyện đã làm (xoay «cửa»,
luân phiên người kể), lịch theo giờ Mỹ, chỉ đăng YouTube (kênh «cel» trong rmvideo/app/youtube.py — không Fanpage, không
TikTok).

Chép khung của 🧸 kids_auto.py nhưng gọn hơn: «nguồn» là đề do mã chọn (rmvideo/cel/story.brief_for: cửa chưa dùng gần đây +
điểm lượt xem theo cửa), Gemini viết trên Botkeep (flow/cel.py), MỘT phiên Kaggle CPU đọc giọng Kokoro + vẽ + dựng (không giữ
chỗ GPU, không model riêng). Vòng chạy: còn khung giờ Mỹ trống trong CEL_AHEAD_DAYS ngày tới và hàng đợi rảnh -> tạo job cho khung
sớm nhất -> job xong -> xếp YouTube (youtube.enqueue) hẹn công khai đúng giờ. Làm tay: make_now() (nút «🎞️ Làm 1 truyện ngay» / lệnh
cel_now) tạo job không gắn khung giờ, không tự đăng — soát vài video đầu rồi mới bật CEL_AUTO.
Trạng thái: cel_auto.json (CEL_STATE) {stories, pending, posts, paused, pause_kind, paused_at, streak, net_fails, next_try,
busy_fails, manual}. Kaggle chạy được thì làm liên tục tới khi đủ khung (kho video hẹn sẵn trên YouTube); Kaggle không cấp máy
thì lùi giờ thử lại, không dừng kênh (1.20.0).

🖐 Bán tự động (1.21.0, CEL_MANUAL): hàng chờ chạy nền của Kaggle kẹt thì chỉ thử lại hàng chờ MỖI NGÀY một lần; giữa các
lần ấy bot viết sẵn một lô CEL_MANUAL_BATCH truyện, Quick Save notebook lên Kaggle (kaggle_manual.py), gửi link qua Zoom /
Telegram; bạn mở link bấm Run All, notebook tự gửi video về bot, bot thu từng video (job thường, brief.manual) rồi hẹn YouTube
đúng khung đã giữ."""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import random
import re
import secrets
import threading
import time
import urllib.parse
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import config
from rmvideo.cel import story as story_mod

BASE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.environ.get("CEL_STATE") or os.path.join(BASE, "cel_auto.json")
AHEAD_DAYS = 4                 # CEL_AHEAD_DAYS mặc định: làm sẵn truyện cho các khung giờ trong chừng này ngày tới (1.20.0)
AHEAD_MAX = 14
LEAD = 20 * 60                 # YouTube: hẹn công khai (publishAt) cần > 15 phút sau lúc tải lên; chừa 20 phút
KEEP_STORIES = 400
STREAK_PAUSE = 3               # chừng này truyện liên tiếp lỗi thì dừng, báo admin
NET_WAIT = 15 * 60             # lỗi mạng / máy chủ bot: chờ 15, 30, 60, 60… phút rồi làm truyện mới (như kids_auto 1.12.2)
NET_MAX_WAIT = 60 * 60
NET_PAUSE = 6
# Kaggle bận (1.20.0, 05/12: hàng chờ chạy nền của Kaggle đứng cả buổi chiều trên hai tài khoản, CPU lẫn GPU, kể cả notebook
# một dòng gửi bằng công cụ chính thức): không tính vào chuỗi lỗi, không dừng kênh — kho video đã hẹn trên YouTube bù chỗ
# trống; thử lại sau 30, 60, 120, 180… phút (không gửi-rồi-xoá notebook liên tục khi Kaggle đang kẹt).
BUSY_WAIT = 30 * 60
BUSY_MAX_WAIT = 3 * 3600
_BUSY_RE = re.compile(r"chờ máy quá|đang chờ máy|session count|kín \d+ phiên", re.I)
# 🖐 bán tự động (1.21.0)
SLUG_MANUAL = "rmvideo-cel-manual"   # notebook riêng: phiên chạy nền (rmvideo-cel) huỷ / xoá notebook không đụng tới nó
API_RETRY = 86400              # đang làm tay: hàng chờ chạy nền của Kaggle thử lại mỗi ngày một lần (đỡ tốn lượt gọi)
MANUAL_BATCH = 3               # CEL_MANUAL_BATCH mặc định: số truyện mỗi lần bấm Run All (~20 phút / truyện)
MANUAL_BATCH_MAX = 4            # gói mã ~800KB + mỗi truyện vài chục KB: notebook Kaggle tối đa 1MB
MANUAL_TTL = 2 * 86400         # lô đã đẩy mà quá chừng này chưa gửi đủ về thì bỏ phần còn lại (khung giờ trả lại)
MANUAL_REMIND = 6 * 3600       # chưa thấy notebook gửi gì về sau chừng này thì nhắc một lần
MANUAL_FAILS = 3               # Gemini viết / đẩy notebook lỗi chừng này lần liền thì nghỉ MANUAL_WAIT rồi thử lại
MANUAL_WAIT = 3600
MIN_LEARN = 4                  # đủ chừng này video có lượt xem 24h mới ưu tiên cửa
SHRINK = 2.0                   # điểm cửa co về 0 như có thêm SHRINK video trung bình (ít mẫu thì không vội kết luận)
BONUS_MAX = 1.5
RESUME_HINT = "gõ  cel_resume  hoặc bấm «↺ Chạy lại sau lỗi» ở mục 🎞️ Hoạt hình cel trên web"
_LOCK = asyncio.Lock()
_STATE_LOCK = threading.Lock()
_POSTED: dict = {}
Bonus = Callable[[str], float]


# ---------------- dữ liệu / nhận diện ----------------

def data() -> dict:
    return story_mod.data()


def tz() -> ZoneInfo:
    try:
        return ZoneInfo((config.CEL_TZ or "").strip() or "America/New_York")
    except Exception:
        return ZoneInfo("America/New_York")


def _at(ts: float, fmt: str = "%H:%M %d/%m") -> str:
    """Giờ Mỹ (CEL_TZ) kèm nhãn múi giờ ngắn, vd «17:30 03/12 EST»."""
    d = datetime.fromtimestamp(float(ts), tz())
    return d.strftime(fmt) + " " + (d.tzname() or "")


def channel() -> dict:
    """Nhận diện kênh cho bài đăng (tên, hashtag cố định, múi giờ) — cũng gửi kèm spec Kaggle."""
    return {"name": (config.CEL_CHANNEL_NAME or "").strip(), "hashtags": config.CEL_HASHTAGS or "", "tz": str(tz().key),
            "world": data()["world"]["name"]}


def voice_for(brief: dict) -> str:
    """Giọng Kokoro: CEL_VOICE nếu chọn, không thì giọng của người kể trong data.json."""
    v = (config.CEL_VOICE or "").strip()
    if v:
        return v
    return str(data()["characters"].get(brief.get("narrator") or "", {}).get("voice") or "am_michael")


def tts() -> str:
    """CEL_TTS (1.19.0): máy đọc giọng kể — chatterbox (mặc định, có biểu cảm) | kokoro."""
    v = str(getattr(config, "CEL_TTS", "") or "chatterbox").strip().lower()
    return v if v in ("chatterbox", "kokoro") else "chatterbox"


def sfx_on() -> bool:
    """CEL_SFX (1.18.0): trộn tiếng hiệu ứng tổng hợp vào video (mặc định bật)."""
    return str(config.CEL_SFX or "1").strip() != "0"


def speed() -> float:
    try:
        return max(0.8, min(1.3, float(config.CEL_SPEED or 1.0)))
    except ValueError:
        return 1.0


def describe(brief: dict) -> str:
    """Một dòng cho tên job / log: «Dale vs Haskett — landlord keeps the deposit»."""
    chars = data()["characters"]
    n = chars.get(brief.get("narrator") or "", {}).get("name") or brief.get("narrator") or "?"
    v = chars.get(brief.get("villain") or "", {}).get("name") or brief.get("villain") or "?"
    return f"{n} vs {v} — {brief.get('door_en') or brief.get('door') or '?'}"


# ---------------- trạng thái ----------------

KEYS: tuple[tuple[str, Any], ...] = (("stories", []), ("pending", None), ("posts", []), ("paused", ""), ("pause_kind", ""), ("paused_at", 0),
        ("streak", 0), ("net_fails", 0), ("next_try", 0), ("busy_fails", 0), ("manual", None))
TICK_KEYS = ("pending", "posts", "streak", "paused", "pause_kind", "paused_at", "net_fails", "next_try", "busy_fails", "manual")


def load_state(path: str | None = None) -> dict:
    path = path or STATE_FILE
    try:
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
        if not isinstance(st, dict):
            raise ValueError("không phải object JSON")
    except FileNotFoundError:
        st = {}
    except (OSError, ValueError) as e:
        try:
            os.replace(path, path + ".bad")
        except OSError:
            pass
        logging.error("cel_auto.json hỏng (%s), đã đổi tên thành .bad", e)
        st = {"paused": f"cel_auto.json hỏng ({str(e)[:60]}), đã lưu bản cũ thành .bad — kiểm tra rồi gõ cel_resume"}
    for k, v in KEYS:
        st.setdefault(k, json.loads(json.dumps(v)))
    return st


def save_state(st: dict, path: str | None = None) -> None:
    path = path or STATE_FILE
    st["stories"] = st["stories"][-KEEP_STORIES:]
    tmp = f"{path}.{threading.get_ident()}.tmp"      # worker (remember_done) và vòng tick ghi cùng lúc: không đè nửa chừng
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def save_tick(st: dict) -> None:
    """Ghi phần vòng chạy sở hữu lên bản MỚI NHẤT của file (worker ghi truyện xong giữa chừng thì không mất)."""
    with _STATE_LOCK:
        fresh = load_state()
        for k in TICK_KEYS:
            fresh[k] = st.get(k, fresh[k])
        save_state(fresh)
    st.clear()
    st.update(fresh)


def times() -> list[str]:
    return sorted({t.strip() for t in (config.CEL_TIMES or "06:30,17:30").split(",") if t.strip()})


def ahead_days() -> int:
    """CEL_AHEAD_DAYS (1.20.0): làm sẵn video cho các khung giờ trong chừng này ngày tới (1-14). Kaggle chạy được thì làm
    liên tục tới khi đủ, video hẹn sẵn trên YouTube là kho bù cho lúc Kaggle treo."""
    try:
        return max(1, min(AHEAD_MAX, int(str(getattr(config, "CEL_AHEAD_DAYS", "") or AHEAD_DAYS).strip())))
    except ValueError:
        return AHEAD_DAYS


def horizon_secs() -> float:
    return ahead_days() * 86400.0


def enabled(st: dict | None = None) -> str:
    """Lý do tự động chưa chạy ("" = chạy)."""
    if config.CEL_AUTO != "1":
        return "CEL_AUTO đang tắt (bật ở Cài đặt → 🎞️ Hoạt hình cel khi đã soát vài video)"
    if not (config.GEMINI_API_KEY or "").strip():
        return "thiếu GEMINI_API_KEY (Gemini viết truyện trên Botkeep)"
    from rmvideo.app import youtube
    why = youtube.missing("cel")
    if why:
        return why + " (nút «▶️ Kết nối YouTube kênh hoạt hình»)"
    import kaggle_worker
    why = kaggle_worker.enabled()
    return f"hoạt hình cel cần Kaggle (CPU): {why}" if why else ""


# ---------------- học từ lượt xem ----------------

def door_scores(st: dict | None = None, yt_items: list | None = None) -> dict[str, Any]:
    """{"n", "doors": {cửa: {"score", "n", "views"}}, "best", "worst"}: điểm từng cửa = trung bình log10(lượt xem 24h + 1)
    của các Short đã đo, trừ trung bình kênh, co về 0 theo số mẫu. n < MIN_LEARN thì «doors» rỗng."""
    st = st or load_state()
    if yt_items is None:
        try:
            from rmvideo.app import youtube
            yt_items = youtube.load_state()["items"]
        except Exception as e:
            logging.info("Hoạt hình cel: chưa đọc được lượt xem YouTube (%s)", str(e)[:100])
            yt_items = []
    views = {int(i.get("job") or 0): float(i["views"]) for i in yt_items
             if i.get("ch") == "cel" and i.get("views") is not None and i.get("job")}
    rows = [(s["door"], views[int(s.get("video_job") or s.get("job") or 0)]) for s in st["stories"]
            if s.get("door") and int(s.get("video_job") or s.get("job") or 0) in views]
    out: dict[str, Any] = {"n": len(rows), "doors": {}, "best": "", "worst": ""}
    if len(rows) < MIN_LEARN:
        return out
    mean = sum(math.log10(v + 1) for _, v in rows) / len(rows)
    by: dict[str, list[float]] = {}
    for d, v in rows:
        by.setdefault(d, []).append(math.log10(v + 1) - mean)
    for d, xs in by.items():
        out["doors"][d] = {"score": round(sum(xs) / (len(xs) + SHRINK), 3), "n": len(xs),
                           "views": round(sum(10 ** (x + mean) - 1 for x in xs) / len(xs))}
    ranked = sorted(out["doors"], key=lambda d: out["doors"][d]["score"])
    out["best"], out["worst"] = ranked[-1], ranked[0]
    return out


def door_bonus(st: dict | None = None) -> Bonus | None:
    """Hàm điểm cho story.pick_door (CEL_LEARN=1): cửa xem nhiều +, xem ít −, tối đa ±BONUS_MAX; cửa chưa thử +0.3 để vẫn
    được thử. None khi tắt / chưa đủ số."""
    if str(config.CEL_LEARN or "1") == "0":
        return None
    sc = door_scores(st)
    if not sc["doors"]:
        return None
    scale = BONUS_MAX / max(0.3, max(abs(v["score"]) for v in sc["doors"].values()))

    def bonus(door: str) -> float:
        d = sc["doors"].get(door)
        return 0.3 if d is None else max(-BONUS_MAX, min(BONUS_MAX, d["score"] * scale))
    return bonus


def hints(st: dict | None = None) -> list[str]:
    """Vài dòng tiếng Anh cho lời nhắc viết truyện (story.prompt_for hints=): cửa xem nhiều / ít nhất."""
    sc = door_scores(st)
    if not sc["doors"]:
        return []
    doors = {d["id"]: d for d in story_mod.doors()}
    b, w = sc["doors"][sc["best"]], sc["doors"][sc["worst"]]
    out = [f"Most watched so far: {doors.get(sc['best'], {}).get('en', sc['best'])} (~{b['views']:,} views in 24h, {b['n']} videos)."]
    if sc["worst"] != sc["best"]:
        out.append(f"Least watched: {doors.get(sc['worst'], {}).get('en', sc['worst'])} (~{w['views']:,} views, {w['n']} videos).")
    return out


# ---------------- đề + bộ nhớ truyện ----------------

def new_brief(job: Any = None, rnd: random.Random | None = None, door: str = "", key: str = "") -> dict:
    """Chọn đề cho một job và ghi vào bộ nhớ NGAY (hai job tạo liền nhau không trùng cửa). door: ép cửa (cel_now <cửa>).
    key: truyện của lô làm tay (chưa có job lúc viết) — remember_done tìm lại bản ghi theo key."""
    with _STATE_LOCK:
        st = load_state()
        brief = story_mod.brief_for(st["stories"], door_bonus(st), rnd, door=door)
        rec = {"job": getattr(job, "id", 0), "created_at": time.time(), "door": brief["door"],
               "narrator": brief["narrator"], "villain": brief["villain"], "title": ""}
        if key:
            rec["key"] = brief["key"] = key
        st["stories"].append(rec)
        save_state(st)
    return brief


def remember_done(job: Any, brief: dict, story: dict, res: dict | None = None) -> None:
    with _STATE_LOCK:
        st = load_state()
        key = brief.get("key")
        hit = next((s for s in reversed(st["stories"]) if (s.get("key") == key if key else s.get("job") == job.id)), None)
        if hit is None:
            hit = {"job": job.id, "created_at": time.time(), "door": brief.get("door"), "narrator": brief.get("narrator"),
                   "villain": brief.get("villain")}
            st["stories"].append(hit)
        hit.update(title=str(story.get("title") or "")[:120], premise=str(story.get("premise") or "")[:300],
                   done_at=time.time(), video_job=job.id, secs=round(float(((res or {}).get("qa") or {}).get("dur") or 0), 1))
        save_state(st)


def make_now(source: str = "web", chat_id: int = 0, door: str = "") -> Any:
    """Tạo MỘT job hoạt hình ngay (không gắn khung giờ, không tự đăng). Trả Job; hàng đợi đầy thì ném QueueFull."""
    from rmvideo.app import job_factory
    from state import queue
    door = (door or "").strip().lower().replace("-", "_")
    if door:
        ids = [d["id"] for d in story_mod.available_doors()]
        if door not in ids:
            raise ValueError(f"không có cửa «{door}»; các cửa: {', '.join(ids)}")
    job = job_factory.cel(brief={}, source=source, chat_id=chat_id or config.admin_chat_id() or 0)
    job.brief = new_brief(job, door=door)
    job.title_hint = describe(job.brief)
    queue.put(job)
    return job


# ---------------- lịch ----------------

def free_slots(st: dict, now: float, horizon: float | None = None) -> list[tuple[float, str]]:
    """[(mốc giây, "HH:MM")] các khung CEL_TIMES (giờ Mỹ) trong `horizon` giây tới (mặc định CEL_AHEAD_DAYS ngày) chưa có
    video hẹn / chưa có job đang làm."""
    horizon = horizon_secs() if horizon is None else horizon
    taken = {int(p.get("time", 0)) // 60 for p in st["posts"]}
    if st.get("pending"):
        taken.add(int(st["pending"].get("slot_ts", 0)) // 60)
    for it in (st.get("manual") or {}).get("items") or []:       # truyện của lô làm tay chưa thu về: giữ khung
        if not it.get("job"):
            taken.add(int(it.get("slot_ts", 0)) // 60)
    out = []
    z = tz()
    day0 = datetime.fromtimestamp(now, z).date()
    for k in range(int(horizon // 86400) + 2):
        day = day0 + timedelta(days=k)
        for hm in times():
            h, m = map(int, hm.split(":"))
            ts = datetime(day.year, day.month, day.day, h, m, tzinfo=z).timestamp()
            if now + LEAD < ts <= now + horizon and int(ts) // 60 not in taken:
                out.append((ts, hm))
    return sorted(out)


# ---------------- vòng chạy ----------------

def net_error(text: str) -> bool:
    import kids_auto
    return kids_auto.net_error(text)


def kaggle_busy(text: str) -> bool:
    """Job hỏng vì Kaggle không cấp máy (chờ máy quá hạn, quá giờ job lúc còn «đang chờ máy», kín phiên) — không phải
    truyện / notebook hỏng."""
    return bool(_BUSY_RE.search(text or ""))


def stock(st: dict, now: float) -> list[dict]:
    """Video đã xếp YouTube cho khung giờ còn ở tương lai (kho bù lúc Kaggle treo), theo giờ."""
    return sorted((p for p in st["posts"] if float(p.get("time") or 0) > now), key=lambda p: float(p["time"]))


def stock_text(st: dict, now: float) -> str:
    s = stock(st, now)
    return f"còn {len(s)} video đã hẹn, tới {_at(s[-1]['time'])}" if s else "KHÔNG còn video nào đã hẹn"


def _pause(st: dict, now: float, why: str) -> str:
    st["paused"], st["pause_kind"], st["paused_at"] = why, "streak", now
    return (f"⛔ Hoạt hình cel đã dừng tự động: {why}. Sửa xong {RESUME_HINT}. Làm tay một truyện (cel_now) mà xong tốt thì "
            "tự động cũng tự chạy lại.")


async def _fail(st: dict, p: dict, now: float, why: str, net: bool = False, busy: bool = False) -> str:
    from state import notify_admin
    logging.warning("Hoạt hình cel: job #%s không đăng được (%s)", p.get("job"), why)
    st["pending"] = None
    if busy:
        n = st["busy_fails"] = int(st.get("busy_fails") or 0) + 1
        left = stock_text(st, now)
        if not manual_why():                 # 🖐 1.21.0: làm tay trong lúc chờ, hàng chờ chạy nền mỗi ngày thử một lần
            st["next_try"] = now + API_RETRY
            at = _at(st["next_try"])
            logging.warning("Hoạt hình cel: Kaggle chưa cấp máy (lần %d): chuyển sang làm tay, thử lại hàng chờ lúc %s; %s",
                            n, at, left)
            await notify_admin(f"⏳ Hoạt hình cel: Kaggle chưa cấp máy chạy nền ({why[:120]}). Bot chuyển sang làm tay: viết "
                               f"{manual_batch()} truyện, đẩy notebook lên Kaggle rồi gửi link để bạn bấm Run All. Hàng chờ "
                               f"tự động thử lại lúc {at} (giờ Mỹ); {left}.")
            return why
        st["next_try"] = now + min(BUSY_MAX_WAIT, BUSY_WAIT * 2 ** (n - 1))
        at = _at(st["next_try"], "%H:%M")
        logging.warning("Hoạt hình cel: Kaggle chưa cấp máy (lần %d), thử lại lúc %s; %s", n, at, left)
        if n == 1 or not stock(st, now):
            await notify_admin(f"⏳ Hoạt hình cel: Kaggle chưa cấp máy ({why[:120]}). Bot thử lại lúc {at} (giờ Mỹ), "
                               f"không tính là lỗi; {left}.")
        return why
    if net:
        n = st["net_fails"] = int(st.get("net_fails") or 0) + 1
        if n >= NET_PAUSE:
            await notify_admin(_pause(st, now, f"{n} truyện liên tiếp lỗi mạng / máy chủ bot, lần cuối: {why[:150]}"))
            return why
        st["next_try"] = now + min(NET_MAX_WAIT, NET_WAIT * 2 ** (n - 1))
        at = datetime.fromtimestamp(st["next_try"], tz()).strftime("%H:%M")
        logging.warning("Hoạt hình cel: lỗi mạng / máy chủ bot (lần %d), làm truyện mới lúc %s (giờ Mỹ)", n, at)
        if n == 2:
            await notify_admin(f"⚠️ Hoạt hình cel: {n} truyện liền lỗi do mạng / máy chủ bot ({why[:150]}). Bot tự làm lại lúc "
                               f"{at} giờ Mỹ; kéo dài thì khởi động lại bot trên Botkeep.")
        return why
    st["streak"] = st.get("streak", 0) + 1
    if st["streak"] >= STREAK_PAUSE:
        await notify_admin(_pause(st, now, f"{st['streak']} truyện liên tiếp lỗi, lần cuối: {why[:150]}"))
    return why


def _resumed_by(st: dict) -> int:
    """Dừng vì chuỗi lỗi mà sau đó có truyện làm xong tốt (kể cả làm tay): mã job của truyện đó, không có thì 0."""
    if not st["paused"] or st.get("pause_kind") != "streak":
        return 0
    t = float(st.get("paused_at") or 0)
    ok = next((x for x in reversed(st["stories"]) if float(x.get("done_at") or 0) > t), None)
    return int(ok.get("video_job") or ok.get("job") or 0) or -1 if ok else 0


async def _finish_pending(st: dict, now: float) -> str:
    from state import notify_admin, queue
    from rmvideo.app import youtube
    import autopost
    p = st["pending"]
    if p["job"] in _POSTED:
        if not any(x.get("job") == p["job"] for x in st["posts"]):
            st["posts"].append(_POSTED[p["job"]])
        st["pending"] = None
        return f"job #{p['job']} đã xếp YouTube trước đó"
    job = queue.jobs.get(p["job"])
    if job is None:
        return await _fail(st, p, now, "job hoạt hình không còn trong danh sách")
    if job.status in ("queued", "processing", "approved"):
        return f"đang làm job #{job.id}"
    if job.status != "done":
        err = job.error or ""
        return await _fail(st, p, now, f"job #{job.id} {job.status}: {err[:120]}", net=net_error(err),
                           busy=kaggle_busy(err) and not net_error(err))
    video, thumb = autopost._output_files(job)
    if not video:
        return await _fail(st, p, now, f"job #{job.id} không còn file video")
    when: float | None = p["slot_ts"]
    if when is not None and when < now + LEAD:            # trễ khung (Kaggle chờ máy lâu): sang khung trống kế tiếp
        nxt = free_slots(st, now)
        when = nxt[0][0] if nxt else None
        p["slot"] = nxt[0][1] if nxt else datetime.fromtimestamp(now, tz()).strftime("%H:%M")
    title, desc = youtube.texts(str(job.post or ""), job.hook or job.title_hint, job.script or "")
    ok = youtube.enqueue("cel", int(job.id), video, title, desc, when, tags=youtube.video_tags("cel", desc), thumb=thumb)
    if not ok and not any(it.get("key") == f"cel:{job.id}" for it in youtube.load_state()["items"]):
        return await _fail(st, p, now, youtube.missing("cel") or "không xếp được YouTube")
    rec = {"job": job.id, "slot": p["slot"], "time": when or now, "title": title[:120]}
    _POSTED[job.id] = rec
    st["posts"].append(rec)
    st["posts"] = st["posts"][-200:]
    st["pending"] = None
    st["streak"] = st["net_fails"] = 0
    if not p.get("manual"):                  # video làm tay về không có nghĩa hàng chờ chạy nền của Kaggle đã chạy lại
        st["busy_fails"] = 0
    save_tick(st)
    at = _at(when or now)
    logging.info("Hoạt hình cel: video #%s xếp YouTube, %s %s", job.id, "hẹn" if when else "đăng ngay", at)
    await notify_admin(f"🎞️ Đã {'hẹn' if when else 'xếp'} truyện hoạt hình #{job.id} lên YouTube kênh hoạt hình lúc {at}: "
                       f"{title[:80]}")
    return f"đã {'hẹn' if when else 'xếp'} video #{job.id} lúc {at}"


# ---------------- 🖐 bán tự động (1.21.0) ----------------

def manual_why() -> str:
    """Lý do KHÔNG làm tay khi Kaggle kẹt ("" = làm tay được)."""
    if str(getattr(config, "CEL_MANUAL", "") or "1").strip() == "0":
        return "CEL_MANUAL=0"
    import kaggle_manual
    return kaggle_manual.why_not()


def manual_batch() -> int:
    try:
        return max(1, min(MANUAL_BATCH_MAX, int(str(getattr(config, "CEL_MANUAL_BATCH", "") or MANUAL_BATCH).strip())))
    except ValueError:
        return MANUAL_BATCH


async def _manual(st: dict, now: float, rnd: random.Random | None) -> str:
    """Một bước của lô làm tay (st["manual"]): viết từng truyện -> đẩy notebook + báo link -> thu từng video về (pending)
    -> xong / quá hạn thì đóng lô. Trả "" khi lô vừa đóng (vòng chạy làm tiếp như thường)."""
    import kaggle_manual
    m = st["manual"]
    if not m.get("link"):                                       # đang gom truyện
        if float(m.get("wait") or 0) > now:
            return f"lô làm tay: lỗi nhiều lần, thử lại lúc {_at(m['wait'], '%H:%M')}"
        slots = free_slots(st, now)
        want = min(manual_batch(), int(m.get("cap") or MANUAL_BATCH_MAX))
        if len(m["items"]) < want and slots and int(m.get("fails") or 0) < MANUAL_FAILS:
            return await _manual_write(st, m, slots[0], rnd)
        if not m["items"]:
            if int(m.get("fails") or 0) >= MANUAL_FAILS:          # Gemini lỗi liền: nghỉ một giờ (không gọi liên tục)
                m.update(fails=0, wait=now + MANUAL_WAIT)
                return f"lô làm tay: Gemini lỗi {MANUAL_FAILS} lần liền, thử lại lúc {_at(m['wait'], '%H:%M')}"
            st["manual"] = None
            return ""
        return await _manual_push(st, m, now)
    for it in m["items"]:
        if not it.get("job") and kaggle_manual.ready(m["token"], it["k"]):
            return _manual_collect(st, m, it)
    n, got = len(m["items"]), sum(1 for it in m["items"] if it.get("job"))
    if got == n:                                                # tick chỉ tới đây khi không còn job thu nào đang làm
        kaggle_manual.close_box(m["token"])
        st["manual"] = None
        logging.info("Hoạt hình cel: đã thu xong lô làm tay (%d truyện)", n)
        return ""
    if now > float(m["pushed_at"]) + MANUAL_TTL:
        from state import notify_admin
        kaggle_manual.close_box(m["token"])
        st["manual"] = None
        msg = (f"lô làm tay đẩy lúc {_at(m['pushed_at'])} quá {MANUAL_TTL // 3600} giờ mới về {got}/{n} truyện: bỏ "
               f"{n - got} truyện còn lại, trả khung giờ")
        logging.warning("Hoạt hình cel: %s", msg)
        await notify_admin(f"⚠️ Hoạt hình cel: {msg}.")
        return ""
    if not m.get("reminded") and now > float(m["pushed_at"]) + MANUAL_REMIND and not kaggle_manual.started(m["token"]):
        from state import notify_admin
        m["reminded"] = now
        await notify_admin(f"🖐 Nhắc: notebook làm tay hoạt hình cel ({n} truyện) chưa chạy. Mở {m['link']} → bấm Run All, "
                           f"giữ tab mở tới khi in «đã gửi xong». Kho YouTube: {stock_text(st, now)}.")
    return f"chờ bạn bấm Run All trên notebook làm tay ({got}/{n} truyện đã về): {m['link']}"


async def _manual_write(st: dict, m: dict, slot: tuple[float, str], rnd: random.Random | None) -> str:
    """Gemini viết một truyện cho lô làm tay, giữ khung `slot` cho nó."""
    from rmvideo.app.flow import cel as flow_cel
    k = len(m["items"])
    brief = new_brief(None, rnd, key=f"m{m['id']}_{k}")
    fresh = load_state()
    try:
        story = await story_mod.write(brief, flow_cel.models(), fresh["stories"], hints=hints(fresh),
                                      log=lambda x: logging.info("Hoạt hình cel (lô làm tay): %s", x))
    except Exception as e:
        m["fails"] = int(m.get("fails") or 0) + 1
        logging.warning("Hoạt hình cel: Gemini chưa viết được truyện cho lô làm tay (lần %d): %s", m["fails"], str(e)[:200])
        return f"lô làm tay: Gemini chưa viết được truyện ({str(e)[:120]})"
    m["fails"] = 0
    m["items"].append({"k": k, "brief": brief, "story": story, "slot_ts": slot[0], "slot": slot[1]})
    logging.info("Hoạt hình cel: lô làm tay %d/%d «%s» cho khung %s", k + 1, manual_batch(), story.get("title"), _at(slot[0]))
    return f"lô làm tay: đã viết {k + 1}/{manual_batch()} «{str(story.get('title'))[:60]}» → khung {_at(slot[0])}"


async def _manual_push(st: dict, m: dict, now: float) -> str:
    """Quick Save notebook cả lô lên Kaggle (tài khoản kênh), mở hộp nhận kết quả, gửi link qua Zoom / Telegram."""
    from types import SimpleNamespace
    import kaggle_api
    import kaggle_manual
    import kaggle_worker
    from state import notify_admin
    specs = []
    for it in m["items"]:
        sp = kaggle_worker.cel_spec(SimpleNamespace(id=0), it["story"], voice=voice_for(it["brief"]), channel=channel(),
                                    speed=speed(), sfx=sfx_on(), tts=tts())
        it["token"] = sp["token"]
        specs.append(sp)
    tok, url = kaggle_manual.open_box(kaggle_manual.box_names(len(specs), list(specs[0]["fetch_files"])))
    spec = {"kind": "batch", "jobs": specs, "slug": SLUG_MANUAL, "title": "rmvideo cel manual", "upload": {"url": url}}

    def go() -> str:
        with kaggle_api.account("cel"):
            return kaggle_manual.push(SLUG_MANUAL, kaggle_worker.kernel_text(spec),
                                      hosts=("pypi.org", urllib.parse.urlsplit(url).hostname or "pypi.org"))
    try:
        link = await asyncio.to_thread(go)
    except Exception as e:
        kaggle_manual.close_box(tok)
        if "quá lớn" in str(e) and len(m["items"]) > 1:        # notebook quá 1MB: bớt truyện cuối (trả khung), đẩy lại
            drop = m["items"].pop()
            m["cap"] = len(m["items"])                          # lô này không viết thêm truyện bù
            logging.warning("Hoạt hình cel: notebook làm tay quá lớn, bớt truyện «%s»", drop["story"].get("title"))
            return f"lô làm tay: notebook quá lớn, bớt còn {len(m['items'])} truyện"
        m["fails"] = int(m.get("fails") or 0) + 1
        logging.warning("Hoạt hình cel: chưa đẩy được notebook làm tay (lần %d): %s", m["fails"], str(e)[:200])
        if m["fails"] >= MANUAL_FAILS:                          # nghỉ một giờ rồi đẩy lại (truyện đã viết vẫn giữ)
            m.update(fails=0, wait=now + MANUAL_WAIT)
            if not m.get("warned"):
                m["warned"] = now
                await notify_admin(f"⚠️ Hoạt hình cel: {MANUAL_FAILS} lần không đẩy được notebook làm tay lên Kaggle "
                                   f"({str(e)[:150]}). Bot thử lại mỗi giờ.")
        return f"lô làm tay: chưa đẩy được notebook lên Kaggle ({str(e)[:120]})"
    m.update(token=tok, link=link, pushed_at=now, fails=0)
    lines = "\n".join(f"{i + 1}) {str(it['story'].get('title'))[:70]} → {_at(it['slot_ts'])}" for i, it in enumerate(m["items"]))
    logging.info("Hoạt hình cel: đã đẩy notebook làm tay %d truyện: %s", len(specs), link)
    await notify_admin(
        f"🖐 Hoạt hình cel: hàng chờ chạy nền của Kaggle đang kẹt, bot đã đẩy {len(specs)} truyện lên notebook làm tay:\n"
        f"{link}\n\nMở link → đợi phiên bật (góc phải hiện CPU / RAM) → bảng bên phải Session options: Internet phải On → "
        f"bấm Run All → giữ tab mở khoảng {20 * len(specs)} phút tới khi in «đã gửi xong». Mỗi video xong là tự gửi về bot, "
        f"bot hẹn YouTube đúng khung giờ. Ô báo «KHÔNG có Internet» thì bật Internet rồi Run All lại.\n{lines}\n"
        f"Kho YouTube: {stock_text(st, now)}.")
    return f"lô làm tay: đã đẩy {len(specs)} truyện, chờ bạn bấm Run All: {link}"


def _manual_collect(st: dict, m: dict, it: dict) -> str:
    """Video k của lô đã về: tạo job thu (flow/cel.py brief.manual) làm pending cho khung đã giữ."""
    from queue_manager import QueueFull
    from rmvideo.app import job_factory
    from state import queue
    brief = {**it["brief"], "story": it["story"], "manual": {"token": m["token"], "k": it["k"], "spec_token": it.get("token")}}
    job = job_factory.cel(brief=brief, source="auto", chat_id=config.admin_chat_id() or 0, title_hint=describe(it["brief"]))
    try:
        queue.put(job)
    except QueueFull:
        return "hàng đợi đầy, thu video làm tay sau"
    it["job"] = job.id
    st["pending"] = {"job": job.id, "slot_ts": it["slot_ts"], "slot": it["slot"], "manual": True}
    logging.info("Hoạt hình cel: video %d của lô làm tay đã về, job #%s thu cho khung %s", it["k"] + 1, job.id,
                 _at(it["slot_ts"]))
    return f"job #{job.id}: thu video làm tay «{str(it['story'].get('title'))[:60]}» → khung {_at(it['slot_ts'])}"


async def tick(now: float | None = None, rnd: random.Random | None = None, force: bool = False) -> str:
    if _LOCK.locked():
        return "một lượt khác đang chạy"
    async with _LOCK:
        return await _tick(now or time.time(), rnd, force)


async def _tick(now: float, rnd: random.Random | None, force: bool) -> str:
    from queue_manager import QueueFull
    from rmvideo.app import job_factory
    from state import notify_admin, queue
    st = load_state()
    why = enabled(st)
    if why:
        return why
    ok = _resumed_by(st)
    if ok:
        was = st["paused"]
        st.update(paused="", pause_kind="", streak=0, net_fails=0, next_try=0, busy_fails=0)
        save_tick(st)
        name = f"truyện #{ok}" if ok > 0 else "một truyện"
        logging.info("Hoạt hình cel: %s vừa làm xong tốt, tự động chạy lại (trước đó dừng: %s)", name, was)
        await notify_admin(f"▶️ Hoạt hình cel tự chạy lại: {name} vừa làm xong tốt (trước đó dừng vì: {was[:150]}).")
    if st["paused"]:
        return "đang dừng vì lỗi: " + st["paused"] + ". Chạy lại: " + RESUME_HINT
    try:
        if st["pending"]:
            return await _finish_pending(st, now)
        if st.get("manual"):
            msg = await _manual(st, now, rnd)
            if msg:
                return msg
        slots = free_slots(st, now)
        if not slots:
            return f"đã đủ truyện cho các khung giờ trong {ahead_days()} ngày tới"
        if float(st.get("next_try") or 0) > now and not force:
            at = datetime.fromtimestamp(st["next_try"], tz()).strftime("%H:%M")
            if int(st.get("busy_fails") or 0):
                if not manual_why():
                    st["manual"] = {"id": secrets.token_hex(3), "since": now, "items": [], "fails": 0}
                    return await _manual(st, now, rnd) or "bắt đầu lô làm tay"
                return f"Kaggle chưa cấp máy: thử lại lúc {at} giờ Mỹ, {stock_text(st, now)} (cel_tick: làm ngay)"
            return "truyện trước lỗi do mạng / máy chủ bot: làm truyện mới lúc " + at + " giờ Mỹ (cel_tick: làm ngay)"
        if queue.pending and not force:
            return "chờ hàng đợi trống (video bạn gửi được làm trước)"
        slot = slots[0]
        job = job_factory.cel(brief={}, source="auto", chat_id=config.admin_chat_id() or 0)
        job.brief = new_brief(job, rnd)
        job.title_hint = describe(job.brief)
        try:
            queue.put(job)
        except QueueFull:
            return "hàng đợi đầy, thử lại sau"
        st["pending"] = {"job": job.id, "slot_ts": slot[0], "slot": slot[1]}
        logging.info("Hoạt hình cel: job #%s (%s) cho khung %s", job.id, job.title_hint, _at(slot[0]))
        return f"job #{job.id}: {job.title_hint} → khung {_at(slot[0])}"
    finally:
        save_tick(st)


async def resume() -> str:
    async with _LOCK:
        with _STATE_LOCK:
            st = load_state()
            st.update(paused="", pause_kind="", streak=0, net_fails=0, next_try=0, busy_fails=0)
            save_state(st)
    return "Đã chạy lại. " + await tick()


def status_text(now: float | None = None) -> str:
    st = load_state()
    now = time.time() if now is None else now
    why = enabled(st)
    lines = [f"🎞️ Hoạt hình cel «{config.CEL_CHANNEL_NAME}»: tự động {'BẬT' if not why else 'tắt — ' + why}"
             + (f" | DỪNG: {st['paused']} (chạy lại: {RESUME_HINT})" if st["paused"] else "")]
    import kaggle_api
    lines.append(f"Giờ đăng: {', '.join(times())} ({tz().key}; bây giờ {_at(now, '%H:%M')}) | giọng: "
                 f"{config.CEL_VOICE or 'theo người kể'} ×{speed():g} | Gemini: "
                 f"{config.CEL_GEMINI_MODEL or config.KIDS_GEMINI_MODEL or config.GEMINI_MODEL} | Kaggle: "
                 + ("tài khoản riêng (CEL_KAGGLE_API_TOKEN)" if kaggle_api.profile_token("cel") else "dùng chung tài khoản chính"))
    if st["pending"]:
        p = st["pending"]
        lines.append(f"Đang làm: job #{p['job']} cho khung {_at(p['slot_ts'])}")
    fut = stock(st, now)
    lines.append(f"Kho video (làm trước {ahead_days()} ngày): " + stock_text(st, now)
                 + (" — " + ", ".join(_at(p["time"]) for p in fut) if fut else ""))
    if int(st.get("busy_fails") or 0) and float(st.get("next_try") or 0) > now:
        lines.append(f"Kaggle chưa cấp máy {st['busy_fails']} lần liền: thử lại lúc {_at(st['next_try'])}"
                     + ("" if manual_why() else ", trong lúc chờ thì làm tay (CEL_MANUAL)"))
    m = st.get("manual")
    if m:
        got = sum(1 for it in m["items"] if it.get("job"))
        lines.append(f"🖐 Lô làm tay: {len(m['items'])} truyện, "
                     + (f"đã đẩy lúc {_at(m['pushed_at'])}, đã về {got} — mở {m['link']} bấm Run All" if m.get("link")
                        else "đang viết truyện"))
    done = [s for s in st["stories"] if s.get("done_at")]
    lines.append(f"Đã làm {len(done)} truyện ({len(story_mod.recent_doors(st['stories']))} cửa vừa dùng), đã xếp YouTube "
                 f"{len(st['posts'])} video.")
    sc = door_scores(st)
    if sc["doors"]:
        d = {x["id"]: x["en"] for x in story_mod.doors()}
        lines.append(f"Số liệu ({sc['n']} video): xem nhiều nhất «{d.get(sc['best'], sc['best'])}» "
                     f"(~{sc['doors'][sc['best']]['views']:,}), ít nhất «{d.get(sc['worst'], sc['worst'])}» "
                     f"(~{sc['doors'][sc['worst']]['views']:,})")
    from rmvideo.app import youtube
    lines += youtube.status_lines("cel", now)
    chars = data()["characters"]
    for s in st["stories"][-5:][::-1]:
        when = datetime.fromtimestamp(float(s.get("created_at") or 0), tz()).strftime("%d/%m %H:%M")
        n = chars.get(s.get("narrator") or "", {}).get("name") or s.get("narrator")
        lines.append(f"  #{s.get('job', '?')} {when}: {s.get('title') or '(đang làm)'} — {n}, cửa {s.get('door')}"
                     + (f", {s['secs']:.0f}s" if s.get("secs") else ""))
    return "\n".join(lines)


QUIET = ("CEL_AUTO", "đang làm", "đã đủ", "chờ hàng đợi", "một lượt", "đang dừng", "thiếu GEMINI", "chưa kết nối",
         "hoạt hình cel cần", "truyện trước lỗi", "Kaggle chưa cấp máy", "chờ bạn bấm", "lô làm tay")


async def run_forever(every: float = 120) -> None:
    await asyncio.sleep(100)
    while True:
        try:
            msg = await tick()
            if msg and not msg.startswith(QUIET):
                logging.info("Hoạt hình cel: %s", msg)
        except Exception as e:
            logging.warning("Hoạt hình cel lỗi: %s", str(e)[:200])
        await asyncio.sleep(every)


