"""Schema cài đặt — MỘT nguồn sự thật cho mọi khoá sửa được từ web.

Mỗi `Setting` gom những gì trước đây nằm ở ba nơi (config.EDITABLE + config.META + chuỗi `if k == ...` trong
config.save_settings + web_panel._SETTING_OPTIONS): giá trị mặc định, nhóm/nhãn/chú thích hiển thị, lựa chọn của ô
xổ xuống, cách kiểm hợp lệ, có phải bí mật không, đổi có phải nhập lại mật khẩu không (A5), và có được áp dụng ngay
khi đang có job chạy không (C9: cài đặt ảnh hưởng tới cách dựng chỉ đổi giữa hai job, không đổi giữa chừng một job).

Module thuần (chỉ đọc/ghi settings.json khi được gọi), chạy được cả trong notebook Kaggle.
"""
from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from rmvideo.domain import sources

Validator = Callable[[str], str]
ON_OFF = ("0", "1")


@dataclass(frozen=True)
class Setting:
    key: str
    default: str
    group: str = "advanced"
    label: str = ""
    help: str = ""
    link: str = ""
    need: str = ""                                   # must | should | optional | ""
    options: tuple[tuple[str, str], ...] = ()        # (giá trị, nhãn) cho ô xổ xuống trên web
    choices: tuple[str, ...] = ()                    # giá trị hợp lệ; rỗng = không giới hạn danh sách
    validate: Validator | None = None                # chuẩn hoá hoặc ném ValueError (chạy sau `choices`)
    secret: bool = False                             # che trên web, không bao giờ gửi sang Kaggle
    reauth: bool = False                             # đổi phải nhập lại mật khẩu web (đổi được nơi dữ liệu/quyền đi tới)
    live: bool = False                               # áp dụng ngay cả khi đang có job chạy

    def check(self, value: str) -> str:
        """Giá trị đã chuẩn hoá để lưu, hoặc ValueError với câu báo cho người dùng."""
        if self.choices and value not in self.choices:
            raise ValueError(f"{self.key} chỉ nhận: {', '.join(self.choices)}")
        return self.validate(value) if self.validate else value

    def meta(self) -> tuple[str, str, str, str, str]:
        """Bộ (nhóm, nhãn, chú thích, link, mức cần) — định dạng config.META cũ."""
        return self.group, self.label, self.help, self.link, self.need


# ---------------- kiểm hợp lệ ----------------

def _regex(pattern: str, msg: str) -> Validator:
    def check(v: str) -> str:
        if not re.fullmatch(pattern, v):
            raise ValueError(msg)
        return v
    return check


def _times_opt(key: str) -> Validator:
    """Danh sách giờ HH:MM cách nhau dấu phẩy, hoặc trống."""
    inner = _regex(r"\s*([01]\d|2[0-3]):[0-5]\d(\s*,\s*([01]\d|2[0-3]):[0-5]\d)*\s*", f"{key} dạng 07:30,20:30 (giờ Việt Nam) hoặc trống")

    def check(v: str) -> str:
        return "" if not v.strip() else inner(v)
    return check


def _max_len(key: str, n: int) -> Validator:
    def check(v: str) -> str:
        if len(v) > n:
            raise ValueError(f"{key} tối đa {n} ký tự")
        return v
    return check


def _model(key: str) -> Validator:
    return _regex(r"[\w.\-/:@]{1,120}", f"{key}: tên model chỉ gồm chữ, số và . - _ / : @")


_ID_LIST = re.compile(r"\s*-?\d+(\s*,\s*-?\d+)*\s*")


def _id_list(key: str) -> Validator:
    def check(v: str) -> str:
        if not _ID_LIST.fullmatch(v):
            raise ValueError(f"{key} phải là các số chat_id cách nhau dấu phẩy")
        return v
    return check


def _asr_order(v: str) -> str:
    if not v or any(x.strip() not in ("groq", "gemini", "capcut") for x in v.split(",")):
        raise ValueError("ASR_ORDER là danh sách groq, gemini, capcut cách nhau dấu phẩy")
    return v


def _bgm_links(v: str) -> str:
    links = [x for x in re.split(r"[\s,]+", v) if x]
    bad = [x for x in links if not re.match(r"https?://[^\s/]+\.[^\s/]+", x)]
    if bad:
        raise ValueError(f"BGM_LINKS: không phải link: {bad[0][:60]}")
    return ",".join(dict.fromkeys(links))


def _kaggle_sources(v: str) -> str:
    """notebook:user/slug, dataset:user/slug hoặc slug (notebook của mình), cách nhau dấu phẩy."""
    for item in re.split(r"[,\s]+", v):
        if item and not re.fullmatch(r"(?:(?:notebook|dataset):)?[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)?", item):
            raise ValueError("KIDS_KAGGLE_SOURCES: mỗi mục dạng notebook:user/slug hoặc dataset:user/slug")
    return v


def _kaggle_user(v: str) -> str:
    """Nhận cả dạng dán link: https://www.kaggle.com/<tên>."""
    v = re.sub(r"(?i)^(https?://)?(www\.)?kaggle\.com/", "", v).strip("/@ ").split("/")[0].lower()
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,40}", v):
        raise ValueError("KAGGLE_USERNAME là tên tài khoản Kaggle (chữ, số, gạch dưới)")
    return v


def _per_day(v: str) -> str:
    if not (v.isdigit() and 1 <= int(v) <= 4):
        raise ValueError("AUTO_PER_DAY là số 1-4 (các khung giờ cách nhau ít nhất 3 tiếng)")
    return v


WEEKDAYS_VI = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")      # thứ Hai = 0 … Chủ nhật = 6 (datetime.weekday)


def _tz(v: str) -> str:
    from zoneinfo import ZoneInfo
    v = (v or "").strip()
    try:
        ZoneInfo(v)
    except Exception:
        raise ValueError("CEL_TZ phải là tên múi giờ IANA, vd America/New_York, America/Los_Angeles") from None
    return v


def _float_range(key: str, lo: float, hi: float) -> Validator:
    def check(v: str) -> str:
        try:
            x = float(v)
        except ValueError:
            raise ValueError(f"{key} là số từ {lo:g} đến {hi:g}") from None
        if not lo <= x <= hi:
            raise ValueError(f"{key} là số từ {lo:g} đến {hi:g}")
        return f"{x:g}"
    return check


def _weekly(v: str) -> str:
    """«CN 08:00» / «t7 19:30» -> «CN 08:00»; 0 / off / tắt / trống -> «0» (1.6.0, video tổng hợp tuần)."""
    s = " ".join(v.split()).upper()
    if s in ("", "0", "OFF", "TẮT"):
        return "0"
    m = re.fullmatch(r"(T[2-7]|CN) ?([01]?\d|2[0-3]):([0-5]\d)", s)
    if not m:
        raise ValueError("KIDS_WEEKLY dạng thứ + giờ Việt Nam: CN 08:00, T7 19:30 (T2…T7, CN); 0 = tắt")
    return f"{m.group(1)} {int(m.group(2)):02d}:{m.group(3)}"


def _int_range(key: str, lo: int, hi: int) -> Validator:
    def check(v: str) -> str:
        v = v.strip()
        if not (v.isdigit() and lo <= int(v) <= hi):
            raise ValueError(f"{key} là số {lo}-{hi}")
        return str(int(v))
    return check


def _each(norm: Callable[[str], str]) -> Validator:
    """Kiểm từng mục của danh sách (ném ValueError ở mục sai), lưu nguyên chuỗi người dùng nhập."""
    def check(v: str) -> str:
        for s in re.split(r"[,\s]+", v):
            norm(s)
        return v
    return check


def _platforms(v: str) -> str:
    got = [p for p in re.split(r"[,\s]+", v.lower()) if p]
    if not got or any(p not in sources.PLATFORMS for p in got):
        raise ValueError("AUTO_PLATFORMS: tick ít nhất một nguồn (facebook, tiktok)")
    return ",".join(p for p in sources.PLATFORMS if p in got)


def _digits(key: str, msg: str) -> Validator:
    def check(v: str) -> str:
        if not v.isdigit():
            raise ValueError(msg)
        return v
    return check


def _brand_color(v: str) -> str:
    v = v.strip()
    if v == "0":                                   # 0 = không dùng màu kênh (vàng như cũ)
        return v
    if v and not re.fullmatch(r"#?[0-9A-Fa-f]{6}", v):
        raise ValueError("BRAND_COLOR là mã màu dạng #FF8A00 (0 = vàng như cũ)")
    return ("#" + v.lstrip("#").upper()) if v else ""


_PUBLIC_URL = _regex(r"https?://[^\s/?#]+(/[^\s]*)?", "PUBLIC_URL phải là link http(s)://tên-miền của web bot")
_PROXY = _regex(r"(https?|socks4a?|socks5h?)://\S+", "YTDLP_PROXY dạng http://user:pass@ip:port hoặc socks5://ip:port")


# ---------------- schema (thứ tự = thứ tự cũ của config.EDITABLE) ----------------
S = Setting
_ONOFF_OPTS = (("1", "Bật"), ("0", "Tắt"))

