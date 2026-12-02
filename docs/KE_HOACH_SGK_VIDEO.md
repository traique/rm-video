# Kế hoạch: video giáo dục từ sách giáo khoa («học», `Mode.EDU`) — ĐÃ CODE bản MVP (1.14.0)

**Trạng thái 02/12/2026:** E1 + E2 đã code (xem CHANGELOG 1.14.0 và mục «📚 Video học từ SGK» trong README): `rmvideo/edu/`
(pdf, reader, prompts, script, ground, scene.html, frames, render, job), `Mode.EDU`, luồng Botkeep, `edu_spec`, cài đặt nhóm
📚, web tải sách + «Làm 1 video ngay», lệnh console, 14 test. Quyết định của bạn: Khoa học 5 – Kết nối tri thức, khổ 9:16,
Gemini 3.5 flash lite, FLUX + đồ hoạ, giọng VieNeu như kênh bé, làm mẫu rồi mới tự động, kênh riêng. Còn lại: E3 (duyệt /
sửa lời trên web), E4 (`edu_auto` lịch đăng + token kênh riêng) — làm sau khi bạn soát vài video mẫu.

**Ý tưởng (02/12/2026):** từ PDF sách giáo khoa (Lịch sử, Địa lý, Khoa học…) làm video sinh động, bám sát sách. Lưu đồ bạn
đưa: PDF → PyMuPDF → bge-m3 → ChromaDB → Qwen / Gemini → VieNeu-TTS → HTML + SVG + Canvas → Puppeteer → FFmpeg → MP4.

**Kết luận ngắn:** làm được, và nhanh hơn kênh bé vì nền đã có ~60%: gửi việc Kaggle, giọng VieNeu, phụ đề rải theo tiếng,
chuẩn loudness, hàng đợi / duyệt / giao / đăng, hai đường AI (Gemini trên Botkeep, Qwen trên Kaggle), bộ kiểm bằng mã.
Lưu đồ đúng hướng ở hai đầu (PyMuPDF vào, VieNeu → FFmpeg ra). **Bốn chỗ nên đổi** để chạy được trên máy hiện có và đúng
mục tiêu «bám sát sách»:

1. **bge-m3 + ChromaDB không chạy trên Botkeep** (1,5 vCPU, ổ 2 GB: model 2,2 GB + torch) và MVP **không cần** tìm kiếm
   vector: một bài SGK chỉ 4-8 trang, đưa trọn cho model là đủ. Vector dùng ở giai đoạn 2 cho việc khác: **kiểm từng câu
   lời có trong sách không** (chốt chặn «bám sách»), bằng Gemini Embedding từ Botkeep hoặc bge-m3 trên Kaggle sinh một lần
   mỗi cuốn, lưu `.npy`; so khớp bằng numpy, không cần ChromaDB.
2. **PyMuPDF thôi chưa đủ**: SGK PDF trôi nổi phần nhiều là ảnh scan (không có lớp chữ), và dù có chữ thì bản đồ, hình,
   bảng, chú thích hình là ảnh. Repo chỉ có model DÒ chữ (`ocr_text.py`, PP-OCR det), không có model NHẬN DẠNG chữ. Đề
   xuất: PyMuPDF làm việc nó giỏi (mục lục → cắt bài, lớp chữ nếu có, render trang thành JPEG), rồi **Gemini đọc ảnh
   trang** (hạ tầng gửi ảnh JPEG + schema JSON đã có ở `prompt_engine`) trả về «bộ sự kiện bài học» có số trang.
3. **Puppeteer chạy trên Kaggle, không trên Botkeep**, và **chụp từng khung theo thời gian xác định** (`seek(t)`), không
   quay màn hình: Botkeep không có Chromium (thêm ~150 MB, 1,5 vCPU quá chậm); Kaggle 4 lõi + Playwright-Python chụp
   1080×1920 ước 40-80 ms/khung. Quay màn hình thời gian thực thì giật và lệch giọng; chụp theo `t` thì khung nào cũng đúng
   thời điểm, lời – hình – phụ đề khớp tuyệt đối, dựng lại cho ra y hệt.
4. **Model không vẽ tự do, model ĐIỀN DỮ LIỆU vào kho mẫu cảnh** (dòng thời gian, bản đồ tô vùng, sơ đồ các bước, bảng
   so sánh, thẻ định nghĩa, câu hỏi ôn). Đó là cách video «sinh động mà vẫn đúng sách»: hình do mã vẽ từ số liệu sách, không
   phải ảnh AI bịa và không chụp hình trong sách (bản quyền, mục 8).

Dưới đây: tận dụng gì, phân tích từng bước lưu đồ, kiến trúc, dữ liệu, mẫu cảnh, «bám sách» bằng mã, bản quyền, mã mới,
ước lượng, rủi ro, E0 thử trước, lộ trình, việc cần bạn quyết.

