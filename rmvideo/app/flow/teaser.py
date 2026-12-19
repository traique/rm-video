"""Đoạn mở đầu: cảnh THÀNH PHẨM hấp dẫn nhất chiếu trước 2 giây kèm câu hook (AI xếp hạng các khung món đã xong, ưu
tiên khoảnh khắc có hành động; so với phần mở đầu gốc để không lặp).

Tách từ pipeline.py (Phase 4); pipeline.py còn là mặt tiền tương thích."""
import asyncio
import logging

import config
import cover as cover_mod
import scenes
from rmvideo.media import filtergraph


OPENS_NOW = 1.0         # khung đầu video gốc có món từ giây này trở về trước = video gốc đã mở ngay bằng thành phẩm
TRY_PICKS = 3           # thử tối đa chừng này khung thành phẩm (theo thứ hạng AI) tới khi có cảnh không lặp phần mở đầu


async def plan_teaser(inp: str, mode: str, title: str, src_dur: float, cuts: list, end: float,
                      dur: float | None = None) -> tuple:
    """Đoạn mở đầu (bản 29; 1.4.0: luôn mở bằng thành phẩm): AI chọn ảnh bìa và trong cùng lượt xếp hạng các khung MÓN
    ĐÃ XONG để mở đầu (ưu tiên cắn thử / kéo sợi / cắt đôi / rưới sốt). Chiếu trước 2 giây cảnh xếp cao nhất (cùng cảnh,
    không vắt qua chuyển cảnh; cảnh quá ngắn thì đứng hình), trừ khi video gốc đã mở NGAY bằng món (≤ OPENS_NOW giây) hay
    mọi cảnh thành phẩm đều là đúng cảnh phần mở đầu gốc đã chiếu. Thời gian theo video gốc; end: hết phần sẽ render (đã
    bỏ đoạn quảng cáo cuối); dur: độ dài đoạn mở đầu (1.4.1: vừa câu hook đã chọn trước, mặc định TEASER_DUR). Trả (đoạn mở đầu {"a", "dur", "still", "t", "cover"} | None, khung đẹp nhất | None, lý do
    không làm)."""
    a = scenes.analyzed(inp)
    m = await cover_mod.best_moment(inp, mode, title, src_dur, cuts, end, a["dir"] if a else None,
                                    a.get("times") if a else None, opening=True)
    if not m:
        return None, None, "không chọn được khung hình"
    if not m["ai"]:
        return None, m, ("cần key Gemini để AI xác nhận cảnh món đã xong" if not config.GEMINI_API_KEY
                         else "AI chọn ảnh lỗi")
    ranked = list(m.get("teaser_ts") or [])
    if not ranked:
        return None, m, "AI không thấy cảnh món đã xong rõ ràng"
    if 0 <= float(m.get("opens_at", -1.0)) <= OPENS_NOW:
        return None, m, "video gốc đã mở đầu ngay bằng món"
    win = cover_mod.opening_window(src_dur)
    picks = [t for t in ranked if t >= win]             # khung nằm ngay phần mở đầu gốc: chiếu trước là lặp
    if not picks:
        return None, m, "cảnh món đã xong chỉ có ở phần mở đầu video gốc"
    T, lead = float(dur or filtergraph.TEASER_DUR), filtergraph.TEASER_LEAD
    seen = (0.0, 0.0)
    for t in picks[:TRY_PICKS]:
        near = await scenes.cuts_near(inp, t - T - lead - 0.5, min(end, t + T + 0.5))
        known = {c for c in cuts if abs(c - t) <= T + lead + 1}
        start, still = filtergraph.teaser_window(t, sorted(set(near) | known), end, T, lead)
        # lưới an toàn không cần AI: phần mở đầu video gốc dùng lại ĐÚNG cảnh này (thường gặp: chiếu trước cảnh cuối) ->
        # chiếu thêm đoạn mở đầu sẽ lặp y hệt (video cá kèo 13/11/2026: giây 3.5 giống cảnh giây 209.5 tới 0.96)
        try:
            sim, at = await asyncio.to_thread(cover_mod.opening_repeat_sync, inp, start, T, win)
        except Exception as e:
            logging.info("Không so được phần mở đầu (%s)", str(e)[:100])
            sim, at = 0.0, 0.0
        logging.info("Đoạn mở đầu: thành phẩm giây %.1f (cảnh từ %.1fs), giống phần mở đầu gốc %.2f (giây %.1f)",
                     t, start, sim, at)
        if sim < cover_mod.REPEAT_SIM:
            return {"a": start, "dur": T, "still": still, "t": round(t, 3), "cover": round(float(m["t"]), 3)}, m, ""
        seen = (sim, at)
    return None, m, f"video gốc đã chiếu trước cảnh món ở giây {seen[1]:.0f}"


