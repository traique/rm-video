"""Từ vựng của một job: chế độ, chế độ video dài, trạng thái, nguồn gửi.

StrEnum: so sánh bằng chuỗi cũ (`Mode.COOK == "cook"`), json.dumps ra đúng chuỗi cũ -> jobs.db đang có đọc/ghi
y nguyên, không cần chuyển dữ liệu. Thay cho chuỗi tự do rải trong ~10 tệp (chú thích `mode: "cook" | "review"` cũ
đã sai: còn music/photo/download).
"""
from __future__ import annotations

from enum import StrEnum


class Mode(StrEnum):
    COOK = "cook"              # 🍲 nấu ăn: viết lời mới, tách giọng gốc, đoạn mở đầu món đã xong
    REVIEW = "review"          # 📦 review sản phẩm/quán
    MUSIC = "music"            # 🎵 thay nhạc khớp beat / chèn nhạc nền
    PHOTO = "photo"            # 📸 ảnh + nhạc
    DOWNLOAD = "download"      # ⬇️ chỉ tải về
    KIDS = "kids"              # 🧸 truyện bé: không có nguồn, model trên Kaggle tự viết truyện + vẽ ảnh (1.1.0)
    CEL = "cel"                # 🎞️ hoạt hình cel: Gemini viết truyện Mỹ trên Botkeep, Kaggle CPU đọc Kokoro + vẽ bằng mã (1.16.0)

    @property
    def narrated(self) -> bool:
        """Chế độ có bóc lời + AI viết lời đọc mới."""
        return self in (Mode.COOK, Mode.REVIEW)


class LongMode(StrEnum):
    NONE = ""                  # video thường (≤ 90 giây)
    FULL = "full"              # làm nguyên video ≤ 5 phút
    SPLIT60 = "split60"        # cắt thành phần ~60 giây
    SPLIT90 = "split90"        # cắt thành phần ~90 giây
    HIGHLIGHT = "highlight"    # AI chọn tối đa 3 đoạn hay
    REEL = "reel"              # ⚡ reel ngắn (1.23.0): chỉ ra MỘT video ngắn kiểu Reels, rút từ video ≤ 5 phút

    @property
    def is_split(self) -> bool:
        return self in (LongMode.SPLIT60, LongMode.SPLIT90)

    @property
    def part_len(self) -> int:
        return 90 if self is LongMode.SPLIT90 else 60


class Status(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    REVIEW = "review"          # dừng chờ người dùng duyệt kịch bản
    APPROVED = "approved"      # đã duyệt -> render ở job mới
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"


class Source(StrEnum):
    TELEGRAM = "tg"
    WEB = "web"
    AUTO = "auto"              # 🤖 tự động đăng
    ZOOM = "zoom"              # bản 1.0.0: link gửi qua Zoom Team Chat


ACTIVE = (Status.QUEUED, Status.PROCESSING, Status.REVIEW)   # job còn dở: luôn giữ trong bộ nhớ, chạy tiếp sau restart
NARRATED_MODES = tuple(m.value for m in Mode if m.narrated)
WEB_VIDEO_MODES = (Mode.COOK, Mode.REVIEW, Mode.MUSIC, Mode.DOWNLOAD)   # chế độ nhận từ form video (📸 đi đường ảnh)
