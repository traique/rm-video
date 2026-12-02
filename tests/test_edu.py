"""📚 Video học từ sách giáo khoa (1.14.0): kho PDF, mục lục, Gemini đọc bài (giả), kiểm bám sách, kịch bản, dựng mẫu cảnh
HTML (Chromium), việc Kaggle, luồng Botkeep, cài đặt / spec không lộ bí mật, web."""
import asyncio
import json
import os
import random
import subprocess

import pytest

import config
import edu_auto
import kaggle_job
import kaggle_worker
import vi_text
from rmvideo.app import job_factory
from rmvideo.edu import frames, ground, job as edu_job, pdf, prompts, reader, render, script as script_mod
from rmvideo.kids import images as images_mod

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


# ---------------- dữ liệu mẫu ----------------

def _book_pdf(path: str, n: int = 8, text: bool = True) -> str:
    """PDF n trang: trang 1 mục lục, «BÀI k» ở đầu các trang 3, 5, 7; số trang in ở cuối (= trang PDF - 1)."""
    import pymupdf
    doc = pymupdf.open()
    for k in range(n):
        page = doc.new_page(width=420, height=595)
        if text:
            if k == 0:
                page.insert_text((40, 80), "MUC LUC\nBai 1 Su bien doi hoa hoc ....... 2\nBai 2 Nang luong ....... 4", fontsize=12)
            elif k % 2 == 0:
                page.insert_text((40, 60), f"BÀI {k // 2} Chu de so {k // 2}", fontsize=16)
                page.insert_text((40, 120), "\n".join(["Noi dung bai hoc, chat bien doi thanh chat khac."] * 12), fontsize=10)
            else:
                page.insert_text((40, 120), "\n".join(["Trang tiep theo cua bai, thi nghiem giam va baking soda."] * 12), fontsize=10)
            page.insert_text((200, 580), str(k), fontsize=9)
        else:
            page.draw_rect(pymupdf.Rect(20, 20, 400, 575), color=(0, 0, 0), width=1)
    doc.save(path)
    doc.close()
    return path


LESSON = {"book": "Khoa học 5 — Kết nối tri thức", "slug": "khoa-hoc-5", "no": 1, "title": "Sự biến đổi hoá học",
          "summary": "Chất có thể biến đổi thành chất khác khi đốt, trộn giấm với baking soda.", "pdf_pages": [3, 4, 5],
          "read_model": "test",
          "sections": [{"heading": "Biến đổi hoá học là gì", "page": 3, "text": "Đốt tờ giấy, giấy thành tro: chất mới xuất hiện."},
                       {"heading": "Thí nghiệm", "page": 4, "text": "Trộn 2 thìa giấm với baking soda, bọt khí bay lên trong 30 giây."}],
          "facts": [{"text": "Đốt giấy thành tro là biến đổi hoá học", "page": 3, "kind": "fact"},
                    {"text": "Nước đá tan thành nước là biến đổi lí học", "page": 4, "kind": "fact"},
                    {"text": "Sắt để lâu bị gỉ, nhiệt độ cao làm phản ứng nhanh gấp 2 lần", "page": 5, "kind": "number"}],
          "figures": [{"page": 4, "caption": "Hình 2: Giấm gặp baking soda", "content": "Cốc giấm sủi bọt khi thêm bột"}],
          "terms": [{"term": "Biến đổi hoá học", "meaning": "Chất này biến thành chất khác", "page": 3}],
          "questions": [{"text": "Đốt nến có phải biến đổi hoá học không?", "page": 5}],
          "numbers": ["30 giây", "2 thìa", "2 lần"],
          "ideas": [{"title": "Giấy cháy thành gì?", "hook": "Tờ giấy biến mất đi đâu?", "concept": "Đốt giấy -> tro, chất mới", "pages": [3]},
                    {"title": "Giấm gặp baking soda", "hook": "Cốc nước sủi bọt như núi lửa!", "concept": "Thí nghiệm bọt khí", "pages": [4]}]}


