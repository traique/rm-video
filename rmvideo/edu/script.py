"""(Botkeep) Gemini viết kịch bản theo kho mẫu cảnh, kiểm bằng ground.validate, viết lại tối đa RETRIES lần kèm lý do.

Cùng vòng viết / kiểm / viết lại như truyện bé (rmvideo/kids/llm.generate_story) nhưng gọi thẳng prompt_engine._call_gemini
(async) với EDU_GEMINI_MODEL (mặc định gemini-3.5-flash-lite: hạn mức free rộng). `ask` thay được trong test."""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Awaitable, Callable

import config
from rmvideo.edu import ground, prompts

RETRIES = 2
TIMEOUT = 150.0
Log = Callable[[str], None]
Ask = Callable[[str, dict, str], Awaitable[str]]        # (prompt, schema, label) -> JSON text


class ScriptRejected(RuntimeError):
    def __init__(self, msg: str, attempts: list[dict]):
        super().__init__(msg)
        self.attempts = attempts


def model() -> str:
    return (getattr(config, "EDU_GEMINI_MODEL", "") or config.GEMINI_MODEL or "gemini-3.5-flash-lite").strip()


async def ask_gemini(prompt: str, schema: dict, label: str, images: list | None = None, timeout: float = TIMEOUT) -> str:
    import prompt_engine
    if not config.GEMINI_API_KEY:
        raise RuntimeError("Chưa có GEMINI_API_KEY (Cài đặt → Tài khoản & API)")
    text = await prompt_engine._call_gemini(prompt, images=images, schema=schema, label=label, timeout=timeout, model=model())
    return text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)


def parse_json(text: str) -> dict:
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lower().startswith("json"):
            t = t[4:]
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b < 0:
        raise ValueError("không thấy JSON")
    return json.loads(t[a:b + 1])


async def write(lesson: dict, idea: dict, channel: dict, log: Log = logging.info, ask: Ask | None = None,
                seed: int = 0) -> tuple[dict, list[dict]]:
    """Kịch bản đã chuẩn hoá + nhật ký các lượt [{attempt, problems, secs, words}]. Đạt bộ kiểm thì trả ngay; hết lượt thì
    nhận bản ít lỗi nhất nếu không còn lỗi chặn (ground.blocking); còn thì ném ScriptRejected."""
    ask = ask or ask_gemini
    schema = prompts.gemini_schema(prompts.SCRIPT_SCHEMA, prompts.SCRIPT_ORDER)
    attempts: list[dict] = []
    feedback: list[str] | None = None
    previous: dict | None = None
    best: tuple[tuple[int, int], dict] | None = None
    for k in range(1 + RETRIES):
        t0 = time.time()
        raw = await ask(prompts.script_prompt(lesson, idea, channel, feedback, previous), schema, "Video học")
        try:
            parsed = parse_json(raw)
        except (ValueError, json.JSONDecodeError) as e:
            attempts.append({"attempt": k + 1, "problems": [f"JSON hỏng: {str(e)[:80]}"], "secs": round(time.time() - t0, 1)})
            feedback = ["trả về đúng JSON theo schema"]
            continue
        sc = ground.normalize(parsed)
        problems = ground.validate(sc, lesson)
        hard = ground.blocking(sc, lesson)
        words = sum(ground.word_count(s["narration"]) for s in sc["scenes"])
        attempts.append({"attempt": k + 1, "problems": problems, "blocking": hard, "secs": round(time.time() - t0, 1),
                         "words": words, "text": ground.script_text(sc)[:2000]})
        log(f"Video học: lượt {k + 1} {attempts[-1]['secs']}s, {len(sc['scenes'])} cảnh, {words} chữ"
            + (f", lỗi: {'; '.join(problems)[:300]}" if problems else ", đạt"))
        if not problems:
            return sc, attempts
        score = (len(hard), len(problems))
        if best is None or score < best[0]:
            best = (score, sc)
        feedback, previous = problems, sc
    if best is not None and not ground.blocking(best[1], lesson):
        soft = ground.validate(best[1], lesson)
        attempts[-1]["accepted_with"] = soft
        log("Video học: hết lượt, dùng bản ít lỗi nhất" + (f"; còn: {'; '.join(soft)[:200]}" if soft else ""))
        return best[1], attempts
    raise ScriptRejected("Kịch bản chưa đạt sau %d lượt: %s" % (1 + RETRIES, "; ".join(attempts[-1]["problems"])[:400]),
                         attempts)


def post_pack(script: dict, lesson: dict, channel: dict) -> tuple[str, str, str]:
    """(tiêu đề, mô tả, hashtag) cho bài đăng: mô tả có câu ghi nguồn sách; hashtag = của model + cố định của kênh."""
    title = (script.get("title") or lesson.get("title") or "").strip()
    credit = f"Nội dung bám theo SGK {lesson.get('book') or ''}, bài {lesson.get('no')}: {lesson.get('title') or ''}".strip()
    desc = (script.get("description") or "").strip()
    if "SGK" not in desc and "sách giáo khoa" not in desc.lower():
        desc = (desc + "\n" + credit).strip()
    tags: list[str] = []
    for h in list(script.get("hashtags") or []) + [t.strip().lstrip("#") for t in (channel.get("hashtags") or "").split(",")]:
        h = h.strip().lstrip("#")
        if h and h.lower() not in {t.lower() for t in tags}:
            tags.append(h)
    return title, desc, " ".join("#" + t for t in tags[:15])