## 1. Tận dụng được gì từ RM-VIDEO

| Bước trong ý tưởng | Mã đã có | Dùng lại hay viết mới |
| --- | --- | --- |
| Chạy trên Kaggle (gửi, chờ, tải về, giữ chỗ, hết giờ GPU, huỷ) | `kaggle_api.py`, `kaggle_worker.produce / collect_parked / with_expiry`, `kaggle_job.main` | Dùng lại nguyên; thêm `kind="edu"`, slug `rmvideo-edu` |
| Bộ mã gửi Kaggle tự tính theo import | `rmvideo/services/kaggle_bundle.py` | Dùng lại; thêm mẫu HTML vào `ASSETS` |
| Giọng VieNeu trên GPU, giọng riêng từng nhân vật, giọng tiếng Anh | `kaggle_job.make_synth`, `rmvideo/kids/dialogue.py` | Dùng lại; chọn giọng «giảng bài» |
| Chuẩn hoá số cho giọng («100g», «60%», «5-7 phút») | `vi_text.normalize` | Dùng lại + thêm năm, thế kỉ, số La Mã, km², °C, phân số, tên nước ngoài |
| Đọc lại bằng ASR, câu đọc sai thì đọc lại | `rmvideo/media/voice_qa.py` (faster-whisper trên Kaggle) | Dùng lại |
| Đo độ dài giọng, phụ đề rải theo khoảng có tiếng, .ass / .srt, tô màu từ khoá | `voiceplan`, `align.spread_voiced`, `subs.write_ass(highlight)` | Dùng lại; tô màu thuật ngữ / năm thay vì từ tiếng Anh |
| Kế hoạch cảnh theo giọng, co đệm, đọc nhanh hơn khi dài | `rmvideo/kids/render.plan` | Dùng lại hàm `plan`; bỏ phần Ken Burns (khung do Chromium vẽ sẵn chuyển động) |
| Ảnh PNG → video, nhạc nền sidechain, loudness -14 LUFS, NVENC | `filtergraph`, `voicebed`, `renderer.two_pass_loudness`, `encode_args` | Dùng lại |
| AI Gemini: gọi kèm ảnh JPEG, schema JSON, thử lại, đổi model | `prompt_engine.call_gemini`, `_gemini_parts` (dòng 246) | Dùng lại nguyên cho **đọc trang** và **viết kịch bản** |
| AI Qwen3.6-35B-A3B trên Kaggle, JSON theo grammar, viết lại theo lỗi | `rmvideo/kids/llm.py`, `writer.py` | Dùng lại làm dự phòng khi hết hạn mức Gemini (`KIDS_LLM_PROVIDER` auto/gemini/qwen là mẫu) |
| Duyệt kịch bản trên web trước khi tốn GPU | `REVIEW_SCRIPT`, `Status.REVIEW` | Dùng lại: tuần đầu luôn duyệt |
| QA video bằng mã, giao web / Telegram / Zoom, thông báo | `kids_job.qa_video`, `delivery`, `notifier` | Dùng lại |
| Đăng hẹn giờ Facebook / YouTube / TikTok kênh riêng, chặn đăng nhầm kênh | `kids_auto.py`, `youtube.same_channel` (1.13.1) | Theo mẫu `kids_auto` → `edu_auto.py`, kênh / token riêng |
| Cài đặt nhóm trên web, bí mật không gửi Kaggle, test không cần token | `rmvideo/app/settings.py`, `tests/test_kids.py` | Theo mẫu |
| Ảnh minh hoạ AI (FLUX.1-schnell, LoRA) | `rmvideo/kids/images.py` | Tuỳ chọn, tắt ở MVP (mục 2, bước 6) |

Phần phải viết mới: đọc PDF, đọc trang bằng AI → `lesson.json`, chọn ý video, viết kịch bản theo mẫu cảnh, kiểm bám sách,
kho mẫu cảnh HTML, chụp khung bằng Playwright, bộ dựng riêng, vòng lịch đăng riêng.

## 2. Phân tích từng bước lưu đồ

