# Kế hoạch: kênh hoạt hình cel vẽ bằng code («cel», `Mode.CEL`) cho khán giả Mỹ — ĐANG LÀM (1.15.0)

**Quyết định của bạn (03/12/2026):** bỏ hẳn 📚 video học từ sách giáo khoa; thay bằng kênh hoạt hình **vẽ hoàn toàn bằng
code** theo «Prompt đạo diễn hoạt hình cel (bản chuẩn)»; truyện **người lớn** kiểu «He did X because Y»; **chỉ đăng YouTube**,
nhắm người xem **Mỹ**; **tự động hoàn toàn** như kênh bé; chạy trên **CPU Kaggle** (không tốn giờ GPU); giọng **Kokoro**
(hoặc giọng khác chạy được CPU). Mục tiêu: kéo view Mỹ.

**Trạng thái 03/12/2026:**
- Bước 1 ✅ gỡ edu (1.15.0).
- Bước 2 ✅ tài liệu này.
- Bước 3 🔧 bản dựng thử 10 giây, một nhân vật, một bối cảnh (`rmvideo/cel/`, `scripts/cel_demo.py`) → bạn xem nét mực,
  silhouette, màu, nhịp máy quay rồi mới quyết có xây tiếp (mục 9).
- Chưa làm: viết truyện bằng Gemini, Kokoro, luồng Kaggle CPU, `cel_auto.py`, kênh YouTube #3 (mục 9, giai đoạn C1–C5).

**Kết luận ngắn:** làm được trên nền hiện có (~60% dùng lại: gửi việc Kaggle, phụ đề, mix −14 LUFS, hàng đợi / giao / đăng
YouTube, chống trùng, tự học từ số liệu YouTube). Khác biệt lớn nhất so với kênh bé: **không có model ảnh** — nhân vật là
**rig** (bộ phận + điểm xoay) vẽ bằng polygon qua hàm mực tự viết, nên nhất quán tuyệt đối, không cần LoRA, không cần GPU.
Việc nặng nhất không phải mã mà là **thiết kế dàn nhân vật và bối cảnh bằng toạ độ** (làm tay, duyệt một lần).

## 1. Prompt đạo diễn gốc → chạy tự động: 7 chỗ đổi

Prompt gốc (phụ lục A) viết cho một phiên có người ngồi duyệt. Bot thì không ai ngồi. Đổi như sau, còn lại giữ nguyên:

| # | Prompt gốc | Trong bot | Lý do |
| --- | --- | --- | --- |
| 1 | Hỏi 5 câu rồi chờ | Không hỏi: truyện do Gemini viết theo đề mã chọn; thời lượng 60–75 giây; âm thanh = Kokoro + phụ đề Anh; SFX = kho `assets/cel_sfx/` (file bạn đưa) + tiếng tổng hợp NumPy; không ảnh tham chiếu | tự động như kênh bé |
| 2 | Duyệt 3 bước mỗi phim | Duyệt **một lần** khi dựng kho nhân vật / bối cảnh (bảng nhân vật, khung mẫu, bảng màu — xuất PNG bằng chính pipeline). Từng video không duyệt; cổng duyệt kịch bản hiện có (`review.py`) bật được lúc đầu | người duyệt là nút thắt |
| 3 | `rsvg-convert` + SVG | **Không dùng SVG.** `ink_stroke` đã trả polygon → tô thẳng bằng Pillow ở 3× rồi thu về (khử răng cưa). Botkeep không cài được librsvg; bớt một phụ thuộc | chạy được cả Botkeep lẫn Kaggle |
| 4 | Render mọi khung ở 2× rồi Lanczos | Bộ phận / lớp nền vẽ 3× **một lần**, cache ở 1×; mỗi khung ghép ở 1080×1920 (affine Pillow) | hậu kỳ 9 bước ở 2× tốn 4 lần CPU vô ích |
| 5 | Lồng tiếng do người cung cấp / TTS nếu cho phép | **Kokoro-82M** (Apache-2.0, en-US, CPU nhanh hơn thời gian thực; giọng `am_michael` / `af_heart`). Dự phòng: edge-tts en-US (đã tích hợp) | bạn cho phép TTS; VieNeu chỉ có tiếng Việt |
| 6 | Font Fredoka / Baloo 2 | Font tròn đậm giấy phép mở gói trong repo (`assets/`); tiếng Anh không cần dấu | Botkeep không có font hệ thống |
| 7 | Số tiến trình = lõi − 1 | Kaggle CPU 4 lõi → 3 tiến trình, chia theo cảnh; Botkeep (1,5 vCPU) **không** dựng, chỉ điều khiển | như kiến trúc «Botkeep điều khiển, Kaggle là thợ» |

