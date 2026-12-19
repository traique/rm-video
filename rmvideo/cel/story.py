"""C2: Gemini viết truyện Mỹ ngôi thứ nhất (AITA / payback) thành KỊCH BẢN CẢNH JSON (kế hoạch mục 4) — AI chỉ chọn từ kho
(dàn nhân vật `data.json`, bối cảnh `sets.SETS` + MARKS, tư thế `human.POSES`, biểu cảm `cast.FACES`, cỡ cảnh, chuyển động
máy, chuyển cảnh); máy vẽ. Bộ kiểm bằng mã từ chối + bắt viết lại ≤ 2 lượt (3 nhà tù, mục 6): cảnh 1 cận mặt có đổi biểu
cảm, mỗi cảnh ≥ 1 beat, ≥ 1/4 cảnh có người khác phản ứng, không hai lia nhanh liền, không CTA, câu cuối gọi lại câu đầu,
không thương hiệu thật, mọi tên gọi phải có trong kho. Mỗi cảnh = một câu lời kể; thời lượng cảnh lấy từ âm thanh Kokoro
(C3) nên JSON không có giây — beat ghi theo phần trăm cảnh (`at` 0..1).

`build_shots(story, durs)` dịch JSON + thời lượng từng câu thành `Shot` của `shot.compose`. Xoay «cửa vào» (door) như kênh
bé: tránh 4 cửa vừa dùng, cộng điểm theo số liệu kênh (yt_insights.door_bonus), đổi người kể luân phiên."""
from __future__ import annotations

import json
import logging
import random
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from rmvideo.cel import vtags
from rmvideo.cel.camera import Cam, drift, push
from rmvideo.cel.cast import FACES, human
from rmvideo.cel.sets import SETS, info
from rmvideo.cel.shot import CharSpec, Shot

DATA_PATH = Path(__file__).with_name("data.json")
NARRATORS = ("dale", "maya")
SIZES = ("close_up", "medium", "wide")
MOVES = ("push_in", "pull_out", "drift_left", "drift_right")
TRANSITIONS = ("cut", "whip", "match")
WORDS_PER_SEC = 2.75                 # lời kể Mỹ bình thường; dùng để ước lượng thời lượng trước khi có âm thanh
MIN_LINES, MAX_LINES = 18, 34
MIN_WORDS, MAX_WORDS = 120, 240      # ≈ 45–85 giây
LINE_WORDS = (2, 12)                 # 1.19.0: 3 -> 2 («He refused.», «Zero days.» — câu chốt ngắn nhất là câu mạnh nhất)
DOOR_RECENT = 4
REWRITES = 2
LINE_SLACK = 2                       # sau lượt viết lại cuối: câu lệch độ dài ≤ chừng này từ vẫn nhận (1.17.2, job #48)
# Câu 1 «có con số / ngày»: chữ số, $, số viết bằng chữ, tháng, thứ (1.17.2: job #48 «Ninety-four dollars in pies» bị báo thiếu)
NUM_RE = re.compile(r"\d|\$|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
                    r"sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|"
                    r"thousand|million|dozen|half|first|second|third|fourth|fifth|tenth|"
                    r"january|february|march|april|june|july|august|september|october|november|december|"
                    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|christmas|thanksgiving|halloween)\b", re.I)
TIMEOUT = 150.0
TAIL = 0.25                          # giây nghỉ sau mỗi câu (cảnh dài hơn âm thanh chừng này); xem tails()
# 1.19.0 (job #56): nghỉ đều 0,25 s sau MỌI câu nghe như máy đọc danh sách. Người kể thật dừng lâu hơn sau câu hỏi, câu bỏ
# lửng, câu chốt ngắn và trước câu cuối; câu cuối dứt nhanh để video lặp lại.
PAUSE_LONG = 0.45                    # sau «...» / «—» (bỏ lửng)
PAUSE_MID = 0.40                     # sau câu hỏi, sau câu ≤ 4 từ (để câu chốt «ngấm»)
PAUSE_SETUP = 0.40                   # trước câu cuối
SHORT_LINE = 4
SHORT_MIN = 2                        # nhịp (lỗi nhỏ): ≥ chừng này câu ≤ SHORT_LINE từ
LONG_LINE, LONG_MIN = 9, 2           # ≥ 2 câu từ 9 từ
FLAT_RUN = 4                         # không quá 3 câu liền nhau lệch nhau ≤ 1 từ
QUOTE_RE = re.compile(r"[\"“”]")
WHIP_N = 5
CTA_RE = re.compile(r"\b(subscribe|like and|hit (the )?like|smash|comment below|follow (me|us|for)|thanks for watching|"
                    r"share this|link in (my )?bio|part (two|2)|stay tuned|let me know)\b", re.I)
BRANDS = ("walmart", "amazon", "target store", "costco", "starbucks", "mcdonald", "uber", "lyft", "tesla", "apple store",
          "google", "facebook", "tiktok", "instagram", "youtube", "chick-fil-a", "home depot", "lowe's", "best buy", "ikea",
          "wells fargo", "chase bank", "delta air", "united air", "southwest", "airbnb", "doordash", "venmo", "zelle")
_STOP = set("the a an and or but so i my me he she his her it its we our you your they them their was were is are be been to "
            "of in on at for with that this then than from by as not no do did had has have what when who how just one two "
            "him up out if get got".split())

TITLE_RE = re.compile(r"(\bso i\b|^how\b|\buntil\b|\bthen\b|\bnow\b|\bturns out\b|\bdidn.t know\b)", re.I)

# Tiếng hiệu ứng (1.18.0, tổng hợp bằng NumPy trong sfx.py — không tệp tải về): Gemini gắn cho vài cảnh, vang đúng nhịp
# (beat) đầu của cảnh; lia nhanh tự có «whoosh». Đa số cảnh im: tối đa SFX_MAX cảnh có tiếng.
SFX = ("none", "ding", "stamp", "thud", "pop", "paper", "cash")
SFX_MAX = 5

# Cụm «giọng AI» trong lời kể tiếng Anh (1.18.0, ý từ danh mục giọng máy của stickman-video-studio — MIT): (mẫu, cách sửa).
# «turns out» KHÔNG nằm đây: cách nói tự nhiên, tiêu đề cũng dùng (TITLE_RE).
AI_TELLS = [
    (r"\blittle did (i|he|she|we|they) know\b", "say what happened instead"),
    (r"\bfast[- ]forward\b", "give the time instead (\"Two weeks later\")"),
    (r"\bhere'?s the (thing|kicker|catch|twist|best part)\b", "cut the drumroll and say it"),
    (r"\b(plot twist|spoiler alert|wait for it|you won'?t believe|buckle up|grab (your |the )?popcorn)\b",
     "no hype filler"),
    (r"\blet'?s (dive|get into|just say)\b|\bdive (in|into)\b", "no presenter talk"),
    (r"\bin (a|this) (world|day and age)\b", "no essay opener"),
    (r"\b(a testament to|tapestry|delve|unwavering|navigate the|game[- ]changer|rollercoaster of)\b", "AI vocabulary"),
    (r"\b(moral of the story|lesson learned|and that'?s how|the lesson here)\b", "endings bite: no moral or lesson"),
    (r"\bnot only\b.*\bbut also\b", "say it straight"),
    (r"\b(moreover|furthermore|additionally|in conclusion|ultimately)\b", "essay word; spoken stories never use it"),
    (r"\bi couldn'?t believe my (eyes|ears)\b", "cliché: show the reaction instead"),
]
TELLS_TEXT = ('"little did I know", "fast forward", "here\'s the thing/kicker", "plot twist", "wait for it", '
              '"you won\'t believe", "buckle up", "let\'s dive in", "in a world where", "a testament to", "delve", '
              '"rollercoaster of", "moral of the story", "lesson learned", "and that\'s how", "not only... but also", '
              '"moreover", "furthermore", "ultimately", "I couldn\'t believe my eyes"')


# ------------------------------------------------------------------------------------------------------------ kho

_DATA: dict | None = None


def data() -> dict:
    global _DATA
    if _DATA is None:
        _DATA = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return _DATA


def doors() -> list[dict]:
    return list(data()["doors"])


def door_by_id(door: str) -> dict:
    for d in doors():
        if d["id"] == door:
            return d
    raise KeyError(door)


def available_doors() -> list[dict]:
    """Cửa có kẻ xấu trong dàn hiện có (cửa cần «guest» — cảnh sát, TSA, bạn cùng phòng, hẹn hò — chờ rig đồng phục)."""
    chars = data()["characters"]
    return [d for d in doors() if d["villain"] in chars]


def stand_poses() -> tuple[str, ...]:
    return human.STAND_POSES


def cast_text() -> str:
    out = []
    for key, c in data()["characters"].items():
        out.append(f"- {key} = {c['name']} ({c['role']}, {c['age']}): {c['job_en']}. Looks: {c['look_en']}. "
                   f"Personality: {c['personality_en']}. Wants: {c['want_en']}. Fears: {c['fear_en']}. "
                   f"Speech: {c['speech_en']}. Habits: {c['quirk_en']}.")
    return "\n".join(out)


def sets_text() -> str:
    out = []
    for name in SETS:
        si = info(name)
        marks = ", ".join(f"{k}{' (seated)' if m.sit else ''}" for k, m in si.marks.items())
        out.append(f"- {name}: {si.desc_en}. Marks: {marks}.")
    return "\n".join(out)