| # | Bước | Chạy ở đâu | Nhận xét | Đề xuất |
| --- | --- | --- | --- | --- |
| 1 | **SGK PDF** | Botkeep (tải lên web, như tải video) | Cả cuốn 50-200 MB; ổ Botkeep 2 GB (đã có cảnh báo < 400 MB) | Tải lên một lần, bóc mục lục + render trang bài đang dùng rồi **xoá PDF**, giữ `books/<hash>/toc.json` + `pages/<bài>/*.jpg` (≈ 150 KB/trang). Trần `BOOKS_MAX_MB` như `OUT_MAX_MB` |
| 2 | **PyMuPDF** | Botkeep | Gói `pymupdf` wheel ~20 MB, không phụ thuộc hệ thống, nhanh (1 lõi đủ). Đọc lớp chữ nếu có, mục lục (`get_toc`), render trang 1200 px | Dùng. Thêm vào `requirements.txt`. Mục lục thiếu (scan) thì dò trang «Bài n:» bằng OCR của Gemini ở bước 3 |
| 3 | *(mới)* **Đọc trang bằng AI → `lesson.json`** | Botkeep (Gemini) | SGK scan không có chữ; bản đồ / hình / bảng chỉ AI nhìn ảnh mới «đọc» được; Gemini nhận ảnh JPEG đã có sẵn trong repo | Mỗi bài 1 lượt (4-8 ảnh trang): mục, đoạn văn, số liệu, năm, tên riêng, **hình kèm chú thích và nội dung hình** (bản đồ tô vùng nào, biểu đồ số gì), câu hỏi cuối bài, bảng thuật ngữ; mọi mục kèm **số trang**. Cache theo hash PDF + số trang: một bài làm 2-4 video không đọc lại |
| 4 | **bge-m3** | — | 568M tham số, ~2,2 GB fp32 + torch: không nạp được trên Botkeep; trên Kaggle thì mỗi phiên nạp lại | **MVP bỏ.** Giai đoạn 2: Gemini Embedding (`gemini-embedding-001`, gọi từ Botkeep, không cài gì) hoặc bge-m3 trên Kaggle sinh vector **một lần mỗi cuốn** lưu `vec.npy` vào dataset. Dùng cho mục 6 (kiểm bám sách) và «ôn bài trước» |
| 5 | **ChromaDB** | — | Kéo theo nhiều gói (hàng trăm MB), có server riêng; một cuốn sách ≈ 300-800 đoạn | **Không cần.** `chunks.json` + `vec.npy`, tích vô hướng bằng numpy (đã có numpy) cho < 50k đoạn là tức thì |
| 6 | **Qwen hoặc Gemini** | Botkeep (Gemini) / Kaggle (Qwen) | Repo có cả hai. Gemini: nhìn ảnh, ngữ cảnh dài (cả bài + bài trước), không tốn GPU nạp 20 GB. Qwen3.6-35B-A3B đường hiện có chỉ chữ (GGUF llama.cpp) → cần lớp chữ / OCR; đã đo 57 token/giây nhưng nạp ~3 phút mỗi phiên | **Gemini là chính** (đọc trang + viết kịch bản), **Qwen dự phòng** khi hết hạn mức (mẫu `KIDS_LLM_PROVIDER=auto`). Lưu ý `KE_HOACH_KIDS_STORY.md` từng ghi «hạn mức Gemini miễn phí không gánh nổi hai kênh»: kênh SGK tốn ít lượt hơn (1 lượt đọc / bài, 1-3 lượt viết / video) nhưng vẫn phải xem hạn mức thật ở E0 |
| 7 | **VieNeu-TTS** | Kaggle | Có sẵn; không trả mốc từ → phụ đề rải theo tiếng (đã có) | Giọng giảng bài: thử Minh Triết / Thục Đoan / Mỹ Duyên ở E0. Mở rộng `vi_text.normalize` cho năm («năm 1288» → «năm một ngàn hai trăm tám mươi tám»), «thế kỉ XV» → «thế kỉ mười lăm», «km²», «°C», «1/4», «≈». Tên nước ngoài (Columbus, Magellan): đọc theo cách Việt hoá trong sách hoặc giọng tiếng Anh (`KIDS_EN_VOICE` đã có) |
| 8 | **HTML + SVG + Canvas** | Kaggle (Chromium vẽ) | Điểm mới hoàn toàn; là thứ làm video sinh động ĐÚNG sách | Kho **mẫu cảnh** (mục 5): mỗi mẫu một file HTML tự chứa (CSS + JS, font Be Vietnam Pro từ `assets/`), có `setup(data)` và `seek(t)`. Model chỉ sinh JSON dữ liệu theo schema của mẫu. Không tải thư viện từ mạng lúc dựng |
| 9 | **Puppeteer** | Kaggle | Botkeep không có Chromium, không đủ CPU. Kaggle: `pip install playwright && playwright install chromium` (~170 MB, 1-2 phút; cache được trong dataset) | **Playwright-Python** thay Puppeteer (cùng Chromium, không thêm Node; repo là Python; test ở máy dev có sẵn Playwright). Chụp **từng khung** theo `seek(t)` ở 30 fps, ghi PNG hoặc đẩy thẳng vào FFmpeg qua `image2pipe`. Video 75 giây = 2250 khung ≈ 2-3 phút trên 4 lõi (ước; 2 trang song song). Đo thật ở E0 |
| 10 | **FFmpeg** | Kaggle (NVENC) | Có sẵn | Khung + giọng + phụ đề .ass + nhạc nền nhỏ + tiếng «tách» khi hiện số liệu, loudnorm; một lệnh như `kids/render` |
| 11 | **Video MP4** | Botkeep | QA mã, giao, đăng | `qa_video` (dài, khung, có tiếng) + `result.json` kèm **bảng truy nguồn** (câu lời → trang) để bạn soát |