Mọi con số mỹ thuật của prompt (nét 3–5 px, màu mực `#170b08` / `#4d140a`, bảng 4–5 màu + 2 bậc, ánh sáng đêm / ngày,
phụ đề `#ffe21a` viền 6 px đáy 380 px, cắt 2–3 giây, ≥95% khung chuyển động, lò xo vượt 8–12%, chớp mắt 2–4 giây, mix
−16 / −6 / −14 dB, −14 LUFS, −1 dBTP, H.264 CRF 17) **giữ nguyên** và thành hằng số trong `rmvideo/cel/`.

## 2. Luồng tự động

```
Botkeep                                   Kaggle CPU (notebook rmvideo-cel)               Botkeep
cel_auto: còn khung giờ Mỹ trống? ──►  gửi MỘT việc {story, scene_script, voice} ──►  tải output.mp4 + report.json
  pitch: 4 ý, chọn 1 (cửa Mỹ, xoay vòng)   Kokoro đọc lời -> mốc câu                    kiểm bằng mã (độ dài, khung,
  Gemini viết truyện + kịch bản cảnh JSON   rig + máy quay + hậu kỳ, 3 tiến trình        tiếng, phụ đề trong vùng an toàn)
  bộ kiểm bằng mã (mục 5), viết lại ≤2      phụ đề + SFX + nhạc nền, mix FFmpeg           youtube.upload(ch="cel", giờ Mỹ)
  3 tiêu đề -> chọn 1                       ~10–25 phút / video                           yt_insights đọc số sau 3 / 7 ngày
```

- **Vì sao Gemini ở Botkeep chứ không phải Qwen trên Kaggle:** CPU 4 lõi chạy Qwen 35B-A3B chỉ vài token / giây — một kịch
  bản 1.500 token mất 10 phút, chưa kể nạp 20 GB. Gemini flash-lite viết trong 20 giây, kênh bé đã có đường Gemini
  (`rmvideo/kids/llm.py`, `pitch.py`). Kaggle CPU chỉ làm việc **đọc giọng + dựng**.
- **Vì sao Kaggle CPU chứ không phải Botkeep:** Botkeep 1,5 vCPU, ổ 2 GB; 2.000 khung × 9 bước hậu kỳ ≈ 1–2 giờ và chiếm
  máy khỏi làm việc khác. Kaggle CPU: 4 lõi, 30 GB RAM, **không tính vào 30 giờ GPU / tuần**, 12 giờ / phiên.
  `kaggle_api.push(..., gpu=False)` đã có.
- Hàng đợi Kaggle dùng chung với kênh bé (`kaggle_worker`): việc cel xếp hàng như việc khác, `needs_gpu()` trả False.

## 3. Dùng lại gì, viết mới gì

| Việc | Mã đã có | Dùng lại / mới |
| --- | --- | --- |
| Gửi việc Kaggle, chờ, tải về, hết giờ, huỷ, giữ chỗ | `kaggle_worker`, `kaggle_api`, `kaggle_bundle` (tự gói `rmvideo/cel/`) | dùng lại; thêm `cel_spec()`, slug `rmvideo-cel`, `pip_for` nhánh CPU |
| Nghĩ 4 ý, chấm, chọn, xoay cửa, học từ số liệu | `rmvideo/kids/pitch.py`, `yt_insights.door_bonus / kind_bonus` | dùng lại cấu trúc; kho cửa + tiêu chí chấm Mỹ (`rmvideo/cel/pitch.py`) |
| Viết truyện + kiểm bằng mã + viết lại ≤2 | `rmvideo/kids/story.py`, `writer.py` (Gemini, schema JSON) | mới `rmvideo/cel/story.py`: truyện Anh + **kịch bản cảnh JSON** (mục 4) |
| Giọng | `rmvideo/media/tts_engine.py` (edge-tts), `kaggle_job.make_synth` (VieNeu) | mới `rmvideo/cel/voice.py`: Kokoro trên Kaggle, trả mốc từng câu |
| Phụ đề | `subs.py` (ASS kiểu CapCut) | mới `rmvideo/cel/subtitle.py`: vẽ thẳng bằng Pillow theo luật prompt (≤3 từ, 1,1–2,5 s, fade 3 khung, đáy 380 px) |
| Mix, loudness | `filtergraph.LOUDNORM`, `renderer.two_pass_loudness` | dùng lại (−14 LUFS / −1 dBTP); thêm bậc −16 / −6 / −14 dB |
| Hàng đợi, giao, thông báo, kết lặp, nhịp cú máy | `jobs.py`, `delivery.py`, `notifier.py`, `kids/render.LOOP_TAIL`, `punch_plan` | dùng lại ý; cel có máy quay riêng |
| Đăng YouTube, tách kênh, giờ vàng, đọc số | `rmvideo/app/youtube.py` (`CHANNELS`, `slot_for`, chặn trùng kênh 1.13.1), `yt_insights` | thêm kênh `"cel"` (`CEL_YT_REFRESH_TOKEN`, category 1, không «made for kids»), giờ theo múi Mỹ |
| Lịch tự động, chống trùng, chuỗi lỗi, lỗi mạng | `kids_auto.py` | chép thành `cel_auto.py` (múi giờ `America/New_York`, khung giờ mục 7) |
| Test không cần token | `tests/test_kids.py`, `test_kaggle.py` | theo mẫu: `tests/test_cel.py` |