def _good_script() -> dict:
    """Kịch bản đạt bộ kiểm: 7 cảnh, hook đầu, xen kẽ mẫu, 6-60 chữ / cảnh, tổng 130-240, số liệu + trang trong bài."""
    def nar(s: str) -> str:
        return " ".join(s.split())
    return {"title": "Giấy cháy thành gì?",
            "scenes": [
                {"template": "hook", "title": "GIẤY BIẾN ĐI ĐÂU?", "narration": nar("Đốt một tờ giấy, lửa cháy xong chỉ còn tro đen. Tờ giấy biến đi đâu rồi?"),
                 "items": [], "pairs": [], "image_en": "a sheet of paper burning with orange flames, black ash", "answer": 0, "pages": [3]},
                {"template": "term", "title": "Biến đổi hoá học", "narration": nar("Sách gọi đây là biến đổi hoá học: chất này biến thành chất khác hẳn, không quay lại được như cũ nữa."),
                 "items": [], "pairs": [{"k": "Biến đổi hoá học", "v": "Chất này biến thành chất khác"}], "image_en": "", "answer": 0, "pages": [3]},
                {"template": "compare", "title": "Hoá học hay lí học?", "narration": nar("So sánh nè: đốt giấy ra tro là hoá học, còn nước đá tan thành nước chỉ là lí học, vì vẫn là nước."),
                 "items": ["Hoá học", "Lí học"], "pairs": [{"k": "Đốt giấy thành tro", "v": "Nước đá tan thành nước"}, {"k": "Sắt bị gỉ", "v": "Nước đá"}],
                 "image_en": "", "answer": 0, "pages": [3, 4]},
                {"template": "figure", "title": "Giấm gặp baking soda", "narration": nar("Thí nghiệm trong sách: trộn hai thìa giấm với baking soda, bọt khí bay lên trong ba mươi giây."),
                 "items": [], "pairs": [], "image_en": "a glass of vinegar fizzing with white foam after adding baking soda", "answer": 0, "pages": [4]},
                {"template": "steps", "title": "Làm thử ở nhà", "narration": nar("Ba bước thôi: đổ giấm vào cốc, thêm baking soda, rồi quan sát bọt khí nổi lên nha."),
                 "items": ["Đổ giấm vào cốc", "Thêm baking soda", "Quan sát bọt khí"], "pairs": [], "image_en": "", "answer": 0, "pages": [4]},
                {"template": "quiz", "title": "Đốt nến có phải biến đổi hoá học không?", "narration": nar("Đố bạn: đốt nến có phải biến đổi hoá học không? Nghĩ kĩ rồi chọn nha."),
                 "items": ["Có, vì sáp thành chất khác", "Không, sáp chỉ chảy ra"], "pairs": [], "image_en": "", "answer": 0, "pages": [5]},
                {"template": "end", "title": "Nhớ nè", "narration": nar("Vậy là chất có thể biến thành chất khác. Hẹn gặp bạn ở bài sau nha."),
                 "items": ["Biến đổi hoá học", "Chất mới"], "pairs": [], "image_en": "", "answer": 0, "pages": [3, 5]}],
            "description": "Đốt giấy, giấm gặp baking soda: biến đổi hoá học là gì?", "hashtags": ["khoahoc5", "bienDoiHoaHoc"]}


def _png(path, hue):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=180x320:d=1", "-frames:v", "1",
                    "-vf", f"hue=h={hue}", path], check=True)
    return path