## 3. Kiến trúc và luồng

```
Botkeep (điều khiển, không GPU)                                   Kaggle (một phiên GPU, không chứa key)
┌───────────────────────────────────────────────────┐             ┌──────────────────────────────────────────────┐
│ Web: tải PDF sách lên (một lần) → books/<hash>/    │             │ rmvideo/edu/job.py (kind="edu")               │
│  PyMuPDF: mục lục → danh sách bài, render trang    │             │ 1. VieNeu đọc từng cảnh (+ voice_qa đọc lại) │
│ Chọn bài (web / Telegram / tự động theo lịch)      │             │ 2. plan: độ dài cảnh theo giọng (kids.render) │
│  Gemini đọc 4-8 ảnh trang → lesson.json (cache)    │  spec JSON  │ 3. Chromium (Playwright): mỗi cảnh nạp mẫu   │
│  Gemini: chọn 1-4 «ý video» của bài → viết kịch   │ ──────────► │    HTML + data, seek(t) từng khung 30 fps    │
│  bản: cảnh = mẫu + dữ liệu + lời + nguồn (trang)   │             │ 4. FFmpeg: khung + giọng + .ass + nhạc nền   │
│  Kiểm bám sách bằng mã (mục 6) → viết lại ≤ 2 lần │             │    + loudnorm + NVENC                        │
│  (REVIEW_SCRIPT: dừng cho bạn duyệt / sửa lời)     │ ◄────────── │ → output.mp4, result.json, frames/key_*.jpg  │
│ Job(mode="edu") → flow/edu.process_edu             │  kết quả    │   (khung chính từng cảnh = ảnh bìa / soát)   │
│  nhận về → qa_video → bảng truy nguồn → giao/đăng  │             └──────────────────────────────────────────────┘
└───────────────────────────────────────────────────┘
```

- **Một phiên Kaggle làm trọn phần dựng** (như kênh bé, mục 2.a của `KE_HOACH_KIDS_STORY.md`); toàn bộ phần «hiểu sách
  + viết» ở Botkeep vì Gemini rẻ và cache được. Phiên Kaggle này **không cần model lớn**: không FLUX, không Qwen (trừ dự
  phòng) → ước 6-9 phút GPU / video, so với 19,5 phút của truyện bé.
- Không có đường lùi về Botkeep cho phần dựng (Chromium + VieNeu), như kênh bé: Kaggle lỗi thì job lỗi, lịch tự động bỏ
  khung giờ đó và báo admin.
- **Khổ video:** MVP **9:16, 60-90 giây, «một ý mỗi video»** (một trận đánh, một dạng địa hình, một thí nghiệm): đi qua
  trọn cơ chế Shorts / Reels đã có (QA 35-88 giây, kết lặp, đăng ba nền tảng). Giai đoạn 2: **16:9, 4-6 phút «cả bài»**
  cho YouTube dài (ghép các ý + mở / kết), dùng cách ghép của video tổng hợp tuần (`kids_weekly`).

## 4. Dữ liệu

### 4.1 `lesson.json` (Gemini đọc trang trả về, schema Pydantic, cache)

```json
{"book": "Lịch sử và Địa lí 7 (Kết nối tri thức)", "subject": "lịch sử", "grade": 7, "lesson": 14,
 "title": "Ba lần kháng chiến chống quân xâm lược Mông – Nguyên", "pages": [78, 83],
 "sections": [{"heading": "1. Cuộc kháng chiến lần thứ nhất (1258)", "page": 78,
               "paragraphs": [{"id": "p78.2", "text": "…", "page": 78}],
               "facts": [{"id": "f1", "text": "Tháng 1-1258, quân Mông Cổ tiến vào Thăng Long", "page": 78,
                          "kind": "event", "year": 1258, "names": ["Thăng Long"]}]}],
 "figures": [{"id": "h14.2", "page": 79, "caption": "Lược đồ kháng chiến lần thứ nhất",
              "kind": "map", "content": "mũi tên từ Vân Nam theo sông Thao tới Thăng Long; quân Trần rút về Thiên Mạc…",
              "places": ["Vân Nam", "Thăng Long", "Thiên Mạc", "Đông Bộ Đầu"]}],
 "terms": [{"term": "vườn không nhà trống", "meaning": "…", "page": 79}],
 "questions": [{"text": "Vì sao quân dân nhà Trần đánh thắng…", "page": 83}],
 "numbers": ["1258", "1285", "1287", "1288", "3 lần", "50 vạn"], "names": ["Trần Thủ Độ", "Trần Quốc Tuấn", "Thoát Hoan"]}
```

`numbers` và `names` là **tập đóng** để bộ kiểm (mục 6) đối chiếu. Hình: model tả NỘI DUNG hình bằng chữ và liệt kê địa
danh; mẫu cảnh bản đồ vẽ lại từ danh sách đó trên nền bản đồ mở (mục 8), không chụp hình sách.

