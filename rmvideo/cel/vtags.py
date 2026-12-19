"""Thẻ biểu cảm trong lời kể cel (1.19.0): «[sigh] I had three hundred dollars left.», «So I did. [chuckle] All eleven
pages.». Chatterbox Turbo (tts.py) đọc thẻ thành tiếng thật (thở dài, cười khẽ, hắng giọng…); phụ đề, đếm từ, bộ kiểm
và Kokoro (dự phòng) đều bỏ thẻ. Thuần Python: Botkeep (viết + kiểm truyện) và Kaggle (đọc + dựng) dùng chung."""
from __future__ import annotations

import re

# Thẻ Chatterbox Turbo đọc được (thẻ cận ngôn ngữ của model, huggingface.co/ResembleAI/chatterbox-turbo) mà người kể
# chuyện thật hay dùng. Bỏ [shush] / [sniff]: kể chuyện trả đũa không cần, đọc lên dễ thành tiếng ồn.
TAGS = ("sigh", "chuckle", "laugh", "gasp", "groan", "clear throat", "cough")
MAX_TAGS = 4                          # cả truyện; nhiều hơn nghe như diễn quá
TAG_SECS = 0.6                        # một tiếng thở dài / cười ước dài chừng này (ước lượng thời lượng trước khi đọc)
_TAG = re.compile(r"\[([^\[\]]{1,30})\]")


def found(line: str) -> list[str]:
    """Tên các thẻ trong câu, chữ thường, theo thứ tự (kể cả thẻ lạ)."""
    return [re.sub(r"\s+", " ", m.group(1)).strip().lower() for m in _TAG.finditer(line)]


def unknown(line: str) -> list[str]:
    return [t for t in found(line) if t not in TAGS]


def spoken(line: str) -> str:
    """Câu không thẻ (cho phụ đề, đếm từ, kiểm, Kokoro): bỏ thẻ, gom khoảng trắng, bỏ dấu câu mồ côi đầu câu."""
    s = _TAG.sub(" ", line)
    s = re.sub(r"\s+([,.!?;:])", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^[,;:.\s]+", "", s)


def count(lines: list[str]) -> int:
    return sum(len(found(x)) for x in lines)