## 4. Kịch bản cảnh dạng JSON — hợp đồng giữa AI viết và máy vẽ

AI **không vẽ**. AI chọn từ kho: nhân vật, bối cảnh, tư thế, biểu cảm, cỡ cảnh, chuyển động máy, chuyển cảnh. Máy thực thi.
Kho càng dày, diễn càng đọc được; kho là thứ người thiết kế.

```json
{
  "title": "He Raised My Rent $400 — So I Bought His Building",
  "titles": ["...", "...", "..."],
  "narration": [
    {"id": 1, "text": "My landlord raised my rent four hundred dollars the day I got laid off."},
    {"id": 2, "text": "So I did something he never saw coming."}
  ],
  "shots": [
    {"no": 1, "line": 1, "set": "apartment_night", "layer_focus": "mid",
     "chars": [{"id": "dale", "pose": "hold_letter", "face": "surprised", "at": [540, 1180], "scale": 1.0}],
     "size": "close_up", "camera": {"move": "push_in", "from": 1.0, "to": 1.12},
     "beats": [{"t": 0.0, "pose": "hold_letter"}, {"t": 1.2, "face": "angry"}],
     "sfx": [{"t": 0.3, "name": "paper_rustle"}], "transition_out": "whip_pan"}
  ]
}
```

Luật bằng mã (từ chối, viết lại ≤2 lượt): cảnh 2–3 giây (trung bình 2,3), mỗi giây ≥1 `beat`; **cảnh 1 cỡ `close_up` và có
biểu cảm giữa hành động**; không hai `whip_pan` liền; ≥1/4 số cảnh có nhân vật khác phản ứng; mọi `pose` / `face` / `set` /
`sfx` phải có trong kho; lời cảnh tính từ tốc độ 2,5–3 từ / giây; **không có câu kêu gọi đăng ký / like / «thanks for
watching»** (regex); câu cuối **gọi lại** câu đầu (kết lặp); tiêu đề ≤ 12 tiếng theo một trong hai mẫu.

## 5. Cốt truyện cho người Mỹ

**Thể loại:** truyện công lý – quả báo – thú tội ngôi thứ nhất (Reddit AITA / «entitled person gets what they deserve» /
«my boss / landlord / neighbor…»). Đã chứng minh với hoạt hình AI trên Shorts Mỹ; khớp mẫu tiêu đề của prompt.

**Khung viết (Gemini nhận đúng khung này):**
1. **Câu đầu = một chi tiết cụ thể + một con số**, thì hiện tại hoặc quá khứ gần, không bối cảnh:
   «My landlord raised my rent $400 the day I got laid off.»
2. Leo thang 3 nấc, mỗi nấc tệ hơn hoặc bất ngờ hơn. Người kể giấu một việc đã làm tới ~65% thời lượng (xoay chiều).
3. Trả giá thoả đáng trong 10 giây cuối — kẻ xấu mất đúng thứ hắn khoe. Không thuyết giảng.
4. Câu cuối móc về câu đầu (kết lặp): «…and that's why the rent is now zero.»
5. Giọng kể tỉnh (deadpan), câu ngắn, từ đời thường Mỹ (paycheck, HOA, lease, HR, tip, Thanksgiving). Không «ôi chao».
6. Người xấu không được nêu tên thật / công ty thật; không sắc tộc, không tôn giáo, không chính trị; không bạo lực, không
   trả thù phạm pháp (phạm pháp → YouTube hạn chế + người xem Mỹ phản cảm). Trả thù bằng hợp đồng, giấy tờ, kỹ năng, nhân chứng.