def places_text() -> str:
    """Nơi máy vẽ được (bước viết lời: truyện chỉ xảy ra ở đây, bước dựng cảnh mới chọn mark)."""
    return "\n".join(f"- {name}: {info(name).desc_en}" for name in SETS)


def cast_ids_text() -> str:
    return "; ".join(f"{k} = {c['name']} ({c['role']})" for k, c in data()["characters"].items())


# ------------------------------------------------------------------------------------------------------ lời nhắc

# 1.18.0 (ý từ stickman-video-studio, MIT): viết LỜI trước -> một lượt BIÊN TẬP VIÊN đọc lại như người xem lần đầu ->
# rồi mới DỰNG CẢNH cho đúng các câu đã chốt. Trước đây một lượt Gemini làm tất cả (lời + 18–34 cảnh + mark/pose/face):
# job #48 lượt đầu ra 0 câu / 27 lỗi và schema lồng nhau bị chê «too many states». Mỗi lượt giờ nhỏ, kiểm riêng.

HEAD = """You {what} a 60-second vertical cartoon Short for a US audience: a first-person "payback" story (AITA / malicious compliance / petty revenge tone), told by a recurring cast in the town of {world}.

WORLD RULES: {rules}

CAST (use these ids exactly; nobody else exists):
{cast}

THIS STORY:
- door (topic): {door_en}
- narrator: {narrator} (first person "I"); villain: {villain}; ally: sam (optional, 0-3 lines)
- the narration is spoken by one voice ({narrator}); other characters never speak, they REACT on screen; the narrator QUOTES them in short lines (He said, "Read your lease, buddy.")
"""

SHAPE = """- Line 1 drops into the crisis with a number, a price or a time from THIS story ({hook_example}). No greeting, no "so this happened". Never copy an example line.
- Then escalation (villain does something worse), the narrator keeps receipts / finds a rule / brings a witness, the turn, the payback by contract, paperwork, skill or witness (never violence, never illegal), the villain's face, and a LAST LINE that echoes the FIRST line's words (loop ending, so the video replays).
- The payback must COST the villain something beyond undoing what he did (a refund with interest, a fine, a credit, a public correction, everyone else he did it to gets it too), and the viewer hears in one line WHY he had to fold (what the rule, receipt or witness would have cost him).
- {min_lines}-{max_lines} narration lines, {min_words}-{max_words} words total, each line {lw0}-{lw1} words, plain spoken American English, specific numbers, dry humor, no swearing, no CTA (never say subscribe / like / comment / part 2 / thanks for watching), no real brands or companies, no ethnicity / religion / politics.
- titles: 3 options, ≤ 12 words, at least one in the shape "X — so I Y" or "How ..." or "... until ..."."""

CRAFT = """- A chain, not a list: between any two neighbouring lines you must be able to put "but", "so", "because" or "which meant" and it still reads right. If only "and then" fits, the second line is a list item: rewrite it or cut it.
- Concrete beats abstract: a person doing a thing with a number, a time, a price or an object ("$47 late fee", "7 a.m.", "page nine"). A number never stands alone: make it something you can picture.
- Let the villain win first and enjoy it; the turn lands around the middle (35-55% of the lines), then the payback uses the story's own numbers.
- Plant one detail early (a clause, a receipt, a habit, a camera) and pay it off at the end, changed.
- One short emotion beat right before the turn ("I just smiled.").
- Escalate in threes; land the biggest beat on the shortest line.
- RHYTHM (checked by code): mix short and long lines. At least {short_min} punch lines of {lw0}-{short} words ("He gave me zero.", "So I did."), at least 2 lines of 9+ words, never 4 lines in a row within one word of the same length, never three lines in a row with the same opening word. One sentence per line is fine, but two short sentences in one line ("Page nine. Sixty days' notice.") read like a person talking.
- Quote people: at least one short quoted line from the villain or Sam in the narrator's voice (He said, "That's just business, buddy."). A story with no quotes sounds like a police report.
- Every line is something an American would actually SAY out loud. No translated or written-English phrasing ("he laughed one dry ha" -> "he gave one dry laugh"; "opened my PDF lease" -> "pulled up my lease"). The cast notes (quirks, speech) are hints for what people do, not lines to paste.
- Places and time must be clear to someone who only hears the lines: when the scene moves (a phone call, a new room, "three days later") one line says so, and nobody is suddenly in a room the story never went to.
- VOICE (optional, makes the narrator sound human): you may put up to {max_tags} sound tags in the lines, from exactly this list: {tags}. Put a tag where a person telling this to a friend would really make that sound: a [sigh] before the bad news sinks in, a [chuckle] right before the payback, a [clear throat] before reading the fine print. At most one per line, never in line 1, never in two lines in a row. Tags are not words: never write "sighs" or "*laughs*".
- The last line bites: a consequence or a small twist that echoes line 1. Never a moral, a lesson or advice.
- Sound like a person telling it to a friend, not like an AI. Never use: {tells}."""

LINES_PROMPT = HEAD + """- do not reuse these recent titles / premises:
{recent}
{hints}
PLACES the renderer can draw (the story happens in 2-4 of them; never invent another place):
{places}

This step is WORDS ONLY: a later step stages the shots from your lines, so never describe pictures, camera or sounds.

STORY SHAPE (enforced by code):
{shape}

CRAFT (what keeps people watching to the end):
{craft}

JSON SHAPE (exact keys):
{{"title": "...", "titles": ["...", "...", "..."],
 "plan": "1-3 sentences: what the narrator wants, what goes wrong, the turn, the payback, the detail planted early that pays off",
 "narration": ["line 1", "line 2", "..."],
 "description": "...", "hashtags": ["...", "..."]}}

Return ONLY JSON matching the schema."""

EDIT_PROMPT = HEAD + """
YOUR ROLE NOW: script EDITOR, not the writer. Below is the writer's draft; the viewer hears only these lines.

STORY SHAPE (still enforced by code; your version must pass it too):
{shape}

CRAFT:
{craft}

DRAFT «{title}» (plan: {plan}):
{draft}

Work in this order:
1. Check the shape first: does line 1 promise the payback the story delivers? Does the turn land around the middle? Does a detail planted early pay off at the end? Is any line doing no job (decoration, an emotion nothing caused, a fact said twice)?
2. Read it aloud as a first-time American viewer and list every concrete issue in "problems" (one short item each, name the line numbers): a pair of lines where only "and then" fits; a vague line with no person, number or object; a late or missing turn; a planted detail that never pays off; a jump in place or time the listener can't follow (a phone call that turns into a face-to-face scene, a room the story never went to); the viewer never hears WHY the villain folds; the villain loses nothing beyond what he took; an ending that lectures or trails off; numbers that don't add up; AI-sounding filler; a phrase no American would say out loud; flat rhythm (lines all about the same length, no short punch lines, no quoted line).
3. Rewrite the whole narration to fix them. Keep what already works word for word (sound tags included); keep the characters, places and numbers unless they are wrong. You may merge, split, reorder, add or remove lines, but stay inside the line and word limits. Do not make it longer to explain more.
4. If the draft has no real problems, return it unchanged with "problems" empty; do not change lines just to change them.
5. Before answering, COUNT the words of every line you wrote and of every title: each line {lw0}-{lw1} words (a longer line becomes two lines, never one long one), each title at most 12 words. A version that breaks a limit is thrown away and the draft is used instead.

JSON SHAPE (exact keys):
{{"problems": ["..."], "title": "...", "titles": ["...", "...", "..."], "narration": ["line 1", "line 2", "..."]}}

Return ONLY JSON matching the schema."""

SHOTS_PROMPT = """You stage a 60-second vertical cartoon Short that is drawn by code: you do NOT describe pictures, you PICK from a catalog (characters, sets, marks, poses, faces, shot sizes, camera moves, transitions, sound effects) and the renderer draws it. Anything not in the catalog is rejected.

CAST (ids): {cast}
STORY: narrator {narrator} (speaks every line, first person); villain {villain}; ally sam (optional, 0-3 shots). Others never speak, they REACT (face + pose).
PLAN: {plan}

NARRATION (FINAL, do not change it). Return exactly ONE shot per line, in order (shot n ↔ line n); "[2 beats]" marks lines that need at least 2 beats. Tags like [sigh] / [chuckle] / [laugh] inside a line are sounds the narrator makes: give the narrator the matching face on that shot's first beat (sigh -> neutral or angry, chuckle / laugh -> smile, gasp -> surprised):
{lines}

CATALOG:
- sets and their marks (a mark is a named standing/seated spot; "seated" marks mean the character sits):
{sets}
- poses: {poses}
- faces: {faces}
- shot sizes: close_up (one face fills the frame; the FIRST character of the shot is the focus), medium, wide
- camera moves: {moves} (the camera never holds still)
- transition_out: cut | whip (fast pan, max 1 in 3 shots, never two in a row; it gets a whoosh sound automatically) | match (same pose/prop carries over)
- sfx: {sfx}. The sound plays exactly on the shot's FIRST beat, so put that beat where the sound belongs. ding = a realization, the clause or receipt found; stamp = paperwork lands (letter, contract, fine, signature); thud = bad news hits, the villain's face drops; pop = a small comic beat; paper = a paper slid, waved or flipped; cash = money changes hands. Most shots are silent ("none"): give a sound to at most {sfx_max} shots (2-4 is typical) at the hook, the turn, the payback and the villain's face.

SHOT RULES (checked by code):
- shot 1 is close_up on the narrator with a face change beat mid-line
- every shot has ≥ 1 beat (a pose or face change at `at` = 0..1 fraction of the line); lines marked [2 beats] have ≥ 2 beats
- at least 1 in 4 shots has a SECOND character reacting (a pose or face beat on the non-narrator)
- use 2-4 different sets that fit where the lines happen; keep consecutive shots in the same set when the story stays in one place
- every character in a shot stands/sits on a mark of THAT set; two characters never share a mark
- the villain should appear in ≥ 1/3 of the shots; vary sizes (roughly 40% close_up, 40% medium, 20% wide, at least one wide)

JSON SHAPE (exact keys, one object per line in the same order):
{{"shots": [{{"no": 1, "set": "<set>", "size": "close_up|medium|wide", "move": "<move>",
   "chars": [{{"id": "<cast id>", "mark": "<mark of that set>", "pose": "<pose>", "face": "<face>"}}],
   "beats": [{{"at": 0.5, "char": "<cast id>", "pose": "<pose, optional>", "face": "<face, optional>"}}],
   "transition_out": "cut|whip|match", "sfx": "none|<sfx>"}}]}}

Return ONLY JSON matching the schema."""