# ---------------- ⚡ reel ngắn (1.23.0): đoạn mở đầu nhiều cảnh ----------------

SHOT_MIN, SHOT_MAX = 0.8, 1.3      # giây mỗi cảnh thao tác (cảnh món xong nhận phần còn lại, luôn dài nhất)
OPEN_SKIP = 5.0                    # không lấy cảnh ở mấy giây đầu video gốc: vừa chiếu xong lại thấy ngay lần nữa
SHOT_APART = 3.0                   # hai cảnh thao tác cách nhau ít nhất chừng này (không lấy hai lần cùng một động tác)
DISH_LEAD = 0.3                    # cảnh món bắt đầu trước khung AI chọn chừng này


def _mot_mean(mot: list, a: float, b: float) -> float | None:
    """Chuyển động trung bình quãng [a, b] (mot: một số mỗi nửa giây, như rmvideo/app/flow/style.motion)."""
    xs = mot[int(a * 2): max(int(a * 2) + 1, int(b * 2 + 0.999))]
    return sum(xs) / len(xs) if xs else None


def multi_shots(tz: dict, steps: list, mot: list, cuts: list, end: float) -> list | None:
    """Đoạn mở đầu của reel thành 2-3 cảnh nối nhanh: 1-2 cảnh THAO TÁC NẤU (xào, chiên, lửa bùng) rồi mới tới cảnh
    món đã xong — người xem thấy cả động tác lẫn kết quả trong mấy giây đầu. Tổng độ dài giữ đúng tz["dur"] (mọi mốc
    lời / phụ đề đã tính theo đó).

    Cảnh thao tác: trong các bước «nấu» của AI đọc công thức (không có thì «sơ chế»), mỗi bước lấy quãng chuyển động
    mạnh nhất không vắt qua điểm chuyển cảnh; không đo được chuyển động thì lấy giữa bước. Thời gian theo video GỐC.
    Trả [{"a", "dur", "still"}, …] (cảnh món đứng cuối) hoặc None = giữ một cảnh như cũ."""
    T = float(tz.get("dur") or 0.0)
    n = 2 if T >= 3.0 else 1 if T >= 2.0 else 0
    if not n:
        return None
    d = round(max(SHOT_MIN, min(SHOT_MAX, T * (0.3 if n == 2 else 0.45))), 2)
    dish_a, dish_t = float(tz.get("a") or 0.0), float(tz.get("t") or 0.0)
    timed = [s for s in steps or [] if s.t0 >= 0 and s.t1 > s.t0]
    pool = [s for s in timed if s.kind == "cook"] or [s for s in timed if s.kind == "prep"]
    best: list = []                                   # (điểm, giây bắt đầu) — mỗi bước một ứng viên
    for st in pool:
        lo, hi = max(st.t0, OPEN_SKIP), min(st.t1, end - 0.2) - d
        cand = []
        k = 0
        while lo + k * 0.5 <= hi + 1e-6:
            s0 = round(lo + k * 0.5, 2)
            k += 1
            if any(s0 - 0.1 < c < s0 + d + 0.1 for c in cuts):          # vắt qua chuyển cảnh: nháy hình
                continue
            if s0 + d > dish_a - 1.0 and s0 < dish_a + T + 1.0:         # trùng cảnh món sẽ chiếu ngay sau
                continue
            m = _mot_mean(mot, s0, s0 + d) if mot else None
            cand.append((m if m is not None else -abs(s0 + d / 2 - (st.t0 + st.t1) / 2), s0))
        if cand:
            best.append(max(cand))
    picked: list = []
    for _, s0 in sorted(best, reverse=True):
        if len(picked) < n and all(abs(s0 - p) >= SHOT_APART for p in picked):
            picked.append(s0)
    if not picked:
        return None
    dish_d = round(T - len(picked) * d, 3)
    if tz.get("still"):
        dish = {"a": round(dish_a, 3), "dur": dish_d, "still": True}
    else:
        # cảnh món: phần của đoạn mở đầu cũ có khung AI chọn (đang cắn / rưới sốt), không ra ngoài quãng đã kiểm cùng cảnh
        dish = {"a": round(min(max(dish_t - DISH_LEAD, dish_a), dish_a + T - dish_d), 3), "dur": dish_d, "still": False}
    return [{"a": round(s0, 3), "dur": d, "still": False} for s0 in sorted(picked)] + [dish]