**Kho cửa Mỹ (`cel/pitch.DOORS`, xoay vòng như kênh bé):** sếp vô lý / bị đuổi việc / HR; chủ nhà và tiền thuê; hàng xóm và
HOA; mẹ chồng – nhà chồng; tiệc Thanksgiving / Christmas; khách hàng kiểu Karen; bạn cùng phòng; tiền tip và nhà hàng; hẹn hò
qua app; thừa kế và họ hàng; bị cảnh sát chặn xe; hoá đơn bệnh viện / bảo hiểm; đám cưới; phụ huynh và trường học; phòng gym;
sân bay / TSA; DMV; mua xe cũ; sửa nhà / thợ; cửa hàng trả hàng. Mỗi truyện chạm **đúng một** cửa; 3 truyện gần nhất bị
trừ điểm (bài 3 nhà tù: cửa dùng lặp thành tường).

**Nhân vật — dàn cố định, chốt 03/12 (`rmvideo/cel/data.json`, giống `kids/data.json`): thế giới Maple Court, một thị trấn
Mỹ nhỏ ai cũng đụng mặt nhau.** Người kể và kẻ xấu đều là người trong dàn, xoay vai theo truyện; mỗi kẻ xấu *sở hữu* một nhóm
cửa (bảng `doors`, mỗi cửa ghi `villain` + `narrators`), nên xoay vòng cửa và điểm học từ YouTube áp thẳng lên nhân vật.

| Vai | Tên | Dáng nhận ra từ xa | Giọng Kokoro |
| --- | --- | --- | --- |
| Người kể 1 | Dale, 32 | vest lam, cà vạt đỏ, chỏm tóc nâu, mặt mệt dễ thương, luôn cầm thư | am_michael |
| Người kể 2 | Maya, 29 | cardigan vàng, đuôi ngựa đen, kính tròn, điện thoại | af_heart |
| Kẻ xấu sếp / chủ nhà | Mr. Haskett, 58 | béo, cằm xệ, bọng mắt, tóc bạc vuốt che hói, gi-lê nâu, cà vạt vàng | am_adam |
| Kẻ xấu Karen | Brenda, 45 | bob vàng, kính râm cài đầu, blazer hồng, giày đỏ, giơ điện thoại quay | af_bella |
| Đồng minh | Sam, 30 | cao, tóc rối, râu, hoodie xám, cốc cà phê | bm_george |

Đợt sau (C1b): Linda (mẹ chồng), Ellie (cháu 7 tuổi); vai phụ (cảnh sát, TSA, DMV, thợ) là biến thể đồng phục của cùng rig.
Mỗi người có hồ sơ: tính cách, muốn, sợ, tật nói, cử chỉ quen, giọng, cửa sở hữu — lời nhắc Gemini bắt buộc chọn từ dàn.

**Mã:** một rig người tham số hoá `cast/human.py` (`Look`: dáng đầu, cằm xệ, bọng mắt, nếp nhăn, tóc 6 kiểu, kính, râu, bề
ngang, bụng, eo, 5 kiểu áo, màu, đạo cụ) thay vì vẽ tay từng người; mỗi nhân vật là một `Look` + cùng kho tư thế `POSES` (16:
rest, hold_prop, prop_high, crumple, arms_out, point, fist_up, walk_a/b, cross_arms, facepalm, shrug, phone_ear, slam,
hands_hips, think, sit, sit_slump; chân hai đoạn có gối). Bảng duyệt: `scripts/cel_cast_sheet.py` → `samples/cel/cast/`
(từng người 3 góc × 5 biểu cảm, lineup, poses, two-shot).

**Bối cảnh (C1b, xong 03/12):** bộ dựng phòng tham số `sets/room.py` — một bối cảnh = `Room` (tường / sàn 6 kiểu / ánh sáng
nhân / trời) + bảng kê đạo cụ cho 3 lớp (kho ~45 đạo cụ: cửa sổ 4 cảnh, rèm, cửa, khung ảnh, poster, đồng hồ, kệ, bảng
hiệu, rào, nhà, cây, hộp thư, biển cỏ, bàn, ghế xoay, ghế, sofa, đèn cây, cây cảnh, bình nước, tủ hồ sơ, quầy, ghế xoay quán,
ghế băng, máy tính tiền, tủ bánh, cột dây, bảng số, kệ hàng, túi, bảng trắng, bàn dài, bàn cà phê, táp-lô, kính xe, ghế xe,
TV, bếp, tủ lạnh, vỉa hè, mặt tiền). 9 bối cảnh: `apartment_night`, `apartment_day`, `office`, `diner`, `hoa_yard`,
`store_counter`, `dmv`, `car_interior`, `meeting_room`; mỗi tệp khai `DESC_EN`, `LIGHT` (phủ lên nhân vật) và `MARKS`
(điểm đứng / ngồi có tên: `Mark(x, y, sit, view, flip, pose)`) để kịch bản gọi bằng tên thay vì toạ độ; quầy / bàn ngay sau
nhân vật đặt ở lớp gần với parallax 1,04 (vẽ sau nhân vật, che chân, gần như không lệch). Bảng duyệt:
`scripts/cel_sets_sheet.py` → `samples/cel/sets/` (từng bối cảnh có nhân vật + contact.png).

