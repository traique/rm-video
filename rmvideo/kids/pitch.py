"""(Botkeep) Ý truyện bé: AI nghĩ nhiều ý, AI khác chọn ý hay nhất, rồi mới viết truyện (1.4.1).

Phản hồi 21/11 (job 7): truyện «chưa gây cấn, na ná nhau». Nguyên nhân là khuôn: mỗi khung trong data.json quy định từng cảnh
làm gì (thử ba lần, bạn giúp, cảnh 7 nói bài học), khung có khác nhau thì người xem vẫn nhận ra cùng một nhịp. Giờ khung chỉ
là MỘT gợi ý trong số các ý; độ đa dạng đến từ khâu chọn:
  1. Một lượt Gemini nghĩ N_PITCHES ý truyện khác kiểu nhau (bí ẩn, giải cứu, hài, đua giờ, hiểu lầm, phiêu lưu…) cho đúng
     nhân vật chính, bối cảnh, giá trị gợi ý, tránh ý / chi tiết của các truyện gần đây.
  2. Mã bỏ ý thiếu, quá dài, có từ cấm, trùng tiêu đề truyện cũ.
  3. Một lượt Gemini chấm từng ý (mở đầu có chuyện ngay, hồi hộp, bất ngờ bé không đoán được, dễ hiểu cho bé 3-6, khác các
     truyện gần đây) và chọn.
Ý đã chọn vào brief["pitch"]; prompts.user_prompt viết truyện theo ý đó, tự quyết diễn biến từng cảnh. Lỗi gì cũng trả None:
truyện viết theo ý gợi ý của khung như trước (không quy định từng cảnh).

1.8.0 (yêu cầu 30/11: «cốt truyện hấp dẫn, gây cấn hơn để giữ chân bé»): mỗi ý là MỘT câu hỏi mở (`question`, chính là câu
móc) với đáp án (`answer`) chỉ lộ ở cảnh 6-7 — bé xem tới cuối để biết đáp án — và một chỗ bé thấy manh mối trước nhân vật
(`peek`). Đáp án phải vẽ được (bốn bạn / đồ vật / thiên nhiên; ảnh không có con vật lạ). Ít nhất 2 ý thuộc kiểu có câu hỏi
mạnh (bí ẩn, đua giờ, hiểu lầm, giải cứu). Lượt chấm thêm tiêu chí câu hỏi giữ tới cuối và đáp án bất ngờ mà hợp lý."""
from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from typing import Any

from rmvideo.kids import story as story_mod
from rmvideo.kids import writer

N_PITCHES = 4
RECENT = story_mod.RECENT_IDEAS     # số truyện gần nhất đưa vào lời nhắc «đừng lặp ý» (1.5.3: 14 = một tuần, trước 6)
TIMEOUT = 60.0
KINDS = ("bí ẩn", "giải cứu", "hài", "đua giờ", "hiểu lầm", "phiêu lưu nhỏ", "tưởng tượng", "tình bạn", "khám phá")
QUESTION_KINDS = ("bí ẩn", "đua giờ", "hiểu lầm", "giải cứu")      # 1.8.0: kiểu có sẵn câu hỏi mạnh giữ bé tới cuối
# 1.12.0 (bài «3 nhà tù của Shorts» 30/11: video kẹt ~10k vì chỉ người đã thích chủ đề mới hiểu; video thoát được mở «cửa» cho
# người ngoài — một chuyện ai cũng gặp, vd «mẹ chơi Roblox»): mỗi ý chạm một chuyện MỌI bé / ba mẹ đều gặp ở nhà, để người
# lần đầu thấy kênh (không biết Đồi Cỏ Non) vẫn hiểu ngay câu hỏi. Tranh chỉ vẽ bốn bạn: người thân chỉ được NHẮC tới. Xoay
# vòng: cửa của DOOR_RECENT truyện gần nhất bị trừ DOOR_REPEAT điểm (tác giả bài viết: «cửa gia đình dùng lặp thành bức tường»).
DOORS = ("giờ đi ngủ", "đánh răng, tắm rửa", "giờ ăn, không chịu ăn rau", "ngày đầu đi học", "làm mất đồ chơi",
         "sinh nhật, món quà", "chờ tới lượt, chia đồ chơi", "sợ bóng tối, sợ sấm", "trời mưa không được ra chơi",
         "dọn dẹp đồ chơi", "đi lạc, tìm đường về", "làm quà tặng mẹ / bà (chỉ nhắc, không vẽ)", "có em bé mới",
         "bị ốm, uống thuốc")