### 4.2 Kịch bản một video (Gemini viết, schema cố định)

```json
{"idea": "Trận Bạch Đằng 1288: vì sao thắng?", "hook": "Cọc gỗ dưới sông — mưu kế nào đã nhấn chìm 400 chiến thuyền?",
 "scenes": [
  {"template": "timeline", "narration": "Ba lần quân Mông – Nguyên sang, ba lần thất bại: năm 1258, 1285 và 1287 – 1288.",
   "data": {"events": [{"year": 1258, "label": "Lần 1"}, {"year": 1285, "label": "Lần 2"}, {"year": 1288, "label": "Lần 3"}]},
   "src": ["p78.2", "f1"]},
  {"template": "map_route", "narration": "…", "data": {"region": "bac-bo", "routes": [...], "marks": [...]}, "src": ["h14.5"]},
  {"template": "steps", "narration": "…", "data": {"title": "Kế hoạch của Trần Quốc Tuấn", "steps": ["…", "…", "…"]}, "src": ["p82.1"]},
  {"template": "quiz", "narration": "…", "data": {"q": "…", "options": ["…"], "answer": 1}, "src": ["q1"]}],
 "post": {"title": "…", "desc": "Theo SGK Lịch sử và Địa lí 7, bài 14 (bộ Kết nối tri thức) …", "tags": [...]}}
```

Mỗi cảnh **bắt buộc có `src`** trỏ vào `lesson.json`; không có nguồn thì bộ kiểm loại. Lời 150-230 chữ cho 60-85 giây
(đã đo 3,1-3,4 chữ/giây với VieNeu).

## 5. Kho mẫu cảnh HTML (`rmvideo/edu/templates/`)

Mỗi mẫu là MỘT file HTML tự chứa, 1080×1920 (và biến thể 1920×1080 sau), giao ước:

```js
window.setup(data, opts)   // nhận JSON của cảnh, dựng DOM / SVG, trả tổng thời gian tối thiểu
window.seek(t)             // đặt mọi thứ ở trạng thái đúng giây t (0 ≤ t ≤ dur), KHÔNG dùng setTimeout / rAF
```

`seek(t)` bằng Web Animations API (`document.getAnimations()` → `pause()` + `currentTime = t*1000`) cho CSS animation,
và hàm nội suy cho Canvas / SVG (vẽ đường theo `stroke-dashoffset`, mũi tên chạy theo `getPointAtLength`, số đếm lên).
Không thư viện ngoài (GSAP cũng được, 70 KB, nhưng phải đóng kèm bundle, không tải từ CDN khi dựng).

| Mẫu | Môn hợp | Dữ liệu | Chuyển động |
| --- | --- | --- | --- |
| `title` | chung | tên bài, lớp, bộ sách | chữ to trượt vào (câu móc, khung 0 như kids 1.7.0) |
| `timeline` | Lịch sử | mốc năm + nhãn | trục chạy, mốc nảy lên đúng lúc lời đọc tới năm đó |
| `map_route` | Lịch sử, Địa lý | vùng nền (Việt Nam / Bắc Bộ / Đông Nam Á / thế giới), đường đi, điểm, vùng tô | mũi tên vẽ dần, vùng tô loang, điểm nhấp nháy |
| `map_region` | Địa lý | vùng tô màu theo thuộc tính (khí hậu, địa hình, dân cư) | tô dần theo chú giải |
| `chart` | Địa lý, Khoa học | bảng số (cột / đường / tròn) từ `figures.kind=chart` | cột mọc, số đếm lên |
| `steps` / `process` | Khoa học, Lịch sử | 3-6 bước có mũi tên | bước sáng lên lần lượt (vòng tuần hoàn nước, nguyên nhân → kết quả) |
| `diagram` | Khoa học | sơ đồ bộ phận có nhãn (tế bào, hệ mặt trời, mạch điện) | nhãn chỉ vào đúng chỗ khi đọc |
| `compare` | chung | bảng 2-3 cột | hàng hiện dần |
| `term_card` | chung | thuật ngữ + nghĩa (từ `terms`) | thẻ lật, như thẻ «sorry = xin lỗi» của kids |
| `quote` | Lịch sử | câu trích ngắn trong sách + nguồn trang | chữ gõ dần |
| `quiz` | chung | câu hỏi cuối bài + đáp án | đếm ngược 3 giây, đáp án sáng |
| `figure` | chung | ảnh minh hoạ (AI vẽ, tuỳ chọn) + chú thích | Ken Burns như kids |

