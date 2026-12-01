"""1.12.1 — TikTok: máy chủ bot mất mạng / DNS tạm lỗi («Cannot connect to host open.tiktokapis.com:443 ssl:default
[Temporary failure in name resolution]», 01/12) không làm mất video: thử lại sớm, không tính vào MAX_TRIES, báo một lần;
trạng thái ghi tên video thử thay vì «video #0»."""
import asyncio
import socket

import aiohttp
from aiohttp.client_reqrep import ConnectionKey

import config
from rmvideo.app import tiktok
from test_v1100 import NOW, _job, _with_tiktok, tt  # noqa: F401  (tt: fixture)

KEY = ConnectionKey("open.tiktokapis.com", 443, True, True, None, None, None)


def _dns() -> Exception:
    return aiohttp.ClientConnectorDNSError(KEY, socket.gaierror(-3, "Temporary failure in name resolution"))


def test_net_error_explains_server_side_network_problems():
    assert "không tra được địa chỉ open.tiktokapis.com" in tiktok.net_error(_dns())
    assert "DNS" in tiktok.net_error(aiohttp.ClientConnectorError(KEY, OSError(-3, "Temporary failure in name resolution")))
    assert "mất kết nối" in tiktok.net_error(aiohttp.ServerDisconnectedError())
    assert "quá giờ" in tiktok.net_error(asyncio.TimeoutError())
    assert tiktok.net_error(tiktok.TTError("TikTok không nhận khúc 1/1 (HTTP 503)", "upload_http", 503)) == ""
    assert tiktok.net_error(ValueError("x")) == ""


def test_dns_failure_retries_soon_without_burning_tries(monkeypatch, tt, tmp_path):  # noqa: F811
    sent = tt
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT1"})
    Job, path = _job(tmp_path, jid=31)
    tiktok.after_facebook("kids", Job, path, "fb", None, now=NOW)
    assert tiktok.send_test("kids", now=NOW) and len(tiktok.load_state()["items"]) == 2
    st = tiktok.load_state()
    st["items"][0]["status"] = "posted"                       # chỉ còn video thử chờ gửi
    tiktok.save_state(st)
    real = tiktok.access_token

    async def down(ch, s, margin=300):
        raise _dns()
    monkeypatch.setattr(tiktok, "access_token", down)
    t, waits = NOW, []
    for _ in range(tiktok.MAX_TRIES + 3):                     # mạng hỏng lâu hơn MAX_TRIES lượt: vẫn không bỏ video
        it = next(i for i in tiktok.load_state()["items"] if i["status"] == "pending")
        t = max(t, float(it.get("next_try") or 0))
        r = asyncio.run(tiktok.tick(now=t))
        assert "lỗi mạng" in r and "DNS" in r
        nxt = next(i for i in tiktok.load_state()["items"] if i["key"] == it["key"])["next_try"]
        waits.append(round(nxt - t))
    items = tiktok.load_state()["items"]
    it = items[1]
    assert it["status"] == "pending" and it["tries"] == 0 and it["net"] == tiktok.MAX_TRIES + 3
    assert waits == [60, 120, 240, 480, 900, 900, 900, 900]                      # thử lại sau 1 phút, chậm dần tới 15 phút
    warn = [m for m in sent if "lần liên tiếp" in m]
    assert len(warn) == 1 and "DNS" in warn[0] and "video thử (video #31)" in warn[0]
    # trạng thái: tên video thử, không phải «video #0»; câu lỗi dễ hiểu
    lines = tiktok.status_lines("kids", t)
    err = next(x for x in lines if x.startswith("TikTok lỗi gần nhất"))
    assert "video #0" not in err and "DNS của máy chủ tạm lỗi" in err
    # mạng lại: gửi được, xoá đếm lỗi mạng
    monkeypatch.setattr(tiktok, "access_token", real)
    st = tiktok.load_state()
    st["items"][1]["next_try"] = 0
    tiktok.save_state(st)
    r, _c = asyncio.run(_with_tiktok(monkeypatch, lambda: tiktok.tick(now=t + 1)))
    assert "đã tải video thử (video #31)" in r
    done = tiktok.load_state()["items"][1]
    assert done["status"] == "processing" and done["net"] == 0 and done["why"] == ""


def test_test_item_error_line_uses_label(tt, tmp_path):  # noqa: F811
    config.save_settings({"KIDS_TIKTOK_REFRESH_TOKEN": "RT1"})
    Job, path = _job(tmp_path, jid=31)
    tiktok.after_facebook("kids", Job, path, "fb", None, now=NOW)
    tiktok.send_test("kids", now=NOW)
    st = tiktok.load_state()
    test = next(i for i in st["items"] if i.get("draft"))
    test["why"] = "lỗi thử"
    tiktok.save_state(st)
    err = next(x for x in tiktok.status_lines("kids", NOW) if x.startswith("TikTok lỗi gần nhất"))
    assert err == f"TikTok lỗi gần nhất ({test['label']}): lỗi thử" and "video thử (video #31)" in err