DOOR_RECENT = 3
DOOR_REPEAT = 1.0
MOODS = tuple(__import__("rmvideo.kids.bgm", fromlist=["MOODS"]).MOODS)     # màu nhạc = kho nhạc bé (một nguồn)

PITCH_PROMPT = """Bạn là biên kịch truyện tranh hoạt hình ngắn cho bé 3-6 tuổi (video dọc ~50 giây, 8 cảnh, mỗi cảnh một bức tranh có 1-2 nhân vật trong bốn bạn). Bé lướt qua ngay nếu giây đầu không có chuyện, và chỉ xem tới cuối khi có một CÂU HỎI muốn biết đáp án. Nghĩ {n} Ý TRUYỆN thật khác nhau để chọn ra ý hay nhất.
Thế giới: {world}. Hồ sơ bốn bạn nhỏ (ý truyện phải nảy ra từ TÍNH CÁCH của nhân vật chính — rắc rối do mặt trái của bạn ấy gây ra hoặc đánh trúng điều bạn ấy sợ / muốn):
{cast}
Nhân vật chính: {main}. Bối cảnh: {setting}.
Giá trị nhẹ nhàng truyện gửi gắm (thể hiện qua việc nhân vật làm, không giảng): {lesson}.
Đồ vật / con vật / việc trong danh sách này: {things}.
Một hướng gợi ý (có thể dùng, đổi, hoặc bỏ hẳn): {seed}
Các truyện gần đây (KHÔNG lặp lại ý, rắc rối, đồ vật chính hay cách giải quyết của chúng):
{recent}
Nhiều người xem lần đầu thấy kênh, không biết {world} hay bốn bạn là ai: truyện phải mở «CỬA» cho họ — chạm một chuyện mọi bé / ba mẹ đều gặp ở nhà, nhìn câu hỏi là hiểu ngay.
Cửa vừa dùng gần đây (chọn cửa KHÁC): {recent_doors}
Yêu cầu mỗi ý:
- Mỗi ý một KIỂU khác nhau, chọn trong: {kinds}; ít nhất 2 ý thuộc: {question_kinds}.
- MỞ ĐẦU đã có chuyện xảy ra ngay (điều lạ, rắc rối, tiếng động bất ngờ), có lúc HỒI HỘP, và một BẤT NGỜ mà bé không đoán trước; kết vui hoặc ấm.
- "door": cửa vào cho người mới — chọn MỘT trong: {doors}; mỗi ý một cửa khác nhau. Người thân (mẹ, bà…) chỉ được NHẮC tới, không xuất hiện trong tranh.
- "question": CÂU HỎI bé thắc mắc từ giây đầu tới gần cuối (sẽ là câu nói đầu video), cụ thể, CHẠM cái cửa đã chọn: «Ai đã lấy bàn chải của Gấu Nâu ngay trước giờ đi ngủ?», «Mèo Cam có kịp gói xong quà sinh nhật trước khi mưa không?».
- "answer": đáp án BẤT NGỜ mà HỢP LÝ, chỉ lộ ở cảnh 6-7, giữa truyện có manh mối dẫn tới. Đáp án phải VẼ ĐƯỢC: một trong bốn bạn, một đồ vật, hay thời tiết / thiên nhiên (gió, mưa, quả rơi…) — KHÔNG thêm con vật hay người mới (tranh chỉ vẽ bốn bạn).
- "peek": một lúc BÉ THẤY manh mối trước nhân vật (cái đuôi ló sau bụi, dấu chân nhỏ…) — bé muốn hét lên nhắc nhân vật.
- Đơn giản, bé 3-6 tuổi hiểu được; an toàn (không bạo lực, không đáng sợ, không ai bị phạt).
- Không theo khuôn «thử ba lần, bạn tới giúp, nói bài học».
- "premise": 2-3 câu NGẮN tiếng Việt (tối đa 70 chữ) kể chuyện gì xảy ra ngay đầu, căng nhất ở đâu, bất ngờ gì, kết ra sao.
- "things": ĐÚNG 3 thứ chép nguyên văn từ danh sách đồ vật / con vật / việc ở trên mà ý này dùng TỰ NHIÊN (là thứ nhân vật cầm, thấy, làm trong chuyện; bé sẽ học tên tiếng Anh của chúng).
- "title": tiêu đề gây tò mò có tên {main}, không lộ kết.
- "mood": playful (vui nhộn) / curious (tò mò, hồi hộp nhẹ) / tender (ấm áp).
Trả về DUY NHẤT JSON: {{"pitches": [{{"kind": "...", "door": "...", "title": "...", "premise": "...", "question": "...", "answer": "...", "peek": "...", "mood": "...", "things": ["...", "...", "..."]}}]}}"""

