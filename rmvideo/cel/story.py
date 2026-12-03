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
LINE_WORDS = (3, 12)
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
TAIL = 0.25                          # giây nghỉ sau mỗi câu (cảnh dài hơn âm thanh chừng này)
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


# ------------------------------------------------------------------------------------------------------ lời nhắc

PROMPT = """You write 60-second vertical cartoon Shorts for a US audience: first-person "payback" stories (AITA / malicious compliance / petty revenge tone), told by a recurring cast in the town of {world}. The channel is drawn by code: you do NOT describe pictures, you PICK from a catalog (characters, sets, marks, poses, faces, shot sizes, camera moves, transitions) and the renderer draws it. Anything not in the catalog is rejected.

WORLD RULES: {rules}

CAST (use these ids exactly; nobody else exists):
{cast}

THIS STORY:
- door (topic): {door_en}
- narrator: {narrator} (first person "I"); villain: {villain}; ally: sam (optional, 0-3 shots)
- the narration is spoken by one voice ({narrator}); other characters never speak, they REACT (face + pose)
- do not reuse these recent titles / premises:
{recent}
{hints}
STORY SHAPE (3 prisons of Shorts, enforced by code):
- Line 1 drops into the crisis with a number or a date ("My landlord raised my rent $400 the day I got laid off."). No greeting, no "so this happened".
- Then escalation (villain does something worse), the narrator keeps receipts / finds a rule / brings a witness, the turn, the payback by contract, paperwork, skill or witness (never violence, never illegal), the villain's face, and a LAST LINE that echoes the FIRST line's words (loop ending, so the video replays).
- {min_lines}-{max_lines} narration lines, {min_words}-{max_words} words total, each line {lw0}-{lw1} words, plain spoken American English, specific numbers, dry humor, no swearing, no CTA (never say subscribe / like / comment / part 2 / thanks for watching), no real brands or companies, no ethnicity / religion / politics.
- Exactly ONE shot per narration line, in order (shot n ↔ line n).

CATALOG:
- sets and their marks (a mark is a named standing/seated spot; "seated" marks mean the character sits):
{sets}
- poses: {poses}
- faces: {faces}
- shot sizes: close_up (one face fills the frame; the FIRST character of the shot is the focus), medium, wide
- camera moves: {moves} (the camera never holds still)
- transition_out: cut | whip (fast pan, max 1 in 3 shots, never two in a row) | match (same pose/prop carries over)

SHOT RULES (checked by code):
- shot 1 is close_up on the narrator with a face change beat mid-line
- every shot has ≥ 1 beat (a pose or face change at `at` = 0..1 fraction of the line); lines with 7+ words have ≥ 2 beats
- at least 1 in 4 shots has a SECOND character reacting (a pose or face beat on the non-narrator)
- use 2-4 different sets; keep consecutive shots in the same set when the story stays in one place
- every character in a shot stands/sits on a mark of THAT set; two characters never share a mark
- the villain should appear in ≥ 1/3 of the shots; vary sizes (roughly 40% close_up, 40% medium, 20% wide)
- titles: 3 options, ≤ 12 words, in the shape "X — so I Y" or "How ... " or "... until ..."

JSON SHAPE (exact keys; "narration" holds the spoken lines, "shots" one object per line in the same order):
{{"title": "...", "titles": ["...", "...", "..."], "door": "{door}", "narrator": "{narrator}", "villain": "{villain}",
 "narration": ["line 1", "line 2", "..."],
 "shots": [{{"no": 1, "set": "<set>", "size": "close_up|medium|wide", "move": "<move>",
   "chars": [{{"id": "<cast id>", "mark": "<mark of that set>", "pose": "<pose>", "face": "<face>"}}],
   "beats": [{{"at": 0.5, "char": "<cast id>", "pose": "<pose, optional>", "face": "<face, optional>"}}],
   "transition_out": "cut|whip|match"}}],
 "description": "...", "hashtags": ["...", "..."]}}

Return ONLY JSON matching the schema. Field "door" must be "{door}", "narrator" "{narrator}", "villain" "{villain}"."""

REWRITE = """Your previous script was rejected by the automatic checker. Fix EVERY problem below and return the complete JSON again (same story, corrected):
{problems}"""