REWRITE = """Your previous answer was rejected by the automatic checker. Fix EVERY problem below and return the complete JSON again (same story, corrected):
{problems}"""


def _obj(props: dict, required: Sequence[str]) -> dict:
    return {"type": "object", "properties": props, "required": list(required), "propertyOrdering": list(props)}


def shot_schema() -> dict:
    """Một cảnh: bối cảnh, cỡ, máy, nhân vật trên mark, nhịp (beat), chuyển cảnh, tiếng hiệu ứng."""
    marks = sorted({k for name in SETS for k in info(name).marks})
    chars = list(data()["characters"])
    faces = [f for f in FACES if f != "blink"]
    char = _obj({"id": {"type": "string", "enum": chars}, "mark": {"type": "string", "enum": marks},
                 "pose": {"type": "string", "enum": list(stand_poses())}, "face": {"type": "string", "enum": faces}},
                ("id", "mark", "pose", "face"))
    beat = _obj({"at": {"type": "number"}, "char": {"type": "string", "enum": chars},
                 "pose": {"type": "string", "enum": list(stand_poses())}, "face": {"type": "string", "enum": faces}},
                ("at", "char"))
    return _obj({"no": {"type": "integer"}, "set": {"type": "string", "enum": list(SETS)},
                 "size": {"type": "string", "enum": list(SIZES)}, "move": {"type": "string", "enum": list(MOVES)},
                 "chars": {"type": "array", "items": char, "minItems": 1, "maxItems": 3},
                 "beats": {"type": "array", "items": beat, "minItems": 1, "maxItems": 4},
                 "transition_out": {"type": "string", "enum": list(TRANSITIONS)},
                 "sfx": {"type": "string", "enum": list(SFX)}},
                ("no", "set", "size", "move", "chars", "beats", "transition_out", "sfx"))


def _strings(lo: int | None = None, hi: int | None = None) -> dict:
    out: dict = {"type": "array", "items": {"type": "string"}}
    if lo is not None:
        out["minItems"] = lo
    if hi is not None:
        out["maxItems"] = hi
    return out


def lines_schema() -> dict:
    """Bước 1 (viết lời): không cảnh, không enum — schema nhỏ, Gemini hầu như không chê."""
    return _obj({"title": {"type": "string"}, "titles": _strings(3, 3), "plan": {"type": "string"},
                 "narration": _strings(MIN_LINES, MAX_LINES), "description": {"type": "string"}, "hashtags": _strings(None, 6)},
                ("title", "titles", "plan", "narration", "description", "hashtags"))


def edit_schema() -> dict:
    """Bước 2 (biên tập viên): vấn đề tìm thấy + bản viết lại."""
    return _obj({"problems": _strings(), "title": {"type": "string"}, "titles": _strings(3, 3),
                 "narration": _strings(MIN_LINES, MAX_LINES)}, ("problems", "title", "titles", "narration"))


def shots_schema() -> dict:
    """Bước 3 (dựng cảnh cho lời đã chốt): chỉ mảng cảnh."""
    return _obj({"shots": {"type": "array", "items": shot_schema(), "minItems": MIN_LINES, "maxItems": MAX_LINES}},
                ("shots",))


def schema() -> dict:
    """Cả kịch bản (story.json gửi Kaggle, tài liệu, test) — Gemini nhận từng phần qua lines/edit/shots_schema."""
    chars = list(data()["characters"])
    return _obj({"title": {"type": "string"}, "titles": _strings(3, 3), "door": {"type": "string"},
                 "narrator": {"type": "string", "enum": list(NARRATORS)}, "villain": {"type": "string", "enum": chars},
                 "plan": {"type": "string"}, "narration": _strings(MIN_LINES, MAX_LINES),
                 "shots": {"type": "array", "items": shot_schema(), "minItems": MIN_LINES, "maxItems": MAX_LINES},
                 "description": {"type": "string"}, "hashtags": _strings(None, 6)},
                ("title", "titles", "door", "narrator", "villain", "narration", "shots", "description", "hashtags"))


# ------------------------------------------------------------------------------------------------------- bộ kiểm

def words(s: str) -> list[str]:
    """Từ của câu đã bỏ thẻ biểu cảm ([sigh] không phải một từ)."""
    return re.findall(r"[A-Za-z0-9$'’]+", vtags.spoken(s))


def content_words(s: str) -> set[str]:
    return {w.lower().strip("'’") for w in words(s) if len(w) >= 3 and w.lower() not in _STOP}


def _loads(raw: str | dict) -> dict:
    import prompt_engine
    d = raw if isinstance(raw, dict) else prompt_engine.loads_lenient(raw)
    return d if isinstance(d, dict) else {}


def _clean(x: Any) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()


def _parse_lines(items: Any) -> list[str]:
    out = []
    for x in items or []:
        t = _clean(x.get("text") if isinstance(x, dict) else x)
        if t:
            out.append(t)
    return out


def _parse_shots(items: Any) -> list[dict]:
    out: list[dict] = []
    for x in items or []:
        if not isinstance(x, dict):
            continue
        chars = []
        for c in x.get("chars") or []:
            if isinstance(c, dict) and c.get("id"):
                chars.append({"id": str(c["id"]).lower(), "mark": str(c.get("mark") or ""), "pose": str(c.get("pose") or "rest"),
                              "face": str(c.get("face") or "neutral")})
        beats = []
        for b in x.get("beats") or []:
            if isinstance(b, dict) and b.get("char"):
                try:
                    at = float(b.get("at", 0.5))
                except (TypeError, ValueError):
                    at = 0.5
                beats.append({"at": min(0.95, max(0.05, at)), "char": str(b["char"]).lower(),
                              **({"pose": str(b["pose"])} if b.get("pose") else {}),
                              **({"face": str(b["face"])} if b.get("face") else {})})
        out.append({"no": len(out) + 1, "set": str(x.get("set") or ""), "size": str(x.get("size") or "medium"),
                    "move": str(x.get("move") or "push_in"), "chars": chars, "beats": beats,
                    "transition_out": str(x.get("transition_out") or "cut"),
                    "sfx": str(x.get("sfx") or "none").strip().lower() or "none"})
    return out


def _parse(raw: str | dict) -> dict:
    d = _loads(raw)
    st: dict[str, Any] = {
        "title": _clean(d.get("title")),
        "titles": [_clean(t) for t in (d.get("titles") or []) if _clean(t)],
        "door": str(d.get("door") or "").strip(),
        "narrator": str(d.get("narrator") or "").strip().lower(),
        "villain": str(d.get("villain") or "").strip().lower(),
        "plan": _clean(d.get("plan")),
        "narration": _parse_lines(d.get("narration")),
        "shots": _parse_shots(d.get("shots")),
        "description": str(d.get("description") or "").strip(),
        "hashtags": [str(h).strip().lstrip("#") for h in (d.get("hashtags") or []) if str(h).strip()][:6],
    }
    if st["title"] and st["title"] not in st["titles"]:
        st["titles"].insert(0, st["title"])
    if not st["title"] and st["titles"]:
        st["title"] = st["titles"][0]
    return st


def tells(line: str) -> list[tuple[str, str]]:
    """Cụm «giọng AI» trong một câu: [(cụm gặp, cách sửa)]."""
    out = []
    for pat, fix in AI_TELLS:
        m = re.search(pat, line, re.I)
        if m:
            out.append((m.group(0), fix))
    return out