Bắt đầu với **6 mẫu** (title, timeline, map_route, steps, term_card, quiz) đủ cho Lịch sử; thêm map_region, chart,
diagram cho Địa lý / Khoa học ở E2. Bản đồ nền: Natural Earth (public domain) rút gọn thành vài file SVG vùng (Việt Nam
tỉnh / vùng, Đông Nam Á, thế giới) đóng kèm; lược đồ lịch sử chỉ cần hình dáng vùng + sông lớn.

Khung chính mỗi cảnh (`key_<n>.jpg`) gửi về Botkeep để bạn soát nhanh và làm ảnh bìa.

## 6. «Bám sát SGK» — chốt chặn bằng mã, không tin model

| # | Chốt | Cách làm | Khi nào |
| --- | --- | --- | --- |
| 1 | Mọi cảnh có nguồn | `src` phải trỏ vào id có trong `lesson.json` | MVP |
| 2 | Số liệu, năm | mọi số / năm trong lời ⊂ `lesson.numbers` (regex sau `vi_text`), lệch → model viết lại kèm lý do (như `story.validate` → RETRIES) | MVP |
| 3 | Tên riêng, địa danh | tên viết hoa trong lời ⊂ `lesson.names` ∪ `figures.places` | MVP |
| 4 | Thuật ngữ đúng sách | bảng `terms` đưa vào lời nhắc «dùng đúng chữ này»; mã kiểm từ đồng nghĩa hay dùng sai (vd «Mông – Nguyên» không thành «Nguyên Mông») | MVP |
| 5 | Mỗi câu lời có đoạn sách tương đồng | embedding câu lời × đoạn sách (cosine ≥ ngưỡng, đo ở E1); câu dưới ngưỡng → model viết lại hoặc gắn nhãn «mở rộng» và bạn duyệt | Giai đoạn 2 |
| 6 | Không ngoài sách | lời nhắc: chỉ dùng nội dung trong `lesson.json`; cảnh «liên hệ thực tế» chỉ khi cài đặt cho phép | MVP |
| 7 | Bảng truy nguồn cho người soát | `result.json` + web: mỗi câu lời ↔ trang, bấm xem ảnh trang | MVP |
| 8 | Duyệt | `REVIEW_SCRIPT=1` tuần đầu: dừng ở kịch bản (chưa tốn GPU), sửa lời trên web rồi dựng | MVP |

## 7. Ước lượng (chưa đo, so với số đo thật của kênh bé)

| Bước | Ước | Ghi chú |
| --- | --- | --- |
| PyMuPDF cắt bài + render 6 trang | 2-5 giây Botkeep | |
| Gemini đọc 6 trang → lesson.json | 20-60 giây, 1 lượt | cache cho mọi video của bài |
| Gemini viết kịch bản + viết lại | 10-30 giây × 1-3 lượt | |
| Chờ máy Kaggle | 0-60 phút | ngoài tầm (đo 18/11) |
| Khởi động + pip + Playwright/Chromium | 2-3 phút | cache Chromium trong dataset → ~40 giây |
| VieNeu 6-8 cảnh | ~30 giây | đo 18/11: 33 giây cho 8 đoạn |
| Chụp 2250 khung 1080×1920 | 2-3 phút | **đo ở E0**; nếu chậm: 24 fps, hoặc chỉ chụp khung đổi (so hash) và `-r` lặp |
| FFmpeg dựng + loudnorm | ~1,5 phút | đo 18/11: 94 giây / 89 giây video |
| **Một video** | **~6-9 phút GPU** + chờ máy | kênh bé 19,5 phút |
| 2 video/ngày | ~2-3 giờ GPU/tuần | bé ~4,5, bếp ~3-5 → tổng ~10-13 / 30 giờ |

## 8. Bản quyền và nội dung (không phải tư vấn pháp lý, cần bạn cân nhắc)

- SGK là tác phẩm có bản quyền của nhà xuất bản (Giáo dục Việt Nam và các bộ xã hội hoá). Video **diễn giải lại bằng lời
  mới + hình do mã vẽ** an toàn hơn hẳn so với đọc nguyên văn dài hoặc chiếu ảnh / lược đồ / ảnh chụp trong sách. Vì vậy:
  không gửi ảnh trang lên Kaggle, không chèn ảnh sách vào video; trích nguyên văn chỉ ở mẫu `quote` (một câu, ghi trang).
- Ghi nguồn trong mô tả: «Nội dung bám theo SGK <môn> <lớp>, bài <n>, bộ <tên>». Sự kiện lịch sử, số liệu địa lý là dữ
  kiện (không bảo hộ); cách trình bày của sách mới là thứ không chép.
- Bản đồ: dùng dữ liệu mở (Natural Earth, public domain); với bản đồ Việt Nam phải có đủ Hoàng Sa, Trường Sa (luật và
  cộng đồng mạng đều soi) → file SVG nền tự làm một lần, kiểm tay.