def schema() -> dict:
    """Schema cho Gemini (không minLength / additionalProperties — writer.gemini_schema sẽ lọc, nhưng ở đây đã sạch)."""
    marks = sorted({k for name in SETS for k in info(name).marks})
    chars = list(data()["characters"])
    char = {"type": "object", "properties": {
        "id": {"type": "string", "enum": chars},
        "mark": {"type": "string", "enum": marks},
        "pose": {"type": "string", "enum": list(stand_poses())},
        "face": {"type": "string", "enum": [f for f in FACES if f != "blink"]},
    }, "required": ["id", "mark", "pose", "face"], "propertyOrdering": ["id", "mark", "pose", "face"]}
    beat = {"type": "object", "properties": {
        "at": {"type": "number"},
        "char": {"type": "string", "enum": chars},
        "pose": {"type": "string", "enum": list(stand_poses())},
        "face": {"type": "string", "enum": [f for f in FACES if f != "blink"]},
    }, "required": ["at", "char"], "propertyOrdering": ["at", "char", "pose", "face"]}
    shot = {"type": "object", "properties": {
        "no": {"type": "integer"},
        "set": {"type": "string", "enum": list(SETS)},
        "size": {"type": "string", "enum": list(SIZES)},
        "move": {"type": "string", "enum": list(MOVES)},
        "chars": {"type": "array", "items": char, "minItems": 1, "maxItems": 3},
        "beats": {"type": "array", "items": beat, "minItems": 1, "maxItems": 4},
        "transition_out": {"type": "string", "enum": list(TRANSITIONS)},
    }, "required": ["no", "set", "size", "move", "chars", "beats", "transition_out"],
        "propertyOrdering": ["no", "set", "size", "move", "chars", "beats", "transition_out"]}
    return {"type": "object", "properties": {
        "title": {"type": "string"},
        "titles": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
        "door": {"type": "string"},
        "narrator": {"type": "string", "enum": list(NARRATORS)},
        "villain": {"type": "string", "enum": chars},
        "narration": {"type": "array", "items": {"type": "string"}, "minItems": MIN_LINES, "maxItems": MAX_LINES},
        "shots": {"type": "array", "items": shot, "minItems": MIN_LINES, "maxItems": MAX_LINES},
        "description": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
    }, "required": ["title", "titles", "door", "narrator", "villain", "narration", "shots", "description", "hashtags"],
        "propertyOrdering": ["title", "titles", "door", "narrator", "villain", "narration", "shots", "description", "hashtags"]}


# ------------------------------------------------------------------------------------------------------- bộ kiểm