def _wav(path, dur=1.0):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}", "-af",
                    "apad=pad_dur=0.3", "-ar", "24000", "-ac", "1", path], check=True)
    return path


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MAX_QUEUE", 1000)      # hàng đợi dùng chung còn job của test trước trong cả bộ
    monkeypatch.setattr(pdf, "BOOKS_DIR", str(tmp_path / "books"))
    monkeypatch.setattr(reader, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(edu_auto, "STATE_FILE", str(tmp_path / "edu_auto.json"))
    monkeypatch.setattr(edu_auto, "BGM_DIR", str(tmp_path / "bgm"))
    return tmp_path


def _chromium_ok() -> bool:
    if not frames.available():
        return False
    if os.environ.get("EDU_CHROMIUM"):
        return True
    for b in frames.FALLBACK_BIN:
        if os.path.exists(b):
            os.environ["EDU_CHROMIUM"] = b
            return True
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
        return True
    except Exception:
        return False


# ---------------- kho PDF + mục lục ----------------

def test_pdf_store_and_toc_from_text(store, tmp_path):
    src = _book_pdf(str(tmp_path / "up.pdf"))
    meta = pdf.add_book(src, "Khoa học 5 — Kết nối tri thức")
    assert meta["slug"] == "khoa-hoc-5-ket-noi-tri-thuc" and meta["pages"] == 8 and meta["text_layer"]
    assert not os.path.exists(src) and os.path.exists(pdf.pdf_path(meta["slug"]))
    ls = meta["lessons"]
    assert [x["no"] for x in ls] == [1, 2, 3] and ls[0]["page"] == 2 and ls[0]["page_to"] == 3 and ls[2]["page_to"] == 7
    assert meta["toc_source"] == "text" and pdf.lesson_of(meta, 2)["title"].startswith("Chu de")
    bks = pdf.books()
    assert len(bks) == 1 and bks[0]["has_pdf"] and bks[0]["slug"] == meta["slug"]
    assert pdf.page_text(pdf.pdf_path(meta["slug"]), 2).startswith("BÀI 1")
    imgs = pdf.render_pages(pdf.pdf_path(meta["slug"]), [2, 3], str(tmp_path / "pg"))
    assert [os.path.basename(p) for p in imgs] == ["page_003.jpg", "page_004.jpg"] and os.path.getsize(imgs[0]) > 1000
    pdf.remove_book(meta["slug"])
    assert pdf.books() == [] and pdf.load_meta(meta["slug"]) is None


def test_scan_toc_and_read_lesson_with_fake_gemini(store, tmp_path):
    src = _book_pdf(str(tmp_path / "scan.pdf"), text=False)          # bản scan: không lớp chữ -> Gemini đọc mục lục
    meta = pdf.add_book(src, "Khoa học 5")
    assert not meta["text_layer"] and meta["lessons"] == [] and meta["toc_source"] == ""
    calls = []

    async def ask(prompt, schema, label, images):
        calls.append((label, len(images)))
        props = schema.get("properties") or {}
        if "lessons" in props:
            return json.dumps({"lessons": [{"no": 1, "title": "Sự biến đổi hoá học", "printed_page": 2},
                                           {"no": 2, "title": "Năng lượng", "printed_page": 4}, {"no": 2, "title": "trùng", "printed_page": 6}]})
        if "pages" in props:
            return json.dumps({"pages": [{"label": os.path.basename("x"), "printed_page": 0}]})     # không đọc được số trang
        return json.dumps({"title": "Sự biến đổi hoá học", "summary": "Chất biến thành chất khác.",
                           "sections": [{"heading": "Mở đầu", "page": 99, "text": "..."}],
                           "facts": [{"text": "Đốt giấy thành tro", "page": 3, "kind": "fact"}],
                           "figures": [], "terms": [], "questions": [], "numbers": ["30 giây"],
                           "ideas": [{"title": "Giấy cháy thành gì?", "hook": "?", "concept": "tro", "pages": [3, "4"]}]})
    slug = meta["slug"]
    meta = asyncio.run(reader.scan_toc(slug, ask=ask))
    ls = meta["lessons"]
    assert [x["no"] for x in ls] == [1, 2] and ls[0]["page"] == 1 and ls[0]["page_to"] == 2 and ls[1]["page_to"] == 7
    assert meta["toc_source"] == "gemini" and meta["offset"] == 0 and calls[0][1] == 8   # 8 trang mục lục (đầu + cuối)
    lesson = asyncio.run(reader.lesson(slug, 1, ask=ask))
    assert lesson["pdf_pages"] == [2, 3] and lesson["book"] == "Khoa học 5" and lesson["no"] == 1
    assert lesson["sections"][0]["page"] == 3 and lesson["ideas"][0]["pages"] == [3]   # trang lạ kéo về trang gần nhất trong bài
    assert os.path.exists(reader.cache_path(meta, 1))
    n = len(calls)
    assert asyncio.run(reader.lesson(slug, 1, ask=ask))["title"] == lesson["title"] and len(calls) == n   # cache
    with pytest.raises(RuntimeError, match="chưa có bài 9"):
        asyncio.run(reader.lesson(slug, 9, ask=ask))


# ---------------- kiểm bám sách + kịch bản ----------------

def test_ground_validate_good_and_bad():
    good = ground.normalize(_good_script())
    assert ground.validate(good, LESSON) == [] and ground.blocking(good, LESSON) == []
    assert ground.lesson_numbers(LESSON) >= {"30", "2"} and ground.lesson_pages(LESSON) == {3, 4, 5}
    assert "GIẤY BIẾN ĐI ĐÂU" in ground.script_text(good) and ground.sources_table(good)[0]["pages"] == [3]

    def bad(mut):
        s = _good_script()
        mut(s)
        return ground.validate(ground.normalize(s), LESSON)
    assert any("số «95»" in p for p in bad(lambda s: s["scenes"][1].__setitem__("narration", s["scenes"][1]["narration"] + " Có tới 95 phần trăm chất mới.")))
    assert any("trang [9]" in p for p in bad(lambda s: s["scenes"][2].__setitem__("pages", [9])))
    assert any("đăng ký" in p for p in bad(lambda s: s["scenes"][6].__setitem__("narration", "Nhớ đăng ký kênh để xem bài mới nha các bạn nhỏ ơi.")))
    assert any("cảnh 1 phải là hook" in p for p in bad(lambda s: s["scenes"].reverse()))
    assert any("cùng mẫu" in p for p in bad(lambda s: s["scenes"][2].__setitem__("template", "term")))
    assert any("tiếng Việt" in p for p in bad(lambda s: s["scenes"][4].__setitem__("narration", "Pour the vinegar into the glass and add some soda now.")))
    assert any("quiz" in p and "answer" in p for p in bad(lambda s: s["scenes"][5].__setitem__("answer", 7)))
    assert any("image_en" in p for p in bad(lambda s: s["scenes"][3].__setitem__("image_en", "")))
    assert any("cần 5-9 cảnh" in p for p in bad(lambda s: s.__setitem__("scenes", s["scenes"][:2])))
    assert ground.numbers_in("37,5 độ, 1.000 km, năm 1945") == {"37.5", "1000", "1945"}


def test_prompts_and_schema():
    sch = prompts.gemini_schema(prompts.SCRIPT_SCHEMA, prompts.SCRIPT_ORDER)
    assert "additionalProperties" not in json.dumps(sch) and sch["propertyOrdering"] == list(prompts.SCRIPT_ORDER)
    assert set(sch["properties"]["scenes"]["items"]["properties"]["template"]["enum"]) == set(prompts.TEMPLATES)
    p = prompts.script_prompt(LESSON, LESSON["ideas"][0], edu_auto.channel(), ["cảnh 2: lời 3 chữ"], _good_script())
    assert "Giấy cháy thành gì?" in p and "cảnh 2: lời 3 chữ" in p and "baking soda" in p and "Học Vui" in p
    assert "trang 3, 4" in prompts.lesson_prompt("Khoa học 5", 1, [3, 4]) and "mục lục" in prompts.toc_prompt("Khoa học 5").lower()
    assert prompts.image_prompt(_good_script()["scenes"][0]).endswith(prompts.STYLE_EN)
    assert "text" in prompts.STYLE_EN.lower()                                   # ảnh vẽ không chữ


def test_script_write_retries_with_feedback():
    seen = []

    async def ask(prompt, schema, label):
        seen.append(prompt)
        if len(seen) == 1:
            return "không phải json {"
        if len(seen) == 2:
            s = _good_script()
            s["scenes"][1]["narration"] += " Có 95 phần trăm chất mới."
            return json.dumps(s)
        return json.dumps(_good_script())
    sc, attempts = asyncio.run(script_mod.write(LESSON, LESSON["ideas"][0], edu_auto.channel(), ask=ask))
    assert len(attempts) == 3 and attempts[0]["problems"][0].startswith("JSON hỏng") and "95" in attempts[1]["problems"][0]
    assert "95" in seen[2] and sc["title"] == "Giấy cháy thành gì?" and not attempts[-1]["problems"]

    async def always_bad(prompt, schema, label):
        s = _good_script()
        s["scenes"] = s["scenes"][:2]
        return json.dumps(s)
    with pytest.raises(script_mod.ScriptRejected) as e:
        asyncio.run(script_mod.write(LESSON, LESSON["ideas"][0], edu_auto.channel(), ask=always_bad))
    assert len(e.value.attempts) == 1 + script_mod.RETRIES
    title, desc, tags = script_mod.post_pack(sc, LESSON, edu_auto.channel())
    assert title == sc["title"] and "Nội dung bám theo SGK Khoa học 5" in desc and tags.startswith("#khoahoc5 #bienDoiHoaHoc #hoctap")


def test_pick_idea_rotates_and_state(store):
    i, idea = edu_auto.pick_idea(LESSON, [], 1)
    assert i == 1 and idea["title"] == "Giấm gặp baking soda"
    i, idea = edu_auto.pick_idea(LESSON, ["Giấy cháy thành gì?"], None, random.Random(1))
    assert i == 1
    i, _ = edu_auto.pick_idea(LESSON, [x["title"] for x in LESSON["ideas"]], None, random.Random(1))    # hết ý: xoay lại
    assert i in (0, 1)
    st = edu_auto.load_state()
    assert st["videos"] == [] and edu_auto.used_ideas(st, "khoa-hoc-5", 1) == []
    assert "Chưa có sách" in edu_auto.status_text()


def test_vi_text_edu_units():
    assert vi_text.normalize("331.212 km², thế kỉ XIX") == "ba trăm ba mươi mốt ngàn hai trăm mười hai ki lô mét vuông, thế kỉ mười chín"
    assert vi_text.normalize("chương III, 2 m2") == "chương ba, hai mét vuông"
    assert vi_text.normalize("Vua IV") == "Vua IV"                              # không có từ dẫn: để nguyên


# ---------------- dựng ----------------

def test_render_plan():
    pl = render.plan([3.0, 4.0, 5.0])
    assert pl["factor"] == 1.0 and pl["pad"] == render.PAD and pl["length"] == pytest.approx(
        sum(2 * render.PAD + d for d in [3.0, 4.0, 5.0]) + 2 * render.GAP + render.HOOK_GAP - render.GAP + render.TAIL, abs=0.5) \
        or pl["length"] < render.MAX_LEN
    assert pl["scenes"][0]["start"] == 0 and pl["scenes"][1]["start"] >= pl["scenes"][0]["end"]
    assert all(s["voice_at"] >= s["start"] for s in pl["scenes"])
    big = render.plan([10.5] * 8)
    assert big["length"] <= render.MAX_LEN + 0.01 and 1.0 < big["factor"] <= render.TEMPO_HARD and big["pad"] >= render.PAD_MIN
    huge = render.plan([12.0] * 9)                                            # không thể vừa: nhanh tối đa, dài hơn
    assert huge["factor"] == render.TEMPO_HARD and huge["length"] > render.MAX_LEN


@pytest.mark.skipif(not _chromium_ok(), reason="không có Chromium / Playwright")
def test_frames_capture_small(tmp_path):
    scenes = render.scene_payloads(_good_script()["scenes"][:3], render.plan([1.0, 1.0, 1.0]), [1.0, 1.0, 1.0], [None] * 3,
                                   edu_auto.channel(), "Bài 1", "teal")
    res = frames.capture(scenes, str(tmp_path / "fr"), W=180, H=320, fps=6, workers=2)
    n = round(scenes[-1]["end"] * 6)
    assert res["frames"] == n and len(res["keys"]) == 3 and all(os.path.getsize(k) > 500 for k in res["keys"])
    assert all(os.path.exists(os.path.join(tmp_path, "fr", f"f_{k:06d}.jpg")) for k in range(n))


async def _small_render(script_scenes, clips, images, out, tmp, **kw):
    kw.update(W=180, H=320, fps=8)
    return await _ORIG_RENDER(script_scenes, clips, images, out, tmp, **kw)


_ORIG_RENDER = render.render


async def _qa_small(path):
    return [] if os.path.exists(path) else ["không có file video"]


@pytest.mark.skipif(not _chromium_ok(), reason="không có Chromium / Playwright")
def test_kaggle_job_edu_end_to_end(tmp_path, monkeypatch):
    drawn = []

    def fake_images(plist, seeds, out_dir, model="schnell", log=None, *a, **kw):
        drawn.extend(plist)
        assert model == "schnell" and len(plist) == len(seeds) == 2 and all(p.endswith(prompts.STYLE_EN) for p in plist)
        os.makedirs(out_dir, exist_ok=True)
        return [_png(os.path.join(out_dir, f"scene_{k + 1:02d}.png"), k * 60) for k in range(len(plist))]
    monkeypatch.setattr(images_mod, "generate", fake_images)
    monkeypatch.setattr(images_mod, "prefetch", lambda model, log=None: None)
    monkeypatch.setattr(render, "render", _small_render)
    monkeypatch.setattr(edu_job, "qa_video", _qa_small)
    voices = []

    def make_synth(spec, ref):
        async def synth(items, tmp):
            voices.extend(it[2] for it in items)
            return {it[0]: {"path": _wav(os.path.join(tmp, f"v{it[0]}.wav"), 0.9), "words": None} for it in items}
        return synth
    monkeypatch.setattr(kaggle_job, "make_synth", make_synth)
    spec = {"kind": "edu", "script": ground.normalize(_good_script()), "lesson": {"no": 1, "title": LESSON["title"], "book": LESSON["book"]},
            "voice": {"engine": "vieneu", "name": "Thục Đoan"}, "image": {"model": "schnell"}, "channel": edu_auto.channel(),
            "music": None, "subs": True, "seed": 3, "token": "e1"}
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    monkeypatch.setattr(kaggle_job, "JOB_TMP", str(tmp_path / "rm_job"))
    res = kaggle_job.main(spec, str(out_dir))[0]
    assert res["ok"] and res["kind"] == "edu" and res["token"] == "e1", res.get("error")
    assert voices == ["Thục Đoan"] * 7 and len(drawn) == 2 and res["timings"]["image_scenes"] == 2
    assert "tờ giấy" in res["srt"] and "hoá học" in res["srt"].lower()                   # file .srt giao kèm: đủ lời
    ass = open(os.path.join(f"{tmp_path}/rm_job_0", "edu_render", "subs.ass"), encoding="utf-8").read()
    assert "tờ giấy" not in ass and "hoá học" in ass                                        # in lên hình: bỏ cảnh hook
    assert (out_dir / "output.mp4").exists() and (out_dir / "cover.jpg").exists() and (out_dir / "key_00.jpg").exists()
    sj = json.loads((out_dir / "script.json").read_text(encoding="utf-8"))
    assert len(sj["plan"]["scenes"]) == 7 and sj["images"][0] and not sj["images"][1]
    assert 8 < res["duration"] < 30 and res["accent"] in render.ACCENTS
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "csv=p=0",
                            str(out_dir / "output.mp4")], capture_output=True, text=True).stdout
    assert "video,180,320" in probe and "audio" in probe