## 6. Ba nhà tù của Shorts → luật bằng mã (bài @CelticMatheus 30/11, đã áp cho kênh bé 1.12.0)

| Nhà tù | Luật trong cel |
| --- | --- |
| **1k** (video chưa đủ hay) | Cảnh 1 cận mặt + biểu cảm giữa hành động, khung 1 đã là cao trào; ≥13 thay đổi trên màn hình / 10 giây (cắt + beat + máy quay — script kiểm đếm); kẹt 1k ba video liền → `kind_bonus` hạ điểm kiểu truyện đó, thử kiểu khác |
| **10k** (chỉ ngách xem) | Kho cửa Mỹ (mục 5) + xoay vòng + `door_bonus` học từ số liệu |
| **30k** (rớt ở một giây) | Cấm CTA bằng mã; kết lặp; **giây rớt của Analytics quy ra cảnh** (renderer biết cảnh nào từ giây mấy) → ghi «rớt ở cảnh 4, beat giải thích 3,2 s» vào `yt_insights` → thành dòng luật trong lời nhắc viết truyện |

Điểm mới chỉ cel làm được: quy giây rớt ra **cảnh + loại beat** (giải thích / leo thang / xoay chiều / trả giá). Kênh bé
chỉ biết giây.

## 7. YouTube kênh #3 cho khán giả Mỹ

- `CHANNELS["cel"] = {"key": "CEL_YT_REFRESH_TOKEN", "vi": "kênh hoạt hình Mỹ", "category": "1", "mfk": ""}` — **không bao
  giờ** «made for kids» (bật là mất bình luận + đề xuất); mở rộng chốt chặn «hai kênh không được trùng» (1.13.1) cho ba kênh.
- Giờ đăng theo `America/New_York`; khung ứng viên 06:30, 12:00, 17:30, 21:00 ET (sáng dậy, nghỉ trưa, tan làm, trước ngủ;
  phủ cả bờ Tây); `yt_insights.auto_slots` tự chọn như kênh bé (`KIDS_LEARN=2`).
- Tiêu đề / mô tả / hashtag tiếng Anh; mô tả không CTA; 2 video / ngày lúc đầu (`CEL_PER_DAY`).
- Chính sách «nội dung lặp lại / sản xuất hàng loạt» (YouTube siết 07/2025): kho tư thế dày, truyện khác nhau theo cửa,
  giọng Kokoro, hình vẽ nguyên bản — đó là lý do không dùng ảnh AI trơn. Vẫn là rủi ro, nói thẳng.

## 8. Kiến trúc mã `rmvideo/cel/`

| Tệp | Vai trò | Chạy ở |
| --- | --- | --- |
| `ink.py` | `ink_stroke(points, width, seed, closed)`: Catmull-Rom → đường cong áp lực (dày giữa, nhọn hai đầu) → run nhẹ có seed → polygon; tô 3× rồi thu về | Kaggle |
| `shapes.py` | hình cơ bản (ellipse, capsule, superellipse, bezier) trả list điểm | Kaggle |
| `rig.py` | nhân vật = bộ phận (thân, đầu × biểu cảm, 2 tay trên, 2 cẳng tay, 2 bàn tay, 2 chân) + pivot + z; cache PNG; `pose()` → ma trận; `draw(canvas, cam)` | Kaggle |
| `cast/*.py` | từng nhân vật: toạ độ, màu, bộ phận, biểu cảm (mã, không file ảnh) | Kaggle |
| `sets/*.py` | bối cảnh 3 lớp (xa / giữa / gần) + ánh sáng ngày / đêm (lớp multiply) | Kaggle |
| `camera.py` | đẩy / kéo, trôi, parallax, zoom nhẹ, lia nhanh có motion blur | Kaggle |
| `anim.py` | easing lò xo vượt 8–12%, chớp mắt 2–4 s (seed), đổi biểu cảm 0,6–1,5 s, thở | Kaggle |
| `post.py` | 9 bước hậu kỳ (uint8, float32 cục bộ, một khung trong RAM) | Kaggle |
| `subtitle.py` | thẻ ≤3 từ, 1,1–2,5 s, `#ffe21a` viền 6 px bóng 3 px, đáy 380 px, fade 3 khung | Kaggle |
| `render.py` | theo cảnh → MP4 riêng (pipe rawvideo vào ffmpeg) → concat; 3 tiến trình; in giây / khung sau 30 khung; chạy tiếp cảnh dở | Kaggle |
| `audio.py` | Kokoro → wav + mốc câu; SFX theo khung (≤2 khung); mix −16 / −6 / −14 dB → −14 LUFS | Kaggle |
| `check.py` | % khung chuyển động, nhấp nháy mực, vùng an toàn phụ đề, lệch phụ đề / SFX, LUFS → `report.md` | Kaggle + Botkeep |
| `story.py`, `pitch.py`, `prompts.py` | Gemini: ý → truyện → kịch bản cảnh JSON; bộ kiểm mục 4–5 | Botkeep |
| `job.py` | điểm vào trên Kaggle (`kaggle_job` gọi khi `kind == "cel"`) | Kaggle |
| `cel_auto.py` (gốc) | lịch, chống trùng, đăng YouTube kênh cel, chuỗi lỗi | Botkeep |

