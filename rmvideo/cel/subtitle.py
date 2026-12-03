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


def split_words(text: str, max_words: int = SUB_WORDS_EN) -> list[str]:
    """Chia câu thành thẻ ≤ max_words từ, cắt ở dấu câu khi được."""
    words = text.split()
    cards: list[list[str]] = []
    cur: list[str] = []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or re.search(r"[.,;:!?—]$", w):
            cards.append(cur)
            cur = []
    if cur:
        cards.append(cur)
    # thẻ 1 từ cuối (mồ côi) gộp về trước nếu còn chỗ
    out = [" ".join(c) for c in cards]
    if len(out) >= 2 and len(cards[-1]) == 1 and len(cards[-2]) < max_words:
        out[-2:] = [out[-2] + " " + out[-1]]
    return out


def cards_for(lines: list[tuple[str, float, float]], max_words: int = SUB_WORDS_EN) -> list[Card]:
    """Mỗi câu (text, t0, t1) chia thành thẻ theo số từ, thời gian chia theo số ký tự, kẹp 1,1–2,5 giây."""
    out: list[Card] = []
    for text, t0, t1 in lines:
        parts = split_words(text, max_words)
        total = sum(len(p) for p in parts) or 1
        t = t0
        for i, p in enumerate(parts):
            d = (t1 - t0) * len(p) / total
            if i == len(parts) - 1:
                d = t1 - t
            d = max(SUB_MIN, min(SUB_MAX, d))
            out.append(Card(p, t, min(t + d, t1) if i < len(parts) - 1 else t + d))
            t += d
    # thẻ nào vẫn ngắn hơn SUB_MIN (câu đọc nhanh): kéo dài tới SUB_MIN, các thẻ sau dồn theo — lệch lời vài phần mười giây
    # còn hơn thẻ nháy (prompt 7); thẻ không bao giờ chồng nhau
    for i, c in enumerate(out):
        if c.t1 - c.t0 < SUB_MIN:
            c.t1 = c.t0 + SUB_MIN
        if i + 1 < len(out) and out[i + 1].t0 < c.t1:
            nxt = out[i + 1]
            nxt.t1 = max(nxt.t1, c.t1 + (nxt.t1 - nxt.t0))
            nxt.t0 = c.t1
    return out


class Subtitler:
    def __init__(self, cards: list[Card], size: int = SUB_SIZE):
        self.cards = cards
        self.font = ImageFont.truetype(FONT_PATH, size)
        self._cache: dict[str, tuple[Image.Image, tuple[int, int]]] = {}

    def _render(self, text: str) -> tuple[Image.Image, tuple[int, int]]:
        if text in self._cache:
            return self._cache[text]
        pad = SUB_STROKE_W + SUB_SHADOW + 4
        d0 = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        x0, y0, x1, y1 = (int(v) for v in d0.textbbox((0, 0), text, font=self.font, stroke_width=SUB_STROKE_W))
        w, h = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        org = (pad - x0, pad - y0)
        d.text((org[0] + SUB_SHADOW, org[1] + SUB_SHADOW), text, font=self.font, fill=(*INK, 200),
               stroke_width=SUB_STROKE_W, stroke_fill=(*INK, 200))
        d.text(org, text, font=self.font, fill=SUB_FILL, stroke_width=SUB_STROKE_W, stroke_fill=INK)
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
        """Thẻ nào ra ngoài vùng an toàn (lề 90 px, đáy 380 px) hay quá ngắn / dài."""
        bad = []
        for c in self.cards:
            im, (x, _y) = self._render(c.text)
            if x < SUB_MARGIN or x + im.width > W - SUB_MARGIN:
                bad.append(f"«{c.text}» rộng {im.width}px vượt lề {SUB_MARGIN}px")
            d = c.t1 - c.t0
            if d < SUB_MIN - 1e-6 or d > SUB_MAX + 1e-6:
                bad.append(f"«{c.text}» hiện {d:.2f}s (cần {SUB_MIN}–{SUB_MAX})")
        return bad