# ---------------- luồng Botkeep ----------------

def _fake_produce(tmp_path, calls):
    async def produce(spec, tmp, on_step=None):
        calls.append(spec)
        out = str(tmp_path / "k_output.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=180x320:d=2", "-f", "lavfi",
                        "-i", "sine=frequency=300:duration=2", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt",
                        "yuv420p", "-c:a", "aac", "-shortest", out], check=True)
        cov = str(tmp_path / "k_cover.jpg")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out, "-frames:v", "1", cov], check=True)
        return {"ok": True, "kind": "edu", "video": out, "srt": "1\n00:00:00,000 --> 00:00:01,000\nsách\n", "duration": 68.0,
                "music": False, "notes": ["ghi chú Kaggle"], "timings": {"images": 40, "image_scenes": 2, "tts": 20, "frames": 2000, "render": 60},
                "files": {"cover.jpg": cov}}
    return produce


def _with_book(tmp_path):
    return pdf.add_book(_book_pdf(str(tmp_path / "b.pdf")), "Khoa học 5")


def test_flow_edu_on_botkeep(store, tmp_path, monkeypatch):
    import pipeline
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_x")
    monkeypatch.setattr(config, "KAGGLE_USERNAME", "u")
    monkeypatch.setattr(config, "PUBLIC_URL", "")
    monkeypatch.setattr(kaggle_worker, "kids_ready", lambda: "")
    calls = []
    monkeypatch.setattr(kaggle_worker, "produce", _fake_produce(tmp_path, calls))
    monkeypatch.setattr(edu_job, "qa_video", _qa_small)
    meta = _with_book(tmp_path)

    async def fake_lesson(slug, no, log=None, ask=None, force=False):
        assert slug == meta["slug"] and no == 1
        return LESSON

    async def fake_ask(prompt, schema, label, images=None, timeout=0):
        return json.dumps(_good_script())
    monkeypatch.setattr(reader, "lesson", fake_lesson)
    monkeypatch.setattr(script_mod, "ask_gemini", fake_ask)
    (tmp_path / "bgm").mkdir()
    _wav(str(tmp_path / "bgm" / "nen.wav"), 2.0)                     # có nhạc nhưng không PUBLIC_URL -> dựng không nhạc
    job = edu_auto.make_now(meta["slug"], 1, 1)
    assert job.mode == "edu" and job.voice == "vieneu:Thục Đoan" and job.brief["lesson"] == 1 and "bài 1" in job.title_hint
    from jobs import job_budget
    assert job_budget(job) == kaggle_worker.KIDS_TIMEOUT + 10 * 60
    (tmp_path / "w").mkdir()
    out = asyncio.run(pipeline.process(job, str(tmp_path / "w")))
    assert os.path.exists(out) and os.path.exists(os.path.join(os.path.dirname(out), "cover.jpg"))
    spec = calls[0]
    assert spec["kind"] == "edu" and spec["slug"] == "rmvideo-edu" and spec["voice"]["name"] == "Thục Đoan" and spec["music"] is None
    assert spec["script"]["title"] == "Giấy cháy thành gì?" and spec["lesson"]["no"] == 1 and spec["brief"]["idea_title"] == "Giấm gặp baking soda"
    assert spec["kernel_sources"] == ["rmvideo-kids-models"] and "logo_b64" not in spec and spec["image"]["model"] == "schnell"
    assert spec["fetch_files"] == ["cover.jpg", "thumb.jpg", "script.json"] and spec["channel"]["name"] == "Học Vui Mỗi Ngày"
    assert "▶ Facebook:" in job.post and "SGK Khoa học 5" in job.post and job.hook == "Giấy cháy thành gì?" and job.out_dur == 68.0
    assert "GIẤY BIẾN ĐI ĐÂU" in job.script and job.srt.endswith("sách\n")
    assert "Kaggle (GPU)" in job.error and "ghi chú Kaggle" in job.error and "ý 2/2" in job.error
    st = edu_auto.load_state()
    assert st["videos"][-1]["job"] == job.id and st["videos"][-1]["idea"] == "Giấm gặp baking soda"
    assert edu_auto.used_ideas(st, meta["slug"], 1) == ["Giấm gặp baking soda"] and f"#{job.id}" in edu_auto.status_text()
    with pytest.raises(RuntimeError, match="bài 7"):
        edu_auto.make_now(meta["slug"], 7)