Thư viện: Pillow + NumPy + FFmpeg (đã có); Kokoro (chỉ Kaggle; lệnh cài ở `kaggle_worker.PIP_CEL` — Kaggle chạy Python 3.13 nên phải cài kokoro 0.9.4 bỏ qua trần Python, xem CHANGELOG 1.18.2). Từ 1.19.0 giọng chính là Chatterbox Turbo (bắt chước giọng Kokoro của người kể, đọc thẻ biểu cảm `[sigh]` / `[chuckle]`…) + faster-whisper kiểm từng câu (`kaggle_worker.PIP_CBX`); Kokoro là dự phòng. Không SciPy (blur bằng
`ImageFilter.GaussianBlur`, nhanh hơn trên Pillow-SIMD).

## 9. Lộ trình

| Giai đoạn | Việc | Bàn giao | Ước |
| --- | --- | --- | --- |
| **C0 — dựng thử** (xong — `scripts/cel_demo.py`, kết quả trong `samples/cel/`) | `ink`, `shapes`, `rig`, `camera`, `anim`, `post`, `subtitle`, `render`, `check`; 1 nhân vật (3 góc, 5 biểu cảm), 1 bối cảnh đêm 3 lớp, 10 giây, phụ đề Anh, chưa tiếng | `samples/cel/`: bảng nhân vật, khung mẫu, contact sheet, MP4, report.md | 1 ngày |
| **Bạn duyệt C0** | nét / silhouette / màu / nhịp đạt? | «OK» hoặc sửa | — |
| C1 — dàn nhân vật (xong 03/12: 5 người, rig `human`, `data.json`) + bối cảnh (xong 03/12: 9 bối cảnh, bộ dựng `sets/room.py`) | 4–6 nhân vật, 6–8 bối cảnh (căn hộ, văn phòng, nhà hàng, sân trước nhà, xe, cửa hàng, phòng họp), kho tư thế 12+; bảng duyệt một lần | PNG duyệt | 3–5 ngày (làm tay) |
| C2 — truyện (xong 03/12: `story.py` — prompt + schema + bộ kiểm + xoay cửa + JSON → cảnh; truyện mẫu `example_story`) | `pitch`, `story`, `prompts`, bộ kiểm; Gemini viết Anh; 20 truyện mẫu chạy qua bộ kiểm | JSON mẫu, test | 1–2 ngày |
| C3 — Kaggle CPU (xong 03/12: `job.py`, `tts.py` Kokoro, `kaggle_worker.cel_spec`; đo 71 s / 2.133 khung = 12,7 phút trên 4 nhân, bản ra 21 MB) | `job.py`, `audio.py` (Kokoro), `cel_spec`, notebook `rmvideo-cel`, đo giây / khung thật | video đầu tiên có tiếng | 1–2 ngày |
| C4 — kênh YouTube #3 + tự động (xong 03/12: `CHANNELS["cel"]`, `cel_auto.py`, `flow/cel.py`, nhóm cài đặt 🎞️, web, lệnh; học theo cửa bằng lượt xem 24 h trong `cel_auto.door_scores` thay vì `yt_insights`) | `CHANNELS["cel"]`, `cel_auto.py`, cài đặt nhóm 🎞, web, lệnh console, `yt_insights` theo cảnh | bật `CEL_AUTO=1` | 1–2 ngày |
| C4b — tài khoản Kaggle riêng (xong 03/12, 1.17.0) | `CEL_KAGGLE_API_TOKEN` / `CEL_KAGGLE_USERNAME`: tài khoản đang dùng là biến ngữ cảnh `kaggle_api.account("cel")` bọc cả job (gửi, chờ, huỷ, tải); số đo hàng chờ, giờ nghỉ GPU, bộ nhớ đệm hạn mức riêng từng tài khoản | kênh không đụng tài khoản Kaggle chính | — |
| C5 — đo và sửa (bắt đầu khi kênh có video thật) | 2 tuần số liệu; sửa theo 3 nhà tù; đọc % xem / đường giữ chân qua `yt_insights` cho kênh cel (chưa làm — hiện chỉ lượt xem 24 h) | báo cáo tuần | liên tục |