JUDGE_PROMPT = """Bạn là biên tập viên kênh truyện hoạt hình cho bé có hàng triệu lượt xem. Ba mẹ và bé đang lướt video: chỉ dừng lại nếu ngay giây đầu có chuyện, và xem tới cuối nếu truyện hồi hộp, có bất ngờ. Chấm từng ý truyện 1-10:
(1) mở đầu có chuyện xảy ra ngay, và CÂU HỎI của truyện khiến muốn biết đáp án tới mức xem hết;
(2) câu hỏi được giữ tới gần cuối, giữa truyện mỗi cảnh thêm manh mối / đoán sai / chuyện tệ hơn; đáp án bất ngờ mà hợp lý, có chỗ bé thấy manh mối trước nhân vật (ý theo khuôn «thử ba lần, bạn giúp, rút bài học» tối đa 5 điểm);
(3) bé 3-6 tuổi hiểu được, kể vừa 8 cảnh, mỗi cảnh 1-2 nhân vật, đáp án vẽ được (không con vật / người mới);
(4) khác hẳn các truyện gần đây (cả kiểu đáp án): {recent}
(5) người LẦN ĐẦU thấy kênh (không biết thế giới truyện, không biết bốn bạn) nghe câu hỏi là hiểu và tò mò ngay, vì nó chạm một chuyện ai cũng gặp ở nhà (cửa); cửa trùng các truyện vừa đăng ({recent_doors}) thì trừ điểm;
(6) ý có ĐÚNG NGƯỜI không: rắc rối nảy từ tính cách / điều sợ / điều muốn của nhân vật chính (đổi sang bạn khác thì ý không còn hợp) — ý nào bạn nào đóng cũng được thì trừ điểm.
{items}
Trả về DUY NHẤT JSON: {{"scores": [{{"i": số ý, "score": điểm}}], "best": số ý tốt nhất}}"""

try:
    from pydantic import BaseModel

    class _Pitch(BaseModel):
        kind: str
        title: str
        premise: str
        mood: str = "playful"
        things: list[str] = []
        question: str = ""
        answer: str = ""
        peek: str = ""
        door: str = ""

    class PitchesOut(BaseModel):
        pitches: list[_Pitch]

    class _Score(BaseModel):
        i: int
        score: float

    class JudgeOut(BaseModel):
        scores: list[_Score]
        best: int
except Exception:                                        # pragma: no cover
    PitchesOut = JudgeOut = None  # type: ignore[assignment,misc]


def recent_lines(stories: Sequence[dict], n: int = RECENT) -> list[str]:
    """«Tiêu đề — ý» của n truyện gần nhất đã làm xong (bộ nhớ kids_auto) — story.recent_lines, lời nhắc viết cũng dùng."""
    return story_mod.recent_lines(stories, n)


def seed_text(brief: dict, data: dict) -> str:
    """Ý gợi ý của khung truyện đề đã bốc (điền tên nhân vật); không có khung thì «không có»."""
    return story_mod.plot_premise(brief, data) or "(không có)"


PREMISE_MAX = 120               # chữ; ý dài hơn là lỗi MỀM: chỉ loại khi còn ý khác đạt (job 3 ngày 24/11: 4/4 ý 98-110 chữ bị loại hết)
SOFT = ("ý ",)


def problems(p: dict, recent_titles: Sequence[str]) -> list[str]:
    why = []
    prem, title = p.get("premise", ""), p.get("title", "")
    if not 8 <= len(prem.split()) <= PREMISE_MAX:
        why.append(f"ý {len(prem.split())} chữ")
    if not 6 <= len(title) <= story_mod.TITLE_MAX:
        why.append("tiêu đề")
    low = f"{title} {prem}".lower()
    bad = [b for b in story_mod.BANNED if b in low]
    if bad:
        why.append("từ cấm " + ", ".join(bad))
    if title.strip().lower() in {t.strip().lower() for t in recent_titles}:
        why.append("trùng tiêu đề truyện cũ")
    if story_mod.NEW_BEING_RE.search(p.get("answer", "")):        # 1.8.0: tranh chỉ có bốn bạn, đáp án phải vẽ được
        why.append("đáp án là con vật / người mới (không vẽ được)")
    return why