def test_flow_edu_needs_kaggle_and_rejects_bad_script(store, tmp_path, monkeypatch):
    import pipeline
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "")
    job = job_factory.edu(brief={"book": "x", "lesson": 1}, source="web")
    with pytest.raises(RuntimeError, match="Kaggle"):
        asyncio.run(pipeline.process(job, str(tmp_path)))
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_x")
    monkeypatch.setattr(config, "KAGGLE_USERNAME", "u")
    monkeypatch.setattr(config, "EDU_IMAGE_MODEL", "off")

    async def fake_lesson(slug, no, log=None, ask=None, force=False):
        return LESSON

    async def bad_ask(prompt, schema, label, images=None, timeout=0):
        s = _good_script()
        s["scenes"] = s["scenes"][:2]
        return json.dumps(s)
    monkeypatch.setattr(reader, "lesson", fake_lesson)
    monkeypatch.setattr(script_mod, "ask_gemini", bad_ask)
    job = job_factory.edu(brief={"book": "x", "lesson": 1}, source="web")
    (tmp_path / "w2").mkdir()
    with pytest.raises(RuntimeError, match="Kịch bản chưa đạt"):
        asyncio.run(pipeline.process(job, str(tmp_path / "w2")))
    assert "không qua bộ kiểm" in job.error