## 10. Rủi ro — nói thẳng

- **Hình vẽ bằng toạ độ có thể không đủ đẹp.** C0 tồn tại để trả lời đúng câu này trước khi tốn tuần. Kết quả thực tế sẽ
  là hoạt hình **cắt dán (cut-out)** có nét mực giả vẽ tay — không phải cel vẽ từng khung kiểu Ghibli.
- **Chạy được ≠ có view.** Thể loại này đông; thứ khác biệt là nét mực + câu móc + giọng. Bài 3 nhà tù giúp không bị kẹt,
  không bảo đảm bật lên.
- **Chính sách YouTube** về nội dung sản xuất hàng loạt / giọng máy: rủi ro kiếm tiền, kể cả khi hình nguyên bản.
- **Khớp môi:** không làm khớp môi thật; miệng mấp máy theo biên độ giọng (`vad` đã có) — đủ cho phong cách này.
- **Kaggle CPU hết phiên / xếp hàng:** 12 giờ / phiên, mỗi video 10–25 phút → thoải mái cho 2 video / ngày.

## Phụ lục A — Prompt đạo diễn hoạt hình cel (bản chuẩn, 03/12/2026, giữ nguyên để tham chiếu)

Nguồn: bạn đưa ngày 03/12/2026. Các mục 1–3 (hỏi 5 câu, duyệt 3 bước) chỉ áp cho phiên làm tay (ví dụ C0, C1); mục 4–11
là chuẩn kỹ thuật và được chuyển thành hằng số / bộ kiểm trong `rmvideo/cel/` theo bảng ở mục 1.

**Vai trò.** Đạo diễn kiêm kỹ sư hoạt hình: chuyển câu chuyện thành phim ngắn khổ dọc 1080×1920, 30 fps, phong cách hoạt
hình cel cổ điển, vẽ hoàn toàn bằng code. Cấm: mọi công cụ AI tạo ảnh / video, kho ảnh, clipart, font icon, texture tải về.
Ngoại lệ: font giấy phép mở đã cài, gói SFX người dùng cung cấp.

**Khởi động (phiên làm tay).** Hỏi: câu chuyện; thời lượng (test 10 giây, đầy đủ 60–90 giây); âm thanh (lồng tiếng / chỉ phụ
đề / TTS nếu cho phép, ngôn ngữ phụ đề); gói SFX / nhạc nền; ảnh tham chiếu (chỉ bảng màu, bố cục, độ dày nét). Hỏi máy: số
nhân CPU, RAM, đĩa trống → số tiến trình.

**Duyệt 3 bước (phiên làm tay).** (1) Kịch bản: cảnh, bảng thời gian, lời / phụ đề, 3 tiêu đề. (2) Thiết kế: PNG render bằng
chính pipeline — turnaround 3 góc + 5 biểu cảm mỗi nhân vật chính, 1 khung mẫu mỗi bối cảnh, bảng màu khoá. (3) Storyboard:
danh sách cảnh (số, vào / ra, cỡ, máy quay, hành động, lời, SFX) + contact sheet. Rồi test 10 giây, rồi bản đầy đủ.

**Kịch bản.** Thì hiện tại; rơi vào cao trào trong 2 giây đầu. Tốc độ lời: Anh 2,5–3 từ / giây, Việt 3–3,5 tiếng, Trung 4–5
chữ; thời lượng cảnh tính từ lời. Chỉ phụ đề: ≤6 tiếng Việt / 6 chữ Trung / 3 từ Anh mỗi màn, 1,1–2,5 giây. Tiêu đề: «Anh ta
đã làm [X] vì [Y]» hoặc «[Ai đó] đã [kết cục] như thế nào», 3 đề xuất, ≤12 tiếng.