def door_of(text: str) -> str:
    """Chữ «cửa» model trả -> đúng tên trong DOORS (khớp chữ đầu, bỏ dấu); không khớp thì giữ chữ model viết (≤ 40)."""
    import unicodedata

    def plain(x: str) -> str:
        x = unicodedata.normalize("NFD", (x or "").replace("đ", "d").replace("Đ", "D"))
        return "".join(c for c in x if unicodedata.category(c) != "Mn").lower().strip()
    t = plain(text)
    if not t:
        return ""
    for d in DOORS:
        head = plain(d.split(",")[0].split("/")[0].split("(")[0])
        if head and (head in t or t in plain(d)):
            return d
    return re.sub(r"\s+", " ", text).strip()[:40]


def recent_doors(stories: Sequence[dict], n: int = DOOR_RECENT) -> list[str]:
    """Cửa của n truyện gần nhất đã làm xong (mới trước), bỏ trống."""
    done = [s for s in stories if s.get("done_at")]
    return [str(s["door"]) for s in reversed(done[-n:]) if s.get("door")]


def _parse(raw: str) -> list[dict]:
    import prompt_engine
    out = []
    for x in prompt_engine.loads_lenient(raw).get("pitches") or []:
        if not isinstance(x, dict):
            continue
        p: dict[str, Any] = {k: story_mod.south_kids(re.sub(r"\s+", " ", str(x.get(k) or "")).strip().strip('"«»'))
                             for k in ("kind", "title", "premise", "question", "answer", "peek", "door")}
        p["door"] = door_of(p["door"])
        p["mood"] = str(x.get("mood") or "").strip().lower()
        if p["mood"] not in MOODS:
            p["mood"] = "playful"
        p["things"] = [re.sub(r"\s+", " ", str(t)).strip().strip('"«»') for t in (x.get("things") or [])
                       if str(t).strip()][:4]
        if p["premise"]:
            out.append(p)
    return out


async def _ask(prompt: str, schema: Any, models: Sequence[str]) -> str:
    """Gọi Gemini lần lượt theo danh sách model (model viết truyện trước, model dự phòng sau)."""
    import prompt_engine
    last: Exception | None = None
    order = [m for m in models if not writer.is_down(m)] or list(models)   # model vừa quá tải: bỏ qua (prompt_engine.BUSY_SECS)
    for m in order:
        try:
            return await prompt_engine.call_gemini(prompt, schema=schema, label="Ý truyện", timeout=TIMEOUT, model=m)
        except Exception as e:
            last = e
            if writer.model_busy(e):
                writer.mark_down(m)
            logging.warning("Ý truyện: %s lỗi (%s)", m or "model mặc định", writer.err_text(e))
    raise last or RuntimeError("không có model")


def extra_points(p: dict, insights: dict | None, used_doors: Sequence[str] = ()) -> float:
    """Điểm cộng / trừ thêm vào điểm chấm: số liệu kênh theo kiểu truyện + cửa (yt_insights), trừ cửa vừa dùng."""
    from rmvideo.app import yt_insights
    pts = 0.0
    if insights:
        pts += yt_insights.kind_bonus(p.get("kind", ""), insights) + yt_insights.door_bonus(p.get("door", ""), insights)
    if p.get("door") and p["door"] in used_doors:
        pts -= DOOR_REPEAT
    return round(pts, 2)