def test_edu_spec_and_kernel_without_secrets(monkeypatch):
    monkeypatch.setattr(config, "KAGGLE_API_TOKEN", "KGAT_bi_mat")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "AIza-bi-mat")
    job = job_factory.edu(brief={"book": "khoa-hoc-5", "lesson": 1, "seed": 5}, source="web")
    spec = kaggle_worker.edu_spec(job, job.brief, LESSON, ground.normalize(_good_script()), [], {"url": "https://x.example/a.mp3", "kind": "audio"})
    text = kaggle_worker.kernel_text(spec)
    compile(text, "kernel.py", "exec")
    assert "bi-mat" not in text and "bi_mat" not in text and "playwright install" in text and "diffusers" in text
    assert kaggle_worker.needs_gpu(spec) and kaggle_worker.is_edu(spec) and not kaggle_worker.is_kids(spec)
    assert kaggle_worker.pip_for(spec) == kaggle_worker.PIP_EDU + kaggle_worker.PIP_QA
    assert spec["seed"] == 5 and spec["music"]["url"].endswith("a.mp3") and spec["voice"]["id"] == "vieneu:Thục Đoan"
    assert not any(k.startswith("EDU_") for k in spec["settings"]) and "KIDS_VOICE" not in spec["settings"]
    import base64
    import io
    import zipfile
    b64 = text.split('b64decode("', 1)[1].split('"', 1)[0]
    names = set(zipfile.ZipFile(io.BytesIO(base64.b64decode(b64))).namelist())
    assert {"rmvideo/edu/scene.html", "rmvideo/edu/job.py", "rmvideo/edu/frames.py", "rmvideo/edu/render.py"} <= names
    assert "edu_auto.py" not in names and "rmvideo/app/flow/edu.py" not in names      # phần Botkeep không gửi
    monkeypatch.setattr(config, "EDU_IMAGE_MODEL", "off")
    spec = kaggle_worker.edu_spec(job, job.brief, LESSON, ground.normalize(_good_script()))
    assert spec["image"]["model"] == "off" and spec["kernel_sources"] == []