SCHEMA: tuple[Setting, ...] = (
    S("GEMINI_API_KEY", "", "api", "Key Gemini (Google AI Studio)",
      help="AI viết lời, chọn ảnh bìa, kiểm nguyên liệu. Không có key thì bot chỉ tải/cắt video, không viết lời được.",
      link="https://aistudio.google.com/apikey", need="must", secret=True, live=True),
    S("GEMINI_MODEL", "gemini-3.5-flash-lite", "advanced", "Model Gemini viết lời",
      validate=_model("GEMINI_MODEL"), live=True),        # live: lỗi 404 tự đổi model giữa job
    S("GEMINI_FALLBACK_MODELS", "gemini-3.1-flash-lite,gemini-3.6-flash", "advanced",
      "Model Gemini dự phòng (khi quá tải / hết lượt)",
      help="Model chính báo quá tải (503) hay hết lượt trong ngày thì thử lần lượt các model này (cách nhau dấu phẩy, "
           "để trống = không thử). Mỗi model có hạn mức riêng. gemini-3.6-flash bot tự đặt mức suy nghĩ «low» cho nhanh.",
      validate=_each(lambda v: _model("GEMINI_FALLBACK_MODELS")(v) if v else v), live=True),
    S("OPENROUTER_API_KEY", "", "api", "Key OpenRouter",
      help="Dự phòng viết lời khi Gemini lỗi/hết hạn mức (model miễn phí).", link="https://openrouter.ai/settings/keys",
      need="optional", secret=True, live=True),
    S("OPENROUTER_MODEL", "auto", "advanced", "Model OpenRouter", help="auto = tự dò model miễn phí đang hoạt động.",
      options=(("auto", "auto (tự dò model miễn phí)"),), validate=_model("OPENROUTER_MODEL"), live=True),
    S("GROQ_API_KEY", "", "api", "Key Groq", help="Bóc lời (Whisper) khi KHÔNG dùng Kaggle hoặc Kaggle lỗi. Miễn phí.",
      link="https://console.groq.com/keys", need="optional", secret=True, live=True),
    S("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo", "advanced", "Model Whisper của Groq",
      validate=_model("GROQ_WHISPER_MODEL"), live=True),
    S("GEMINI_ASR_MODEL", "gemini-3.5-transcribe", "advanced", "Model Gemini bóc lời",
      validate=_model("GEMINI_ASR_MODEL"), live=True),
    S("ASR_ORDER", "groq,gemini,capcut", "advanced", "Thứ tự nguồn bóc lời",
      help="groq, gemini, capcut; nguồn thiếu key tự bỏ qua.",
      options=(("groq,gemini,capcut", "Groq → Gemini → CapCut"), ("gemini,groq,capcut", "Gemini → Groq → CapCut"),
               ("gemini,capcut", "Gemini → CapCut"), ("groq,capcut", "Groq → CapCut")),
      validate=_asr_order, live=True),
    S("ASR_VOCAB", "", "advanced", "Từ điển món / tên riêng", help="Cách nhau dấu phẩy, để bóc lời viết đúng.",
      validate=_max_len("ASR_VOCAB", 3000), live=True),
    S("YTDLP_COOKIES", "", "api", "Cookies tải video",
      help="Chỉ khi tải lỗi «cần đăng nhập». Dán nội dung cookies.txt (tiện ích Get cookies.txt LOCALLY) của tài "
           "khoản PHỤ.", need="optional", secret=True, live=True),
    S("YTDLP_PROXY", "", "api", "Proxy tải video", help="http://user:pass@ip:port hoặc socks5://… Chỉ khi bị chặn IP.",
      need="optional", secret=True, validate=_PROXY, reauth=True, live=True),
    S("TTS_RATE", "+8%", "voice", "Tốc độ đọc (edge)", help="Dạng +8% / -5%.",
      validate=_regex(r"[+-]\d{1,3}%", "TTS_RATE phải dạng +8% hoặc -5%")),
    S("TTS_PITCH", "+0Hz", "voice", "Cao độ (edge)", help="Dạng +2Hz / -3Hz.",
      validate=_regex(r"[+-]\d{1,3}Hz", "TTS_PITCH phải dạng +2Hz hoặc -3Hz")),
    S("TTS_PROVIDER", "vieneu", "voice", "Nguồn giọng đọc",
      options=(("vieneu", "VieNeu giọng miền Nam, đọc trên Kaggle (mặc định; chưa có Kaggle / lỗi -> đọc trên Botkeep nếu đã "
                          "setup_vieneu, không thì Edge)"),
               ("edge", "Edge TTS (Hoài My; lỗi thì đoạn đó đọc bằng CapCut)"),
               ("capcut", "CapCut (lỗi thì đọc bằng edge-tts)")),
      choices=("vieneu", "edge", "capcut")),
    S("VIENEU_VOICE_FEMALE", "Mỹ Duyên", "voice", "Giọng nữ VieNeu",
      options=(("Mỹ Duyên", "Mỹ Duyên (đọc truyện)"), ("Thục Đoan", "Thục Đoan (kể chuyện)"),
               ("Thùy Dung", "Thùy Dung (tin tức, đọc nhanh)"), ("Kim Thanh", "Kim Thanh (đọc truyện)"),
               ("clone", "Giọng nhân bản (đoạn mẫu tải lên bên dưới)")),
      validate=_max_len("VIENEU_VOICE_FEMALE", 40)),
    S("VIENEU_VOICE_MALE", "Adam", "voice", "Giọng nam VieNeu",
      options=(("Adam", "Adam (tự nhiên)"), ("Thái Sơn", "Thái Sơn (kể chuyện)"), ("Minh Triết", "Minh Triết (tin tức)"),
               ("Đức Trí", "Đức Trí (đọc truyện)"), ("clone", "Giọng nhân bản (đoạn mẫu tải lên bên dưới)")),
      validate=_max_len("VIENEU_VOICE_MALE", 40)),
    S("VOICE_QA", "1", "voice", "Nghe lại giọng VieNeu",
      help="Whisper trên GPU Kaggle nghe lại từng câu VieNeu đọc; câu đọc sai / lặp thì đọc lại (tối đa 2 lần).",
      options=_ONOFF_OPTS, choices=ON_OFF),
    S("KAGGLE_USE", "1", "kaggle", "Dùng Kaggle cho phần nặng",
      options=(("1", "Bật: đọc giọng + tách giọng + dựng chạy trên Kaggle (lỗi thì chạy trên Botkeep)"),
               ("0", "Tắt: mọi thứ chạy trên Botkeep")), choices=ON_OFF),
    S("KAGGLE_ANALYZE", "1", "kaggle", "Bóc lời + phân tích hình trên Kaggle",
      options=(("1", "Bật: bóc lời (Whisper nghe giọng đã tách khỏi nhạc) + phân tích hình trên Kaggle"),
               ("0", "Tắt: bóc lời bằng Groq/Gemini + phân tích hình trên Botkeep")), choices=ON_OFF),
    S("KAGGLE_ASR", "large-v3", "kaggle", "Model bóc lời trên Kaggle",
      options=(("large-v3", "Whisper large-v3 (mặc định, mọi ngôn ngữ)"),
               ("phowhisper", "PhoWhisper-large (VinAI, tinh chỉnh tiếng Việt; cần notebook rmvideo-phowhisper đã chạy)")),
      choices=("large-v3", "phowhisper")),
    S("VOICE_SEP_MODEL", "kim", "kaggle", "Model tách giọng gốc trên Kaggle",
      help="auto: phiên phân tích Kaggle (GPU) tách bằng Mel-Band RoFormer (đo trên hỗn hợp tổng hợp: giọng sót ngang "
           "Kim_Vocal_2, tiếng xèo lúc có lời mất ít hơn 0,3-0,7 dB), lỗi / quá 7 phút thì Kim_Vocal_2. Tốn thêm cài gói "
           "audio-separator + tải model 913MB mỗi phiên phân tích; CHƯA chạy thử trên Kaggle thật nên mặc định vẫn kim — "
           "bật auto rồi xem log một video («Tách giọng AI (RoFormer)» hay «RoFormer lỗi»). Botkeep luôn dùng Kim_Vocal_2.",
      options=(("kim", "Kim_Vocal_2 mọi nơi (mặc định, như cũ)"),
               ("auto", "Thử nghiệm: RoFormer trên Kaggle GPU, dự phòng Kim_Vocal_2")),
      choices=("kim", "auto")),
    S("SFX_SEP", "1", "kaggle", "Bỏ nhạc gốc, giữ tiếng động (kênh bếp)",
      help="Sau khi bỏ giọng người gốc, Kaggle GPU tách tiếng nền thành nhạc / tiếng động bằng model Bandit và chỉ giữ tiếng "
           "động (xèo xèo, dao thớt, nước sôi); nhạc gốc bỏ hẳn nên bot tự lót nhạc Lyria dưới lời. Gốc không có nhạc thì "
           "giữ nguyên. Trọng số model giấy phép CC BY-NC 4.0 (phi thương mại): KHI BẬT KIẾM TIỀN cho kênh thì chuyển về "
           "0. Lỗi / không có GPU thì giữ tiếng nền như cũ.",
      options=(("1", "Bật (kênh chưa kiếm tiền)"), ("0", "Tắt: giữ nhạc gốc trong tiếng nền như cũ")),
      choices=("0", "1")),
    S("INTERP", "1", "kaggle", "Nội suy khung khi kéo chậm video gốc",
      help="Video gốc ngắn hơn thời lượng cần thì bị kéo chậm tới 1,4 lần: khung hình bị lặp, chuyển động giật. Dựng trên "
           "Kaggle GPU thì RIFE 4.25 (MIT) chèn khung giữa mỗi cặp khung trước khi dựng (đo 21/11: khung đoán sát khung "
           "thật hơn lặp khung 5-6 dB PSNR). Chỉ khi kéo chậm từ 1,1 lần; quá 5 phút hoặc lỗi thì dựng như cũ.",
      options=(("1", "Bật"), ("0", "Tắt")), choices=("0", "1")),
    S("VOICE_LEAD_TRIM", "0", "voice", "Cắt khoảng lặng đầu mỗi mẩu giọng",
      help="Bỏ ~0,1 giây im lặng ở đầu mỗi mẩu giọng TTS cho lời vào sát nhịp hình (giữ 0,05 giây). Bản 1.3.0 bật sẵn, phản "
           "hồi 21/11 nghe «tiếng bị sớm» nên giờ mặc định tắt.",
      options=(("0", "Tắt (mặc định)"), ("1", "Bật")), choices=("0", "1")),
    S("IMG_UPSCALE", "lanczos", "kids", "Cách phóng ảnh truyện bé",
      help="lanczos: phóng thường + làm nét (mặc định). esrgan: Real-ESRGAN trên Kaggle GPU (viền, mắt nét hơn, kèm bản 2160x3840 "
           "cho Ken Burns) — bản 1.3.0 bật sẵn, phản hồi 21/11 thấy ảnh «cảm giác nhựa» nên giờ mặc định tắt.",
      options=(("lanczos", "Phóng thường (mặc định)"), ("esrgan", "Real-ESRGAN")), choices=("lanczos", "esrgan")),
    S("KAGGLE_USERNAME", "", "api", "Tên tài khoản Kaggle",
      help="Dán link kaggle.com/<tên> hoặc gõ tên. Dùng cùng token bên dưới.", link="https://www.kaggle.com/settings",
      need="should", validate=_kaggle_user, reauth=True, live=True),
    S("KAGGLE_API_TOKEN", "", "api", "Token Kaggle",
      help="Kaggle → Settings → API → Generate New Token. Cho phép tách giọng, bóc lời, đọc giọng VieNeu và dựng trên "
           "GPU miễn phí (30 giờ/tuần). Thiếu thì mọi thứ chạy trên Botkeep (chậm hơn nhiều).",
      link="https://www.kaggle.com/settings", need="should", secret=True, reauth=True, live=True),
    S("CEL_KAGGLE_USERNAME", "", "api", "Kaggle riêng kênh hoạt hình · tên tài khoản",
      help="Tuỳ chọn (1.17.0): tài khoản Kaggle THỨ HAI chỉ cho hoạt hình cel — phiên CPU của kênh không chiếm chỗ và không "
           "chịu hàng chờ / giờ nghỉ của tài khoản chính. Trống = dùng chung tài khoản ở trên. Tên bot tự lấy theo token, ô "
           "này chỉ dự phòng.", link="https://www.kaggle.com/settings", need="optional", validate=_kaggle_user, reauth=True,
      live=True),
    S("CEL_KAGGLE_API_TOKEN", "", "api", "Kaggle riêng kênh hoạt hình · token",
      help="Token của tài khoản thứ hai (Kaggle → Settings → API Tokens). Tài khoản phải xác minh số điện thoại (notebook cần "
           "Internet để tải Kokoro); không cần GPU. Trống = dùng KAGGLE_API_TOKEN. Điền - để xoá.",
      link="https://www.kaggle.com/settings", need="optional", secret=True, reauth=True, live=True),
    S("CAPCUT_VOICE_FEMALE", "multi_female_yangguangnv_uranus_bigtts", "voice", "Giọng nữ CapCut",
      validate=_regex(r"[\w.\-]{1,80}", "CAPCUT_VOICE_FEMALE là mã giọng CapCut (chữ, số, _ . -)")),
    S("CAPCUT_VOICE_MALE", "multi_male_felipe_uranus_bigtts", "voice", "Giọng nam CapCut",
      validate=_regex(r"[\w.\-]{1,80}", "CAPCUT_VOICE_MALE là mã giọng CapCut (chữ, số, _ . -)")),
    S("VOICE_SEPARATION", "1", "video", "Tách giọng gốc bằng AI", help="Tắt = chỉ hạ tiếng nền lúc người gốc nói.",
      options=(("1", "Bật (tách giọng AI các đoạn có lời, tối đa 45s lời)"), ("0", "Tắt")), choices=ON_OFF),
    S("VOICE_HUMANIZE", "1", "voice", "Làm giọng bớt chất AI", help="Ấm hơn, bớt chói, có không gian phòng.",
      options=_ONOFF_OPTS, choices=ON_OFF),
    S("SPEECH_STYLE", "mien_nam", "voice", "Giọng văn", help="Miền Nam, miền Tây hay phổ thông.",
      options=(("mien_nam", "Miền Nam (mình, mọi người, nha, nè) — mặc định"), ("mien_tay", "Miền Tây (tui, bà con, nè, nghen)"),
               ("pho_thong", "Phổ thông")),
      choices=("mien_tay", "mien_nam", "pho_thong")),
    S("PUBLIC_URL", "", "api", "Link web của bot",
      help="Ví dụ https://ten-may.bot-keep.xyz. Cần để Kaggle tải file bạn upload, Telegram gửi link tải video lớn.",
      need="should", validate=_PUBLIC_URL, reauth=True, live=True),
    S("BRAND_NAME", "Bếp Đong Đủ", "brand", "Tên kênh (màn kết)", help="Nhập 0 = không có màn kết. Màn kết chỉ hiện khi Cách kết video = Màn kết.",
      validate=_max_len("BRAND_NAME", 60)),
    S("BRAND_LOGO", "1", "brand", "Gắn logo", help="Logo tải lên ở cuối trang cài đặt; chưa tải thì dùng logo Bếp Đong Đủ.", options=_ONOFF_OPTS,
      choices=ON_OFF),
    S("BRAND_INTRO", "1", "brand", "Hiện tiêu đề 3 giây đầu", options=_ONOFF_OPTS, choices=ON_OFF),
    S("SUBS", "1", "video", "Phụ đề video bếp",
      help="Tắt: video làm tự động / gửi qua Telegram, Zoom không in lời đọc lên hình (thẻ nguyên liệu, chữ hook vẫn giữ). "
           "Trang web vẫn chọn được từng video.", options=_ONOFF_OPTS, choices=ON_OFF),
    S("SUB_STYLE", "karaoke", "video", "Kiểu phụ đề",
      options=(("karaoke", "Karaoke (sáng dần theo giọng)"), ("box", "Hộp nền đen"), ("outline", "Chữ trắng viền đen"),
               ("plain", "Vàng gọn")), choices=("karaoke", "box", "outline", "plain")),
    S("COVER", "1", "video", "Tự tạo ảnh bìa",
      options=(("1", "Bật (khung đẹp nhất + tiêu đề; AI chọn ảnh nếu có key Gemini)"), ("0", "Tắt")), choices=ON_OFF),
    S("TEXT_DETECT", "heuristic", "video", "Dò chữ in cứng trên video",
      options=(("heuristic", "Heuristic (mặc định, không cần cài)"), ("ocr", "Model OCR (bắt chữ màu, cần setup_offline)")),
      choices=("heuristic", "ocr")),
    S("TEXT_INPAINT", "1", "video", "Xoá chữ in cứng bằng AI (LaMa) khi phân tích trên Kaggle",
      help="1: Kaggle (GPU) vẽ lại nền ở dải chữ gốc bằng big-lama.pt rồi gửi video sạch về, phụ đề mới đặt lên nền thật "
           "thay vì ô mờ; chỉ vẽ lại chỗ có chữ thật, tay/đồ ăn đi qua dải giữ nguyên. band: vẽ lại cả dải như bản cũ "
           "(khi nguồn có chữ trong ô nền màu). Chỉ khi KAGGLE_ANALYZE bật; lỗi thì che mờ như cũ. 0: luôn che mờ.",
      options=(("1", "Bật (mặc định): Kaggle xoá chữ bằng LaMa, chỉ chỗ có chữ"),
               ("band", "Bật, vẽ lại cả dải chữ như bản cũ"), ("0", "Tắt: che mờ như cũ")), choices=("0", "1", "band")),
    S("FRAMING_AUTO", "1", "video", "Khung dọc theo nội dung",
      help="Nguồn có dải đen thì bỏ dải đen; nguồn ngang (16:9) thì cắt khung 9:16 theo vùng có tay / chảo, hoạt động rải "
           "khắp khung thì đặt nguyên khung lên nền mờ thay vì cắt mất 2/3 hình. Nguồn dọc bình thường: cắt giữa như cũ.",
      options=(("1", "Bật (mặc định, 1.1.2)"), ("0", "Tắt: luôn phóng to rồi cắt giữa như trước")), choices=("0", "1")),
    S("TALK_ZOOM", "0", "video", "Cảnh người gốc nói vào máy",
      help="Bật: kế hoạch dựng (REMAKE_STYLE) đẩy cận neo đáy ở các khúc người gốc đang nói mà mặt to ở phần trên khung (dò "
           "mặt YuNet trên ảnh thu nhỏ), để lời Việt không chạy trên môi người khác. Hợp nguồn «vừa nói vừa làm món» (tay, "
           "thớt ở dưới). Tắt mặc định: đo 20/11 trên video hai người dẫn đứng nói, cận neo đáy chỉ còn thân người cụt đầu, "
           "và chưa có tín hiệu rẻ nào phân biệt «tay đang làm» với «đứng nói, vung tay».",
      options=(("0", "Tắt (mặc định)"), ("1", "Bật: cận xuống tay / món khi người gốc nói vào máy")), choices=("0", "1")),
    S("SCENE_ANALYSIS", "light", "video", "Mức phân tích hình", help="light nhanh nhất; full kỹ nhất (chậm trên Botkeep).",
      options=(("light", "Nhẹ (mặc định): chỉ đọc khung chính — dò chữ in cứng, ảnh bìa, ảnh cho AI; không căn câu "
                         "theo chuyển cảnh. Video 220s trên Botkeep ~20 giây"),
               ("fast", "Vừa: thêm dò chuyển cảnh để câu mới bắt đầu đúng lúc đổi cảnh (~200 giây)"),
               ("full", "Kỹ: giải mã mọi khung như bản cũ (~380 giây)")),
      choices=("light", "fast", "full")),
    S("VIENEU_LOCAL", "1", "voice", "Giọng VieNeu đọc ngay trên Botkeep khi Kaggle kẹt / lỗi",
      help="Cần cài một lần bằng lệnh setup_vieneu (~600MB ổ đĩa, ~1,4GB RAM lúc đọc). Chưa cài thì ô này không có tác "
           "dụng: Kaggle không dùng được thì đọc bằng giọng edge như cũ. Không đọc được giọng nhân bản.",
      options=(("1", "Bật (mặc định): đã cài thì remake giữ đúng giọng VieNeu khi Kaggle không dùng được"),
               ("0", "Tắt: Kaggle không dùng được thì đọc bằng giọng edge")), choices=ON_OFF),
    S("TTS_OFFLINE", "0", "voice", "Giọng offline dự phòng (Piper)",
      help="Khi CapCut và edge-tts đều lỗi (cần lệnh setup_offline).",
      options=(("0", "Tắt"), ("1", "Bật giọng Piper khi CapCut + edge đều lỗi (xem lưu ý giấy phép)")), choices=ON_OFF),
    S("TEASER", "1", "video", "Đoạn mở đầu 2 giây cảnh thành phẩm + câu hook", help="Chỉ video nấu ăn có lời.",
      options=(("1", "Bật: video nấu ăn có lời mở đầu bằng 2 giây cảnh thành phẩm hấp dẫn nhất (ưu tiên cắn, kéo sợi, "
                     "rưới sốt) + câu hook (cần key Gemini)"),
               ("0", "Tắt: mở đầu như video gốc")), choices=ON_OFF),
    S("HOOK_PICK", "1", "video", "Chọn câu hook mạnh nhất",
      help="AI viết thêm ~8 câu mở đầu nhiều kiểu (vấn đề, mẹo, kết quả, tò mò, con số), chấm điểm, chọn câu mạnh nhất.",
      options=(("1", "Bật: viết nhiều câu hook rồi chọn (thêm 2 lượt Gemini mỗi video)"),
               ("0", "Tắt: dùng câu hook viết cùng kịch bản")), choices=ON_OFF),
    S("NO_SPEECH", "music", "video", "Video không lời", help="Chèn nhạc nền (mặc định) hay để AI viết lời.",
      options=(("music", "Chèn nhạc nền (mặc định): không thêm lời, tránh nói sai sự thật của video gốc"),
               ("narrate", "AI xem hình rồi viết lời đọc (cách cũ)")), choices=("music", "narrate")),
    S("BGM_SOURCE", "lyria", "video", "Nguồn nhạc nền kênh bếp",
      help="Nhạc cho video không lời và nhạc lót dưới lời đọc. Lyria: nhạc tự tạo bằng Lyria RealTime (key Gemini, free) "
           "theo món — chiên xào / đường phố sôi động, đồ uống thư giãn, canh cháo bánh ấm cúng; tạo dần trong nền, gõ "
           "cook_bgm để tạo đủ kho ngay; đẩy lên Kaggle (dataset rmvideo-cook-bgm), không cần PUBLIC_URL, không bị "
           "Facebook / TikTok tắt tiếng vì bản quyền. Kho chưa có bài thì dùng thư viện 🎵 Nhạc nền của bạn.",
      options=(("lyria", "Kho Lyria tự tạo theo món (mặc định, giống truyện bé)"),
               ("files", "Chỉ thư viện 🎵 Nhạc nền của bạn (link / file tải lên, như trước)")),
      choices=("lyria", "files"), live=True),
    S("BGM_LINKS", "", "video", "Thư viện nhạc nền (link)", help="Quản lý dễ hơn ở mục 🎵 Nhạc nền.",
      validate=_bgm_links, live=True),
    S("VOICE_BED", "on", "video", "Nhạc lót dưới lời đọc",
      help="Video có lời đọc: lót một bài trong thư viện 🎵 Nhạc nền thật nhỏ dưới giọng, tự hạ khi đang đọc hoặc khi "
           "tiếng gốc to; video gốc đã có nhạc thì không lót thêm. CHỈ dùng nhạc miễn phí bản quyền (vd YouTube Audio "
           "Library): nhạc có bản quyền bị YouTube nhận diện, TikTok / Facebook tắt tiếng.",
      options=(("on", "Bật (bản 1.0.0)"), ("off", "Tắt")), choices=("on", "off")),
    S("BGM_ORIG", "off", "video", "Tiếng gốc khi chèn nhạc",
      options=(("off", "Chỉ nhạc mới (mặc định): bỏ tiếng gốc, tránh hai bản nhạc chồng nhau"),
               ("low", "Giữ tiếng gốc nhỏ dưới nhạc (video ASMR: tiếng xèo, tiếng dao)"),
               ("keep", "Giữ tiếng gốc to, nhạc mới nằm dưới và tự nhỏ lại khi tiếng gốc to")),
      choices=("off", "low", "keep")),
    S("OST_AUTO", "0", "video", "AI đề xuất đoạn giữ tiếng gốc", help="Tiếng xèo, câu cảm thán…",
      options=(("0", "Tắt (chỉ khi bạn chọn trong màn duyệt)"), ("1", "AI được đề xuất đoạn giữ tiếng gốc")),
      choices=ON_OFF),
    S("SUB_TIMING", "spread", "video", "Canh thời gian phụ đề",
      options=(("spread", "Theo khoảng có tiếng của giọng (mặc định, lệch ~70ms, không gọi mạng)"),
               ("stt", "Nghe lại bằng STT CapCut (lệch ~85ms, chậm thêm 7-11 giây)")), choices=("spread", "stt")),
    S("REVIEW_SCRIPT", "0", "video", "Luôn dừng cho duyệt kịch bản",
      options=(("0", "Tắt"), ("1", "Luôn dừng cho duyệt kịch bản")), choices=ON_OFF),
    S("CUT_PROMO", "1", "video", "Cắt quảng cáo cuối video gốc",
      options=(("1", "Bật (cắt quảng cáo sản phẩm của người gốc ở cuối)"), ("0", "Tắt")), choices=ON_OFF),
    S("QUALITY", "balanced", "video", "Chất lượng dựng",
      options=(("fast", "Nhanh: luôn 720p, superfast (nhanh ~2.3 lần)"),
               ("balanced", "Cân bằng (mặc định): 1080p, máy chậm thì tự ra 720p"),
               ("high", "Chuẩn TVC: luôn 1080p, preset medium (chậm ~2x)")), choices=("fast", "balanced", "high")),
    # ---- bản 42: phong cách remake, bài đăng có công thức, nhận diện kênh; bản 43: mặc định = bộ «Bếp Đong Đủ» ----
    S("REMAKE_STYLE", "strong", "style", "Phong cách dựng lại",
      help="Nhẹ: đổi cỡ khung, bỏ thời gian chết, tua nhanh đoạn chờ, màu kênh. Mạnh: thêm điểm danh nguyên liệu, "
           "tóm tắt cuối, đảo thứ tự có luật (các bước nấu luôn đúng thứ tự).",
      options=(("off", "Tắt (dựng như bản gốc, như trước)"), ("light", "Nhẹ: đổi nhịp, khung hình, giữ thứ tự"),
               ("strong", "Mạnh: thêm đảo thứ tự có kiểm soát (nấu ăn / review)")), choices=("off", "light", "strong")),
    S("REMAKE_PACE", "fast", "style", "Nhịp đổi khung hình",
      help="1.13.0 (như truyện bé 1.12.0 — bài «3 nhà tù của Shorts»: video thoát mức 1k đổi thứ trên màn hình ~13 lần / 10 "
           "giây, video kẹt chỉ ~4): «Nhanh» — đổi cỡ khung (rộng / cận / trung / cận chặt) khoảng mỗi 1,2-2,4 giây như "
           "nhiều máy quay; «Vừa» — 2,5-6 giây như trước. Cần Phong cách dựng lại ≠ Tắt.",
      options=(("fast", "Nhanh: đổi khung ~1,2-2,4 giây (mặc định)"), ("normal", "Vừa: 2,5-6 giây (như trước 1.13)")),
      choices=("fast", "normal")),
    S("POST_RECIPE", "1", "style", "Công thức trong bài đăng",
      help="Nguyên liệu + cách làm; chỉ in định lượng đối chiếu được với lời gốc (cần key Gemini).",
      options=(("0", "Tắt"), ("1", "Bật (video nấu ăn)")), choices=ON_OFF),
    S("TIPS", "video", "style", "Mẹo hay",
      options=(("off", "Tắt"), ("post", "Trong bài đăng"), ("video", "Bài đăng + thẻ «💡 MẸO» trên video")),
      choices=("off", "post", "video")),
    S("QTY_CHECK", "strict", "style", "Định lượng không đối chiếu được",
      options=(("strict", "Chặt: bỏ số, ghi «vừa đủ»; số mâu thuẫn thì không tự đăng"),
               ("soft", "Mềm: in kèm «(ước lượng)», chỉ ghi chú")), choices=("strict", "soft")),
    S("TIME_SKIP_LABEL", "auto", "style", "Chữ ở đoạn tua nhanh",
      options=(("auto", "Tự động: «⏩ 30 PHÚT SAU» khi lời gốc có thời gian, không thì chỉ ⏩"),
               ("icon", "Chỉ biểu tượng ⏩"), ("off", "Tắt")), choices=("auto", "icon", "off")),
    S("SHORT_VERSION", "on", "style", "Thêm bản ngắn ≤ 90 giây (Reels)",
      help="Video nấu ăn dài hơn 90 giây: thêm một bản giữ các bước chính + điểm danh nguyên liệu (cần key Gemini).",
      options=(("off", "Tắt"), ("on", "Bật: ra thêm «Bản ngắn» sau bản đầy đủ")), choices=("off", "on")),
    S("REEL_LEN", "60", "style", "⚡ Reel ngắn: độ dài tối đa",
      help="Chế độ «⚡ Reel ngắn» (nút riêng khi chọn thời lượng; chỉ ra MỘT video): video nấu ăn dài hơn mức này được rút "
           "còn các bước chính + điểm danh nguyên liệu + cảnh món (cần key Gemini). Không nhét vừa thì tự nới tới 90 giây.",
      options=(("45", "45 giây"), ("60", "60 giây (mặc định)"), ("90", "90 giây")), choices=("45", "60", "90")),
    S("REEL_SHOTS", "1", "style", "⚡ Reel ngắn: mở đầu nhiều cảnh",
      help="Đoạn mở đầu thành 2-3 cảnh nối nhanh: thao tác nấu (xào, chiên) rồi mới tới món đã xong. Tắt: một cảnh món "
           "như video thường. Cần «Đoạn mở đầu» đang bật.",
      options=_ONOFF_OPTS, choices=ON_OFF),
    S("REEL_CTA", "Lưu lại để nấu theo nha, công thức đầy đủ ở phần mô tả", "style", "⚡ Reel ngắn: lời kết",
      help="Một câu đọc trên cảnh món cuối của reel (đọc cả khi Cách kết video = Kết lặp). Nhập 0 = không có.",
      validate=_max_len("REEL_CTA", 120)),
    S("REEL_ASK", "1", "style", "⚡ Reel ngắn: câu hỏi đầu bài đăng",
      help="Thêm một câu hỏi mời bình luận ngay sau caption (Facebook, YouTube), đổi câu theo từng video — ví dụ «Bạn "
           "chấm công thức này mấy điểm? 👇».",
      options=_ONOFF_OPTS, choices=ON_OFF),
    S("BRAND_COLOR", "#F28C28", "brand", "Màu kênh", help="Mã màu #RRGGBB: chữ đang đọc của phụ đề, khung chữ, thẻ, ảnh bìa. "
      "Nhập 0 = vàng như cũ.", validate=_brand_color),
    S("BRAND_LOOK", "auto", "brand", "Tông màu video",
      help="Tự động (bản 1.0.0): đo màu video gốc rồi chọn — ánh sáng lạnh / ám xanh → Ấm mộc; tối, màu nhạt hoặc đã "
           "ám vàng → Tươi sáng; còn lại → Gốc. Ảnh bìa cùng tông với video.",
      options=(("auto", "Tự động theo từng video"), ("goc", "Gốc (công thức màu hiện tại)"), ("am_moc", "Ấm mộc"),
               ("tuoi_sang", "Tươi sáng"), ("dien_anh", "Điện ảnh")),
      choices=("auto", "goc", "am_moc", "tuoi_sang", "dien_anh")),
    S("BRAND_GRAIN", "0", "brand", "Hạt phim nhẹ", help="Chỉ ở bản 1080p (720p hạt bị nén thành khối).",
      options=_ONOFF_OPTS, choices=ON_OFF),
    S("BRAND_TAGLINE", "Đong đủ, nấu là ngon", "brand", "Câu dưới tên kênh (màn kết)", help="Nhập 0 = không có.", validate=_max_len("BRAND_TAGLINE", 60)),
    S("BRAND_CLOSE", "Đong đủ là ngon, cả nhà nấu thử nha", "brand", "Câu chốt đọc cuối video",
      help="Ví dụ «Chúc cả nhà nấu ngon nha». Nhập 0 = không có. Không kêu gọi đăng ký/theo dõi (bị bỏ qua nếu có). "
           "Chỉ đọc khi Cách kết video = Màn kết (kết lặp không đọc).",
      validate=_max_len("BRAND_CLOSE", 120)),
    S("BRAND_SERIES", "Hôm nay nấu gì", "brand", "Tên loạt video (ảnh bìa)", help="Ví dụ «CÔNG THỨC CHUẨN»: ảnh bìa ghi kèm số tập. Nhập 0 = không có.",
      validate=_max_len("BRAND_SERIES", 40)),
    S("BRAND_ENDING", "loop", "brand", "Cách kết video",
      help="1.13.0 (như truyện bé 1.12.0: Short không cần «cảm ơn đã xem», báo trước «sắp hết» là người xem vuốt đi và video "
           "không tự lặp): «Kết lặp» — video hết trên cảnh món thành phẩm (đẩy cận chậm), không màn kết tên kênh, không âm "
           "hiệu, không đọc câu chốt; video tự lặp về cảnh món ở đầu. Logo kênh vẫn ở góc suốt video. «Màn kết» — như trước: "
           "đọc câu chốt (BRAND_CLOSE), 2,2 giây tên kênh + câu dưới tên + âm hiệu.",
      options=(("loop", "Kết lặp: hết trên cảnh món, video tự lặp (mặc định)"),
               ("card", "Màn kết: câu chốt + tên kênh + âm hiệu (như trước 1.13)")), choices=("loop", "card")),
    S("BRAND_STING", "1", "brand", "Âm hiệu màn kết", help="Tệp âm thanh ≤1,5 giây tải lên ở cuối trang cài đặt; chưa tải thì dùng âm hiệu Bếp Đong Đủ. Chỉ khi Cách kết video = Màn kết.",
      options=_ONOFF_OPTS, choices=ON_OFF),
    S("COVER_TEMPLATE", "kenh", "brand", "Mẫu ảnh bìa",
      options=(("goc", "Gốc"), ("kenh", "Theo kênh: vạch màu kênh, logo, tên loạt + số tập")), choices=("goc", "kenh")),
    S("SOURCE_CREDIT", "0", "video", "Ghi nguồn vào nội dung đăng",
      options=(("0", "Tắt (mặc định)"), ("1", "Bật (ghi nguồn + Giọng đọc AI)")), choices=ON_OFF),
    S("ALLOWED_SOURCES", "", "telegram", "Kênh gốc được phép", help="Tên kênh/uploader; trống = mọi kênh.",
      validate=_max_len("ALLOWED_SOURCES", 2000), live=True),
    S("ALLOWED_USERS", "", "telegram", "Người được dùng bot Telegram",
      help="chat_id cách nhau dấu phẩy (nhắn bot để biết id). Trống = bot từ chối tất cả.", need="should",
      validate=_id_list("ALLOWED_USERS"), reauth=True, live=True),
    S("ADMIN_CHAT_ID", "", "telegram", "Chat nhận cảnh báo", help="Trống = người đầu tiên trong danh sách trên.",
      validate=_id_list("ADMIN_CHAT_ID"), reauth=True, live=True),
    # ---- bản 1.0.0: thông báo cho job làm trên web / tự đăng; kênh Zoom ----
    S("NOTIFY_JOBS", "1", "telegram", "Báo job làm trên web / tự đăng",
      help="Video xong (kèm link tải), lỗi, chờ duyệt kịch bản: gửi về Telegram (chat nhận cảnh báo) và Zoom (người "
           "nhận thông báo). Trước đây chỉ job gửi từ Telegram mới được báo.",
      options=(("1", "Bật"), ("0", "Tắt")), choices=ON_OFF, live=True),
    S("ZOOM_CLIENT_ID", "", "api", "Zoom · Client ID", help="Zoom Marketplace → app General → App Credentials.",
      link="https://marketplace.zoom.us/develop/create", need="optional", validate=_max_len("ZOOM_CLIENT_ID", 200),
      live=True),
    S("ZOOM_CLIENT_SECRET", "", "api", "Zoom · Client Secret", need="optional", secret=True, reauth=True, live=True),
    S("ZOOM_BOT_JID", "", "api", "Zoom · Bot JID", help="Features → Surface → Team Chat → Chatbot (dạng …@xmpp.zoom.us). "
      "Bot endpoint URL đặt là <Link web của bot>/zoom/events.", need="optional",
      validate=_max_len("ZOOM_BOT_JID", 200), live=True),
    S("ZOOM_SECRET_TOKEN", "", "api", "Zoom · Secret Token", help="Features → Access → Secret Token (kiểm chữ ký tin Zoom gửi về).",
      need="optional", secret=True, reauth=True, live=True),
    S("ZOOM_APP_TYPE", "user", "zoom", "Kiểu app Zoom",
      options=(("user", "User-managed (mặc định: app cá nhân)"), ("admin", "Admin-managed (app cả tài khoản)")),
      choices=("user", "admin"), live=True),
    S("ZOOM_ALLOWED_USERS", "", "zoom", "Người được dùng bot Zoom",
      help="JID (…@xmpp.zoom.us) cách nhau dấu phẩy; nhắn bot «id» để biết JID. Trống = bot từ chối tất cả.",
      validate=_max_len("ZOOM_ALLOWED_USERS", 2000), reauth=True, live=True),
    S("ZOOM_ADMIN", "", "zoom", "Người nhận thông báo trên Zoom",
      help="JID nhận thông báo job web / tự đăng và phiên bản mới. Trống = người đầu tiên ở ô trên (phải nhắn bot một "
           "lần để bot biết nơi gửi).", validate=_max_len("ZOOM_ADMIN", 200), reauth=True, live=True),
    S("AUTO_POST", "0", "auto", "Tự động đăng",
      options=(("0", "Tắt"), ("1", "Bật: tự lấy video từ kênh nguồn, làm lại, đăng Fanpage")), choices=ON_OFF, live=True),
    S("AUTO_SOURCES", "", "auto", "Kênh Facebook nguồn", help="Thêm/bỏ ở mục Tự động đăng.",
      validate=_each(sources.normalize_source), live=True),
    S("AUTO_TIKTOK_SOURCES", "", "auto", "Kênh TikTok nguồn", help="Thêm/bỏ ở mục Tự động đăng.",
      validate=_each(sources.normalize_tiktok), live=True),
    S("AUTO_PLATFORMS", "facebook,tiktok", "auto", "Nguồn đang tick", help="Sửa bằng ô tick ở mục Tự động đăng.",
      validate=_platforms, live=True),
    S("AUTO_PER_DAY", "2", "auto", "Số video mỗi ngày", help="1-4.", validate=_per_day, live=True),
    S("AUTO_TIMES", "", "auto", "Giờ đăng cố định",
      help="Trống = bot tự chọn giờ vàng theo lượt xem; hoặc 11:30,20:30.",
      validate=_regex(r"\s*([01]\d|2[0-3]):[0-5]\d(\s*,\s*([01]\d|2[0-3]):[0-5]\d)*\s*",
                      "AUTO_TIMES dạng 11:30,20:30 (giờ Việt Nam)"), live=True),
    S("AUTO_POST_VERSION", "short", "auto", "Bản đăng khi có bản ngắn",
      help="Chỉ có tác dụng khi bật «Thêm bản ngắn».",
      options=(("short", "Bản ngắn (Reels, lan toả tốt hơn)"), ("full", "Bản đầy đủ")), choices=("short", "full")),
    S("AUTO_SKIP_ADS", "1", "auto", "Bỏ video quảng cáo của nguồn",
      help="Khóa học, tiệc, tuyển dụng… (theo tiêu đề) và video AI xác định không phải công thức.",
      options=(("1", "Bật"), ("0", "Tắt")), choices=ON_OFF),
    S("AUTO_MIN_HEIGHT", "540", "auto", "Độ nét tối thiểu của nguồn", help="Chiều cao (px); 0 = không lọc.",
      validate=_digits("AUTO_MIN_HEIGHT", "AUTO_MIN_HEIGHT là số điểm ảnh, vd 540")),
    S("AUTO_MODE", "cook", "auto", "Chế độ làm lại", options=(("cook", "Nấu ăn"), ("review", "Review")),
      choices=("cook", "review"), live=True),
    S("TIKTOK_KIT", "slot", "auto", "Gói đăng TikTok (kênh bếp)",
      help="TikTok không cho bot đăng thẳng lên tài khoản của chính mình (API chỉ đăng «chỉ mình tôi» khi chưa kiểm duyệt, "
           "kiểm duyệt từ chối công cụ kiểu này). Bot gửi qua Telegram file video + tin riêng chứa chữ đăng TikTok "
           "(Zoom: chữ + link tải) để bạn đăng tay ~30 giây, hoặc hẹn giờ trong TikTok Studio. 1.10.0: đã bấm «🎵 Kết nối "
           "TikTok» thì bot gửi video thẳng vào hộp thư nháp TikTok (TIKTOK_POST), gói này chỉ dùng khi kết nối dừng.",
      options=(("slot", "Gửi 10 phút trước giờ vàng (mặc định)"),
               ("ready", "Gửi ngay khi video xong (tự hẹn giờ trong TikTok Studio)"), ("off", "Tắt")),
      choices=("slot", "ready", "off"), live=True),
    S("FB_PAGE_ID", "", "api", "ID Fanpage",
      help="Dãy số id của Fanpage (Trang → Giới thiệu → ID trang). Chỉ cần khi tự động đăng.",
      link="https://www.facebook.com/help/1503421039731588", need="optional",
      validate=_digits("FB_PAGE_ID", "FB_PAGE_ID là dãy số id của Fanpage"), reauth=True, live=True),
    S("FB_PAGE_TOKEN", "", "api", "Token Fanpage",
      help="Page access token dài hạn, quyền pages_manage_posts + pages_read_engagement + pages_show_list. Bấm «Thử "
           "token Fanpage» ở mục Tự động đăng để kiểm.", link="https://developers.facebook.com/tools/explorer/",
      need="optional", secret=True, reauth=True, live=True),
    # ----- ▶️ YouTube Shorts (1.2.0, rmvideo/app/youtube.py): một OAuth client cho cả hai kênh -----
    S("YT_CLIENT_ID", "", "api", "YouTube · Client ID",
      help="Đăng YouTube Shorts cùng giờ với Fanpage. Google Cloud Console: tạo dự án, bật «YouTube Data API v3», tạo "
           "OAuth client loại «Web application» với địa chỉ chuyển hướng = PUBLIC_URL + /youtube/callback. Trang "
           "Branding: trang chủ = PUBLIC_URL, chính sách = PUBLIC_URL + /privacy, điều khoản = PUBLIC_URL + /terms, "
           "KHÔNG tải logo (có logo là phải chờ Google xác minh); rồi Audience → «Publish app» (để «Testing» thì 7 ngày "
           "phải kết nối lại). Một client dùng cho cả kênh bếp và kênh bé; xong bấm «▶️ Kết nối YouTube» ở mục 🤖 Tự "
           "động đăng / 🧸 Truyện bé (gặp «Google chưa xác minh ứng dụng này»: bấm «Nâng cao» → «Chuyển tới…»).",
      link="https://console.cloud.google.com/apis/credentials", need="optional",
      validate=_regex(r"[\w.-]+\.apps\.googleusercontent\.com", "YT_CLIENT_ID dạng …apps.googleusercontent.com"),
      reauth=True, live=True),
    S("YT_CLIENT_SECRET", "", "api", "YouTube · Client Secret", need="optional", secret=True, reauth=True, live=True),
    S("YT_REFRESH_TOKEN", "", "api", "YouTube kênh bếp (tự điền)",
      help="Tự điền khi bấm «▶️ Kết nối YouTube» ở mục 🤖 Tự động đăng (Google hỏi chọn kênh). Điền - để xoá.",
      need="optional", secret=True, reauth=True, live=True),
    # ----- 🎵 TikTok Content Posting API (1.10.0, rmvideo/app/tiktok.py, docs/HUONG_DAN_TIKTOK.md) -----
    S("TIKTOK_CLIENT_KEY", "", "api", "TikTok · Client key",
      help="Đưa video vào TikTok tự động (thay gói đăng qua Telegram). developers.tiktok.com → Manage apps → app của bạn "
           "(chế độ Sandbox) → Client key. Cần Login Kit (Redirect URI = PUBLIC_URL + /tiktok/callback) và Content Posting "
           "API; tài khoản TikTok của kênh thêm vào «Target users». Xong bấm «🎵 Kết nối TikTok» ở mục 🤖 Tự động đăng / "
           "🧸 Truyện bé. Hướng dẫn từng bước: docs/HUONG_DAN_TIKTOK.md.",
      link="https://developers.tiktok.com/apps", need="optional",
      validate=_regex(r"[A-Za-z0-9_-]{8,64}", "TIKTOK_CLIENT_KEY là dãy chữ + số (Client key trong trang app TikTok)"),
      reauth=True, live=True),
    S("TIKTOK_CLIENT_SECRET", "", "api", "TikTok · Client secret", need="optional", secret=True, reauth=True, live=True),
    S("TIKTOK_VERIFY", "", "api", "TikTok · Mã xác minh URL",
      help="TikTok bắt xác minh bạn sở hữu link web của bot (URL properties → Verify → URL prefix = PUBLIC_URL + /): tải "
           "file chữ ký tiktok….txt TikTok đưa, mở bằng ứng dụng ghi chú, dán NGUYÊN nội dung vào đây rồi bấm Verify bên "
           "TikTok. Bot tự trả file đó ở PUBLIC_URL/tiktok….txt. Nhiều mã (app chính + Sandbox): cách nhau dấu cách.",
      validate=_regex(r"[\w.:=\-\s,]{0,1000}", "TIKTOK_VERIFY chỉ gồm chữ, số và = . : - _ (nội dung file tiktok….txt)"),
      reauth=True, live=True),
    S("TIKTOK_POST", "draft", "api", "TikTok · Cách đưa video lên",
      help="Chỉ dùng khi đã kết nối TikTok. «Gửi nháp»: đúng giờ vàng trừ 10 phút, video vào hộp thư TikTok, bạn chạm thông "
           "báo, dán chữ đăng (bot gửi qua Telegram / Zoom) rồi bấm Đăng — chạy được với app chưa kiểm duyệt (Sandbox). «Đăng "
           "thẳng»: đăng công khai đúng giờ vàng, chỉ được khi app ĐÃ qua kiểm duyệt của TikTok (app chưa kiểm duyệt TikTok "
           "chặn, bot tự gửi nháp thay); đổi sang «Đăng thẳng» thì bấm «🎵 Kết nối TikTok» lại để cấp quyền đăng. «Tắt»: "
           "không dùng API, gửi gói đăng TikTok qua Telegram như cũ.",
      options=(("draft", "Gửi nháp vào hộp thư TikTok, bạn bấm Đăng (mặc định)"),
               ("direct", "Đăng thẳng công khai (cần app đã qua kiểm duyệt TikTok)"), ("off", "Tắt")),
      choices=("draft", "direct", "off"), live=True),
    S("TIKTOK_REFRESH_TOKEN", "", "api", "TikTok kênh bếp (tự điền)",
      help="Tự điền khi bấm «🎵 Kết nối TikTok» ở mục 🤖 Tự động đăng (đăng nhập đúng tài khoản TikTok kênh bếp trước). "
           "TikTok đổi token mỗi lần làm mới, bot tự lưu. Điền - để xoá.",
      need="optional", secret=True, reauth=True, live=True),
    # ----- 🧸 truyện bé (kênh «Kể Bé Nghe», docs/KE_HOACH_KIDS_STORY.md) -----
    S("KIDS_AUTO", "0", "kids", "Tự động làm + đăng truyện bé",
      options=(("0", "Tắt (làm tay bằng nút «Làm 1 truyện ngay»)"),
               ("1", "Bật: làm trước cho các khung giờ trong 36 giờ tới, đăng Fanpage truyện bé")),
      choices=ON_OFF, live=True),
    S("KIDS_KAGGLE_RETRY_DAYS", "1", "kids", "Kaggle kẹt: bao nhiêu ngày thử lại một lần",
      help="1.21.0. Kaggle không cấp máy GPU (giữ chỗ 4 giờ vẫn chưa chạy, hết giờ GPU tuần, kín phiên) thì không tính là "
           "lỗi, không dừng kênh; bot nghỉ chừng này ngày rồi mới gửi truyện mới (đỡ tốn lượt gọi Kaggle). 1-7; lệnh "
           "kids_tick để thử ngay.",
      validate=_int_range("KIDS_KAGGLE_RETRY_DAYS", 1, 7), live=True),
    S("KIDS_TIMES", "11:30,19:30", "kids", "Giờ đăng Facebook truyện bé",
      help="Giờ Việt Nam, cách nhau dấu phẩy. Mặc định 1.5.0: 11:30 (ba mẹ lướt giờ nghỉ trưa) và 19:30 (giờ kể chuyện trước "
           "khi ngủ, đỉnh Reels buổi tối); trước là 08:00, 19:00.",
      validate=_regex(r"\s*([01]\d|2[0-3]):[0-5]\d(\s*,\s*([01]\d|2[0-3]):[0-5]\d)*\s*",
                      "KIDS_TIMES dạng 08:00,19:00 (giờ Việt Nam)"), live=True),
    S("KIDS_YT_TIMES", "11:00,17:00", "kids", "Giờ đăng YouTube truyện bé",
      help="Giờ Việt Nam, cùng số khung với KIDS_TIMES: khung Facebook thứ nhất đi với khung YouTube thứ nhất cùng ngày (video "
           "làm trước một ngày nên giờ YouTube sớm hơn Facebook vẫn kịp). YouTube đẩy Short cho nhóm người xem thử trong vài "
           "giờ đầu, nên chọn giờ mà 2-3 giờ SAU đó bé đang cầm điện thoại: 17:00 (tan học tới trước giờ ngủ) và 11:00 (trưa, "
           "cuối tuần). Mặc định 1.7.0; trước là 07:30 (bé đang ở trường) và 20:30 (bé sắp ngủ). Trống = cùng giờ Facebook. "
           "Giờ YouTube đã qua lúc video xong thì đăng ngay.",
      validate=_times_opt("KIDS_YT_TIMES"), live=True),
    S("KIDS_YT_MADE_FOR_KIDS", "0", "kids", "YouTube: khai «dành cho trẻ em»",
      help="1.6.2: cách khai đối tượng người xem khi bot tải video truyện bé (cả video tổng hợp tuần) lên YouTube. Khai «dành "
           "cho trẻ em» thì YouTube tắt bình luận, chuông thông báo, quảng cáo cá nhân hoá và gần như không đề xuất video cho "
           "người xem mới (kênh mới không có lượt xem). Lưu ý: chính sách YouTube / luật COPPA (Mỹ) yêu cầu khai «dành cho trẻ "
           "em» khi nội dung hướng tới trẻ nhỏ; khai sai thì YouTube có thể tự đổi lại và xử lý kênh — bạn tự chịu trách nhiệm "
           "với lựa chọn này. Áp dụng cho video tải lên từ lúc lưu; video đã đăng đổi trong YouTube Studio.",
      options=(("0", "Không — video thường: có bình luận, thông báo, được đề xuất rộng (mặc định)"),
               ("1", "Có — khai «dành cho trẻ em» (như bản 1.6.1 trở về trước)")),
      choices=ON_OFF, live=True),
    S("KIDS_LEARN", "1", "kids", "Bot tự theo dõi số liệu YouTube và rút kinh nghiệm",
      help="1.9.0: sau 3 và 7 ngày bot đọc số liệu từng Short kênh bé (lượt xem; % xem và đường giữ chân khi kênh đã cấp quyền "
           "YouTube Analytics — bấm «▶️ Kết nối YouTube kênh bé» lại một lần), báo mỗi video một dòng + tóm tắt sáng thứ Hai, "
           "và khi đã đo đủ 6 video thì ưu tiên kiểu truyện kênh xem nhiều (cộng/trừ tối đa 1,5 điểm khi chọn ý truyện). Mức 2: "
           "giờ đăng YouTube cũng do bot tự chọn theo số liệu (thử thêm 07:00, 11:00, 12:30, 16:30, 17:00, 18:00, 19:00; cứ 4 "
           "ngày thử một giờ ít số liệu), ô «Giờ đăng YouTube truyện bé» chỉ dùng tới khi đủ số liệu.",
      options=(("1", "Bật: đọc số + báo cáo + ưu tiên kiểu truyện xem nhiều (mặc định)"),
               ("2", "Bật + tự chọn giờ đăng YouTube theo số liệu"),
               ("0", "Tắt")),
      choices=("0", "1", "2"), live=True),
    S("KIDS_WEEKLY", "CN 08:00", "kids", "Video tổng hợp tuần (YouTube)",
      help="1.6.0: mỗi tuần bot ghép các truyện đã lên YouTube trong tuần thành MỘT video dài trên kênh YouTube truyện bé — "
           "mục lục theo tên truyện (YouTube tự chia chương), ảnh bìa ghép 3 truyện, khai đối tượng người xem như ô "
           "«dành cho trẻ em» ở trên. Kênh thiếu "
           "nhi lớn lên nhờ video dài bé xem liền mạch (TV, máy tính bảng, điện thoại ba mẹ). Nối thẳng các video có sẵn, "
           "không mã hoá lại: vài giây trên Botkeep, không tốn giờ GPU. Dạng thứ + giờ đăng (giờ Việt Nam): CN 08:00, "
           "T7 19:30 (T2…T7, CN); bot ghép trước 6 giờ và hẹn YouTube công khai đúng giờ. 0 = tắt. Thử ngay: lệnh console "
           "kids_weekly_now (ghép các truyện đã đăng, đăng YouTube luôn).",
      validate=_weekly, live=True),
    S("KIDS_WEEKLY_MAX", "14", "kids", "Số truyện tối đa mỗi video tổng hợp",
      help="3-30. Mặc định 14 = cả tuần với 2 truyện mỗi ngày (khoảng 18 phút); 10 = khoảng 13 phút, truyện dư dồn sang "
           "tuần sau. Dưới 3 truyện (YouTube cần ít nhất 3 chương) thì tuần đó không ghép, dồn sang tuần sau.",
      validate=_int_range("KIDS_WEEKLY_MAX", 3, 30), live=True),
    # ----- 🎞️ hoạt hình cel (kênh YouTube #3 cho khán giả Mỹ, docs/KE_HOACH_HOAT_HINH_CEL.md, 1.16.0) -----
    S("CEL_AUTO", "0", "cel", "Tự động làm + đăng hoạt hình cel",
      options=(("0", "Tắt (làm tay bằng nút «🎞️ Làm 1 truyện ngay», soát vài video đầu)"),
               ("1", "Bật: làm trước cho các khung giờ Mỹ trong CEL_AHEAD_DAYS ngày tới, hẹn YouTube kênh hoạt hình")),
      choices=ON_OFF, live=True),
    S("CEL_AHEAD_DAYS", "4", "cel", "Làm sẵn video trước bao nhiêu ngày",
      help="1-14. Kaggle chạy được thì bot làm liên tục cho mọi khung giờ trống trong chừng này ngày tới và hẹn sẵn trên "
           "YouTube: kho bù cho lúc Kaggle treo (chiều 05/12 hàng chờ Kaggle đứng cả buổi). Mặc định 4 ngày = 8 video với "
           "2 khung / ngày. Kaggle chưa cấp máy thì bot thử lại sau 30 phút, 1, 2, 3 giờ… không dừng kênh. Số lớn: kho dày "
           "hơn nhưng truyện viết sớm hơn, «Tự học» theo lượt xem chậm hơn chừng ấy ngày.",
      validate=_int_range("CEL_AHEAD_DAYS", 1, 14), live=True),
    S("CEL_MANUAL", "1", "cel", "Kaggle kẹt thì làm tay (gửi link notebook để bấm Run All)",
      options=(("1", "Bật: hàng chờ chạy nền kẹt thì bot đẩy notebook lên Kaggle, gửi link qua Zoom / Telegram; bạn bấm Run All"),
               ("0", "Tắt: chỉ chờ Kaggle, thử lại sau 30 phút, 1, 2, 3 giờ…")),
      help="1.21.0. Tháng 12 hàng chờ chạy nền của Kaggle (Save & Run All, bot gửi qua API) đứng nhiều giờ rồi tự huỷ, nhưng "
           "chạy trong trình soạn thảo (Edit → Run All) vẫn có máy ngay. Bật: lần đầu Kaggle không cấp máy, bot viết sẵn "
           "CEL_MANUAL_BATCH truyện, lưu notebook lên Kaggle (không chạy), gửi link; bạn mở link bấm Run All và giữ tab mở "
           "(~20 phút / truyện); notebook tự gửi video về bot qua PUBLIC_URL, bot hẹn YouTube đúng khung. Hàng chờ chạy nền "
           "thử lại mỗi ngày một lần. Cần PUBLIC_URL truy cập được từ Internet.",
      choices=ON_OFF, live=True),
    S("CEL_MANUAL_BATCH", "3", "cel", "Số truyện mỗi lần bấm Run All",
      help="1-4. Mỗi truyện ~20 phút trên máy Kaggle CPU; lô lớn thì ít lần bấm hơn nhưng phải giữ tab lâu hơn (notebook "
           "Kaggle tối đa 1MB nên không quá 4).",
      validate=_int_range("CEL_MANUAL_BATCH", 1, 4), live=True),
    S("CEL_TIMES", "06:30,17:30", "cel", "Giờ đăng YouTube (giờ Mỹ)",
      help="Theo múi giờ ở ô dưới (mặc định New York), cách nhau dấu phẩy; mỗi giờ là một video / ngày. Ứng viên: 06:30 "
           "(sáng dậy, bờ Tây còn 03:30 nhưng Shorts chạy nhóm thử vài giờ), 12:00 (nghỉ trưa), 17:30 (tan làm, bờ Tây 14:30), "
           "21:00 (trước ngủ, bờ Tây 18:00). Bắt đầu 2 video / ngày; kênh ổn mới thêm khung.",
      validate=_regex(r"\s*([01]\d|2[0-3]):[0-5]\d(\s*,\s*([01]\d|2[0-3]):[0-5]\d)*\s*",
                      "CEL_TIMES dạng 06:30,17:30 (giờ Mỹ theo CEL_TZ)"), live=True),
    S("CEL_TZ", "America/New_York", "cel", "Múi giờ của khán giả",
      help="Tên múi giờ IANA. America/New_York (bờ Đông, tự đổi giờ mùa hè) phủ cả nước Mỹ tốt nhất; America/Chicago nếu "
           "muốn giờ «giữa».", validate=_tz, live=True),
    S("CEL_CHANNEL_NAME", "Maple Court Stories", "cel", "Tên kênh hoạt hình",
      help="Vào thẻ tìm kiếm YouTube; tiêu đề / mô tả video do Gemini viết bằng tiếng Anh.",
      validate=_max_len("CEL_CHANNEL_NAME", 60), live=True),
    S("CEL_HASHTAGS", "#shorts,#storytime,#animation,#pettyrevenge,#aita,#karen,#justice,#storytelling,#cartoon,#reddit",
      "cel", "Hashtag cố định (tiếng Anh)",
      help="Cách nhau dấu phẩy, quan trọng xếp trước; đứng trước các thẻ Gemini gợi ý theo truyện (tối đa 6). YouTube lấy "
           "12 thẻ đầu và bỏ qua HẾT hashtag khi một video có hơn 15.",
      validate=_max_len("CEL_HASHTAGS", 400), live=True),
    S("CEL_TTS", "chatterbox", "cel", "Máy đọc giọng kể",
      help="Chatterbox (1.19.0): giọng có nhấn nhá, đọc được tiếng thở dài / cười khẽ / hắng giọng mà Gemini gắn vào lời "
           "([sigh], [chuckle]…), mỗi câu có máy nghe kiểm, lệch thì đọc lại. Chậm hơn Kokoro ~3 phút mỗi video trên Kaggle "
           "CPU. Không nạp được thì tự đọc Kokoro. Kokoro: giọng đều như trước 1.19.0, bỏ các thẻ.",
      options=(("chatterbox", "Chatterbox — có biểu cảm (mặc định)"), ("kokoro", "Kokoro — đều, nhanh")),
      choices=("chatterbox", "kokoro"), live=True),
    S("CEL_VOICE", "", "cel", "Giọng Kokoro",
      help="Trống = theo người kể (Dale: am_michael, Maya: af_heart — data.json). Chọn một giọng thì mọi truyện đọc giọng đó. "
           "Chatterbox bắt chước chất giọng này từ một đoạn mẫu Kokoro đọc.",
      options=(("", "Theo người kể (mặc định)"), ("am_michael", "am_michael — nam Mỹ, trầm ấm"),
               ("am_adam", "am_adam — nam Mỹ, trẻ"), ("am_fenrir", "am_fenrir — nam Mỹ, khoẻ"),
               ("bm_george", "bm_george — nam Anh"), ("af_heart", "af_heart — nữ Mỹ, tự nhiên"),
               ("af_bella", "af_bella — nữ Mỹ, ấm"), ("af_sarah", "af_sarah — nữ Mỹ, rõ"), ("bf_emma", "bf_emma — nữ Anh")),
      choices=("", "am_michael", "am_adam", "am_fenrir", "bm_george", "af_heart", "af_bella", "af_sarah", "bf_emma")),
    S("CEL_SPEED", "1", "cel", "Tốc độ đọc giọng kể",
      help="0.8–1.3. Lời kể ngôi thứ nhất kiểu Shorts Mỹ nhanh hơn kể chuyện bình thường một chút: 1.05–1.1 nếu video hay dài "
           "quá 95 giây.", validate=_float_range("CEL_SPEED", 0.8, 1.3)),
    S("CEL_SFX", "1", "cel", "Tiếng hiệu ứng",
      help="Tiếng tổng hợp bằng mã (không tệp tải về, không lo bản quyền): Gemini gắn ding / stamp / thud / pop / paper / cash "
           "cho tối đa 5 cảnh đáng nhấn, vang đúng lúc nhân vật đổi tư thế, nằm dưới giọng 6 dB; lia nhanh có tiếng «vút».",
      options=(("1", "Bật (mặc định)"), ("0", "Tắt: chỉ giọng kể")), choices=ON_OFF, live=True),
    S("CEL_GEMINI_MODEL", "", "cel", "Model Gemini viết truyện hoạt hình",
      help="Trống = cùng model nháp của truyện bé (KIDS_GEMINI_MODEL). Mỗi truyện 3 bước: viết lời, biên tập viên đọc lại, "
           "dựng cảnh; mỗi bước tối đa 2 lượt viết lại theo lỗi bộ kiểm (thường 3–5 lượt gọi).",
      validate=_max_len("CEL_GEMINI_MODEL", 60)),
    S("CEL_GEMINI_REVISE_MODEL", "", "cel", "Model Gemini dự phòng / viết lại",
      help="Model quá tải thì sang model này. Trống = KIDS_GEMINI_REVISE_MODEL.", validate=_max_len("CEL_GEMINI_REVISE_MODEL", 60)),
    S("CEL_LEARN", "1", "cel", "Ưu tiên kiểu truyện (cửa) theo lượt xem YouTube",
      help="Bot đọc lượt xem 24 giờ của từng Short kênh hoạt hình (youtube.json), tính điểm theo «cửa» (chủ nhà, HOA, sếp…); "
           "đủ 4 video thì cửa xem nhiều được chọn nhiều hơn (±1,5 điểm) và vài dòng số liệu vào lời nhắc viết truyện.",
      options=(("1", "Bật (mặc định)"), ("0", "Tắt: xoay cửa thuần ngẫu nhiên")), choices=ON_OFF, live=True),
    S("CEL_YT_REFRESH_TOKEN", "", "api", "YouTube kênh hoạt hình (tự điền)",
      help="Tự điền khi bấm «▶️ Kết nối YouTube kênh hoạt hình» ở mục 🎞️ Hoạt hình cel — chọn kênh YouTube RIÊNG (khác kênh "
           "bếp và kênh bé). Điền - để xoá.", secret=True, reauth=True, live=True),
    S("KIDS_FB_PAGE_ID", "", "api", "ID Fanpage truyện bé",
      help="Fanpage RIÊNG của kênh truyện bé (khác Fanpage kênh bếp). Lấy id + token như FB_PAGE_TOKEN: me/accounts liệt "
           "kê cả hai Page.", validate=_digits("KIDS_FB_PAGE_ID", "KIDS_FB_PAGE_ID là dãy số id của Fanpage"),
      reauth=True, live=True),
    S("KIDS_FB_PAGE_TOKEN", "", "api", "Token Fanpage truyện bé",
      help="Page access token dài hạn của Fanpage truyện bé. Bấm «Thử token» ở mục 🧸 Truyện bé để kiểm.",
      link="https://developers.facebook.com/tools/explorer/", secret=True, reauth=True, live=True),
    S("KIDS_YT_REFRESH_TOKEN", "", "api", "YouTube kênh truyện bé (tự điền)",
      help="Tự điền khi bấm «▶️ Kết nối YouTube» ở mục 🧸 Truyện bé — chọn kênh YouTube RIÊNG của truyện bé (khác kênh "
           "bếp). Điền - để xoá.", secret=True, reauth=True, live=True),
    S("KIDS_TIKTOK_REFRESH_TOKEN", "", "api", "TikTok kênh truyện bé (tự điền)",
      help="Tự điền khi bấm «🎵 Kết nối TikTok kênh bé» ở mục 🧸 Truyện bé — đăng nhập tài khoản TikTok RIÊNG của truyện bé "
           "trước. Điền - để xoá.", secret=True, reauth=True, live=True),
    S("KIDS_TIKTOK_KIT", "slot", "kids", "Gói đăng TikTok (kênh bé)",
      help="Như TIKTOK_KIT nhưng cho truyện bé: video + chữ đăng TikTok gửi qua Telegram / Zoom để đăng lên tài khoản TikTok "
           "của kênh bé.",
      options=(("slot", "Gửi 10 phút trước giờ vàng (mặc định)"),
               ("ready", "Gửi ngay khi video xong (tự hẹn giờ trong TikTok Studio)"), ("off", "Tắt")),
      choices=("slot", "ready", "off"), live=True),
    S("KIDS_VOICE", "Thục Đoan", "kids", "Giọng kể (VieNeu miền Nam)",
      options=(("Thục Đoan", "Thục Đoan (kể chuyện)"), ("Mỹ Duyên", "Mỹ Duyên (đọc truyện, chậm, ấm)"),
               ("Kim Thanh", "Kim Thanh (đọc truyện)"), ("Thùy Dung", "Thùy Dung (rõ, nhanh)")),
      validate=_max_len("KIDS_VOICE", 40)),
    S("KIDS_MULTI_VOICE", "1", "kids", "Giọng riêng cho từng nhân vật",
      help="Lời thoại trong «…» đọc bằng giọng VieNeu của nhân vật (data.json: Thỏ Trắng Kim Thanh, Gấu Nâu Thái Sơn, Mèo Cam "
           "Thùy Dung, Sóc Nhỏ Mỹ Duyên); lời kể vẫn là KIDS_VOICE. 0 = một giọng đọc hết.",
      options=(("1", "Bật (mặc định)"), ("0", "Tắt: một giọng")), choices=("0", "1")),
    S("KIDS_EN_VOICE", "en-US-JennyNeural", "kids", "Giọng đọc từ tiếng Anh",
      help="Từ tiếng Anh trong câu dạy từ và câu ôn từ đọc bằng giọng bản xứ (edge-tts, đọc trên Kaggle), phần tiếng Việt vẫn "
           "VieNeu. VieNeu là giọng tiếng Việt nên đọc «sun» thành «xun», «jump» thành «trâm» (đo 20/11). Giọng Anh lỗi thì "
           "đoạn đó tự đọc bằng VieNeu như cũ.",
      options=(("en-US-JennyNeural", "Jenny — nữ Mỹ, rõ, chuẩn (mặc định)"), ("en-US-AnaNeural", "Ana — giọng bé gái Mỹ"),
               ("en-US-AvaNeural", "Ava — nữ Mỹ, tự nhiên"), ("en-US-GuyNeural", "Guy — nam Mỹ"),
               ("off", "Tắt: VieNeu đọc luôn từ tiếng Anh (phát âm sai)")),
      choices=("en-US-JennyNeural", "en-US-AnaNeural", "en-US-AvaNeural", "en-US-GuyNeural", "off")),
    S("KIDS_IMAGE_MODEL", "schnell", "kids", "Model vẽ ảnh",
      options=(("schnell", "FLUX.1-schnell 4-bit (Apache-2.0, 4 bước — mặc định)"),
               ("dev", "FLUX.1-dev (giấy phép PHI THƯƠNG MẠI — kênh không bật kiếm tiền; 20 bước, chậm ~6 lần schnell)"),
               ("zimage", "Z-Image-Turbo (Apache-2.0, 8 bước — đo 19/11: ảnh ĐEN trên T4 vì fp16 tràn số, chưa dùng được)")),
      choices=("schnell", "dev", "zimage")),
    S("KIDS_LORA", "dcn_lora_v1", "kids", "LoRA nhân vật (giữ 4 bạn giống nhau ở mọi cảnh)",
      help="Tên file LoRA trong dataset Kaggle rmvideo-kids-lora (train 20/11: 144 ảnh, 600 bước, FLUX.1-schnell, Apache-2.0); "
           "«notebook:slug/tên» hay «dataset:slug/tên» để lấy chỗ khác; trống / off = vẽ không LoRA. Có LoRA thì prompt ảnh "
           "thêm từ khoá thotrang / gaunau / meocam / socnho. Tài khoản Kaggle không có dataset thì tự vẽ không LoRA.",
      validate=_max_len("KIDS_LORA", 120)),
    S("KIDS_IMAGE_CHECK", "1", "kids", "Kiểm ảnh hai đầu / nhân vật nhân đôi",
      options=(("1", "Bật: OWLv2 đếm đầu nhân vật sau khi vẽ, thừa đầu thì vẽ lại cảnh (≈ +35 giây mỗi lần, mặc định)"),
               ("0", "Tắt")), choices=("1", "0")),
    S("KIDS_LLM_PROVIDER", "auto", "kids", "Ai viết truyện",
      options=(("auto", "Gemini trên Botkeep (1 lượt gọi/truyện, +1 mỗi lần viết lại); lỗi thì Qwen trên Kaggle — mặc định"),
               ("gemini", "Chỉ Gemini (không có key / lỗi thì job lỗi)"),
               ("qwen", "Chỉ Qwen trên Kaggle (không dùng Gemini)")), choices=("auto", "gemini", "qwen")),
    S("KIDS_GEMINI_MODEL", "gemini-3.5-flash-lite", "kids", "Model Gemini viết nháp truyện bé",
      help="Cũng là model viết truyện hoạt hình khi CEL_GEMINI_MODEL trống. 1.18.1: mặc định gemini-3.5-flash-lite (free tier "
           "~500 lượt/ngày) thay gemini-4-hydrogen (503 quá tải liên tục 12/2026); gemini-3.8-flash viết kỹ hơn nhưng free chỉ "
           "~20 lượt/ngày, 5 lượt/phút. Trống = GEMINI_MODEL như kênh bếp. Quá tải / hết lượt thì model sửa rồi các model dự "
           "phòng (GEMINI_FALLBACK_MODELS) viết thay.",
      validate=_max_len("KIDS_GEMINI_MODEL", 60)),
    S("KIDS_GEMINI_REVISE_MODEL", "gemini-3.5-flash-lite", "kids", "Model Gemini sửa / soát truyện bé",
      help="Viết lại theo lỗi bộ kiểm và lượt tự soát (hạn mức free rộng, 2-3 giây). Trống = cùng model viết nháp.",
      validate=_max_len("KIDS_GEMINI_REVISE_MODEL", 60)),
    S("KIDS_GEMINI_THINKING", "low", "kids", "Mức suy nghĩ của Gemini 4 khi viết truyện",
      options=(("low", "low — 3-10 giây, đủ cho truyện 8 cảnh (mặc định)"), ("medium", "medium — kỹ hơn, chậm hơn"),
               ("high", "high — mặc định của Google, chậm và tốn hạn mức token")), choices=("low", "medium", "high")),
    S("KIDS_LLM_PATTERN", "*Qwen3.6-35B-A3B*Q4_K_M*.gguf", "kids", "File model chữ (.gguf)",
      help="Mẫu tên file tìm trong /kaggle/input; không thấy thì tải từ repo Hugging Face bên dưới.",
      validate=_max_len("KIDS_LLM_PATTERN", 200)),
    S("KIDS_LLM_HF", "lmstudio-community/Qwen3.6-35B-A3B-GGUF", "kids", "Repo Hugging Face của model chữ",
      validate=_regex(r"[\w.\-]+/[\w.\-]+", "KIDS_LLM_HF dạng user/repo trên Hugging Face")),
    S("KIDS_LLM_THINK", "1200", "kids", "Model chữ suy nghĩ trước khi viết (token)",
      help="0 = tắt. Suy nghĩ giúp truyện mạch lạc, đủ từ tiếng Anh hơn; ~60 token/giây trên 2 T4 (1200 token ≈ +20 giây "
           "mỗi lượt).", validate=_regex(r"\d{1,5}", "KIDS_LLM_THINK là số token (0 = tắt)")),
    S("KIDS_KAGGLE_SOURCES", "", "kids", "Nguồn gắn vào phiên Kaggle",
      help="Trống = notebook rmvideo-kids-models (lệnh kids_setup tạo: llama-server đã biên dịch + FLUX 4-bit). Hoặc "
           "notebook:user/slug, dataset:user/slug cách nhau dấu phẩy.", validate=_kaggle_sources),
    S("KIDS_CHANNEL_NAME", "Kể Bé Nghe", "kids", "Tên kênh truyện bé", validate=_max_len("KIDS_CHANNEL_NAME", 60)),
    S("KIDS_WORLD_NAME", "Đồi Cỏ Non", "kids", "Tên thế giới truyện", help="Nơi bốn bạn nhỏ sống; vào lời nhắc và màn mở đầu.",
      validate=_max_len("KIDS_WORLD_NAME", 60)),
    S("KIDS_TAGLINE", "Mỗi ngày một chuyện nhỏ ở Đồi Cỏ Non, học vài từ tiếng Anh", "kids",
      "Câu giới thiệu (màn kết + bài đăng)", validate=_max_len("KIDS_TAGLINE", 160)),
    S("KIDS_HASHTAGS", "#truyenchobe,#hoathinh,{truyen},#thieunhi,#chobe,#behoc,#hoctienganhchobe,#phimhoathinh,"
      "#kebenghe,{nhanvat},#mevabe,#hoathinhthieunhi,#truyenthieunhi,#truyenkechobe,#kidsstory,#doiconon",
      "kids", "Hashtag cố định",
      help="Cách nhau dấu phẩy, quan trọng xếp trước: Facebook lấy 6 thẻ đầu, YouTube 12 (YouTube bỏ qua HẾT hashtag khi một "
           "video có hơn 15), TikTok 6. {truyen} = chỗ đặt thẻ theo nội dung truyện (AI gợi ý, vd #giuloihua), {nhanvat} = "
           "tên nhân vật chính không dấu (vd #gaunau). 1.6.1: thẻ rộng ba mẹ và bé hay tìm lên đầu (#hoathinh, #thieunhi, "
           "#chobe, #behoc, #phimhoathinh, #mevabe); trước là 3 thẻ Facebook / 8 thẻ YouTube.",
      validate=_max_len("KIDS_HASHTAGS", 400), live=True),
    S("KIDS_KEYWORDS", "truyện cho bé, truyện kể bé nghe, phim hoạt hình cho bé, hoạt hình thiếu nhi, truyện thiếu nhi, "
      "bé học tiếng Anh, học tiếng Anh cho bé, truyện cho bé ngủ ngon, kể chuyện bé nghe, truyện kỹ năng sống cho bé, "
      "video cho bé, mẹ và bé", "kids", "Từ khoá tìm kiếm",
      help="Cách nhau dấu phẩy: thành dòng từ khoá cuối mô tả bài đăng (Facebook / YouTube tìm theo chữ trong mô tả) và thẻ "
           "(tags) YouTube, xếp trước hashtag. Cụm có dấu như ba mẹ gõ tìm; vừa đủ thôi, nhồi nhiều cụm không liên quan bị "
           "YouTube coi là spam. 0 = không thêm.", validate=_max_len("KIDS_KEYWORDS", 400), live=True),
    S("KIDS_TITLE_TAG", "Truyện kể bé nghe, học tiếng Anh", "kids", "Đuôi tiêu đề (từ khoá)",
      help="Nối sau tiêu đề truyện khi còn chỗ: «Thỏ Trắng và chiếc mền nảy tưng tưng | Truyện kể bé nghe, học tiếng Anh». 1.7.0: "
           "chỉ còn cho bài Facebook — tiêu đề YouTube Shorts là câu móc của truyện (bảng tin Shorts chỉ hiện vài chữ đầu). "
           "0 = không nối.", validate=_max_len("KIDS_TITLE_TAG", 60), live=True),
    S("KIDS_CTA", "Theo dõi {name} để mai nghe truyện mới nha!", "kids", "Lời kêu gọi cuối video",
      help="Vào mô tả bài đăng; khi «Cách kết video» = Ôn từ thì người kể còn đọc thay câu «Hẹn gặp lại bé ở chuyện sau» sau phần "
           "ôn từ, in dưới bảng «Hôm nay bé học». {name} = tên kênh. Ngắn thôi: video chỉ 45-60 giây (1.7.0). 0 = tắt (đọc câu hẹn gặp như cũ).",
      validate=_max_len("KIDS_CTA", 90)),
    S("KIDS_FX", "full", "kids", "Hiệu ứng động cho truyện bé",
      options=(("full", "Đầy đủ (mặc định): Ken Burns mạnh + nảy/rung khi có tiếng động, hạt bokeh, whoosh + ting"),
               ("motion", "Chỉ chuyển động + phụ đề bật lên (không hạt, không tiếng động)"),
               ("off", "Tắt: Ken Burns nhẹ như bản 1.1.0")), choices=("full", "motion", "off")),
    S("KIDS_MOTION", "key", "kids", "Chuyển động thật (ảnh -> video) cho 2 cảnh then chốt",
      help="LTX-Video trên Kaggle làm clip 5 giây cho clip móc và cảnh hé lộ đáp án (ước ~5-8 phút GPU thêm mỗi truyện); 6 cảnh "
           "còn lại Ken Burns. Lỗi / quá chậm thì cảnh đó quay về Ken Burns. Đo riêng bằng lệnh console kids_motion_test.",
      options=(("key", "Clip móc + cảnh hé lộ (mặc định)"), ("off", "Tắt: Ken Burns mọi cảnh")), choices=("key", "off")),
    S("KIDS_ENDING", "loop", "kids", "Cách kết video truyện bé",
      help="1.12.0 (bài «3 nhà tù của Shorts»: Short không cần «cảm ơn đã xem / đăng ký», báo trước «sắp hết» là người xem "
           "vuốt đi và video không tự lặp): «Kết lặp» — video hết ngay sau câu cuối (0,6 giây), không đọc «Hôm nay mình học… "
           "Theo dõi…», không bảng từ cuối; từ học + lời kêu theo dõi vẫn nằm trong mô tả bài đăng. «Ôn từ» — như bản 1.11: "
           "màn kết đọc lại từ tiếng Anh + lời kêu theo dõi (KIDS_CTA), bảng «Hôm nay bé học». Áp từ truyện sau.",
      options=(("loop", "Kết lặp: hết ngay sau câu cuối, video tự lặp (mặc định)"),
               ("recap", "Ôn từ: màn kết đọc lại từ học + lời kêu theo dõi (như 1.11)")),
      choices=("loop", "recap")),
    S("KIDS_SUBS", "1", "kids", "Phụ đề truyện bé",
      help="Tắt: video không in lời kể lên hình (thẻ từ tiếng Anh, tiêu đề, bảng từ cuối video vẫn giữ). Áp từ truyện sau.",
      options=_ONOFF_OPTS, choices=ON_OFF),
    S("KIDS_BGM_LINKS", "", "kids", "Link nhạc nền trẻ em",
      help="Link mp3 / YouTube / TikTok (Kaggle tự tải), cách nhau dấu phẩy; hoặc chép file nhạc vào assets/kids_bgm/ "
           "(cần PUBLIC_URL). Chỉ dùng nhạc được phép dùng thương mại.", validate=_bgm_links, live=True),
    S("KIDS_BGM", "auto", "kids", "Nhạc nền truyện bé",
      options=(("auto", "File trong assets/kids_bgm hay KIDS_BGM_LINKS nếu có, không thì Lyria RealTime tự tạo kho (mặc định)"),
               ("lyria", "Chỉ kho Lyria RealTime (Gemini API, free; 3 màu theo khung truyện, 3 bài mỗi màu)"),
               ("files", "Chỉ file / link của mình"), ("off", "Không nhạc nền")),
      choices=("auto", "lyria", "files", "off")),
)
del S