- Nội dung lịch sử: bám đúng chữ trong sách, không để model «bình luận» thêm; cài đặt `EDU_EXTRA=0` mặc định.
- Nếu kênh bật kiếm tiền: cùng nguyên tắc «chỉ model cho phép thương mại» (VieNeu Apache-2.0, FLUX.1-schnell Apache-2.0,
  Gemini theo điều khoản API).

## 9. Mã mới và chỗ sửa (theo quy ước repo)

| Tệp | Việc | Ước |
| --- | --- | --- |
| `rmvideo/edu/pdf.py` | PyMuPDF: hash, mục lục, cắt bài (tiêu đề «Bài n»), render trang JPEG, lớp chữ nếu có | 150 dòng |
| `rmvideo/edu/reader.py` | Gemini đọc ảnh trang → `lesson.json` (schema Pydantic), cache `cache/edu/<hash>/<bài>.json` | 200 |
| `rmvideo/edu/ideas.py` | từ `lesson.json` chọn 1-4 ý video (mã + 1 lượt Gemini), chống trùng theo `edu_state.json` | 120 |
| `rmvideo/edu/script.py` | lời nhắc viết kịch bản theo mẫu cảnh; `GeminiBackend` như `kids/writer.py`; Qwen dự phòng qua `kids/llm.py` | 250 |
| `rmvideo/edu/ground.py` | bộ kiểm bám sách (mục 6, chốt 1-4, 6), sinh lý do cho lượt viết lại | 180 |
| `rmvideo/edu/templates/*.html` + `maps/*.svg` | 6 mẫu đầu + bản đồ nền | 6 × 150 dòng |
| `rmvideo/edu/frames.py` | (Kaggle) Playwright: nạp mẫu, `setup`, `seek(t)` từng khung, PNG / pipe; 2 trang song song | 150 |
| `rmvideo/edu/render.py` | (Kaggle) plan theo giọng (gọi `kids.render.plan`), FFmpeg khung + giọng + .ass + nhạc | 250 |
| `rmvideo/edu/job.py` | (Kaggle) `kind="edu"`; `qa_video` dùng chung | 120 |
| `rmvideo/domain/job.py` | `Mode.EDU = "edu"` | 5 |
| `rmvideo/app/flow/edu.py` | như `flow/kids.py`: đọc → viết → kiểm → (duyệt) → Kaggle → QA → giao | 200 |
| `kaggle_worker.py` | `SLUG_EDU`, `PIP_EDU` (vieneu + playwright), `edu_spec`, `is_edu`, dataset cache Chromium | 80 |
| `kaggle_job.py` | nhánh `kind == "edu"` | 10 |
| `rmvideo/services/kaggle_bundle.py` | `ASSETS` thêm `rmvideo/edu/templates/`, `maps/` | 5 |
| `rmvideo/app/settings.py` | nhóm `edu`: `EDU_VOICE`, `EDU_LLM_PROVIDER`, `EDU_FORMAT` (9:16 / 16:9), `EDU_EXTRA`, `EDU_AUTO`, `EDU_TIMES`, `EDU_FB_PAGE_*`, `EDU_YT_REFRESH_TOKEN`, `BOOKS_MAX_MB` | 60 |
| `rmvideo/interfaces/web/routes_edu.py` + `static/index.html` | tải sách, danh sách bài, «Làm 1 video từ bài này», bảng truy nguồn, duyệt | 250 |
| `rmvideo/interfaces/telegram/handlers.py`, `rmvideo/app/commands.py` | `/hoc <bài>`, `edu_now`, `edu_status` | 60 |
| `edu_auto.py` | vòng lịch đăng riêng theo mẫu `kids_auto` (giai đoạn 3) | 200 |
| `vi_text.py` | năm, thế kỉ, số La Mã, km², °C, phân số, ≈ | 60 |
| `requirements.txt` | `pymupdf>=1.26,<2` (Botkeep). Playwright chỉ cài trên Kaggle | 1 |
| `tests/test_edu.py` | PDF giả (PyMuPDF tạo được PDF), Gemini giả, Kaggle giả, 1 mẫu HTML chụp thật bằng Playwright nếu có | 400 |

## 10. Rủi ro