def test_web_routes(store, monkeypatch, tmp_path):
    from test_security import _client
    import state

    async def go():
        async with _client(monkeypatch, tmp_path, "pw-123") as c:
            assert (await c.get("/api/edu")).status == 401
            assert (await c.post("/api/login", json={"password": "pw-123"})).status == 200
            d = await (await c.get("/api/edu")).json()
            assert "Video học" in d["text"] and d["books"] == [] and d["videos"] == []
            data = open(_book_pdf(str(tmp_path / "up.pdf")), "rb").read()
            from aiohttp import FormData
            fd = FormData()
            fd.add_field("title", "Khoa học 5")
            fd.add_field("file", data, filename="khoa-hoc-5.pdf", content_type="application/pdf")
            d = await (await c.post("/api/edu/book", data=fd)).json()
            assert d["text"].startswith("✅") and d["slug"] == "khoa-hoc-5" and len(d["books"][0]["lessons"]) == 3
            fd = FormData()
            fd.add_field("file", b"not a pdf", filename="x.pdf", content_type="application/pdf")
            assert (await c.post("/api/edu/book", data=fd)).status == 400
            d = await (await c.post("/api/edu/scan", json={"book": "khong-co"})).json()
            assert d["text"].startswith("❌") and "không có sách" in d["text"]
            d = await (await c.post("/api/edu/now", json={"book": "khoa-hoc-5", "lesson": 2, "idea": ""})).json()
            assert d["text"].startswith("✅ Đã xếp job") and state.queue.pending >= 1, d["text"]
            d = await (await c.post("/api/edu/remove", json={"book": "khoa-hoc-5"})).json()
            assert d["text"].startswith("✅") and d["books"] == []
    asyncio.run(go())


def test_edu_style_is_voxel():
    assert "voxel" in prompts.STYLE_EN and "no text" in prompts.STYLE_EN


# ---------------- 1.14.1: sách lớn (nginx 413) -> tải theo khúc / link Google Drive ----------------

def test_drive_file_id():
    from rmvideo.edu import drive
    fid = "1FN2r1rlnOVU_11CflD_VuBmn9ne4yeqK"
    for url in (f"https://drive.google.com/file/d/{fid}/view?usp=drivesdk", f"drive.google.com/file/d/{fid}",
                f"https://drive.google.com/open?id={fid}", f"https://drive.google.com/uc?export=download&id={fid}",
                f"https://docs.google.com/file/d/{fid}/edit", f"https://drive.usercontent.google.com/download?id={fid}"):
        assert drive.file_id(url) == fid, url
    for bad in ("", "https://example.com/file/d/" + fid, "https://drive.google.com.evil.io/file/d/" + fid,
                "ftp://drive.google.com/file/d/" + fid, "https://drive.google.com/drive/folders", "javascript:alert(1)"):
        with pytest.raises(drive.DriveError):
            drive.file_id(bad)


def test_drive_download(tmp_path, monkeypatch):
    """Tải theo khúc: PDF thì lưu + lấy tên file; trang HTML (chưa chia sẻ) / file không phải PDF / quá trần thì báo lỗi dễ
    hiểu và không để file dở."""
    from aiohttp import web
    from aiohttp.test_utils import TestServer

    from rmvideo.edu import drive
    body = {"ok": b"%PDF-1.7\n" + b"x" * 300_000, "html": b"<!DOCTYPE html><html>Sign in</html>", "zip": b"PK\x03\x04zz"}

    async def h(request):
        kind = request.query["id"].split("_")[0]
        if kind == "gone":
            return web.Response(status=404)
        return web.Response(body=body[kind], headers={
            "Content-Disposition": "attachment; filename*=UTF-8''SGK%20Khoa%20h%E1%BB%8Dc%205.pdf"})

    async def go():
        app = web.Application()
        app.router.add_get("/download", h)
        async with TestServer(app) as srv:
            monkeypatch.setattr(drive, "DOWNLOAD", str(srv.make_url("/download")) + "?id={id}")
            monkeypatch.setattr(drive, "FINAL_HOSTS", ("127.0.0.1", "localhost"))
            seen: list = []
            dst = str(tmp_path / "a.pdf")
            name = await drive.download("ok_" + "a" * 20, dst, 1 << 20, lambda g, t: seen.append(g))
            assert name == "SGK Khoa học 5.pdf" and os.path.getsize(dst) == len(body["ok"]) and seen[-1] == len(body["ok"])
            for fid, limit, err in (("html_" + "b" * 20, 1 << 20, "chia sẻ"), ("zip_" + "c" * 20, 1 << 20, "không phải PDF"),
                                    ("ok_" + "d" * 20, 1000, "quá trần"), ("gone_" + "e" * 20, 1 << 20, "Không thấy")):
                bad = str(tmp_path / "b.pdf")
                with pytest.raises(drive.DriveError, match=err):
                    await drive.download(fid, bad, limit)
                assert not os.path.exists(bad)
            monkeypatch.setattr(drive, "FINAL_HOSTS", ("google.com",))
            with pytest.raises(drive.DriveError, match="nơi lạ"):
                await drive.download("ok_" + "f" * 20, str(tmp_path / "c.pdf"), 1 << 20)
    asyncio.run(go())


