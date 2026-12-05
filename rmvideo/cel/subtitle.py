"""Phụ đề (prompt 4, 7): tiếng Anh ≤3 từ mỗi thẻ, hiện 1,1–2,5 giây; font tròn đậm giấy phép mở trong repo; 72–88 px,
#ffe21a, viền #170b08 6 px, bóng lệch 3 px; căn giữa, mép dưới chữ cách đáy 380 px, lề ≥90 px; vào / ra tăng giảm sáng
3 khung (không trượt, không nảy)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from rmvideo.cel import (FPS, H, INK, SUB_BOTTOM, SUB_FADE, SUB_FILL, SUB_MARGIN, SUB_MAX, SUB_MIN, SUB_SHADOW, SUB_SIZE,
                         SUB_STROKE_W, SUB_WORDS_EN, W)

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FONT_PATH = os.path.join(_ROOT, "assets", "BeVietnamPro-ExtraBold.ttf")   # OFL, đã có trong repo (tròn đậm, đủ dấu)


@dataclass
class Card:
    text: str
    t0: float
    t1: float


SUB_FIT = W - 2 * SUB_MARGIN       # bề rộng chữ tối đa (kể cả viền) trong vùng an toàn
SUB_SIZE_MIN = 56                  # một từ quá dài vẫn không vừa: thu chữ tới cỡ này
_FONTS: dict[int, ImageFont.FreeTypeFont] = {}


def _font(size: int) -> ImageFont.FreeTypeFont:
    if size not in _FONTS:
        _FONTS[size] = ImageFont.truetype(FONT_PATH, size)
    return _FONTS[size]


def text_width(text: str, size: int = SUB_SIZE) -> int:
    """Bề rộng thẻ (chữ + viền + bóng + đệm) ở cỡ size, đúng như Subtitler._render vẽ."""
    x0, _y0, x1, _y1 = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=_font(size),
                                                                          stroke_width=SUB_STROKE_W)
    return int(x1 - x0) + 2 * (SUB_STROKE_W + SUB_SHADOW + 4)


def _fit(parts: list[str]) -> list[str]:
    """Thẻ rộng hơn vùng an toàn thì tách đôi theo từ (1.18.4, job #53: «employment was terminated» 1196 px trên khung
    1080 px, tràn cả hai mép); thẻ một từ vẫn quá rộng thì giữ, Subtitler thu chữ."""
    out: list[str] = []
    for p in parts:
        ws = p.split()
        if len(ws) < 2 or text_width(p) <= SUB_FIT:
            out.append(p)
            continue
        k = (len(ws) + 1) // 2
        out += _fit([" ".join(ws[:k]), " ".join(ws[k:])])
    return out


_ABBR = re.compile(r"^(mr|mrs|ms|dr|st|jr|sr|vs|no|a\.m|p\.m|u\.s|e\.g|i\.e)\.$", re.I)
SUB_FLASH = 0.5                    # thẻ ngắn hơn chừng này là «nháy» (báo trong notes); 0,5–1,1 s chấp nhận khi câu đọc nhanh
SUB_TAIL = 0.25                    # câu cuối: thẻ được hiện quá hết tiếng chừng này (= story.TAIL, cảnh dài hơn âm thanh)


def _breaks(w: str) -> bool:
    """Từ kết thúc thẻ: có dấu câu ở cuối, trừ viết tắt («Mr.», «a.m.» — job #53 tách «Mr.» thành thẻ một từ)."""
    return bool(re.search(r"[.,;:!?—]$", w)) and not _ABBR.match(w)


def split_words(text: str, max_words: int = SUB_WORDS_EN) -> list[str]:
    """Chia câu thành thẻ ≤ max_words từ, cắt ở dấu câu khi được; thẻ quá rộng tách tiếp (_fit)."""
    words = text.split()
    cards: list[list[str]] = []
    cur: list[str] = []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or _breaks(w):
            cards.append(cur)
            cur = []
    if cur:
        cards.append(cur)
    # thẻ 1 từ cuối (mồ côi, vd «desk.» hiện 0,35 s) gộp về trước, cho phép tới max_words + 1 từ nếu còn vừa bề rộng
    out = [" ".join(c) for c in cards]
    if len(out) >= 2 and len(cards[-1]) == 1 and len(cards[-2]) <= max_words and text_width(out[-2] + " " + out[-1]) <= SUB_FIT:
        out[-2:] = [out[-2] + " " + out[-1]]
    return _fit(out)


def _merge(parts: list[str], k: int) -> list[str]:
    """Gộp thẻ liền kề (cặp ngắn nhất còn vừa bề rộng) tới khi còn ≤ k thẻ hoặc không gộp được nữa."""
    parts = list(parts)
    while len(parts) > k:
        pairs = [(len(parts[i]) + len(parts[i + 1]), i) for i in range(len(parts) - 1)
                 if text_width(parts[i] + " " + parts[i + 1]) <= SUB_FIT]
        if not pairs:
            break
        _n, i = min(pairs)
        parts[i:i + 2] = [parts[i] + " " + parts[i + 1]]
    return parts


def _spread(lens: list[int], window: float, speak: float) -> list[float]:
    """Thời gian từng thẻ: theo số ký tự trong lúc đọc (speak), kéo tới SUB_MIN nếu cửa sổ (window) còn chỗ; không đủ thì
    chia cả cửa sổ theo ký tự nhưng thẻ nào cũng ≥ min(SUB_MIN, window / số thẻ) (thẻ ngắn lấy bớt của thẻ dài)."""
    n, total = len(lens), sum(lens) or 1
    base = [speak * x / total for x in lens]
    if sum(max(d, SUB_MIN) for d in base) <= window + 1e-9:
        return [max(d, SUB_MIN) for d in base]
    floor = min(SUB_MIN, window / n)
    fixed: set[int] = set()
    durs = [window * x / total for x in lens]
    while True:
        low = {i for i, d in enumerate(durs) if i not in fixed and d < floor - 1e-9}
        if not low:
            return durs
        fixed |= low
        free = [i for i in range(n) if i not in fixed]
        left, ft = window - floor * len(fixed), sum(lens[i] for i in free) or 1
        durs = [floor if i in fixed else left * lens[i] / ft for i in range(n)]


def cards_for(lines: list[tuple[str, float, float]], max_words: int = SUB_WORDS_EN, end: float | None = None) -> list[Card]:
    """Mỗi câu (text, t0, t1) chia thẻ theo số từ / bề rộng, thời gian chia theo số ký tự TRONG cửa sổ của câu (t0 -> đầu câu
    sau; câu cuối -> end, mặc định t1 + SUB_TAIL): thẻ không bao giờ tràn sang câu sau. 1.18.4 (job #53): trước đây thẻ ngắn
    hơn SUB_MIN được kéo dài rồi dồn mọi thẻ sau, mỗi câu trễ thêm ~1,3 s -> cuối video 58 s phụ đề trễ giọng 15 s. Cửa sổ đủ
    chỗ thì thẻ ≥ SUB_MIN; không đủ thì gộp thẻ liền kề còn vừa bề rộng; vẫn không đủ thì thẻ ngắn hơn SUB_MIN (khớp giọng
    quan trọng hơn). Thẻ dài quá SUB_MAX thì tắt sớm, thẻ sau vẫn hiện đúng lúc."""
    out: list[Card] = []
    for i, (text, t0, t1) in enumerate(lines):
        stop = lines[i + 1][1] if i + 1 < len(lines) else (end if end is not None else t1 + SUB_TAIL)
        stop = max(stop, t1, t0 + 1e-3)
        parts = _merge(split_words(text, max_words), max(1, int((stop - t0) / SUB_MIN + 1e-9)))
        durs = _spread([len(p) for p in parts], stop - t0, max(t1 - t0, 1e-3))
        t = t0
        for p, d in zip(parts, durs):
            out.append(Card(p, t, min(t + d, t + SUB_MAX, stop)))
            t += d
    return out


class Subtitler:
    def __init__(self, cards: list[Card], size: int = SUB_SIZE):
        self.cards = cards
        self.font = _font(size)
        self._cache: dict[str, tuple[Image.Image, tuple[int, int]]] = {}

    def _render(self, text: str) -> tuple[Image.Image, tuple[int, int]]:
        if text in self._cache:
            return self._cache[text]
        pad = SUB_STROKE_W + SUB_SHADOW + 4
        font = self.font
        size = int(font.size)
        while size > SUB_SIZE_MIN and text_width(text, size) > SUB_FIT:      # một từ dài: thu chữ cho vừa vùng an toàn
            size -= 2
            font = _font(size)
        d0 = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        x0, y0, x1, y1 = (int(v) for v in d0.textbbox((0, 0), text, font=font, stroke_width=SUB_STROKE_W))
        w, h = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        org = (pad - x0, pad - y0)
        d.text((org[0] + SUB_SHADOW, org[1] + SUB_SHADOW), text, font=font, fill=(*INK, 200),
               stroke_width=SUB_STROKE_W, stroke_fill=(*INK, 200))
        d.text(org, text, font=font, fill=SUB_FILL, stroke_width=SUB_STROKE_W, stroke_fill=INK)
        # vị trí: căn giữa ngang; mép dưới chữ (chưa kể viền / bóng) cách đáy SUB_BOTTOM
        x = (W - w) // 2
        y = H - SUB_BOTTOM - (y1 - y0) - pad
        self._cache[text] = (im, (x, y))
        return im, (x, y)

    def active(self, t: float) -> tuple[Card, float] | None:
        for c in self.cards:
            if c.t0 - SUB_FADE / FPS <= t < c.t1:
                fi = min(1.0, max(0.0, (t - c.t0) * FPS / SUB_FADE + 1.0))
                fo = min(1.0, max(0.0, (c.t1 - t) * FPS / SUB_FADE))
                return c, min(fi, fo)
        return None

    def draw(self, frame: Image.Image, t: float) -> None:
        got = self.active(t)
        if not got:
            return
        card, alpha = got
        im, (x, y) = self._render(card.text)
        if alpha < 1.0:
            im = im.copy()
            im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
        frame.alpha_composite(im, dest=(x, y))

    def safe_violations(self) -> list[str]:
        """Thẻ nào ra ngoài vùng an toàn (lề SUB_MARGIN, đáy SUB_BOTTOM) hay nháy (< SUB_FLASH) / quá dài."""
        bad = []
        for c in self.cards:
            im, (x, _y) = self._render(c.text)
            if x < SUB_MARGIN or x + im.width > W - SUB_MARGIN:
                bad.append(f"«{c.text}» rộng {im.width}px vượt lề {SUB_MARGIN}px")
            d = c.t1 - c.t0
            if d < SUB_FLASH - 1e-6 or d > SUB_MAX + 1e-6:
                bad.append(f"«{c.text}» hiện {d:.2f}s (cần {SUB_FLASH}–{SUB_MAX})")
        return bad