async def choose(brief: dict, data: dict, stories: Sequence[dict], models: Sequence[str] = ("",),
                 log: Any = logging.info, insights: dict | None = None) -> dict | None:
    """Nghĩ N_PITCHES ý truyện, chấm, trả ý thắng {"kind", "title", "premise", "mood", "score", "n"} hoặc None.
    insights (1.9.0, yt_insights.learn()): số liệu kênh YouTube — vài dòng kinh nghiệm vào lời nhắc nghĩ ý, và điểm chấm mỗi
    ý cộng/trừ theo kiểu truyện (yt_insights.kind_bonus, tối đa ±1,5) trước khi chọn."""
    chars = data["characters"]
    main = chars.get(brief.get("main", ""), {}).get("name_vi", "")
    lesson = story_mod.by_id(data["lessons"], brief.get("lesson", "")).get("vi", "") or "(tự chọn)"
    setting = story_mod.by_id(data["settings"], brief.get("setting", "")).get("vi", "")
    cast = story_mod.cast_text(chars)
    things = ", ".join(w["vi"] for w in story_mod.must_mention(brief, data)) or "(tự chọn)"
    recent = recent_lines(stories)
    avoid = [str(x) for x in brief.get("avoid") or [] if str(x).strip()]
    recent_txt = "\n".join(f"- {x}" for x in recent) or "- (chưa có)"
    if avoid:
        recent_txt += "\n- chi tiết đã dùng gần đây: " + ", ".join(avoid)
    models = [m for m in dict.fromkeys(models)] or [""]
    from rmvideo.app import yt_insights
    hints = yt_insights.pitch_hints(insights)
    extra = ("\nSố liệu kênh YouTube (kinh nghiệm thật, dùng để nghĩ ý hay hơn, không chép lại truyện cũ):\n"
             + "\n".join(f"- {h}" for h in hints)) if hints else ""
    used = recent_doors(stories)
    used_txt = ", ".join(used) or "(chưa có)"
    prompt = PITCH_PROMPT.format(n=N_PITCHES, world=data["world"]["name"], cast=cast, main=main, setting=setting,
                                 lesson=lesson, things=things, seed=seed_text(brief, data), recent=recent_txt,
                                 kinds=", ".join(KINDS), question_kinds=", ".join(QUESTION_KINDS),
                                 doors="; ".join(DOORS), recent_doors=used_txt)
    if extra:
        prompt = prompt.replace("Trả về DUY NHẤT JSON:", extra.strip() + "\nTrả về DUY NHẤT JSON:", 1)
    try:
        raw = await _ask(prompt, PitchesOut, models)
        pool = _parse(raw)
    except Exception as e:
        log(f"Ý truyện: AI nghĩ ý lỗi ({writer.err_text(e)}), viết theo ý gợi ý của khung")
        return None
    titles = [x.split(" — ")[0] for x in recent]                              # cho lượt chấm «khác các truyện gần đây»
    known = [str(s["title"]) for s in stories if s.get("title")] or titles      # trùng tiêu đề: so với CẢ bộ nhớ (1.5.3)
    ok, soft = [], []
    for p in pool:
        why = problems(p, known)
        log(f"Ý truyện ({p['kind']}){' LOẠI: ' + '; '.join(why) if why else ''}: {p['title']} — {p['premise'][:160]}")
        if not why:
            ok.append(p)
        elif all(w.startswith(SOFT) for w in why):
            soft.append(p)
    if not ok and soft:                            # mọi ý đều chỉ lỗi mềm (dài): vẫn dùng, còn hơn viết không có ý
        log(f"Ý truyện: {len(soft)} ý chỉ dài quá, vẫn chấm")
        ok = soft
    if not ok:
        return None
    best, scores = 0, {}
    if len(ok) >= 2:
        items = "\n".join(f"{k} | {p['kind']} | {p['title']} — {p['premise']}"
                          + (f" | câu hỏi: {p['question']} | đáp án: {p['answer']}" if p.get("question") else "")
                          + (f" | cửa: {p['door']}" if p.get("door") else "")
                          for k, p in enumerate(ok))
        try:
            import prompt_engine
            d = prompt_engine.loads_lenient(await _ask(JUDGE_PROMPT.format(recent="; ".join(titles) or "(chưa có)",
                                                                           items=items, recent_doors=used_txt),
                                                       JudgeOut, models))
        except Exception as e:
            log(f"Ý truyện: AI chấm lỗi ({writer.err_text(e)}), lấy ý đầu")
            d = {}
        for x in d.get("scores") or []:
            try:
                i = int(x["i"])
                if 0 <= i < len(ok):
                    scores[i] = float(x["score"])
            except (TypeError, ValueError, KeyError):
                continue
        try:
            best = int(d.get("best", -1))
        except (TypeError, ValueError):
            best = -1
        if scores and (not 0 <= best < len(ok) or scores.get(best, 0) < max(scores.values())):
            best = max(scores, key=lambda k: scores[k])
        if not 0 <= best < len(ok):
            best = 0
        if scores:
            # 1.9.0: kiểu truyện kênh xem nhiều / ít -> cộng / trừ điểm chấm; 1.12.0: cửa vào cũng vậy (door_bonus), cửa vừa
            # dùng ở DOOR_RECENT truyện gần nhất bị trừ DOOR_REPEAT (xoay vòng, không để một cửa thành bức tường)
            adj = {i: x + extra_points(ok[i], insights, used) for i, x in scores.items()}
            best = max(adj, key=lambda k: adj[k])
    p = dict(ok[best], score=scores.get(best), n=len(ok), bonus=extra_points(ok[best], insights, used))
    log(f"Ý truyện chọn ({p['kind']}{', cửa: ' + p['door'] if p.get('door') else ''}, "
        f"{p['score'] if p['score'] is not None else '?'} điểm): {p['title']}")
    return p