def test_import_drive_adds_book(store, monkeypatch, tmp_path):
    from rmvideo.edu import drive
    src = _book_pdf(str(tmp_path / "src.pdf"))

    async def fake(fid, dst, limit, progress=None, session=None):
        open(dst, "wb").write(open(src, "rb").read())
        progress and progress(10, 10)
        return "Khoa hoc 5.pdf"
    monkeypatch.setattr(drive, "download", fake)
    edu_auto.IMPORTS.clear()
    meta = asyncio.run(edu_auto.import_drive("https://drive.google.com/file/d/" + "x" * 25 + "/view"))
    assert meta["title"] == "Khoa hoc 5" and len(meta["lessons"]) == 3 and not edu_auto.importing()
    assert "✅ Đã thêm «Khoa hoc 5»" in edu_auto.status_text()
    assert [n for n in os.listdir(pdf.BOOKS_DIR) if n.startswith(".")] == []      # không sót file tạm

    async def boom(*a, **k):
        raise drive.DriveError("File Drive chưa chia sẻ công khai")
    monkeypatch.setattr(drive, "download", boom)
    with pytest.raises(drive.DriveError):
        asyncio.run(edu_auto.import_drive("https://drive.google.com/file/d/" + "y" * 25, "Sách B"))
    assert "❌ Tải «Sách B» lỗi: File Drive chưa chia sẻ" in edu_auto.status_text()
    assert [n for n in os.listdir(pdf.BOOKS_DIR) if n.startswith(".")] == []
    edu_auto.IMPORTS.clear()


def test_web_chunked_upload_and_drive_link(store, monkeypatch, tmp_path):
    """Sách lớn gửi theo khúc nhỏ (mỗi request lọt trần body của nginx): nối đúng chỗ, lệch thì 409 + «have», khúc cuối
    thì thêm sách; link Drive: link sai báo ngay, link đúng chạy nền."""
    from test_security import _client

    from rmvideo.interfaces.web import routes_edu
    data = open(_book_pdf(str(tmp_path / "up.pdf")), "rb").read()
    uid = "ab" * 12

    async def go():
        async with _client(monkeypatch, tmp_path, "pw-123") as c:
            assert (await c.post("/api/login", json={"password": "pw-123"})).status == 200

            def url(off, **kw):
                q = {"id": uid, "offset": off, "total": len(data), "name": "SGK Khoa học 5-mau.pdf", "title": ""} | kw
                return "/api/edu/book/chunk?" + "&".join(f"{k}={v}" for k, v in q.items())
            assert (await c.post(url(0, id="../x"), data=b"%PDF")).status == 400
            assert (await c.post(url(0, name="a.exe"), data=data[:10])).status == 400
            assert (await c.post(url(0, total=routes_edu.PDF_MAX + 1), data=data[:10])).status == 400
            assert (await c.post(url(0), data=b"MZ not pdf")).status == 400
            step = 1000
            off = 0
            while off < len(data):
                r = await c.post(url(off), data=data[off:off + step])
                d = await r.json()
                assert r.status == 200, d
                if off == step:                                      # gửi lại khúc cũ (rớt mạng) -> 409 + chỗ máy chủ đã có
                    r2 = await c.post(url(1), data=b"x")
                    assert r2.status == 409 and (await r2.json())["have"] == 2 * step
                off = d["have"]
            assert d["done"] and d["slug"] == "sgk-khoa-hoc-5-mau" and d["text"].startswith("✅"), d
            assert len(d["books"][0]["lessons"]) == 3
            assert [n for n in os.listdir(pdf.BOOKS_DIR) if n.startswith(".")] == []

            d = await (await c.post("/api/edu/link", json={"url": "https://example.com/a.pdf"})).json()
            assert d["text"].startswith("❌") and "Google Drive" in d["text"]
            started: list = []

            async def fake_import(u, title=""):
                started.append((u, title))
            monkeypatch.setattr(edu_auto, "import_drive", fake_import)
            d = await (await c.post("/api/edu/link", json={"url": "https://drive.google.com/file/d/" + "z" * 25 + "/view",
                                                         "title": "Khoa học 5"})).json()
            assert d["text"].startswith("⏳") and "importing" in d
            await asyncio.sleep(0.05)
            assert started == [("https://drive.google.com/file/d/" + "z" * 25 + "/view", "Khoa học 5")]
    asyncio.run(go())
    html = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "index.html"),
                encoding="utf-8").read()
    assert "/api/edu/book/chunk?" in html and "edu_link_add" in html and "r.status==413" in html
    assert routes_edu.PDF_MAX == edu_auto.PDF_MAX