| Rủi ro | Mức | Cách giảm |
| --- | --- | --- |
| Gemini đọc trang scan sai số / sai tên (OCR kém ở chữ nhỏ, bảng) | Trung bình | render 1600 px cho trang có bảng; đọc 2 lượt so khớp số; bảng truy nguồn để bạn soát; lớp chữ PyMuPDF (nếu có) làm mốc đối chiếu |
| Hết hạn mức Gemini (ba kênh dùng chung key) | Trung bình | ít lượt / video; cache `lesson.json`; `EDU_LLM_PROVIDER=auto` lùi về Qwen trên Kaggle (cần lớp chữ / OCR rec thêm ở giai đoạn 2) |
| Chụp khung Chromium chậm trên CPU Kaggle | Trung bình | đo ở E0; 24 fps; chỉ chụp khi khung đổi; giảm bóng / blur trong CSS; 2 trang song song; đường cùng: SVG tĩnh + zoompan như kids |
| Chromium không cài được / Kaggle đổi môi trường | Thấp | `playwright install chromium` vào dataset một lần (như `rmvideo-kids-models`); ghim phiên bản |
| Model điền dữ liệu bản đồ sai vị trí (toạ độ địa danh) | Cao | model KHÔNG cho toạ độ; mẫu có **bảng địa danh → toạ độ** đóng kèm (tỉnh / thành, sông, vùng; vài trăm mục); địa danh không có trong bảng → cảnh đổi sang `steps` / `term_card` và ghi chú |
| Video «khô» (chỉ chữ + sơ đồ) | Trung bình | câu móc + nhịp đổi hình 2-4 giây như bài «3 nhà tù của Shorts» (1.12.0); số liệu nảy; tiếng «tách»; tuỳ chọn 1-2 ảnh minh hoạ FLUX cho cảnh mở (thêm ~8 phút GPU nạp model) |
| Bản quyền SGK | Trung bình | mục 8 |
| Lịch sử nhạy cảm, model thêm bình luận | Trung bình | chốt 6, `EDU_EXTRA=0`, duyệt tuần đầu |
| Notebook > 1 MB khi thêm mẫu HTML + SVG bản đồ | Thấp | `kernel_text` đã kiểm; SVG bản đồ rút gọn (< 100 KB mỗi file) hoặc đưa vào dataset |

## 11. E0 — thử trước khi code (~1-1,5 ngày công, < 1 giờ GPU)

1. **PDF:** lấy 1 bài Lịch sử 7 và 1 bài Địa lý 6 (bộ bạn chọn): PyMuPDF có lớp chữ không, mục lục có không; render trang.
2. **Đọc trang:** gửi 6 trang cho Gemini với schema `lesson.json`; bạn soát số / tên / nội dung hình: sai bao nhiêu phần trăm.
3. **Kịch bản:** Gemini viết 1 kịch bản 6 cảnh theo 4 mẫu; chạy bộ kiểm tay (số / tên có trong sách không).
4. **Mẫu HTML:** viết tay `timeline` và `map_route` (bản đồ Bắc Bộ), có `seek(t)`; xem trên máy.
5. **Kaggle:** notebook tay: cài Playwright + Chromium, chụp 900 khung (30 giây) 1080×1920, đo giây / khung; VieNeu đọc 6
   đoạn bằng 2-3 giọng; FFmpeg ghép → 1 video 30-60 giây. Bạn xem và chấm.
Kết quả E0 chốt: giọng, fps, có cần ảnh AI minh hoạ không, Gemini đọc scan đủ tin không (nếu không: thêm OCR rec).

## 12. Lộ trình sau E0 (~6-8 ngày công)

| Bước | Nội dung | Công |
| --- | --- | --- |
| E1 | `rmvideo/edu/`: pdf, reader, script, ground; `Mode.EDU`; flow; cài đặt; web tải sách + «Làm 1 video»; test | 2,5 ngày |
| E2 | Kaggle: frames, render, job, `edu_spec`, dataset Chromium; 6 mẫu HTML + bản đồ nền; chạy 3 video thật end-to-end | 2,5 ngày |
| E3 | Soát: bảng truy nguồn trên web, duyệt / sửa lời, `vi_text` năm / thế kỉ; chạy thử 1 tuần có duyệt | 1 ngày |
| E4 | `edu_auto` + kênh riêng + ảnh bìa + bài đăng; thêm mẫu map_region / chart / diagram; README | 1,5 ngày |
| (sau) | Embedding kiểm bám sách (chốt 5); bản 16:9 cả bài; Qwen + OCR rec cho đường không Gemini; ảnh minh hoạ FLUX | 2-3 ngày |

## 13. Cần bạn quyết

1. **Bộ sách, môn, lớp đầu tiên** (ví dụ Lịch sử và Địa lí 7 – Kết nối tri thức): mẫu cảnh và bản đồ nền làm theo đó trước.
2. **Khổ video MVP:** 9:16 «một ý» 60-90 giây (đề xuất, đi qua cơ chế có sẵn) hay 16:9 «cả bài» 4-6 phút?
3. **AI:** Gemini chính + Qwen dự phòng (đề xuất) hay bắt buộc không Gemini như quyết định của kênh bé?
4. **Ảnh minh hoạ AI** (FLUX) có dùng không, hay chỉ hình do mã vẽ (đề xuất MVP: chỉ mã vẽ)?
5. **Giọng** giảng bài: chọn sau khi nghe E0.
6. **Kênh riêng** (Fanpage / YouTube / TikTok) cho video học: cần token riêng như kênh bé; 1.13.1 đã chặn đăng nhầm kênh.
7. **Duyệt tuần đầu** (`REVIEW_SCRIPT=1`, đề xuất) hay tự động hoàn toàn ngay?