def words(s: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9$'’]+", s)


def content_words(s: str) -> set[str]:
    return {w.lower().strip("'’") for w in words(s) if len(w) >= 3 and w.lower() not in _STOP}


def _parse(raw: str | dict) -> dict:
    import prompt_engine
    d = raw if isinstance(raw, dict) else prompt_engine.loads_lenient(raw)
    st: dict[str, Any] = {
        "title": re.sub(r"\s+", " ", str(d.get("title") or "")).strip(),
        "titles": [re.sub(r"\s+", " ", str(t)).strip() for t in (d.get("titles") or []) if str(t).strip()],
        "door": str(d.get("door") or "").strip(),
        "narrator": str(d.get("narrator") or "").strip().lower(),
        "villain": str(d.get("villain") or "").strip().lower(),
        "narration": [],
        "shots": [],
        "description": str(d.get("description") or "").strip(),
        "hashtags": [str(h).strip().lstrip("#") for h in (d.get("hashtags") or []) if str(h).strip()][:6],
    }
    for x in d.get("narration") or []:
        t = x.get("text") if isinstance(x, dict) else x
        t = re.sub(r"\s+", " ", str(t or "")).strip()
        if t:
            st["narration"].append(t)
    for i, x in enumerate(d.get("shots") or []):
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
        st["shots"].append({"no": i + 1, "set": str(x.get("set") or ""), "size": str(x.get("size") or "medium"),
                            "move": str(x.get("move") or "push_in"), "chars": chars, "beats": beats,
                            "transition_out": str(x.get("transition_out") or "cut")})
    if st["title"] and st["title"] not in st["titles"]:
        st["titles"].insert(0, st["title"])
    if not st["title"] and st["titles"]:
        st["title"] = st["titles"][0]
    return st


def problems(st: dict, brief: dict | None = None) -> list[str]:
    """Danh sách lỗi (rỗng = đạt). brief: {"door", "narrator", "villain"} bắt buộc khớp."""
    out: list[str] = []
    chars = data()["characters"]
    lines = st["narration"]
    shots = st["shots"]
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
    if lines:
        if not NUM_RE.search(lines[0]):
            out.append("line 1 must contain a number, date or dollar amount")
        if re.match(r"^(so|okay|ok|hi|hey|hello|story time|this happened)\b", lines[0].strip(), re.I):
            out.append("line 1 must drop into the crisis, no greeting or 'so'")
        if n >= 2 and len(content_words(lines[0]) & content_words(lines[-1])) < 1:
            out.append("the last line must echo the first line's words (loop ending)")
    if brief:
        for key in ("door", "narrator", "villain"):
            if brief.get(key) and st.get(key) != brief[key]:
                out.append(f"{key} must be {brief[key]}")
    if st["narrator"] not in NARRATORS:
        out.append(f"narrator must be one of {NARRATORS}")
    if st["villain"] not in chars:
        out.append("villain must be a cast id")
    if len(shots) != n:
        out.append(f"exactly one shot per narration line: {n} lines but {len(shots)} shots")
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
    # ---- cảnh
    sets_used: set[str] = set()
    react = 0
    whips = 0
    sizes = {s: 0 for s in SIZES}
    villain_shots = 0
    prev_whip = False
    for i, sh in enumerate(shots):
        no = i + 1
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
        need = 2 if i < len(lines) and len(words(lines[i])) >= 7 else 1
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
    return out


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


def prompt_for(brief: dict, stories: Sequence[dict] = (), hints: Sequence[str] = ()) -> str:
    recent = "\n".join(f"- {x}" for x in recent_lines(stories)) or "- (none yet)"
    hint_txt = ("\nWhat the channel's own YouTube numbers say (use to pick stronger ideas, do not copy old stories):\n"
                + "\n".join(f"- {h}" for h in hints) + "\n") if hints else ""
    return PROMPT.format(world=data()["world"]["name"], rules=data()["world"]["rules_en"], cast=cast_text(), door=brief["door"],
                         door_en=brief.get("door_en") or door_by_id(brief["door"])["en"], narrator=brief["narrator"],
                         villain=brief["villain"], recent=recent, hints=hint_txt, min_lines=MIN_LINES, max_lines=MAX_LINES,
                         min_words=MIN_WORDS, max_words=MAX_WORDS, lw0=LINE_WORDS[0], lw1=LINE_WORDS[1], sets=sets_text(),
                         poses=", ".join(stand_poses()), faces=", ".join(f for f in FACES if f != "blink"),
                         moves=" | ".join(MOVES))


GEMINI_DROP = ("minItems", "maxItems", "minimum", "maximum")


def gemini_schema() -> dict:
    """Schema gửi Gemini: `schema()` đã lọc khoá Gemini không nhận, thứ tự trường đúng như khai trong schema (tên truyện,
    tiêu đề, cửa, người kể, kẻ xấu, lời kể, cảnh, mô tả, hashtag). 1.17.2: bỏ giới hạn độ dài mảng (GEMINI_DROP) — job #48
    (04/12) Gemini từ chối «The specified schema produces a constraint that has too many states»: 18–34 cảnh, mỗi cảnh 1–3
    nhân vật + 1–4 nhịp đều có enum, mảng có giới hạn bị nhân bản theo từng độ dài. Số câu / cảnh / nhân vật vẫn do
    `problems` kiểm và lời nhắc nêu rõ."""
    from rmvideo.kids import writer
    sch = schema()
    return writer.gemini_schema(sch, order=tuple(sch["properties"]), drop=GEMINI_DROP)


async def _ask(prompt: str, models: Sequence[str], log: Callable[[str], None]) -> str:
    """Gọi Gemini lần lượt theo danh sách model (như kids.pitch._ask): model quá tải thì sang model sau."""
    import prompt_engine

    from rmvideo.kids import writer
    last: Exception | None = None
    order = [m for m in models if not writer.is_down(m)] or list(models)
    for m in order:
        try:
            out = await prompt_engine.call_gemini(prompt, schema=gemini_schema(), label="Truyện cel",
                                                  timeout=TIMEOUT, model=m)
            return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        except Exception as e:
            last = e
            if writer.model_busy(e):
                writer.mark_down(m)
            log(f"Truyện cel: {m or 'model mặc định'} lỗi ({writer.err_text(e)})")
    raise last or RuntimeError("không có model")


_LEN_ERR = re.compile(r"^line \d+ must be \d+-\d+ words \(got (\d+)\)")


def is_minor(err: str) -> bool:
    """Lỗi nhỏ chấp nhận được ở lượt cuối: một câu dài / ngắn hơn giới hạn tối đa LINE_SLACK từ (job #48: 13 / 12 từ)."""
    m = _LEN_ERR.match(err)
    return m is not None and LINE_WORDS[0] - LINE_SLACK <= int(m.group(1)) <= LINE_WORDS[1] + LINE_SLACK


async def write(brief: dict, models: Sequence[str] = ("",), stories: Sequence[dict] = (), hints: Sequence[str] = (),
                log: Callable[[str], None] = logging.info) -> dict:
    """Viết + kiểm + viết lại ≤ REWRITES lượt. Trả kịch bản đã đạt (dict), ném RuntimeError kèm lỗi nếu vẫn không đạt."""
    models = [m for m in dict.fromkeys(models)] or [""]
    base = prompt_for(brief, stories, hints)
    prompt = base
    st: dict = {}
    errs: list[str] = []
    for turn in range(REWRITES + 1):
        raw = await _ask(prompt, models, log)
        st = _parse(raw)
        errs = problems(st, brief)
        n_words = sum(len(words(x)) for x in st["narration"])
        log(f"Truyện cel lượt {turn + 1}: «{st['title'][:70]}» {len(st['narration'])} câu / {n_words} từ, "
            f"{len(st['shots'])} cảnh" + (f", {len(errs)} lỗi: {'; '.join(errs[:4])}" if errs else ", đạt"))
        if not errs:
            break
        prompt = base + "\n\n" + "PREVIOUS ATTEMPT:\n" + json.dumps(st, ensure_ascii=False) + "\n\n" \
            + REWRITE.format(problems="\n".join(f"- {e}" for e in errs[:25]))
    if errs and all(is_minor(e) for e in errs):            # chỉ còn câu lệch độ dài 1–2 từ: nhận, không bỏ cả truyện
        log(f"Truyện cel: nhận bản lượt {REWRITES + 1} dù còn {len(errs)} lỗi nhỏ: {'; '.join(errs[:3])}")
        st["minor"] = errs
        errs = []
    if errs:
        raise RuntimeError("kịch bản không đạt sau viết lại: " + "; ".join(errs[:6]))
    st["premise"] = st["narration"][0] if st["narration"] else ""
    st["est_secs"] = round(est_seconds(st), 1)
    return st


def est_seconds(st: dict) -> float:
    n = len(st["narration"])
    return sum(len(words(x)) for x in st["narration"]) / WORDS_PER_SEC + n * TAIL + WHIP_N / 30.0 * sum(
        1 for s in st["shots"] if s["transition_out"] == "whip")


# ------------------------------------------------------------------------------------------------ JSON -> Shot

def _camera(size: str, move: str, focus: tuple[float, float], dur: float, flip: bool) -> Callable[[float], Cam]:
    fx, fy = focus
    if size == "close_up":
        hx, hy = fx + (-24 if flip else 24), fy - 470                       # tâm mặt
        if move == "push_in":
            return lambda t: push(t, dur, 2.05, 2.30, cx=hx, cy=hy, dx=10, dy=-4)
        if move == "pull_out":
            return lambda t: push(t, dur, 2.30, 2.08, cx=hx, cy=hy, dx=-8, dy=4)
        d = 36 if move == "drift_right" else -36
        return lambda t: drift(t, dur, hx - d, hx + d, y=hy, zoom=2.12, zoom_to=2.22)
    if size == "medium":
        hx, hy = fx, fy - 260
        if move == "push_in":
            return lambda t: push(t, dur, 1.20, 1.32, cx=hx, cy=hy, dx=12)
        if move == "pull_out":
            return lambda t: push(t, dur, 1.32, 1.20, cx=hx, cy=hy, dx=-12)
        d = 60 if move == "drift_right" else -60
        return lambda t: drift(t, dur, hx - d, hx + d, y=hy, zoom=1.22, zoom_to=1.30)
    hx, hy = 540.0, 1000.0
    if move == "push_in":
        return lambda t: push(t, dur, 0.96, 1.04, cx=hx, cy=hy)
    if move == "pull_out":
        return lambda t: push(t, dur, 1.04, 0.96, cx=hx, cy=hy)
    d = 50 if move == "drift_right" else -50
    return lambda t: drift(t, dur, hx - d, hx + d, y=hy, zoom=1.0, zoom_to=0.96)


def build_shots(st: dict, durs: Sequence[float], tail: float = TAIL) -> list[Shot]:
    """Kịch bản đã đạt + thời lượng âm thanh từng câu -> list Shot (cảnh i dài durs[i] + tail)."""
    shots: list[Shot] = []
    whip_dir = 1
    for i, sh in enumerate(st["shots"]):
        dur = float(durs[i]) + tail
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
    return [(line, t0s[i], t0s[i] + float(durs[i])) for i, line in enumerate(st["narration"])]


def est_durs(st: dict) -> list[float]:
    """Thời lượng ước lượng từng câu khi chưa có âm thanh (2,75 từ / giây, tối thiểu 1,2 giây)."""
    return [max(1.2, len(words(x)) / WORDS_PER_SEC) for x in st["narration"]]


# ------------------------------------------------------------------------------------------------------ mẫu

def example_story() -> dict:
    """Kịch bản mẫu đạt bộ kiểm (test + demo không cần Gemini): Dale, cửa landlord_rent, Haskett."""
    nar = [
        "My landlord raised my rent $400 the day I got laid off.",            # 1
        "Mr. Haskett slid the notice under my door at 7 a.m.",                 # 2
        "He said, look buddy, that's just business.",                          # 3
        "I asked for the clause in my lease.",                                  # 4
        "He jabbed the paper and said, read your lease.",                      # 5
        "So I did. All eleven pages.",                                          # 6
        "Page nine: rent increases need ninety days written notice.",         # 7
        "He gave me twelve days.",                                              # 8
        "Page ten: the Birchwood had no city inspection since 2019.",          # 9
        "My neighbor Maya had screenshots of the broken heater.",              # 10
        "Sam said, send me the PDF.",                                            # 11
        "Sam reads tenant law for fun.",                                        # 12
        "That clause is unenforceable, which is lawyer for lol.",              # 13
        "Haskett showed up Friday with a new paper.",                           # 14
        "Eviction notice. Thirty days.",                                         # 15
        "I handed him a letter from the city inspector.",                       # 16
        "Nine violations. Fines of $250 a day each.",                           # 17
        "His one ha had no smile in it.",                                        # 18
        "He wiped his forehead with the handkerchief.",                         # 19
        "The rent went back to the old number.",                                # 20
        "He also paid for the heater.",                                          # 21
        "My landlord raised my rent $400 the day I got laid off.",             # 22
    ]
    S: list[dict] = []  # noqa: N806

    def add(set_: str, size: str, move: str, chars: list, beats: list, tr: str = "cut") -> None:
        S.append({"no": len(S) + 1, "set": set_, "size": size, "move": move, "chars": chars, "beats": beats,
                  "transition_out": tr})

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
        [{"at": 0.4, "char": D, "face": "surprised"}, {"at": 0.7, "char": D, "pose": "fist_up"}])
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
        [{"at": 0.4, "char": D, "pose": "prop_high"}, {"at": 0.7, "char": HK, "face": "surprised"}])
    add("apartment_day", "close_up", "push_in", [{"id": HK, "mark": "door", "pose": "hold_prop", "face": "surprised"}],
        [{"at": 0.4, "char": HK, "face": "angry"}, {"at": 0.8, "char": HK, "pose": "crumple"}], "whip")
    add("apartment_day", "close_up", "drift_left", [{"id": HK, "mark": "door", "pose": "crumple", "face": "angry"}],
        [{"at": 0.5, "char": HK, "face": "neutral"}, {"at": 0.8, "char": HK, "pose": "slam"}])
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
        "narration": nar, "shots": S,
        "description": "Dale's landlord raised the rent the day he got laid off. Page nine of the lease had other plans.",
        "hashtags": ["shorts", "landlord", "pettyrevenge", "animation", "storytime"],
    }