def line_problems(st: dict, brief: dict | None = None) -> list[str]:
    """Lỗi phần LỜI (bước 1–2): số câu / từ, câu 1 có số, câu cuối gọi lại câu đầu, CTA, thương hiệu, giọng AI, tiêu đề;
    brief: {"door", "narrator", "villain"} bắt buộc khớp."""
    out: list[str] = []
    chars = data()["characters"]
    lines = st["narration"]
    n = len(lines)
    if not (MIN_LINES <= n <= MAX_LINES):
        out.append(f"narration must have {MIN_LINES}-{MAX_LINES} lines (got {n})")
    total = sum(len(words(line)) for line in lines)
    if not (MIN_WORDS <= total <= MAX_WORDS):
        out.append(f"total words must be {MIN_WORDS}-{MAX_WORDS} (got {total})")
    for i, line in enumerate(lines):
        k = len(words(line))
        if not (LINE_WORDS[0] <= k <= LINE_WORDS[1]):
            out.append(f"line {i + 1} must be {LINE_WORDS[0]}-{LINE_WORDS[1]} words (got {k}): «{line[:60]}»")
        if CTA_RE.search(line):
            out.append(f"line {i + 1} contains a call to action: «{line[:60]}»")
        low = line.lower()
        for br in BRANDS:
            if br in low:
                out.append(f"line {i + 1} names a real brand ({br}); use a generic word")
        for hit, fix in tells(line):
            out.append(f"line {i + 1} sounds AI-written («{hit}»): {fix}")
        bad = vtags.unknown(line)
        if bad:
            out.append(f"line {i + 1} has unknown sound tag(s) {bad}: use only {' '.join(f'[{t}]' for t in vtags.TAGS)}")
        if len(vtags.found(line)) > 1:
            out.append(f"line {i + 1} has more than one sound tag")
        if re.search(r"\*[a-z ]+\*|\((sighs|laughs|chuckles|coughs)\)", line, re.I):
            out.append(f"line {i + 1} writes a sound as text: use a [tag] instead")
    out += rhythm_problems(lines)
    if lines:
        if not NUM_RE.search(lines[0]):
            out.append("line 1 must contain a number, date or dollar amount")
        if re.match(r"^(so|okay|ok|hi|hey|hello|story time|this happened)\b", lines[0].strip(), re.I):
            out.append("line 1 must drop into the crisis, no greeting or 'so'")
        if n >= 2 and len(content_words(lines[0]) & content_words(lines[-1])) < 1:
            out.append("the last line must echo the first line's words (loop ending)")
        if vtags.found(lines[0]):
            out.append("line 1 must not have a sound tag (the hook starts on the first word)")
    if vtags.count(lines) > vtags.MAX_TAGS:
        out.append(f"at most {vtags.MAX_TAGS} sound tags in the whole story (got {vtags.count(lines)})")
    if brief:
        for key in ("door", "narrator", "villain"):
            if brief.get(key) and st.get(key) != brief[key]:
                out.append(f"{key} must be {brief[key]}")
    if st["narrator"] not in NARRATORS:
        out.append(f"narrator must be one of {NARRATORS}")
    if st["villain"] not in chars:
        out.append("villain must be a cast id")
    if not (3 <= len(st["titles"])):
        out.append("give 3 titles")
    for t in st["titles"][:3]:
        if len(words(t)) > 12:
            out.append(f"title longer than 12 words: «{t}»")
        if CTA_RE.search(t):
            out.append(f"title contains a call to action: «{t}»")
    if st["titles"] and not any(TITLE_RE.search(t) for t in st["titles"][:3]):
        out.append("at least one title must follow 'X — so I Y' / 'How ...' / '... until ...'")
    for br in BRANDS:
        if any(br in t.lower() for t in st["titles"]) or br in st["description"].lower():
            out.append(f"title/description names a real brand ({br})")
    return out


def rhythm_problems(lines: Sequence[str]) -> list[str]:
    """Nhịp lời kể (1.19.0, job #56: 20 câu đều 5–9 từ, không câu trích nào -> nghe như máy đọc danh sách). Mọi lỗi ở đây là
    lỗi nhỏ (is_minor): Gemini được xin sửa, còn sót thì truyện vẫn đi."""
    out: list[str] = []
    if len(lines) < 6:
        return out
    ks = [len(words(x)) for x in lines]
    if sum(1 for k in ks if k <= SHORT_LINE) < SHORT_MIN:
        out.append(f"rhythm: needs at least {SHORT_MIN} short punch lines of {LINE_WORDS[0]}-{SHORT_LINE} words")
    if sum(1 for k in ks if k >= LONG_LINE) < LONG_MIN:
        out.append(f"rhythm: needs at least {LONG_MIN} longer lines of {LONG_LINE}+ words")
    for i in range(len(ks) - FLAT_RUN + 1):
        run = ks[i:i + FLAT_RUN]
        if max(run) - min(run) <= 1:
            out.append(f"rhythm: lines {i + 1}-{i + FLAT_RUN} are all the same length ({min(run)}-{max(run)} words); "
                       f"break the pattern")
            break
    for i in range(len(lines) - 1):
        if vtags.found(lines[i]) and vtags.found(lines[i + 1]):
            out.append(f"rhythm: sound tags in two lines in a row (lines {i + 1}-{i + 2})")
            break
    if not any(QUOTE_RE.search(x) for x in lines):
        out.append("rhythm: quote someone at least once (He said, \"...\")")
    return out


def shot_problems(st: dict) -> list[str]:
    """Lỗi phần CẢNH (bước 3): một cảnh mỗi câu, mọi tên gọi có trong kho, nhịp, phản ứng, lia nhanh, cỡ, tiếng hiệu ứng."""
    out: list[str] = []
    chars = data()["characters"]
    lines = st["narration"]
    shots = st["shots"]
    n = len(lines)
    if len(shots) != n:
        out.append(f"exactly one shot per narration line: {n} lines but {len(shots)} shots")
    sets_used: set[str] = set()
    react = 0
    whips = 0
    sizes = {s: 0 for s in SIZES}
    villain_shots = 0
    prev_whip = False
    sfx_n = 0
    for i, sh in enumerate(shots):
        no = i + 1
        sfx = sh.get("sfx") or "none"
        if sfx not in SFX:
            out.append(f"shot {no}: sfx must be one of {SFX}")
        elif sfx != "none":
            sfx_n += 1
        if sh["set"] not in SETS:
            out.append(f"shot {no}: unknown set «{sh['set']}»")
            continue
        sets_used.add(sh["set"])
        si = info(sh["set"])
        if sh["size"] not in SIZES:
            out.append(f"shot {no}: size must be one of {SIZES}")
        else:
            sizes[sh["size"]] += 1
        if sh["move"] not in MOVES:
            out.append(f"shot {no}: move must be one of {MOVES}")
        if sh["transition_out"] not in TRANSITIONS:
            out.append(f"shot {no}: transition_out must be one of {TRANSITIONS}")
        if not sh["chars"]:
            out.append(f"shot {no}: needs at least one character")
            continue
        ids = [c["id"] for c in sh["chars"]]
        marks_used: list[str] = []
        for c in sh["chars"]:
            if c["id"] not in chars:
                out.append(f"shot {no}: unknown character «{c['id']}»")
            if c["mark"] not in si.marks:
                out.append(f"shot {no}: mark «{c['mark']}» is not in set {sh['set']} (marks: {', '.join(si.marks)})")
            elif c["mark"] in marks_used:
                out.append(f"shot {no}: two characters on mark «{c['mark']}»")
            marks_used.append(c["mark"])
            if c["pose"] not in stand_poses():
                out.append(f"shot {no}: unknown pose «{c['pose']}»")
            if c["face"] not in FACES or c["face"] == "blink":
                out.append(f"shot {no}: unknown face «{c['face']}»")
        if len(set(ids)) != len(ids):
            out.append(f"shot {no}: a character appears twice")
        if st["villain"] in ids:
            villain_shots += 1
        if i == 0:
            if sh["size"] != "close_up" or ids[0] != st["narrator"]:
                out.append("shot 1 must be close_up with the narrator as the first (focus) character")
            if not any(b.get("face") and b["char"] == st["narrator"] for b in sh["beats"]):
                out.append("shot 1 needs a face-change beat on the narrator")
        nb = 0
        for b in sh["beats"]:
            if b["char"] not in ids:
                out.append(f"shot {no}: beat for «{b['char']}» who is not in the shot")
                continue
            if not (b.get("pose") or b.get("face")):
                out.append(f"shot {no}: a beat needs a pose or a face")
                continue
            if b.get("pose") and b["pose"] not in stand_poses():
                out.append(f"shot {no}: unknown beat pose «{b['pose']}»")
            if b.get("face") and (b["face"] not in FACES or b["face"] == "blink"):
                out.append(f"shot {no}: unknown beat face «{b['face']}»")
            nb += 1
        need = beats_needed(lines[i]) if i < len(lines) else 1
        if nb < need:
            out.append(f"shot {no}: needs ≥ {need} beat(s) (pose or face change), got {nb}")
        if len(ids) >= 2 and any(b["char"] != st["narrator"] for b in sh["beats"]):
            react += 1
        if sh["transition_out"] == "whip":
            whips += 1
            if prev_whip:
                out.append(f"shot {no}: two whip transitions in a row")
            prev_whip = True
        else:
            prev_whip = False
    if shots:
        if react * 4 < len(shots):
            out.append(f"at least 1 in 4 shots must have a second character reacting with a beat (got {react}/{len(shots)})")
        if whips * 3 > len(shots):
            out.append(f"too many whip transitions ({whips}); at most 1 in 3 shots")
        if villain_shots * 3 < len(shots):
            out.append(f"the villain ({st['villain']}) must appear in at least 1/3 of the shots (got {villain_shots}/{len(shots)})")
        if not (2 <= len(sets_used) <= 4):
            out.append(f"use 2-4 different sets (got {len(sets_used)}: {', '.join(sorted(sets_used))})")
        if sizes["close_up"] * 4 < len(shots):
            out.append(f"at least 1/4 of the shots should be close_up (got {sizes['close_up']})")
        if sizes["wide"] == 0:
            out.append("use at least one wide shot")
        if sfx_n > SFX_MAX:
            out.append(f"too many sound effects ({sfx_n}); most shots are silent, at most {SFX_MAX} shots get an sfx")
    return out


def beats_needed(line: str) -> int:
    return 2 if len(words(line)) >= 7 else 1