BY_KEY: dict[str, Setting] = {s.key: s for s in SCHEMA}

# Nhóm hiển thị trên web (thứ tự này): mã nhóm -> tiêu đề. Nhóm "api" mở sẵn, các nhóm khác thu gọn.
GROUPS: list[tuple[str, str, str]] = [
    ("api", "🔑 Tài khoản & API", "Điền key một lần. Bắt buộc: Gemini. Nên có: Kaggle (GPU miễn phí). Chỉ khi cần: Groq, "
            "OpenRouter, Fanpage, cookies, Zoom."),
    ("voice", "🗣️ Giọng đọc", "Giọng, tốc độ, cách nói."),
    ("video", "🎬 Video & lời", "Chất lượng, đoạn mở đầu, phụ đề, tiếng gốc."),
    ("style", "✨ Phong cách remake & bài đăng", "Nhịp dựng khác bản gốc, công thức và mẹo trong bài đăng, đối chiếu "
              "định lượng."),
    ("brand", "🎨 Nhận diện kênh", "Màu, tông, màn kết, âm hiệu, ảnh bìa: cố định để người xem nhận ra kênh."),
    ("kaggle", "☁️ Kaggle", "Phần nặng chạy trên GPU Kaggle (cần tài khoản ở nhóm Tài khoản & API)."),
    ("auto", "🤖 Tự động đăng", "Bật/tắt và lịch. Kênh nguồn và link dán tay: sửa ngay trong mục 🤖 Tự động đăng bên dưới."),
    ("kids", "🧸 Truyện bé", "Kênh «Kể Bé Nghe»: model trên Kaggle tự viết truyện, vẽ 8 cảnh, đọc giọng miền Nam, dựng rồi "
             "đăng Fanpage riêng (id + token Fanpage truyện bé điền ở nhóm 🔑 Tài khoản & API). Chạy lệnh console kids_setup "
             "một lần để chuẩn bị model."),
    ("cel", "🎞️ Hoạt hình cel", "Kênh YouTube Shorts thứ ba cho khán giả Mỹ (docs/KE_HOACH_HOAT_HINH_CEL.md): Gemini viết "
            "truyện «trả đũa» kể ngôi thứ nhất bằng tiếng Anh, Kaggle CPU đọc giọng Kokoro và vẽ hoạt hình bằng mã (không ảnh "
            "AI, không GPU), bot tự hẹn YouTube theo giờ Mỹ. Bấm «▶️ Kết nối YouTube kênh hoạt hình» ở mục 🎞️ trên web."),
    ("telegram", "💬 Telegram & thông báo", "Ai được dùng bot qua Telegram, báo job làm trên web / tự đăng."),
    ("zoom", "🎥 Zoom", "Gửi link cho bot và nhận thông báo qua Zoom Team Chat (chỉ chữ + link tải, không gửi file "
             "video). Khoá Zoom (Client ID / Secret, Bot JID, Secret Token) điền ở nhóm 🔑 Tài khoản & API."),
    ("advanced", "🔧 Nâng cao", "Tên model, thứ tự bóc lời, từ điển… thường không cần đổi."),
]

