"""1.6.3: video truyện bé mã hoá bằng GPU giữ trần bitrate (file nhẹ, tải về nhanh); yt-dlp thử lại khi mạng đứt;
tải output Kaggle 8 luồng."""
import kaggle_api
from rmvideo.media import fetch, renderer


def test_kids_on_gpu_encodes_by_bitrate_not_cq(monkeypatch):
    monkeypatch.setattr(renderer, "nvenc", lambda: ["-preset", "p5", "-tune", "hq"])
    args = renderer.encode_args(1920, quality="kids")
    assert args[args.index("-c:v") + 1] == "h264_nvenc" and "-cq" not in args
    assert args[args.index("-b:v") + 1] == "4000k" and args[args.index("-maxrate") + 1] == "5500k"
    assert args[args.index("-bufsize") + 1] == "9000k"
    small = renderer.encode_args(1280, quality="kids")
    assert small[small.index("-b:v") + 1] == "2200k" and small[small.index("-maxrate") + 1] == "3000k"
    other = renderer.encode_args(1920, quality="high")        # profile khác trên GPU vẫn theo chất lượng (cq)
    assert other[other.index("-cq") + 1] == "19" and other[other.index("-b:v") + 1] == "0"


def test_kids_on_cpu_keeps_crf(monkeypatch):
    monkeypatch.setattr(renderer, "nvenc", lambda: None)
    args = renderer.encode_args(1920, quality="kids")
    assert args[args.index("-c:v") + 1] == "libx264" and args[args.index("-crf") + 1] == "21" and "-b:v" not in args
    assert args[args.index("-maxrate") + 1] == "5500k"


def test_ytdlp_retries_network_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch.config, "YTDLP_COOKIES", "")
    opts: dict = {}
    fetch._add_cookies(opts, str(tmp_path))
    assert opts["retries"] == 10 and opts["fragment_retries"] == 10 and opts["file_access_retries"] == 3
    sleep = opts["retry_sleep_functions"]["http"]
    assert sleep(n=0) == 3.0 and sleep(n=1) == 6.0 and sleep(n=20) == 30.0
    assert opts["retry_sleep_functions"]["fragment"](n=0) == 3.0
    opts = {"retries": 3, "fragment_retries": 5}                  # trình tải (download_format) giữ số lần riêng
    fetch._add_cookies(opts, str(tmp_path))
    assert opts["retries"] == 3 and opts["fragment_retries"] == 5 and opts["file_access_retries"] == 3


def test_kaggle_output_downloads_in_eight_parts():
    assert kaggle_api.DL_PARTS == 8