def problems(st: dict, brief: dict | None = None) -> list[str]:
    """Danh sách lỗi cả kịch bản (rỗng = đạt): lời + cảnh. Job Kaggle kiểm lại bằng hàm này trước khi dựng."""
    return line_problems(st, brief) + shot_problems(st)


# ------------------------------------------------------------------------------------------------- xoay cửa / brief

def recent_doors(stories: Sequence[dict], n: int = DOOR_RECENT) -> list[str]:
    done = [s for s in stories if s.get("door")]
    return [str(s["door"]) for s in reversed(done[-n:])]


def recent_lines(stories: Sequence[dict], n: int = 14) -> list[str]:
    out = []
    for s in list(stories)[-n:]:
        if s.get("title"):
            out.append(f"{s['title']}" + (f" — {s['premise']}" if s.get("premise") else ""))
    return out


Bonus = Callable[[str], float]


def pick_door(stories: Sequence[dict], bonus: Bonus | None = None, rnd: random.Random | None = None) -> dict:
    """Cửa kế tiếp: không trùng DOOR_RECENT cửa vừa dùng, cộng điểm số liệu kênh (bonus(cửa) — Botkeep đưa
    yt_insights.door_bonus vào; tệp này chạy cả trên Kaggle nên không import yt_insights), còn lại ngẫu nhiên."""
    rnd = rnd or random.Random()
    used = recent_doors(stories)
    pool = available_doors()
    best, best_pts = pool[0], -1e9
    for d in pool:
        pts = (bonus(d["id"]) if bonus else 0.0) + rnd.random()
        if d["id"] in used:
            pts -= 3.0 * (DOOR_RECENT - used.index(d["id"]))
        if pts > best_pts:
            best, best_pts = d, pts
    return best


def brief_for(stories: Sequence[dict], bonus: Bonus | None = None, rnd: random.Random | None = None,
              door: str = "") -> dict:
    """{"door", "narrator", "villain", "door_en"}: cửa xoay vòng, người kể luân phiên trong cửa đó, kẻ xấu theo cửa."""
    rnd = rnd or random.Random()
    d = door_by_id(door) if door else pick_door(stories, bonus, rnd)
    last = next((s.get("narrator") for s in reversed(list(stories)) if s.get("narrator")), None)
    cands = [n for n in d["narrators"] if n != last] or list(d["narrators"])
    return {"door": d["id"], "door_en": d["en"], "narrator": rnd.choice(cands), "villain": d["villain"]}


def _head(brief: dict, what: str) -> dict:
    return {"what": what, "world": data()["world"]["name"], "rules": data()["world"]["rules_en"], "cast": cast_text(),
            "door": brief["door"], "door_en": brief.get("door_en") or door_by_id(brief["door"])["en"],
            "narrator": brief["narrator"], "villain": brief["villain"],
            "shape": SHAPE.format(min_lines=MIN_LINES, max_lines=MAX_LINES, min_words=MIN_WORDS, max_words=MAX_WORDS,
                                  lw0=LINE_WORDS[0], lw1=LINE_WORDS[1], hook_example=hook_example(brief["door"])),
            "craft": CRAFT.format(tells=TELLS_TEXT, short_min=SHORT_MIN, lw0=LINE_WORDS[0], short=SHORT_LINE,
                                  max_tags=vtags.MAX_TAGS, tags=" ".join(f"[{t}]" for t in vtags.TAGS))}


# 1.19.0 (job #56): lời nhắc có MỘT câu mẫu mở đầu («My landlord raised my rent $400 the day I got laid off.») và Gemini chép
# gần nguyên văn cho truyện chủ nhà («My landlord raised my rent $400 on Tuesday.») -> mọi truyện cùng cửa sẽ mở y hệt. Giờ
# mẫu lấy từ một cửa KHÁC cửa đang viết, chỉ để chỉ dáng câu.
HOOK_EXAMPLES = {
    "landlord_rent": "My landlord raised my rent $400 the day I got laid off.",
    "boss_hr": "My boss docked me eight hours for a dentist appointment he approved.",
    "hoa_neighbor": "The HOA fined me $250 because my grass was half an inch too tall.",
    "karen_customer": "A woman threw a $3 coupon at me and asked for my manager's manager.",
    "tips_restaurant": "A table of twelve tipped me a dollar and a Bible tract.",
    "used_car": "The dealer added $1,900 in fees after I signed.",
    "wedding": "My cousin charged her wedding guests $150 a plate. I was a bridesmaid.",
}


def hook_example(door: str, rnd: random.Random | None = None) -> str:
    return (rnd or random.Random()).choice([v for k, v in HOOK_EXAMPLES.items() if k != door])


def prompt_for(brief: dict, stories: Sequence[dict] = (), hints: Sequence[str] = ()) -> str:
    """Bước 1: lời nhắc viết LỜI."""
    recent = "\n".join(f"- {x}" for x in recent_lines(stories)) or "- (none yet)"
    hint_txt = ("\nWhat the channel's own YouTube numbers say (use to pick stronger ideas, do not copy old stories):\n"
                + "\n".join(f"- {h}" for h in hints) + "\n") if hints else ""
    return LINES_PROMPT.format(**_head(brief, "write the NARRATION for"), recent=recent, hints=hint_txt, places=places_text())


def numbered(lines: Sequence[str], beats: bool = False) -> str:
    return "\n".join(f"{i + 1}. {x}" + (" [2 beats]" if beats and beats_needed(x) > 1 else "") for i, x in enumerate(lines))


def edit_prompt_for(st: dict, brief: dict) -> str:
    """Bước 2: lời nhắc biên tập viên (bản nháp đã qua bộ kiểm lời)."""
    return EDIT_PROMPT.format(**_head(brief, "edit the narration of"), title=st["title"], plan=st.get("plan") or "-",
                              draft=numbered(st["narration"]), lw0=LINE_WORDS[0], lw1=LINE_WORDS[1])


def shots_prompt_for(st: dict) -> str:
    """Bước 3: lời nhắc dựng cảnh cho lời đã chốt."""
    return SHOTS_PROMPT.format(cast=cast_ids_text(), narrator=st["narrator"], villain=st["villain"], plan=st.get("plan") or "-",
                               lines=numbered(st["narration"], beats=True), sets=sets_text(), poses=", ".join(stand_poses()),
                               faces=", ".join(f for f in FACES if f != "blink"), moves=" | ".join(MOVES),
                               sfx=" | ".join(SFX), sfx_max=SFX_MAX)


GEMINI_DROP = ("minItems", "maxItems", "minimum", "maximum")


def gemini_schema(sch: dict | None = None) -> dict:
    """Schema gửi Gemini (mặc định cả kịch bản; write() gửi lines / edit / shots_schema): đã lọc khoá Gemini không nhận,
    thứ tự trường đúng như khai. 1.17.2: bỏ giới hạn độ dài mảng (GEMINI_DROP) — job #48 (04/12) Gemini từ chối «The
    specified schema produces a constraint that has too many states»: 18–34 cảnh, mỗi cảnh 1–3 nhân vật + 1–4 nhịp đều có
    enum, mảng có giới hạn bị nhân bản theo từng độ dài. Số câu / cảnh / nhân vật vẫn do bộ kiểm và lời nhắc lo."""
    from rmvideo.kids import writer
    sch = sch or schema()
    return writer.gemini_schema(sch, order=tuple(sch["properties"]), drop=GEMINI_DROP)


async def _ask(prompt: str, models: Sequence[str], log: Callable[[str], None], sch: dict | None = None,
               label: str = "Truyện cel") -> str:
    """Gọi Gemini lần lượt theo danh sách model (như kids.pitch._ask): model quá tải thì sang model sau."""
    import prompt_engine

    from rmvideo.kids import writer
    last: Exception | None = None
    order = [m for m in models if not writer.is_down(m)] or list(models)
    for m in order:
        try:
            out = await prompt_engine.call_gemini(prompt, schema=gemini_schema(sch), label=label, timeout=TIMEOUT, model=m)
            return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        except Exception as e:
            last = e
            if writer.model_busy(e):
                writer.mark_down(m)
            log(f"{label}: {m or 'model mặc định'} lỗi ({writer.err_text(e)})")
    raise last or RuntimeError("không có model")


_LEN_ERR = re.compile(r"^line \d+ must be \d+-\d+ words \(got (\d+)\)")
_TELL_ERR = re.compile(r"^line \d+ sounds AI-written")
_LOOP_ERR = "the last line must echo the first line's words"


def is_minor(err: str) -> bool:
    """Lỗi nhỏ chấp nhận được ở lượt cuối: một câu dài / ngắn hơn giới hạn tối đa LINE_SLACK từ (job #48: 13 / 12 từ),
    một cụm «giọng AI» còn sót (1.18.0), câu cuối không gọi lại câu đầu (1.18.3, job #52: lượt 3 chỉ còn lỗi này mà
    bỏ cả truyện), hoặc nhịp chưa đạt (1.19.0: rhythm_problems) — truyện kém đi chút ít nhưng vẫn kể trọn, không đáng bỏ."""
    if _TELL_ERR.match(err) or err.startswith(_LOOP_ERR) or err.startswith("rhythm:"):
        return True
    m = _LEN_ERR.match(err)
    return m is not None and LINE_WORDS[0] - LINE_SLACK <= int(m.group(1)) <= LINE_WORDS[1] + LINE_SLACK