# Thứ tự hiện trên web (trong mỗi nhóm theo thứ tự này).
DISPLAY_ORDER: tuple[str, ...] = (
    "GEMINI_API_KEY", "KAGGLE_USERNAME", "KAGGLE_API_TOKEN", "CEL_KAGGLE_USERNAME", "CEL_KAGGLE_API_TOKEN", "PUBLIC_URL", "FB_PAGE_ID", "FB_PAGE_TOKEN", "YT_CLIENT_ID", "YT_CLIENT_SECRET",
    "YT_REFRESH_TOKEN", "TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_VERIFY", "TIKTOK_POST", "TIKTOK_REFRESH_TOKEN",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY", "YTDLP_COOKIES", "YTDLP_PROXY", "ZOOM_CLIENT_ID", "ZOOM_CLIENT_SECRET", "ZOOM_BOT_JID",
    "ZOOM_SECRET_TOKEN", "TTS_PROVIDER", "VIENEU_VOICE_FEMALE", "VIENEU_VOICE_MALE", "VIENEU_LOCAL", "VOICE_QA",
    "CAPCUT_VOICE_FEMALE", "CAPCUT_VOICE_MALE", "TTS_RATE", "TTS_PITCH", "SPEECH_STYLE", "VOICE_HUMANIZE", "TTS_OFFLINE",
    "QUALITY", "TEASER", "HOOK_PICK", "COVER", "SUBS", "SUB_STYLE", "SUB_TIMING", "REMAKE_STYLE", "REMAKE_PACE", "SHORT_VERSION", "REEL_LEN", "REEL_SHOTS", "REEL_CTA", "REEL_ASK", "POST_RECIPE", "TIPS",
    "QTY_CHECK",
    "TIME_SKIP_LABEL", "BRAND_ENDING", "BRAND_NAME", "BRAND_COLOR", "BRAND_LOOK", "BRAND_GRAIN", "BRAND_TAGLINE", "BRAND_CLOSE",
    "BRAND_SERIES", "BRAND_STING", "COVER_TEMPLATE", "BRAND_LOGO", "BRAND_INTRO", "VOICE_SEPARATION",
    "OST_AUTO", "CUT_PROMO", "REVIEW_SCRIPT", "NO_SPEECH", "BGM_ORIG", "BGM_SOURCE", "BGM_LINKS", "VOICE_BED", "SCENE_ANALYSIS", "TEXT_DETECT", "TEXT_INPAINT", "FRAMING_AUTO", "TALK_ZOOM",
    "SOURCE_CREDIT", "KAGGLE_USE", "KAGGLE_ANALYZE", "KAGGLE_ASR", "VOICE_SEP_MODEL", "SFX_SEP", "INTERP", "VOICE_LEAD_TRIM",
    "IMG_UPSCALE", "AUTO_POST", "AUTO_MODE", "AUTO_PER_DAY", "AUTO_TIMES",
    "AUTO_POST_VERSION", "AUTO_SKIP_ADS", "AUTO_MIN_HEIGHT", "TIKTOK_KIT",
    "AUTO_PLATFORMS", "AUTO_SOURCES", "AUTO_TIKTOK_SOURCES", "ALLOWED_USERS", "ADMIN_CHAT_ID", "NOTIFY_JOBS",
    "ALLOWED_SOURCES", "ZOOM_APP_TYPE", "ZOOM_ALLOWED_USERS", "ZOOM_ADMIN",
    "KIDS_AUTO", "KIDS_KAGGLE_RETRY_DAYS", "KIDS_TIMES", "KIDS_YT_TIMES", "KIDS_YT_MADE_FOR_KIDS", "KIDS_LEARN", "KIDS_WEEKLY", "KIDS_WEEKLY_MAX", "KIDS_FB_PAGE_ID", "KIDS_FB_PAGE_TOKEN", "KIDS_YT_REFRESH_TOKEN", "KIDS_TIKTOK_REFRESH_TOKEN",
    "KIDS_TIKTOK_KIT",
    "KIDS_VOICE", "KIDS_MULTI_VOICE", "KIDS_EN_VOICE", "KIDS_IMAGE_MODEL", "KIDS_LORA", "KIDS_IMAGE_CHECK",
    "KIDS_LLM_PROVIDER", "KIDS_GEMINI_MODEL", "KIDS_GEMINI_REVISE_MODEL", "KIDS_GEMINI_THINKING",
    "KIDS_LLM_PATTERN", "KIDS_LLM_HF", "KIDS_LLM_THINK", "KIDS_KAGGLE_SOURCES", "KIDS_CHANNEL_NAME", "KIDS_WORLD_NAME",
    "KIDS_TAGLINE",
    "KIDS_HASHTAGS", "KIDS_KEYWORDS", "KIDS_TITLE_TAG", "KIDS_CTA", "KIDS_MOTION", "KIDS_ENDING", "KIDS_FX", "KIDS_SUBS", "KIDS_BGM_LINKS", "KIDS_BGM",
    "CEL_AUTO", "CEL_AHEAD_DAYS", "CEL_MANUAL", "CEL_MANUAL_BATCH", "CEL_TIMES", "CEL_TZ", "CEL_CHANNEL_NAME", "CEL_HASHTAGS", "CEL_TTS", "CEL_VOICE", "CEL_SPEED", "CEL_SFX", "CEL_GEMINI_MODEL",
    "CEL_GEMINI_REVISE_MODEL", "CEL_LEARN", "CEL_YT_REFRESH_TOKEN",
    "GEMINI_MODEL", "GEMINI_FALLBACK_MODELS", "GEMINI_ASR_MODEL", "OPENROUTER_MODEL", "GROQ_WHISPER_MODEL", "ASR_ORDER",
    "ASR_VOCAB",
)
assert sorted(DISPLAY_ORDER) == sorted(BY_KEY), "DISPLAY_ORDER phải liệt kê đủ mọi khoá trong SCHEMA"