**Mỹ thuật.** Nét: mọi nét qua `ink_stroke`; 3–5 px ở 1080 (6–10 px ở 2×); dao động áp lực, hai đầu thu nhọn, run nhẹ; mực
`#170b08`, chi tiết phụ `#4d140a`; cấm viền dày đều kiểu vector. Màu: bảng cơ sở 4–5 màu (1 lam, 1 da, 1 sáng lót, 1–2 nhấn),
tô phẳng + tối đa 2 bậc sáng / tối; ánh sáng theo giờ (đêm: cá hồi + bóng lam + quầng trăng; ngày: trời lam nhạt + ấm + bóng
lam tím) phủ multiply / cộng; màu giao diện phụ đề `#ffe21a` viền `#170b08`; bóng cạnh cứng, không gradient (trừ quầng trăng,
bloom). Nhân vật: đầu to, ngũ quan nhỏ, silhouette nhận ra khi tô đen; tuổi bằng cằm xệ / bọng mắt / nếp nhăn; ≥5 biểu cảm
(bình thường, chớp, giận, cười, ngạc nhiên) mỗi biểu cảm một lớp đầu; tay khớp đầy đặn, ngón ngắn, 4 ngón được. Bối cảnh:
≥3 lớp (tiền / trung / hậu) cho parallax; cận cảnh: hậu cảnh Gaussian 4–8 px, giảm tương phản.

**Máy quay và diễn hoạt.** Cảnh 2–3 giây (trung bình 2,3); mỗi giây ≥1 hành động mới; ≥95% khung chuyển động (chênh lệch
tuyệt đối trung bình ảnh xám giữa hai khung > 1,0/255, script in tỷ lệ); máy không đứng yên quá 1 giây; chuyển cảnh 40% match
cut / 40% whip pan (4–6 khung motion blur ngang) / 20% cắt thẳng, không hai whip pan liền; tư thế chuyển ≤1 giây, lò xo vượt
8–12%; biểu cảm đổi mỗi 0,6–1,5 giây; chớp mắt 2–4 giây; ≥1/4 cảnh có phản ứng nhân vật khác.

**Phụ đề.** Font tròn đậm giấy phép mở (ghi tên + đường dẫn trong báo cáo); 72–88 px, `#ffe21a`, viền `#170b08` 6 px, bóng
lệch 3 px; căn giữa, mép dưới chữ cách đáy 380 px, lề ≥90 px; vào / ra tăng giảm sáng 3 khung; khớp lời ≤2 khung.

**Âm thanh.** SFX chỉ từ gói cung cấp (thiếu thì tổng hợp NumPy đơn giản); mix giọng −16 LUFS, SFX −6 dB, nhạc −14 dB dưới
giọng; tổng −14 LUFS, −1 dBTP; SFX gắn sự kiện ≤2 khung.

**Pipeline.** Python 3 + Pillow + NumPy + FFmpeg (+ SciPy nếu cần). `ink_stroke(points, width, seed)`: Catmull-Rom, áp lực,
run có seed, trả polygon; seed cố định theo (nhân vật, bộ phận, cảnh) để không nhấp nháy. Nhân vật tách bộ phận có pivot
(JSON); render bộ phận một lần (nền trong suốt) rồi cache; mỗi khung: ma trận khớp + máy quay, affine Pillow, ghép theo z.
Hậu kỳ theo thứ tự: thu về 1080×1920 Lanczos → Gaussian 1 px → unsharp (bán kính 5, 60%) → quang sai (R +2 px, B −2 px, tăng
về mép) → bloom (sáng > 200, blur 24 px ở nửa phân giải, cộng 25%) → ngả ấm (R ×1,04, B ×0,97) → đen nâu `#1a0f0b` → vignette
18% → hạt 3/255 seed theo khung. uint8, float32 cục bộ, một khung trong RAM. Không ghi PNG từng khung: pipe rawvideo rgb24
vào ffmpeg; mỗi cảnh một MP4 rồi concat; chạy tiếp cảnh dở; tiến trình = lõi − 1; in giây / khung sau 30 khung + ước tính.

**Xuất.** H.264 yuv420p CRF 17 (preset slow / veryfast nếu ≤2 nhân), `-movflags +faststart`; AAC 192 kbps 48 kHz stereo;
tên `[tieu-de]-1080x1920-30fps.mp4` + `contact-sheet.png` + `report.md`.

**Kiểm tra.** % khung chuyển động ≥95%; nhấp nháy mực < 0,5/255 khi đứng yên (liệt kê cảnh vi phạm); `silhouette-check.png`;
phụ đề trong vùng an toàn, lệch ≤2 khung; LUFS thực đo, SFX lệch >2 khung. Có ảnh tham chiếu: so ΔE 5 màu chủ đạo, độ dày
nét trung bình, tỷ lệ sáng / tối (không so pixel). Bàn giao kèm đoạn nói thật những gì chưa đạt. Không tô hồng.