def _accept(st: dict, errs: list[str], what: str, log: Callable[[str], None]) -> dict:
    """Sau lượt viết lại cuối: còn lỗi nhỏ thì nhận (ghi st["minor"]), còn lỗi thật thì ném RuntimeError."""
    if errs and all(is_minor(e) for e in errs):            # vd câu lệch độ dài 1–2 từ: nhận, không bỏ cả truyện
        log(f"{what}: nhận bản dù còn {len(errs)} lỗi nhỏ: {'; '.join(errs[:3])}")
        st["minor"] = list(st.get("minor") or []) + errs
    elif errs:
        raise RuntimeError(f"{what.lower()} không đạt sau viết lại: " + "; ".join(errs[:6]))
    return st


async def _turns(prompt: str, sch: dict, models: Sequence[str], log: Callable[[str], None], label: str,
                 parse: Callable[[str], dict], check: Callable[[dict], list[str]], show: Callable[[dict], str],
                 keep: Callable[[dict], dict]) -> tuple[dict, list[str]]:
    """Gọi + kiểm + viết lại ≤ REWRITES lượt. keep(st): phần gửi lại làm «PREVIOUS ATTEMPT». Trả (bản TỐT NHẤT, lỗi của
    nó): ít lỗi thật (không is_minor) nhất, rồi ít lỗi nhất; hoà thì giữ lượt trước. 1.18.3 (job #52): lượt 2 chỉ còn một câu
    13 từ (lỗi nhỏ, nhận được) nhưng lượt 3 sửa câu đó lại làm mất câu kết gọi lại câu đầu — trước đây chỉ xét lượt cuối nên
    bỏ cả truyện. Lượt viết lại gọi Gemini lỗi (503, JSON hỏng) thì dừng, dùng bản tốt nhất đã có."""
    def rank(e: list[str]) -> tuple[int, int]:
        return sum(1 for x in e if not is_minor(x)), len(e)
    base = prompt
    best: tuple[dict, list[str]] | None = None
    best_turn = 0
    for turn in range(REWRITES + 1):
        try:
            st = parse(await _ask(prompt, models, log, sch, label))
        except Exception as e:
            if best is None:
                raise
            log(f"{label} lượt {turn + 1}: lỗi gọi Gemini ({str(e)[:120]}), dùng bản lượt {best_turn}")
            break
        errs = check(st)
        log(f"{label} lượt {turn + 1}: {show(st)}" + (f", {len(errs)} lỗi: {'; '.join(errs[:4])}" if errs else ", đạt"))
        if best is None or rank(errs) < rank(best[1]):
            best, best_turn = (st, errs), turn + 1
        if not errs:
            break
        prompt = base + "\n\nPREVIOUS ATTEMPT:\n" + json.dumps(keep(st), ensure_ascii=False) + "\n\n" \
            + REWRITE.format(problems="\n".join(f"- {e}" for e in errs[:25]))
    else:                                                   # lượt nào cũng còn lỗi
        if best is not None and best_turn != REWRITES + 1:
            log(f"{label}: dùng bản lượt {best_turn} ({len(best[1])} lỗi, {rank(best[1])[0]} lỗi thật) — "
                f"các lượt sau không tốt hơn")
    assert best is not None
    return best


def _show_lines(st: dict) -> str:
    return f"«{st['title'][:70]}» {len(st['narration'])} câu / {sum(len(words(x)) for x in st['narration'])} từ"


def _lines_part(st: dict) -> dict:
    return {k: st.get(k) for k in ("title", "titles", "plan", "narration", "description", "hashtags")}


async def write_lines(brief: dict, models: Sequence[str], stories: Sequence[dict] = (), hints: Sequence[str] = (),
                      log: Callable[[str], None] = logging.info) -> dict:
    """Bước 1: Gemini chỉ viết LỜI (+ dàn ý, tiêu đề, mô tả); cửa / người kể / kẻ xấu lấy thẳng từ brief."""
    def parse(raw: str) -> dict:
        return {**_parse(raw), "door": brief["door"], "narrator": brief["narrator"], "villain": brief["villain"], "shots": []}
    st, errs = await _turns(prompt_for(brief, stories, hints), lines_schema(), models, log, "Lời kể cel", parse,
                            lambda s: line_problems(s, brief), _show_lines, _lines_part)
    return _accept(st, errs, "Lời kể cel", log)


_TITLE_ERR = re.compile(r"^(title|give 3 titles|at least one title)")
EDIT_TURNS = 2             # bản sửa + một lượt sửa lỗi bộ kiểm (1.18.1)


async def edit_lines(st: dict, brief: dict, models: Sequence[str], log: Callable[[str], None] = logging.info) -> dict:
    """Bước 2: biên tập viên đọc bản nháp như người xem lần đầu, ghi vấn đề rồi viết lại. Bản sửa phải qua bộ kiểm lời
    (không lỗi thật, không nhiều lỗi nhỏ hơn bản nháp); không thì GIỮ bản nháp — lượt này không bao giờ làm hỏng truyện.
    1.18.1 (job #49, #50): tiêu đề mới hỏng (> 12 từ) thì vẫn nhận lời đã sửa với tiêu đề nháp; lời sửa còn lỗi (câu 13–15
    từ) thì gửi lại biên tập viên MỘT lượt kèm lỗi, trước đây bỏ cả bản sửa ngay."""
    base = edit_prompt_for(st, brief)
    prompt = base
    found: list[str] = []
    errs: list[str] = []
    for turn in range(EDIT_TURNS):
        try:
            raw = await _ask(prompt, models, log, edit_schema(), "Biên tập cel")
        except Exception as e:
            log(f"Biên tập cel: lỗi gọi Gemini ({str(e)[:160]}), giữ bản nháp")
            return st
        d = _loads(raw)
        found = found or [_clean(x) for x in (d.get("problems") or []) if _clean(x)]     # lượt sửa lỗi: giữ nhận xét đầu
        ed = {**st, **{k: v for k, v in _parse(d).items() if k in ("title", "titles", "narration")}}
        if not ed["narration"]:
            log("Biên tập cel: không trả lời kể, giữ bản nháp")
            return st
        if not ed["titles"]:
            ed["title"], ed["titles"] = st["title"], st["titles"]
        errs = line_problems(ed, brief)
        bad_titles = [e for e in errs if _TITLE_ERR.match(e)]
        if bad_titles:                                     # tiêu đề nháp đã qua bộ kiểm: giữ nó, vẫn xét lời đã sửa
            log(f"Biên tập cel: tiêu đề mới không đạt ({'; '.join(bad_titles[:2])}), giữ tiêu đề nháp")
            ed["title"], ed["titles"] = st["title"], st["titles"]
            errs = line_problems(ed, brief)
        old = len(st.get("minor") or [])
        if not [e for e in errs if not is_minor(e)] and len(errs) <= old:
            changed = sum(1 for a, b in zip(ed["narration"], st["narration"]) if a != b) + abs(len(ed["narration"]) - len(st["narration"]))
            log(f"Biên tập cel: {len(found)} vấn đề" + (f" ({'; '.join(found[:3])})" if found else "")
                + f", sửa {changed} câu" + (f" (lượt {turn + 1})" if turn else "") + f" — {_show_lines(ed)}")
            ed["edit_notes"] = found[:12]
            ed["minor"] = errs
            if not errs:
                ed.pop("minor")
            return ed
        if turn + 1 < EDIT_TURNS:
            log(f"Biên tập cel: bản sửa còn {len(errs)} lỗi ({'; '.join(errs[:3])}), gửi lại biên tập viên")
            prev = {"problems": found, "title": ed["title"], "titles": ed["titles"], "narration": ed["narration"]}
            prompt = base + "\n\nPREVIOUS ATTEMPT:\n" + json.dumps(prev, ensure_ascii=False) + "\n\n" \
                + REWRITE.format(problems="\n".join(f"- {e}" for e in errs[:25]))
    log(f"Biên tập cel: bản sửa không qua bộ kiểm ({'; '.join(errs[:3])}), giữ bản nháp")
    return st


def trim_sfx(shots: list[dict], keep: int = SFX_MAX) -> list[int]:
    """Gemini gắn tiếng cho quá `keep` cảnh (job #49: 7, #50: 9): giữ `keep` tiếng rải đều, luôn giữ tiếng đầu và cuối
    (móc mở đầu, mặt kẻ xấu cuối truyện), các cảnh khác thành «none» — thay vì bắt viết lại cả 18–26 cảnh. Sửa tại chỗ;
    trả số thứ tự (từ 1) các cảnh bị bỏ tiếng."""
    idx = [i for i, sh in enumerate(shots) if str(sh.get("sfx") or "none") != "none"]
    if len(idx) <= keep:
        return []
    picked = {idx[round(k * (len(idx) - 1) / (keep - 1))] for k in range(keep)} if keep > 1 else set(idx[:keep])
    dropped = [i for i in idx if i not in picked]
    for i in dropped:
        shots[i]["sfx"] = "none"
    return [i + 1 for i in dropped]