SECRET_KEYS = frozenset(s.key for s in SCHEMA if s.secret)
REAUTH_KEYS = frozenset(s.key for s in SCHEMA if s.reauth)
# khoá KHÔNG gửi sang notebook Kaggle: bí mật + tài khoản/quyền/tự đăng (Kaggle không cần, lộ ra là thiệt)
SNAPSHOT_EXCLUDE_PREFIXES = ("KAGGLE_", "FB_", "AUTO_", "ALLOWED_", "ADMIN_", "ZOOM_", "NOTIFY_", "KIDS_", "YT_",
                             "TIKTOK_", "CEL_")


# ---------------- lưu trữ ----------------

def read_overrides(path: str) -> dict[str, str]:
    """settings.json -> {khoá: giá trị}. Không có tệp: {}; tệp hỏng: ValueError/OSError cho caller quyết."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("settings.json không phải object JSON")
    return {str(k): str(v) for k, v in data.items()}


def write_overrides(path: str, data: Mapping[str, str]) -> None:
    """Ghi atomically (tệp tạm + os.replace), tệp chứa key API nên tạo ra đã là 0600, không có lúc 0644."""
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(dict(data), f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)                                  # tệp tạm còn sót từ trước mang quyền cũ: ép lại
    os.replace(tmp, path)


def merge_updates(current: Mapping[str, str], updates: Mapping[str, object]) -> dict[str, str]:
    """Áp các thay đổi từ web lên bản đè hiện có. Giá trị rỗng = không đổi; "-" = xoá (quay về biến môi trường).
    Khoá lạ bị bỏ qua. Ném ValueError (câu báo cho người dùng) ở giá trị sai đầu tiên; không ghi gì khi lỗi."""
    out = dict(current)
    for k, raw in (updates or {}).items():
        s = BY_KEY.get(k)
        if s is None:
            continue
        v = str(raw).strip()
        if v == "-":
            out.pop(k, None)
        elif v:
            out[k] = s.check(v)
    return out


def changed_reauth_keys(effective: Mapping[str, str], overrides: Mapping[str, str],
                        updates: Mapping[str, object]) -> list[str]:
    """Các khoá cần nhập lại mật khẩu mà `updates` THẬT SỰ đổi (gửi lại đúng giá trị cũ thì không hỏi)."""
    out = []
    for k, raw in (updates or {}).items():
        s = BY_KEY.get(k)
        if s is None or not s.reauth:
            continue
        v = str(raw).strip()
        if not v:
            continue
        if v == "-":
            if k in overrides:
                out.append(k)
            continue
        try:
            v = s.check(v)
        except ValueError:
            continue                                      # giá trị sai: báo lỗi hợp lệ ở bước lưu, không hỏi mật khẩu
        if v != effective.get(k, ""):
            out.append(k)
    return out


def mask(value: str) -> str:
    """Hiển thị bí mật: 'AIza•••ijk' / '(đã đặt)'."""
    return (value[:4] + "•••" + value[-3:]) if len(value) > 10 else ("(đã đặt)" if value else "")


def snapshot(values: Mapping[str, str]) -> dict[str, str]:
    """Cài đặt gửi sang notebook Kaggle: KHÔNG bao giờ có bí mật hay tài khoản, dù ai thêm khoá mới sau này."""
    return {s.key: values[s.key] for s in SCHEMA
            if not s.secret and not s.key.startswith(SNAPSHOT_EXCLUDE_PREFIXES)}


def describe(effective: Mapping[str, str], overridden: Iterable[str], pending: Iterable[str] = ()) -> dict[str, dict]:
    """Cho web: giá trị (bí mật thì che), đã đè chưa, lựa chọn, nhóm, nhãn, chú thích, cần nhập lại mật khẩu không,
    đang chờ job hiện tại xong mới áp dụng không."""
    over, wait = set(overridden), set(pending)
    out: dict[str, dict] = {}
    for k in DISPLAY_ORDER:
        s = BY_KEY[k]
        v = effective.get(k, "")
        d: dict = {"value": mask(v) if s.secret else v, "set": bool(v), "overridden": k in over, "group": s.group,
                   "label": s.label, "help": s.help, "link": s.link, "need": s.need}
        if s.options:
            d["options"] = [list(o) for o in s.options]
        if s.reauth:
            d["reauth"] = True
        if k in wait:
            d["pending"] = True
        out[k] = d
    return out
