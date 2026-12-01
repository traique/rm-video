"""(Botkeep) 📈 Theo dõi kênh YouTube truyện bé và tự rút kinh nghiệm (1.9.0).

Yêu cầu 30/11: «để bot tự theo dõi và cải tiến kênh YouTube». RSS kênh 30/11 cho thấy lượt xem chia hai cực: Short hoặc qua
được nhóm xem thử (~1.000 lượt) hoặc gần như không ai xem (0-50) — và cả 4 video đăng 20:30 đều gần 0. Bot tự đọc số để biết
kiểu truyện / giờ nào được đẩy, thay vì đoán.

Đọc số (mỗi Short kênh bé bot đã đăng, mục `kids:<job>` trong youtube.json):
- Sau AFTER (3 ngày — Analytics trễ 1-2 ngày; nhóm thử của Shorts chạy trong 1-2 ngày đầu) và đọc lại sau LATE (7 ngày).
- YouTube Data API (quyền sẵn có): lượt xem / thích / bình luận, độ dài, status.madeForKids (YouTube tự đổi sang «dành cho trẻ
  em» thì gần như không được đề xuất — báo admin).
- YouTube Analytics API (quyền yt-analytics.readonly, 1.9.0 — kênh kết nối trước đó phải bấm «Kết nối YouTube kênh bé» lại một
  lần; chưa có quyền thì chỉ dùng số của Data API và nhắc admin mỗi tuần một lần): engagedViews, averageViewDuration,
  averageViewPercentage, subscribersGained, likes, shares; đường giữ chân audienceWatchRatio theo elapsedVideoTimeRatio
  (100 điểm) -> giây người xem bỏ đi nhiều nhất, % còn xem ở giây 3 / 10 / cuối. API không có số «Đã xem so với vuốt qua».
Ghép với truyện trong kids_auto.json (theo job): kiểu ý truyện, nhân vật chính, đáp án, giờ đăng YouTube.

Rút kinh nghiệm (learn, cần ≥ MIN_LEARN video đã đo): điểm mỗi video = log lượt xem (chuẩn hoá trong kênh) + nửa điểm % xem
khi có; điểm mỗi nhóm (kiểu truyện / nhân vật / giờ đăng) co về 0 như có thêm SHRINK video trung bình (ít mẫu thì không vội
kết luận). Áp dụng tự động:
- pitch.choose: điểm chấm ý truyện cộng/trừ tối đa BONUS_MAX theo kiểu truyện (kiểu chưa thử cộng EXPLORE để vẫn được thử) và
  lời nhắc nghĩ ý nhận vài dòng «số liệu kênh» (kiểu / câu móc xem nhiều nhất, ít nhất).
- KIDS_LEARN=2: giờ đăng YouTube tự chọn trong các giờ ứng viên theo điểm (youtube.slot_for), cứ 4 ngày có 1 ngày thử giờ
  còn ít mẫu nhất.
Báo cáo: mỗi video một dòng khi đọc số 3 ngày; tóm tắt tuần sáng thứ Hai (notify_admin). KIDS_LEARN=0 tắt hết.
Trạng thái: yt_insights.json (YT_INSIGHTS)."""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

import aiohttp

import config
from rmvideo.app import youtube

STATE_FILE = os.environ.get("YT_INSIGHTS") or os.path.join(youtube._ROOT, "yt_insights.json")
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
VN = youtube.VN
CH = "kids"
AFTER = 3 * 86400              # đọc số lần 1 sau 3 ngày
LATE = 7 * 86400               # đọc lại sau 7 ngày (Short nổi muộn, video mới kéo video cũ)
GIVE_UP = 30 * 86400           # quá chừng này chưa đọc được thì thôi
PER_TICK = 3                   # video đọc mỗi lượt (mỗi video 2 lượt gọi Analytics)
MIN_LEARN = 6                  # số video đã đo tối thiểu trước khi rút kinh nghiệm
SHRINK = 2.0                   # điểm nhóm co về 0 như có thêm chừng này video trung bình
BONUS_MAX = 1.5                # cộng/trừ tối đa vào điểm chấm ý truyện (thang 1-10)
BONUS_SCALE = 1.2
EXPLORE = 0.3                  # kiểu truyện / giờ chưa thử lần nào: cộng nhẹ để vẫn được thử
SCOPE_WARN_EVERY = 7 * 86400
WEEKLY_DOW, WEEKLY_HOUR = 0, 8     # thứ Hai 08:00 giờ Việt Nam
SLOT_CANDIDATES = ("07:00", "11:00", "12:30", "16:30", "17:00", "18:00", "19:00")   # KIDS_LEARN=2
EXPLORE_EVERY = 4              # KIDS_LEARN=2: cứ chừng này ngày có 1 ngày thử giờ ít mẫu nhất
DROP_WINDOW = 5                # điểm đường giữ chân (100 điểm / video) để đo chỗ rơi mạnh nhất
METRICS = "views,engagedViews,averageViewDuration,averageViewPercentage,subscribersGained,likes,shares,comments"
_LOCK = asyncio.Lock()