async def write_shots(st: dict, models: Sequence[str], log: Callable[[str], None] = logging.info) -> dict:
    """Bước 3: dựng cảnh cho lời đã chốt (một cảnh mỗi câu), kiểm bằng shot_problems, viết lại ≤ REWRITES lượt."""
    def parse(raw: str) -> dict:
        shots = _parse_shots(_loads(raw).get("shots"))
        n = sum(1 for x in shots if x.get("sfx", "none") != "none")
        cut = trim_sfx(shots)
        if cut:
            log(f"Cảnh cel: {n} tiếng hiệu ứng, giữ {SFX_MAX} rải đều (bỏ tiếng ở cảnh {', '.join(map(str, cut))})")
        return {**st, "shots": shots}
    got, errs = await _turns(shots_prompt_for(st), shots_schema(), models, log, "Cảnh cel", parse, shot_problems,
                             lambda s: f"{len(s['shots'])} cảnh cho {len(s['narration'])} câu, "
                                       f"{sum(1 for x in s['shots'] if x.get('sfx', 'none') != 'none')} tiếng",
                             lambda s: {"shots": s["shots"]})
    if errs:
        raise RuntimeError("cảnh cel không đạt sau viết lại: " + "; ".join(errs[:6]))
    return got


async def write(brief: dict, models: Sequence[str] = ("",), stories: Sequence[dict] = (), hints: Sequence[str] = (),
                log: Callable[[str], None] = logging.info) -> dict:
    """Viết lời -> biên tập -> dựng cảnh (1.18.0), mỗi bước kiểm + viết lại ≤ REWRITES lượt. Trả kịch bản đã đạt (dict),
    ném RuntimeError kèm lỗi nếu một bước vẫn không đạt."""
    models = [m for m in dict.fromkeys(models)] or [""]
    st = await write_lines(brief, models, stories, hints, log)
    st = await edit_lines(st, brief, models, log)
    st = await write_shots(st, models, log)
    st["premise"] = vtags.spoken(st["narration"][0]) if st["narration"] else ""
    st["est_secs"] = round(est_seconds(st), 1)
    return st


def est_seconds(st: dict) -> float:
    return sum(est_durs(st)) + sum(tails(st["narration"])) + WHIP_N / 30.0 * sum(
        1 for s in st["shots"] if s["transition_out"] == "whip")


def tails(lines: Sequence[str]) -> list[float]:
    """Giây nghỉ sau từng câu (cảnh dài hơn âm thanh câu chừng này): TAIL, dài hơn sau câu bỏ lửng / câu hỏi / câu chốt
    ngắn và trước câu cuối; câu cuối TAIL để video lặp lại liền."""
    out = []
    n = len(lines)
    for i, line in enumerate(lines):
        t = vtags.spoken(line).rstrip("\"”' ")
        p = TAIL
        if i == n - 1:
            out.append(TAIL)
            continue
        if t.endswith(("...", "…", "—", "-")):
            p = PAUSE_LONG
        elif t.endswith("?") or len(words(line)) <= SHORT_LINE:
            p = PAUSE_MID
        if i == n - 2:
            p = max(p, PAUSE_SETUP)
        out.append(p)
    return out


# ------------------------------------------------------------------------------------------------ JSON -> Shot

# Máy đẩy / kéo trôi ngang đều theo cỡ cảnh (điểm ảnh thế giới / giây; nhân zoom 2,2 / 1,26 / 1,0 ≈ 1 điểm ảnh màn hình mỗi
# khung ở 30 fps), cân hai bên tâm. 1.18.4 (job #53, 04/12): đẩy chỉ có zoom (cảnh rộng 0,96 -> 1,04, không trôi ngang) đổi
# dưới 1 điểm ảnh mỗi khung, hạt phim bị nén mất, nhân vật đang giữ tư thế -> bộ kiểm thấy «đứng yên»: cảnh rộng 11 % khung
# động, cận 56-69 %, cả video 89 % (cần 90 %) bị bỏ sau 15 phút dựng. Máy lia (drift) trôi 72-120 điểm ảnh nên luôn ~100 %.
# Trần PUSH_MAX = quãng trôi của máy lia cùng cỡ cảnh: máy đẩy không bao giờ lộ mép bối cảnh xa hơn máy lia vẫn dùng.
PUSH_SPEED = {"close_up": 15.0, "medium": 25.0, "wide": 30.0}
PUSH_MAX = {"close_up": 72.0, "medium": 120.0, "wide": 100.0}


def _camera(size: str, move: str, focus: tuple[float, float], dur: float, flip: bool) -> Callable[[float], Cam]:
    fx, fy = focus
    key = size if size in PUSH_SPEED else "wide"
    dx = min(PUSH_SPEED[key] * dur, PUSH_MAX[key])
    if size == "close_up":
        hx, hy = fx + (-24 if flip else 24), fy - 470                       # tâm mặt
        if move == "push_in":
            return lambda t: push(t, dur, 2.05, 2.30, cx=hx - dx / 2, cy=hy, dx=dx, dy=-4)
        if move == "pull_out":
            return lambda t: push(t, dur, 2.30, 2.08, cx=hx + dx / 2, cy=hy, dx=-dx, dy=4)
        d = 36 if move == "drift_right" else -36
        return lambda t: drift(t, dur, hx - d, hx + d, y=hy, zoom=2.12, zoom_to=2.22)
    if size == "medium":
        hx, hy = fx, fy - 260
        if move == "push_in":
            return lambda t: push(t, dur, 1.20, 1.32, cx=hx - dx / 2, cy=hy, dx=dx)
        if move == "pull_out":
            return lambda t: push(t, dur, 1.32, 1.20, cx=hx + dx / 2, cy=hy, dx=-dx)
        d = 60 if move == "drift_right" else -60
        return lambda t: drift(t, dur, hx - d, hx + d, y=hy, zoom=1.22, zoom_to=1.30)
    hx, hy = 540.0, 1000.0
    if move == "push_in":
        return lambda t: push(t, dur, 0.96, 1.04, cx=hx - dx / 2, cy=hy, dx=dx)
    if move == "pull_out":
        return lambda t: push(t, dur, 1.04, 0.96, cx=hx + dx / 2, cy=hy, dx=-dx)
    d = 50 if move == "drift_right" else -50
    return lambda t: drift(t, dur, hx - d, hx + d, y=hy, zoom=1.0, zoom_to=0.96)


def build_shots(st: dict, durs: Sequence[float], tail: float | Sequence[float] | None = None) -> list[Shot]:
    """Kịch bản đã đạt + thời lượng âm thanh từng câu -> list Shot (cảnh i dài durs[i] + nghỉ sau câu i). tail: None = theo
    nhịp câu (tails), một số = nghỉ đều, một dãy = nghỉ từng câu."""
    shots: list[Shot] = []
    whip_dir = 1
    n = len(st["shots"])
    if tail is None:
        pauses = tails(st["narration"][:n])
    elif isinstance(tail, (int, float)):
        pauses = [float(tail)] * n
    else:
        pauses = [float(x) for x in tail]
    for i, sh in enumerate(st["shots"]):
        dur = float(durs[i]) + (pauses[i] if i < len(pauses) else TAIL)
        si = info(sh["set"])
        chars: list[CharSpec] = []
        for j, c in enumerate(sh["chars"]):
            m = si.marks[c["mark"]]
            pz = human.SIT_OF.get(c["pose"], c["pose"]) if m.sit else c["pose"]
            poses: list[tuple[float, str]] = [(0.0, pz)]
            faces: list[tuple[float, str]] = [(0.0, c["face"])]
            for b in sorted(sh["beats"], key=lambda b: b["at"]):
                if b["char"] != c["id"]:
                    continue
                t = round(b["at"] * dur, 2)
                if b.get("pose"):
                    poses.append((t, human.SIT_OF.get(b["pose"], b["pose"]) if m.sit else b["pose"]))
                if b.get("face"):
                    faces.append((t, b["face"]))
            focus = j == 0 and sh["size"] == "close_up"
            chars.append(CharSpec(c["id"], m.view, (m.x, m.y), 1.0, poses=poses, faces=faces, flip=m.flip,
                                  res=2.0 if focus else 1.0, ink=2.3 if focus else 4.0, seed=(i + 1) * 10 + j, light=si.light))
        m0 = si.marks[sh["chars"][0]["mark"]]
        cam = _camera(sh["size"], sh["move"], (m0.x, m0.y), dur, m0.flip)
        tr = sh["transition_out"] if i + 1 < len(st["shots"]) else "cut"
        shots.append(Shot(f"{i + 1} {sh['size']} {sh['set']}", dur, sh["set"], cam, chars,
                          blur_bg=6.0 if sh["size"] == "close_up" else 0.0, transition_out=tr,
                          whip_dir=whip_dir, label=f"{sh['size']}, {sh['move']}"))
        if tr == "whip":
            whip_dir = -whip_dir
    return shots


def starts(shots: Sequence[Shot], fps: int = 30, whip_n: int = WHIP_N) -> list[float]:
    """Giây bắt đầu toàn cục từng cảnh (kể cả khung lia nhanh chèn giữa)."""
    out, t = [], 0.0
    for s in shots:
        out.append(t)
        t += s.dur + (whip_n / fps if s.transition_out == "whip" else 0.0)
    return out


def narration_lines(st: dict, shots: Sequence[Shot], durs: Sequence[float], fps: int = 30) -> list[tuple[str, float, float]]:
    """(câu, t0, t1) theo mốc toàn cục để cắt phụ đề (subtitle.cards_for) — t1 = hết âm thanh câu đó."""
    t0s = starts(shots, fps)
    return [(vtags.spoken(line), t0s[i], t0s[i] + float(durs[i])) for i, line in enumerate(st["narration"])]


def est_durs(st: dict) -> list[float]:
    """Thời lượng ước lượng từng câu khi chưa có âm thanh (2,75 từ / giây, tối thiểu 1,2 giây; + TAG_SECS mỗi thẻ)."""
    return [max(1.2, len(words(x)) / WORDS_PER_SEC) + vtags.TAG_SECS * len(vtags.found(x)) for x in st["narration"]]


# ------------------------------------------------------------------------------------------------------ mẫu

def example_story() -> dict:
    """Kịch bản mẫu đạt bộ kiểm (test + demo không cần Gemini): Dale, cửa landlord_rent, Haskett."""
    nar = [
        "My landlord raised my rent $400 the day I got laid off.",            # 1
        "Mr. Haskett slid the notice under my door at 7 a.m.",                 # 2
        "He said, \"Look, buddy, that's just business.\"",                      # 3
        "I asked for the clause in my lease.",                                  # 4
        "He jabbed the paper and said, \"Read your lease.\"",                  # 5
        "So I did. All eleven pages.",                                          # 6
        "Page nine: rent increases need ninety days written notice.",         # 7
        "[sigh] He gave me twelve.",                                            # 8 (thẻ biểu cảm, 1.19.0)
        "Page ten: the Birchwood had no city inspection since 2019.",          # 9
        "My neighbor Maya had screenshots of the broken heater.",              # 10
        "Sam said, \"Send me the PDF.\"",                                        # 11
        "Sam reads tenant law for fun.",                                        # 12
        "That clause is unenforceable, which is lawyer for lol.",              # 13
        "Haskett showed up Friday with a new paper.",                           # 14
        "Eviction notice. Thirty days.",                                         # 15
        "I handed him a letter from the city inspector.",                       # 16
        "Nine violations. Fines of $250 a day each.",                           # 17
        "His one ha had no smile in it.",                                        # 18
        "He wiped his forehead.",                                                # 19
        "[chuckle] The rent went back to the old number.",                      # 20
        "He also paid for the heater.",                                          # 21
        "My landlord raised my rent $400 the day I got laid off.",             # 22
    ]
    S: list[dict] = []  # noqa: N806

    def add(set_: str, size: str, move: str, chars: list, beats: list, tr: str = "cut", sfx: str = "none") -> None:
        S.append({"no": len(S) + 1, "set": set_, "size": size, "move": move, "chars": chars, "beats": beats,
                  "transition_out": tr, "sfx": sfx})

    D, HK, MY, SM = "dale", "haskett", "maya", "sam"  # noqa: N806
    add("apartment_night", "close_up", "push_in", [{"id": D, "mark": "left", "pose": "hold_prop", "face": "neutral"}],
        [{"at": 0.4, "char": D, "face": "surprised"}, {"at": 0.75, "char": D, "pose": "prop_high"}], "whip")
    add("apartment_night", "medium", "drift_right", [{"id": D, "mark": "left", "pose": "prop_high", "face": "angry"}],
        [{"at": 0.5, "char": D, "pose": "crumple"}, {"at": 0.8, "char": D, "face": "surprised"}])
    add("apartment_night", "medium", "push_in", [{"id": HK, "mark": "right", "pose": "point", "face": "smile"},
                                                 {"id": D, "mark": "left", "pose": "cross_arms", "face": "neutral"}],
        [{"at": 0.3, "char": HK, "pose": "hands_hips"}, {"at": 0.7, "char": D, "face": "angry"}])
    add("apartment_night", "close_up", "pull_out", [{"id": D, "mark": "left", "pose": "cross_arms", "face": "angry"}],
        [{"at": 0.5, "char": D, "pose": "think"}, {"at": 0.8, "char": D, "face": "neutral"}])
    add("apartment_night", "medium", "drift_left", [{"id": HK, "mark": "right", "pose": "hold_prop", "face": "angry"},
                                                    {"id": D, "mark": "left", "pose": "rest", "face": "neutral"}],
        [{"at": 0.3, "char": HK, "pose": "point"}, {"at": 0.7, "char": D, "face": "surprised"}], "whip")
    add("apartment_day", "wide", "pull_out", [{"id": D, "mark": "sofa", "pose": "hold_prop", "face": "neutral"}],
        [{"at": 0.5, "char": D, "pose": "prop_high"}])
    add("apartment_day", "close_up", "push_in", [{"id": D, "mark": "sofa", "pose": "prop_high", "face": "neutral"}],
        [{"at": 0.4, "char": D, "face": "surprised"}, {"at": 0.7, "char": D, "pose": "fist_up"}], sfx="ding")
    add("apartment_day", "medium", "drift_right", [{"id": D, "mark": "sofa", "pose": "fist_up", "face": "angry"}],
        [{"at": 0.5, "char": D, "pose": "shrug"}])
    add("apartment_day", "close_up", "drift_left", [{"id": D, "mark": "sofa", "pose": "hold_prop", "face": "neutral"}],
        [{"at": 0.4, "char": D, "face": "surprised"}, {"at": 0.8, "char": D, "pose": "think"}], "whip")
    add("apartment_day", "medium", "push_in", [{"id": MY, "mark": "door", "pose": "phone_ear", "face": "smile"},
                                               {"id": D, "mark": "sofa", "pose": "think", "face": "neutral"}],
        [{"at": 0.3, "char": MY, "pose": "prop_high"}, {"at": 0.7, "char": D, "face": "smile"}])
    add("diner", "medium", "drift_left", [{"id": SM, "mark": "customer", "pose": "rest", "face": "neutral"},
                                          {"id": D, "mark": "walk_in", "pose": "hold_prop", "face": "neutral"}],
        [{"at": 0.4, "char": SM, "pose": "prop_high"}, {"at": 0.7, "char": SM, "face": "smile"}])
    add("diner", "close_up", "push_in", [{"id": SM, "mark": "customer", "pose": "prop_high", "face": "smile"}],
        [{"at": 0.5, "char": SM, "face": "neutral"}, {"at": 0.8, "char": SM, "pose": "think"}])
    add("diner", "medium", "push_in", [{"id": SM, "mark": "customer", "pose": "think", "face": "neutral"},
                                       {"id": D, "mark": "walk_in", "pose": "rest", "face": "surprised"}],
        [{"at": 0.4, "char": SM, "pose": "shrug"}, {"at": 0.7, "char": D, "face": "smile"}], "whip")
    add("apartment_day", "wide", "push_in", [{"id": HK, "mark": "door", "pose": "hold_prop", "face": "smile"},
                                             {"id": D, "mark": "left", "pose": "rest", "face": "neutral"}],
        [{"at": 0.4, "char": HK, "pose": "prop_high"}, {"at": 0.7, "char": D, "face": "angry"}])
    add("apartment_day", "close_up", "push_in", [{"id": HK, "mark": "door", "pose": "prop_high", "face": "smile"}],
        [{"at": 0.5, "char": HK, "pose": "point"}, {"at": 0.8, "char": HK, "face": "angry"}])
    add("apartment_day", "medium", "drift_right", [{"id": D, "mark": "left", "pose": "hold_prop", "face": "neutral"},
                                                   {"id": HK, "mark": "door", "pose": "point", "face": "angry"}],
        [{"at": 0.4, "char": D, "pose": "prop_high"}, {"at": 0.7, "char": HK, "face": "surprised"}], sfx="stamp")
    add("apartment_day", "close_up", "push_in", [{"id": HK, "mark": "door", "pose": "hold_prop", "face": "surprised"}],
        [{"at": 0.4, "char": HK, "face": "angry"}, {"at": 0.8, "char": HK, "pose": "crumple"}], "whip", sfx="cash")
    add("apartment_day", "close_up", "drift_left", [{"id": HK, "mark": "door", "pose": "crumple", "face": "angry"}],
        [{"at": 0.5, "char": HK, "face": "neutral"}, {"at": 0.8, "char": HK, "pose": "slam"}], sfx="thud")
    add("apartment_day", "medium", "pull_out", [{"id": HK, "mark": "door", "pose": "slam", "face": "neutral"},
                                                {"id": D, "mark": "left", "pose": "cross_arms", "face": "neutral"}],
        [{"at": 0.4, "char": HK, "pose": "facepalm"}, {"at": 0.7, "char": D, "face": "smile"}])
    add("apartment_day", "wide", "drift_right", [{"id": D, "mark": "left", "pose": "cross_arms", "face": "smile"},
                                                 {"id": HK, "mark": "door", "pose": "facepalm", "face": "neutral"}],
        [{"at": 0.4, "char": D, "pose": "hands_hips"}, {"at": 0.7, "char": HK, "face": "angry"}])
    add("apartment_day", "medium", "push_in", [{"id": D, "mark": "left", "pose": "hands_hips", "face": "smile"}],
        [{"at": 0.5, "char": D, "pose": "fist_up"}])
    add("apartment_night", "close_up", "push_in", [{"id": D, "mark": "left", "pose": "hold_prop", "face": "neutral"}],
        [{"at": 0.4, "char": D, "face": "smile"}, {"at": 0.8, "char": D, "pose": "shrug"}])
    return {
        "title": "He Raised My Rent $400 — So I Read the Lease",
        "titles": ["He Raised My Rent $400 — So I Read the Lease", "How My Landlord Lost $2,250 a Day Over $400",
                   "He Gave Me 12 Days — the Law Said 90"],
        "door": "landlord_rent", "narrator": "dale", "villain": "haskett",
        "plan": "Dale's landlord hikes the rent the day he is laid off; the lease he waves around needs 90 days notice and "
                "the building failed inspection, so the city's fines force the old rent back.",
        "narration": nar, "shots": S,
        "description": "Dale's landlord raised the rent the day he got laid off. Page nine of the lease had other plans.",
        "hashtags": ["shorts", "landlord", "pettyrevenge", "animation", "storytime"],
    }