def mode() -> str:
    """KIDS_LEARN: 0 tắt | 1 đọc số + báo cáo + ưu tiên kiểu truyện (mặc định) | 2 thêm tự chọn giờ đăng YouTube."""
    v = str(getattr(config, "KIDS_LEARN", "1") or "1").strip()
    return v if v in ("0", "1", "2") else "1"


# ---------------- trạng thái ----------------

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
        logging.error("yt_insights.json hỏng (%s), làm lại từ đầu", e)
        st = {}
    st.setdefault("videos", {})
    for k in ("scope_warned", "weekly_at"):
        st.setdefault(k, 0)
    return st


def save_state(st: dict, path: str | None = None) -> None:
    path = path or STATE_FILE
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ---------------- đọc số ----------------

def iso_seconds(d: str) -> float:
    """«PT1M27S» -> 87.0 (contentDetails.duration)."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", str(d or ""))
    if not m:
        return 0.0
    dd, hh, mm, ss = (float(x) if x else 0.0 for x in m.groups())
    return dd * 86400 + hh * 3600 + mm * 60 + ss


async def fetch_stats(ids: Sequence[str], s: aiohttp.ClientSession) -> dict[str, dict]:
    """Data API videos.list (một lượt cho tối đa 50 video): lượt xem, thích, bình luận, độ dài, madeForKids."""
    tok = await youtube.access_token(CH, s)
    async with s.get(f"{youtube.API}/videos", params={"part": "statistics,status,contentDetails", "id": ",".join(ids)},
                     headers=youtube._auth(tok)) as r:
        d = await youtube._json(r)
    out = {}
    for it in d.get("items") or []:
        stt, sta = it.get("statistics") or {}, it.get("status") or {}
        out[str(it.get("id"))] = {"views": int(stt.get("viewCount") or 0), "likes": int(stt.get("likeCount") or 0),
                                  "comments": int(stt.get("commentCount") or 0),
                                  "dur": iso_seconds((it.get("contentDetails") or {}).get("duration") or ""),
                                  "mfk": bool(sta.get("madeForKids")), "privacy": str(sta.get("privacyStatus") or "")}
    return out


def _api_off(e: BaseException) -> bool:
    """Dự án Google Cloud chưa bật YouTube Analytics API."""
    return isinstance(e, youtube.YTError) and e.reason in ("accessNotConfigured", "SERVICE_DISABLED")


def _scope_missing(e: BaseException) -> bool:
    return isinstance(e, youtube.YTError) and e.status in (401, 403) and (
        e.reason in ("insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT", "forbidden", "PERMISSION_DENIED")
        or "scope" in str(e).lower())


async def _report(params: dict, s: aiohttp.ClientSession) -> dict:
    tok = await youtube.access_token(CH, s)
    async with s.get(ANALYTICS, params={"ids": "channel==MINE", **params}, headers=youtube._auth(tok)) as r:
        return await youtube._json(r)


async def fetch_analytics(vid: str, start: str, end: str, s: aiohttp.ClientSession) -> dict:
    """Analytics API: chỉ số của MỘT video từ ngày đăng tới hôm nay + đường giữ chân (100 điểm, có thể > 1 do xem lại)."""
    d = await _report({"startDate": start, "endDate": end, "metrics": METRICS, "filters": f"video=={vid}"}, s)
    names = [str(h.get("name")) for h in d.get("columnHeaders") or []]
    row = (d.get("rows") or [[]])[0]
    vals = {n: row[i] for i, n in enumerate(names) if i < len(row)}
    r = await _report({"startDate": start, "endDate": end, "dimensions": "elapsedVideoTimeRatio",
                       "metrics": "audienceWatchRatio,relativeRetentionPerformance", "filters": f"video=={vid}"}, s)
    curve = sorted((float(x[0]), float(x[1]), float(x[2]) if len(x) > 2 else 0.0) for x in r.get("rows") or [] if len(x) >= 2)

    def num(k: str) -> float:
        try:
            return float(vals.get(k) or 0)
        except (TypeError, ValueError):
            return 0.0
    return {"views": int(num("views")), "engaged": int(num("engagedViews")), "avd": round(num("averageViewDuration"), 1),
            "avp": round(num("averageViewPercentage"), 1), "subs": int(num("subscribersGained")), "likes": int(num("likes")),
            "shares": int(num("shares")), "comments": int(num("comments")),
            "retention": [round(w, 3) for _r, w, _p in curve],
            "relative": round(sum(p for *_x, p in curve) / len(curve), 3) if curve else None}


def drop_point(retention: Sequence[float], dur: float, window: int = DROP_WINDOW) -> tuple[float, float, float] | None:
    """(giây bắt đầu đoạn rơi mạnh nhất, tỉ lệ còn xem trước, sau) trên đường giữ chân 100 điểm; điểm đầu hay > 1 (xem lại)
    nên lấy trần 1. None nếu không đủ điểm / không biết độ dài."""
    r = [min(1.0, float(x)) for x in retention or []]
    if len(r) < window + 2 or dur <= 0:
        return None
    best, at = -1.0, 0
    for i in range(len(r) - window):
        d = r[i] - r[i + window]
        if d > best:
            best, at = d, i
    step = dur / len(r)
    return round(at * step, 1), round(r[at], 3), round(r[at + window], 3)


def keep_at(retention: Sequence[float], dur: float, sec: float) -> float | None:
    """Tỉ lệ người xem còn ở giây `sec` (trần 1)."""
    if not retention or dur <= 0:
        return None
    i = min(len(retention) - 1, max(0, int(sec / dur * len(retention))))
    return round(min(1.0, float(retention[i])), 3)


def _story_for(job: int, stories: Sequence[dict]) -> dict:
    """Truyện trong kids_auto.json của video: job đã nghĩ đề, hoặc job đã thu video về (`video_job`, 1.9.0)."""
    for s in reversed(list(stories)):
        if int(s.get("job") or -1) == job or int(s.get("video_job") or -1) == job:
            return s
    return {}


def _slot(ts: float) -> str:
    return datetime.fromtimestamp(float(ts), VN).strftime("%H:%M")


def due(items: Sequence[dict], st: dict, now: float) -> list[dict]:
    """Mục YouTube kênh bé đã đăng tới lúc đọc số: lần 1 sau AFTER, lần 2 sau LATE; quá GIVE_UP thì thôi."""
    out = []
    for it in items:
        if it.get("ch") != CH or it.get("status") != "done" or not it.get("yt_id") or it.get("long"):
            continue
        pub = float(it.get("publish") or 0)
        if not pub or not (pub + AFTER <= now < pub + GIVE_UP):
            continue
        rec = st["videos"].get(str(it["yt_id"])) or {}
        if "d3" not in rec or ("d7" not in rec and pub + LATE <= now):
            out.append(it)
    return sorted(out, key=lambda i: float(i.get("publish") or 0))


async def collect(now: float, s: aiohttp.ClientSession, stories: Sequence[dict] | None = None) -> list[str]:
    """Đọc số các video tới hạn (tối đa PER_TICK), ghi yt_insights.json. Trả các dòng báo admin (video đọc lần đầu, video
    bị YouTube đặt «dành cho trẻ em», nhắc cấp quyền Analytics)."""
    st = load_state()
    items = due(youtube.load_state()["items"], st, now)[:PER_TICK]
    if not items:
        return []
    if stories is None:
        import kids_auto
        stories = kids_auto.load_state()["stories"]
    notes: list[str] = []
    stats = await fetch_stats([str(i["yt_id"]) for i in items], s)
    end = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")
    no_scope = api_off = False
    for it in items:
        vid, pub = str(it["yt_id"]), float(it["publish"])
        rec = st["videos"].get(vid) or {}
        sv = stats.get(vid)
        if sv is None:                                   # video đã xoá / riêng tư không đọc được: thôi
            rec.update({"gone": True, "d3": rec.get("d3") or {}, "d7": rec.get("d7") or {}})
            st["videos"][vid] = rec
            continue
        snap: dict[str, Any] = {"at": now, "views": sv["views"], "likes": sv["likes"], "comments": sv["comments"]}
        if not (no_scope or api_off):
            try:
                start = datetime.fromtimestamp(pub - 86400, timezone.utc).strftime("%Y-%m-%d")
                a = await fetch_analytics(vid, start, end, s)
                snap.update({k: v for k, v in a.items() if k not in ("views", "likes", "comments")})
                snap["views_yta"] = a["views"]
            except Exception as e:
                if _api_off(e):
                    api_off = True
                elif _scope_missing(e):
                    no_scope = True
                else:
                    logging.info("Số liệu YouTube: Analytics %s lỗi (%s)", vid, str(e)[:120])
        s0 = _story_for(int(it.get("job") or -1), stories)
        first = "d3" not in rec
        rec.update({"job": it.get("job"), "title": it.get("title") or s0.get("title") or "", "publish": pub,
                    "slot": _slot(pub), "dur": sv["dur"] or rec.get("dur") or 0.0, "mfk": sv["mfk"],
                    "kind": s0.get("kind") or "", "main": s0.get("main") or "", "answer": s0.get("answer") or "",
                    "lesson": s0.get("lesson") or "", "door": s0.get("door") or ""})
        rec["d3" if first else "d7"] = snap
        st["videos"][vid] = rec
        if first:
            notes.append(video_line(rec))
        if sv["mfk"] and not rec.get("mfk_warned"):
            rec["mfk_warned"] = now
            notes.append(f"⚠️ YouTube đang đặt «{rec['title'][:60]}» là «dành cho trẻ em» (gần như không được đề xuất): mở "
                         "YouTube Studio → video → Đối tượng người xem để xem lại.")
    if api_off and now - float(st.get("scope_warned") or 0) >= SCOPE_WARN_EVERY:
        st["scope_warned"] = now
        notes.append("ℹ️ Dự án Google Cloud của bot chưa bật «YouTube Analytics API»: console.cloud.google.com → APIs & "
                     "Services → Library → tìm «YouTube Analytics API» → Enable (cùng dự án với YouTube Data API). Trong lúc "
                     "chờ, bot vẫn đọc lượt xem.")
    if no_scope and now - float(st.get("scope_warned") or 0) >= SCOPE_WARN_EVERY:
        st["scope_warned"] = now
        notes.append("ℹ️ Bot chưa có quyền đọc YouTube Analytics (% xem, đường giữ chân) của kênh truyện bé: vào web → mục 🧸 "
                     "Truyện bé → bấm «▶️ Kết nối YouTube kênh bé» lại một lần và cho phép «Xem báo cáo YouTube Analytics». "
                     "Trong lúc chờ, bot vẫn đọc lượt xem.")
    save_state(st)
    return notes


def video_line(rec: dict) -> str:
    """«📈 Tên (đăng 07:30): 1.077 lượt, xem TB 22 s / 87 s (25,8%), bỏ đi nhiều nhất ở giây 4 (100% -> 57%)»."""
    d = rec.get("d7") or rec.get("d3") or {}
    parts = [f"{int(d.get('views') or 0):,} lượt".replace(",", ".")]
    if d.get("avp"):
        parts.append(f"xem TB {d.get('avd', 0):.0f} s / {rec.get('dur', 0):.0f} s ({d['avp']:.1f}%)".replace(".", ","))
    dp = drop_point(d.get("retention") or [], float(rec.get("dur") or 0))
    if dp:
        parts.append(f"bỏ đi nhiều nhất ở giây {dp[0]:.0f} ({dp[1] * 100:.0f}% → {dp[2] * 100:.0f}%)")
    if d.get("subs"):
        parts.append(f"+{d['subs']} người đăng ký")
    return f"📈 «{str(rec.get('title') or '')[:60]}» (đăng {rec.get('slot', '?')}, sau 3 ngày): " + ", ".join(parts)


# ---------------- rút kinh nghiệm ----------------

def measured(st: dict) -> list[dict]:
    return [r for r in st["videos"].values() if (r.get("d7") or r.get("d3")) and not r.get("gone")]


def _z(xs: Sequence[float]) -> list[float]:
    if len(xs) < 2:
        return [0.0] * len(xs)
    m = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) or 1.0
    return [(x - m) / sd for x in xs]


def scores(rows: Sequence[dict]) -> list[float]:
    """Điểm mỗi video: z(log(1 + lượt xem)) + 0,5 z(% xem) (khi có Analytics)."""
    snaps = [r.get("d7") or r.get("d3") or {} for r in rows]
    zv = _z([math.log1p(float(d.get("views") or 0)) for d in snaps])
    have = [i for i, d in enumerate(snaps) if d.get("avp")]
    za = dict(zip(have, _z([float(snaps[i]["avp"]) for i in have]))) if len(have) >= 3 else {}
    return [round(zv[i] + 0.5 * za.get(i, 0.0), 3) for i in range(len(rows))]


def _groups(rows: Sequence[dict], sc: Sequence[float], key: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r, x in zip(rows, sc):
        k = str(r.get(key) or "")
        if not k:
            continue
        g = out.setdefault(k, {"n": 0, "sum": 0.0, "views": 0.0, "avp": [], "score": 0.0})
        g["n"] += 1
        g["sum"] += x
        d = r.get("d7") or r.get("d3") or {}
        g["views"] += float(d.get("views") or 0)
        if d.get("avp"):
            g["avp"].append(float(d["avp"]))
    for g in out.values():
        g["score"] = round(g["sum"] / (g["n"] + SHRINK), 3)          # co về 0 khi ít mẫu
        g["mean_views"] = round(g["views"] / g["n"])
        g["mean_avp"] = round(sum(g["avp"]) / len(g["avp"]), 1) if g["avp"] else None
        del g["sum"], g["views"], g["avp"]
    return out


def learn(st: dict | None = None) -> dict | None:
    """{"n", "kinds", "mains", "slots", "best", "worst"} khi đã đo ≥ MIN_LEARN video (và KIDS_LEARN bật), không thì None."""
    if mode() == "0":
        return None
    st = st if st is not None else load_state()
    rows = measured(st)
    if len(rows) < MIN_LEARN:
        return None
    sc = scores(rows)
    order = sorted(range(len(rows)), key=lambda i: sc[i], reverse=True)

    def brief(i: int) -> dict:
        d = rows[i].get("d7") or rows[i].get("d3") or {}
        return {"title": rows[i].get("title", ""), "kind": rows[i].get("kind", ""), "views": int(d.get("views") or 0),
                "avp": d.get("avp"), "slot": rows[i].get("slot", ""), "score": sc[i]}
    return {"n": len(rows), "kinds": _groups(rows, sc, "kind"), "mains": _groups(rows, sc, "main"),
            "doors": _groups(rows, sc, "door"),
            "slots": _groups(rows, sc, "slot"), "best": [brief(i) for i in order[:3]],
            "worst": [brief(i) for i in order[-2:]] if len(order) > 3 else []}


def kind_bonus(kind: str, learned: dict | None) -> float:
    """Cộng/trừ vào điểm chấm ý truyện theo kiểu truyện (kiểu chưa thử: EXPLORE)."""
    if not learned:
        return 0.0
    g = (learned.get("kinds") or {}).get(kind)
    if not g:
        return EXPLORE
    return round(max(-BONUS_MAX, min(BONUS_MAX, BONUS_SCALE * float(g["score"]))), 2)


def door_bonus(door: str, learned: dict | None) -> float:
    """1.12.0: như kind_bonus nhưng theo «cửa vào» của ý truyện (pitch.DOORS); cửa chưa có số liệu: 0 (không cộng thăm dò hai
    lần — kind_bonus đã cộng)."""
    if not learned or not door:
        return 0.0
    g = (learned.get("doors") or {}).get(door)
    if not g:
        return 0.0
    return round(max(-BONUS_MAX, min(BONUS_MAX, BONUS_SCALE * float(g["score"]))), 2)


def pitch_hints(learned: dict | None) -> list[str]:
    """Vài dòng «số liệu kênh» cho lượt nghĩ ý truyện."""
    if not learned:
        return []
    out = []
    kinds = sorted(((k, g) for k, g in (learned.get("kinds") or {}).items() if g["n"] >= 2), key=lambda kg: kg[1]["score"],
                   reverse=True)
    if len(kinds) >= 2:
        hi, lo = kinds[0], kinds[-1]
        out.append(f"Kiểu truyện bé xem nhiều nhất trên kênh: «{hi[0]}» (TB {hi[1]['mean_views']} lượt"
                   + (f", xem {hi[1]['mean_avp']}%" if hi[1]["mean_avp"] else "") + f"); ít nhất: «{lo[0]}» "
                   f"(TB {lo[1]['mean_views']} lượt).")
    doors = sorted(((k, g) for k, g in (learned.get("doors") or {}).items() if g["n"] >= 2), key=lambda kg: kg[1]["score"],
                   reverse=True)
    if len(doors) >= 2:
        out.append(f"Cửa vào kéo người xem nhiều nhất: «{doors[0][0]}» (TB {doors[0][1]['mean_views']} lượt); ít nhất: "
                   f"«{doors[-1][0]}» (TB {doors[-1][1]['mean_views']} lượt).")
    if learned.get("best"):
        out.append("Truyện được xem nhiều nhất gần đây: " + "; ".join(f"«{b['title']}» ({b['views']} lượt)"
                                                                     for b in learned["best"][:3]) + ".")
    if learned.get("worst"):
        out.append("Truyện gần như không ai xem (tránh kiểu mở đầu / câu móc giống vậy): "
                   + "; ".join(f"«{w['title']}» ({w['views']} lượt)" for w in learned["worst"]) + ".")
    return out


def auto_slots(n: int, now: float | None = None, learned: dict | None = None,
               configured: Sequence[str] = ()) -> list[str]:
    """KIDS_LEARN=2: n giờ đăng YouTube điểm cao nhất trong ứng viên (giờ đã cài + SLOT_CANDIDATES; giờ chưa thử cộng
    EXPLORE); cứ EXPLORE_EVERY ngày có một ngày giờ thứ n là giờ ít mẫu nhất. Chưa đủ số liệu: [] (dùng giờ đã cài)."""
    learned = learned if learned is not None else learn()
    if not learned or n <= 0:
        return []
    cands = sorted(set(list(configured) + list(SLOT_CANDIDATES)))
    slots = learned.get("slots") or {}

    def val(c: str) -> float:
        g = slots.get(c)
        return float(g["score"]) if g else EXPLORE
    ranked = sorted(cands, key=lambda c: (val(c), c), reverse=True)
    pick = ranked[:n]
    day = int((now or time.time()) // 86400)
    if n >= 1 and day % EXPLORE_EVERY == 0:
        rare = min((c for c in cands if c not in pick[:-1]), key=lambda c: ((slots.get(c) or {}).get("n", 0), c))
        pick = pick[:-1] + [rare]
    return sorted(dict.fromkeys(pick))


# ---------------- báo cáo tuần ----------------

def weekly_due(st: dict, now: float) -> bool:
    d = datetime.fromtimestamp(now, VN)
    if d.weekday() != WEEKLY_DOW or d.hour < WEEKLY_HOUR:
        return False
    return now - float(st.get("weekly_at") or 0) > 3 * 86400


def weekly_text(st: dict, now: float) -> str:
    rows = [r for r in measured(st) if float(r.get("publish") or 0) >= now - 10 * 86400]
    if not rows:
        return ""
    views = [int((r.get("d7") or r.get("d3") or {}).get("views") or 0) for r in rows]
    avps = [float((r.get("d7") or r.get("d3") or {}).get("avp") or 0) for r in rows]
    avps = [a for a in avps if a]
    lines = [f"📈 Kênh YouTube truyện bé — {len(rows)} video đo được tuần qua: TB {sum(views) // len(views)} lượt / video"
             + (f", xem TB {sum(avps) / len(avps):.1f}%".replace(".", ",") if avps else "")
             + f", {sum(1 for v in views if v >= 300)} video qua nhóm xem thử (≥ 300 lượt)."]
    order = sorted(zip(views, rows), key=lambda x: x[0], reverse=True)
    lines.append(f"Nhiều nhất: «{order[0][1].get('title', '')[:60]}» {order[0][0]} lượt (đăng {order[0][1].get('slot')}).")
    if len(order) > 1:
        lines.append(f"Ít nhất: «{order[-1][1].get('title', '')[:60]}» {order[-1][0]} lượt (đăng {order[-1][1].get('slot')}).")
    by_slot: dict[str, list[int]] = {}
    for v, r in order:
        by_slot.setdefault(str(r.get("slot") or "?"), []).append(v)
    lines.append("Theo giờ đăng: " + ", ".join(f"{k} TB {sum(v) // len(v)} ({len(v)} video)"
                                               for k, v in sorted(by_slot.items())) + ".")
    secs = sorted(dp[0] for r in rows
                  if (dp := drop_point((r.get("d7") or r.get("d3") or {}).get("retention") or [], float(r.get("dur") or 0))))
    if secs:
        lines.append(f"Người xem bỏ đi nhiều nhất quanh giây {secs[len(secs) // 2]:.0f} (trung vị).")
    mfk = [r for r in rows if r.get("mfk")]
    if mfk:
        lines.append(f"⚠️ {len(mfk)} video YouTube đang đặt «dành cho trẻ em».")
    lr = learn(st)
    if lr:
        top = sorted(((k, kind_bonus(k, lr)) for k in (lr.get("kinds") or {})), key=lambda x: x[1], reverse=True)
        if top:
            lines.append("Bot đang ưu tiên khi chọn ý truyện: " + ", ".join(f"«{k}» {b:+.1f}".replace(".", ",")
                                                                           for k, b in top[:3]) + ".")
        if mode() == "2":
            n = max(1, len(youtube._times(str(getattr(config, "KIDS_TIMES", "") or ""))))
            got = auto_slots(n, now, lr, youtube._times(str(getattr(config, "KIDS_YT_TIMES", "") or "")))
            if got:
                lines.append("Giờ đăng YouTube bot tự chọn: " + ", ".join(got) + ".")
        else:
            best_slot = max((lr.get("slots") or {}).items(), key=lambda kv: kv[1]["score"], default=None)
            if best_slot and best_slot[1]["n"] >= 3:
                lines.append(f"Giờ đăng tốt nhất tới giờ: {best_slot[0]} (TB {best_slot[1]['mean_views']} lượt, "
                             f"{best_slot[1]['n']} video). Muốn bot tự chọn giờ: Cài đặt → 🧸 → «Bot tự rút kinh nghiệm» = 2.")
    else:
        lines.append(f"Chưa đủ {MIN_LEARN} video đã đo để bot rút kinh nghiệm.")
    return "\n".join(lines)


# ---------------- vòng chạy ----------------

async def tick(now: float | None = None, session: aiohttp.ClientSession | None = None) -> str:
    if mode() == "0" or youtube.missing(CH) or _LOCK.locked():
        return ""
    async with _LOCK:
        from state import notify_admin
        now = time.time() if now is None else now
        own = session is None
        s = session or youtube._session()
        try:
            notes = await collect(now, s)
        finally:
            if own:
                await s.close()
        st = load_state()
        if weekly_due(st, now):
            txt = weekly_text(st, now)
            st["weekly_at"] = now
            save_state(st)
            if txt:
                notes.append(txt)
        for n in notes:
            await notify_admin(n)
        return f"{len(notes)} tin" if notes else ""


async def run_forever(every: float = 1800) -> None:
    await asyncio.sleep(300)
    while True:
        try:
            msg = await tick()
            if msg:
                logging.info("Số liệu YouTube: %s", msg)
        except Exception as e:
            logging.warning("Số liệu YouTube lỗi: %s", str(e)[:200])
        await asyncio.sleep(every)
