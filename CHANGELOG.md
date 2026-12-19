# Thay đổi so với bản botkeep_7

Làm theo "Kế hoạch nâng cấp Video Bot (botkeep_7) — Bản hoàn thiện". Mỗi giai đoạn là một commit riêng trên nhánh.
Kiểm tra: `ruff check .`, `mypy` sạch, `pytest -q` (hơn 900 test, Python 3.13 — bản Botkeep và Kaggle chạy; CI cũng 3.13,
3.11–3.12 vẫn chạy được nhưng không còn được kiểm). Đã chạy trọn job với dịch vụ thật (Gemini bóc lời + viết kịch bản,
edge-tts, tách giọng, render) và các model offline thật.

## 1.23.1 — Dựng nhanh hơn: FFmpeg bớt việc thừa, phiên Kaggle nạp giọng trong lúc tải nguồn (19/12/2026)

- Dải che chữ gốc (video nguồn có chữ in cứng) giờ làm mờ ở cỡ 1/4 rồi phóng lại. Hình ra nhìn y hệt, phần lọc hình bản
  1080p nhanh hơn ~16% cho mỗi dải.
- ⚡ Reel ngắn / bản ngắn / nhịp nhanh (kế hoạch từ 12 khúc có khúc cận): khung hình sẽ bị cắt bỏ không còn đi qua khử nhiễu
  + chỉnh màu. Rút càng nhiều thì lợi càng lớn; video thử 30 giây rút còn 14 giây dựng nhanh hơn 24–28%.
- Phiên Kaggle đọc giọng VieNeu: model giọng và Whisper nghe lại nạp ngay từ đầu phiên, cùng lúc với tải video nguồn và
  tách giọng gốc. Trước đây tải nguồn xong mới nạp giọng, nạp giọng xong mới bắt đầu tách giọng gốc.
- Ghi chú job của video dựng trên Kaggle kể thêm giây từng khâu khi có số: cài thư viện, tải nguồn, nạp giọng, tách giọng
  gốc (trước chỉ có đọc giọng và dựng).
- Sửa lời mô tả ⚡ Reel ngắn trong README: ở mức 90 giây bot rút như «Bản ngắn» (bớt bước sơ chế trước, rồi bước phụ).

Số đo (19/12/2026, máy thử 4 lõi như phiên Kaggle, video bếp thật 1080x1920, có phụ đề + logo + đoạn mở đầu + một dải
che chữ; `tests/test_v1231.py` dựng thật để so hình cũ/mới):

| Trường hợp | Trước | Sau |
| --- | --- | --- |
| Video thường 32 giây, chỉ phần lọc hình (như khi mã hoá bằng GPU trên Kaggle) | 25,2 s | 21,1 s |
| Video thường 32 giây, cả mã hoá x264 trên CPU | 41,6 s | 39,9 s |
| Reel 14 khúc rút từ nguồn 30 giây, mã hoá gần như không tốn (như GPU) | 22,2 s | 16,0 s |
| Reel 14 khúc rút từ nguồn 30 giây, cả mã hoá x264 trên CPU | 29,2 s | 22,1 s |

Hình ra so với bản cũ: PSNR 55,6 dB trên dải che chữ, 55,7 dB cả khung ở reel (mắt không phân biệt được).
Đã thử mà KHÔNG lợi nên không đưa vào: ép chuỗi màu qua định dạng RGB phẳng (đo riêng nhanh hơn, chạy trong cả chuỗi
lại chậm hơn 5,8 → 6,3 s), dựng các clip phụ cùng lúc (5,0 → 4,1 s, không đáng thêm rủi ro). Đo độ to hai lượt chỉ tốn
0,4 giây nên giữ nguyên.
CHƯA đo trên Kaggle thật (máy thử không có GPU, không có tài khoản Kaggle): phần nạp giọng song song tiết kiệm được bao
nhiêu giây sẽ thấy ở ghi chú job đầu tiên sau khi cập nhật. Thấy khi rà mà chưa sửa: phiên dựng Kaggle cài onnxruntime
bản CPU nên khi không dùng lại được tiếng nền của phiên phân tích, bước tách giọng gốc chạy bằng CPU dù phiên có GPU.

## 1.23.0 — ⚡ Reel ngắn: nút riêng, chỉ ra một video ngắn kiểu Reels (19/12/2026)

- Nút mới «⚡ Reel ngắn» khi chọn thời lượng (Telegram, ô Thời lượng trên web, chữ `reel` trên Zoom), chỉ cho video nấu
  ăn: bot ra MỘT video ≤ 60 giây thay vì bản đầy đủ + bản ngắn. Nguồn tới 5 phút được rút còn các bước chính, điểm danh
  nguyên liệu và cảnh món; không vừa 60 giây mà vẫn đủ mọi bước thì tự nới tới 90 giây chứ không cắt bước nấu. Video đã
  ngắn hơn mức đó thì dựng như thường. Remake thường, bản ngắn tự động và tự đăng không đổi gì.
- Đoạn mở đầu của reel thành 2-3 cảnh nối nhanh: một-hai cảnh thao tác nấu (bot lấy quãng chuyển động mạnh nhất trong
  bước «nấu») rồi mới tới món đã xong. Tổng độ dài đoạn mở đầu vẫn 2-4 giây như cũ.
- Lời kết của reel: một câu đọc trên cảnh món cuối, mặc định «Lưu lại để nấu theo nha, công thức đầy đủ ở phần mô tả».
  Câu này đọc cả khi Cách kết video = Kết lặp. Cảnh món cuối của reel dài 4 giây (bản ngắn 2,5 giây) để đọc kịp.
- Bài đăng của reel có thêm một câu hỏi mời bình luận ngay sau caption ở Facebook và YouTube («Bạn chấm công thức này
  mấy điểm? 👇»…), 5 câu đổi lần lượt theo video. TikTok không thêm vì chỉ hiện ~150 ký tự.
- 4 cài đặt mới trong nhóm phong cách: độ dài tối đa (`REEL_LEN` 45/60/90), mở đầu nhiều cảnh (`REEL_SHOTS`), lời kết
  (`REEL_CTA`, nhập 0 để tắt), câu hỏi đầu bài đăng (`REEL_ASK`).

Vì sao: so với một reel bếp 43 giây đang chạy tốt trên Facebook, video của bot hơn ở phụ đề, thẻ nguyên liệu và số liệu
đã đối chiếu, nhưng thua ở ba chỗ: mở đầu chỉ có một cảnh, không có lời nhắc lưu video, caption không mời bình luận.
Phụ đề giữ nguyên (xem tắt tiếng vẫn hiểu), và bot vẫn không viết câu móc kiểu «90% mọi người chưa biết» (số bịa).
Reel cần AI đọc công thức (key Gemini) để biết các bước; AI lỗi thì bot ghi chú và làm nguyên video. CHƯA đo trên video
thật có lượt xem: chưa biết ba thay đổi này có giữ chân người xem hơn không.

## 1.22.0 — Kaggle kẹt: remake vẫn đọc giọng VieNeu, ngay trên Botkeep (19/12/2026)

- Lệnh mới `setup_vieneu` (console hoặc nhắn bot): cài giọng VieNeu chạy ngay trên máy Botkeep, ~600MB ổ đĩa. Từ đó
  remake giọng VieNeu mà Kaggle không dùng được (kẹt hàng chờ, hết giờ GPU, lỗi giữa chừng) vẫn đọc đúng giọng Mỹ Duyên /
  Adam… thay vì đổi sang giọng edge. Chưa gõ lệnh thì mọi thứ như cũ.
- Đọc chậm hơn Kaggle: khoảng 1 giây máy cho mỗi giây giọng, và xếp hàng sau bước tách giọng gốc, nên job dài thêm
  1–1,5 phút. RAM lúc đọc ~1,3–1,4GB; bot tự canh, không đủ RAM thì đoạn đó đọc bằng giọng edge và ghi chú rõ.
- Lệnh `vieneu_test` đọc thử một câu, báo thời gian và RAM đỉnh; `remove_vieneu` gỡ. Cài đặt mới «Giọng VieNeu đọc ngay
  trên Botkeep khi Kaggle kẹt / lỗi» (`VIENEU_LOCAL`, mặc định bật) để tắt mà không gỡ.
- Không dùng được cho giọng nhân bản, truyện bé và hoạt hình cel (hai kênh sau vẫn cần Kaggle để vẽ hình).

Vì sao: từ 05/12 hàng chờ chạy nền của Kaggle hay đứng (xem 1.21.0); mỗi lần vậy video bếp đổi giọng giữa kênh. Model
VieNeu-TTS v3 Turbo có bản Rust + ONNX Runtime CPU (https://github.com/vuisme/VieNeu-TTS-Rust, Apache-2.0) không cần
Python / PyTorch. Đo trên máy phát triển (Xeon 2,3GHz, giọng Mỹ Duyên, 5 câu = 30 giây giọng): 1 lõi 35 giây, 2 lõi 26
giây; RAM 1,2GB ở đoạn đầu, lên 1,26–1,39GB sau vài đoạn rồi đứng yên suốt phiên 150 giây giọng. CHƯA đo trên máy Botkeep thật và chưa có người nghe so với bản Kaggle:
`setup_vieneu` in số đo thật lúc cài.

Thay đổi:
- `vieneu_local.py` (mới): cài / gỡ (tải từ HuggingFace + GitHub của dự án gốc, link ghim theo commit, kiểm SHA-256, tải
  tiếp phần dở), một tiến trình `vieneu worker` nói JSON từng dòng sống trong `session()` cho cả lô đoạn, cắt đoạn dài hơn
  550 ký tự theo câu rồi nối, canh RAM (`RSS_CAP_MB` 1550) và RAM trống trước khi bật (`NEED_MB` 1450), thử lại một lần khi
  tiến trình chết, huỷ job thì giết tiến trình. Thiếu / vượt RAM ở một đoạn thì các đoạn còn lại của lô đọc bằng edge luôn
  (không nạp lại model rồi lại vượt); kết nối tải đóng sớm thì giữ phần đã tải để tải tiếp (góp ý Codex PR #58).
- Ba điều đo được quyết định cách chạy: (1) giải mã cả đoạn thì câu 55 chữ ngốn 2,45GB, phải dùng `stream`; (2) thiếu
  `codec_browser_onnx_meta.json` thì bản Rust lặng lẽ rơi về giải mã cả đoạn (2,2GB), nên file này là bắt buộc; (3) bản
  phát hành Linux của dự án gốc đòi glibc 2.43, nên bot dùng bản tự biên dịch cho glibc 2.28 (`scripts/build_vieneu.sh`,
  `vendor/`, 3,4MB nén; không nằm trong zip Botkeep, `setup_vieneu` tải riêng).
- `proc.heavy_lock()`: tách giọng gốc (`vocal_sep.remove_voice`, `offline.remove_voice_fast`) và tiến trình đọc VieNeu giữ
  chung một khoá, không chồng RAM lên nhau.
- `tts_engine.synth_clip_ex`: giọng `vieneu:<tên>` đọc trên máy trước, lỗi mới rơi về edge; cache giọng theo nguồn
  `vieneu_local`. `Remake.choose_backend` đặt tốc độ viết lời theo giọng VieNeu cả khi làm trên Botkeep; `Remake.synth` mở
  một phiên cho cả lô và đếm đoạn phải đọc bằng edge để ghi chú.
- Không gửi `vieneu_local` lên Kaggle (`kaggle_bundle.OPTIONAL`). Lệnh `status` in thêm trạng thái giọng VieNeu trên máy.
- Test: `tests/test_v1220.py` (22 ca, tiến trình đọc giả cùng giao thức; file trong `vendor/` khớp SHA-256 đã ghim).

## 1.21.0 — Kaggle kẹt: hoạt hình cel gửi link notebook để bấm Run All, truyện bé nghỉ một ngày rồi thử lại (07/12/2026)

- 🎞️ Hoạt hình cel: Kaggle không cấp máy chạy nền thì bot viết sẵn 3 truyện, lưu notebook lên Kaggle (không chạy) và gửi
  link qua Zoom / Telegram. Bạn mở link, bấm Run All, giữ tab mở khoảng 20 phút mỗi truyện. Xong video nào, notebook tự gửi
  video đó về bot, bot hẹn YouTube đúng khung giờ đã giữ. Cần ô «Link web của bot» (`PUBLIC_URL`) truy cập được từ Internet.
- Trong lúc làm tay, bot chỉ thử lại hàng chờ chạy nền của Kaggle mỗi ngày một lần; chạy được thì tự động như cũ. Chưa bấm
  sau 6 giờ thì nhắc một lần; quá 2 ngày thì bỏ các truyện chưa về và trả khung giờ.
- Cài đặt mới: «Kaggle kẹt thì làm tay» (`CEL_MANUAL`, mặc định bật) và «Số truyện mỗi lần bấm Run All» (`CEL_MANUAL_BATCH`,
  1–4, mặc định 3).
- 🧸 Truyện bé: Kaggle không cấp máy GPU (giữ chỗ 4 giờ vẫn xếp hàng, Kaggle tự huỷ phiên đang xếp hàng, hết giờ GPU tuần,
  kín phiên) không còn tính là lỗi và không dừng kênh. Bot nghỉ 1 ngày rồi mới gửi truyện mới, không gửi rồi bỏ liên tục.
  Cài đặt mới «Kaggle kẹt: bao nhiêu ngày thử lại một lần» (`KIDS_KAGGLE_RETRY_DAYS`, 1–7). Lệnh `kids_tick` để thử ngay.

05–07/12: hàng chờ chạy nền của Kaggle («Save & Run All») đứng ở Queued rồi bị huỷ, trên cả hai tài khoản, CPU lẫn GPU, gửi
bằng API, bằng công cụ dòng lệnh chính thức hay bấm tay đều vậy. Chạy trong trình soạn thảo (Edit → Run All) thì được cấp
máy ngay. API công khai của Kaggle không mở được phiên trong trình soạn thảo và không đọc được file của phiên ấy, nên cần
một người bấm, và notebook phải tự gửi kết quả về.

Thay đổi:
- `kaggle_api.push(notebook=, quick=)`: gửi notebook `.ipynb` và `kernelExecutionType: QUICK_SAVE` (chỉ lưu, đo thật 07/12:
  ~20 giây, không phiên chạy nền nào).
- `kaggle_manual.py` (mới): notebook một ô chạy kịch bản job ở tiến trình Python riêng (trình soạn thảo đã có vòng sự kiện
  Jupyter); «hộp» nhận kết quả theo lô (mã 32 byte, chỉ nhận đúng tên file của lô, hết hạn 3 ngày, ghi trên đĩa nên bot khởi
  động lại vẫn nhận tiếp); `ready()`, `collect()` giống `kaggle_worker._fetch`.
- `kaggle_job.main`: spec có `upload` thì gửi kết quả từng việc ngay khi xong (`upload_results`: video, file phụ, rồi
  `result_<k>.json` sau cùng), từng đoạn 4MB có gửi lại, 409 thì gửi tiếp từ chỗ bot đang có, 413 thì chia đôi đoạn.
- `PUT /kout/<mã>/<tên>?off=&total=` (`routes_media.py`): ghi nối `<tên>.part`, đoạn cuối đủ cỡ thì đổi tên; tối đa 1GB / file.
- `cel_auto.py`: `st["manual"]` (viết từng truyện mỗi lượt, giữ khung; đẩy notebook `rmvideo-cel-manual` bằng tài khoản kênh;
  thu từng video bằng job thường `brief.manual`); Kaggle bận và làm tay được thì `next_try` = 1 ngày; video làm tay về không
  xoá `busy_fails`. Gemini / đẩy notebook lỗi 3 lần liền thì nghỉ 1 giờ; notebook quá 1MB thì bớt truyện cuối.
  `new_brief(key=)` / `remember_done` tìm truyện của lô theo key.
- `rmvideo/app/flow/cel.py`: job có `brief.manual` chỉ thu video từ hộp rồi `finish_cel`, không gọi Gemini / Kaggle.
- `kids_auto.py`: `kaggle_busy()`, `_fail(busy=True)`: `busy_fails`, `next_try` = `KIDS_KAGGLE_RETRY_DAYS` ngày, không đụng
  `streak`; `watch_parked` ghi `busy_jobs` khi phiên giữ chỗ hết hạn lúc còn Queued hoặc Kaggle huỷ.
- `tests/test_v1210.py`.

## 1.20.0 — Hoạt hình cel: làm sẵn video nhiều ngày khi Kaggle chạy được, Kaggle treo thì chờ chứ không dừng kênh (05/12/2026)

- Kaggle chạy được thì bot làm liên tục cho mọi khung giờ trống trong 4 ngày tới (trước đây 36 giờ), hẹn sẵn trên YouTube.
  Số video hẹn sẵn là kho bù cho lúc Kaggle treo. Ô cài đặt mới «Làm sẵn video trước bao nhiêu ngày» (`CEL_AHEAD_DAYS`, 1–14).
- Kaggle không cấp máy thì không còn tính là lỗi: bot thử lại sau 30 phút, 1, 2 rồi 3 giờ một lần, không dừng kênh, không
  bắt gõ `cel_resume`. Báo admin lần đầu kèm số video còn trong kho, và báo lại khi kho đã hết.
- Lệnh `cel` và mục 🎞️ trên web hiện «Kho video»: còn bao nhiêu video đã hẹn, tới giờ nào.

Chiều 05/12 (job #57): Kaggle không cấp máy cho phiên nào gửi qua API từ khoảng 13:20 giờ Việt Nam, trên cả hai tài khoản
quetrai và traique, CPU lẫn GPU, kể cả notebook một dòng gửi bằng công cụ dòng lệnh chính thức `kaggle kernels push`
(xếp hàng 10–30 phút, không log, không file đầu ra). Phiên cel bỏ sau 35 phút chờ, ba lần như vậy là kênh tự dừng.

Thay đổi:
- `cel_auto.py`: `ahead_days()` / `horizon_secs()` theo `CEL_AHEAD_DAYS` (mặc định 4, chặn 1–14); `free_slots` duyệt đủ số ngày
  thay vì 3 ngày cố định. `kaggle_busy()` nhận «chờ máy quá», «đang chờ máy» (quá giờ job lúc còn chờ), «session count»,
  «kín N phiên»; `_fail(busy=True)`: `busy_fails` + `next_try` = 30 × 2^(n−1) phút, tối đa 3 giờ, không đụng `streak` /
  `net_fails`, không dừng; lỗi mạng vẫn xếp lỗi mạng. Làm xong một video, `cel_resume` hay tự chạy lại đều xoá `busy_fails`.
  `stock()` / `stock_text()`: video đã hẹn ở tương lai.
- `rmvideo/app/settings.py`, `config.py`, `.env.example`: `CEL_AHEAD_DAYS`.
- `tests/test_cel_auto.py`: 4 / 14 ngày ra 8 / 28 khung; Kaggle bận lùi 30/60/120/180 phút, không dừng, báo admin lần đầu và
  khi hết kho; lỗi mạng thắng Kaggle bận; làm xong xoá đếm.

## 1.19.0 — Hoạt hình cel: giọng kể có biểu cảm (thở dài, cười, hắng giọng), lời kể tự nhiên hơn, đạo cụ đúng tư thế (05/12/2026)

- Giọng kể mới (Chatterbox Turbo): đọc có nhấn nhá và có tiếng thở dài, cười khẽ, cười, hắng giọng, ho… đúng chỗ Gemini đánh
  dấu trong lời. Vẫn giữ chất giọng nhân vật (Dale trầm, Maya nữ). Mỗi câu có máy nghe kiểm lại, đọc lệch thì đọc lại.
  Không nạp được giọng mới thì tự đọc giọng cũ (Kokoro), video vẫn ra. Cài đặt mới «Máy đọc giọng kể» (`CEL_TTS`).
- Lời kể bớt «máy»: Gemini phải trộn câu ngắn / câu dài, có câu trích lời nhân vật, nói như người Mỹ nói, cảnh chuyển chỗ thì
  phải nói rõ, kẻ xấu phải mất thêm gì đó và người xem phải nghe vì sao hắn chịu thua. Câu mở không còn chép câu mẫu.
- Nghỉ giữa câu theo nhịp (lâu hơn sau câu hỏi, câu chốt ngắn, trước câu cuối) thay vì đều nhau như đọc danh sách.
- Nghe điện thoại thì cầm điện thoại (trước đây áp lá thư lên tai); lau trán / suy nghĩ thì tay không, lá thư không còn che mặt.
- Âm lượng đúng −14 LUFS (job #56 ra −15,7, nhỏ hơn video khác); phụ đề đặt cao hơn để không lẫn vào tên kênh / tiêu đề Shorts.

Xem video job #56 (1.18.4, «My landlord raised my rent $400 on Tuesday», 56 s) như người Mỹ (máy nghe chép lại lời đúng
100 %, đọc từng khung 1 giây):
- Lời: 20 câu đều 5–9 từ, câu nào cũng «I did X.», không câu trích nào → nghe như máy đọc danh sách. Câu không giống người Mỹ
  nói («He laughed one dry ha», «tapped his paper on my door frame», «opened my PDF lease», «on my office computer»). Cao trào
  hẫng: «my phone buzzed» rồi bỗng ngồi trong văn phòng Haskett. Không nói vì sao Haskett chịu thua, hắn không mất gì thêm;
  chi tiết «còn $300» cài từ đầu không dùng lại. Câu mở chép gần nguyên câu mẫu trong lời nhắc.
- Hình: Dale / Haskett có đạo cụ cố định (lá thư) → «my phone buzzed» (phone_ear) áp lá thư lên tai, «wiped his forehead»
  (facepalm) đè lá thư lên mặt, cận cảnh 2,6 s / 13 s lá thư che miệng / mắt. Đo bằng mặt nạ (đầu ∩ đạo cụ / đầu): lá thư che
  32 % mặt ở facepalm, 21 % think, 16 % phone_ear.
- Tiếng: −15,7 LUFS tích hợp (loudnorm một lượt hụt), đỉnh −3,7 dBTP. Phụ đề mép dưới cách đáy 380 px (~77 % chiều cao),
  sát vùng tên kênh + tiêu đề Shorts phủ lên.

Thay đổi:
- `rmvideo/cel/tts.py`: engine `chatterbox` (mặc định) — Chatterbox Turbo (Resemble AI, MIT, 350M, `ResembleAI/chatterbox-turbo`,
  chỉ tải tệp bản Turbo ~3 GB) chạy CPU. Giọng: `reference()` cho Kokoro đọc `REF_TEXT` (~14 s) bằng giọng của người kể rồi
  Chatterbox bắt chước (`prepare_conditionals`). `best_take`: mỗi câu đọc tới `TRIES` 3 lần với hạt giống khác nhau, máy nghe
  faster-whisper base.en (`heard`) chép lại, `match` so chữ (difflib, bỏ số / thẻ / dấu câu — máy nghe viết «$400» khi lời là
  «four hundred dollars») × `dur_ok` (thời lượng hợp số chữ); ≥ `MATCH_OK` 0,75 thì dừng, không thì lấy lần khớp nhất; dưới
  `MATCH_MIN` 0,5 thì câu đó đọc Kokoro. Không nạp được Chatterbox (thiếu gói, tải model hỏng) thì cả truyện đọc Kokoro,
  `stats["fallback"]` thành ghi chú job. Vá lỗi «expected scalar type Double but found Float» của chatterbox-tts 0.1.7 với
  librosa / numpy mới (chuẩn độ to của mẫu trả float64). `CEL_SPEED` cho Chatterbox: co giãn thời gian (librosa). `release()`
  bỏ model khỏi bộ nhớ trước khi tách tiến trình dựng hình.
- `rmvideo/cel/vtags.py` (mới): thẻ `[sigh] [chuckle] [laugh] [gasp] [groan] [clear throat] [cough]`, tối đa 4 mỗi truyện;
  `spoken()` bỏ thẻ cho phụ đề, đếm từ, bộ kiểm, Kokoro.
- `rmvideo/cel/story.py`: lời nhắc — câu mở lấy mẫu từ cửa KHÁC (`HOOK_EXAMPLES`, `hook_example`), «payback phải làm kẻ xấu
  mất thêm và người xem nghe vì sao hắn chịu thua», RHYTHM, trích lời, «câu người Mỹ nói thật», chỗ / thời gian rõ, thẻ giọng;
  biên tập viên soát thêm nhảy chỗ / thời gian, thiếu lý do chịu thua, kẻ xấu không mất gì, câu không giống người Mỹ nói, nhịp
  phẳng; người dựng cảnh khớp mặt với thẻ (sigh → mệt / giận, chuckle → cười). Bộ kiểm: thẻ lạ, > 1 thẻ / câu, thẻ ở câu 1,
  > 4 thẻ, viết tiếng thành chữ («*sighs*») là lỗi; `rhythm_problems` (≥ 2 câu ≤ 4 từ, ≥ 2 câu ≥ 9 từ, không 4 câu liền dài
  bằng nhau ± 1, có câu trích, thẻ không ở hai câu liền) là lỗi nhỏ — Gemini được xin sửa, còn sót vẫn nhận. Câu 2–12 từ (cũ
  3–12). `tails()`: nghỉ sau câu 0,25 s, 0,45 s sau câu bỏ lửng, 0,40 s sau câu hỏi / câu ≤ 4 từ / trước câu cuối, câu cuối
  0,25 s. Ước lượng thời lượng tính cả thẻ. Truyện mẫu có 2 thẻ + 3 câu trích.
- `rmvideo/cel/cast/human.py` + `shot.py`: mỗi nhân vật có đủ biến thể đạo cụ (`prop_letter`, `prop_phone`, `prop_coffee`,
  `prop_none`); `prop_for(tư thế)`: phone_ear → điện thoại, facepalm / think → tay không, còn lại đạo cụ riêng; đổi khi tay đã
  chuyển được nửa đường (`pose_name_at`). Lá thư che mặt: 32 / 21 / 16 % → dưới 5 %.
- `rmvideo/cel/job.py`: chuẩn âm lượng hai lượt (`normalize_track`: đo → cộng đúng dB + chặn đỉnh −1 dBFS → đo lại, lệch > 0,4
  dB thì bù), tiếng job #56 đo lại: −14,2 LUFS stereo. Đo hỏng thì loudnorm một lượt như cũ.
- `rmvideo/cel/__init__.py`: `SUB_BOTTOM` 380 → 500 (đáy chữ ~1420 px, ~74 % chiều cao).
- `kaggle_worker.PIP_CBX`: `chatterbox-tts==0.1.7 --no-deps` (gói ghim torch 2.6 / transformers 5.2 / gradio — dùng torch có
  sẵn của Kaggle) + `transformers>=5.2`, librosa, s3tokenizer, diffusers, resemble-perth, conformer, pyloudnorm, omegaconf,
  einops, faster-whisper; nối sau phần Kokoro bằng «;» nên hỏng phần này Kokoro vẫn cài. `cel_spec(tts=…)`, `CEL_TTS`
  (chatterbox | kokoro), `cel_auto.tts()`.
- Test mới `tests/test_cel_voice.py` (thẻ, luật thẻ, nhịp job #56 bị bắt / truyện mẫu đạt, nghỉ theo nhịp, phụ đề không hiện
  thẻ, lời nhắc mới, so chữ, đọc lại tới khi máy nghe khớp, lùi về Kokoro, đạo cụ theo tư thế, đạo cụ không che mặt, âm lượng
  hai lượt ±0,6 LU, vị trí phụ đề); `tests/test_cel.py`, `tests/test_cel_write.py` theo giới hạn câu mới / truyện mẫu mới.
- Dựng thử trọn truyện mẫu (22 câu, 2 thẻ, 3 câu trích) bằng mã mới trên máy 4 nhân (Python 3.13, torch 2.15 CPU, đang chạy
  thêm test cùng lúc): giọng 325 s cho 62 s lời (đọc lại 1 lần, khớp thấp nhất 0,86, không câu nào phải đọc Kokoro), dựng
  1965 khung 600 s, video 66,3 s, 97,7 % khung động, 24,4 đổi / 10 s, ĐẠT; −14,2 LUFS, đỉnh −1,8 dBTP. Máy nghe small.en
  chép lại đúng cả 22 câu. Chatterbox cài + nạp được với torch / transformers mới nhất (35 s nạp, ~3 giây máy / giây tiếng khi
  máy rảnh).

**Cần làm khi cập nhật lên Botkeep**: không. Mặc định dùng giọng mới; muốn giọng cũ thì chọn «Kokoro» ở «Máy đọc giọng kể».
Gõ `cel_now` để thử: job đầu tải thêm ~3 GB model giọng trên Kaggle, mỗi video lâu hơn trước khoảng 4–6 phút.

## 1.18.4 — Hoạt hình cel: phụ đề khớp giọng, máy đẩy / kéo luôn chuyển động, không bỏ video vì hụt chỉ số nhịp hình (05/12/2026)

- Sửa phụ đề trễ dần so với giọng: video job #53 (58 s) tới cuối thì phụ đề chậm giọng khoảng 15 giây. Giờ phụ đề mỗi câu
  nằm gọn trong lúc đọc câu đó.
- Sửa phụ đề tràn ra ngoài hai mép khung («employment was terminated»): thẻ quá rộng tách đôi, từ quá dài thu chữ cho vừa.
- Cảnh máy đẩy vào / kéo ra giờ trôi ngang nhẹ, hình luôn chuyển động (trước đây cảnh rộng gần như đứng yên).
- Video đã dựng xong không còn bị bỏ chỉ vì nhịp hình hụt mục tiêu (job #53: 89 % khung chuyển động, mục tiêu 90 %); chỉ ghi
  chú. Video đơ thật (dưới 75 %) vẫn bị bỏ.

Log 04/12 23:32 (1.18.3 trên Botkeep), job #53 «Dale vs Mr. Haskett»: lần đầu đi trọn đường. Gemini 3.5 flash-lite viết xong
(503 nhiều lần, tự thử lại được); lời lượt 3 đạt; biên tập viên giữ bản nháp (bản sửa thêm lỗi câu kết); cảnh lượt 3 đạt.
Kaggle CPU tài khoản cel: Kokoro 0.9.4 cài + đọc 19 câu trong 81 s (sửa của 1.18.2 chạy đúng), dựng 1755 khung trong 683 s,
rồi «video không đạt kiểm: chỉ 89% khung có chuyển động (cần ≥ 90%)» — video 58,5 s, 14,9 đổi / 10 s bị bỏ sau 18,6 phút.

Đo trên video thật của job #53 (tải `output.mp4` / `report.json` / `story.json` từ phiên Kaggle):
- 193 / 1754 cặp khung «đứng yên» (chênh < 1/255): 161 nằm ở 4 cảnh máy đẩy / kéo — cảnh 1 (cận, đẩy) 31/101, cảnh 3 (cận,
  đẩy) 45/119, cảnh 12 (rộng, đẩy) 54/67, cảnh 19 (cận, kéo) 31/85. Cảnh máy lia (drift) gần như 0. Đẩy chỉ có zoom (rộng
  0,96 → 1,04 không trôi ngang; cận trôi 10 điểm ảnh) nên đổi dưới 1 điểm ảnh mỗi khung; hạt phim (3/255) bị bản nén mất; nhân
  vật đang giữ tư thế giữa hai nhịp.
- Phụ đề: `split_words` tách «Mr.», «a.m.» thành thẻ riêng; `cards_for` kéo thẻ ngắn tới `SUB_MIN` 1,1 s rồi DỒN mọi thẻ sau
  (lời ~3 từ / giây → thẻ 3 từ ~1 s) → mỗi câu trễ thêm ~1,3 s, câu cuối (55,7 s) có thẻ ở 72–77 s, sau khi video hết; 63 / 67
  thẻ tràn sang câu sau. `safe_violations` đã báo 2 thẻ rộng 1196 / 1046 px (khung 1080) trong notes nhưng không ai sửa.

Thay đổi:
- `rmvideo/cel/story.py` `_camera`: máy đẩy / kéo trôi ngang đều `PUSH_SPEED` (cận 15, trung 25, rộng 30 điểm ảnh thế giới /
  giây ≈ 1 điểm ảnh màn hình mỗi khung), cân hai bên tâm, trần `PUSH_MAX` = quãng trôi của máy lia cùng cỡ (72 / 120 / 100) nên
  không lộ mép bối cảnh xa hơn máy lia (lớp nền rộng hơn khung 160–210 điểm ảnh mỗi bên). Dựng lại 4 cảnh của job #53: cảnh 1
  69 → 99 %, cảnh 3 56 → 97,5 %, cảnh 12 11 → 100 %, cảnh 19 58 → 100 %; khung đầu / cuối vẫn đúng bố cục.
- `rmvideo/cel/subtitle.py`: `cards_for` chia thời gian TRONG cửa sổ của câu (đầu câu → đầu câu sau; câu cuối → hết video,
  `job.py` truyền `end`): đủ chỗ thì thẻ ≥ `SUB_MIN`; không đủ thì gộp thẻ liền kề còn vừa bề rộng (`_merge`), rồi chia theo ký
  tự với sàn min(`SUB_MIN`, cửa sổ / số thẻ) (`_spread`). Viết tắt (`_ABBR`: Mr., Mrs., Dr., a.m., p.m., U.S. …) không cắt thẻ.
  Từ lẻ cuối câu gộp về thẻ trước (tới 4 từ) nếu vừa. Thẻ rộng hơn `SUB_FIT` (1080 − 2 × 90) tách đôi (`_fit`); một từ vẫn quá
  rộng thì `Subtitler` thu chữ từng 2 px tới `SUB_SIZE_MIN` 56. `safe_violations` báo thẻ «nháy» < `SUB_FLASH` 0,5 s thay vì <
  1,1 s. Job #53 dựng lại phụ đề: trễ đầu câu 0 s (cũ 15,1 s), 0 thẻ tràn câu sau (cũ 63), thẻ ngắn nhất 0,76 s, không vượt lề.
- `rmvideo/cel/job.py` `qa`: trả (số đo, lỗi, cảnh báo). % khung động < 90 % và đổi / 10 s < 10 là cảnh báo (ghi vào notes
  «nhịp hình dưới mục tiêu: …», `report.json` `warnings`, tin Telegram của job); chỉ dưới `MOTION_HARD` 75 % / `CHANGES_HARD` 5
  (khung đơ, dựng hỏng) mới bỏ video. Thời lượng, cỡ khung, thiếu tiếng vẫn là lỗi.
- Test mới `tests/test_cel_motion.py`: máy đẩy / kéo ≥ 0,9 điểm ảnh màn hình mỗi khung và không trôi xa hơn máy lia; số đo job
  #53 (89 %, 14,9) là cảnh báo, khung đơ là lỗi; phụ đề tách thẻ rộng, thu từ dài; 19 câu đọc nhanh có «Mr.» / «a.m.» không
  trễ, không tràn câu sau, không nháy. `tests/test_cel.py`: thẻ được ngắn hơn `SUB_MIN` khi câu đọc nhanh (giới hạn mới
  `SUB_FLASH`), không tràn sang câu sau.

**Cần làm khi cập nhật lên Botkeep**: không. Gõ `cel_now` để thử.

## 1.18.3 — Hoạt hình cel: giữ lượt viết tốt nhất, không bỏ truyện vì lượt viết lại tệ hơn (04/12/2026)

- Sửa truyện hoạt hình bị bỏ dù đã có bản dùng được (job #52): Gemini viết lại tối đa 3 lượt, giờ bot lấy lượt ít lỗi nhất
  thay vì chỉ xét lượt cuối.
- Lượt viết lại gặp lỗi Gemini (503 quá tải…) thì dùng bản tốt nhất đã có, không bỏ truyện.
- Câu kết không gọi lại câu đầu giờ là lỗi nhỏ: bot vẫn xin sửa, sửa không được thì vẫn làm video.

Log 04/12 22:37 (1.18.2 trên Botkeep), job #52 «Maya vs Brenda — the store returns counter», chết sau 13 giây, chưa tới Kaggle:
- Lượt 1: 15 câu (cần 18–34) + 4 câu 13–15 từ. Lượt 2: 21 câu, chỉ còn câu 21 dài 13 từ — lỗi nhỏ (`is_minor`, lệch ≤
  `LINE_SLACK`), đã nhận được. Bot vẫn xin sửa (đúng: còn lỗi), lượt 3 rút câu 21 lại nhưng mất chữ gọi lại câu 1 → «the last
  line must echo the first line's words (loop ending)». `_accept` chỉ xét lượt cuối nên ném «lời kể cel không đạt sau viết lại».

Viết truyện (`rmvideo/cel/story.py`):
- `_turns` trả bản tốt nhất: ít lỗi thật (không `is_minor`) nhất, rồi ít lỗi nhất, hoà thì giữ lượt trước; log «dùng bản lượt
  N … các lượt sau không tốt hơn». Áp cho cả bước viết lời lẫn bước dựng cảnh. Bản tốt nhất còn lỗi thật thì vẫn báo lỗi như cũ.
- `_turns`: lượt viết lại mà `_ask` lỗi (mọi model đều 503, JSON hỏng) thì dừng, dùng bản tốt nhất đã có; lượt đầu lỗi thì
  vẫn ném lỗi gọi như cũ.
- `is_minor`: thêm «the last line must echo the first line's words». Bộ kiểm vẫn báo nên Gemini vẫn được xin sửa; job Kaggle
  (lọc `is_minor`) không từ chối lại.
- Test (`tests/test_cel_write.py`): dựng lại job #52 (lượt 2 chỉ lỗi nhỏ, lượt 3 lỗi thật → nhận lượt 2); 503 ở lượt viết lại;
  câu kết không gọi lại là lỗi nhỏ. Cả 3 test đỏ trên mã 1.18.2.

Kokoro (1.18.2) chưa được thử thật vì job #52 chưa tới Kaggle.

**Cần làm khi cập nhật lên Botkeep**: không. Sau khi cập nhật gõ `cel_now` để thử trọn một truyện (gồm đọc giọng Kokoro).

## 1.18.2 — Kokoro cài được trên Kaggle Python 3.13: video hoạt hình đọc được giọng (04/12/2026)

- Sửa job hoạt hình chết trên Kaggle «No module named 'kokoro'» (job #51): Kaggle đã lên Python 3.13 mà Kokoro bản mới ghi
  chỉ hỗ trợ dưới 3.13, nên pip lùi về bản cũ rồi cài hỏng. Giờ cài đúng bản Kokoro mới, chạy được trên 3.13.
- Khi việc cài gói trên Kaggle hỏng, lời báo lỗi của job nêu luôn lý do pip (trước đây chỉ có trong log Kaggle).

Log 04/12 21:40 (1.18.1 trên Botkeep): bot khởi động, Gemini 3.5 flash-lite viết xong truyện (503 vài lần, tự thử lại được),
biên tập viên giữ tiêu đề nháp khi tiêu đề mới dài 13 từ, cảnh 7 tiếng hiệu ứng tự bớt còn 5 — các sửa của 1.18.1 chạy đúng.
Kaggle chạy 5 phút rồi trả «Kokoro lỗi: No module named 'kokoro'».

Nguyên nhân (đọc log phiên `quetrai/rmvideo-cel`, dựng lại trên Python 3.13 sạch):
- `kokoro` 0.8.1–0.9.4 và `misaki` 0.9.4 khai báo `Requires-Python <3.13,>=3.10`. Kaggle giờ chạy 3.13
  (`/usr/local/lib/python3.13/dist-packages`), nên `pip install kokoro` chọn kokoro 0.7.x (khai báo `>=3.7`) — bản này ghim
  `numpy==1.26.4` và `misaki` cũ, kéo `spacy` → `thinc` → `blis` đời không có bánh xe cp313, phải tự biên dịch:
  «Cython.Compiler.Errors.CompileError: blis/py.pyx» → «Failed to build 'spacy'». Lệnh cài chạy `-q` và kết quả chỉ in vào log
  notebook, job đi tiếp rồi chết ở bước đọc giọng.
- Kokoro 0.9.4 thực ra chạy được trên 3.13: cài `--no-deps --ignore-requires-python`, gói phụ thuộc cài thường (spacy 3.8.18,
  thinc 8.3.14, blis 1.3.4 đều có bánh xe cp313, numpy 2.x giữ nguyên) mất 9 giây; `rmvideo.cel.tts.synth_lines` đọc 2 câu bằng
  `am_michael` (3,6 s và 2,2 s, RMS ~0,045), misaki tự tải `en_core_web_sm` 3.8.0 như cũ.

Thay đổi:
- `kaggle_worker.PIP_CEL`: `pip install -q --no-deps --ignore-requires-python kokoro==0.9.4 misaki==0.9.4 && pip install -q
  loguru addict regex espeakng-loader num2words phonemizer-fork spacy huggingface_hub transformers soundfile`. Ghim 0.9.4 (bản
  mới nhất, 04/2025) để bản sau đổi phụ thuộc không làm hỏng âm thầm; chỉ hai gói này bỏ qua trần Python, gói phụ thuộc pip vẫn
  chọn bản hợp 3.13; torch / numpy / transformers có sẵn trên Kaggle thì để nguyên.
- `kaggle_worker.kernel_text`: lệnh pip đầu notebook lỗi thì ghi đuôi stderr vào biến môi trường `RM_PIP_ERR`.
- `rmvideo.cel.job`: thiếu gói khi đọc giọng (`ImportError`) thì lỗi job thêm dòng «ERROR» cuối của pip
  (`pip_error()`), ví dụ «Kokoro lỗi: No module named 'kokoro' — cài gói trên Kaggle hỏng: ERROR: Failed to build 'spacy' …».
- Test (`tests/test_cel_kaggle_env.py`): `PIP_CEL` ghim kokoro / misaki bỏ qua trần Python và đủ gói phụ thuộc của kokoro +
  misaki[en]; đoạn notebook thật ghi `RM_PIP_ERR` khi pip lỗi, để trống khi pip xanh; job báo lỗi pip khi thiếu kokoro.

**Cần làm khi cập nhật lên Botkeep**: không. Phiên Kaggle hỏng của job #51 chỉ tốn giờ CPU, không tốn giờ GPU.

## 1.18.1 — Hoạt hình cel chạy được trên Kaggle; Gemini mặc định 3.5 flash-lite thay Hydrogen; biên tập viên giữ phần tốt (04/12/2026)

- Sửa job hoạt hình chết trên Kaggle «No module named 'yt_dlp'» (job #50): phiên cel chỉ cài Kokoro, không cần gói của kênh bếp.
- Model Gemini mặc định cho truyện bé và hoạt hình: gemini-3.5-flash-lite (free ~500 lượt/ngày) thay gemini-4-hydrogen (503
  quá tải liên tục). Quá tải thì sang gemini-3.1-flash-lite, gemini-3.6-flash.
- Biên tập viên: tiêu đề mới quá dài thì vẫn nhận lời đã sửa (giữ tiêu đề nháp); lời sửa còn câu quá dài thì sửa lại một lượt.
- Gemini gắn tiếng hiệu ứng cho quá 5 cảnh thì bot tự giữ 5 tiếng rải đều, không bắt viết lại cả phần cảnh.
- Lỗi token Kaggle 401 nêu đúng ô cần sửa (`CEL_KAGGLE_API_TOKEN` với kênh hoạt hình).

Log 04/12 (1.18.0 trên Botkeep):
- Job #50: Gemini viết xong, Kaggle chờ máy 6 phút rồi chết ở `kaggle_job.run_one` → `import core_video` →
  `rmvideo/media/fetch.py` → `import yt_dlp`. Phiên cel chỉ `pip install kokoro soundfile` (`PIP_CEL`); nhánh cel nằm SAU lệnh
  nạp `core_video`. Giờ `run_one` rẽ sang `rmvideo.cel.job` trước mọi lệnh nạp của kênh bếp. Test mới
  (`tests/test_cel_kaggle_env.py`) chạy `run_one` kind=cel trong tiến trình riêng, chặn `yt_dlp` / `edge_tts` / `core_video` /
  `kokoro` như phiên Kaggle thật.
- Job #49: `SaveKernel` trả 401 bằng token kênh hoạt hình nhưng lời báo bảo dán vào `KAGGLE_API_TOKEN`. `kaggle_api.token_key()`
  / `token_label()` theo hồ sơ đang dùng. Job #50 gửi được bằng cùng tài khoản 15 phút sau.
- gemini-4-hydrogen báo `503 UNAVAILABLE … high demand` ở cả bước biên tập lẫn bước viết lời.
- Biên tập viên bị bỏ cả bản sửa: job #49 vì 3 tiêu đề > 12 từ, job #50 vì câu 13–15 từ. Bước dựng cảnh phải viết lại cả 18–26
  cảnh chỉ vì 7 / 9 tiếng hiệu ứng (lẫn với lỗi thật: 5 bối cảnh, ít phản ứng).

Viết truyện (`rmvideo/cel/story.py`):
- `edit_lines`: lỗi tiêu đề (`_TITLE_ERR`) → thay bằng tiêu đề nháp (đã qua bộ kiểm) rồi kiểm lại lời. Bản sửa còn lỗi → gửi lại
  biên tập viên một lượt (`EDIT_TURNS` = 2) kèm «PREVIOUS ATTEMPT» + lỗi; vẫn không đạt mới giữ bản nháp. `edit_notes` lấy nhận
  xét của lượt đầu. Lời nhắc biên tập thêm bước 5: đếm từ từng câu / tiêu đề, câu dài thì tách đôi.
- `trim_sfx()`: quá `SFX_MAX` tiếng thì giữ `SFX_MAX` tiếng rải đều (luôn gồm tiếng đầu và cuối), log cảnh bị bỏ tiếng. Bộ kiểm
  `shot_problems` vẫn giữ luật (job Kaggle kiểm lại).

Model Gemini:
- `KIDS_GEMINI_MODEL` mặc định `gemini-3.5-flash-lite` (`CEL_GEMINI_MODEL` trống dùng ô này). Theo các trang tổng hợp hạn mức
  (Google không công bố chính thức, mỗi dự án mỗi khác): 3.5 flash-lite ~15 lượt/phút, ~500 lượt/ngày; 3.8 flash ~5 lượt/phút,
  ~20 lượt/ngày — không đủ cho truyện bé + hoạt hình mỗi ngày, nên chỉ nên đặt riêng cho `CEL_GEMINI_MODEL` nếu muốn thử.
- `flow/cel.models()` thêm `GEMINI_FALLBACK_MODELS` sau ba ô model (các ô mặc định giờ trùng nhau, trước đây quá tải là hết đường).
- `writer.GeminiBackend`: model nháp và model sửa trùng nhau thì quá tải sang model dự phòng chung đầu tiên còn rảnh.

CI (`.github/workflows/test.yml`):
- Gộp PR vào nhánh chính: nếu cây mã bản gộp giống hệt đầu PR và PR đã test xanh thì bỏ qua lượt test thứ hai, đóng zip
  Botkeep ngay. Lượt #241 (04/12) chạy lại đúng mã PR #49 đã xanh và bị huỷ sau 25 phút vì máy chủ apt tải ffmpeg 45 kB/s,
  chặn zip dù mã không đổi. Đẩy thẳng, mã khác đầu PR, hay lỗi gọi API GitHub thì vẫn test đầy đủ như cũ.

**Cần làm khi cập nhật lên Botkeep**: không bắt buộc. Nếu từng tự gõ `gemini-4-hydrogen` vào ô «Model Gemini viết nháp truyện
bé» (`KIDS_GEMINI_MODEL`) hoặc «Model Gemini viết truyện hoạt hình» (`CEL_GEMINI_MODEL`) trên web thì giá trị đã lưu vẫn thắng
mặc định mới: gõ `-` vào ô đó rồi Lưu để về mặc định.

## 1.18.0 — Hoạt hình cel: viết lời → biên tập → dựng cảnh, lọc «giọng AI», tiếng hiệu ứng (04/12/2026)

- Truyện cel viết theo **3 bước Gemini** thay vì một lượt làm tất cả: viết lời (kèm dàn ý), biên tập viên đọc lại như
  người xem lần đầu rồi sửa, dựng cảnh cho lời đã chốt. Mỗi bước có schema nhỏ và bộ kiểm riêng, viết lại tối đa 2 lượt.
- Lời nhắc có **luật kể chuyện**: giữa hai câu liền nhau phải chèn được «but / so», con số cụ thể, cú lật ở khoảng giữa,
  cài chi tiết sớm rồi trả ở cuối, câu kết không giảng đạo lý.
- Bộ kiểm bắt **cụm «giọng AI»** tiếng Anh («little did I know», «fast forward», «moreover», «moral of the story»…).
- **Tiếng hiệu ứng** tổng hợp bằng mã (ding, stamp, thud, pop, paper, cash; «vút» khi lia nhanh): tối đa 5 cảnh, vang đúng
  nhịp đổi tư thế, nằm dưới giọng 6 dB. Tắt bằng `CEL_SFX=0`.

Ý mượn từ repo stickman-video-studio (MIT). Job #48 cho thấy một lượt Gemini làm cả lời lẫn 18–34 cảnh (mark, tư thế, nét mặt,
nhịp) quá tải: lượt 1 trả 0 câu kể với 27 lỗi, schema lồng nhau bị chê «too many states».

Viết truyện (`rmvideo/cel/story.py`):
- `write_lines` → `edit_lines` → `write_shots`; `write()` giữ nguyên chữ ký nên `flow/cel` không đổi. Cửa, người kể, kẻ xấu
  lấy thẳng từ đề, Gemini không phải chép lại.
- Bước viết lời chỉ thấy tên + mô tả bối cảnh (`places_text`) để truyện xảy ra ở nơi vẽ được; không thấy mark / tư thế.
- Biên tập viên không bao giờ làm hỏng truyện: lỗi gọi Gemini, trả rỗng, bản sửa không qua bộ kiểm lời hoặc thêm lỗi nhỏ
  so với bản nháp → giữ bản nháp. Vấn đề biên tập viên tìm thấy ghi vào `edit_notes` (story.json, report.json).
- Bước dựng cảnh: danh sách câu đánh số kèm dấu «[2 beats]» cho câu ≥ 7 từ; schema chỉ còn mảng cảnh.
- `problems()` = `line_problems()` + `shot_problems()`; job Kaggle vẫn kiểm lại cả kịch bản trước khi dựng.
- `AI_TELLS`: một cụm còn sót sau lượt viết lại cuối tính là lỗi nhỏ (`is_minor`), không bỏ cả truyện. «turns out» cố ý không
  bị cấm (cách nói tự nhiên, tiêu đề cũng dùng).

Tiếng hiệu ứng (`rmvideo/cel/sfx.py`, chạy trên Kaggle):
- 7 tiếng tổng hợp bằng NumPy, không tệp tải về (không dùng bộ tiếng myinstants của stickman vì bản quyền không rõ).
- Mỗi cảnh có trường `sfx` (mặc định `none`; kịch bản cũ không có trường này vẫn đạt). Bộ kiểm: tên phải có trong kho, tối đa
  `SFX_MAX` = 5 cảnh có tiếng.
- Tiếng vang ở nhịp (beat) đầu của cảnh, cùng mốc `build_shots` dùng để đổi tư thế / nét mặt, nên lệch hình ≤ 1 khung.
- Mức: RMS bằng 0,5 × RMS giọng (−6 dB như kế hoạch), × 0,7 nếu lúc đó đang có lời; chặn đỉnh trước khi chuẩn −14 LUFS.
- Cài đặt `CEL_SFX` (mặc định bật) → `cel_spec(sfx=…)` → `job.run_sync`. `report.json` có `sfx` (giây, tên, cảnh, có duck không).

## 1.17.2 — Gemini nhận khuôn truyện hoạt hình; ffmpeg tự kiểm tra quá giờ báo rõ, thử lại (04/12/2026)

Job #48 (04/12 06:01, sau khi 1.17.1 hết lỗi 404): Gemini từ chối schema truyện cel `400 INVALID_ARGUMENT «The specified schema
produces a constraint that has too many states for serving»` rồi bot lùi về JSON thường (không ràng buộc enum, dễ phải viết
lại). Schema có 18–34 cảnh, mỗi cảnh 1–3 nhân vật + 1–4 nhịp đều mang enum; mảng có giới hạn độ dài bị nhân bản theo từng độ dài.
- `story.gemini_schema()` bỏ `minItems` / `maxItems` / `minimum` / `maximum` (`writer.gemini_schema(drop=…)`); giữ mọi enum.
  Số câu, số cảnh, số nhân vật mỗi cảnh vẫn do bộ kiểm bằng mã và lời nhắc lo. Truyện bé không đổi.
- Đối tượng lồng (cảnh, nhân vật, nhịp) có `propertyOrdering` theo đúng thứ tự viết (bối cảnh → cỡ cảnh → máy → nhân vật → nhịp).
- Lời nhắc có sẵn **hình dạng JSON** (đúng tên khoá): ở JSON thường Gemini không thấy schema, lượt 1 của #48 trả 0 câu kể.
- Câu 1 «có con số / ngày» nhận cả số viết bằng chữ, tháng, thứ, ngày lễ (#48 lượt 3: «Ninety-four dollars in pies» bị báo thiếu).
- Sau lượt viết lại cuối, nếu chỉ còn câu lệch độ dài ≤ 2 từ (`LINE_SLACK`) thì nhận truyện, ghi lỗi nhỏ vào log và `minor`
  (#48 bị bỏ cả truyện sau 3 lượt chỉ vì một câu 13 / 12 từ).

ffmpeg:

04/12 05:01 trên Botkeep, bài tự kiểm ffmpeg (1 giây video thử) chạy quá 120 giây hai lần liền — lúc khởi động và trong
`health` — dù tối trước qua trong vài giây và mã ffmpeg không đổi từ 1.13.0 (máy chủ bot quá tải hoặc ffmpeg treo). Lỗi văng
`TimeoutExpired` thô ra log («Task exception was never retrieved», nguyên câu lệnh ffmpeg) và `health` báo nhầm «thiếu bộ lọc».
- `ff.selftest_sync`: quá giờ trả lỗi có dấu `SELFTEST_SLOW` + tải CPU, RAM; không văng ngoại lệ.
- Lúc khởi động: quá giờ thì cảnh báo và thử lại một lần sau 5 phút (`main.SELFTEST_RETRY`); vẫn quá giờ mới báo lỗi.
- `health`: «❌ ffmpeg: quá giờ — 1 giây video thử chạy quá 120 giây (… tải CPU …)» thay vì «thiếu/khác bộ lọc» + câu lệnh.

## 1.17.1 — Sửa: Gemini từ chối mọi lượt viết truyện hoạt hình cel (03/12/2026)

Job #47 (03/12 22:05): `gemini-4-hydrogen` quá tải (503), rồi `gemini-3.5-flash-lite` và model mặc định đều báo
`404 NOT_FOUND «Requested entity was not found»` dù `health` báo Gemini chạy được. Nguyên nhân: `writer.gemini_schema` (dùng
chung với truyện bé) luôn ghi `propertyOrdering` của truyện bé (`hook`, `answer_vi`, `scenes`…) — schema truyện cel không có
các trường ấy nên Gemini từ chối yêu cầu. `health` gọi không kèm schema nên không thấy.
- `writer.gemini_schema(schema, order=KIDS_ORDER)`: thứ tự chỉ gồm trường có trong schema (truyện bé giữ nguyên thứ tự cũ).
- `rmvideo/cel/story.gemini_schema()`: thứ tự theo đúng schema truyện cel; `_ask` gửi schema này.
- `flow/cel.models()`: không gọi trùng một model hai lần (log #47 gọi flash-lite lần hai dưới tên «model mặc định»).
- Test: schema gửi Gemini (bắt ngay ở `call_gemini` trên đường `story.write`) có thứ tự = đúng các trường của schema; schema
  truyện bé không nhắc trường không có.

## 1.17.0 — 🎞️ Tài khoản Kaggle riêng cho kênh hoạt hình cel (03/12/2026)

Trước đây `kaggle_api` cầm MỘT token toàn cục (`KAGGLE_API_TOKEN`): phiên CPU của hoạt hình cel xếp chung hàng, chung chỗ và
chung giờ nghỉ gửi với phiên GPU bếp / bé. Giờ kênh hoạt hình có thể dùng tài khoản Kaggle thứ hai.
- Cài đặt nhóm 🔑: `CEL_KAGGLE_API_TOKEN` (bí mật) + `CEL_KAGGLE_USERNAME` (dự phòng khi không hỏi được chủ token). Trống =
  dùng chung tài khoản chính như cũ. Tài khoản phải xác minh số điện thoại (notebook cần Internet tải Kokoro), không cần GPU.
- `kaggle_api`: tài khoản đang dùng là biến ngữ cảnh (`contextvars`): `with kaggle_api.account("cel")` trong `flow/cel.py` bọc
  cả job — gửi notebook, hỏi trạng thái, huỷ, tải kết quả (kể cả qua `asyncio.to_thread`) đi bằng token của kênh; luồng tự
  tạo (xoá phiên khi huỷ job, làm mới link tải trong luồng tải song song) bọc bằng `kaggle_api.bind`. Chủ token hỏi theo
  token (`owner`), bộ nhớ đệm hạn mức riêng từng token.
- `kaggle_worker`: số đo hàng chờ (`kaggle_queue_cel.json`), giờ nghỉ gửi GPU, «đổi tài khoản» (`_sync_account`) và log hạn
  mức chỉ tính cho tài khoản chính — phiên của tài khoản riêng không đè / không xoá số đo của tài khoản chính.
- `kaggle_test` (lệnh + console) báo thêm chủ token của tài khoản riêng; `cel` (trạng thái) ghi đang dùng tài khoản nào.
- Test `tests/test_kaggle_account.py` (7 test): đổi token / tên theo ngữ cảnh, header Authorization thật, luồng con có / không
  bind, số đo + giờ nghỉ riêng, huỷ phiên đúng tài khoản, `process_cel` chạy Kaggle dưới tài khoản kênh (kể cả khi chỉ có token
  riêng), trạng thái + `kaggle_test`.

## 1.16.1 — Sửa: bot không khởi động được trên Botkeep vì thiếu Pillow (03/12/2026)

1.16.0 để `main.py` → `import cel_auto` → `rmvideo/cel/story.py` → `camera` → `rig` nạp `from PIL import Image` ngay đầu
tệp. Botkeep cố ý không cài Pillow (chỉ Kaggle dựng hình mới cần, ổ 2GB), nên bot chết lúc khởi động với
`ModuleNotFoundError: No module named 'PIL'`. CI cài Pillow nên test không bắt được.
- `rmvideo/cel/rig.py`, `ink.py`, `shot.py`, `sets/__init__.py` chỉ nạp Pillow bên trong hàm vẽ (kiểu dữ liệu vẫn khai qua
  `TYPE_CHECKING`); `blit(resample=None)` mặc định BICUBIC như cũ. Phía Botkeep (viết / kiểm truyện, xoay cửa, đọc mốc bối
  cảnh, lịch tự động) chạy được không cần Pillow; dựng hình trên Kaggle không đổi.
- `main.py`: lỗi nạp kênh hoạt hình chỉ ghi log, phần còn lại của bot vẫn chạy.
- Test mới `tests/test_botkeep_no_pillow.py`: tiến trình riêng chặn PIL, nạp `main` cùng mọi module bot nạp lúc chạy, rồi đi
  trọn đường viết truyện cel (schema, prompt, kiểm, `write` với Gemini giả) và `cel_auto.status_text()`.

## 1.16.0 — 🎞️ Kênh YouTube thứ ba: hoạt hình cel «Maple Court» cho khán giả Mỹ, tự động hoàn toàn (03/12/2026)

Theo `docs/KE_HOACH_HOAT_HINH_CEL.md` (C1–C4 làm xong 03/12): truyện «trả đũa / đòi công bằng» kể ngôi thứ nhất bằng tiếng
Anh, hoạt hình cắt dán nét mực vẽ **bằng mã** (Pillow + NumPy + ffmpeg, không ảnh AI), giọng Kokoro, chỉ đăng YouTube Shorts,
chạy trên **CPU** Kaggle (không tốn giờ GPU), tự động như kênh bé. Bật: kết nối YouTube kênh hoạt hình (mục 🎞️ trên web),
làm tay vài video bằng «🎞️ Làm 1 truyện ngay» / lệnh `cel_now`, rồi `CEL_AUTO=1`.
- **Dàn nhân vật cố định (C1)** trên một rig tham số `rmvideo/cel/cast/human.py` (`Look`: vóc, tóc, áo, phụ kiện; 3 góc nhìn,
  5 biểu cảm, 36 tư thế kể cả 17 tư thế ngồi): Dale (người kể, nhân viên văn phòng), Maya (người kể, y tá), Mr. Haskett (chủ
  nhà / sếp), Brenda (HOA / khách hàng «Karen»), Sam (bạn, thợ máy); hồ sơ, giọng, «cửa» của từng người ở `rmvideo/cel/data.json`.
  9 bối cảnh 3 lớp parallax dựng bằng bộ phòng tham số `rmvideo/cel/sets/room.py` (căn hộ ngày / đêm, văn phòng, quán ăn, sân
  nhà HOA, quầy cửa hàng, DMV, trong xe, phòng họp) với mốc đứng / ngồi đặt tên. Bảng duyệt: `scripts/cel_cast_sheet.py`,
  `scripts/cel_sets_sheet.py`.
- **Truyện (C2, `rmvideo/cel/story.py`)**: Gemini viết trên Botkeep theo JSON có schema — 18–34 câu / 120–240 từ, MỖI CÂU MỘT
  CẢNH (bối cảnh, cỡ cảnh, chuyển máy, nhân vật ở mốc nào, tư thế, biểu cảm, nhịp hành động trong câu, cắt / lia nhanh), 3
  tiêu đề móc, mô tả, hashtag. Bộ kiểm bằng mã theo «3 nhà tù của Shorts»: câu đầu có con số và không chào hỏi, câu cuối lặp từ
  câu đầu (vòng lặp), không CTA / thương hiệu thật, cảnh 1 cận người kể, mỗi cảnh ≥ 1 nhịp (câu dài ≥ 2), ≥ ¼ cảnh có phản ứng
  người thứ hai, kẻ xấu xuất hiện ≥ ⅓, lia nhanh ≤ ⅓ và không liền nhau, 2–4 bối cảnh, ≥ ¼ cận, ≥ 1 toàn; sai thì viết lại ≤ 2
  lượt. «Cửa» (chủ nhà, HOA, sếp, khách Karen, DMV, xe cũ…) xoay vòng không trùng 4 truyện gần nhất, người kể luân phiên.
  Thời lượng cảnh lấy từ giọng đọc thật, không từ chữ.
- **Kaggle CPU (C3, `rmvideo/cel/job.py`, `tts.py`)**: Kokoro-82M đọc từng câu (24 kHz, cắt im lặng) → dựng song song từng
  cảnh (compose + hậu kỳ 9 bước + phụ đề ≤ 3 chữ, pipe thẳng vào ffmpeg) → lia nhanh 5 khung giữa cảnh → ghép tiếng
  loudnorm −14 LUFS → kiểm bằng mã (30–95 s, 1080×1920, ≥ 90 % khung chuyển động, ≥ 10 đổi / 10 s) → `result.json`,
  `cover.jpg`, `contact.jpg`, `report.json`. Đo 03/12 (truyện mẫu 22 câu, 71 s, 2.133 khung, 4 nhân): dựng 12,7 phút, bản ra
  21 MB (nén cuối medium / crf 23 / tune animation; trước đó 408 MB). Chạy thử ở máy thường không cần model giọng:
  `scripts/cel_story_demo.py --tts silent`.
- **Kênh YouTube #3 + tự động (C4)**: `youtube.CHANNELS["cel"]` (`CEL_YT_REFRESH_TOKEN`, tiếng Anh, Film & Animation, KHÔNG
  bao giờ khai «dành cho trẻ em»); chốt chặn «hai kết nối trỏ cùng một kênh» (1.13.1) xét từng cặp trong ba kênh. `cel_auto.py`
  giống `kids_auto` nhưng chỉ YouTube: khung giờ `CEL_TIMES` theo múi `CEL_TZ` (mặc định 06:30 và 17:30 New York), làm trước
  36 giờ, hẹn công khai đúng giờ, chuỗi lỗi / lỗi mạng xử lý như kênh bé, tự chạy lại khi một truyện làm tay xong tốt.
  `CEL_LEARN`: điểm «cửa» theo lượt xem 24 h của kênh (đủ 4 video) đổi xác suất chọn cửa và vào lời nhắc viết truyện. Web: mục
  🎞️ Hoạt hình cel (trạng thái, làm 1 truyện ngay, chạy một lượt, chạy lại sau lỗi, kết nối / thử / ngắt YouTube); lệnh chat +
  console `cel`, `cel_now [cửa]`, `cel_tick`, `cel_resume`; `youtube cel`. Cài đặt nhóm 🎞️: `CEL_AUTO`, `CEL_TIMES`, `CEL_TZ`,
  `CEL_CHANNEL_NAME`, `CEL_HASHTAGS`, `CEL_VOICE`, `CEL_SPEED`, `CEL_GEMINI_MODEL`, `CEL_GEMINI_REVISE_MODEL`, `CEL_LEARN`.
- Mã dùng chung: `kaggle_worker.cel_spec` (không GPU, pip `kokoro soundfile`), `kaggle_job` rẽ nhánh kind «cel»; gói mã gửi
  lên notebook (`kaggle_bundle.EXTRAS`) mang CẢ thư mục `rmvideo/cel` (nhân vật / bối cảnh nạp bằng importlib) nhưng CHỈ cho
  việc cel — notebook bếp / bé giữ nguyên cỡ (648 KB, trần Kaggle 1 MB); `Mode.CEL`, `job_factory.cel`, `flow/cel.py`;
  `storage` giữ file video đang chờ YouTube.
- Rủi ro nói thẳng (kế hoạch mục 10): hình cắt dán có nét mực, không phải cel vẽ tay từng khung; chính sách YouTube về nội
  dung sản xuất hàng loạt / giọng máy có thể ảnh hưởng kiếm tiền dù hình nguyên bản.

## 1.15.0 — 🗑 Bỏ hẳn 📚 Video học từ sách giáo khoa; mở hướng 🎞 hoạt hình cel cho khán giả Mỹ (03/12/2026)

Quyết định 03/12: «xoá hoàn toàn phần edu, thay bằng hoạt hình cel vẽ bằng code, chỉ đăng YouTube cho người xem Mỹ, tự động
hoàn toàn như kênh bé, chạy trên CPU Kaggle».
- Gỡ toàn bộ chế độ `edu` (1.14.0–1.14.1): `rmvideo/edu/`, `edu_auto.py`, `rmvideo/app/flow/edu.py`, `routes_edu.py`,
  `Mode.EDU`, nhóm cài đặt 📚 (`EDU_*`), mục 📚 Video học trên web, lệnh console `edu` / `edu_now` / `edu_scan`, notebook
  `rmvideo-edu`, thư viện `pymupdf`, `docs/KE_HOACH_SGK_VIDEO.md`. Sách PDF đã tải lên (`edu_books/`), `cache/edu/`,
  `edu_auto.json` không còn được đọc: xoá tay nếu muốn lấy lại chỗ. Mã vẫn nằm trong lịch sử git (commit 1.14.x) nếu cần
  lấy lại. `vi_text` đọc km² / số La Mã giữ nguyên (vô hại).
- Kế hoạch kênh mới: `docs/KE_HOACH_HOAT_HINH_CEL.md`. Bản dựng thử 10 giây: `rmvideo/cel/` (xem tài liệu).

## 1.14.1 — 📚 Tải sách lớn lên được (02/12/2026)

- Sửa lỗi «413 Request Entity Too Large» (nginx trước bot trên Botkeep chặn body lớn) khi tải PDF sách scan ~50MB ở mục
  📚 Video học: trang web gửi file theo khúc ~0,9MB (`POST /api/edu/book/chunk`, gặp 413 thì tự chia đôi khúc, rớt mạng
  thì gửi tiếp từ chỗ máy chủ đã nhận), hiện % tiến độ; lỗi hiện thông điệp gọn thay vì nguyên trang HTML của nginx. File
  ghép dở bỏ quá 6 giờ tự xoá. Trần một sách 150MB.
- Thêm sách bằng link Google Drive (ô «🔗 Thêm từ Drive»): chỉ nhận link drive.google.com / docs.google.com, bot tải thẳng
  file qua drive.usercontent.google.com theo khúc, kiểm đúng PDF và trần dung lượng, chạy nền và báo tiến độ ở ô trạng
  thái; file chưa chia sẻ công khai thì báo cách mở quyền «Bất kỳ ai có đường liên kết» (`rmvideo/edu/drive.py`).

## 1.14.0 — 📚 Video học từ sách giáo khoa: bản mẫu (02/12/2026)

- Chế độ mới `edu`: tải PDF sách giáo khoa lên (mục 📚 Video học trên web), Gemini đọc ảnh trang (mục lục, nội dung bài) và
  viết kịch bản video dọc 60–85 giây theo kho 11 mẫu cảnh (hook, hình minh hoạ, sơ đồ, các bước, so sánh, biểu đồ, thuật
  ngữ, đố vui, con số nổi bật, kết). Bộ kiểm bám sách bằng mã: số liệu và trang nguồn phải có trong bài, không kêu gọi
  đăng ký, đủ/đúng dữ liệu từng mẫu; sai thì viết lại tối đa 2 lượt.
- Dựng trọn trên Kaggle (notebook `rmvideo-edu`): FLUX schnell vẽ ảnh cho cảnh mở đầu / hình / sơ đồ (`EDU_IMAGE_MODEL`,
  dùng notebook model truyện bé), VieNeu đọc (`EDU_VOICE`), Chromium (Playwright) chụp từng khung của mẫu cảnh HTML
  (`rmvideo/edu/scene.html`, 30 fps, chuyển cảnh và hiệu ứng tính theo thời gian nên khung nào cũng đúng), FFmpeg ghép
  giọng + nhạc nền (`assets/edu_bgm/`) + phụ đề kiểu CapCut. Botkeep tải về, kiểm, viết bài đăng kèm dòng ghi nguồn
  «Nội dung bám theo SGK …».
- Giai đoạn MẪU: nút «📚 Làm 1 video ngay» / lệnh `edu_now <sách> <bài> [ý]` làm từng video, không tự đăng. Tự động đăng
  kênh riêng làm ở bước sau khi mẫu đạt. Mỗi bài Gemini đề xuất 2–4 ý video, bot nhớ ý đã làm (edu_auto.json).
- Cài đặt nhóm 📚 Video học (EDU_*): model (mặc định gemini-3.5-flash-lite), giọng, ảnh, tên kênh, hashtag, phụ đề, nhạc.
  Lệnh console `edu`, `edu_now`, `edu_scan`. vi_text đọc km², m², héc ta và số La Mã sau «thế kỉ / chương».
- Thư viện mới: pymupdf (Botkeep đọc PDF); Kaggle cài thêm playwright + Chromium. Kế hoạch chi tiết:
  docs/KE_HOACH_SGK_VIDEO.md.
- Ảnh minh hoạ video học đổi sang phong cách mô hình 3D voxel / diorama (theo mẫu video «làng nghề debug» đang được xem
  nhiều: hình khối che lỗi tay / mặt, đồng nhất giữa các cảnh). Chỉ đổi dòng mô tả phong cách, không thêm GPU.
- 🧸 Truyện bé có CHUYỂN ĐỘNG THẬT ở hai cảnh then chốt (`KIDS_MOTION=key`, mặc định): trên Kaggle, LTX-Video (2B, mở)
  biến ảnh cận mặt của câu móc và ảnh cảnh hé lộ đáp án (`reveal_scene`) thành clip 5 giây 512×896 theo `action_en` của
  cảnh (`rmvideo/kids/motion.py`); dựng chiếu chậm ≤ 1,6 lần rồi lặp cho vừa cảnh, bỏ cú cận ở cảnh đó, 6 cảnh còn lại
  Ken Burns như cũ. fp16 ra ảnh đen (T4) thì tự nạp lại bf16; lỗi / quá 12 phút thì cảnh đó quay về Ken Burns, truyện
  không hỏng (ghi chú + thời gian trong ghi chú job). Phong cách và LoRA nhân vật giữ nguyên. Tắt: `KIDS_MOTION=off`.
- Lệnh `kids_motion_test [fp16|bf16]`: đo riêng bước này trên T4 (2 ảnh FLUX -> 2 clip; giây / clip, VRAM, ảnh đen); clip +
  report.json về `samples/kids_motion/` và tab Output notebook `rmvideo-kids`.
- Sửa: dựng truyện bé không có lớp chữ nào (không móc, không thẻ từ) để lại dấu phẩy thừa trước `subtitles` -> ffmpeg báo
  «Filter not found».

## Cần làm khi cập nhật lên Botkeep

1. Python runtime **≥ 3.11** (yt-dlp và google-genai bản mới không còn hỗ trợ 3.10).
2. `pip install -r requirements.txt` (google-genai < 4: đã kiểm với key thật trên 2.34 và 3.0.0).
3. Đặt `WEB_PASSWORD` (thiếu là web khoá), `ALLOWED_USERS` (thiếu là bot Telegram từ chối mọi người; nhắn bot một tin
   để biết chat id). Nếu trước đây đã sửa `OPENROUTER_BASE_URL` / `POT_SERVER` trên web: đặt lại bằng biến môi trường.
4. Mở web, đăng nhập lại (mật khẩu cũ lưu trong trình duyệt được xoá).

## 1.13.1 — 🔒 Kênh bếp và kênh bé không bao giờ đăng lẫn nhau; soát lại toàn bộ quy trình bếp (02/12/2026)

Yêu cầu 02/12: «phần bếp thì đăng kênh YouTube riêng chứ không chung kênh bé; kiểm tra toàn bộ quy trình lại một lần nữa».
Soát mã: mọi chỗ xếp video (tự đăng bếp, truyện bé, video tổng hợp tuần) đều gọi đúng kênh (`cook` / `kids`) với token
riêng (`YT_REFRESH_TOKEN` / `KIDS_YT_REFRESH_TOKEN`). Chỗ còn hở là bấm kết nối mà chọn CÙNG một kênh YouTube cho cả hai
(trước đây chỉ cảnh báo một lần lúc kết nối, rồi vẫn tải lên) — nay chặn hẳn:
- **YouTube** (`youtube.same_channel`, `_verify_channel`): trước mỗi lần tải lên hỏi lại token của kênh (và của bên kia nếu
  token vừa đổi) đang trỏ kênh YouTube nào (lưu `channels` kèm dấu token, hỏi lại sau 6 giờ). Hai bên cùng một kênh: không
  tải lên cả hai, giữ video, báo admin ⛔ «… đang cùng kết nối một kênh YouTube «…»», dòng trạng thái hiện ⛔; kết nối lại
  bên bị chọn nhầm (token đổi) là tự tải tiếp, mỗi video lên đúng kênh. «Thử YouTube» cũng báo lỗi khi trùng. Không hỏi
  được kênh (mạng, token cũ) thì dùng thông tin đã lưu, không chặn nhầm.
- **TikTok** (`tiktok.same_account`): như YouTube theo `open_id` (ghi cả khi TikTok xoay vòng refresh token); trong lúc
  giữ, video mới đi theo gói đăng TikTok qua Telegram như khi kết nối dừng.
- **Facebook**: `KIDS_FB_PAGE_ID` trùng `FB_PAGE_ID` thì truyện bé tự động không chạy (lý do hiện ở trạng thái).
- **Ảnh bìa**: YouTube kênh bếp nay cũng đặt ảnh bìa riêng (trước chỉ kênh bé) và bài Fanpage bản ngắn lấy đúng
  «Ảnh bìa Bản ngắn» (`youtube.cover_for`; không có thì ảnh bìa chính).
- Chạy thử trọn một job bếp 47 giây (AI giả, ffmpeg thật, mặc định mới): chữ móc từ khung 0, logo suốt video, 24 khúc
  đổi cỡ khung ~2 giây, hết video không màn kết (lặp liền), dựng 48 giây trên 4 nhân.
- Test: sửa fixture tự đăng để cài đặt lưu trong test không lây sang test sau (`AUTO_PLATFORMS`, `AUTO_TIKTOK_SOURCES`:
  3 test 1.13.0 lỗi khi chạy chung một tiến trình với `test_autopost.py`); TikTok giả trả `open_id` theo tài khoản.

## 1.13.0 — 🍳 Video bếp học từ truyện bé: kết lặp, đổi khung nhanh gấp đôi mà ít RAM hơn, tự đăng không dừng vì lỗi mạng (02/12/2026)

Yêu cầu 02/12: «làm phần video bếp giống với bé … sinh động hơn, đẹp và hay hơn bản gốc; phần Big LaMa chưa thấy áp dụng».
- **Kết lặp** (`BRAND_ENDING`, mặc định `loop`; `card` = như trước): bỏ màn kết tên kênh + câu dưới tên, âm hiệu và câu chốt
  đọc cuối (`BRAND_CLOSE` «…cả nhà nấu thử nha» báo «hết rồi», người xem vuốt đi trước khi video tự lặp). Video hết trên
  cảnh món đẩy cận, lời dứt trước khung cuối 0,3 giây (`brand.speak_end`). Không nối thêm 2,2 giây màn kết nữa (bản ngắn
  được thêm 2,2 giây nội dung). Logo vẫn ở góc.
- **Chữ móc từ khung đầu**: không có đoạn mở đầu thì chữ hook hiện từ giây 0 (trước đây 0,3 giây đầu trống rồi mờ vào —
  khung đầu là thứ người xem thấy khi lướt tới và hay thành ảnh bìa).
- **Nhịp đổi khung nhanh** (`REMAKE_PACE`, mặc định `fast`; `normal` = như trước): `style.PACES` — mỗi cỡ khung 1,2-2,4
  giây (trước 2,5-6), đổi ở chỗ ngắt câu cách ≥ 1,4 giây / chuyển cảnh cách ≥ 1 giây, chỗ chia dời về khoảng lặng gần
  (≤ 0,72 giây); cỡ khung chênh nhau ≥ 6% (1.0 / 1.18 / 1.06 / 1.28; cảnh tĩnh tới 1.35) để trông như đổi máy chứ không
  như máy giật. Cảnh cuối gộp các khúc ngắn thành một cú đẩy cận liền ≥ 3 giây. Quá trần số khúc (video rất dài) thì
  quãng đó chia nhịp vừa. Bản ngắn cũng chia quãng dài theo nhịp này (trừ câu hook mở video và cảnh cuối).
- **Dựng ít RAM** (`filtergraph.look_mode`): nhịp nhanh gấp đôi số khúc; đo 02/12 trên nguồn 1080×1920 ra 1080×1920 (khúc
  cận phải phóng nên không dùng được cách «màu chung sau khi ghép» của bản 49): mỗi khúc một chuỗi màu = 30 khúc 1,1 GB,
  60 khúc 2,2 GB RAM (Botkeep 2 GB: hệ thống giết ffmpeg). Từ 12 khúc chính (`PRE_COLOR_MIN`): khử nhiễu + màu chạy MỘT
  lần trên hình gốc trước khi chia khúc, mỗi khúc chỉ cắt khung + đổi cỡ, viền tối + làm nét + hạt một lần sau khi ghép
  → 0,36 / 0,61 GB, nhanh như cũ. Đoạn mở đầu và clip phụ (điểm danh, tóm tắt) chỉnh màu sẵn, chưa làm nét
  (`look_chain(part="nosharp")`, `filtergraph.side_part`).
- **Tự động đăng kênh bếp** (như truyện bé 1.12.2): job lỗi vì mạng / máy chủ bot (`kids_auto.net_error`) không tính vào
  chuỗi lỗi, không trừ lượt video nguồn; chờ 15 / 30 / 60 phút rồi làm lại (`auto_now`: làm ngay; trạng thái ghi giờ làm
  lại), 6 lần liền mới dừng. Dừng vì chuỗi lỗi mà sau đó một video bếp làm xong tốt (kể cả làm tay) → tự chạy lại và
  báo admin; dừng từ bản trước (lý do «… lần cuối: job #N …») cũng tự chạy lại khi có job bếp tốt mã lớn hơn N. Dừng vì
  Facebook (token / quyền / file quá lớn) vẫn phải `auto_resume`. Câu dừng luôn kèm cách chạy lại.
- **LaMa (xoá chữ gốc)**: ghi chú cuối job luôn nói có xoá bằng LaMa hay chỉ che mờ, và vì sao (TEXT_INPAINT tắt; phân tích
  chạy trên Botkeep + lý do; LaMa lỗi; Kaggle không trả video sạch; thiếu PUBLIC_URL). Sửa: phiên dựng Kaggle không lấy được
  video sạch (thiếu PUBLIC_URL) thì che mờ mọi dải, nhưng ghi chú cuối job vẫn báo «Đã xoá chữ gốc … bằng LaMa».
- Test: `tests/test_v1130.py` (12). Test cũ ghim `BRAND_ENDING=card`, `REMAKE_PACE=normal` (tests/conftest.py).

## 1.12.2 — 🧸 Truyện bé: máy chủ bot quá tải / mất mạng không bỏ video Kaggle đã dựng, tự chạy lại sau một truyện tốt (02/12/2026)

Tối 01/12 (bản 1.11.1, cùng lúc máy chủ Botkeep hỏng DNS): job #34, #35, #37 lỗi «Command ['ffprobe', … output.mp4] timed out
after 60 seconds» — Kaggle đã dựng xong (#37: 29 phút GPU), video đã tải về máy, nhưng bước kiểm độ dài chỉ chờ ffprobe 60
giây rồi coi cả kết quả là hỏng; job #36 lỗi «Không gọi được Kaggle (GetKernelSessionStatus) … NameResolution» vì mất DNS hơn
2 phút lúc chờ phiên đang dựng. 3 lỗi liền -> «🧸 đang dừng vì lỗi: 3 truyện liên tiếp lỗi»; sáng 02/12 làm tay truyện #38 xong
tốt nhưng `kids_tick` vẫn báo dừng (phải gõ `kids_resume` mà không có chỗ nào nhắc).
- Kiểm video tải về (`kaggle_worker._probe_video`): chờ ffprobe 120 giây, thử 2 lần; quá giờ là máy chủ bot quá tải chứ
  không phải video hỏng -> `kaggle_api.Transient` kèm tải CPU / RAM trống / tiến trình chiếm RAM nhất (log + câu lỗi, để biết
  vì sao). Tải output đứt / thiếu cũng là `Transient`.
- Truyện bé: Kaggle đã dựng xong mà tải / kiểm kết quả lỗi tạm (mạng, quá tải, hỏi danh sách file lỗi) -> **giữ chỗ** thay vì
  bỏ (`_hold_for_later`): kết quả còn trên Kaggle (truyện mới không gửi lên notebook khi đang giữ chỗ), 5 phút sau
  (`HOLD_RETRY`) bot tự tạo job thu lại. Job thu lại cách nhau 10 rồi 30 phút (`kids_auto.COLLECT_GAP`; trước đây thu lại
  ngay lượt sau, 3 lần hết trong vài phút lúc máy chủ đang hỏng). Trạng thái ghi «lần thu trước lỗi tạm, thu lại từ HH:MM».
- Chờ phiên Kaggle: mất mạng / Kaggle 5xx liên tục phải quá 10 phút (`WAIT_NET_MAX`, trước đây ~2 phút) mới bỏ; truyện bé
  thì giữ chỗ (`Parked`), mạng lại bot tự thu kết quả.
- Vòng tự động truyện bé: lỗi do mạng / máy chủ bot (`kids_auto.net_error`: DNS, không nối được, Kaggle 5xx, tải đứt, máy
  chủ quá tải) **không tính vào chuỗi 3 lỗi**: chờ 15, 30, 60, 60… phút rồi làm truyện mới (`kids_tick` làm ngay), báo admin
  một lần ở lần thứ 2; lỗi mạng liền 6 lần (~4 giờ) mới dừng. Lỗi thật (video không đạt, notebook lỗi) vẫn như cũ.
- **Tự chạy lại**: dừng vì chuỗi lỗi mà sau đó có một truyện làm xong tốt (kể cả nút «Làm 1 truyện ngay» / `kids_now`) ->
  lượt sau tự chạy lại, báo «▶️ Truyện bé tự chạy lại: truyện #38 vừa làm xong tốt». Trạng thái dừng từ bản cũ cũng vậy
  (xét truyện có mã job lớn hơn job lỗi cuối): cập nhật xong bot tự chạy lại nhờ truyện #38. Dừng vì Facebook (token /
  quyền) vẫn phải `kids_resume`. Câu «đang dừng vì lỗi» (kids_tick, trạng thái `kids`, web) nhắc cách chạy lại.
- Test: `tests/test_v1122.py`.

## 1.12.1 — 🌐 TikTok: máy chủ bot mất mạng / DNS tạm lỗi không làm mất video (01/12/2026)

Trạng thái 01/12 23:0x: «TikTok lỗi gần nhất (video #0): Cannot connect to host open.tiktokapis.com:443 ssl:default
[Temporary failure in name resolution]» — máy chủ Botkeep tạm không tra được địa chỉ TikTok (DNS của máy chủ, không phải lỗi
TikTok hay token; lần gửi 4 giờ trước vẫn vào hộp thư). Lỗi mạng bị tính như lỗi TikTok: lùi 5 / 10 / 20 / 40 / 60 phút rồi
BỎ video sau 5 lần (~2 giờ 15 phút mất mạng là mất bài).
- `tiktok.net_error`: lỗi mạng phía máy chủ bot (không tra được tên miền, không nối được, đứt giữa chừng, quá giờ) -> câu
  tiếng Việt dễ hiểu («máy chủ bot không tra được địa chỉ open.tiktokapis.com (DNS của máy chủ tạm lỗi, không phải lỗi
  TikTok)»). Lỗi mạng thử lại sau 1, 2, 4, 8 rồi mỗi 15 phút (`NET_MAX_WAIT`), KHÔNG tính vào `MAX_TRIES` (video chờ tới khi
  mạng lại, tối đa `PENDING_MAX_AGE` 3 ngày như cũ); lần lỗi mạng liên tiếp thứ 4 (~15 phút) báo admin một lần. Gửi được thì
  xoá đếm. Lỗi TikTok trả lời (HTTP 5xx khi nhận khúc…) vẫn như cũ.
- Dòng «TikTok lỗi gần nhất» ghi tên video («video thử (video #31)») thay vì «video #0» của video gửi thử.
- Test: `tests/test_v1121.py`.

## 1.12.0 — 🎬 Truyện bé theo bài «3 nhà tù của Shorts»: kết lặp không màn kết, nhịp hình dày gấp rưỡi, ý truyện mở «cửa» cho người mới (01/12/2026)

Bài viết 30/11 (@CelticMatheus, kênh Short làm bằng AI thoát mức 1k / 10k / 30k lượt xem): kẹt 1k = đổi hẳn video (khung đầu
mặt to, trên màn hình đổi gì đó 13 lần / 10 giây thay vì 4); kẹt 10k = mở cửa cho người ngoài ngách (chuyện ai cũng gặp); kẹt
30k = tìm giây người xem bỏ đi rồi bỏ thứ ở đó (lời kêu đăng ký giữa video làm tụt 72% -> 30%), Short không cần «cảm ơn đã
xem / đăng ký». Kênh bé đang ở mức ~1k; khung đầu mặt to đã có từ 1.7.0, bot 1.9.0 đã tự báo giây bỏ đi.
- **Kết lặp** (`KIDS_ENDING`, mặc định `loop`): video hết ngay sau câu cuối (`render.LOOP_TAIL` 0,6 giây) — không đọc «Hôm nay
  mình học… Theo dõi … để mai nghe truyện mới nha!», không bảng «Hôm nay bé học», không làm sáng nền, nhạc tắt nhanh; Short tự
  lặp lại từ khung móc thay vì báo «hết rồi». Từ học (🔤) + lời kêu theo dõi (👉) vẫn trong mô tả bài đăng. Job Kaggle không
  đọc câu ôn từ nữa (đỡ thời gian đọc giọng). `recap` = như 1.11.
- **Nhịp hình** (`render.punch_plan` / `video_graph`): mỗi cảnh ≥ 2,4 giây cắt thành 2-4 cú máy ~1,5 giây (`SHOT_TARGET`, mỗi
  cú ≥ 1,1 giây) ở chỗ hết câu / dấu phẩy / chỗ ngừng giữa hai từ gần mốc chia đều: rộng (Ken Burns) -> cận mặt nhân vật chính
  -> trung cảnh -> cận bạn kia (ảnh có hai nhân vật; không có thì cận chặt hơn). Nảy zoom nhẹ ở từ tiếng Anh của bài và câu
  cảm thán «!» (`keyword_hits`, không rung máy — rung chỉ ở tiếng động Bịch! Rầm!). Video thử: ≥ 6 thay đổi / 10 giây (1.11:
  ~4); kết quả dựng có `pace`, `shots`, log Kaggle ghi nhịp.
- **Cửa cho người mới** (`pitch.DOORS`): mỗi ý truyện chọn một chuyện mọi bé / ba mẹ đều gặp ở nhà (giờ đi ngủ, đánh răng,
  giờ ăn, ngày đầu đi học, làm mất đồ chơi, sinh nhật, chờ tới lượt, sợ bóng tối, trời mưa, dọn đồ chơi, đi lạc, làm quà tặng
  mẹ / bà, có em bé mới, bị ốm); câu hỏi móc phải chạm cửa đó; người thân chỉ được nhắc, không xuất hiện trong tranh. Lượt
  chấm thêm tiêu chí «người lần đầu thấy kênh nghe câu hỏi là hiểu». **Xoay vòng**: cửa của 3 truyện gần nhất bị trừ 1 điểm
  (tác giả bài viết: cửa «mẹ» dùng lặp thành bức tường). Bộ nhớ truyện ghi cửa; số liệu YouTube (`yt_insights`) học thêm theo
  cửa (`door_bonus` ±1,5, dòng «Cửa vào kéo người xem nhiều nhất» trong lời nhắc nghĩ ý). Người viết truyện nhận dòng «chuyện
  quen thuộc mà truyện chạm vào».
- **Bỏ «ôi chao»** (phản hồi 01/12 sau video 31: 3 lần trong một truyện 62 giây): gốc là câu cửa miệng «Ôi chao!» của Thỏ Trắng
  trong `data.json` -> đổi nét riêng thành «hai tay ôm má khi ngạc nhiên»; lời nhắc viết dặn không dùng; và `story.drop_fillers`
  (trong `south_kids`, áp cho lời kể, câu móc, tiêu đề, mô tả, đáp án) xoá hẳn «ôi chao» / «ôi chao ơi» kèm dấu câu, viết hoa lại
  đầu câu; ngoặc kép chỉ còn rỗng («kêu: «Ôi chao!»») thành «kêu: «Ồ!»».
- **Hồ sơ nhân vật** (phản hồi 01/12 «xem lại kịch bản, tính cách»: video 31 — Thỏ Trắng chỉ «ôi chao», «run rẩy», «nhảy tưng
  tưng», Sóc Nhỏ không nói câu nào, đổi bạn khác vào vẫn kể y chang; gốc là `data.json` mỗi bạn chỉ MỘT dòng tính cách + MỘT
  câu cửa miệng, bộ kiểm còn hỏi «có dùng câu cửa miệng?»): mỗi bạn giờ có tính cách kèm mặt trái gây chuyện, thói quen LÀM
  (ôm má, đếm một hai ba, xoa bụng, leo lên cao…), muốn / sợ, cách nói (Gấu Nâu ngắn chậm, Sóc Nhỏ hỏi dồn, Mèo Cam khoe /
  đùa, Thỏ Trắng «lỡ … thì sao»), quan hệ giữa các bạn; bỏ hẳn câu cửa miệng («meo», «Hả? Sao vậy?»). `story.cast_text`
  đưa hồ sơ vào lời nhắc nghĩ ý (rắc rối phải nảy từ tính cách nhân vật chính; chấm thêm «đổi bạn khác thì ý còn hợp không»),
  viết truyện và tự soát (mục 11b: đổi tên nhân vật cho nhau mà truyện y chang là chưa ra cá tính).
- **Chặn 3 lỗi dựng truyện của video 31**: (1) câu dạy từ không chen vào cảnh ngay TRƯỚC lộ đáp án (căng nhất — «book» chen
  đúng lúc Thỏ Trắng «lấy hết can đảm»); (2) manh mối «bé thấy trước» không được gọi tên đáp án («cái đuôi của Sóc Nhỏ» ->
  «cái đuôi màu vàng»; `story.answer_spoiled`: đáp án nhiều chữ lộ khi cả cụm nằm trong một câu, đáp án là tên bạn thì chỉ lộ
  khi câu hỏi bé nêu tên bạn đó — bạn ấy vẫn được xuất hiện sớm như nhân vật thường); (3) lời nhắc + tự soát: giá trị gửi gắm
  nằm ngay trong cách giải quyết câu hỏi, cảnh 7-8 tiếp câu chuyện, không bẻ lái sang bài học («sách biết nói» không thành
  «cùng chia sẻ»).
- Cài đặt mới: `KIDS_ENDING` (`loop` mặc định | `recap`). Test: `tests/test_v1120.py`; `tests/test_v170.py` cập nhật theo cách
  cắt mới. Kiểm thêm với FFmpeg 9 (bản đa luồng như Botkeep): 4/4 lượt cả bộ test truyện bé không treo.

## 1.11.1 — 🛡️ Sửa lỗi ffmpeg treo khi dựng video (FFmpeg 8): đầu vào lặp có độ dài hữu hạn; lệnh treo tự dừng và chạy lại (01/12/2026)

CI 01/12 (sau khi gộp 1.11.0) treo hai lần ở test dựng truyện bé: một lệnh ffmpeg không bao giờ kết thúc, vòng sự kiện
chờ tới trần 4 giờ của `proc.run`. CI và Botkeep dùng FFmpeg 8, máy phát triển dùng 6.1 nên trước đó không tái hiện được.
Lấy FFmpeg 9 (cùng bộ lập lịch đa luồng của bản 7 trở lên) chạy lại đúng lệnh dựng đó: treo 5/12 lần — 122 luồng đứng chờ
nhau, gần như 0% CPU; FFmpeg 6.1: 0/12. Cả bộ test truyện bé chạy song song với FFmpeg 9: 3/4 lượt có lệnh treo. Ở job
thật, lệnh treo như vậy giữ máy (Botkeep / giờ GPU Kaggle) tới 4 giờ.
- **Gốc lỗi**: đầu vào còn khung hình khi đầu ra đã đủ độ dài — đầu vào lặp (`-loop 1` ảnh hạt bay / thẻ / nhãn từ,
  `-stream_loop -1` nhạc) chỉ được cắt ở đầu ra (`-t`), FFmpeg ≥ 7 thỉnh thoảng kẹt chéo ở bước kết thúc. Giờ mọi đầu vào lặp
  có `-t` **đúng bằng** `-t` của đầu ra, đặt trước `-i` (`rmvideo/kids/render.py: looped`, nhạc / nền giọng lặp trong
  `rmvideo/media/renderer.py`). Đo với FFmpeg 9, 12 lệnh song song: lặp vô hạn 5/12 lần treo; `-t` = độ dài + 1 giây vẫn
  9/24; `-t` đúng độ dài 0/72, video giống hệt từng điểm ảnh (PSNR ∞). Cả bộ test truyện bé song song với FFmpeg 9: 5/5 lượt
  sạch (trước: 3/4 lượt có lệnh treo).
- **Canh «đứng yên»** (`proc.run(stall=…)`, `ff.FF_STALL` = 120 giây, biến môi trường `FF_STALL`, 0 = tắt): mỗi 5 giây đọc
  thời gian CPU của ffmpeg / ffprobe trong `/proc`; dùng dưới 1% một lõi suốt 120 giây là treo (lệnh kẹt vẫn nhích lẻ tẻ
  vài tick; dựng chậm vẫn dùng CPU liên tục nên không bị dừng nhầm) -> giết cả nhóm, ghi log nguyên lệnh, **chạy lại một
  lần**; lần hai vẫn treo thì báo lỗi `StallError`. Áp cho mọi lệnh đi qua `ff._run_ffmpeg` — lớp phòng hờ
  cho kiểu treo chưa biết.
- **Trần mỗi lệnh theo việc** (`proc.cap`, contextvar tự truyền vào task con): truyện bé (`rmvideo/kids/job.py`,
  `CMD_CAP`) mỗi lệnh tối đa **20 phút** thay vì 4 giờ. Kênh bếp giữ trần cũ (dựng trên Botkeep từng mất 28 phút cho
  video 173 giây), canh đứng yên vẫn áp.
- Test: `tests/test_v1111.py` — quét mã không còn đầu vào lặp thiếu `-t`; lệnh dựng truyện bé thật có `-t` đúng bằng `-t`
  của đầu ra, độ dài không đổi; ffmpeg đọc FIFO không ai ghi bị dừng, chạy lại, log ghi lệnh; tiến trình chỉ nhích lẻ tẻ vẫn tính là đứng yên,
  tiến trình bận CPU không bị dừng nhầm; trần theo việc; truyện bé chạy dưới trần 20 phút.

## 1.11.0 — 💬 Điều khiển toàn bộ bot qua Telegram và Zoom: một bộ lệnh chung (tự động đăng, truyện bé, YouTube, TikTok, Kaggle, bảo trì) (01/12/2026)

- **Bộ lệnh chung** (`rmvideo/app/commands.py`, 40 lệnh): Telegram gõ `/tên_lệnh` (có menu ☰ cạnh ô chat), Zoom gõ
  `tên_lệnh` không cần «/», console Botkeep gõ được cả lệnh chat. Không dấu, gạch ngang hay chữ hoa đều nhận
  («Kids-Now», «tiktok_gửi bé»). Gõ **help** để xem theo nhóm:
  - Chung: `help`, `bot` (hàng đợi, job đang chạy, ổ đĩa, phiên bản), `jobs` (job của bạn), `cancel [số job]`, `version`,
    `health`.
  - 🤖 Tự động đăng kênh bếp: `auto`, `auto_now`, `auto_resume`, `fb_test`, `auto_source <link> [xoa]`,
    `auto_link <link> [xoa]`.
  - 🧸 Truyện bé: `kids`, `kids_now`, `kids_tick`, `kids_resume`, `kids_fb_test`, `kids_setup`, `kids_setup_status`,
    `kids_weekly`, `kids_weekly_now`. 🎵 Nhạc nền: `kids_bgm`, `cook_bgm`, `bgm_kaggle`.
  - ▶️ YouTube: `youtube [be|bep]`, `youtube_test`. 🎵 TikTok: `tiktok`, `tiktok_test`, `tiktok_send [be|bep]` (gửi ngay
    video mới nhất vào hộp thư nháp). ☁️ Kaggle: `kaggle_test`, `kaggle_check`.
  - 🔧 Bảo trì: `update_ytdlp`, `yt_test [link]`, `clean`, `setup_offline` / `remove_offline`, `setup_youtube` /
    `remove_youtube`, `setup_potoken` / `remove_potoken`.
- **Quyền**: `help`, `bot`, `jobs`, `version`, `cancel` (job của mình) ai được dùng bot cũng gọi được; còn lại là lệnh quản
  trị — Telegram: `ADMIN_CHAT_ID` (trống thì người đầu tiên trong `ALLOWED_USERS`), Zoom: `ZOOM_ADMIN` (trống thì người đầu
  tiên trong `ZOOM_ALLOWED_USERS`). Người khác gõ lệnh quản trị được báo 🔒. Kết nối / ngắt YouTube, TikTok và sửa cài đặt
  vẫn chỉ làm trên web (cần nhập lại mật khẩu).
- **Việc lâu chạy nền** (cài gói, cập nhật yt-dlp, kho nhạc): trả lời ngay «⏳ Đã bắt đầu…», xong bot nhắn lại kết quả vào
  đúng cuộc trò chuyện. Chữ dài (trạng thái) tự cắt thành nhiều tin.
- Telegram: `/cancel` cũ gộp vào bộ lệnh (`/cancel 12`: quản trị huỷ job #12); lệnh có link (`/auto_link https://…`) không
  bị hiểu thành link cần làm lại. Zoom: «trạng thái», «huỷ», «id», gửi link như cũ; «help» = cách gửi link + mọi lệnh.
- Test: `tests/test_v1110.py` (bot Telegram aiogram thật với mạng giả, sự kiện Zoom có chữ ký, từng lệnh gọi đúng thao tác).

## 1.10.1 — 📤 Nút «Gửi thử video lên TikTok»: thử Sandbox và quay video demo ngay, không chờ giờ vàng (01/12/2026)

- **Nút «📤 Gửi thử video lên TikTok»** (mục 🤖 Tự động đăng / 🧸 Truyện bé): gửi NGAY video mới nhất của kênh còn trên máy
  (hàng chờ TikTok, gói đăng TikTok, hàng chờ YouTube, kho video tổng hợp tuần) vào hộp thư nháp TikTok; bot chạy lượt gửi
  luôn, 1–2 phút sau Telegram / Zoom báo «đã vào hộp thư» kèm chữ đăng. Luôn gửi nháp kể cả khi `TIKTOK_POST=direct` (không
  đăng công khai một video trùng), không gửi chồng khi lượt thử trước chưa xong, báo rõ khi chưa kết nối / kết nối đang
  dừng / chưa có video. Dùng để kiểm tra app Sandbox gửi nháp được thật và để quay video demo nộp kiểm duyệt.
- `docs/HUONG_DAN_TIKTOK.md`: mục 9b — kịch bản quay video demo thật (TikTok bắt quay toàn bộ luồng trên Sandbox, tên miền
  trùng Website URL, thấy rõ Login Kit + `user.info.basic`, Content Posting API + `video.upload`).

## 1.10.0 — 🎵 TikTok tự động qua API chính thức: bot gửi video vào hộp thư nháp TikTok đúng giờ, bạn chỉ bấm Đăng (01/12/2026)

Yêu cầu 01/12: «hướng dẫn tạo tài khoản TikTok developer để đăng video tự động lên TikTok, cần gì thì bổ sung». Tài liệu
TikTok for Developers (cập nhật 25-30/11/2026): đăng thẳng (Direct Post) với app chưa kiểm duyệt chỉ ra video «chỉ mình tôi»
và tài khoản phải để riêng tư; hướng dẫn kiểm duyệt không nhận «công cụ đăng lên tài khoản do bạn / nhóm bạn quản lý».
Gửi nháp vào hộp thư (Upload, quyền `video.upload`) không có giới hạn đó (tối đa 5 bản nháp chờ / 24 giờ) -> làm theo cách này.
- **Gửi nháp** (`rmvideo/app/tiktok.py`, chạy nền mỗi phút): 10 phút trước giờ vàng (giờ hẹn Fanpage) bot tải video lên
  TikTok theo từng khúc (`FILE_UPLOAD`: file ≤ 10 MB một khúc, lớn hơn khúc 10 MB, khúc cuối gộp phần dư), hỏi trạng thái
  tới khi TikTok báo đã vào hộp thư, rồi gửi tin «📥 … đã vào hộp thư nháp» + **tin riêng chỉ có chữ đăng** qua Telegram /
  Zoom. Truyện bé nhắc bật «Nội dung do AI tạo». Bot còn hỏi tiếp 2 ngày để biết bạn đã bấm Đăng chưa (trạng thái: «nháp
  đã gửi …, đã đăng …»).
- **Đăng thẳng** (`TIKTOK_POST=direct`, cho app đã qua kiểm duyệt): đúng giờ vàng, hỏi `creator_info` rồi đăng công khai
  kèm chữ đăng, bật nhãn AI cho truyện bé, tắt bình luận / duet / stitch theo cài đặt tài khoản, báo link bài. TikTok chặn
  (app chưa kiểm duyệt, tài khoản riêng tư, chưa cấp `video.publish`) thì video đó tự gửi nháp, bot báo một lần và 7 ngày
  sau mới thử đăng thẳng lại.
- **Kết nối**: nút «🎵 Kết nối TikTok kênh bếp / kênh bé» trên web (nhập lại mật khẩu web như YouTube), OAuth Login Kit về
  `PUBLIC_URL/tiktok/callback`; nút «Thử TikTok», «Ngắt TikTok» (thu hồi token phía TikTok). TikTok đổi refresh token mỗi
  lần làm mới: bot lưu đè ngay (có khoá, hai lượt làm mới không giẫm nhau); gần hết hạn (~1 năm) trạng thái nhắc kết nối lại.
- **Bền**: `publish_id` lưu trước khi gửi byte — bot dừng giữa chừng thì lượt sau hỏi TikTok, đã nhận đủ thì không tải lại
  (không thành hai bản nháp). Lỗi tách khỏi Facebook / YouTube: mạng lỗi thử lại 5, 10, 20… phút (tối đa 5 lần); quá 5 nháp
  chờ / quá nhiều bài trong ngày: 6 giờ sau, nhắc dọn hộp thư; token bị thu hồi / thiếu quyền: dừng kênh đó, báo bấm Kết nối
  lại, video mới của kênh tạm đi **gói đăng TikTok qua Telegram** (1.2.0) như cũ. TikTok từ chối video (định dạng, khung
  hình…): báo đăng tay kèm link tải + chữ đăng.
- **Gói đăng TikTok nhường chỗ**: kênh đã kết nối thì không gửi gói video qua Telegram nữa (trạng thái hiện dòng TikTok API);
  chưa kết nối / đang dừng thì như cũ.
- **Cần cho TikTok**: ô cài đặt `TIKTOK_VERIFY` — dán nội dung file xác minh `tiktok….txt`, bot tự trả ở
  `PUBLIC_URL/tiktok….txt` (TikTok bắt xác minh URL properties); trang `PUBLIC_URL/privacy` + `/terms` thêm mục dữ liệu
  TikTok (quyền `user.info.basic`, `video.upload`, `video.publish`, cách gỡ quyền, điều khoản TikTok); ảnh đại diện app
  1024×1024 `docs/tiktok_app_icon.png` (không dùng logo TikTok).
- **Hướng dẫn từng bước**: `docs/HUONG_DAN_TIKTOK.md` — tài khoản developer, tạo app, Login Kit + Content Posting API,
  xác minh URL, Sandbox + Target users, điền khoá, kết nối, dùng hằng ngày, bảng lỗi thường gặp.
- Cài đặt mới (🔑 Tài khoản & API): `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_VERIFY`, `TIKTOK_POST` (`draft`
  mặc định | `direct` | `off`), `TIKTOK_REFRESH_TOKEN`, `KIDS_TIKTOK_REFRESH_TOKEN` (tự điền). Test: `tests/test_v1100.py`.

## 1.9.0 — 📈 Bot tự theo dõi kênh YouTube truyện bé: đọc số sau 3 / 7 ngày, báo cáo, rút kinh nghiệm kiểu truyện + giờ đăng (30/11/2026)

Yêu cầu 30/11: «để bot tự theo dõi và cải tiến kênh YouTube». RSS công khai của kênh 30/11: lượt xem chia hai cực — Short
hoặc qua được nhóm xem thử (~1.000 lượt: 07:30 ×2, 08:00, 19:00) hoặc gần như không ai xem (3-49 lượt: cả 4 video 20:30,
một video 07:30). Bot giờ tự đọc số để biết kiểu truyện / giờ nào được đẩy.
- **Đọc số** (`rmvideo/app/yt_insights.py`, chạy nền mỗi 30 phút): mỗi Short kênh bé bot đã đăng, sau 3 ngày và lại sau 7
  ngày. Data API (quyền sẵn có): lượt xem / thích / bình luận, độ dài, `madeForKids` (YouTube tự đặt «dành cho trẻ em» thì
  báo admin). Analytics API (quyền mới `yt-analytics.readonly`): lượt xem có tương tác, thời lượng / % xem trung bình, người
  đăng ký mới, chia sẻ, và đường giữ chân 100 điểm -> giây người xem bỏ đi nhiều nhất. API không có số «Đã xem so với vuốt
  qua». Kênh đã kết nối trước 1.9.0 phải bấm **«▶️ Kết nối YouTube kênh bé» lại một lần** để cấp quyền Analytics; chưa cấp thì
  bot chỉ dùng lượt xem và nhắc mỗi tuần một lần. Dự án Google Cloud chưa bật **YouTube Analytics API** thì bot nhắc cách bật
  (APIs & Services → Library → YouTube Analytics API → Enable).
- **Báo cáo**: mỗi video một dòng khi đọc số 3 ngày («📈 «…» (đăng 07:30, sau 3 ngày): 1.077 lượt, xem TB 22 s / 50 s (43%),
  bỏ đi nhiều nhất ở giây 4 (100% → 35%)»); tóm tắt sáng thứ Hai: lượt xem / % xem trung bình, số video qua nhóm xem thử,
  video nhiều / ít nhất, theo giờ đăng, giây bỏ đi (trung vị), video bị đặt «dành cho trẻ em», bot đang ưu tiên gì.
- **Rút kinh nghiệm** (đủ 6 video đã đo): điểm mỗi video = log lượt xem chuẩn hoá trong kênh + nửa điểm % xem; điểm mỗi kiểu
  truyện / nhân vật / giờ đăng co về 0 như thêm 2 video trung bình (ít mẫu thì không vội kết luận). Tự áp dụng: lượt nghĩ ý
  truyện nhận vài dòng «số liệu kênh» (kiểu xem nhiều / ít, truyện xem nhiều / gần như không ai xem), và điểm chấm mỗi ý
  cộng / trừ tối đa 1,5 theo kiểu truyện (kiểu chưa thử +0,3 để vẫn được thử). Ghi chú job ghi số điểm cộng.
- **Cài đặt mới «Bot tự theo dõi số liệu YouTube và rút kinh nghiệm»** (`KIDS_LEARN`, mục 🧸): `1` mặc định; `2` thêm tự chọn giờ
  đăng YouTube theo số liệu (ứng viên: giờ đã cài + 07:00, 11:00, 12:30, 16:30, 17:00, 18:00, 19:00; cứ 4 ngày một ngày thử giờ
  ít số liệu nhất; chưa đủ số liệu thì dùng giờ đã cài); `0` tắt.
- **Sửa 1.8.0**: flow chỉ chép kiểu / tiêu đề / ý / nhạc của ý truyện sang bước viết — câu hỏi, đáp án, chỗ bé thấy trước bị
  rơi mất. Giờ chép đủ.
- `kids_auto.json` ghi thêm `video_job` (job thu video về, có thể khác job nghĩ đề) để ghép số liệu YouTube đúng truyện.
- Test: `tests/test_v190.py` (Google giả cho cả Data API lẫn Analytics API); `tests/test_v153.py` (hàm chọn ý giả nhận thêm `insights`).

## 1.8.0 — Truyện bé gây cấn hơn: một câu hỏi mở giữ tới cảnh 6-7, câu móc cuối cảnh, bé thấy manh mối trước, đáp án bất ngờ vẽ được (30/11/2026)

Yêu cầu 30/11: «làm cho cốt truyện hấp dẫn và gây cấn hơn để giữ chân người xem, đặc biệt là các bé». Bé (và ba mẹ đang
lướt) xem tới cuối khi có MỘT câu hỏi muốn biết đáp án — kiểu «Ai đã lấy chiếc giỏ?», «Có kịp trước khi mưa không?». Trước
đây lời nhắc chỉ có «leo thang, gần cuối xoay chiều»: đáp án có thể lộ từ cảnh 4-5, câu dạy tiếng Anh chen ngay sau câu móc
cuối cảnh («…Bỗng có tiếng sột soạt! À, cái giỏ tiếng Anh là basket…») làm mất hồi hộp, và ý truyện có thể kết bằng con vật
lạ (chú nhím) mà tranh không vẽ được (prompt ảnh chỉ có bốn bạn, «no other animals»).
- **Ý truyện** (`pitch.py`): mỗi ý có `question` (câu hỏi bé thắc mắc từ giây đầu — chính là câu móc), `answer` (bất ngờ mà
  hợp lý, chỉ lộ ở cảnh 6-7) và `peek` (một lúc bé thấy manh mối trước nhân vật); ít nhất 2 ý thuộc kiểu có câu hỏi mạnh
  (bí ẩn, đua giờ, hiểu lầm, giải cứu); ý có đáp án là con vật / người mới bị loại; lượt chấm thêm tiêu chí câu hỏi giữ tới
  cuối, mỗi cảnh thêm điều mới, đáp án bất ngờ mà hợp lý. Lời nhắc sửa «~80 giây» thành «~50 giây».
- **Bộ xương hồi hộp** trong lời nhắc viết: cảnh 1 có chuyện + nêu câu hỏi; cảnh 2-5 mỗi cảnh thêm MỘT điều mới (manh mối, đoán
  sai buồn cười, chuyện tệ hơn, đồng hồ đếm ngược) mà không trả lời câu hỏi, ít nhất 2 cảnh kết bằng câu móc; một lúc bé thấy
  manh mối trước nhân vật («Bé có thấy cái đuôi vàng sau bụi hoa không? Gấu Nâu thì chưa thấy đâu!»); cảnh 6-7 lộ đáp án có
  chi tiết hài; cảnh 8 chốt hài gọi lại câu móc. `action_en` trước cảnh lộ đáp án không vẽ đáp án (chỉ manh mối).
- **Trường mới** `answer_vi` + `reveal_scene` trong schema (đứng trước các cảnh: model định đáp án rồi mới viết); kịch bản
  hiện «🔑 Đáp án … (lộ ở cảnh N)» để soát.
- **Bộ kiểm** (lỗi mềm, model sửa theo): ít hơn 2 trong 6 cảnh đầu kết bằng câu móc (`story.cliffhanger`: câu cuối là câu hỏi,
  bỏ lửng «…», «Bỗng / Ai ngờ / tiếng động»); lộ đáp án trước cảnh 6; đáp án không được nói ở cảnh lộ đáp án; đáp án là con
  vật / người mới. Checklist tự soát thêm mục 12-13 (hồi hộp, đáp án).
- **Câu dạy tiếng Anh không phá câu móc**: cảnh kết bằng câu móc thì câu dạy chèn TRƯỚC câu móc (`story.insert_beat`, tách
  câu ngoài ngoặc thoại — không cắt lời nhân vật); chọn cảnh dạy ưu tiên cảnh không kết bằng câu móc; không dạy ở cảnh lộ đáp án.
- **Ảnh cận mặt của câu móc**: câu móc là câu hỏi thì chỉ vẽ gương mặt ngạc nhiên, không cầm đồ vật (cầm trong tay là ngược
  với «Ai lấy chiếc giỏ?»).
- **Bộ nhớ truyện** lưu đáp án (`kids_auto.json` → `answer`); dòng «truyện gần đây» trong lời nhắc kèm «(đáp án: …)» để ý
  sau không lần nào cũng «hoá ra là Sóc Nhỏ».
- Test: thư mục tạm của việc Kaggle đặt lại được (`kaggle_job.JOB_TMP`) — hai test cùng dùng `/tmp/rm_job_0` chạy song song
  thì test này dời mất video của test kia (lỗi cũ, lộ ra khi phần dựng lâu hơn). `tests/test_v180.py`; cập nhật
  `tests/test_kids.py` (truyện mẫu có câu móc + đáp án), `tests/test_kids_variety.py`, `tests/test_v170.py`.

## 1.7.0 — Truyện bé giữ chân người xem Shorts: mở bằng mặt nhân vật, không thẻ tiêu đề, video 45-60 giây, cú cận mặt, ảnh bìa sạch, giờ YouTube 11:00 / 17:00 (30/11/2026)

YouTube Studio 30/11 (kênh «Kể Bé Nghe»): mỗi Short lên khoảng 1.000 lượt ngày đầu rồi đứng hẳn (400/430 lượt từ bảng tin
Shorts, 29 từ tìm kiếm) — YouTube đưa cho nhóm người xem thử rồi thôi đẩy. Video «Mèo Cam và những dấu chân ướt» dài 1:27,
xem trung bình 0:22 (25,8%); biểu đồ giữ chân phẳng tới giây ~3,5 rồi rơi còn ~57% ở giây 10, ~40% ở giây 14. Dựng lại
dòng thời gian bằng `render.plan`: câu móc 0-3,3 s, thẻ tiêu đề trắng 3,3-5,5 s đè nửa trên, cảnh 1 một ảnh đứng 8 giây,
câu dạy tiếng Anh có thể chen ở cảnh 1-2 — người xem rời đi đúng lúc móc hết và video «bắt đầu lại» bằng thẻ tiêu đề. Ảnh bìa
YouTube tự chọn một khung giữa video dính phụ đề («Lúc đó,»). Đối chiếu bài viết «De 1.800 a 2,3 milhões de views em 21
dias» (kênh Vida de Bloco, 29/11): khung đầu là mặt nhân vật đang phản ứng + tiêu đề đè lên, tiêu đề ngắn, ảnh bìa riêng,
giờ đăng cố định, soi giây biểu đồ rơi.
- **Mở đầu**: chữ móc to hiện ngay khung đầu (không mờ vào); **không còn thẻ tiêu đề** khi có câu móc (vẫn có khi không có
  móc); không in phụ đề câu móc (chữ to đã đủ, khung đầu sạch — `.srt` vẫn có câu móc); lời kể cảnh 1 vào ngay sau móc
  (`STORY_LEAD` 0,9 -> 0,6 s).
- **Ảnh móc cận mặt**: vẽ thêm ảnh thứ 9 — mặt + vai nhân vật chính lấp khung, cảm xúc theo câu móc (mặc định ngạc nhiên),
  cầm đồ vật chính nếu câu móc không nói nó đang mất, nền bối cảnh mờ, LoRA nhân vật (`prompts.hook_image_prompt`); bộ kiểm
  ảnh soát đúng một bạn, áo đúng màu. Lưu `hook.png` cạnh 8 ảnh cảnh. ~35 giây GPU mỗi truyện. Không vẽ được thì clip móc dùng
  ảnh cảnh biến cố như cũ.
- **Cú cận mặt giữa cảnh** (`render.punch_plan`): cảnh dài ≥ 3,4 giây được cắt làm hai cú máy — ảnh rộng (Ken Burns như cũ)
  rồi cắt thẳng vào mặt nhân vật chính của cảnh, ở chỗ hết câu gần giữa cảnh (không có thì dấu phẩy, rồi giữa cảnh), mỗi cú
  ≥ 1,5 giây. Khung mặt lấy từ OWLv2 đã dò lúc kiểm ảnh (`images.norm_heads`, lưu trong `stats["heads"]`), phóng để đầu
  chiếm ~42% bề ngang (1,35-2 lần); không có khung đầu thì phóng giữa ảnh 1,35 lần. Hình đổi mỗi 2-4 giây thay vì 8-10,
  không vẽ thêm ảnh. `KIDS_FX=off` thì không cắt.
- **Video 45-60 giây** (trước 60-88): truyện 80-115 chữ (trước 130-200), cảnh 6-22 chữ, 1-3 câu; **2 từ tiếng Anh** (trước
  3); đệm giữa cảnh 0,55 s (trước 0,7), cảnh ngắn không bị kéo thành 5 giây hình đứng (`SCENE_MIN` 3 s); `MAX_LEN` 62 s, QA
  35-88 s (trần giữ như cũ: phiên Kaggle gửi từ bản cũ còn giữ chỗ lúc cập nhật vẫn thu về được). Truyện mẫu trong lời nhắc rút còn ~105 chữ (model viết dài theo mẫu); grammar llama.cpp cảnh 30-150 ký tự.
- **Không dạy từ ở cảnh 1-2** (15 giây đầu): đồ vật chỉ nhắc ở đó thì dạy ở cảnh êm sau («trái banh đó tiếng Anh là
  ball»); lời chào không nhắc trong truyện dạy ở cảnh 4 (trước cảnh 1); `choose_words` xếp từ chỉ có ở cảnh 1-2 sau cùng.
- **Ảnh bìa sạch** (yêu cầu 30/11: «hình đại diện không nên có phụ đề»): ảnh cận mặt (không có thì ảnh cảnh móc) + chữ móc
  vàng viền tối ở phần trên, 1080x1920 (`cards.cover_image`), không còn cắt khung từ video. Facebook nhận ảnh này như trước.
- **Ảnh bìa Short trên YouTube**: kênh bé gửi kèm ảnh bìa khi xếp video; bot chờ 10 phút, hỏi `uploadStatus`, xử lý xong mới
  `thumbnails.set` (YouTube bỏ qua ảnh bìa đặt trước lúc xử lý xong), chưa xong thì hỏi lại mỗi 15 phút (tối đa 8 lần).
  YouTube từ chối (403: kênh chưa xác minh số điện thoại / chưa được đặt ảnh bìa Shorts) thì thôi đặt cho kênh đó 7 ngày và báo
  admin một lần cách chọn khung đầu (sạch) trong ứng dụng YouTube. Lỗi ảnh bìa không đụng tới video. Kênh bếp như cũ.
- **Tiêu đề YouTube = câu móc** («Ai làm chiếc giỏ của Gấu Nâu tự lăn đi?», ≤ 60 ký tự, không thì tên truyện), không đuôi
  `KIDS_TITLE_TAG` — bảng tin Shorts chỉ hiện vài chữ đầu. Lời nhắc dặn câu móc tối đa 50 ký tự. Facebook giữ tiêu đề cũ
  (`prompt_engine.platform_post(..., yt_title=)`, `prompts.yt_title`).
- **Giờ YouTube mặc định 11:00, 17:00** (`KIDS_YT_TIMES`; trước 07:30 — bé đang ở trường — và 20:30 — bé sắp ngủ): YouTube
  đẩy Short cho nhóm thử trong vài giờ đầu nên chọn giờ mà 2-3 giờ sau đó bé đang cầm điện thoại. Đã lưu giá trị cũ trong
  Cài đặt thì đổi tay (mục 🧸 Truyện bé).
- Test: `tests/test_v170.py`; cập nhật `tests/test_kids.py` (truyện mẫu ngắn, 2 từ, cảnh dạy từ, kế hoạch 62 s, ảnh thứ 9).

## 1.6.3 — Tải video chậm / lỗi: truyện bé trên GPU nhẹ còn một nửa, yt-dlp nối lại khi mạng đứt, tải Kaggle 8 luồng (29/11/2026)

Log 28-29/11: job 21 tải video truyện bé 81 MB từ Kaggle về mất 49 phút (4 luồng, đứt 160 lần, nửa đêm), job 22 sáng hôm
sau cũng 81 MB nhưng 8 phút; job 23 (Facebook reel 17 MB, 40 KB/s) hỏng ngay khi CDN cắt kết nối ở 14%. Mạng Botkeep tới
bên ngoài vốn chậm và đứt theo giờ; ba sửa dưới đây giảm phần phải tải và không để một lần đứt làm hỏng job.
- **Video truyện bé mã hoá bằng GPU không giữ trần 5,5 Mbps** (lỗi từ 1.5.0): profile «kids» đặt `-cq` + `-b:v 0`, mà FFmpeg
  ở chế độ CQ của h264_nvenc bỏ bitrate trung bình lẫn VBV (nvenc.c: «CQ mode shall discard avg bitrate/vbv buffer
  size»), bản FFmpeg trên Kaggle vì thế không giữ `-maxrate` — video 87 giây vẫn 81 MB (7,5 Mbps) như trước 1.5.0. Giờ
  «kids» trên GPU đi theo bitrate: `-b:v 4000k` (1080x1920; 2200k ở độ phân giải thấp hơn), trần 5,5 / 3 Mbps giữ nguyên
  → chừng 45 MB, tải về nhanh gần gấp đôi. Trên CPU (Botkeep) vẫn x264 crf 21 như cũ; profile bếp trên GPU vẫn `-cq`.
  Ảnh hoạt hình màu phẳng, Facebook / YouTube mã hoá lại nên 4 Mbps đủ.
- **yt-dlp thử lại khi mạng đứt**: gọi yt-dlp qua API thì mặc định *không* thử lại (`retries=0`; dòng lệnh mặc định 10),
  nên một lần «HTTP/2 stream reset» là `Tải video lỗi` ngay. Mọi lời gọi tải / xem video / tải nhạc giờ thử lại 10 lần
  (nghỉ 3, 6, … tới 30 giây), tải tiếp phần còn thiếu (`.part` + Range) như tải output Kaggle; trình tải «⬇️ Chỉ tải về»
  giữ 3 lần như cũ. `rmvideo/media/fetch.py` (`DL_RETRIES`).
- **Tải output Kaggle 8 luồng** thay vì 4 (`kaggle_api.DL_PARTS`): mỗi kết nối từ Botkeep tới Google Storage bị nghẽn
  riêng (~20-60 KB/s, nửa đêm ~7 KB/s), thêm luồng là cộng thêm tốc độ; đứt vẫn nối lại từng đoạn như cũ.
- Test: `tests/test_v163.py`.

## 1.6.2 — YouTube truyện bé: tuỳ chọn khai «dành cho trẻ em» (mặc định tắt), tiêu đề bỏ #Shorts (28/11/2026)

Yêu cầu 28/11: video kênh YouTube truyện bé khai «dành cho trẻ em» thì không có lượt xem nào; đổi sang «không dành cho trẻ
em» trong YouTube Studio thì bắt đầu có view. Đưa lựa chọn này vào cài đặt, đồng thời bỏ «#Shorts» trên dòng tiêu đề.
- **Cài đặt mới «YouTube: khai «dành cho trẻ em»»** (`KIDS_YT_MADE_FOR_KIDS`, mục 🧸 Truyện bé): `0` = video thường (mặc
  định mới), `1` = khai dành cho trẻ em như trước. Áp dụng cho Shorts từng truyện và video tổng hợp tuần; bot đọc lúc tải
  lên nên cả video đang chờ trong hàng YouTube cũng theo giá trị mới, không cần khởi động lại. Kênh bếp vẫn luôn khai
  không. Video đã đăng thì đổi trong YouTube Studio (bot chỉ có quyền tải lên, không sửa được video cũ).
- Lưu ý: chính sách YouTube / luật COPPA (Mỹ) yêu cầu khai «dành cho trẻ em» khi nội dung hướng tới trẻ nhỏ; YouTube có thể
  tự đổi lại và xử lý kênh khai sai. Chủ kênh tự cân nhắc khi chọn `0`.
- **Tiêu đề YouTube không còn «#Shorts»** (cả kênh bếp lẫn kênh bé): video dọc ≤ 3 phút YouTube tự xếp vào Shorts. Bài làm
  từ bản cũ và video đang chờ tải lên cũng được bỏ thẻ lúc tải (`youtube.clean_title`). Không mất chỗ cho #Shorts nên
  tiêu đề truyện bé nối đuôi từ khoá (`KIDS_TITLE_TAG`) được tới đủ 100 ký tự, và hashtag YouTube dùng đủ 15 chỗ.
- Test: `tests/test_v162.py`; cập nhật test cũ ở `test_youtube.py`, `test_v150.py`, `test_v160.py`, `test_v161.py`,
  `test_ban50.py` và ảnh chụp pipeline (dòng tiêu đề YouTube).

## 1.6.1 — Hashtag và từ khoá truyện bé: thẻ ba mẹ và bé hay tìm, Facebook 6 thẻ, YouTube 12 thẻ (27/11/2026)

Yêu cầu 27/11: thêm hashtag bé và người lớn hay tìm («cho bé», «bé học», «thiếu nhi», «hoạt hình») để Facebook và YouTube
hiển thị bài cho đúng người xem hơn.
- **Thẻ rộng lên đầu** (`KIDS_HASHTAGS` mặc định mới): #truyenchobe #hoathinh {truyen} #thieunhi #chobe #behoc
  #hoctienganhchobe #phimhoathinh #kebenghe {nhanvat} #mevabe #hoathinhthieunhi #truyenthieunhi #truyenkechobe #kidsstory
  #doiconon. Chỗ giữ {truyen} là thẻ theo nội dung truyện (AI gợi ý), {nhanvat} là tên nhân vật chính không dấu (#gaunau,
  #thotrang, #meocam, #socnho) để bé tìm theo nhân vật quen (`prompts.hashtags`).
- **Facebook 6 thẻ, YouTube 12** (trước 3 / 8; TikTok giữ 6, kênh bếp giữ 3 / 8). YouTube bỏ qua HẾT hashtag khi một video
  có hơn 15, nên bot luôn giữ tổng (kể cả #Shorts và thẻ có sẵn trong mô tả) trong 15 (`prompt_engine.YT_HASHTAG_MAX`).
- **Từ khoá cho ba mẹ** (`KIDS_KEYWORDS` mặc định mới): thêm «phim hoạt hình cho bé», «bé học tiếng Anh», «truyện cho bé ngủ
  ngon», «truyện kỹ năng sống cho bé», «video cho bé», «mẹ và bé». Dòng 🔎 cuối mô tả Facebook / YouTube lấy từ đây; thẻ (tags)
  YouTube xếp cụm có dấu này trước hashtag không dấu.
- Video tổng hợp tuần (1.6.0) dùng 12 hashtag đầu.
- Ô «Hashtag cố định» / «Từ khoá tìm kiếm» đã sửa trên web thì bot giữ giá trị của bạn; muốn dùng mặc định mới thì gõ «-»
  vào ô đó rồi Lưu. Danh sách tự đặt không có chỗ giữ vẫn xếp như 1.5.0.
- Test: `tests/test_v161.py`; cập nhật test thứ tự thẻ cũ ở `test_kids.py`, `test_v150.py`.

## 1.6.0 — Video tổng hợp truyện bé hằng tuần cho YouTube (27/11/2026)

Kênh YouTube truyện bé chỉ có Shorts từng truyện, mà kênh thiếu nhi lớn lên nhờ video dài bé xem liền mạch (TV, máy tính bảng,
điện thoại của ba mẹ). Video vẫn khai «dành cho trẻ em» như chính sách YouTube yêu cầu với nội dung cho bé 3-6 tuổi.
- **Mỗi tuần một video tổng hợp** (`rmvideo/app/kids_weekly.py`, cài đặt `KIDS_WEEKLY`, mặc định `CN 08:00`): bot ghép các
  truyện đã lên YouTube trong tuần thành một video dài, ghép lúc 02:00 và hẹn YouTube công khai 08:00 Chủ nhật. Tối đa
  `KIDS_WEEKLY_MAX` = 14 truyện (cả tuần với 2 truyện mỗi ngày, khoảng 18 phút); dưới 3 truyện thì dồn sang tuần sau.
- **Nối thẳng, không mã hoá lại**: vài giây trên Botkeep, không tốn giờ GPU. Chỉ nối các file cùng khuôn kể cả extradata
  H.264 / AAC (ffprobe `-show_data_hash`): file khác khuôn nối thẳng sẽ lỗi hình, nên bị để lại.
- **Mục lục, từ khoá, ảnh bìa**: mô tả có dòng «0:00 Tên truyện» cho từng truyện (YouTube tự chia chương), các từ tiếng Anh
  bé học, câu giới thiệu, CTA, từ khoá và hashtag của kênh; tiêu đề «Tuyển tập 3: 14 truyện hoạt hình cho bé | <đuôi từ
  khoá>». Ảnh bìa 1280x720 ghép thẻ tiêu đề của 3 truyện đầu (`youtube.set_thumbnail`).
- **Kênh chưa xác minh số điện thoại**: YouTube từ chối video dài hơn 15 phút và không nhận ảnh bìa riêng. Bot hỏi
  `channels.status.longUploadsStatus` trước khi ghép: chưa được phép thì cắt còn dưới 15 phút (truyện mới nhất dời sang tuần
  sau) và báo admin cách xác minh (youtube.com/verify); ảnh bìa lỗi thì ghi chú, YouTube tự chọn khung.
- **Giữ file tới lúc ghép**: bộ dọn ổ chỉ giữ ~`OUT_MAX_MB` video mới nhất trong outputs/, truyện đầu tuần bị xoá trước Chủ
  nhật. Mỗi truyện vừa xếp lên YouTube được liên kết cứng vào `kids_library/` (không tốn thêm chỗ khi file gốc còn); ghép
  xong thì xoá, video tổng hợp xoá khi YouTube đã nhận. Lúc cao nhất kho chiếm khoảng 1 GB (14 truyện + video tổng hợp
  chờ tải lên); truyện chờ quá 3 tuần bị bỏ. Lần chạy đầu sau khi cập nhật: truyện đã đăng trong 8 ngày qua mà file còn
  được đưa vào kho luôn, khỏi chờ thêm một tuần.
- Lệnh console `kids_weekly` (trạng thái, cũng hiện ở mục 🧸 Truyện bé) và `kids_weekly_now` (ghép ngay các truyện đã lên
  YouTube và đăng luôn, để thử). Hàng chờ YouTube nhận mục có khoá, nhãn, ảnh bìa riêng và link video dài (youtu.be).
- Test: `tests/test_v160.py` (lịch + cài đặt, kho liên kết cứng, ghép thật bằng ffmpeg cùng khuôn / khác khuôn / Shorts lên
  sau, mục lục, ảnh bìa 1280x720, khai dành cho trẻ em, tuần thiếu truyện, ghép lỗi, giới hạn 15 phút, số tuyển tập, đưa
  truyện cũ vào kho, dọn file, tải video dài + ảnh bìa với máy chủ Google giả).

## 1.5.3 — Bộ nhớ truyện bé: đồ vật của ý tới người viết, nhớ cốt truyện mọi truyện, một tuần truyện gần nhất (27/11/2026)

Soát lại cách bot nhớ truyện đã làm (câu hỏi 27/11: «các bài kênh bé đã làm và từ vựng có được lưu để tránh lặp ý không»).
Vẫn như cũ: bộ ba bài học / bối cảnh / xung đột không lặp 30 ngày, khung truyện và nhân vật chính xoay vòng, 3 từ tiếng Anh
xếp theo lần dạy gần nhất (kho 102 từ, một từ quay lại sau ~2 tuần), mô típ và đồ vật chính của 4 truyện gần nhất cấm dùng
lại, bộ nhớ `kids_auto.json` giữ 400 truyện. Ba chỗ hở sửa trong bản này:
- **Đồ vật của ý truyện tới người viết**: bước nghĩ ý chọn ĐÚNG 3 đồ vật (1.4.2) nhưng flow chỉ giữ kiểu / tiêu đề / ý /
  màu nhạc, nên câu «Ý này dùng: …» chưa bao giờ xuất hiện trong lời nhắc viết (job 12-15). Giờ `brief["pitch"]["things"]`
  đi theo ý.
- **Truyện viết không qua bước nghĩ ý vẫn nhớ cốt truyện**: nghĩ ý lỗi (Gemini quá tải) hay Qwen viết trên Kaggle thì bộ
  nhớ chỉ còn tiêu đề, lượt nghĩ ý sau không biết chuyện gì đã kể. Giờ `story.premise_of` tóm cảnh mở đầu … cảnh kết
  (≤ 240 chữ) ghi vào `premise` như ý đã chọn.
- **Một tuần truyện gần nhất**: lời nhắc nghĩ ý và chấm thấy 14 truyện (`story.RECENT_IDEAS`; trước 6 = 3 ngày với 2
  truyện/ngày); trùng tiêu đề so với CẢ bộ nhớ thay vì 6 truyện. Không có ý (viết thẳng) thì lời nhắc viết cũng kèm 14 dòng
  «tiêu đề — ý» này (`brief["recent"]`, sang cả Kaggle cho Qwen); có ý rồi thì không kèm (ý đã chọn khác các truyện cũ).
- **Soát lại toàn bộ 1.5.0 → 1.5.2** (reviewer độc lập đọc hết diff + tự soát; bộ test 1055 xanh): ba chỗ sửa thêm.
  - *Bản ngắn tắt tiếng gốc sai chỗ khi không tách giọng* (lỗi có từ trước 1.5.0, đúng trường hợp Botkeep: máy chậm nên
    tách giọng bị bỏ qua, bot dùng cổng tắt tiếng): `_enter_short` giữ nguyên việc tiếng nền của bản đầy đủ, mà cổng tính
    theo TRỤC RA của bản đầy đủ nên áp lên bản ngắn là lệch — tiếng người gốc có thể lọt ở bản ngắn. Giờ bản ngắn tính lại
    cổng theo kế hoạch của nó (file tiếng nền đã tách, trục gốc, vẫn dùng chung). Ảnh chụp pipeline
    `short_version_after_full` cho thấy rõ: cổng của bản ngắn trước là các mốc 1-117s của bản đầy đủ, nay là 0-63s của
    chính nó.
  - *Tải model VAD có hạn chờ*: 30 giây mỗi lần đọc mạng (trước `urlretrieve` không hạn: mạng treo là job treo), tải hỏng
    thì một giờ sau mới thử lại (trước: mỗi job bếp không tách giọng tải lại cả hai địa chỉ); cổng vẫn theo mốc lời máy nghe.
  - *Đoạn lời ngắn ở đúng ranh giới khối chèn bị bỏ oan* ở mức dựng mạnh: `seg_out` (1.5.0) lùi mốc 0,02-0,04s để đoạn
    không phủ lên khối, bộ lọc «đoạn còn nguyên» đòi đủ 95% độ dài nên đoạn dưới 0,4-0,8s («Rồi.») mất lời; giờ trừ hao
    (`remake.strong_segments`).
  - *Góp ý Codex trên PR #30*: Google gỡ model chính (404 kèm tên model thay thế) mà model thay thế quá tải thì sổ bận
    (1.5.2) ghi nhầm model đã gỡ, lượt sau lại chờ model mới. Giờ ghi đúng model vừa gọi; model thay thế trùng một model
    dự phòng thì lượt đó không gọi lại (`tests/test_v152.py`).
- Test: `tests/test_v153.py` (ý tới người viết qua flow, tóm cốt truyện, bộ nhớ không ý, 14 truyện + trùng tiêu đề cả bộ
  nhớ, lời nhắc viết; bản ngắn tính lại cổng, tải model VAD có hạn + nhớ lỗi, đoạn ngắn ở ranh giới khối).

## 1.5.2 — Gemini 503 «high demand»: đổi model ngay khi Google giữ yêu cầu lâu, sổ model quá tải dùng chung (27/11/2026)

Log sáng 27/11 (job 15 truyện bé, bước nghĩ ý truyện): Gemini 4 Hydrogen trả 503 «This model is currently experiencing
high demand» lúc 08:03:56 rồi 08:04:47 — Google GIỮ mỗi yêu cầu 28-48 giây rồi mới từ chối, không phải lỗi trả ngay như cơn
quá tải 25/11. Với 5 lượt thử lại (1.4.11) mỗi model mất ~4 phút chết trước khi đổi sang flash-lite; ý truyện 2 lượt, rồi
bản nháp lại chờ tiếp. Lỗi ở phía Google (model preview thiếu máy, cắt bớt yêu cầu — Google nói 503 không theo gói trả phí),
bot không sửa được nguồn, chỉ sửa cách chờ:
- **Không thử lại model đang xếp hàng**: một lượt lỗi mà Google giữ quá `HELD_MAX` = 20 giây là sang model dự phòng ngay
  (log «Gemini … lỗi tạm (503 …) sau 28s chờ: không thử lại model này nữa»); cộng chung một model không thử lại quá
  `RETRY_BUDGET` = 60 giây (lượt kế dự kiến xong = đã mất + nghỉ + lâu bằng lượt vừa lỗi). Lỗi trả ngay vẫn đủ 5 lượt /
  45 giây như 1.4.11. Job 15 theo luật mới: Hydrogen 28 giây rồi sang flash-lite, thay vì ~4 phút.
- **Sổ model quá tải dùng chung** (`prompt_engine.note_busy / is_busy`, 15 phút): model nào hết lượt thử lại vì quá tải /
  hết lượt / quá giờ thì mọi lượt gọi Gemini sau đó (kênh bếp gọi ~10 lượt mỗi job: kịch bản, lời theo đoạn, soát, hook,
  bài đăng) đi thẳng model dự phòng (`GEMINI_FALLBACK_MODELS`) thay vì lượt nào cũng chờ model chính; mọi model đều bận
  thì vẫn thử như cũ; model dự phòng đã bị Google gỡ (404) vẫn bị bỏ qua như 1.4.6. Sổ 15 phút của truyện bé (1.4.3,
  `writer.mark_down / is_down`) nay là sổ này: flash-lite quá tải ở kênh bếp thì truyện bé biết và ngược lại.
- Không đổi cấu hình. Nếu Hydrogen quá tải liên miên cả ngày: Cài đặt → truyện bé → **KIDS_GEMINI_MODEL** đặt
  `gemini-3.6-flash` (hoặc để trống = `GEMINI_MODEL`); để nguyên thì bot vẫn ưu tiên Hydrogen và tự lùi về flash-lite.
- Test: `tests/test_v152.py` (đồng hồ giả: giữ 28 giây -> 1 lượt rồi đổi model; trả ngay -> 5 lượt; giữ 10 giây -> 3 lượt;
  429 / 400 giữ luật cũ; sổ bận bỏ qua model chính tới hết 15 phút; mọi model bận vẫn thử; model gỡ 404 khi model chính
  bận; model riêng truyện bé vào sổ chung; ý truyện bỏ qua model trong sổ).

## 1.5.1 — Gộp hai bản sửa chưa từng vào nhánh chính: 1.4.16 (Gemini quá giờ) và 1.0.2 (soát video mực) (26/11/2026)

Hai nhánh làm việc được đẩy thêm commit SAU khi PR của chúng đã gộp (1.4.16 trên nhánh PR #27 ngày 26/11, 1.0.2 trên nhánh
PR #12 ngày 18/11), nên các sửa này chưa bao giờ vào nhánh chính và không có trong zip Botkeep nào từ 18/11 tới 1.5.0.
- **1.4.16 — Gemini quá giờ cũng dừng job thay vì dựng kịch bản mẫu** (góp ý Codex PR #27): lỗi quá giờ của Gemini
  (TimeoutError) có lời lỗi rỗng nên không được coi là lỗi tạm thời — mọi nhà cung cấp quá giờ thì video «đọc một mạch»
  vẫn dựng kịch bản mẫu (như job 9 ngày 25/11 với 503), và log in cả traceback. Giờ quá giờ đi cùng đường với 503 / hết
  lượt: job dừng, báo «gửi lại link sau vài phút», log một dòng.
- **1.0.2 — sửa theo soát video mực của job 2 (18/11), ghép vào mã hiện tại** (mục «## 1.0.2» bên dưới ghi chi tiết; 26 test
  của bản đó chạy nguyên trên mã 1.5.1):
  - Không còn đọc một định lượng hai lần: đoạn nói trước «định lượng + nguyên liệu» của đoạn khác (`anticipated_items`,
    đọc từng cặp định lượng, nguyên liệu bằng `ingredients.spans`) bị bắt viết lại, vẫn còn thì bỏ vế đó; video dài chia lô
    soát thêm một lượt sau khi ghép.
  - Không nhắc nguyên liệu khi chưa cho vào (`early_items`: lời gốc tới ≥ 15 giây sau mới nói tới lần đầu; không tính đuôi
    tên món, câu sơ chế, câu hook, khúc điểm danh / tóm tắt); vẫn còn thì bỏ tên đứng ngay sau động từ nấu.
  - Không gọi «dĩa mực» khi mực còn trong nồi kể cả khi bản ngắn bỏ câu «trút ra dĩa»: `Remake.plate_kw` lấy mốc món lên dĩa
    trên toàn bộ lời gốc + bước «bày món» AI thấy (lấy mốc muộn hơn), gửi cho AI mọi lô.
  - Bản ngắn: thẻ điểm danh 1,2 giây mỗi món như bản đầy đủ; thiếu chỗ thì bớt món ít quan trọng thay vì bỏ cả khúc.
  - Câu chốt cuối video được lùi tới 1,5 giây để dứt trước màn kết (khúc tóm tắt thì không); phụ đề chữ cuối theo tới hết
    giọng thay vì tắt giữa chữ (`assemble.subtitle_until`).
  - Bắt thêm cụm 2 chữ lặp ở hai đoạn liền nhau («thơm lừng» 2 lần cách 7 giây); định lượng không tính là ý lặp.

## 1.5.0 — Tiếng gốc không lọt khi không tách giọng; truyện bé: từ khoá, CTA, giờ YouTube riêng (26/11/2026)

Video 13 (trứng kho quẹt, 26/11): Kaggle không cấp GPU trong 8 phút, máy Botkeep quá chậm nên không tách giọng; cổng tắt
tiếng gốc chạy theo mốc lời của Groq Whisper mà máy nghe bỏ câu cuối «Và đây là series…» -> giọng người gốc lọt nguyên 2 giây
cuối (42,8-44,9s). Cùng job: khối điểm danh nguyên liệu + TÓM TẮT chiếu ở giây 4-16, trước cả các bước nấu; lời đọc «nấu chừng
1.5 đồng là ăn được» (máy nghe nhầm, soát lời sửa «1.5 phút» bị bỏ); 14/16 câu hook bị loại vì «mất 1 người», «bịa cơm», dài
hơn mức xin.
- **Cổng tắt tiếng gốc gộp thêm quãng có tiếng người do Silero VAD nghe thẳng tiếng gốc** (`rmvideo/media/vad.py`, model ONNX
  2,3MB tải một lần về `models/`, kiểm SHA-256, chạy onnxruntime CPU 0,2 giây cho 47 giây audio): câu máy nghe bỏ sót vẫn bị
  tắt; không có mốc lời mà VAD nghe được thì cổng theo VAD (trước đây tắt cả bài). Ghi chú job «Tắt thêm N giây tiếng gốc…».
  VAD lỗi / không tải được model thì cổng theo mốc lời như cũ.
- **Khối điểm danh + tóm tắt không còn nhảy lên đầu video**: Whisper qua Groq cắt đoạn LIỀN NHAU (đoạn sau bắt đầu đúng lúc
  đoạn trước hết) nên `_sentence_start` lùi mãi về đầu video. Giờ chỉ lùi qua đoạn trước khi đoạn đó chưa kết câu, tối đa 6
  giây; câu đang nói chính là lời bước nấu cuối (có định lượng / thời gian) thì khối cuối chèn SAU câu đó (ngay trước cảnh
  món cuối), không bao giờ đứng ở nửa đầu video; câu cảm thán / chào kết vẫn chèn trước như bản 47. Đoạn máy nghe liền
  nhau: khúc side chèn đúng ranh giới làm đoạn sau «phủ» lên khối (đầu đoạn sau rơi về khúc trước) -> `EditPlan.seg_out`
  lùi mốc vào trong đoạn một chút khi thấy đoạn dài ra bất thường.
- **Lời bám hình hơn**: lời gốc hay mở câu bằng đệm dài («Sau khi nguyên liệu đã hòa tan thì mọi người đập vô cho mình 4
  quả trứng gà»: chữ «đập» ở giây thứ 2 của câu, lúc trứng mới hiện trên hình), lời mới bỏ đệm nên nói việc ngay đầu khe —
  lời đi trước hình 1-2 giây dù mốc câu đúng (video 13: «đập trứng» đọc xong trứng mới hiện, «đậy nắp» lúc còn đang đập
  trứng). Giờ `voiceplan.content_delay` tìm chữ nội dung đầu tiên của câu gốc (động từ nấu / nguyên liệu / con số) và chữ
  ấy trong lời mới, lùi lời mới cho hai chữ vang cùng lúc (chỉ lùi, tối đa 2,5 giây, không lấn khe sau). Thẻ điểm danh
  nguyên liệu không lấy cảnh «thấy» ở mấy giây đầu khi đó là món thành phẩm chiếu trước (thẻ «Hành tím» đè lên nồi trứng
  đã xong): lấy lúc nói tới nguyên liệu.
- **Số liệu máy nghe nhầm không còn chặn**: «1.5 đồng», «một người» (tiền / người / tuổi) ở video bếp không bắt lời mới phải
  giữ; soát lời được đổi đơn vị tiền sang đơn vị đo («1.5 đồng» -> «1.5 phút»), đổi giữa hai đơn vị đo (giọt -> muỗng) vẫn
  bị bỏ. Câu hook: không bắt giữ «1 người» của câu mở đầu nghe nhầm; «đưa cơm» không tính là bịa nguyên liệu (câu viết cùng kịch
  bản vẫn được «ăn với cơm trắng»); xin AI ít hơn trần 2 chữ vì AI hay viết dài hơn mức xin (job 13: xin 7-11, cả 8 câu 13-14).
- **Truyện bé không bị lệnh nghỉ GPU «Kaggle lâu không cấp máy» chặn** (job bếp chờ 8 phút rồi bỏ -> nghỉ 120 phút -> truyện
  bé trễ một giờ dù phiên kế được cấp máy sau 14 phút): truyện bé giữ chỗ được tới 4 giờ nên vẫn gửi; chỉ nghỉ khi Kaggle không
  cấp GPU (tài khoản chưa xác minh).
- **Video truyện bé nhẹ hơn**: profile mã hoá riêng (crf 21, trần 5,5 Mbps ở 1080p; ảnh hoạt hình màu phẳng, Facebook / YouTube
  mã hoá lại) thay cho balanced 9 Mbps: 77 MB / 87 giây (tải từ Kaggle về mất 10 phút) còn chừng một nửa.
- **Truyện bé dễ được tìm thấy hơn**: tiêu đề nối đuôi `KIDS_TITLE_TAG` («… | Truyện kể bé nghe, học tiếng Anh») khi còn chỗ
  trong 100 ký tự của YouTube; mô tả có dòng từ khoá `KIDS_KEYWORDS` và lời kêu gọi `KIDS_CTA`; YouTube nhận thẻ (tags) từ
  hashtag + từ khoá + tên kênh (trước đây không gửi thẻ; kênh bếp cũng nhận thẻ từ hashtag); `KIDS_HASHTAGS` mặc định xếp theo
  mức quan trọng (Facebook chỉ lấy 3 thẻ đầu: 2 cố định + 1 theo truyện). `KIDS_CTA` («Theo dõi {name} để mai nghe truyện mới
  nha!») được người kể đọc THAY câu «Hẹn gặp lại bé» sau phần ôn từ (không thêm giây) và in cam dưới bảng «Hôm nay bé học».
- **Giờ đăng YouTube tách khỏi Facebook** (`KIDS_YT_TIMES`, mặc định 07:30, 20:30; `KIDS_TIMES` Facebook mặc định mới 11:30,
  19:30): khung Facebook thứ k đi với khung YouTube thứ k cùng ngày (video làm trước một ngày nên giờ YouTube sớm hơn vẫn kịp);
  bài ngoài khung lấy khung YouTube gần nhất; giờ YouTube đã qua lúc video xong thì đăng ngay; trống = cùng giờ Facebook.
  Không nền tảng nào phạt đăng cùng giờ, nhưng lệch giờ thì mỗi bài có một «giờ ra mắt» riêng theo thói quen xem từng nơi (Shorts:
  bé xem lúc ăn sáng / sau bữa tối; Reels: ba mẹ lướt giờ nghỉ trưa / giờ kể chuyện) và so lượt xem hai bên được.

## 1.4.15 — Tải video Kaggle song song; Facebook lỗi không kéo YouTube theo (26/11/2026)

Log 26/11, truyện #10 (lần đầu sau khi kết nối YouTube kênh Kể Bé Nghe): Kaggle vẽ + dựng 15 phút, nhưng tải video
80 MB về Botkeep mất 48 phút — mỗi kết nối chỉ được 0,5-4 MB rồi đứt, nối lại 53 lần; rồi Fanpage truyện bé từ chối
«(#200) Subject does not have permission to post videos on this target», truyện tự động dừng và video 19:00 không lên
YouTube.
- **Tải video từ Kaggle bằng 4 kết nối song song** (mỗi kết nối một đoạn, đứt đoạn nào nối lại đoạn đó): mạng Botkeep
  giới hạn từng kết nối nên nhiều kết nối cộng dồn tốc độ. File nhỏ (< 8 MB) hay máy chủ không cho tải theo đoạn thì
  tải một luồng như cũ. Log gọn: thay ~50 dòng «tải output đứt…» bằng một dòng «tải xong N MB trong M phút (4 luồng,
  nối lại K lần)».
- **Bỏ trần 60 lần nối lại** khi lần nào cũng tải thêm được (truyện #10 xong ở lần thứ 54 — chậm thêm chút là hỏng cả
  phiên Kaggle 1 giờ); vẫn bỏ cuộc khi 6 lần liền không thêm được byte nào, hoặc quá 3 giờ.
- **Facebook dừng vì lỗi cấu hình (token / quyền / id Page) thì YouTube và gói TikTok vẫn theo lịch** — cả kênh bếp lẫn
  truyện bé; tin báo admin ghi «YouTube vẫn theo lịch (19:00 26/11)». Truyện đã dừng từ bản cũ (như #10) được xếp
  YouTube ngay lượt kế sau khi cài bản này. Sửa token xong gõ `kids_resume` thì chỉ đăng Fanpage, không đăng YouTube trùng.
- **«Thử token» kiểm thật quyền đăng**: trước chỉ đọc tên Page nên token người dùng / token thiếu quyền vẫn báo ✅. Giờ
  báo rõ khi token không phải của chính Page đó, hoặc thiếu `pages_show_list`, `pages_read_engagement`,
  `pages_manage_posts` (Facebook không cho tự kiểm quyền thì không chặn).

## 1.4.14 — Trang chính sách quyền riêng tư công khai để kết nối YouTube (26/11/2026)

- **Trang `/privacy` và `/terms` công khai** (không cần đăng nhập): Google Auth Platform giờ khoá nút «Publish app» tới
  khi trang Branding có link trang chủ và link chính sách quyền riêng tư, nên ứng dụng OAuth YouTube kẹt ở «Testing» và
  tài khoản Kể Bé Nghe bị chặn «Lỗi 403: access_denied». Trang nói rõ bot chỉ dùng quyền tải video lên và đọc tên kênh /
  lượt xem, token lưu trên máy chủ riêng, cách thu hồi quyền, tuân thủ Limited Use và điều khoản YouTube API.
- Chú thích ô «YouTube · Client ID» trong Cài đặt ghi đủ các ô cần điền ở Branding (trang chủ, chính sách, điều khoản,
  không tải logo) và cách qua trang «Google chưa xác minh ứng dụng này».

## 1.4.13 — Đổi tài khoản Kaggle lúc đang chạy; gõ sai lệnh console được gợi ý (25/11/2026)

Chuyển sang tài khoản traique (đo thật: cấp máy GPU 20 giây, 2×T4, có internet; kids_setup chờ 15 phút + chạy 45 phút,
0,7 giờ GPU). Bot khởi động lúc 14:40 còn token quetrai nên tự gửi kids_setup lên quetrai (kẹt hàng chờ ở đó) rồi mới đổi
token.
- **Đổi tài khoản Kaggle trong Cài đặt lúc bot đang chạy**: giờ nghỉ gửi GPU và kết quả «model truyện bé sẵn sàng» của
  tài khoản cũ bị bỏ, tài khoản mới được xét lại từ đầu (trước đây có thể mang theo 1–6 giờ nghỉ của tài khoản cũ).
- **Gõ sai lệnh console**: «kids_setup-status» (gạch ngang) chạy luôn; «kid_setup», «kids_check» được gợi ý lệnh gần nhất
  thay vì in cả trang trợ giúp.
- Video dài hơn chế độ đã chọn không còn tính là «lỗi tải video» trong `health`.
- **Truyện bé không còn bị thu kết quả hai lần**: job 7 (truyện đầu tiên trên traique: chờ máy 42 phút, chạy 14 phút, tải
  78 MB về mất 16 phút) tự thu được video nhưng mục giữ chỗ ghi từ lúc gửi (1.4.11) không được xoá, nên vòng tự động tạo
  job 8 tải lại cùng video thêm 15 phút. Có kết quả trong tay là bỏ mục giữ chỗ ngay.
- **Gửi việc lên Kaggle từ tốn như người dùng bình thường** (tài khoản quetrai bị kẹt hàng chờ sau một ngày bot gửi rồi
  xoá nhiều notebook; không giả làm trình duyệt — bot vẫn xưng đúng là client API):
  - Hỏi trạng thái thưa dần: chờ máy quá 2 phút hỏi mỗi phút, quá 10 phút mỗi 2 phút; đang chạy mỗi 30 giây. Job 7
    (chờ 42 phút + chạy 14 phút) từ ~170 lần hỏi còn ~60.
  - Nhớ thời gian chờ máy của phiên GPU gần nhất (3 giờ, theo từng tài khoản, tệp `kaggle_queue.json`): lâu hơn hạn của
    việc sắp gửi (bóc lời bếp 8 phút, dựng bếp) thì không gửi, làm thẳng trên Botkeep — hết cảnh gửi, chờ, rồi xoá
    notebook. Truyện bé (chờ được lâu, giữ chỗ) vẫn gửi và cập nhật số đo; phiên sau được cấp máy nhanh là gửi lại.
  - Phải bỏ phiên vì chờ quá lâu nhiều lần trong 24 giờ thì nghỉ dài dần: 1, 2, 4, tối đa 6 giờ (trước: luôn 1 giờ).
  - Bot chủ động không gửi thì ghi «Kaggle đang đông…», không tính là lỗi Kaggle trong `health` (cả phần của video dài
    và bản ngắn).
- Rà soát (code-review + security-review, 25/11 tối): truyện bé nhường Botkeep cho job khác (giữ chỗ sau 5 phút) không bị
  tính là «Kaggle chậm» (trước: job bếp vừa tới bị dồn lên Botkeep cả giờ); thu kết quả phiên giữ chỗ không ghi nhầm «chờ 0
  phút» che số đo thật; số đo hàng chờ xét mục mới nhất còn có ý nghĩa; nghỉ giữa hai lần hỏi (tới 2 phút) vẫn thấy Hủy /
  tắt bot trong 5 giây; mục giữ chỗ truyện bé giữ tới khi làm xong bài đăng (bot tắt lúc đang kiểm video thì chạy lại thu
  kết quả, không gửi lại cả phiên); `kaggle_check` xử lý notebook chưa có đầu ra; lệnh console giữ nguyên chữ hoa ở link.
  Security review: không phát hiện lỗ hổng mới.
- **Gemini quá tải (503) không còn cho ra video đọc kịch bản mẫu** (job 9, 25/11 tối: model chính lẫn dự phòng 503 trong
  ~20 giây thử lại → bot dựng 5-10 phút một video đọc «Bạn sẽ không tin nổi video này đâu…» vô dụng, log in hai traceback
  dài). Giờ: 503 thử lại 5 lần với 3+6+12+24 giây mỗi model (cơn quá tải thường vài phút); vẫn không được thì job dừng với
  «Dịch vụ AI đang quá tải / hết lượt tạm thời — gửi lại link sau vài phút» thay vì dựng kịch bản mẫu (key / model sai
  vẫn dùng mẫu + cảnh báo như cũ); lỗi quá tải / hết lượt ghi một dòng cảnh báo, chỉ lỗi lạ mới kèm traceback.
- **Kiểm tra lại API Gemini theo tài liệu Google (25/11)**: key dạng mới «AQ.…» (Google AI Studio cấp mặc định từ
  28/5/2026, gọi là auth key, chỉ dùng được cho Gemini API) chạy bình thường với bot — bot gửi key qua SDK google-genai
  3.6.1 (bản mới nhất), không cần sửa. Model bot dùng đều còn: gemini-3.5-flash-lite (viết lời), gemini-3.5-transcribe
  (bóc lời), gemini-4-hydrogen (nháp truyện bé, GA 12/11); gemini-3.1-flash-lite (dự phòng) Google hẹn tắt 7/5/2027;
  gemini-2.5-flash / 2.5-pro bị chuyển hướng từ 1/12/2026 (bot không dùng). Đo thật tối 25/11: 3.1-flash-lite, 3.8-flash
  và 4-hydrogen 503 «high demand» liên tục nhiều phút, 3.5-flash-lite thỉnh thoảng 503 — nên **thêm gemini-3.6-flash vào
  danh sách dự phòng mặc định** (1,2-1,7 giây khi đặt mức suy nghĩ «low»; để Google tự chọn thì 22-42 giây vì nghĩ dài).
  Gemini 3.x flash thường (3.5 / 3.6 / 3.8-flash) không truyền mức suy nghĩ thì bot đặt «low»; model -lite không nhận
  thinking_config nên giữ nguyên. gemini-3.5-flash giờ chỉ là tên cũ chuyển hướng sang 3.6-flash. Ai đã lưu ô «Model
  Gemini dự phòng» trong Cài đặt thì tự thêm `,gemini-3.6-flash`.

## 1.4.12 — Dựng hết RAM thì tự dựng lại; thấy tiến độ tải nguồn (25/11/2026)

Job 6 (TikTok 75s, 14MB): tải nguồn mất ~10 phút (các job trước 42–85 giây) mà chỉ thấy «Tải video (yt-dlp)»; Kaggle vẫn
không cấp máy GPU nên bóc lời trên Botkeep; tới bước dựng 720p thì ffmpeg bị hệ thống giết (tín hiệu 9, hết RAM) sau 27
phút làm job. Đo lại trên máy thật với đúng video đó: ffmpeg dựng chỉ cần 330–455 MB, bước phân tích hình ~110 MB — không
phải mã mới làm phình RAM (bộ dựng không đổi từ 21/11), nhưng máy Botkeep ~2 GB lúc đó không còn đủ.
- **ffmpeg dựng bị giết vì hết RAM → tự dựng lại một lần** ở chế độ 1 luồng (sau khi trả RAM), ghi chú cho người dùng; lần
  hai vẫn hết RAM thì báo rõ kèm số RAM. Huỷ job / tắt bot (cũng giết bằng tín hiệu 9) không bị hiểu nhầm là hết RAM.
- **Trước khi dựng trả RAM**: bỏ các phiên ONNX đã dùng xong (dò chữ, tách giọng, dò mặt — cần lại thì tự mở), dọn rác,
  trả bộ nhớ trống về hệ điều hành. Log ghi «Trước khi dựng: RAM trống … / giới hạn … , bot giữ …»; bị giết thì ghi thêm 5
  tiến trình chiếm RAM nhất để biết ai giữ.
- **Tải nguồn hiện tiến độ** «Tải video (yt-dlp) 42% của 14MB · 23 KB/s» (30 giây một lần) và ghi «Tải nguồn xong: 14MB
  trong 600s» — quá 2 phút thì cảnh báo mạng tới nền tảng video đang chậm.

## 1.4.11 — Không «dồn» phiên lên Kaggle; phát hiện Kaggle không cấp GPU (25/11/2026)

Tài khoản quetrai kẹt hàng chờ chạy nền GPU hơn 20 giờ (notebook mở tay vẫn có GPU ngay) sau một ngày bot gửi rồi bỏ nhiều
phiên; người dùng chuyển sang tài khoản khác và nhờ «đóng hết notebook đang chạy rồi mới chạy notebook tiếp theo».
- **Trước MỖI lần gửi phiên GPU, đóng hết phiên công việc còn xếp hàng / chạy** (`rmvideo-worker`, `rmvideo-kids`,
  `rmvideo-analyze` — bot chạy một phiên một lúc nên phiên nào còn đó đều là ma), trừ truyện bé đang giữ chỗ. Không đụng
  notebook model / nhạc / PhoWhisper.
- **Kaggle lâu không cấp máy thì nghỉ gửi phiên GPU mới 1 giờ** (một phiên phải bỏ hoặc giữ chỗ vì chờ máy quá lâu): bếp
  làm trên Botkeep, truyện bé không tạo job (lượt tự động báo «tạm nghỉ… thêm N phút»), thay vì job sau lại gửi, lại chờ,
  lại bỏ. Thu kết quả phiên đang giữ chỗ vẫn chạy bình thường.
- **Kaggle không cấp GPU** (tài khoản chưa xác minh số điện thoại: phiên chạy ngay nhưng bằng CPU, không có internet — đo
  thật 25/11): notebook thấy không có GPU thì ghi lỗi rõ ràng rồi thoát ngay (trước đây chạy hàng chục phút trên CPU rồi
  hỏng), bot nghỉ gửi phiên GPU 6 giờ và báo «tài khoản đã xác minh số điện thoại chưa?». `kids_setup` cũng dừng ngay.
- `kaggle_check` kiểm LoRA đúng trong notebook chạy tay (KIDS_KAGGLE_SOURCES), không còn báo nhầm `rmvideo-kids-models`.
- **Video dài hơn chế độ đã chọn** (job 5: TikTok 365s ở «remake nguyên ≤5 phút»): báo thẳng «Video dài 365s, vượt giới hạn
  300s» + nút cần bấm, không còn gói thành «Không tải được video TikTok… tải về máy rồi upload» (tải được, chỉ dài quá) và
  không gọi tikwm vô ích. Phần tải video không đổi từ 16/11.

## 1.4.10 — Nút «Xóa» / «Xóa tất cả» trong Hàng đợi & kết quả (25/11/2026)

- **Xóa từng job** (nút «Xóa» ở cột Trạng thái) và **«🗑 Xóa tất cả job đã xong»**: bỏ job khỏi danh sách VÀ xoá luôn trên
  máy cho nhẹ — video kết quả, bản ngắn, ảnh bìa, file tải lên của job, dòng trong jobs.db (bảng jobs + steps; nhật ký
  nguồn để xử lý khiếu nại bản quyền vẫn giữ). «Xóa tất cả» còn dọn job cũ chỉ còn trong jobs.db, video mồ côi trong
  outputs/ và file tải lên không job nào dùng, rồi thu nhỏ jobs.db.
- **Không xoá**: job đang chờ / chạy / chờ duyệt (bấm Hủy trước), video đang chờ đăng YouTube / gửi gói TikTok / tự động
  đăng Fanpage (bếp, truyện bé), truyện bé đang giữ chỗ Kaggle (Xóa tất cả bỏ qua; Xóa từng job thì bỏ luôn mục giữ chỗ),
  file vừa ghi (< 10 phút kết quả, < 1 giờ tải lên: có thể đang giao / đang tải). Chỉ xoá file trong outputs/, uploads_in/,
  work/ của bot. Cả hai nút đều hỏi lại trước khi xoá.
- API: `POST /api/jobs/{id}/delete` (409 kèm lý do khi không xoá được), `POST /api/jobs/clear`.
- Không xoá file mà job đang dở khác còn dùng (duyệt kịch bản: job render mới dùng chung file nguồn với job gốc); mã job
  không bao giờ cấp lại sau khi xoá (YouTube / TikTok chống đăng trùng theo mã job); không đọc được danh sách video chờ
  đăng thì không xoá gì; xoá truyện bé đang giữ chỗ thì bỏ luôn phiên Kaggle đó.

**Rà soát 1.4.8–1.4.10 (25/11):**
- Bỏ phiên Kaggle chỉ xoá notebook khi phiên CÒN xếp hàng / chạy (phiên đã xong giữ đầu ra — tiếng nền đã tách mà lần dựng
  sau dùng lại — và log), xoá trong luồng nền (Hủy / tắt bot không phải chờ mạng); gắn đầu ra phân tích mà Kaggle từ chối
  thì gửi lại không gắn (phiên dựng tự tách lại) thay vì đổ về Botkeep.
- `kids_setup` (nút web, lệnh, tự chạy lúc khởi động) không bao giờ dọn phiên của job khác; Kaggle kín phiên thì báo chạy
  lại sau. Dọn phiên ma chỉ đụng 3 notebook công việc và đợi 10 giây cho Kaggle nhả chỗ rồi mới gửi lại.
- Hủy / tắt bot lúc truyện bé đang chờ chỗ GPU có tác dụng ngay (trước đây luồng nền vẫn gửi notebook và giữ chỗ cho
  truyện đã huỷ).
- LoRA tải theo mã commit (không theo nhánh), có thời hạn kết nối; `kaggle_check` kiểm file LoRA có thật trong notebook.
- Model Gemini bị coi là «đã gỡ» chỉ khi lỗi đúng là 404 / NOT_FOUND (không nhầm «retry in 40.404s» của lỗi 429).
- Khởi động: tự chạy kids_setup lỗi không làm bỏ qua bước đẩy lại kho nhạc; nút «setup» trên web không chặn vòng sự kiện;
  Kaggle lỗi lúc hỏi dataset kho nhạc thì 5 phút sau mới hỏi lại.

## 1.4.9 — Tự nhận ra và tự khôi phục khi tài nguyên trên Kaggle bị xoá (24/11/2026)

Người dùng lỡ xoá hết «Your Work» trên Kaggle (notebook + có thể cả dataset).
- **Notebook công việc** (`rmvideo-worker`, `rmvideo-kids`, `rmvideo-analyze`, `rmvideo-music`): bot tự tạo lại ở lần gửi
  sau, không cần làm gì.
- **Model truyện bé** (`rmvideo-kids-models`): không tự tạo lại được vì tốn ~1 giờ GPU, cần người gõ `kids_setup`. Thiếu
  model thì job truyện bé dừng NGAY với lời nhắc «gõ kids_setup» (không viết truyện / gửi Kaggle vô ích), lượt tự động
  không tạo job (khỏi 3 lần lỗi liền -> dừng tự động); đang chạy kids_setup thì báo «đang chuẩn bị model».
- **LoRA nhân vật**: `kids_setup` giờ tải luôn file LoRA từ repo GitHub công khai (Git LFS, 164 MB, kiểm sha256) vào đầu
  ra notebook model; mất dataset `rmvideo-kids-lora` thì phiên dựng dùng bản đó (trước đây vẽ không LoRA). Không cần token
  Kaggle ngoài Botkeep, không cần chạy `scripts/push_kids_lora.py`.
- **Kho nhạc** (`rmvideo-kids-bgm`, `rmvideo-cook-bgm`): dataset mất mà library.json vẫn ghi «đã đẩy» thì phiên dựng gắn một
  dataset không còn. Giờ bot hỏi Kaggle (nhớ 1 giờ), mất thì tự đẩy lại kho từ bản trên Botkeep.
- **Lệnh `kaggle_check`**: kiểm model truyện bé, LoRA, kho nhạc, nguồn tự đặt trong KIDS_KAGGLE_SOURCES, PhoWhisper (nếu
  chọn) và tự đẩy lại kho nhạc bị mất. Lúc khởi động bot cũng kiểm và ghi cảnh báo nếu thiếu.
- **Khởi động mà notebook model truyện bé không còn thì TỰ chạy `kids_setup`** (người dùng nhờ ngày 24/11): chỉ khi thật sự
  mất (đang chạy / lỗi thì không gửi lại), còn ≥ 75 phút GPU trong tuần, đang dùng notebook mặc định.

## 1.4.8 — Kaggle kín 2 phiên GPU thì xoá phiên «ma» rồi gửi lại; model Gemini đã gỡ không chặn bước nghĩ ý (24/11/2026)

Theo log tối 24/11 (job 4 truyện bé hỏng sau 3,5 phút).
- **«Maximum batch GPU session count of 2 reached»**: Kaggle chỉ cho 2 phiên GPU xếp hàng / chạy cùng lúc. Phiên bot đã bỏ
  (chờ máy quá lâu rồi dựng trên Botkeep, hay bị huỷ) vẫn nằm trong hàng chờ và chiếm chỗ tới khi được cấp máy — giờ cao
  điểm là nhiều giờ. Giờ (1) khi bỏ một phiên bot **xoá notebook** đó (`DeleteKernel`, cách duy nhất qua API công khai để
  bỏ phiên; notebook được tạo lại ở lần gửi sau), trừ notebook đang có phiên truyện bé giữ chỗ; (2) gửi mà bị từ chối vì kín
  phiên thì xoá các notebook của bot còn phiên xếp hàng / chạy (đều là phiên ma: bot chỉ chạy một phiên một lúc) rồi gửi
  lại; truyện bé vẫn kín thì chờ tới 75 phút (2 phút gửi lại một lần), bếp thì dựng trên Botkeep như khi chờ máy quá lâu.
- **Model dự phòng Google đã gỡ không làm hỏng bước**: `gemini-2.5-flash-lite` (mặc định cũ trong GEMINI_FALLBACK_MODELS)
  trả 404 «no longer available» → bước nghĩ ý truyện bỏ dù lỗi thật là quá tải. Giờ model 404 bị bỏ khỏi danh sách dự
  phòng cho tới khi bot khởi động lại (và ghi log để sửa Cài đặt), lỗi báo ra là «quá tải» của model chính; mặc định chỉ
  còn `gemini-3.1-flash-lite`. Ai đã lưu Cài đặt với giá trị cũ thì sửa ô «Model Gemini dự phòng».

## 1.4.7 — Rà soát toàn bộ mã (4 tổ kiểm song song) (24/11/2026)

Sửa theo kết quả rà soát: giữ chỗ Kaggle, nhạc Lyria, dựng bếp, cấu hình / đóng gói.
- **Giữ chỗ Kaggle (truyện bé):**
  - Mọi phiên truyện bé dùng chung một notebook: đang có phiên giữ chỗ mà gửi truyện mới là mất phiên đó (và tốn GPU gấp
    đôi). Giờ `kids_now` / lượt tự động từ chối làm truyện mới khi còn phiên giữ chỗ; gửi lên Kaggle cũng chặn ở tầng dưới.
  - Mục giữ chỗ giữ tới khi job thu kết quả XONG (trước đây xoá ngay khi tạo job thu: job thu đứt mạng là mất video đã dựng).
    Job thu lỗi thì lượt sau thu lại, tối đa 3 lần rồi báo admin.
  - Mục giữ chỗ ghi ngay từ lúc gửi phiên (bot tắt lúc đang tải kết quả 15–20 phút vẫn còn mục để chạy lại thu về); lỗi
    thật sau khi gửi (video không đạt, sai mã) thì bỏ mục.
  - Người dùng bấm Hủy thì bỏ cả mục giữ chỗ (trước đây bot vẫn làm tiếp và giao truyện đã huỷ); log ghi đúng là phiên có
    thể vẫn chạy nếu được cấp máy trước hạn (Kaggle không có lệnh huỷ).
  - Phiên đang chạy mà hỏi trạng thái lỗi mạng sau hạn thì không bị bỏ nhầm; job quá hạn khi đang giữ chỗ báo «⏳ … giữ chỗ»
    thay vì «❌ … thử chất lượng fast»; thông báo giữ chỗ nêu đúng lý do (chưa cấp máy / chưa xong).
  - Ghi `kids_auto.json` có khoá (luồng Kaggle và vòng tick không ghi đè nhau).
- **Nhạc Lyria:**
  - Tên bài chốt lúc ghi vào kho (trong khoá), không phải lúc bắt đầu tạo: Botkeep tạo nền và notebook Kaggle cùng làm một màu
    không còn đè bài nhau; mã hoá ra file tạm rồi mới đưa vào kho, wav / m4a dở được dọn.
  - Notebook nhạc: bot khởi động lại giữa chừng thì lần sau **nối lại** phiên đã gửi (lưu mã lần gửi), không gửi lại từ đầu;
    không gửi đè khi phiên cũ còn chạy; bot tắt thì luồng chờ Kaggle dừng trong 30 giây (trước đây giữ tiến trình tới 5 phút).
  - Phiên đứng im không bị tính là «mạng chậm» (khỏi nghỉ Lyria 6 giờ oan); hạn riêng từng phiên nên phần đã nhận không mất
    khi hết giờ; `kids_bgm` / `cook_bgm` / nút web tự chuyển sang Kaggle khi Kaggle đã tạo được nhạc.
- **Dựng bếp:** khối cuối (cảm thán + điểm danh + tóm tắt) không bao giờ đứng trước cảnh mở đầu nữa (mốc chèn rơi vào quãng
  đã bỏ từng cho chỉ số 0 — chèn lên đầu video, trước câu hook, mà R1–R8 không bắt; thêm luật R9 làm lưới cuối); không để
  cảnh món cuối loé lên < 2 giây rồi mới tới khối cuối; bản ngắn mà mọi quãng giữ gộp thành một khúc thì tách cảnh cuối ra
  để điểm danh không mở video; bước cảm thán không có lời không bị dời; bước không có mô tả không đọc tên loại («cook»)
  trong tóm tắt; nối mẩu câu giữ chữ hoa tên riêng («Hà Nội», «Gấu Nâu»).
- **Cấu hình / đóng gói:** README phần nhạc bé theo cách mới; `.gitignore` thêm file trạng thái bot tự ghi; `pydantic` ghi
  trong requirements; gói Botkeep bỏ tài liệu / ảnh Fanpage không dùng lúc chạy (còn 1,16 MB); lệnh `kids_tick` có trong help.

## 1.4.6 — Truyện bé giữ chỗ trong hàng chờ GPU Kaggle; Lyria đứng im theo gói; ý truyện dài không bị loại hết (24/11/2026)

Theo log tối 24/11 (job 3 truyện bé hỏng sau 77 phút «Kaggle chờ máy quá 75 phút»; notebook nhạc 17/18 bài).
- **Chờ GPU quá lâu không làm hỏng truyện nữa.** Trước đây bot bỏ phiên sau 75 phút chờ máy: mất truyện đã viết, mất chỗ
  xếp hàng (gửi lại là xếp hàng từ đầu, giờ cao điểm không bao giờ tới lượt). Giờ phiên truyện bé gửi với hạn bắt đầu
  4 giờ; bot thôi chờ khi quá 75 phút, khi có job khác đang chờ (nhường worker sau 5 phút), khi job quá hạn hay bot tắt /
  khởi động lại — nhưng phiên **vẫn giữ chỗ**. `kids_auto` hỏi trạng thái mỗi 2 phút (kể cả khi KIDS_AUTO tắt, job
  `kids_now` cũng được theo dõi); Kaggle dựng xong thì tạo job thu kết quả (cùng nguồn / chat với job cũ, truyện ghi dưới mã
  job cũ); notebook lỗi hay quá 4 giờ chưa được cấp máy thì bỏ và báo admin. Job bị dừng vì bot tắt lúc đang giữ chỗ, khi
  chạy lại sau khởi động sẽ tự thu kết quả thay vì nghĩ truyện mới. Người dùng bấm Hủy thì vẫn huỷ hẳn, không giữ chỗ.
  Lệnh `kids` liệt kê các phiên đang giữ chỗ.
- **Lyria: không có gói nào trong 30 giây thì ngắt phiên, giữ phần đã nhận, nối phiên mới** (notebook nhạc 24/11: một bài
  «kết nối đứng im» 250 giây, mất cả phần đã nhận). Trên Botkeep nhận chậm rõ rệt thì ngắt ngay trong phiên (~20 giây)
  thay vì đợi máy chủ cắt sau 51 giây. Notebook nhạc trên Kaggle không bao giờ «nghỉ vì chậm» (chỉ nối phiên), có hạn bắt
  đầu như các notebook khác; ước lượng thời gian theo số đo thật (17 bài hết 68 phút).
- **Kaggle đã tạo được nhạc thì kho thiếu bài nhờ Kaggle luôn** (14 ngày), khỏi mất ~1 phút thử Lyria trên Botkeep mỗi job;
  tự chạy lại tối đa 3 giờ một lần (bài còn thiếu được bổ sung dần).
- **Ý truyện dài quá không bị loại hết nữa.** Job 3: cả 4 ý 98-110 chữ bị LOẠI (giới hạn 90) nên viết truyện không có ý
  (mất màu nhạc, đồ vật đã chọn). Giới hạn lên 120 chữ, lời nhắc xin 2-3 câu ngắn (tối đa 70 chữ), ý chỉ dài quá vẫn
  được chấm khi không còn ý nào khác.
- **Tiêu đề có từ trừu tượng («bí mật», «điều kỳ lạ», «bất ngờ», «phép màu», «giấc mơ») không bị báo lạc đề** (job 3: «Bí
  mật dưới cái mền» bị báo thiếu «bí», «mật» -> mất một lượt viết lại).
- Nhỏ: log truyện bé không lặp «Truyện bé: Truyện bé:»; không ghi dòng bước rỗng «Job N [ 3s] » lúc bắt đầu.

## 1.4.5 — Kho nhạc nền tạo trên Kaggle (mạng Botkeep quá chậm cho Lyria) (24/11/2026)

- **Nhạc nền bé + bếp do Kaggle tạo** (người dùng chọn ngày 24/11). Trên Botkeep mỗi phiên Lyria chỉ nhận ~4 giây nhạc
  trong 51 giây rồi bị cắt (luồng Lyria cần ~190 KB/s, mạng Botkeep ~80-100 KB/s), nên kho nhạc chưa bao giờ có bài.
  Khi Lyria trên Botkeep quá chậm mà kho còn thiếu bài, bot **tự** gửi notebook riêng `rmvideo-music` lên Kaggle (CPU,
  không tốn giờ GPU): tạo lần lượt các bài còn thiếu (kho bé 3 màu x 3 bài x 100 giây, kho bếp 3 màu x 3 bài x 150
  giây; xen kẽ màu nên dừng giữa chừng thì màu nào cũng đã có bài), ~45-60 phút. Xong bot tải m4a về kho trên Botkeep,
  ghi library.json, đẩy dataset `rmvideo-kids-bgm` / `rmvideo-cook-bgm` như cũ: các video sau có nhạc. Tự chạy tối đa
  6 giờ một lần; gõ `bgm_kaggle` để chạy ngay.
- **Lưu ý bảo mật:** notebook `rmvideo-music` CHỨA KEY GEMINI trong mã (dạng base64, ai mở được notebook là đọc được).
  Notebook để riêng tư; đừng chia sẻ / công khai notebook này. Các notebook khác của bot vẫn không chứa key.
- Dùng lại đúng mã Lyria của Botkeep (nối phiên khi đứt, hoà tiếng chỗ nối, bỏ khi quá chậm) và cùng thông số mã hoá
  m4a (`lyria.encode_args`).

## 1.4.4 — Tải video Kaggle đứt thì tải tiếp; Lyria đứt giữa chừng không mất nhạc (24/11/2026)

Theo log sáng 24/11 (job 1 truyện bé thất bại sau 61 phút).
- **Tải video từ Kaggle bị đứt thì tải tiếp từ chỗ đứt** (không tải lại từ đầu, không bỏ job). Job 1: Kaggle dựng xong
  video 80 MB, mạng Botkeep (~80-100 KB/s) đứt ở 7,7 MB sau 96 giây («IncompleteRead») -> mất trắng ~1 giờ. Giờ bot nối
  lại và xin phần còn thiếu (Range), link tải hết hạn thì xin link mới; chỉ bỏ cuộc khi 6 lần liền không tải thêm được byte
  nào. Áp dụng cho mọi file lấy từ Kaggle (video, kết quả, ảnh bìa, tiếng nền đã tách). Bước «tải video về» hiện số MB đã
  tải (mỗi phút một lần) để biết bot không đứng im.
- **Lyria đứt giữa chừng thì giữ phần nhạc đã nhận, mở phiên mới nối tiếp** (hoà tiếng 1,5 giây ở chỗ nối). Log 22-24/11:
  mọi phiên Lyria đóng «1006 abnormal closure» sau ~51 giây, cả hai lần thử đều vứt hết -> kho nhạc bé chưa có bài nào,
  video bé không có nhạc nền. Nhận được ít nhất 40% độ dài cần thì vẫn dùng (nhạc nền tự lặp khi dựng).
- **Lyria trả nhạc quá chậm thì bỏ ngay và nghỉ 6 giờ.** Log job 2 (24/11 chiều): phiên đầu chỉ nhận 4 giây nhạc trong
  51 giây. Luồng Lyria cần ~190 KB/s mà mạng Botkeep chỉ ~80-100 KB/s, nên máy chủ cắt kết nối. Trước đây bot nối thêm
  3 phiên và thử lại thêm 1 lần, mất ~7 phút mỗi job mà vẫn không có nhạc. Nhận chậm hơn 0,3 lần thời gian thật thì bot
  thôi luôn, ghi «bỏ qua Lyria (…mạng không theo kịp…)», 6 giờ sau mới thử lại.

## 1.4.3 — Kaggle lỗi mạng không làm hỏng job; truyện bé đỡ chờ Gemini quá tải, ý truyện chọn sẵn đồ vật (22/11/2026)

Theo log tối 22/11 (job 12, 13 truyện bé thất bại; Google quá tải, Gemini báo 503 liên tục).
- **Gửi việc lên Kaggle lỗi tạm thì gửi lại** (mất kết nối, 429, 499, 5xx; tối đa 4 lần trong ~50 giây). Trước mỗi lần gửi lại,
  bot hỏi Kaggle đã nhận việc chưa (phiên đang chờ máy / đang chạy thì thôi, khỏi chạy hai phiên tốn gấp đôi giờ GPU). Job 12,
  13 hỏng ngay lần gửi đầu vì «Connection aborted» và «Kaggle lỗi 499». Các lời gọi chỉ đọc (hỏi trạng thái, lấy đầu ra)
  lỗi tạm cũng hỏi lại 2 lần.
- **Gemini quá tải / quá giờ thì nhớ 15 phút**: lượt sau dùng ngay model kia. Trước đây mỗi truyện chờ ~4 phút
  (2 lượt nghĩ ý x 60 giây + bản nháp 120 giây) trước khi đổi sang flash-lite. Log ghi tên lỗi thay vì «lỗi ()».
- **Ý truyện chọn sẵn 3 đồ vật / việc** trong danh sách gợi ý; lời nhắc viết truyện dặn giữ đủ. Job 12: 4 lượt viết liền
  đều bị bộ kiểm báo «mới nhắc tới 2 trong các thứ gợi ý» (ý truyện không biết phải dùng các thứ đó).
- **Bếp: khối cuối (cảm thán + điểm danh + tóm tắt) chèn đúng khoảng lặng**. Chỗ chèn mà cắt đôi một câu (luật R8) thì
  dời tới khoảng lặng sau câu kế tiếp, thay vì bỏ lần lượt từng phép. Từ 1.4.2 điểm danh đứng chung khối cuối với tóm tắt
  nên một chỗ chèn xấu có thể làm mất cả hai (job 11 không có điểm danh lẫn tóm tắt).
- Job 11 (bếp) chạy 69 phút là do Kaggle không cấp máy trong 35 phút nên bot dựng trên Botkeep (giọng edge-tts, 720p):
  đúng thiết kế, không phải lỗi mã.

## 1.4.2 — bếp: đầu video chỉ để giữ chân, câu đọc liền mạch, phụ đề ngắt đúng chỗ; bé: tắt được phụ đề, ảnh ít lỗi hơn (22/11/2026)

Theo phản hồi job 8 (truyện bé) và job 9 (đồ chua).
- **Bếp: điểm danh nguyên liệu dời về cuối video**, ngay trước khúc tóm tắt (cả bản đầy đủ lẫn bản ngắn). Phần đầu chỉ
  còn cảnh thành phẩm + câu hook rồi vào thẳng video gốc. Lời đọc khúc này là «Nguyên liệu gồm…» (không còn «Chuẩn bị…»).
  Khúc tóm tắt dài 1,2 giây mỗi bước (trước 0,7 giây: thẻ TÓM TẮT tắt khi lời mới đọc được nửa). Mỗi bước trong lời tóm
  tắt không còn bị cắt giữa tên nguyên liệu («rửa sạch củ cải và cà» → «rửa sạch củ cải và cà rốt»).
- **Bếp: câu hook nêu tên món**. Bộ lọc nhận cả tên món rút gọn từ tên món / tiêu đề («Làm đồ chua thơm ngon đơn giản tại
  nhà» → «đồ chua»). Job 9: 8/8 câu «Đồ chua…» bị loại oan vì «không nêu tên món», video còn lại câu viết cùng kịch bản.
  Chưa chọn được câu hook trước thì đoạn mở đầu dài 3 giây (trước 2 giây: lượt viết thêm chỉ được 3-5 chữ).
- **Câu đọc liền mạch**: lời gốc bị máy nghe cắt mỗi 3-4 giây giữa câu, AI viết tiếp một câu qua nhiều đoạn và mỗi đoạn được
  đọc riêng với ngữ điệu kết câu («…giúp cho cà rốt và củ cải trắng» | «ra bớt phần nhựa đắng đi…»). Giờ:
  - trước khi viết: lời gốc không có dấu câu nhưng có viết hoa đầu câu thì đoạn bắt đầu bằng chữ thường được gộp với đoạn
    trước (tối đa 9 giây);
  - sau khi viết: đoạn lời mới chưa hết câu được đọc liền với đoạn sau thành một câu (tối đa 16 giây / 230 ký tự; dài
    hơn thì tách ở dấu phẩy). Không gộp câu hook, đoạn giữ tiếng gốc, khúc điểm danh / tóm tắt.
- **Phụ đề ngắt dòng đúng chỗ** (cả bếp lẫn bé): không tách số khỏi đơn vị và tên nguyên liệu («1 kg cà rốt»), không tách từ
  ghép / tên riêng («Tiếng Anh», «Thỏ Trắng»), dòng không kết bằng hư từ, ưu tiên ngắt trước «rồi», «thì», «và»… Trước đây
  chia đều theo số chữ: «Giờ mình lấy 1 | kg cà rốt gọt | vỏ rồi tới 1».
- **Cài đặt phụ đề**: `SUBS` (video bếp làm tự động / Telegram / Zoom; trang web vẫn chọn từng video) và `KIDS_SUBS` (truyện bé;
  tắt thì không in lời kể, thẻ từ tiếng Anh, chữ to câu móc, bảng từ cuối vẫn giữ, file `.srt` vẫn có).
- **Ảnh truyện bé**:
  - hành động tả thứ không vẽ được (bóng, bóng tối, tiếng động, mùi, gió…) bị bỏ khỏi prompt ảnh, lời nhắc viết truyện
    dặn tả nhân vật phản ứng thay vì tả cái bóng (job 8 cảnh 2: «chiếc bóng đen» vẽ thành khối tròn đen lơ lửng);
  - bỏ chữ «toddler» khỏi câu tỉ lệ (FLUX vẽ tã / quần lót trắng cho Thỏ và Gấu);
  - cảnh hai bạn ghi rõ bạn nào bên trái, bạn nào bên phải (job 8 cảnh 6: Thỏ có tay chân lông nâu của Gấu);
  - prompt dài quá giới hạn thì bỏ câu tả thế giới chung trước khi vượt.
  - Đã thử đo màu lông dưới đầu nhân vật để tự bắt lỗi lẫn nét: nền đất / hàng rào cùng màu nâu nên không tách được ảnh
    lỗi, chưa đưa vào.
- Kiểm ảnh OWLv2 chạy được cả với transformers 5 (bản 5 bỏ `post_process_object_detection`).

## 1.4.1 — câu hook bếp trọn ý, đoạn mở đầu dài vừa câu hook; truyện bé gây cấn hơn (21/11/2026)

- Bếp, phản hồi job 6 («câu mở không ăn nhập»): bản 1.4.0 chọn câu hook SAU khi viết kịch bản và ép vào đoạn mở đầu 2 giây
  nên câu hook chỉ còn tối đa 5 chữ («Đồ chua bị hăng?»: cụt, không hứa gì, lạc với câu «Chuẩn bị 1 kg cà rốt…» ngay sau).
  Giờ câu hook được chọn TRƯỚC, đoạn mở đầu dài vừa đọc hết câu (2-4 giây, 7-11 chữ). Câu hook phải nêu tên món, là câu trọn
  ý có lời hứa (câu hỏi phải kèm lời hứa), đúng ý lời gốc; AI chấm điểm biết câu ngay sau hook, câu cụt / không nêu món tối
  đa 4 điểm; «best» lệch điểm chấm thì theo điểm.
- Truyện bé, phản hồi job 7 («chưa gây cấn, na ná nhau») và «ép khung có cứng nhắc không»: nguyên nhân là khuôn — mỗi khung
  quy định từng cảnh làm gì (thử ba lần, bạn giúp, cảnh 7 nói bài học) nên truyện nào cũng cùng một nhịp. Giờ:
  - **Ý truyện** (`rmvideo/kids/pitch.py`): Gemini nghĩ 4 ý khác kiểu nhau, tránh ý / tiêu đề / chi tiết của các truyện gần đây;
    mã bỏ ý có từ cấm, trùng tiêu đề cũ; một lượt AI khác chấm (mở đầu có chuyện ngay, hồi hộp, bất ngờ, dễ hiểu cho bé 3-6,
    khác truyện gần đây; ý theo khuôn «thử ba lần, bạn giúp» tối đa 5 điểm) rồi mới viết truyện. Ý đã dùng lưu vào bộ nhớ
    kids_auto để lần sau tránh. Lỗi thì viết theo ý gợi ý của khung như trước.
  - **Lời nhắc không còn 8 nhịp bắt buộc**: chỉ giữ bộ xương (câu đầu cảnh 1 đã có chuyện xảy ra, leo thang tới lúc căng nhất,
    gần cuối xoay chiều / bất ngờ, cảnh 8 kết vui hoặc ấm) và giới hạn kỹ thuật. Thử mấy lần, ai giúp, điệp khúc, câu hỏi bé,
    bài học nói ra hay chỉ thể hiện qua việc làm: tuỳ truyện. Bộ kiểm bỏ lỗi «thiếu câu hỏi cho bé»; giá trị gửi gắm chỉ cần
    hiện ra ở một chỗ (không còn «cảnh 7 phải nói bài học»). Truyện mẫu chỉ để học giọng kể, không học cốt truyện.
  - Khung truyện chỉ còn là một ý gợi ý một câu (`premise`); thêm 5 khung có hồi hộp (dấu vết bí ẩn, giải cứu, đua giờ, hiểu
    lầm, khoe rồi lật ngược) làm gợi ý. Câu móc 3 giây đầu phải nêu đồ vật / chuyện cụ thể. Nhạc nền theo không khí của ý.
  - Ảnh đổi góc máy theo cảnh (thấp, cận mặt, toàn cảnh) và tả tư thế đang làm thay vì đứng nhìn thẳng.

## 1.4.0 — luôn mở đầu bằng thành phẩm hấp dẫn nhất; viết nhiều câu hook rồi chọn câu mạnh nhất (21/11/2026)

- Đoạn mở đầu (`TEASER`) rút còn **2 giây** và chọn theo khoảnh khắc **thành phẩm hấp dẫn nhất**: AI xếp hạng riêng các
  khung món đã xong, ưu tiên có hành động (cắn, kéo sợi, cắt đôi, rưới sốt); bot gửi thêm 4 khung có chuyển động ở nửa
  sau video. Bắt đầu trước khung đó 0,5 giây (cùng cảnh). Ảnh bìa vẫn là khung đẹp nhất AI chọn riêng.
- Bớt các trường hợp bỏ đoạn mở đầu: trước đây AI thấy video gốc «có món trong 12 giây đầu» là bỏ; giờ chỉ bỏ khi gốc mở
  NGAY bằng món (giây 0,5), còn không thì vẫn mở bằng thành phẩm — cảnh xếp nhất trùng phần mở đầu gốc thì thử cảnh xếp
  nhì, nhì (tối đa 3).
- Câu hook (`HOOK_PICK=1`, mới): AI viết thêm ~8 câu theo các kiểu vấn đề / mẹo bất ngờ / kết quả / tò mò / con số, bot
  loại câu sai luật (dài quá, chào hỏi, «mình thử», «triệu view», nguyên liệu / số bịa), AI chấm điểm chọn câu mạnh nhất
  (câu cũ chấm cùng). Kiểu hook lưu `hooks.json`, trạng thái tự động đăng ghép với lượt xem YouTube sau 24h.
- Câu hook của đoạn mở đầu được đọc lấn sang video chính tối đa 1,5 giây (trước 0,4) khi người gốc chưa nói.
- **Sửa lỗi video bếp không dựng được trên Kaggle**: bot gửi tiêu đề video («ĐỒ CHUA GIÒN SẦN SẬT») làm tiêu đề notebook
  dựng, Kaggle đổi slug notebook theo tiêu đề (`rmvideo-worker` -> `chua-gi-n-s-n-s-t`), bot hỏi trạng thái bằng slug cũ
  bị 404 nên bỏ Kaggle và dựng trên Botkeep bằng giọng edge-tts, trong khi phiên Kaggle vẫn chạy xong (tốn giờ GPU). Đây
  mới là nguyên nhân thật của lỗi 404 ở job 3 (1.3.4 chỉ chờ thêm 3 phút nên chưa sửa được). Giờ tiêu đề notebook luôn
  theo slug, và bot hỏi trạng thái theo slug Kaggle trả về sau khi lưu.
- Nội dung đăng luôn gửi kèm: job web / tự đăng / truyện bé báo về Telegram và Zoom kèm tin «📝 Nội dung đăng» đầy đủ
  (trước đây chỉ có link); video gửi thẳng Telegram có bài dài hơn 1.024 ký tự (giới hạn chú thích) thì gửi đủ ở tin riêng
  thay vì bị cắt.

## 1.3.5 — khôi phục các phần của 1.3.0 (bỏ nhạc gốc, nội suy khung) kèm các bản sửa 1.3.3-1.3.4 (21/11/2026)

- Video bếp bản 1.3.0 bị kém KHÔNG phải do 1.3.0: phiên dựng Kaggle báo 404 ngay khi gửi việc nên bot dựng trên Botkeep bằng
  giọng edge-tts (đã sửa ở 1.3.3 / 1.3.4). Khôi phục: bỏ nhạc gốc giữ tiếng động (`SFX_SEP=1`), nội suy khung RIFE khi kéo
  chậm (`INTERP=1`).
- Hai phần người dùng thấy kém thật vẫn có nhưng mặc định TẮT: Real-ESRGAN cho ảnh truyện bé (ảnh «cảm giác nhựa»;
  `IMG_UPSCALE=esrgan` để bật) và cắt khoảng lặng đầu mẩu giọng («tiếng bị sớm»; `VOICE_LEAD_TRIM=1` để bật).

## 1.3.4 — Kaggle không bỏ cuộc vì 404 lúc mới gửi việc; truyện bé đỡ lặp tình tiết (21/11/2026)

- Kaggle: vừa gửi notebook, Kaggle có thể trả 404 «Not found» khi hỏi trạng thái (phiên chưa kịp tạo). Trước đây bot coi là
  lỗi và dựng trên Botkeep bằng giọng edge-tts (job 3 ngày 21/11: 404 sau 4 giây -> đọc «100 dê muối», giọng khác hẳn).
  Giờ chờ tiếp tới 3 phút.
- Truyện bé đỡ lặp «chạy rồi té», «đã hứa thì giữ lời»: bot nhớ chi tiết / đồ vật chính của 4 truyện gần nhất và dặn model
  không dùng lại; khung truyện không còn viết sẵn «vấp té Bịch!», «Rầm!», «cả hai ngã» (model chép gần nguyên chữ); lời
  dặn không còn gợi ý điệp khúc «Chạy, chạy, chạy nào!» và nói rõ rắc rối không phải lúc nào cũng là té ngã.

### Chi tiết
- `kaggle_api.wait`: 404 / NOT_FOUND trong `NOT_FOUND_GRACE` (180s) đầu coi là đang chờ.
- `story.MOTIFS` / `motifs()` / `avoid_list()`: nhãn chi tiết (té ngã, chạy vội, đồ rơi, thả diều, trái banh, quên lời
  hứa, làm vỡ đồ) + `prop_vi`, ghi ở `kids_auto.remember_done` (`motifs`), `pick()` trả `avoid`, `prompts.user_prompt`
  đưa vào lời nhắc. Truyện cũ chưa có `motifs` thì chưa tránh được (bắt đầu từ truyện làm sau bản này).
- Test: `tests/test_kids_variety.py`, `test_review31.py::test_kaggle_wait_tolerates_404_right_after_push`.

## 1.3.3 — giọng dự phòng đọc đúng đơn vị, «1/2 kg» thành «nửa ký» (21/11/2026)

- Kaggle lỗi phải đọc giọng trên Botkeep (edge-tts / CapCut) thì số và đơn vị cũng được đổi sang chữ trước như giọng
  VieNeu: «50g» đọc «năm mươi gam» thay vì «năm mươi g» (phản hồi 21/11 về video bản 1.3.0).
- «1/2 kg» đọc «nửa ký» (trước đây «nửa kg»: đơn vị đứng sau phân số không được đọc thành chữ).

### Chi tiết
- `tts_engine.synth_clip_ex` gọi `vi_text.normalize`; phụ đề vẫn lấy nguyên văn kịch bản (align.map_script khớp phần lệch).
- `vi_text.normalize`: phân số kèm đơn vị đọc một lượt. Test: `tests/test_tts_units.py`.

## 1.3.2 — gỡ các phần của 1.3.0, quay về cách làm video của 1.2.0 (21/11/2026)

- Gỡ bỏ nhạc gốc / giữ tiếng động (Bandit), phóng nét Real-ESRGAN cho truyện bé, nội suy khung RIFE và cắt khoảng lặng
  đầu mẩu giọng của bản 1.3.0: video ra kém tự nhiên hơn bản 1.2.0 (phản hồi 21/11). Cách làm video về đúng như 1.2.0;
  giữ phần của 1.3.1 (log theo giờ Việt Nam, giờ GPU Kaggle còn lại trên web và log).
- Cài đặt SFX_SEP / INTERP không còn; giá trị đã lưu trong settings.json được bỏ qua.

## 1.3.1 — log Botkeep theo giờ Việt Nam, xem giờ GPU Kaggle còn lại (21/11/2026)

- Giờ trong log Botkeep (và log notebook Kaggle) là giờ Việt Nam (UTC+7), bất kể máy chủ đặt múi giờ nào.
- Web: dòng «☁️ Kaggle: còn 21,5 / 30 giờ GPU tuần này, làm mới 07:00 22/11» dưới tiêu đề Hàng đợi (tự cập nhật mỗi 5
  phút). Log Botkeep ghi số giờ GPU còn lại lúc khởi động và sau mỗi phiên Kaggle.

### Chi tiết
- `logging.Formatter.converter` = gmtime(giây + 7 giờ) trong `main.py` / `kaggle_job.py`.
- `kaggle_api.quota_cached` (nhớ 5 phút; sau phiên Kaggle đọc mới), `quota_text`, `vn_time` (giờ làm mới đổi sang UTC+7);
  `kaggle_worker.log_quota` sau mỗi phiên phân tích / dựng / lô (chưa có token thì không gọi); web `/api/kaggle/quota`;
  lệnh console `kaggle_test` dùng cùng câu chữ. Test: `tests/test_kaggle_quota.py`.

## 1.3.0 — bỏ nhạc gốc giữ tiếng động, ảnh truyện bé nét hơn, đoạn kéo chậm hết giật, lời vào đúng nhịp (21/11/2026)

- Kênh bếp: sau khi bỏ giọng người gốc, tiếng nền được tách tiếp thành nhạc / tiếng động; chỉ giữ tiếng động (xèo xèo,
  dao thớt, nước sôi), nhạc gốc bỏ hẳn nên bot tự lót nhạc Lyria dưới lời. Bật sẵn (`SFX_SEP=1`); model này chỉ dùng phi
  thương mại: KHI BẬT KIẾM TIỀN cho kênh thì đặt `SFX_SEP=0`.
- Truyện bé: ảnh phóng bằng Real-ESRGAN thay cho phóng thường: viền, mắt, áo nét hơn mà vẫn giữ lớp lông nỉ; Ken Burns
  dùng bản 2160x3840 nên phóng / lia không mờ.
- Kênh bếp: video gốc bị kéo chậm (tới 1,4 lần cho đủ thời lượng) không còn giật — RIFE chèn khung giữa mỗi cặp khung
  trước khi dựng (`INTERP=1`).
- Giọng đọc: bỏ khoảng lặng đầu mỗi mẩu giọng (VieNeu mở đầu bằng ~0,1 giây im): lời vào đúng nhịp hình, đỡ phải nói
  nhanh cho vừa khe.

### Chi tiết
- `rmvideo/media/stems.py` + `rmvideo/media/bandit/` (mã Bandit, Apache-2.0, bản rút gọn của FreeVideo; phần biến đổi phổ
  viết lại bằng torch.stft / torch.istft vì torchaudio không còn bản cho torch mới, cùng tên bộ đệm nên nạp được
  checkpoint gốc). Trọng số Bandit Plus «cocktail» (Watcharasupat và cộng sự, Zenodo 10160698, CC BY-NC 4.0 — xem
  `rmvideo/media/bandit/WEIGHTS-CC-BY-NC-4.0.txt`), tải từ bản FreeVideo đã chuyển state dict, ghim revision + SHA-256.
  `vocal_sep.strip_music`: chạy sau khi tách giọng thành công (RoFormer hoặc Kim), tiến trình riêng, chỉ Kaggle GPU;
  nhạc thấp hơn tiếng động 20 dB thì giữ nguyên; lỗi / quá 5 phút thì trả lại tiếng nền cũ. Renderer đo «điểm nhạc» trên
  tiếng nền đã tách nên tự lót nhạc khi nhạc gốc đã bỏ. Đo 21/11 (CPU): video bếp có nhạc Lyria — điểm nhạc tiếng nền
  0,258, phần tiếng động 0,0, phần nhạc 0,948; ba phần cộng lại khớp bản gốc -36 dB; 30 giây audio 96 giây CPU.
- `rmvideo/kids/esrgan.py`: SRVGGNetCompact (Real-ESRGAN, BSD-3-Clause), trộn trọng số realesr-general-x4v3 (khử nhiễu
  mạnh) 0,2 + wdn-x4v3 (nhẹ) 0,8 như tuỳ chọn «-dn» của Real-ESRGAN: bản mạnh làm lông nỉ thành da nhựa (đo trên ảnh
  truyện bé), 0,2 giữ lông. `images.upscale` ghi `scene_XX.png` 1080x1920 (gửi về Botkeep như cũ) + `scene_XX_hd.png`
  2160x3840 cho dựng (`images.for_render`); không GPU / lỗi thì lanczos như cũ. CPU 13,8 giây / ảnh (T4 nhanh hơn nhiều).
- `rmvideo/media/interp.py` + `rmvideo/media/rife.py` (RIFE 4.25 IFNet, MIT, từ FreeVideo; model 22MB ghim SHA-256):
  `kaggle_job.produce` gấp đôi khung video gốc khi kéo chậm ≥ 1,1 lần (ffmpeg giải mã -> khung giữa -> ffmpeg mã hoá, tiếng
  chép nguyên, cùng thời lượng nên mọi mốc kế hoạch giữ nguyên; `out_fps` chia đều nên tốc độ khung đầu ra không đổi). Hai
  khung khác hẳn nhau (chuyển cảnh) thì chép khung trước. Đo tốc độ trên 24 cặp đầu, dự tính quá 5 phút thì bỏ. Đo 21/11
  trên 3 video bếp (đoán khung giữa từ khung trước/sau, so khung thật): PSNR 26,5-28,6 dB, lặp khung (cách cũ) 20,8-23,3,
  trộn hai khung 23,7-26,7.
- `voiceplan.speech_span` + `compose_voice`: cắt khoảng lặng đầu mẩu (giữ 0,05s, tối đa 0,5s), mốc từ edge-tts dời theo.
  Đã xem cách FreeVideo khớp lời (đọc lại 2-3 lượt bằng tham số tốc độ của TTS rồi mới kéo nhẹ ≤ 1,25 lần): VieNeu
  (vieneu 3.8.5, TTS kiểu mô hình ngôn ngữ) không có tham số tốc độ nên chưa áp được phần đó; bot vẫn giữ một tốc độ
  chung ≤ 1,12 lần như trước.
- Cài đặt mới (nhóm ☁️ Kaggle): `SFX_SEP`, `INTERP`. Test: `tests/test_sfx_sep.py`, `test_kids_esrgan.py`,
  `test_interp.py`, `test_voice_lead.py` (phần cần torch chạy khi máy có torch).

## 1.2.0 — đăng YouTube Shorts + gói đăng TikTok cho kênh bếp và kênh truyện bé (20/11/2026)

- Video đã hẹn đăng Fanpage được tải lên YouTube cùng giờ hẹn: kênh bếp và kênh truyện bé là hai kênh YouTube riêng.
  Kết nối bằng nút «▶️ Kết nối YouTube» trên web (Google hỏi chọn kênh), không phải chép token tay.
- Tiêu đề / mô tả dùng phần «▶ YouTube Shorts» AI đã viết sẵn; kênh bé khai «dành cho trẻ em».
- Lỗi YouTube tách khỏi Facebook: tự thử lại, hết hạn mức chờ 6 giờ, token bị thu hồi thì báo admin kết nối lại.
- TikTok bán tự động: 10 phút trước giờ vàng, Telegram nhận file video + một tin riêng chỉ có chữ đăng TikTok
  (Zoom: chữ + link tải) để đăng tay ~30 giây hoặc hẹn giờ trong TikTok Studio. TikTok không cho bot đăng
  thẳng lên tài khoản của chính mình (API chỉ đăng «chỉ mình tôi» khi chưa kiểm duyệt; kiểm duyệt từ chối
  công cụ đăng cho tài khoản của mình và ứng dụng chép nội dung từ nền tảng khác).

### Cần làm
- Tạo OAuth client trên Google Cloud, dán `YT_CLIENT_ID` / `YT_CLIENT_SECRET`, bấm kết nối từng kênh (README, mục
  «▶️ Đăng YouTube Shorts»). Chưa kết nối thì bot chạy như cũ, chỉ đăng Facebook.

### Chi tiết
- `rmvideo/app/youtube.py`: OAuth 2.0 web (state ngẫu nhiên dùng một lần 15 phút: cookie phiên SameSite=Strict không
  đi kèm lượt Google chuyển về), refresh token lưu cài đặt bí mật (`YT_REFRESH_TOKEN`, `KIDS_YT_REFRESH_TOKEN`, không
  gửi sang Kaggle: tiền tố `YT_` / `KIDS_`), tải lên resumable bằng aiohttp (không thêm thư viện), `publishAt` khi giờ
  hẹn còn ≥ 15 phút, `selfDeclaredMadeForKids`, lượt xem sau 24 giờ. Hàng chờ `youtube.json` (`YT_STATE`); ghi từng mục
  bằng đọc-sửa-ghi để autopost / kids_auto thêm video trong lúc đang tải lên không bị ghi đè.
- `autopost._finish_pending` / `kids_auto._finish_pending`: Fanpage nhận bài xong thì `youtube.after_facebook` (lỗi gì
  cũng không làm hỏng bài Facebook). `main.py` chạy `youtube.run_forever` (mỗi 2 phút).
- Web: `/api/youtube`, `/api/youtube/{cook|kids}/{connect|test|disconnect}` (kết nối / ngắt phải nhập lại mật khẩu web
  như token Fanpage), `/youtube/callback`. Trạng thái YouTube hiện trong ô 🤖 Tự động đăng và 🧸 Truyện bé.
- `rmvideo/app/tiktok_kit.py`: `TIKTOK_KIT` / `KIDS_TIKTOK_KIT` = slot (mặc định, gửi trước giờ hẹn Fanpage 10
  phút) | ready (gửi ngay, tự hẹn giờ trong TikTok Studio) | off. Caption = phần «▶ TikTok» của gói nội dung.
  Không kênh nào nhận được thì thử lại 10 phút / lần (3 lần); quá giờ vàng 6 giờ (bot tắt lâu) thì bỏ, không
  gửi gói cũ. Hàng chờ `tiktok_kit.json` (`TIKTOK_STATE`). `tests/test_tiktok_kit.py`.
- Soát lại trước khi gộp: video còn chờ gửi gói TikTok / tải lên YouTube không bị `storage` dọn (OUT_MAX_MB chỉ giữ
  ~10 video mà gói TikTok có thể chờ hơn một ngày), ổ đầy thật thì vẫn xoá sau cùng để job mới có chỗ; video YouTube chờ
  quá 3 ngày thì bỏ. Giới hạn theo phút / HTTP 429 thử lại sau 10, 20, 40… phút (trước đây chờ 6 giờ như hết hạn mức
  ngày, lỡ giờ hẹn); HTTP 401 không còn dừng kênh mà xin access token mới (token có thể hết hạn giữa lượt tải 30 phút; xin
  token mới nếu còn dưới 30 phút); dấu khoá lấy trước khi tải và gồm cả client id/secret (kết nối lại giữa lúc tải không
  bị dừng nhầm; sửa secret là chạy lại; «Thử YouTube» được cũng bỏ dừng); giờ thử lại tính từ lúc lỗi; YouTube để video
  khác chế độ yêu cầu / từ chối video thì báo admin; nút «Ngắt YouTube» báo rõ khi token đặt bằng biến môi trường (trước
  đây báo «đã ngắt» mà token môi trường vẫn chạy); gói TikTok lỗi ở tin chữ thì lượt sau không gửi lại video.
- Codex (PR #16): lưu địa chỉ phiên tải resumable TRƯỚC khi gửi file; lượt thử lại / bot khởi động lại hỏi phiên
  (`Content-Range: bytes */size`): YouTube đã nhận đủ (mạng rớt đúng lúc trả kết quả) thì lấy id thay vì tải lại
  thành video trùng, còn dở thì tải tiếp từ byte đã nhận (đỡ gửi lại cả file trên đường truyền yếu), phiên hết
  hạn (404) thì mở phiên mới. Bot dừng giữa lúc tải không còn bỏ video «không rõ» mà tải tiếp.
- Test: `tests/test_youtube.py` (máy chủ Google giả: đổi mã, refresh token, tải lên, hạn mức, token bị thu hồi, bot dừng
  giữa lúc tải, web).

## 1.1.3 — kênh bếp: video mở bằng món đã xong, đoạn điểm danh hết chữ trùng; kênh bé: kiểm ảnh cỡ nhân vật (20/11/2026)

- Kênh bếp (dựng mạnh): câu đầu kiểu «Hôm nay mình chỉ mọi người công thức…» không còn bị coi là lời chào — giữ làm câu mở
  đầu (cảnh món đã xong của bản gốc), điểm danh nguyên liệu đứng SAU nó. Job 2 ngày 20/11 (canh chua cá lóc): video mở bằng
  nồi nước còn khóm, chữ hook đè lên nồi, tô canh chua của bản gốc bị đẩy xuống giây 6.
- Kênh bếp: đoạn điểm danh nguyên liệu không còn phụ đề — thẻ «1/4 trái khóm» đã hiện từng món, phụ đề lặp đúng chữ đó ngay
  bên dưới mà lệch nhịp (thẻ «4 muỗng đường» trong lúc phụ đề còn «50g me cục»).
- Giọng miền Nam: «nhé» -> «nha» (lời kết job 2 «Mọi người thử ngay nhé»).
- Kênh bé (video job 1 ngày 20/11, bản 1.1.2): bộ kiểm ảnh so cỡ hai bạn theo BỀ NGANG đầu (≤ 1,35 lần) thay vì diện tích
  (≤ 4 lần) — cảnh 7 Gấu to gấp đôi Thỏ lọt qua vì khung đầu thỏ gồm cả tai. Thỏ đứng một mình không còn bị báo «2 đầu»
  nhầm (OWLv2 tách tai và mặt thỏ thành hai khung) nên đỡ vẽ lại thừa.
- Kênh bé: mô tả Thỏ «lông trắng từ đầu tới chân», bỏ chữ «small» (cảnh 2 Thỏ mang thân lông nâu của Gấu khi đứng sát
  nhau; «small» cãi câu «hai bạn cao bằng nhau» của prompt).

### Chi tiết
- `style_b._hook_end` dùng `_SALUTE_RE` (chỉ «xin chào», «chào mừng / cả nhà / mọi người / các bạn / bà con», «hello») thay cho
  `prompt_engine._GREET_RE` (bắt cả «hôm nay mình…», mẫu đó vẫn dùng để nhận đoạn mở đầu khi AI viết lời). Phần chào thật vẫn
  bị bỏ như bản 43.
- `filtergraph.montage_windows(edit, teaser)` + `subtitle_texts(quiet=)`: đoạn lời có mốc bắt đầu trong quãng điểm danh (trục
  video ra, đã cộng đoạn mở đầu) không phụ đề; giọng vẫn đọc, thẻ nguyên liệu vẫn hiện. Áp cho cả Botkeep và Kaggle (cùng
  `assemble`).
- Soát cả video job 2 (108 giây gốc -> 114 giây): lời đủ bước, đúng số liệu (Whisper nghe lại khớp kịch bản); −13,9 LUFS; có
  nhạc lót Lyria (điểm nhạc 0,186; gốc 0,004 — gốc không nhạc); quãng không lời còn tiếng nền + nhạc (−23 đến −25 dB); nguồn
  dọc nên khung không đổi; không có chữ in cứng.
- `imgcheck._groups`: hai khung bên trong chồng dọc thẳng hàng (`_stacked`, luật `_is_body` theo một chiều) là hai phần của
  một bạn, khung ngoài không bị bỏ như khung nhóm. Đo lại 87 khung hình video kid job 1 (1.1.2): 9 khung Thỏ một mình bị
  đếm 2 đầu -> 0; video job 1 cũ (85 khung): 1 -> 0, các khung nhân đôi thật (Gấu ôm hai Thỏ, gấu con thừa) vẫn 3 đầu.
  `sizes_ok`: bề ngang, `SIZE_RATIO` 4 (diện tích) -> 1,35 (bề ngang): hai bạn cỡ nhau đo được 1,00-1,15, cảnh lệch cỡ
  1,45-1,50. Chưa bắt: cảnh mà OWLv2 không thấy đầu bạn kia (gấu điểm < 0,18) thì không xét cỡ; lông Gấu lan sang thân
  Thỏ chưa có cách đo tin được (màu nâu dưới đầu thỏ trùng màu lối đất) nên sửa ở prompt.
- Soát cả video kid job 1 (86,8 giây): không nhân vật nhân đôi; từ tiếng Anh đúng (Whisper tiếng Anh nghe «balloon»,
  «sing», «happy» cả phần ôn cuối); −14,1 LUFS; lời mạch lạc, có điệp khúc, câu hỏi cho bé, kết vòng lại đầu truyện.

## 1.1.2 — truyện bé: bắt nhân vật nhân đôi, từ tiếng Anh giọng bản xứ; kênh bếp: nhạc Lyria, khung dọc theo nội dung (20/11/2026)

- Kênh bếp: khung dọc theo nội dung (`FRAMING_AUTO`, mặc định bật): nguồn có dải đen thì bỏ dải đen; nguồn ngang cắt
  khung 9:16 theo vùng có tay / chảo, hoạt động rải khắp khung thì đặt nguyên khung lên nền mờ thay vì cắt mất 2/3 hình.
- Kênh bếp: dò cảnh người gốc nói vào máy (YuNet) và cận neo đáy xuống tay / món (`TALK_ZOOM`, tắt mặc định — xem chi tiết).
- Kênh bếp: dò chuyển cảnh thích nghi (so mỗi khung với các khung quanh nó, theo AdaptiveDetector của PySceneDetect)
  thay ngưỡng cứng: máy rung / lia nhanh không còn bị tính là chuyển cảnh, cắt nhảy cùng bối cảnh được bắt. Đo 20/11:
  F1 0,879 -> 0,933 (Botkeep mức nhanh 0,893 -> 0,966), CPU +2-5%.
- Kênh bếp, xoá chữ LaMa (Kaggle): chỉ vẽ lại chỗ có chữ thật trong dải (nét chữ từng khung, nới phủ viền / bóng)
  thay cho cả hình chữ nhật — tay, đồ ăn, nồi đi qua dải giữ nguyên; phụ đề 2 dòng tràn ra ngoài dải vẫn xoá trọn; mặt nạ
  giữ thêm 3 khung trước / sau chữ, nền đứng yên trộn với khung trước nên dải đỡ nhấp nháy. `TEXT_INPAINT=band` = cách cũ.
- Giọng VieNeu (kênh bếp + truyện bé, Kaggle): Whisper large-v3-turbo nghe lại từng câu vừa đọc; câu đọc lặp / sai nhiều
  (CER > 0,25 hoặc một cụm 3 từ nghe lặp) thì đọc lại, tối đa 2 lần, giữ bản tốt nhất; còn sai thì ghi chú trong job.
  `VOICE_QA=0` để tắt; không có GPU / Whisper lỗi thì giữ giọng như cũ.
- Kênh bếp, thử nghiệm: tách giọng gốc bằng Mel-Band RoFormer trên Kaggle (`VOICE_SEP_MODEL=auto`, mặc định vẫn `kim`).
- Kênh bếp: nhạc nền (video không lời) và nhạc lót dưới lời đọc lấy từ kho tự tạo bằng Lyria RealTime như truyện bé
  (`BGM_SOURCE=lyria`, mặc định): 3 màu theo món (ấm cúng / sôi động / thư giãn), tạo dần trong nền, đẩy lên Kaggle thành
  dataset `rmvideo-cook-bgm`, không cần PUBLIC_URL, không bị tắt tiếng vì bản quyền. Lệnh `cook_bgm` / nút web tạo đủ kho.
- Truyện bé: từ tiếng Anh (câu dạy từ, câu ôn từ màn kết) đọc bằng giọng Anh bản xứ (edge-tts, `KIDS_EN_VOICE`, mặc định
  en-US-JennyNeural), phần tiếng Việt vẫn VieNeu, nối lại trong clip của cảnh. Đo bằng Whisper trên video job 1: VieNeu đọc
  «sun» thành «súng / xuống», «jump» thành «Trân / trâm»; bản mới Whisper nghe ra đúng «Sun», «Jump», «Happy».
- Truyện bé: bộ kiểm ảnh bắt được nhân vật nhân đôi trên ảnh vẽ bằng LoRA (job 1: Gấu ôm HAI Thỏ ở cảnh 7, thêm một gấu con ở
  cảnh 8 — bộ kiểm cũ cho qua cả hai). Ngưỡng đầu 0,3 -> 0,18, khung bao nhiều đầu không nuốt các đầu bên trong, đầu thứ hai
  lệch sang bên không bị coi là thân áo, thêm phép đếm theo loài. Đo trên 85 khung hình video job 1: bắt 13/13 khung nhân
  đôi (trước: 0), 0 khung báo nhầm ở 7 cảnh sạch.
- Truyện bé: prompt ảnh nói đúng số bạn (cảnh 1 bạn không còn «All friends…»), «each appearing only once» ngay đầu prompt;
  vật đang dạy («mặt trời đó») phải có trong hình (job 1 cảnh 1 dạy «sun» mà hình không có mặt trời).

### Chi tiết
- **Khung dọc theo nội dung** (`rmvideo/media/framing.py`): đo một lần mỗi job trên Botkeep (8 cặp khung xám 240px cách
  0,25 giây, cùng chỗ với chọn tông màu): hàng / cột tối ở MỌI khung mẫu là dải đen (cảnh tối không bị nhận nhầm); nội dung
  ngang (rộng/cao > 0,66) đo chuyển động theo cột, mỗi cặp khung chuẩn hoá riêng; cửa sổ 9:16 chứa ≥ 55% chuyển động -> cắt
  cửa sổ đó, ít hơn mà nguồn rất ngang (≥ 1,2) -> nguyên khung vừa bề ngang trên nền mờ của chính nó (nền làm ở 1/8 cỡ,
  gần như không tốn CPU), nguồn hơi ngang -> cắt giữa như cũ. `look_chain` dùng khung đã chọn ở mọi nơi (video chính, khúc
  kế hoạch dựng, clip phụ, đoạn mở đầu, ảnh bìa; nhãn bộ lọc riêng mỗi lần gọi); dải chữ gốc đổi sang khung ra
  (`map_bands`: che mờ + vị trí phụ đề); Kaggle nhận `spec["framing"]`. Đo trên video nấu ăn Wikimedia Commons (giấy phép
  mở): video ngang trong khung dọc có dải đen -> bỏ 69% khung đen, nền mờ; nguồn ngang bếp ngoài trời và quay tay -> nền
  mờ (tâm chuyển động lệch 73-195/240 cột giữa các cảnh, cắt cố định nào cũng mất chảo ở vài cảnh); nguồn vuông -> cắt.
  Đo 5-9 giây / video trên máy phát triển đang tải nặng. Cắt cửa sổ theo TỪNG CẢNH (chủ thể đổi chỗ) chưa làm.
- **Cảnh người gốc nói vào máy** (`rmvideo/media/talking.py`, `TALK_ZOOM`): YuNet (OpenCV Zoo, MIT, 230KB ONNX, tải từ
  Hugging Face / GitHub media, kiểm SHA-256, chạy bằng onnxruntime có sẵn) trên ảnh thu nhỏ bước phân tích đã trích, ≤ ~1
  ảnh/giây (46-60 ms/ảnh 384px trên CPU). Bỏ mặt đứng yên tuyệt đối qua ≥ 6 ảnh (đo: hai bức tranh chân dung treo tường
  được nhận là mặt 0,88-0,90 điểm); mỗi ảnh lấy mặt cao ≥ 60% mặt lớn nhất và ≥ 10% khung; quãng có lời gốc dài ≥ 2 giây,
  miệng (phân vị 80) ở trên 42% khung -> khúc chính nằm ≥ 50% trong quãng cận vừa đủ cắt miệng (≤ 1,6), neo đáy
  (`edl.Piece.ay`, `look_chain(anchor_y=)`, `zoomed_bands` theo neo; bản lưu cũ không đổi). Tắt mặc định: trên video hai
  người dẫn đứng nói, cận neo đáy chỉ còn thân người cụt đầu; chuyển động dưới miệng không tách được «tay đang làm món»
  (trung vị 0,04-0,13) với «đứng nói, vung tay» (0,20). Bật khi nguồn chủ yếu «vừa nói vừa làm món».
- **Dò chuyển cảnh thích nghi** (`scenes.py`): vẫn một lượt giải mã 320px như cũ, nhưng `scdet` in độ khác khung trước
  (mafd) của mọi khung. Điểm cắt là khung có mafd ≥ 8 và gấp ≥ 3 lần trung bình ±2 khung lân cận (đổi rất mạnh ≥ 16 chỉ
  cần gấp 2,2: máy rung kèm bỏ khung ở mức fast); khung trùng (mafd≈0) bỏ qua; vẫn giữ khoảng cách 0,8 giây. Bộ cũ giữ ở
  `scenes.CUT_DETECTOR = "fixed"`; FFmpeg chưa có scdet (< 4.4) tự dùng bộ cũ. Đo bằng nhãn tay (lệch ≤ 0,25 giây), FFmpeg
  1 luồng, giải mã full + fast, trên video nấu ăn Wikimedia Commons (100 giây 10 cắt; 58 giây quay tay 0 cắt; 9,6 giây 0 cắt),
  video ghép có hơi nước / nhấp nháy / loé trắng / 2 hoà tan 0,5 giây và video 12 cắt nhảy cùng bối cảnh: cũ P 0,911 R 0,850
  F1 0,879, mới P 0,933 R 0,933 F1 0,933. Cắt cứng bắt 56/56 (cũ 51/56); bỏ được cú lia nhanh bộ cũ báo nhầm. Hoà tan cả hai
  đều không bắt (đã thử mafd 4 khung/giây và màu trung bình: không tách được khỏi máy rung; TransNetV2 trên Kaggle bắt được
  nhưng cần trọng số + torch, chưa làm); loé trắng một khung cả hai đều báo nhầm. CPU cả lượt phân tích video 100 giây: fast
  4,5 -> 4,8 giây, full 9,0 -> 9,5 giây. Khoá cache `scenes` không đổi: bản đã duyệt dựng lại vẫn dùng điểm cắt đã duyệt.
- **Xoá chữ theo nét chữ** (`rmvideo/media/inpaint.py`, `MASK="text"`): pixel chữ (sáng sát tối như textzone) -> cắt XY
  thành dòng chữ, bỏ cụm thấp < 1% khung hay mỗi hàng < 3 nét (mép mực trắng trên thớt tối), chỉ lấy cụm đứng yên (khung kề
  chồng ≥ 50%), nới 0,8% chiều cao; cụm nằm ≥ 1/3 trong dải được lấn sang phần ngữ cảnh (dải textzone hẹp với phụ đề 2 dòng).
  `HOLD=3` khung trước / sau (đọc trước 4 khung), `BLEND=0.6` trộn vùng vẽ khung trước ở cột nền đứng yên. Không dùng STTN:
  kho researchmm/STTN không ghi giấy phép cho mã / trọng số, trọng số chỉ trên Google Drive. Đo 20/11 trên CPU (video
  720x1280 10 giây có tay, mực trắng, dao đi qua; phụ đề drawtext trắng viền đen có hiện / tắt dần và 2 dòng; bản không chữ
  làm đáp án; LaMa nửa cỡ như nguồn 1080p): trong dải, lệch gốc ngoài chữ MAE 12,8 -> 5,6 (PSNR 20,8 -> 28,2 dB; mức sàn
  nén lại 3,7 / 32,8), trên chữ 31,4 -> 14,4 (14,0 -> 21,0 dB); khung còn chữ 14,4% -> 0%; đổi giữa hai khung lệch gốc
  10,2 -> 6,0 (vùng chữ 14,3 -> 8,8). Vẽ thừa ngoài chữ 44% dải -> 14%. CPU thêm ~6 ms/khung ở 1080x1920 (~16 giây cho video
  90 giây). Chưa đo trên T4; chữ vàng / chữ trong ô nền màu chưa thử (ô nền màu: `TEXT_INPAINT=band`).
- **Nghe lại giọng VieNeu** (`rmvideo/media/voice_qa.py`, `VOICE_QA`): `kaggle_job.make_synth` (nhánh VieNeu) bọc synth;
  faster-whisper large-v3-turbo (cuda, int8_float16, vi, beam 5) nghe từng mẩu ≥ 4 từ, hai bên chuẩn hoá qua
  `vi_text.normalize` (số -> chữ), giữ dấu thanh. Hỏng khi CER > 0,25 hoặc một cụm 3 từ nghe ra lặp nhiều hơn trong lời;
  đọc lại tối đa 2 lần (VieNeu ngẫu nhiên: 12/12 lần đọc lại ra file khác), giữ bản không hỏng / CER thấp nhất; thống kê
  `timings.voice_qa` {checked, redo, worst_cer, secs}. Đo 20/11 trên 76 clip (Thục Đoan + Mỹ Duyên, Whisper turbo CPU): 54
  câu nấu ăn đọc đúng CER trung vị 0,022, cao nhất 0,097 (Whisper nghe nhầm giọng Nam «nêm» -> «nem»); câu có từ tiếng Anh
  VieNeu tự đọc tới 0,197. Đoạn lỗi 20/11 («Bé nói theo nè, súng» hai lần) đọc lại 3 lần thì 2 lần lặp y lỗi cũ (CER chỉ
  0,19-0,21, lẫn với câu đúng — bắt bằng cụm 3 từ lặp: 3/3 clip lặp, 0/74 báo nhầm), 1 lần đúng; chạy thật hết đường
  make_synth: bản đầu lặp, đọc lại 1 lần là đúng (CER 0,049). Giới hạn: đọc sai MỘT con số trong câu dài chỉ làm CER lên
  ~0,05-0,07, chưa bắt được. `faster-whisper` cài bằng lệnh pip RIÊNG nối cuối (`kaggle_worker.PIP_QA`): cài lỗi thì chỉ mất
  bước nghe lại. Thời gian trên T4 chưa đo (ước vài chục giây / job: tải model 1,6 GB + ~0,2-0,5 giây / mẩu).
- **Tách giọng RoFormer** (`vocal_sep.py`, `VOICE_SEP_MODEL=auto`, thử nghiệm): phiên phân tích Kaggle (GPU) tách bằng
  Mel-Band RoFormer (Kimberley Jensen, `vocals_mel_band_roformer.ckpt` 913MB qua audio-separator 0.48.0 MIT; file trùng
  SHA-256 `MelBandRoformer.ckpt` ở HF KimberleyJSN/melbandroformer, thẻ model ghi MIT; repo GitHub không có LICENSE, dữ liệu
  train không công bố) trong tiến trình con ≤ 7 phút; lỗi / quá giờ / không CUDA thì Kim_Vocal_2 như cũ. Lấy giọng từ
  `demix` (đúng biên độ), mặt nạ phổ k=8, không lượt 2. Đo 20/11 trên 3 hỗn hợp 45 giây biết trước (giọng edge-tts + nền
  thật / xèo tổng hợp / xèo nhỏ hơn giọng 25 dB; cửa sổ 250ms như bản 32), so với Kim 2 lượt + mặt nạ: giọng sót -46,5 /
  -56,6 / -74,4 dB (Kim -46,6 / -57,3 / -69,2), xèo >3,5kHz lúc có lời mất 0,5 / 0,1 / 1,1 dB (Kim 0,8 / 0,5 / 1,8). CPU ~145
  giây máy cho 10 giây audio (một lượt Kim ~21 giây). Mặc định vẫn `kim`: chưa chạy thật trên Kaggle (gói đòi numpy ≥ 2 +
  onnx-weekly / protobuf mới, tải 913MB mỗi phiên), lợi ích đo được nhỏ. Bật `auto` rồi xem log một video.
- **Soát lại cả bản 1.1.2 (20/11)**: kho Lyria bếp đủ bài mà còn bài chưa lên Kaggle (lần đẩy trước lỗi, kho tạo lúc
  Kaggle tắt) thì tự đẩy trong nền (`bgm.fill_later`); model dò mặt không tải được thì báo lỗi MỘT lần thay vì thử tải lại
  với từng ảnh (mỗi lần tới 60 giây); khung dọc khớp theo TỈ LỆ khung, đổi cỡ vùng cắt khi Kaggle tự tải nguồn ở độ phân
  giải khác bản Botkeep đã đo (trước đây Kaggle cắt giữa mà phụ đề vẫn đặt theo khung mới); nguồn hơi ngang không rõ chủ thể
  giữ cách cũ, không ghi chú rỗng; lý do vẽ lại ảnh ghi đúng số bạn cùng loài; từ dạy «run» trùng chữ tiếng Việt («run run vì
  sợ») chỉ đọc giọng Anh ở câu dạy / câu ôn từ (`dialogue.VI_HOMOGRAPHS`). Giữ nguyên: dựng lại bản đã duyệt vẫn dùng điểm
  cắt đã lưu (bộ nhớ đệm `scenes`), để khớp đúng lời đã duyệt.
- **Nhạc nền bếp bằng Lyria**: lõi kho nhạc Lyria tách từ `rmvideo/kids/bgm.py` thành `rmvideo/media/lyria.py` (`Lib`: thư mục,
  dataset, các màu, độ dài bài) dùng chung; `rmvideo/kids/bgm.py` giữ nguyên giao diện. Bếp (`bgm.py`): `MOODS` cozy / upbeat /
  chill (prompt chỉ tả nhạc cụ, nhịp, cảm giác — Lyria lọc tên nghệ sĩ), bài 150 giây (video dài hơn thì nhạc lặp như cũ),
  `mood_for` đếm chữ khớp trong tên món + tiêu đề + mô tả (hoà / không khớp: ấm cúng, review: sôi động). `choose`: đúng màu,
  thiếu thì màu khác, kho trống thì thư viện của mình; dựng trên Kaggle chỉ lấy bài đã đẩy dataset. Màu thiếu bài thì
  `fill_later` tạo MỘT bài trong nền rồi đẩy dataset (một việc một lúc, Lyria lỗi nghỉ 30 phút) — khác truyện bé (tạo ngay
  trong job), vì job bếp không nên chờ ~3 phút. Kaggle: bài Lyria gửi dạng file trong dataset gắn vào phiên
  (`bed_spec(music_ref=)`, `build_spec` nhạc lót, `produce_batch` gộp `dataset_sources` của cả lô). Web: dòng trạng thái kho +
  nút «Tạo đủ kho Lyria» (`POST /api/bgm/lyria`); console `cook_bgm`. Chưa chạy Lyria thật với 3 prompt bếp (máy phát triển
  không có key Gemini): lần tạo đầu xem log «Nhạc bếp: Lyria lọc prompt» nếu có.
- **Giọng Anh** (`rmvideo/kids/dialogue.py`: `split_english`, `english_clip`; `rmvideo/kids/job.py`): mỗi đoạn lời (người kể /
  nhân vật) tách theo các từ tiếng Anh của đề (đứng riêng, không phân biệt hoa thường, dấu câu dính sau đi kèm để giọng Anh lên
  giọng đúng «sun!»): «À, mặt trời đó tiếng Anh là» (VieNeu) + «sun.» (giọng Anh) + «Bé nói theo nè:» (VieNeu) + «sun!» (giọng
  Anh). edge-tts đệm ~0,2 s lặng đầu và ~1,2 s lặng cuối -> cắt còn 40/60 ms; đọc chậm 10%; mỗi mẩu kéo về cùng mức RMS như
  trước. Mỗi cụm chữ Anh chỉ gọi edge-tts một lần, thử lại 3 lần; vẫn lỗi thì đoạn chứa nó VieNeu đọc nguyên như cũ, ghi vào
  `notes` (không mất tiếng, không hỏng job). Kaggle đã cài sẵn edge-tts (gói PIP của notebook). `timings.en_voice` ghi giọng đã
  dùng. Cài đặt `KIDS_EN_VOICE`: Jenny (nữ, chuẩn) / Ana (bé gái) / Ava / Guy / `off`. Nghe thử VieNeu CPU + edge thật: VieNeu
  đọc nguyên câu còn tự lặp «Bé nói theo nè, súng» hai lần; bản tách không lặp.
- **Kiểm ảnh** (`rmvideo/kids/imgcheck.py`): OWLv2 chấm đầu trên ảnh LoRA (lông nỉ) thấp hơn hẳn ảnh FLUX trơn đo 19/11 — đầu
  gấu 0,15–0,23, đầu thỏ thứ hai 0,297 — nên ngưỡng 0,3 không thấy bản sao. `THRESHOLD` 0,18 (dải an toàn đo được 0,15–0,2;
  0,12 bắt đầu báo nhầm). `_groups`: khung bao trọn ≥ 2 khung tách rời (một khung «a rabbit head» 0,32 bao cả hai thỏ, điểm cao
  nhất) bị bỏ, các đầu bên trong giữ lại. `_is_body`: khung dưới một đầu chỉ là thân áo khi thẳng hàng (tâm lệch ≤ 25%) hoặc
  vùng giữa mang màu áo — luật cũ (mọi khung dưới đầu) gộp mất đầu thỏ thứ hai ló dưới cằm thỏ thứ nhất (lệch 54%). `species_twins`:
  hai đầu cùng loài ≥ 0,25 mà cảnh chỉ có một bạn loài đó -> nhân đôi. Test hồi quy dùng khung thật đo từ video job 1.
- **Prompt ảnh** (`rmvideo/kids/prompts.py`): `PROPORTION_ONE_EN` / `PROPORTION_TWO_EN` thay câu «All friends…» cho mọi cảnh;
  «Exactly one character in the picture, alone» / «Exactly two friends in the picture, each appearing only once» (nói khẳng định,
  FLUX schnell không có prompt âm); từ dạy nhóm vật / thiên nhiên không có tư thế -> «the sun clearly visible in the sky» (con
  vật không ép: bộ kiểm sẽ đếm nó là đầu thừa).

## 1.1.1 — xoá chữ in cứng bằng LaMa (19/11/2026)

- Nhạc bé: cả phiên Lyria giới hạn `TIMEOUT + STALL` giây (`asyncio.wait_for`): trước đây hạn giờ chỉ xét khi có gói
  gửi về, kết nối đứng im thì job truyện bé kẹt mãi ở «chọn nhạc nền». Test truyện bé không gọi Lyria thật nữa (CI 20/11
  treo 30 phút ở 94%). CI: Pillow, pytest-timeout 5 phút/test, job 25 phút, in bản ffmpeg (ubuntu-latest 26.04 = FFmpeg 8).
- Kênh bếp, LaMa: video có cờ xoay 90°/270° đọc theo khung hiển thị (`inpaint._probe`), không cắt khung sai chiều.
- Truyện bé: lưu LoRA nhân vật trong repo (`lora/dcn_lora_v1.safetensors`, Git LFS, sha256 e5e1d8a5…) +
  `scripts/push_kids_lora.py` tạo lại dataset Kaggle `rmvideo-kids-lora` từ bản này; `lora/` không vào gói Botkeep.
- Truyện bé, hình theo lời kể (xem mẫu 32 với mắt đạo diễn, 20/11): model ghi đồ vật chính `prop_vi`/`prop_en` (bộ kiểm đòi có
  trong lời cảnh 1–2), prompt ảnh ép đồ vật «clearly visible» ở cảnh 1 và cảnh lời nhắc; từ dạy là hành động / cảm xúc có `pose`
  (data.json) ghép vào prompt, từ cần chạm nhau (`contact`: hug/help/share) được OWLv2 soát hai áo tách rời (`imgcheck.contact_ok`)
  và vẽ lại; đồ vật chính được OWLv2 dò thêm («a toy box», `imgcheck.PROP_THR`), thiếu thì vẽ lại (trừ cảnh lời nói nó đang
  mất / đang tìm, `prompts.PROP_LOST_RE`); ánh sáng theo lời (`prompts.lighting_en`: sắp tối → hoàng hôn, trăng → đêm, sáng sớm, mưa) và cảm xúc theo cụm cuối
  trong lời (`emotion_en`); ngân sách 165 từ cho T5. Ảnh câu móc chọn theo lời (`story.hook_scene`: cảnh 2–5 nhiều dấu hiệu rắc
  rối nhất, hoà thì cảnh sau), clip móc zoom chặt hơn 0,22 (`render.HOOK_ZOOM`).
- Soát code đợt 20/11 (truyện bé + Kaggle): `_call_gemini(model=…)` nhận model riêng cho từng lượt — `writer.GeminiBackend`
  không đổi `config.GEMINI_MODEL` chung nữa (kênh bếp gọi Gemini song song trên cùng tiến trình; model truyện bé bị ngừng 404
  không còn ghi đè Cài đặt). Kaggle trả `brief` cuối (Qwen viết trên Kaggle thì từ hôm nay chốt ở đó) → bài đăng và bộ nhớ
  từ (`remember_done` ghi `words`/`plot` thật) theo đúng từ đã dạy. Vòng tự động ghi `pending/posts/streak/paused` lên bản mới
  nhất của `kids_auto.json` (`save_tick`) — không ghi đè mất truyện worker / nút «Làm 1 truyện ngay» ghi trong lúc chờ Facebook
  tải video. Phụ đề trả theo thời gian (câu móc đứng đầu SRT, mốc tiếng động «Bịch!» trong câu móc có nảy). Bộ kiểm ảnh hết
  lượt giữ ảnh ÍT LỖI nhất (số lý do hỏng, lệch số đầu) thay vì ít đầu nhất. `images.find_local` so tên THƯ MỤC model («dev»
  trong tên tài khoản Kaggle không bị nhận nhầm, «flux» không bắt thư mục flux-dev). Qwen: soát lại (`_revise`) trước khi tắt
  llama-server; thẻ chữ font dự phòng có `.size`.
- Kênh bếp: `TEXT_INPAINT=1` (mặc định) — khi bóc lời + phân tích hình trên Kaggle, `rmvideo/media/inpaint.py` chạy big-lama.pt
  (TorchScript LaMa) vẽ lại nền ở các dải chữ gốc trên mọi khung (cắt dải + ngữ cảnh 48px, mặt nạ bỏ 6% hai mép cho logo góc,
  lô 8 khung, NVENC) → `clean.mp4` về Botkeep, cache theo video; dựng (Botkeep hoặc Kaggle qua `PUBLIC_URL`) dùng video sạch,
  chỉ che mờ dải nào chưa xoá (`remake.uncovered`), ghi chú «Đã xoá chữ gốc ở N dải bằng LaMa». Lỗi → che mờ như cũ.
- Truyện bé: bộ kiểm ảnh soát áo đúng chủ (`imgcheck.shirt_owner` / `owners_ok`: áo dưới đầu thỏ phải đỏ, dưới đầu gấu phải
  xanh dương…; đo thật mẫu 32: Thỏ mặc áo xanh của Gấu, Gấu không áo — chỉ một áo nên kiểm «hai áo cùng màu» không bắt);
  `check` trả lý do hỏng cụ thể vào log.
- Truyện bé: LoRA 4 nhân vật (`KIDS_LORA`, mặc định `dcn_lora_v1`) — train 20/11 trên Kaggle T4 bằng ai-toolkit (FLUX.1-schnell
  + adapter huấn luyện của ostris, Apache-2.0; 144 ảnh do pipeline tự vẽ, 36 ảnh / bạn; 600 bước fp16, transformer + T5 nén
  uint4, embedding T5 tính sẵn ngoài trainer để vừa 14,5 GB; 75 phút). File lưu ở dataset riêng tư `rmvideo-kids-lora`; phiên
  dựng gắn dataset, nạp bằng `pipe.load_lora_weights` (scale 0,9), prompt thêm từ khoá thotrang / gaunau / meocam / socnho
  (`characters[].lora_token`). Không có dataset thì tự vẽ không LoRA (`kaggle_worker.lora_source`). Đo trên 8 cảnh mẫu 31:
  cùng một gương mặt Thỏ Trắng ở mọi cảnh, hết ảnh hai đầu và chữ in lên áo; +80 giây mỗi truyện. Notebook cài thêm `peft`.
  `kaggle_api.outputs` gộp mọi trang đầu ra.
- Truyện bé: prompt ảnh khoá tỉ lệ nhân vật (`PROPORTION_EN`: cùng chiều cao, dáng bé con), sóc không «tiny»; bộ kiểm ảnh
  thêm phép đo hai đầu to nhỏ lệch quá 2 lần (`imgcheck.sizes_ok`). Thử Z-Image-Turbo trên T4: ảnh đen (fp16), giữ FLUX.
- Truyện bé: bỏ câu kết «Các bé ơi, nhớ… nha!» (phản hồi 19/11: nghe giảng, «trớt»): cảnh 8 kết bằng hình ảnh ấm vòng lại
  cảnh 1 (khung truyện, lời nhắc, truyện mẫu, bộ kiểm báo khi cảnh 8 nói với «các bé»); câu ôn từ trong màn kết đổi
  «Giỏi lắm, bé nhớ hết rồi!» -> «Hẹn gặp lại bé ở chuyện sau!».
- Truyện bé: kiểm ảnh hai đầu / nhân vật nhân đôi (`rmvideo/kids/imgcheck.py`, `KIDS_IMAGE_CHECK`): OWLv2 đếm đầu nhân vật
  sau khi FLUX vẽ (gộp khung lồng nhau, bỏ khung thân áo dưới đầu, ngưỡng 0,3; đo thật 16 ảnh: 0 báo nhầm), thừa đầu so với
  số bạn trong cảnh thì vẽ lại với seed khác (tối đa 2 lần), timings ghi `image_checked` / `image_redo`. Soát cả màu áo:
  khung «a t-shirt» -> sắc độ vùng giữa (đỏ / xanh lá / xanh dương / vàng; cam = lông mèo không tính); áo màu ngoài bộ màu
  của các bạn trong cảnh, hay hai áo cùng màu khi hai bạn khác màu (đo thật mẫu 29: Mèo Cam mặc áo đỏ của Thỏ) -> vẽ lại.
- Truyện bé: câu dạy từ — dạng đố hỏi rồi mới đáp («Đố bé biết trái banh đó tiếng Anh là gì? Là ball!»), vật trong cảnh gọi
  «đó», không chèn sau câu hỏi cho bé (câu hỏi vẫn là câu cuối cảnh); cân âm lượng từng đoạn giọng trước khi nối
  (`dialogue.rms_db`, RMS −20 dBFS ±12 dB).
- Truyện bé: viết lại theo lỗi thì SỬA bản nháp trước (`prompts.messages(previous=)`) thay vì viết truyện khác; truyện tối đa
  200 chữ, trên 215 là lỗi chặn (đo thật mẫu 27: 221 chữ -> 91,6 s, QA loại); thông báo dài kèm cảnh dài nhất; dựng có mức đọc
  nhanh đường cùng `TEMPO_HARD` 1,22.
- Truyện bé: Gemini hai model theo vai — `KIDS_GEMINI_MODEL` (mặc định gemini-4-hydrogen, `KIDS_GEMINI_THINKING` low) viết nháp,
  `KIDS_GEMINI_REVISE_MODEL` (gemini-3.5-flash-lite) viết lại theo lỗi và tự soát; `prompt_engine._call_gemini(thinking=)` đặt mức
  suy nghĩ cho Gemini 4; model của vai quá tải / hết lượt thì model kia làm thay (`writer.GeminiBackend`, `llm.Backend.chat(role=)`).
- Truyện bé: nhạc nền Lyria RealTime thành kho theo màu khung truyện (`rmvideo/kids/bgm.py`, `plots[].mood`, `KIDS_BGM`, lệnh
  `kids_bgm`), đẩy lên Kaggle dạng dataset riêng tư (`kaggle_api.upload_blob / dataset_push / dataset_wait`), Kaggle lấy file từ
  dataset đã gắn (`kaggle_job.fetch` «mounted»); `kids_auto.pick_music` theo chính sách KIDS_BGM.
- Truyện bé: kể cho cuốn theo sách tranh — lời nhắc có «bí kíp» (hỏi bé cuối cảnh rồi cảnh sau trả lời, điệp khúc có nhịp và
  đảo ở cảnh 6 theo `plots[].twist`, thất bại hài + tiếng động, cảm xúc qua hành động, nét riêng / câu cửa miệng từng bạn
  `characters[].quirk_vi`, kết vòng lại mở đầu), truyện mẫu viết lại theo đó; bộ kiểm thêm: thiếu câu hỏi cho bé, «các bạn / cả
  nhóm» khi hình chỉ 2 bạn, tiêu đề lạc truyện (`story.title_mismatch`); khung truyện chỉ gọi tên 1–2 bạn; checklist soát thêm
  mục «cuốn chưa?»; 3 từ tiếng Anh mỗi truyện, câu dạy từ không vào cảnh kết và không dồn 3 câu một cảnh; gạch ngang dài → phẩy.
- Truyện bé: giọng riêng từng nhân vật (`KIDS_MULTI_VOICE`, `rmvideo/kids/dialogue.py` tách lời thoại «…» theo tên người nói,
  `kaggle_job.make_synth` nhận giọng theo từng đoạn, nối lại theo cảnh); lời nhắc đòi lời kể trôi chảy (câu 5–14 chữ, từ nối),
  lời thoại luôn trong «…» có tên người nói; câu dạy từ có từ dẫn.
- Truyện bé: từ tiếng Anh chọn từ chính truyện (kho gợi ý theo bối cảnh, `story.choose_words` sau khi viết), tiêu đề không lộ bài
  học, câu dạy từ tránh cảnh 3 và 6; thẻ nghĩa trong truyện đổi sang viên vàng + bảng trắng (PIL) cùng kiểu bảng kết.
- Truyện bé: kho 10 khung cốt truyện (`data.json` «plots», `story.pick_plot` / `plot_beats`) rút từ truyện mầm non và podcast kể
  chuyện; lời nhắc theo 8 nhịp của khung + sợi chỉ xuyên suốt. Lời thoại: bộ kiểm chặn «nha/hen» > 3, câu móc kết «nha», câu lặp
  ngoài điệp khúc (`story.repeated_sentences`); câu dạy từ xoay vòng không «nha»; màn kết không phụ đề.
- Truyện bé: không còn màn hình đen — bỏ mờ từ đen / về đen, màn kết giữ nền sáng (phủ trắng 14%) với bảng «Hôm nay bé học»
  bo góc vẽ bằng PIL (`rmvideo/kids/cards.py`: viên vàng chữ Anh, nghĩa tím than, tagline xanh), thẻ tiêu đề cùng kiểu;
  thẻ nghĩa không hiện trong màn kết.
- Truyện bé: mở đầu «móc» 3 giây (`hook`/`hook_text` trong schema, `render.plan(hook_dur)`: clip móc = ảnh cảnh 3 zoom mạnh +
  câu móc đọc ngay + chữ to, thẻ tiêu đề lùi sau 2,2 giây, lời vào sớm), vai cảnh nhấn nhân quả và ba lần thử leo thang,
  Gemini tự soát lại theo checklist (`llm._revise`, `prompts.revise_messages`, bản sửa phải qua bộ kiểm).
- Truyện bé: Gemini viết trên Botkeep (xem 1.1.0, mục Gemini). Hiệu ứng động `KIDS_FX` (render.py): Ken Burns mạnh + nhịp thở,
  nảy zoom + rung máy khi lời có tiếng động (`hits_from_words`), hạt bokeh (PIL, overlay theo sin), vignette, phụ đề bật lên
  (`subs.write_ass(pop=True)`), whoosh khi chuyển cảnh + ting khi dạy từ (lavfi, trộn trước loudnorm).

## 1.1.0 — kênh truyện bé «Kể Bé Nghe» (18/11/2026)

- Thêm chế độ 🧸 Truyện bé: model trên Kaggle tự viết truyện 60–90 giây ở Đồi Cỏ Non (4 nhân vật cố định, một bài học, 3–5 từ tiếng Anh), vẽ 8 cảnh, đọc giọng miền Nam, dựng rồi đăng Fanpage RIÊNG.
- Đề truyện chọn bằng mã (bài học × bối cảnh × xung đột × kho từ), không lặp trong 30 ngày; kịch bản kiểm bằng mã, model viết lại khi chưa đạt.
- Nút «Làm 1 truyện ngay» trên web / lệnh `kids_now` để soát vài video đầu; bật `KIDS_AUTO=1` là tự làm 2 truyện/ngày, hẹn đăng 08:00 và 19:00.
- Lệnh `kids_setup` chuẩn bị model trên Kaggle một lần (biên dịch llama.cpp, lượng tử FLUX.1-schnell 4-bit).

### Chi tiết
- **Kiến trúc** (kế hoạch: `docs/KE_HOACH_KIDS_STORY.md`): Botkeep chọn đề (`rmvideo/kids/story.pick`) rồi gửi MỘT việc `kind="kids"`
  sang notebook `rmvideo-kids`; trên Kaggle `rmvideo/kids/job.py` chạy lần lượt model chữ (`llm.py`: llama-server + Qwen3.6-35B-A3B
  GGUF 4-bit, JSON theo schema, suy nghĩ trước tối đa `KIDS_LLM_THINK` token, viết lại tối đa 3 lần theo lỗi bộ kiểm), model ảnh
  (`images.py`: FLUX.1-schnell NF4 hoặc Z-Image-Turbo, 768×1344 → 1080×1920), giọng VieNeu (`KIDS_VOICE`, mặc định Thục Đoan), dựng
  (`render.py`). Không có đường lùi về Botkeep: Kaggle lỗi là job lỗi, vòng lịch chọn khung giờ khác và báo admin.
- **Đo thật 18/11 (9 lần chạy Kaggle, video đầu tiên 84 giây đạt QA)**: `/kaggle/input` chỉ đọc và file đầu ra mất quyền chạy → chép
  llama-server ra `/tmp`; `huggingface_hub<1.0` cho diffusers; T5 8-bit + transformer NF4 tràn T4 → mã hoá 8 prompt trước rồi bỏ T5, vẽ
  768×1344; VAE giải mã fp32 trên đúng thiết bị; chờ máy giờ cao điểm tới 60 phút → `KIDS_TIMEOUT` 125 phút; 236 chữ → 88,9 giây trượt
  QA → `render.plan` tự co đệm rồi đọc nhanh hơn (≤ ×1,15) cho ≤ 87 giây, QA hỏng vẫn giữ video + ảnh để xem; nạp FLUX từ ổ gắn 7–8 phút
  → chép về đĩa cục bộ bằng 4 luồng ngay đầu việc; model viết `action_en` bằng tiếng Việt, hỏi dồn dập và liệt kê «X nghĩa là Y» cho
  đủ chữ → bộ kiểm báo lỗi để viết lại (hành động dự phòng theo vai cảnh), prompt ảnh gọn cho 256 token T5, màu áo nói trước tên.
- **Dựng**: độ dài cảnh theo giọng đọc (tối thiểu 5 giây), Ken Burns + xfade êm dùng lại biểu thức của 📸, thẻ tiêu đề 3 giây đầu, thẻ
  «sorry = xin lỗi» khi từ được đọc lần đầu, màn kết «Hôm nay bé học» + tagline, phụ đề rải theo khoảng có tiếng, từ tiếng Anh tô màu
  (`subs.write_ass(highlight=…)`, style `kids`), nhạc nền ~16 dB dưới giọng tự hạ khi đang đọc (`assets/kids_bgm/` hoặc `KIDS_BGM_LINKS`),
  loudness −14 LUFS, NVENC. Ảnh bìa = khung lúc thẻ tiêu đề đang hiện.
- **Gemini viết truyện trên Botkeep (19/11)**: `KIDS_LLM_PROVIDER` auto/gemini/qwen, `KIDS_GEMINI_MODEL`; `rmvideo/kids/writer.py`
  (GeminiBackend cùng giao diện llama-server, dùng chung vòng kiểm/viết lại của `llm.generate_story`, gọi qua
  `prompt_engine._call_gemini` nên có thử lại / model dự phòng); truyện sẵn nằm trong `spec["story"]`, Kaggle bỏ bước model chữ.
  Key Gemini không bao giờ sang Kaggle. Đo: gemini-3.5-flash-lite 1 lượt, 3 giây, mạch lạc hơn Qwen 35B 4-bit.
- **Cách kể cho bé nhỏ (19/11)**: sau 6 video đo thật, lời còn rời rạc và từ tiếng Anh bị ép vào thoại; viết lại theo cách của
  truyện kể mầm non: truyện thuần tiếng Việt, 8 nhịp (chào bé, chuyện nhỏ, tiếng động, thử ba lần với điệp khúc, bạn giúp, bài học
  nói nhẹ, nhắn bé), truyện mẫu trong lời nhắc (chép ≥ 2 câu là lỗi). Kho từ đổi sang đồ vật / màu / con vật / lời chào / hành động
  đơn giản (107 từ), chọn theo bối cảnh + 1 từ theo bài học, 3 từ/truyện; mã chèn câu dạy từ «Trái banh, tiếng Anh là ball. Bé nói
  theo nha: ball!» ngay cảnh đồ vật xuất hiện (`story.add_beats`), model không còn thấy từ tiếng Anh.
- **Giọng miền Nam**: lời model qua `rmvideo/domain/dialect.south` + vài từ trẻ em (`story.south_kids`: ba, trái banh, cái nón, té, mắc cỡ, nha).
- **Đăng**: `autopost.publish/check_token/views_of` nhận `page`/`token` (Fanpage truyện bé: `KIDS_FB_PAGE_ID`, `KIDS_FB_PAGE_TOKEN`, không bao giờ
  gửi sang Kaggle). `kids_auto.py`: trạng thái `kids_auto.json`, khung `KIDS_TIMES`, làm trước 36 giờ, 3 truyện lỗi liên tiếp thì dừng.
- **Kaggle**: `kaggle_api.push` nhận notebook của người khác (`user/slug`) và dataset; `kaggle_worker._run_sync` theo `spec["slug"]`, gắn
  `kernel_sources`/`dataset_sources` của việc, tải thêm `fetch_files` (ảnh bìa, story.json); việc kids không chạy CPU khi hết giờ GPU.
  `KIDS_KAGGLE_SOURCES` trỏ tới notebook/dataset có sẵn llama-server (vd bản bạn đã biên dịch khi đo Qwen).
- **Cài đặt** nhóm 🧸 Truyện bé: `KIDS_AUTO`, `KIDS_TIMES`, `KIDS_FB_PAGE_ID`, `KIDS_FB_PAGE_TOKEN`, `KIDS_VOICE`, `KIDS_IMAGE_MODEL`,
  `KIDS_LLM_PROVIDER`, `KIDS_GEMINI_MODEL`, `KIDS_LLM_PATTERN`, `KIDS_LLM_HF`, `KIDS_LLM_THINK`, `KIDS_KAGGLE_SOURCES`, `KIDS_CHANNEL_NAME`, `KIDS_WORLD_NAME`, `KIDS_TAGLINE`,
  `KIDS_HASHTAGS`, `KIDS_BGM_LINKS`.
- Web: mục 🧸 Truyện bé (trạng thái, làm ngay, thử token, chuẩn bị model, chạy lại); API `/api/kids`, `/api/kids/{now|test|setup|setup_status|resume|tick}`.
  Console: `kids`, `kids_now`, `kids_tick`, `kids_setup`, `kids_setup_status`, `kids_fb_test`, `kids_resume`.
- Test: `tests/test_kids.py` (chọn đề, kiểm kịch bản, prompt, kế hoạch cảnh, dựng thật cỡ nhỏ, việc Kaggle với model giả, luồng Botkeep,
  lịch đăng, cài đặt, route). Chưa chạy thật trên Kaggle: phần model (llama-server, diffusers) sẽ chỉnh theo lần chạy đầu.
- Đo trên Kaggle 18/11 khi chạy `kids_setup`: cmake của llama.cpp đòi `libcuda.so` mà Kaggle chỉ có `libcuda.so.1` -> build với
  `GGML_CUDA_NO_VMM=ON`; repo `black-forest-labs/FLUX.1-schnell` đã khoá (gated) -> lấy bản sao công khai `unsloth/FLUX.1-schnell`;
  model chữ mặc định `lmstudio-community/Qwen3.6-35B-A3B-GGUF` (một file Q4_K_M 20,2GB). Notebook chuẩn bị lưu thêm Z-Image-Turbo
  4-bit khi còn chỗ.

## 1.0.1 — sửa theo soát video mực của job 1 (18/11/2026)

- Thẻ MẸO không còn bị logo che chữ: thẻ phía trên (mẹo, tua nhanh) đặt xuống dưới logo.
- Bản ngắn mở bằng câu hook + cảnh món của video gốc rồi mới điểm danh nguyên liệu (trước đây mở bằng mực sống trong nồi, chữ hook chồng lên thẻ nguyên liệu).
- AI không được lặp ý: nhắc lại thời lượng hay cụm đã nói (vd «luộc 4 phút» 3 lần, «không rách da» 3 lần) từ 2 đoạn trở lên là phải viết lại bằng điều mới đang thấy.
- Cảnh tĩnh (nồi nước sôi quay từ trên xuống) đổi cỡ khung rõ và dày hơn: tối đa 4 giây một lần, cận tới 1,3 lần.
- Câu chốt kênh luôn là câu riêng, không lặp «cả nhà»; phụ đề không cắt đôi tên kênh; câu hook không hiện phụ đề khi chữ hook to đang hiện.

### Chi tiết
- **Thẻ đè logo**:
  - bản 50 hạ logo xuống 9–18% chiều cao, thẻ MẸO vẫn đặt ở 12% và rộng gần hết khung;
  - logo vẽ sau nên che chữ: «Không cần rã đông mự[c]» ở 0:18–0:22.
  - Giờ `renderer.logo_bottom` tính đáy logo theo đúng tỉ lệ ảnh (logo tải lên có thể không vuông).
  - Thẻ ở nửa trên khung đặt dưới mức đó 1%; thẻ nguyên liệu / giá ở dưới giữ nguyên.
- **Hook bản ngắn**:
  - `short.plan_short(hook=…)`: khi không có đoạn mở đầu, giữ câu đầu của nguồn (`style_b._hook_end`, cùng luật bản đầy đủ có từ bản 43) làm khúc đầu;
  - khúc điểm danh, chữ «Nguyên liệu gồm» và thẻ số dời ra sau câu đó.
  - Kéo theo sửa một lỗi phụ: thẻ điểm danh trước đây bắt đầu ở giây 0, `hook_title_end` trả 0 và bị hiểu là «mặc định 3,3 giây», nên chữ hook đè lên thẻ.
  - Có đoạn mở đầu (cảnh món xong chiếu trước) thì đoạn đó đã là hook, bản ngắn giữ cách cũ.
- **Lời lặp ý**:
  - `prompt_engine.repeated_ideas` bắt một thời lượng (4 phút, bốn phút) hay một cụm 3 chữ có ≥ 2 chữ có nghĩa đã nói ở đoạn trước.
  - Bỏ qua tên món / nguyên liệu / cách nấu («mực hấp gừng», «nồi nước sôi»), khúc điểm danh / tóm tắt và câu hook.
  - Từ 2 đoạn lặp thì bắt AI viết lại «điều MỚI đang thấy trên hình»; bản viết lại ít lặp hơn được ưu tiên.
  - Trên lời thật của job 1, bộ dò bắt đúng 4 chỗ lặp: «lửa riu riu», «không rách da», «4 phút», «mực tươi ngon».
- **Cảnh tĩnh**:
  - khúc thuộc 35% ít chuyển động nhất của video dùng cỡ khung (1.0, 1.25, 1.1, 1.3) thay cho (1.0, 1.12, 1.0, 1.18);
  - chia tối đa 4 giây một khúc thay vì 6;
  - xét từng khúc, nên một quãng nói liền vừa có cảnh động vừa có cảnh tĩnh vẫn được chia đúng chỗ tĩnh.
- **Câu chốt**:
  - `brand._join_close`: lời đoạn cuối chưa chấm câu thì chấm; lời gọi «cả nhà / mọi người / bà con» ở cuối câu bỏ đi khi câu chốt đã gọi «cả nhà»;
  - `subs.group_words` không ngắt dòng giữa hai chữ liền nhau của tên kênh (`BRAND_NAME`);
  - `filtergraph.subtitle_texts(title_shown=True)` ẩn phụ đề câu hook khi câu đó dứt trong lúc chữ hook to còn hiện, kể cả khi không có đoạn mở đầu.
- Test: `tests/test_v101.py`.

## 1.0.0 — phiên bản mới: Zoom, thông báo, tông màu tự động, nhạc lót (18/11/2026)

- Telegram báo cả job làm trên web / tự đăng (xong kèm link tải, lỗi, chờ duyệt); nút «🔔 Gửi thử thông báo» trong Cài đặt nói rõ vì sao chưa nhận được.
- Thêm kênh Zoom Team Chat ngang hàng Telegram: nhắn link cho bot, nhận thông báo kèm link tải (không gửi file video).
- Tông màu tự chọn theo từng video: ánh sáng lạnh → Ấm mộc; tối, màu nhạt hoặc đã ám vàng → Tươi sáng; còn lại → Gốc.
- Nhạc lót thật nhỏ dưới lời đọc (lấy từ thư viện 🎵 Nhạc nền), tự hạ khi đang đọc; video gốc đã có nhạc rõ thì không lót.
- Đánh số phiên bản kiểu 1.0.0; mỗi lần lên phiên bản bot tự báo qua Telegram và Zoom.

Từ bản này đánh số MAJOR.MINOR.PATCH (`rmvideo/version.py`): sửa lỗi tăng số cuối (1.0.1), thêm tính năng tăng
số giữa (1.1.0), đổi lớn phải cài lại tăng số đầu. Mỗi phiên bản mở đầu bằng mục `## <phiên bản> — <tóm tắt> (<ngày>)`
và các dòng gạch đầu dòng tóm tắt: đó chính là tin bot gửi khi lên phiên bản.

### Thông báo Telegram: vì sao trước đây không nhận được
- Chỉ job gửi từ Telegram mới được báo, và báo vào đúng chat đó. Job tạo trên web hay tự đăng thì xong, lỗi hay chờ
  duyệt đều im lặng.
- Giờ mọi đường báo đi qua `rmvideo/app/notifier.py`:
  - job Telegram báo vào chat đó như cũ;
  - job Zoom báo vào đúng cuộc trò chuyện Zoom;
  - job web / tự đăng báo về chat quản trị (`ADMIN_CHAT_ID`, trống thì người đầu tiên trong `ALLOWED_USERS`) và
    người nhận trên Zoom. Tắt bằng `NOTIFY_JOBS=0`.
- Tin «xong» có link tải từng file (cần `PUBLIC_URL`) và ảnh bìa.
- Job bị từ chối vì máy thiếu chỗ trống trên đĩa cũng được báo (trước đây kết thúc im lặng, kể cả job Telegram;
  Codex soát PR #10 tìm ra).
- Nút **🔔 Gửi thử thông báo** (Cài đặt) gửi thật một tin và trả lý do cụ thể cho từng kênh, vd:
  - chưa đặt `BOT_TOKEN`;
  - chưa đặt `ADMIN_CHAT_ID`;
  - người nhận chưa bấm /start với bot;
  - bot bị chặn;
  - token sai.

### Kênh Zoom
- Đường nhận tin `POST /zoom/events`:
  - kiểm chữ ký HMAC bằng Secret Token, bỏ tin cũ hơn 5 phút;
  - trả lời xác minh địa chỉ `endpoint.url_validation`;
  - bỏ sự kiện Zoom gửi lặp;
  - trả lời trong 3 giây (việc nặng chạy nền);
  - chỉ người trong `ZOOM_ALLOWED_USERS` được dùng, người lạ được báo JID để chủ bot thêm vào.
- Lệnh:
  - gửi link (tối đa 5): làm lại (nấu ăn, giữ nguyên thời lượng);
  - thêm `review`, `30` / `60` / `90`, `full` / `split60` / `split90` / `highlight`, `tải`, `duyệt` để đổi;
  - `trạng thái`, `huỷ`, `id`, `help`.
- Bot trả lời bằng tin chữ: đã nhận, đang xử lý, xong + link tải + nội dung đăng, lỗi, chờ duyệt kịch bản trên web.
- Nơi trả lời đi theo job qua bước duyệt kịch bản và qua các phần của video dài.
- Cài một lần (Zoom App Marketplace → Develop → Build App → General App):
  1. App Credentials: Client ID, Client Secret.
  2. Features → Access: Secret Token.
  3. Features → Surface → Team Chat → Chatbot: Bot endpoint URL = `<PUBLIC_URL>/zoom/events`; ghi lại Bot JID.
  4. Điền 4 khoá ở Cài đặt → 🔑 Tài khoản & API.
  5. Cài app vào tài khoản (Local Test → Add App), nhắn bot `id` để lấy JID.
  6. Điền JID vào Cài đặt → 🎥 Zoom → «Người được dùng bot Zoom».
- Khoá Zoom là bí mật / tài khoản: phải nhập lại mật khẩu web khi đổi, không bao giờ gửi sang Kaggle.

### Phiên bản và báo lên phiên bản
- Lần khởi động đầu của phiên bản mới: gửi các dòng tóm tắt về Telegram và Zoom.
- Nhớ riêng từng kênh đã nhận (`.version_announced.json`): kênh chưa gửi được (chưa đặt chat id, chưa nhắn bot Zoom
  lần nào) thì lần khởi động sau gửi lại, kênh đã nhận không bị báo lặp.
- Phiên bản hiện cạnh tiêu đề trang web (chỉ khi đã đăng nhập) và trong log khởi động.

### Tông màu tự động (`BRAND_LOOK=auto`, mặc định mới)
- Đo 8 khung rải đều video gốc (chỉ giải mã khung khoá, ~1,4 giây cho nguồn 1080p dài 3 phút): độ sáng, độ tươi,
  độ ấm (đỏ trừ xanh lam). Dải đen viền trên / dưới không tính.
- Luật:
  - ám xanh / lạnh → Ấm mộc;
  - tối, màu nhạt hoặc đã ám vàng → Tươi sáng;
  - còn lại → Gốc.
- Đo trên video thật:
  - video mực (nồi inox, tường xám, rất nhạt) → Tươi sáng;
  - video gà → Gốc;
  - bản tạo lạnh 9000K / đèn huỳnh quang → Ấm mộc.
- Chọn một lần mỗi job, dùng chung cho video, đoạn mở đầu, đoạn chen và ảnh bìa; các phần của video dài cùng một tông.
- Kaggle dựng đúng tông Botkeep đã chọn.
- Máy đang lưu «Tươi sáng» (mặc định cũ) tự chuyển sang Tự động một lần; đã chọn tông khác thì giữ.

### Nhạc lót dưới lời đọc (`VOICE_BED=on`)
- Video có lời đọc lấy một bài trong thư viện 🎵 Nhạc nền (tránh 3 bài vừa dùng, lấy đoạn hay nhất của bài).
- Cách trộn:
  - bỏ bass dưới 150 Hz và phần trên 9 kHz;
  - mức trung bình thấp hơn giọng 18 dB;
  - tự hạ thêm khi giọng đang đọc;
  - vào 1 giây, ra 2 giây, tắt trong quãng giữ tiếng gốc.
- Đo trên video gà 20 giây:
  - âm lượng tổng vẫn -14 LUFS;
  - giọng giữ nguyên mức;
  - ở quãng lặng nhạc thấp hơn lời ~13 dB.
- Bản thử đầu tiên chưa bỏ bass: bass đẩy đỉnh tiếng vào bộ giới hạn, cả video nhỏ đi 2 dB. Đã sửa.
- Video gốc có nhạc rõ (nốt ngân trong tiếng nền / ngoài quãng có người nói) thì không lót thêm.
  - Nhạc gốc rất nhỏ dưới tiếng xèo thì bộ dò có thể không thấy. Nghe hai bài chồng nhau thì tắt ở Cài đặt → 🎬 Video & lời.
- Đường dự phòng «đọc một mạch» (AI không viết được lời có mốc thời gian) cũng có nhạc lót (Codex soát PR #10).
- Thư viện trống thì ghi chú và làm như cũ.
- Chỉ dùng nhạc miễn phí bản quyền: nhạc có bản quyền bị YouTube nhận diện, TikTok / Facebook tắt tiếng.

### Kiểm tra
- `tests/test_v100.py`: chữ ký Zoom, luồng nhận tin + lệnh + người lạ, định tuyến thông báo, lý do Telegram, phiên
  bản + báo một lần mỗi kênh, luật tông màu + đo khung thật, chuyển mặc định tông màu, bộ dò nhạc, đồ thị trộn nhạc
  lót, việc Kaggle mang nhạc lót + tông màu.
- Đã dựng thật trên video gà 60 giây (có / không nhạc lót) để đo các con số trên.
- CI chỉ chạy Python 3.13: Botkeep và Kaggle đều chạy 3.13. Mã gửi Kaggle vẫn được kiểm cú pháp 3.10.
  - Ba bản cũ chạy song song nên bỏ bớt không nhanh hơn. Phần nhanh hơn đến từ cache thư viện + pytest song song
    (`-n auto`), mỗi job trước đây mất 7–9 phút.
  - Mỗi lần đẩy chỉ chạy một lượt (trước đây chạy cả lượt push lẫn lượt PR); đẩy commit mới thì huỷ lượt cũ.
- Nhánh `botkeep` (không đổi phiên bản, không tạo bản phát hành): mã chạy bot + `rm-video-botkeep.zip` phẳng, vừa
  trình giải nén của Botkeep (≤ 250 mục; zip «Download ZIP» của nhánh chính đã ~270 mục nên bị từ chối). CI tự đồng
  bộ sau mỗi lần gộp vào nhánh chính (`scripts/botkeep_zip.py --commit`, nội dung không đổi thì không đẩy).

## Bản 50 — số đọc bằng chữ + soát video job 7 dưới góc nhìn đạo diễn TikTok (17/11/2026)

**Số đọc bằng chữ.** Gốc «dầu nóng khoảng một trăm bảy mươi độ»: bộ kiểm số trước đây chỉ hiểu MỘT chữ số đứng ngay
trước đơn vị, nên coi như gốc không có số, và AI viết đúng «170 độ» lại bị coi là bịa rồi bị xoá. Giờ hiểu hàng trăm /
chục / đơn vị, «linh / lẻ», «mốt / tư / lăm» và cách nói tắt («hai lăm» 25, «một trăm hai» 120, «trăm rưỡi» 150). Bỏ số
bịa viết bằng chữ cũng bỏ được trọn cụm.

**Góc nhìn đạo diễn (job 7, 3:08, 720p).** Đo trên video ra:
- 0,33 giây đầu tối đen (mờ từ đen vào).
- Câu hook khen chung chung.
- Hình đổi trung bình 3 giây một lần, nhưng có quãng 13 giây không đổi khung.
- 3 quãng lặng 4-5 giây.
- Câu cuối dứt sát màn kết.
- Âm lượng -14 LUFS, đúng chuẩn TikTok.

| Vấn đề | Sửa |
| --- | --- |
| Khung đầu tiên đen (mờ từ đen 0,33 giây): người lướt TikTok thấy màn đen trước | Vào thẳng hình từ khung đầu (đo lại: khung 0 sáng như khung giữa) |
| Câu hook «Mực hấp gừng giữ trọn vị ngọt tươi» khen chung, trong khi điểm ăn tiền là mẹo «mực đông đá không cần rã đông, thả thẳng vô nước sôi» (đã có sẵn trong phân tích món) | Lệnh viết lời nhận mẹo chính của video (mẹo người gốc nói, đã đối chiếu lời gốc): câu hook + chữ hook xoáy vào điều bất ngờ / kết quả của mẹo |
| Quãng 13 giây không đổi khung (người gốc nói một mạch, không ngắt câu nên không có chỗ đổi cỡ) | Không cỡ khung nào giữ quá 6 giây: quãng dài chia đều, đổi cận / xa. Video mực: 46 → 59 khúc, khúc dài nhất 13,6 → 5,6 giây. RAM dựng đo lại vẫn 571 MB |
| 3 quãng lặng 4-5 giây (1:35, 2:10, 2:24): khe dài 8-10 giây mà AI viết ~55% mức tối thiểu, lọt luật «quá ngắn» (dưới 60%) | Đoạn đọc xong còn lặng quá 3,5 giây mà chưa tới mức tối thiểu là «quá ngắn»; từ 2 đoạn như vậy thì bắt viết lại (tả thêm điều đang thấy) |
| 2:28 «Dĩa mực nóng hổi» khi mực còn trong vợt (gốc tới 2:43 mới «đổ ra») | Bắt lời gọi «dĩa + món» trước đoạn gốc đổ / bày ra dĩa → viết lại; vẫn còn thì đổi thành «mẻ mực». Chạy trên kịch bản các job trước: bắt đúng 2 chỗ cùng lỗi |
| 3:01 «thơm lừng rảnh rỗi nè» (chữ lạc nghĩa) | Thêm một lượt AI soát lời sau khi viết: chỉ sửa chữ sai nghĩa / vô nghĩa. Chỗ sửa phải nhỏ (≤ 30% số chữ), giữ nguyên liệu và con số, không chép lời gốc; sai thì bỏ chỗ sửa |
| Chữ «nha» cuối dứt đúng lúc màn kết tối lại | Lời đọc và phụ đề dứt trước màn kết 0,3 giây |
| (thấy khi viết test) «Mùi gừng bốc lên thơm lừng» bị coi là BỊA nguyên liệu «mùi» (rau mùi), bản viết lại tốt hơn bị bỏ | «mùi» đứng trước tên nguyên liệu khác là hương của nó, không phải rau mùi |

### Sửa theo đề xuất + góc nhìn đạo diễn TVC / YouTube

| Vấn đề | Sửa |
| --- | --- |
| Màn kết tối 72% cả khung rồi mờ về đen: dấu hiệu «hết rồi», người xem TikTok / Shorts lướt đi trước khi video tự quay vòng | Màn kết SÁNG: giữ cảnh món, chỉ một dải mờ (40-60% chiều cao) sau tên kênh + câu dưới tên; cuối video không mờ về đen (tiếng vẫn nhỏ dần 0,4 giây) — khung cuối nối thẳng về khung đầu |
| Logo sát mép trên bị nút tìm kiếm / tab của TikTok, Shorts, Reels che | Logo hạ xuống 9% chiều cao |
| Bản đầy đủ luôn 720p (thiết kế cũ để dựng nhanh), kể cả khi dựng trên Kaggle | Dựng trên Kaggle: bản đầy đủ cũng 1080p (Kaggle đủ RAM; giới hạn thời gian dựng vẫn áp). Trên Botkeep bản đầy đủ giữ 720p. Bản ngắn ≤ 90 giây vốn đã 1080p |
| Bài đăng của bản đầy đủ 3:08 vẫn ghi «YouTube Shorts … #Shorts» — YouTube chỉ xếp video dọc ≤ 3 phút vào Shorts | Bản dài hơn 3 phút: ghi «YouTube (video thường; muốn lên Shorts thì đăng bản ngắn)», bỏ #Shorts |
| Tiêu đề khen chung, không nêu điểm ăn tiền | Lệnh viết lời: tiêu đề nêu tên món kèm đúng mẹo chính (YouTube / Facebook bấm vì lời hứa trong tiêu đề) |
| (thấy khi đo cho mục 1080p) Bản ngắn ≤ 90 giây dựng 1080p: đo thật ffmpeg ngốn **1.235 MB** (dựng mạnh, cân bằng, 2 luồng); bản đầy đủ 1080p preset Chuẩn TVC **2.465 MB**. Botkeep 2 GB bị giết từ ~970 MB (job 6) → hễ Kaggle chờ máy, lùi về Botkeep là bản ngắn chết ở bước cuối | Trước khi chọn 1080p, đọc RAM trống của container: dưới 1,8 GB (cân bằng) / 3 GB (Chuẩn TVC) thì xuất 720p, kèm ghi chú «dựng trên Kaggle thì được 1080p» |

Codex PR #9:
- Lượt soát lời không được đổi THỨ TỰ số hay nguyên liệu. Trước đây chỉ so tập hợp, nên tráo «2 muỗng nước mắm, 1 muỗng đường» thành «1 muỗng nước mắm, 2 muỗng đường» vẫn lọt.
- Lời đọc dứt trước màn kết cả khi màn kết đè lên cuối video (chạm trần độ dài, không nối thêm được).

Đề xuất còn lại (cần quyết định của bạn, chưa làm bằng mã):
- **Nhạc nền nhẹ dưới lời đọc** (TVC luôn có): cần thư viện nhạc có bản quyền / miễn phí bản quyền. Nhạc có bản quyền sẽ bị YouTube Content ID nhận và TikTok tắt tiếng. Muốn thì làm ở bản sau (trộn -24 dB, tự nhỏ lại khi có lời).
- **Tông màu:** mặc định «tươi sáng» làm nồi inox, tường xám càng nhạt. Món luộc / hấp nên thử «ấm mộc» (Cài đặt → Tông màu video).
- **YouTube Shorts:** đăng bản ngắn ≤ 90 giây; bản 3 phút để đăng Facebook / YouTube video thường.

## Bản 49 — job 6 lỗi khi dựng trên Botkeep (17/11/2026)

Job 6: Kaggle chờ máy quá 35 phút (hàng chờ GPU T4 hôm đó 12-45 phút) → lùi về Botkeep → ffmpeg dựng mạnh chết ở giây
68 / 188, log chỉ có dòng tiến độ («ffmpeg lỗi: frame= 2062 fps=6.6 …»). Đây là lần đầu bản dựng mạnh phải dựng trên
Botkeep (job 3-5 dựng trên Kaggle, 31 GB RAM).

Đo lại bằng đúng lệnh dựng của bot trên video mực 1080×1920, kế hoạch dựng mạnh 46 khúc: ffmpeg ngốn **1,08 GB** (bản
thường 0,34 GB); ở 2 luồng như Botkeep là 0,97 GB, cộng bot trên máy 2 GB RAM → bị hệ thống giết.

| Lỗi | Sửa |
| --- | --- |
| Mỗi khúc chính (36 khúc) chạy riêng cả chuỗi màu: khử nhiễu hqdn3d (giữ khung trước), chỉnh màu, làm ấm, làm nét | Nguồn đủ lớn (không phải phóng to): mỗi khúc chỉ cắt khung + đổi cỡ, khử nhiễu / màu / làm nét chạy MỘT lần sau khi ghép (cả đoạn mở đầu và clip phụ); nguồn nhỏ giữ cách cũ |
| `-threads` chỉ đặt cho đầu vào đầu tiên; đầu vào phụ (đoạn mở đầu, clip phụ, các khúc của clip phụ) giải mã theo số lõi MÁY CHỦ — HEVC 1080×1920 ngốn 120 MB với 2 luồng, 277 MB với 16 luồng | Mọi đầu vào của mọi lệnh ffmpeg giải mã theo số lõi container |
| Lỗi ffmpeg bị giết không nói gì | Báo mã thoát; bị giết bằng tín hiệu thì ghi «bị hệ thống dừng (tín hiệu 9, thường do máy hết RAM)» |

Sau khi sửa, cùng lệnh dựng ở 2 luồng: **0,57 GB** (giảm 41%; trên máy chủ nhiều lõi bản cũ còn tốn hơn).

Lỗi nội dung thấy trong log job 6:

| Lỗi | Sửa |
| --- | --- |
| Lời «Tóm lại: dùng mực đông lạnh, đun sôi nước, cho hành tây, vớt mực ra đĩa» bị AI viết thành «Nấu kiểu này đơn giản lắm, ai làm cũng ngon» → thẻ TÓM TẮT chiếu với lời khen chung chung | Lệnh cho AI có luật riêng cho đoạn «Nguyên liệu gồm:» / «Tóm lại:» (đọc đủ ý, đúng thứ tự); mất quá nửa ý thì bắt viết lại; vẫn mất thì đọc đúng lời máy soạn («Tóm lại là …», «Chuẩn bị …») |
| Bỏ số bịa «3-4 muỗng» để lại câu treo «rưới thêm dầu mè, độ chừng cho dậy mùi» | Bỏ luôn chữ ước lượng đứng trước (khoảng, chừng, độ chừng, tầm, cỡ…) |
| «1/2 muỗng hạt nêm, 1/2 muỗng hạt nêm» (Whisper nghe lặp, AI chép theo) | Bỏ mục lặp liền nhau trong câu liệt kê |

Dọn Kaggle theo yêu cầu: xoá dự án Qwen (rmvideo-bench-qwen, rmvideo-bench-probe, rmvideo-lab-llm) và 4 notebook thử
nghiệm cũ (rmvideo-lab, rmvideo-lab-an, rmvideo-lab-mount, rm-video-poc); còn rmvideo-worker, rmvideo-analyze,
rmvideo-phowhisper. Bỏ hướng Qwen offline (đo thử: Qwen3.6 lệch ý / bịa nguyên liệu, Qwen3-30B lệch đoạn hình).

### Soát video job 7 (chạy bản 48)

Hình đúng thứ tự từ đầu tới cuối (so từng khung với video gốc). Chỗ «phút 1:51 như bị sai thứ tự» là do LỜI:

| Lỗi | Sửa |
| --- | --- |
| 1:47-1:57 hình là mực đã bung trong nồi (gốc: «sau khi mình luộc khoảng tầm 4 phút, lúc này cái mực bung ra»), AI đọc «giờ mình thả mực vô nồi nước đang sôi, đun chừng 4 phút…» — bước thả mực đã làm ở 0:26 → nghe như video quay ngược | Lệnh cho AI thêm luật «không kể lại bước đã làm». Máy tự bắt: đoạn có «cho nguyên liệu X vào» (thả / bỏ / đổ / nêm / rắc / rưới / thêm…) mà lời gốc của chính đoạn không có thao tác cho vào, và X đã được cho vào ở đoạn trước → bắt viết lại; vẫn còn thì bỏ vế câu đó (không có con số). Chạy lại trên cả kịch bản job 7: chỉ đúng đoạn 1:51 bị bắt |
| Lời tóm tắt «Dùng mực đông lạnh, trụng hành tây rồi vớt mực» bỏ hẳn bước «đun sôi nước» (còn 58% chữ nên lọt kiểm bản 49) | Kiểm thêm TỪNG Ý: ý nào không còn chữ riêng nào (vd «đun / sôi / nước») là mất ý → viết lại / đọc lời máy soạn. Lời máy soạn cũng đổi từ miền Bắc («ra dĩa») |
| Lời điểm danh trễ thẻ chữ ~1 giây (thẻ «1/2 muỗng đường» hiện cùng phụ đề «nửa muỗng bột ngọt»): câu hook lấn 0,46s sang khúc điểm danh + AI mở bằng «Rồi mình chuẩn bị…» | Câu ngay trước khúc điểm danh / tóm tắt không được lấn sang khúc đó (mượn khoảng lặng phía trước, hoặc rút gọn); bỏ chữ dẫn «Rồi mình / Giờ mình…» trước «chuẩn bị»; lệnh cho AI: vào thẳng món đầu. Kaggle nhận kèm lời gốc của khúc điểm danh để xếp giọng giống Botkeep |
| (thấy khi viết test) Thẻ điểm danh ghi «1/2 muỗng», AI đọc «nửa muỗng» → bị coi là đổi số; bỏ số thì «1/2 muỗng đường» thành «1/ đường» | «1/2», «1/4», «3/4» so như 0,5 / 0,25 / 0,75; bỏ số coi «1/2» là một số |

Còn thấy, chưa sửa bằng máy: 2:28 «Dĩa mực nóng hổi» khi hình là mực trong vợt; 3:01 AI viết «thơm lừng rảnh rỗi nè» (chữ
lạc nghĩa, sửa tay lúc duyệt); 3 quãng lặng 4-5 giây (1:35, 2:10, 2:24); câu cuối dứt sát màn kết (~0,1s). Số «3 phút»
(1:33) và «4 phút» (1:25, 1:54) đều đúng lời gốc (người làm video nói cả hai).

### Soát lại trước khi gộp (PR #8: Codex + một lượt soát độc lập)

| Lỗi | Sửa |
| --- | --- |
| Lời gốc có cho BẤT KỲ thứ gì vào là bỏ qua kiểm «kể lại bước» (gốc «cho hành tây vô» thì AI viết lại «thả mực vô» vẫn lọt) | Chỉ bỏ qua khi gốc nêu đúng nguyên liệu đó, hoặc có thao tác cho vào mà không nói cho gì («bỏ trực tiếp vô luôn») |
| Món nhiều công đoạn bị bắt nhầm là kể lại: «ướp mực» rồi «thả mực vô chảo chiên», «luộc trong nồi» rồi «trút mực ra dĩa» → vế câu đúng hình bị xoá | Chỉ coi là kể lại khi cho CÙNG nguyên liệu vô ĐÚNG chỗ cũ (cùng nồi / chảo / tô…); «ướp» và «trút / đổ … ra» không phải cho vào |
| Bỏ số bịa cắt luôn chữ của từ ghép: «chiên ở nhiệt độ 170 độ» → «chiên ở nhiệt», «kích cỡ 2 cm» → «kích» | «độ» / «cỡ» đứng sau nhiệt, mức, tốc, kích… được giữ lại; thêm chữ ước lượng «khoảng tầm» |

Chạy lại trên 160 đoạn lời thật của các job trước: không bắt nhầm đoạn nào; job 7 vẫn bắt đúng đoạn 1:51. Codex còn nêu: khử
nhiễu hqdn3d chạy sau khi ghép khúc thì «trộn» qua điểm cắt. Đo thật trên video mực: khung đầu sau điểm cắt lệch tối đa
2/255, PSNR 53-56 dB (mắt không phân biệt), nên giữ (tách lại từng khúc là quay về lỗi hết RAM của job 6).

## Bản 48 — soát video job 5 (17/11/2026, chạy bản 47)

Bản 47 đã có hiệu lực: lời tóm tắt đọc khớp thẻ TÓM TẮT, «3 đến 4 giọt dầu» đúng đơn vị, chỉ một thẻ «»» 4 PHÚT SAU»,
giọng và phụ đề dứt trước màn kết, câu chốt đủ.

| Lỗi | Sửa |
| --- | --- |
| Lời đọc thưa: 322 chữ (job 4 cùng video: 477), giọng phủ 54% video (job 4: 80%), 7 quãng lặng 5-10 giây. Từng đoạn chỉ hơi ngắn nên lọt luật «đoạn quá ngắn» (phải ≥ 1/4 số đoạn); câu mới «từ đệm dùng TIẾT CHẾ» ở bản 47 có thể khiến AI viết gọn cả câu | Thêm luật cả bài: tổng chữ < 70% mức tối thiểu thì bắt viết lại (kể tên các đoạn thiếu nhiều nhất); câu về từ đệm viết lại rõ «chỉ bớt từ đệm, mỗi đoạn vẫn viết ĐỦ số từ» |
| Thẻ điểm danh «4 giọt dầu mè», gốc «3-4 giọt» (bản 47 thêm đơn vị giọt nhưng khoảng số chỉ lấy số sau) | Khoảng «3-4 giọt» / «3 đến 4 giọt» / «ba tới bốn giọt» giữ nguyên khoảng; không thành MỘT con số nên thẻ chỉ ghi tên nguyên liệu, không bao giờ ghi số sai; kiểm lời đọc so cả khoảng |
| Cuối video hai lời mời liền nhau: «…cả nhà tranh thủ làm thử nha. Dễ làm nha. Đong đủ là ngon, cả nhà nấu thử nha.» | Câu chốt của kênh có mời nấu thử thì bỏ lời mời AI tự viết ở hai đoạn cuối |
| Đỉnh âm +0,1 dBTP (bộ chặn -1,4 dBFS, nén AAC đẩy đỉnh lên 0,5-1 dB) | Bộ chặn -1,9 dBFS |

Thêm (theo ý tưởng của bạn: mô hình học theo ví dụ tốt hơn theo luật):

| Phần | Làm gì |
| --- | --- |
| Sổ giọng Bếp Đong Đủ | `brand/bep_dong_du/voice_examples.json`: 13 cặp «lời gốc → lời kênh» (câu mở đầu, thao tác có định lượng, lúc chờ, mẹo, bày món, cảm thán, tóm tắt, chào kết) ở nhiều món; mỗi lần viết lời đưa 6 cặp (luôn có câu mở đầu + thao tác có định lượng, còn lại xoay vòng theo video); chép gần nguyên câu mẫu thì bắt viết lại |
| Kho lời đã duyệt | Duyệt kịch bản thì lưu các đoạn đã chốt (`voice_bank.json`); đoạn sửa tay được đưa vào mẫu ở video sau (tối đa 2, ưu tiên cùng nguyên liệu) |
| Đổi từ miền Bắc | Sau khi AI viết (lời, tiêu đề, caption, rút gọn), trước bước kiểm: thìa → muỗng, bát → chén, đĩa → dĩa, rán → chiên, lợn → heo, vừng → mè, ngô → bắp, mì chính → bột ngọt, trần qua → trụng qua, quả chanh / 2 quả → trái…; theo ngữ cảnh («trần nhà», «kết quả», «lá dứa», «Ninh Bình», «bát ngát» giữ nguyên) |
| Chỉ số lời đọc | Mỗi job thêm dòng «Lời đọc: N chữ, giọng phủ X% video, K quãng lặng trên 4 giây, a/b câu kết «nha»» |

Còn lại (chưa sửa): thẻ điểm danh đi trước lời đọc ~1 giây (câu hook dài sát khe 2,6 giây); đoạn giải thích mực đông /
mực tươi lần này lại bị coi là tán gẫu, tua nhanh (thẻ mẹo vẫn có ý chính) — tuỳ kết quả AI đọc công thức từng lần.

## Bản 47 — soát video job 4 (17/11/2026, Kaggle, dựng mạnh + màn kết mặc định)

Soát bằng nhận dạng giọng bản ra, khung 2 giây / lần kèm lời đang đọc, khung nửa giây ở đoạn điểm danh và đoạn kết, so
khung với video gốc, đo âm thanh từng 0,25 giây ở cuối.

| Lỗi | Sửa |
| --- | --- |
| Thẻ TÓM TẮT CÁCH LÀM chiếu 2 giây mà không có lời tóm tắt (lại). AI ghi bước bày món hết 188,9s, nằm GIỮA câu Kaggle gộp «Rất là ngon luôn nè Vậy là đã xong…» (188,2-192,0s) → khúc tóm tắt chen giữa câu, câu đó phủ lên khúc tóm tắt, AI viết một câu «Mực tươi ngon, vậy là xong…» đọc đè | Khúc tóm tắt chèn vào khoảng lặng TRƯỚC câu (lùi qua các câu nối liền); luật mới R8: không khúc phụ nào được cắt đôi một câu (phạm thì bỏ đúng phép đó) |
| Hai thẻ «»» 4 PHÚT SAU» cho cùng một lần luộc («luộc khoảng 4 phút» … «sau khi luộc khoảng tầm 4 phút») | Mỗi mốc thời gian chỉ ghi một lần, lần sau chỉ «»»» |
| Gốc «dầu mè khoảng 3-4 giọt», lời đọc «3-4 muỗng dầu mè»: bộ kiểm chỉ so con số («4» có trong «luộc 4 phút») và không biết «giọt» | Thêm đơn vị giọt / nhúm; với đơn vị đo (muỗng, giọt, g, ml, phút…) đổi đơn vị cũng tính là đổi định lượng; còn sót thì chỉ bỏ đúng cụm «3-4 muỗng», giữ «luộc 4 phút» |
| Câu chốt «… cả nhà nấu thử nha» đọc đè lên màn kết 1 giây, phụ đề hiện xuyên qua màn kết, âm hiệu chen vào chữ «nha» cuối: giọng được xếp tới hết CẢ màn kết | Lời đọc (AI viết, ước lượng, xếp giọng, rút gọn) và phụ đề dứt trước màn kết |
| 8/26 câu kết bằng «nha» (11 lần trong 3 phút): nghe đều đều như máy (câu mẫu trong lệnh cho AI đều kết bằng «nha») | Lệnh cho AI: từ đệm cuối câu dùng tiết chế, đổi qua lại; hai câu liền nhau cùng kết bằng «nha» / «nè» thì bỏ ở câu sau |
| Bảng thời gian ghi «Khác 68s» | Tách tên: AI hiểu món, AI chọn cảnh mở đầu, lập kế hoạch dựng |

Đã ổn: chữ hook vừa khung và tắt đúng lúc điểm danh; 5 thẻ nguyên liệu khớp lời đọc (lệch ≤ 0,5s); thẻ mẹo đúng lúc;
đoạn nêm gia vị không còn bị tua; đoạn giải thích mực đông / mực tươi giờ có lời; âm lượng -14 LUFS; âm hiệu nghe rõ;
câu chốt kênh đọc đủ.

## Bản 46 — lời đọc lệch khúc điểm danh / tóm tắt (17/11/2026, job 3: dựng mạnh đã chạy)

Soát bằng nhận dạng giọng + dò thẻ trên từng khung: thẻ nguyên liệu hiện 3,2-8,5s nhưng lời «Các nguyên liệu gồm…» đọc
5,9-14,7s; thẻ TÓM TẮT hiện 161-164s mà không có lời tóm tắt.

Soát kỹ lượt 2 trên chính video job 3 (khung 2 giây / lần kèm lời đang đọc, khung dày ở đoạn điểm danh và nêm gia vị,
so với video gốc, đo âm thanh): thêm 4 lỗi —

| Lỗi | Sửa |
| --- | --- |
| Đoạn đầu bếp múc đường / hạt nêm (33-35s gốc) bị tua nhanh: người gốc nói «nêm nửa muỗng…» xong mới múc, quãng lặng 4,6s chuyển động thấp (muỗng ở mép khung) | Sau câu dặn thao tác có nguyên liệu / định lượng (không phải câu báo thời gian chờ như «nướng 30 phút») giữ tốc độ thường 4 giây rồi mới được tua |
| Câu chốt kênh bị AI rút gọn còn «cả nhà nấu thử nha» (mất «Đong đủ là ngon») | Câu chốt không đưa cho AI rút gọn, chỉ rút phần trước nó |
| Âm hiệu màn kết ~-40 dB, gần như không nghe (file tạo bằng nguồn sine của FFmpeg chỉ 1/8 biên độ: -35 LUFS, đỉnh -29 dBFS) | Tạo lại file (-17 LUFS); lúc dựng tự chuẩn hoá đỉnh mọi âm hiệu (kể cả file tải lên) về -4 dBFS |
| Chữ hook đè thẻ nguyên liệu đầu tiên 0,5 giây | Chữ hook tắt đúng lúc điểm danh bắt đầu |

Đã ổn: âm lượng -14 LUFS, giọng cao hơn tiếng nền ~10 dB, không lọt tiếng gốc; thẻ nguyên liệu đúng cảnh; thẻ mẹo; nhãn
tua; màn kết nối thêm.

| Lỗi | Sửa |
| --- | --- |
| Câu thứ hai bắt đầu 2,68s, khúc điểm danh chèn ở 2,7s (ranh giới chuyển cảnh) → câu bị tính bắt đầu TRƯỚC khúc điểm danh, gộp chung, AI đọc câu đó đè lên thẻ rồi mới đọc nguyên liệu | Dời ranh giới khúc về đúng cuối câu mở đầu (2,58s) để chèn |
| Lời «gốc» của tóm tắt gộp vào câu chào kết không dấu chấm → AI viết một câu chào kết, bỏ ý tóm tắt | Lời của khúc điểm danh / tóm tắt (đánh dấu «Nguyên liệu gồm:» / «Tóm lại:») không bao giờ gộp với câu khác; cảm thán dời chỗ và tóm tắt có lời riêng |
| Tóm tắt chen giữa «chúc thành công» và «cho mấy điểm» | Tóm tắt đặt sau bước bày món, trước lời chào kết |

## Bản 45 — dựng mạnh vẫn bị bỏ trên job thật (17/11/2026, lần 3)

Dựng lại đúng dữ liệu phiên Kaggle (tách giọng Kim_Vocal_2 → Whisper large-v3 cùng tham số `asr_local` trên giọng đã
tách → 58 đoạn như log; điểm chuyển cảnh `scenes._analyze_sync` mức full) + 5 lần AI đọc công thức thật: cả 5 lần
«lớp B vi phạm luật (R1 mất câu ở giây 8.6)». Lỗi nằm ở BỘ KIỂM, không ở AI:

| Lỗi | Sửa |
| --- | --- |
| Lời Kaggle gộp câu dài (8,56-14,28s) vắt qua điểm chuyển cảnh 8,67s → câu nằm ở hai khúc liền nhau; luật R1 đòi câu nằm trọn MỘT khúc → báo «mất câu», bỏ cả lớp B | R1 tính trên dãy khúc liền nhau cùng tốc độ thường |
| Một phép phạm luật là bỏ cả lớp B | Bỏ đúng phép bị nghi theo luật hỏng rồi dựng lại; bỏ hết vẫn phạm mới lùi về lớp A. Ghi chú nêu phép đã bỏ |
| Câu mở đầu hết 2,58s, chuyển cảnh 2,7s: không tách được khúc → điểm danh nguyên liệu chèn lên đầu video | Sát cuối khúc thì chèn sau khúc |
| «sôi vừa vừa» nghe thành «sâu dừa dừa»: bộ kiểm tưởng thiếu nguyên liệu «dừa», bắt AI viết lại 2 lần | Thêm vào bảng sửa nghe nhầm |

Sau sửa: 10/10 kết quả AI (5 trên lời như Kaggle, 5 trên lời large-v3 thường) đạt dựng mạnh, mở bằng cảnh món rồi điểm
danh 4-5 nguyên liệu, tóm tắt 4-5 bước. Dữ liệu: `tests/data/muc_hap_gung_kaggle.json`.

## Bản 44 — soát lần 2 video «mực hấp gừng» (17/11/2026, Kaggle bóc lời + dựng)

Bản 43 chạy đúng trên máy thật (chữ hook vừa khung, đúng dấu, logo, màu kênh, thẻ mẹo, màn kết; lời khớp hình — đo bằng
nhận dạng giọng + so khung hình với video gốc). Lỗi còn lại, dựng lại trên dữ liệu thật (`tests/data/muc_hap_gung.json`:
lời gốc Whisper large-v3, kết quả AI đọc công thức, chuyển động):

| Lỗi | Sửa |
| --- | --- |
| Dựng mạnh lùi về dựng nhẹ: khúc tóm tắt lấy giữa bước «bắc nước sôi» đúng quãng lớp A đã tua (luật R5) → mất điểm danh nguyên liệu + tóm tắt | Khúc tóm tắt / điểm danh chỉ lấy cảnh còn trong video chính, tốc độ thường (`_kept_at`); video thật: đạt R1-R7, điểm danh 5 nguyên liệu, tóm tắt 5 bước |
| Bỏ «chào hỏi» từ giây 0 làm mất cảnh đầu bếp nhấc mực thành phẩm, video mở bằng thẻ «1/2 muỗng bột ngọt» | Câu đầu (không phải câu chào) giữ làm câu hook, điểm danh nguyên liệu chèn ngay sau |
| Gốc «nửa muỗng bột ngọt» (Whisper nghe «nổ muỗng») → lời đọc «1 muỗng» x3; bộ kiểm bắt được mà vẫn để lọt | «nổ + đơn vị» = «nửa»; thêm sửa «bột mọt», «mật hấp gừng», «sóc nhiệt», «cằn tàu»; còn số AI tự điền sau 2 lần viết lại thì bỏ con số khỏi câu |
| Lời cụt kiểu tít báo / mệnh lệnh («Bắt nồi nước sôi sùng sục rồi thả vô luôn.»), AI viết ~nửa số chữ → lặng 5-7 giây, nghe «chất AI» | Lời nhắc: giọng nói chuyện có «mình / mọi người», từ nối; luật «động từ đi trước» cho phép 1-3 chữ dẫn («Giờ mình…»); đoạn viết dưới 60% số chữ tối thiểu thì bắt viết lại |

Giọng đọc: giọng mặc định VieNeu «Mỹ Duyên» là giọng nữ miền Nam **phong cách đọc truyện**; mẫu so sánh các giọng
khác trong buổi soát (đổi ở ô giọng VieNeu trong Cài đặt).

## Bản 43 — sửa lỗi chạy thật «mực hấp gừng» (16/11/2026) + bộ nhận diện «Bếp Đong Đủ» làm mặc định

Soát bản ra bằng nhận dạng giọng + so khung hình với video gốc: lời đọc đúng mốc của lời gốc (phần tua nhanh đã dời
mốc đúng), lệch nằm ở NỘI DUNG và chỗ trống. Kiểm tra: ruff, mypy sạch; pytest toàn bộ xanh (thêm `tests/test_ban43.py`:
dựng thật bằng FFmpeg đo điểm ảnh mép khung, Gemini quá tải giả lập, hạn tự thoát của phiên Kaggle chạy thật bằng
Python); snapshot cũ chỉ thêm khoá `GEMINI_FALLBACK_MODELS`, thêm 2 kịch bản dùng bộ nhận diện mặc định.

| Lỗi thấy trong log / video | Sửa |
| --- | --- |
| Chữ mở đầu «MỰC HẤP GÙNG GIÒN NGỌT» chạm hai mép (xuống dòng theo 22 ký tự, chữ in hoa rộng 752px > 720px) | `rmvideo/media/textfit.py`: đo theo bề rộng thật của font, chọn số dòng + cỡ chữ; áp cho hook, thẻ chữ, màn kết, ảnh bìa |
| Hook sai dấu «GÙNG» (AI viết IN HOA hay rơi dấu móc) | AI viết chữ thường, máy in hoa; chữ không có trong tiêu đề / lời mà có chữ cùng khung (cùng dấu thanh) thì sửa theo |
| Gemini 503 «high demand» suốt 5 phút → «Gemini không nhận ảnh, viết lại không kèm ảnh»: AI viết lời KHÔNG nhìn hình («thả mực vô» lúc mực đã trong nồi), không đọc được công thức | Quá tải / hết lượt không còn bị coi là lỗi ảnh; thử lần lượt model dự phòng (`GEMINI_FALLBACK_MODELS`, mặc định gemini-3.1-flash-lite, gemini-2.5-flash-lite), áp cho mọi lượt gọi Gemini |
| Video im 14-16 giây hai chỗ dù đầu bếp đang nói (Whisper kéo một chữ phủ cả quãng, quãng trống < 8s nên không nghe lại) | Chữ dài quá 1,2 giây chỉ tính 1,2 giây khi dò quãng trống; nghe lại quãng từ 5 giây, tối đa 6 quãng |
| Bóc lời chờ máy Kaggle 30 phút rồi mới làm trên Botkeep (12 giây) | Chờ máy tối đa 8 phút cho bước bóc lời (dựng: 35 phút) |
| «Không huỷ được phiên Kaggle: Token Kaggle sai hoặc hết hạn (403)» — token đúng, lệnh huỷ gửi tên notebook trong khi Kaggle chỉ huỷ theo mã phiên (không lệnh nào trả mã đó) | Bỏ lệnh huỷ giả; mỗi việc gửi Kaggle mang hạn bắt đầu, phiên được cấp máy sau khi bot đã thôi chờ thì thoát ngay (không tốn giờ GPU, không giữ chỗ) |
| «Lập kế hoạch dựng» 155 giây trên Botkeep | Đo chuyển động bỏ giải mã khung không làm mốc: nhanh ~2 lần, tín hiệu tương quan 0,99 |
| Màn kết đè 2,2 giây cuối (che món, âm hiệu chen câu cuối) | Màn kết nối thêm sau video (giữ khung cuối); âm hiệu vang sau câu đọc cuối |

**Bộ nhận diện mặc định**: tên kênh, câu dưới tên, câu chốt, màu, tông tươi sáng, tên loạt, ảnh bìa theo kênh, logo +
âm hiệu `brand/bep_dong_du/` (khi chưa tải file riêng), dựng mạnh, công thức + mẹo, bản ngắn. Nhập `0` để tắt chữ / màu.

**Cần làm khi cập nhật lên Botkeep**: không. Lần khởi động đầu, các ô đang đúng mặc định cũ tự chuyển sang bộ nhận
diện (log «Đã chuyển N cài đặt sang bộ nhận diện mặc định»); ô bạn đã chọn khác giữ nguyên.

## Bản 42 — phong cách remake, công thức đã đối chiếu, nhận diện kênh (chi tiết: docs/KE_HOACH_REMAKE_STYLE.md)

Mọi khoá mới mặc định = hành vi cũ, trừ: giọng văn mặc định đổi sang **miền Nam** (`SPEECH_STYLE=mien_nam`), tự đăng
**bỏ video quảng cáo của nguồn** (`AUTO_SKIP_ADS=1`) và **lọc nguồn dưới 540p** (`AUTO_MIN_HEIGHT=540`). Kiểm tra: ruff,
mypy sạch; pytest toàn bộ xanh (thêm test đối chiếu định lượng, kế hoạch dựng với dữ liệu ngẫu nhiên, luật R1-R7,
dựng thật bằng FFmpeg, dấu vân hình); snapshot cũ chỉ đổi ở khối giọng văn + khoá cài đặt gửi Kaggle.

**Cần làm khi cập nhật lên Botkeep**: không bắt buộc. Muốn dùng: nhóm ✨ (REMAKE_STYLE, POST_RECIPE, TIPS) và 🎨 (màu,
tông, tagline, câu chốt, âm hiệu, mẫu ảnh bìa) trên web. Đã đặt `SPEECH_STYLE=mien_tay` trên web trước đây thì đổi tay.

| Giai đoạn | Nội dung |
| --- | --- |
| S0 | Giọng văn miền Nam mặc định; khoá cài đặt mới (nhóm ✨, 🎨); Job lưu `edit`, `recipe` (bản duyệt dùng lại) |
| S1 | `rmvideo/domain/recipe.py` + `flow/dish.py`: đọc số tiếng Việt, quy đơn vị chuẩn VN, kiểm từng định lượng với lời gốc / mô tả, cộng dồn, công thức + mẹo trong bài đăng, bảng đối chiếu ở màn duyệt, lọc video quảng cáo |
| S2 | Bộ nhận diện kênh: bộ màu, hạt phim, màu kênh (phụ đề, khung hook, thẻ, ảnh bìa), màn kết + tagline, âm hiệu (web + Kaggle), câu chốt, mẫu ảnh bìa + số tập |
| S3 | `rmvideo/media/edl.py` (kế hoạch dựng, dùng chung Kaggle) + `flow/style.py` lớp A: cỡ khung luân phiên, bỏ khoảng chết, tua nhanh + thẻ, đẩy cận; khúc lặp / đảo dựng bằng clip phụ |
| S4 | `flow/style_b.py` lớp B: điểm danh nguyên liệu, tóm tắt, dời cảm thán, đổi chỗ sơ chế độc lập, bỏ lời tán gẫu; luật R1-R7, lùi về lớp A |
| S5-S6 | Dấu vân hình chống trùng (`flow/dedupe.py`), thẻ «MẸO» trên video, tài liệu, chạy thử trên video thật của nguồn |
| Tăng tốc Kaggle | Bản ngắn dựng chung một phiên Kaggle với bản đầy đủ (`Remake.prepare_short` + `produce_batch`), bản đầy đủ 720p / bản ngắn 1080p, tách giọng một lần mỗi video trong phiên, mã hoá GPU h264_nvenc khi có (`renderer.nvenc`) |
| Bản ngắn | `flow/short.py` + `Remake.render_short`: thêm «Bản ngắn» ≤ 90 giây (`SHORT_VERSION`) sau bản đầy đủ, giữ mọi bước chính đúng thứ tự + điểm danh nguyên liệu; tự đăng chọn bản (`AUTO_POST_VERSION`) |

Hoãn có chủ đích: đọc số tiếng Trung / Anh + đổi cup / oz / °F, đọc chéo chữ định lượng trên hình (S7 — khi dùng nguồn
nước ngoài); chế độ riêng cho từng kênh nguồn (hiện chỉ một nguồn nấu ăn).

## Bản 41 — tái cấu trúc kiến trúc (chi tiết: docs/KE_HOACH_REFACTOR.md)

Không đổi chức năng người dùng thấy; giữ nguyên prompt AI từng byte và quyết định dựng (chụp bằng 25 kịch bản
snapshot trước khi sửa). Kiểm tra: `ruff check .` sạch, `mypy` sạch cho gói `rmvideo/`, `pytest` 503 test xanh + 5 bỏ
qua (cần key / model offline); CI chạy Python 3.11, 3.12, 3.13.

**Cần làm khi cập nhật lên Botkeep**: không có bước bắt buộc. `jobs.db` tự chuyển sang chế độ WAL (sinh thêm
`jobs.db-wal`, `jobs.db-shm` cạnh nó — đừng xoá khi bot đang chạy). Đổi `YTDLP_PROXY` / `PUBLIC_URL` / tài khoản
Kaggle / Fanpage / `ALLOWED_USERS` trên web giờ hỏi lại mật khẩu.

| Vùng | Trước | Sau |
| --- | --- | --- |
| Bộ điều phối | `pipeline.py` 1.230 dòng, `_process` một hàm 519 dòng / 15 hàm lồng | `rmvideo/app/flow/` 10 module; lớp `Remake` với các bước có tên, trạng thái có kiểu |
| Dựng Botkeep ↔ Kaggle | hai bản giữ giống nhau bằng tay (`pipeline` và `kaggle_job.produce`) | một `rmvideo/app/assemble.py` cho cả hai |
| Media | `core_video.py` 1.802 dòng (tải, giọng, xếp giọng, bộ lọc, render) | `rmvideo/media/` 7 module |
| Web / Telegram | `build_app` 592 dòng, `tg_bot.setup` 316 dòng | `rmvideo/interfaces/web/` (auth, http, 5 nhóm route), `telegram/` (access, keyboards, handlers) |
| Cài đặt | 3 nguồn sự thật (EDITABLE, META + chuỗi if 70 dòng, `_SETTING_OPTIONS`); đổi giữa job | một schema (`rmvideo/app/settings.py`); cài đặt dựng chờ job xong; khoá nhạy cảm hỏi lại mật khẩu (A5) |
| Gọi AI | 6 vòng Gemini→OpenRouter tự viết; module khác gọi `_call_gemini` riêng tư | `rmvideo/services/llm.py`; `prompt_engine.call_gemini` công khai |
| Tạo Job | 11 lời gọi `Job(...)` ở 6 tệp | `rmvideo/app/job_factory.py` |
| Tiến trình con | ~40 chỗ, không timeout, huỷ giết cả ffprobe của web, không giết cháu, yt-dlp không dừng | `rmvideo/media/proc.py`: theo job, giết cả nhóm, stderr có trần; yt-dlp dừng khi huỷ (C8, C9) |
| Theo dõi tiến độ | 3 vòng hỏi lại 1-2 giây; SSE dựng lại danh sách mỗi giây/khách | bus sự kiện; SSE gửi khi đổi, dựng một lần cho mọi khách |
| SQLite | 2 kết nối, nhật ký mặc định | WAL + `busy_timeout` (C10) |
| Bundle Kaggle | danh sách tệp viết tay | tự tính từ import thật; test chạy được trên Python 3.10 |

Lỗi sửa được khi rà: ghi chú "⚠️ AI viết kịch bản lỗi" bị xoá khi video có dải chữ gốc (đường đọc một mạch); nút
Telegram trên tin nhắn đã cũ làm handler lỗi im lặng (giờ báo gửi lại); `cookies.txt` tạo ra 0644 (giờ 0600).
Hiệu năng: chấm điểm khung ảnh bìa và đọc ảnh đoạn hay ra khỏi vòng lặp sự kiện; đo độ dài giọng không mốc từ bớt một
ffprobe mỗi đoạn (95ms → 56ms, kết quả giống hệt); đo song song tối đa 4 tiến trình (máy 2GB RAM).

## Giai đoạn 0 — vá khẩn

| Lỗi | Sửa |
| --- | --- |
| #1 Bot Telegram ai cũng dùng được | `ALLOWED_USERS` + middleware aiogram; người lạ được báo chat id |
| #2 Mật khẩu web qua `?auth=`, so sánh `!=`, localStorage, không chặn dò, thiếu mật khẩu là mở API | Cookie phiên ký HMAC (HttpOnly, SameSite=Strict), kiểm Origin chống CSRF, `hmac.compare_digest`, khoá 5 lần sai/phút (và trần toàn cục), thiếu `WEB_PASSWORD` thì khoá `/api` |
| #3 Màn duyệt hiện sai lời gốc của đoạn đã gộp | `generate_timed` trả `orig` từng đoạn |
| #4 Duyệt lúc hàng đợi đầy mất kịch bản | `put()` trước, đổi trạng thái sau; job đã duyệt được vượt giới hạn; Telegram báo lỗi thay vì văng |
| #5 SSRF qua yt-dlp | `url_guard.py`: danh sách nền tảng, chặn IP nội bộ sau khi phân giải DNS, tắt extractor generic; áp ở cả 4 lối vào và trong mọi hàm gọi yt-dlp |
| N1 Bản duyệt không cắt đoạn quảng cáo cuối | Lưu `cut_at` lúc viết kịch bản, áp lại khi render bản duyệt |
| N2 Gemini 429 không thử lại; một lô lỗi là mất cả kịch bản khớp hình | Thử lại theo `retryDelay` (tối đa 60s, 3 lần), tối đa 2 lô song song, lô lỗi gọi lại riêng |
| N3 Tải model/mã ngoài không kiểm | SHA-256 cho Kim_Vocal_2; server bgutil build đúng tag phiên bản plugin, `npm ci` |
| N5 `/health` lộ thông tin; web đổi được base URL | `/health` chỉ trả `ok` + số job chờ; `OPENROUTER_BASE_URL`, `POT_SERVER` chỉ đặt qua biến môi trường |
| #10 Thư viện không ghim | `requirements.txt` ghim theo khoảng đã kiểm; khai báo aiohttp, bỏ aiofiles không dùng |
| — static-ffmpeg tải lỗi làm bot chết lúc khởi động | Ưu tiên ffmpeg có sẵn; tải lỗi chỉ cảnh báo |

## Giai đoạn 1 — độ bền và dọn mã

- Hàng đợi sống qua restart (#9): job chờ chạy tiếp, job đang chạy dở chạy lại một lần.
- Job chờ duyệt không bị đẩy khỏi bộ nhớ, duyệt qua Telegram được sau restart, hết hạn 24 giờ (N4).
- File tải lên dùng tại chỗ; không chép file lớn trong vòng lặp sự kiện (N6).
- Worker không chết khi gửi Telegram lỗi; video xong mà gửi lỗi thì báo link.
- Bảng `steps`, `events`, `sources` trong jobs.db; `metrics.py`; lệnh `status` có tỉ lệ rơi dự phòng.
- `healthcheck.py`: kiểm tra định kỳ + lệnh `health`; báo `ADMIN_CHAT_ID` khi trạng thái đổi.
- `ytdlp_update.py`: lệnh `update_ytdlp` có thử nghiệm và tự quay về bản cũ.
- `align.py`: căn chữ phụ đề bằng difflib (#6); gộp 3 chỗ đọc STT CapCut; mặc định không gọi STT lần hai.
- edge-tts thử lại 3 lần; ASR dự phòng CapCut không còn phụ thuộc `TTS_PROVIDER`.
- Số luồng FFmpeg/x264 theo số lõi container (#12); xoá mã chết (#11); thoát ký tự lệnh ASS.
- pytest + ruff, CI Python 3.11/3.12 với ffmpeg hệ thống.

## Giai đoạn 2 — tốc độ

- `cache.py` có trần dung lượng và `STEP_VERSION`: đoạn giọng, dò cảnh/dải chữ, tiếng nền đã tách giọng.
- Duyệt rồi render lại: không tải lại, không gọi AI, không dò cảnh lại, chỉ đọc lại đoạn đã sửa (#8).
- Kéo dài video làm trong lần render cuối (#7). Đo: clip 1080p 20s, 1 luồng, kéo 1.2x: 79.5s → 66.7s (−16%),
  SSIM 0.988 so với cách cũ.
- Tách giọng chỉ các khúc có lời; điều kiện bật theo số giây có lời (≤ 45s) thay vì độ dài video.
- Đo độ dài đoạn giọng song song; ước lượng độ dài trước khi đọc để rút gọn sớm đoạn chắc chắn tràn.

## Giai đoạn 3 — chất lượng và ghi nguồn

- Gemini structured output (schema pydantic) cho mọi lời gọi; model không nhận schema thì lùi về JSON mode.
- Dòng "🎬 Nguồn: <kênh> · 🔊 Giọng đọc AI" trong nội dung đăng (`SOURCE_CREDIT`), `ALLOWED_SOURCES`,
  nhật ký nguồn ↔ video ra.

## Sửa sau review độc lập

Một lượt đọc lại toàn bộ thay đổi xác nhận trục thời gian khi kéo dài video là đúng, và tìm thêm các lỗi sau (đã sửa, có test):

- Header `X-Auth` không bị giới hạn thử mật khẩu, `/api/me` trả `authed` theo header → dò được mật khẩu.
- Job đã huỷ được chạy lại sau restart (cờ huỷ chưa lưu); job bị đánh lỗi lúc khởi động không được lưu.
- File tải lên dở (đầy đĩa, ngắt kết nối) không bị xoá; job huỷ trước khi chạy / thiếu chỗ giữ lại file nguồn.
- Bấm duyệt trên web đúng lúc worker vừa dừng ở bước duyệt có thể xoá mất file nguồn của bản duyệt.
- Cắt phần: một lỗi gửi Telegram làm hỏng cả job; mất dòng ghi nguồn; `REVIEW_SCRIPT=1` làm hỏng mọi phần;
  khởi động lại thì giao lại các phần đã giao.
- Cookie/mã tải có ký tự có dấu làm lỗi 500.
- Job chờ duyệt cũ hơn 50 job gần nhất bị bỏ rơi khi khởi động lại.
- Gemini hết hạn mức ngày (retryDelay > 45s) không chờ nữa mà rơi sang dự phòng ngay; không thử "bỏ ảnh" khi lỗi là hạn mức.
- Cửa sổ tách giọng chỉ tính phần thực render (sau cắt quảng cáo); thông báo nói đúng lý do không tách.
- Mép khúc tách giọng cạnh khúc bỏ qua được vuốt về 0 (tránh tiếng tách). Đo với model thật, audio 20s:
  chỉ 1/4 khúc có lời 10.0s, tách cả bài 18.8s (cả hai gồm ~5s nạp model).
- Link video do tikwm trả về cũng bị chặn nếu trỏ vào IP nội bộ.

## Đợt 2 — phần còn lại của kế hoạch

| Hạng mục | Kết quả |
| --- | --- |
| Gemini thật | Gọi thật trên google-genai 2.34 và 3.0.0: viết kịch bản kèm ảnh, JSON theo schema, lỗi 404/400 đúng định dạng; nới ràng buộc lên `< 4` |
| Bóc lời bằng Gemini | `gemini-3.5-transcribe`, mốc từng từ, có dấu câu, tự viết số ("300g"); 11s audio trong ~1.5s; `ASR_ORDER` (mặc định groq,gemini,capcut) |
| Cờ tiếng gốc từng đoạn | Lời mới / giữ tiếng gốc / đọc lời mới lót tiếng gốc; chọn trên web, Telegram ("số: gốc"), hoặc AI đề xuất (`OST_AUTO=1`); đo: tiếng gốc chỉ vang trong cửa sổ đánh dấu (> 25 dB so với ngoài) |
| Timeline + SRT | Mỗi job lưu `timeline.json` và phụ đề `.srt`, tải trên web để dựng tay |
| Web cập nhật trực tiếp | Server-Sent Events thay cho hỏi lại mỗi 4 giây |
| Cắt phần không mã hoá | Điểm cắt dời về khung khoá, chép luồng: đoạn 70s 1080p 0.4s thay vì 17.7s |
| Tách `main.py` | state, storage, review, pipeline, jobs, admin, tg_bot; main.py ~80 dòng |
| Telegram mất mạng | Không còn làm chết tiến trình (và web); thử lại, chờ tăng dần tới 5 phút |
| Test Telegram | aiogram thật với phiên mạng giả: người lạ, luồng link → chế độ → thời lượng, duyệt "số: gốc" |

### Sửa sau review độc lập đợt 2

Review xác nhận việc tách `main.py` giữ nguyên hành vi; tìm và đã sửa (có test):
- Tín hiệu dừng (SIGTERM/Ctrl-C) bị bỏ qua trong lúc chờ thử lại Telegram → giờ thoát trong ~2s.
- Giọng Piper dự phòng bị cache dưới khoá giọng CapCut → chỉ cache giọng của provider chính.
- Spleeter cắt đầu ra xuống bội số 1024 mẫu (đuôi mỗi khúc còn giọng gốc, có tiếng tách) và lỗi với khúc < 4096 mẫu
  → đệm rồi cắt lại; mỗi khúc tách kèm 0.5s ngữ cảnh hai bên.
- Giọng mới lấn vào cửa sổ giữ tiếng gốc (mượn lùi 0.5s, lấn tới 0.35s, vuốt 0.2s ra ngoài) → không còn lấn.
- Bỏ cờ giữ tiếng gốc của đoạn AI để trống lời làm mất đoạn đó → báo cần nhập lời mới; trang/script không gửi cờ
  thì giữ nguyên cờ cũ; trả lời Telegram gõ dấu rời (NFD) vẫn nhận.
- Cắt phần chép luồng hay rơi về mã hoá lại với video 29.97fps (làm tròn mốc khung khoá) → giữ đủ chính xác.
- Tiến trình Piper không bị giết khi huỷ job/quá hạn.
- SSE: dừng khi đăng xuất/đổi mật khẩu, không vượt giới hạn kết nối, client không đọc thì đóng sau 10s; trình cài
  gói offline giải nén vào thư mục tạm rồi mới đổi tên; OCR lỗi ffmpeg thì dùng heuristic thay vì cache "không có chữ";
  kiểm có sherpa-onnx không còn nạp nó vào tiến trình chính.

### Giai đoạn 4 — thử nghiệm (đo trên 1 luồng CPU, `taskset -c 0`)

| Thành phần | Đĩa | RAM đỉnh | Tốc độ (giây xử lý / giây audio) | Chất lượng | Giấy phép | Quyết định |
| --- | --- | --- | --- | --- | --- | --- |
| Tách giọng nhanh Spleeter int8 (sherpa-onnx) | 43MB + 49MB | ~590MB (khúc 10s) | 0.06 (Kim_Vocal_2: 1.82) | Gemini không nghe ra từ nào trong tiếng nền (Kim: 1/36); tiếng nền kém tự nhiên hơn Kim | Apache-2.0 / MIT | **Đưa vào (tuỳ chọn)**: tự dùng khi người gốc nói > 45s, chỉ tách khúc có lời |
| Dò chữ PP-OCRv6 tiny chạy thẳng onnxruntime | 1.8MB | ~190MB | ~0.13s/khung, video 60s ≈ 7-9s | Bắt chữ vàng không viền trên nền sáng mà heuristic bỏ sót; không báo nhầm ở 4 video không chữ | Apache-2.0 | **Đưa vào (tuỳ chọn)**: `TEXT_DETECT=ocr`; không dùng rapidocr/OpenCV (+225MB) |
| Giọng offline Piper vi_VN vais1000 | 43MB + 82MB | ~200MB | 0.09 | Gemini nghe lại đúng 36/36 từ | Apache-2.0 / MIT, nhưng tinh chỉnh từ giọng lessac (dữ liệu chỉ cho nghiên cứu); espeak-ng GPL-3.0 | **Đưa vào, mặc định tắt** (`TTS_OFFLINE=1`): tầng dự phòng cuối, cân nhắc giấy phép nếu video kiếm tiền |
| ASR offline Zipformer vi int8 | 43MB + 75MB | 280-360MB (khúc ≤ 30s) | 0.03 | Đúng hết trên giọng TTS sạch; chữ HOA, không dấu câu, số viết bằng chữ, mốc theo mảnh BPE | Apache-2.0 | **Không đưa vào**: không dấu câu làm hỏng chia đoạn, số bằng chữ làm hỏng bước kiểm con số; đã có Groq → Gemini → CapCut |
| Nháp JianYing | — | — | — | — | — | **Thay bằng** `timeline.json` + `.srt` (mở được ở mọi phần mềm dựng, pyJianYingDraft không xuất được trên Linux) |
| Worker render trên VPS | — | — | — | — | — | **Chưa làm**: cần máy thứ hai để thử; khi cần thì tách `jobs.worker` ra tiến trình riêng nhận job qua HTTP |

Gói offline cài bằng lệnh console `setup_offline` (~185MB, kiểm SHA-256 từng file, sherpa-onnx ghim < 2 vì bản 2.0
bỏ espeak-ng), gỡ bằng `remove_offline`. Không cài thì bot chạy như trước.

## Bản 40: từ log chạy thật 15/11 (cánh gà chiên nước mắm, muối ớt xanh, lẩu đầu cá hồi)

Đã chạy đúng trên máy thật: video dài gửi Facebook từng khúc (bản 38) qua cả 3 lần, có gắn ảnh bìa, hết lỗi 413.

| Thấy trong log | Nguyên nhân | Sửa |
| --- | --- | --- |
| Job 1, 2 đứng ở «Bóc lời + phân tích hình trên Kaggle: gửi việc (GPU)» 17-20 phút không báo gì, rồi nhảy thẳng sang «đang làm (17 phút)»; việc thật chỉ mất ~3 phút | phiên Kaggle xếp hàng chờ máy. QUEUED là giá trị mặc định (0) của enum `KernelWorkerStatus` nên API bỏ hẳn trường `status` (đã kiểm trong kagglesdk 0.1.38); bot đọc ra chuỗi rỗng, coi như "không đổi" | `kaggle_api.status`: thiếu trạng thái = QUEUED, web hiện «đang chờ máy». `wait` báo lại số phút mỗi 5 phút dù trạng thái không đổi |
| (đọc mã) phiên Kaggle chờ quá giờ hoặc mất mạng chỉ bị bỏ ở phía bot | không gọi huỷ: phiên vẫn nằm trong hàng chờ Kaggle, lát sau tự chạy, tốn giờ GPU và có thể chặn lượt kế của cùng notebook | `kaggle_worker._wait_session`: chờ hỏng là nhờ Kaggle huỷ phiên (dùng cho cả phiên phân tích và phiên dựng) |
| Kaggle tải video nguồn 33-85s (trước khi cài lại: 4-14s) | có thể do chưa đặt `PUBLIC_URL` sau khi cài lại: Kaggle phải tự tải từ Facebook thay vì lấy bản trên Botkeep | cảnh báo một lần trong log khi Kaggle phải tự tải vì thiếu `PUBLIC_URL` |
| `thiếu ['dứa']` ở món cánh gà, ép AI viết lại 2 lần | "cho nó thơm lên", "rất là thơm luôn", "sau khi nó thơm" bị tính là trái thơm | thêm ngữ cảnh tính từ cho "thơm" (trước: nó, là, thơm, phi, rang; sau: luôn, nha, nè, dữ, thiệt, vậy). Vẫn tính dứa ở "cá kho thơm", "bò xào thơm", "200g thơm" (test) |
| `thiếu ['sữa']; bịa ['sả']`, `bịa ['hành phi', 'ớt sừng']` | máy nghe: "sữa mầm", "sữa cây" (sả), "đất sừng" (ớt sừng), "cỏ phi" | bảng sửa lỗi nghe nhầm thêm các cụm này |
| Lời đọc sai nội dung: "3 muỗng đường cùng 2 muỗng đường cà", "5 giá nước lẩu", "màu dừa điều" | AI chép nguyên lỗi nghe nhầm "đường ớt/đường cà" (tương ớt, tương cà), "nồi lỗ/nước lỗ" (lẩu), "dừa điều" | thêm vào bảng: đường ớt/cà → tương ớt/cà, nồi/nước/nấu lỗ → lẩu, đậu cá → đầu cá, gau → rau, nấm mặn → mắm mặn, muối điêu → muối tiêu, (mờ) dừa điều → (màu) dầu điều, sắc lát/khúc/hút → xắt lát/khúc. Không đụng "sữa đặc", "sữa tươi", "đường cát", "cá hồi" (test) |
| Job 2 «Khung đẹp nhất … 6 ứng viên» không có «AI chọn» và không có lỗi nào | AI trả số ảnh ngoài danh sách thì bị bỏ âm thầm | ghi cảnh báo kèm số AI trả, vẫn lấy ảnh điểm cao nhất |

Nhắc lại: chưa đặt `ALLOWED_USERS`/`ADMIN_CHAT_ID` nên các tin «Đã hẹn đăng» chỉ nằm trong log.

## Bản 39: mẫu .env đầy đủ; file .env chịu ghi chú cuối dòng

- `.env.example` viết lại: đủ mọi biến bot đọc (57 cài đặt + 17 biến chỉ đặt qua môi trường), chia 5 mục: bắt buộc,
  tài khoản & key (kèm link lấy key), tự động đăng, tuỳ chỉnh (để nguyên = mặc định), chỉ đặt ở đây. Ghi rõ thứ tự ưu
  tiên (Cài đặt web > panel Botkeep > .env > mặc định) và việc cookies nhiều dòng phải dán ở web. Test giữ mẫu luôn
  khớp mã: thiếu biến hoặc giá trị mặc định lệch là test đỏ.
- `config._load_dotenv`: ghi chú cuối dòng (`CACHE_MAX_MB=500   # trần`) trước đây thành một phần giá trị, `int()`
  lỗi và bot không khởi động được (mẫu cũ có đúng kiểu dòng này, chỉ cần bỏ dấu # đầu dòng là dính). Giờ bỏ ghi chú
  sau khoảng trắng + `#`, nhận giá trị trong `"..."`/`'...'` (mật khẩu có `#` hay dấu cách), `KEY=   # ghi chú` = trống.
- README: chỉ cách dùng `.env` thay cho panel Botkeep.

## Bản 38: từ log chạy thật 13/11 (cháo hàu, gà đốt Ô Thum): Facebook 413 với video dài, báo bịa nguyên liệu giả, lỗi nghe nhầm

| Thấy trong log | Nguyên nhân | Sửa |
| --- | --- | --- |
| `Tự động đăng lỗi: Facebook lỗi HTTP 413` lặp 5 lần trong 2 giờ rồi dừng (video #2 dài 246s) | video thường (> 90s, không phải Reels) gửi cả file trong MỘT request multipart; file lớn bị Facebook từ chối 413 | file nặng hơn `RESUMABLE_MIN` (40MB) đi giao thức gửi từng khúc của Graph API (`upload_phase` start → transfer… → finish, Facebook tự chọn cỡ khúc, mỗi khúc lỗi mạng gửi lại 3 lần); ảnh bìa gắn sau qua `/{video}/thumbnails` như Reels. 413 vào `PAUSE_CODES`: lỗi cố định thì dừng ngay và báo rõ, không thử lại 2 giờ. Test với máy chủ Graph giả (3 khúc 120KB) |
| `bịa/đổi ['sả', 'bột ngọt']`, `['hành phi']`, `['ớt', 'tiêu']` → bắt AI viết lại 2 lần (4 lượt Gemini thừa), cuối cùng "vẫn lệch" | lời gốc máy nghe sai ("hột ngọt", "sữa cay", "muối điêu", "hành trém phi"); AI sửa đúng nhưng bộ kiểm coi là bịa vì so khớp đòi đúng chữ cái đầu | `ingredients._near` so ở dạng lỏng theo từng âm tiết (Levenshtein ≤ 1, cặp phụ âm đầu hay đổi b/h, đ/t…), cụm 2 âm tiết được chen một âm tiết ở giữa ("hành tím phi" có "hành phi"); tên một âm tiết vẫn phải ≥ 4 chữ nên "cua" ≠ "cá", "tỏi" ≠ "tôm" (test) |
| Lời mới chép nguyên lỗi nghe nhầm: "Hành lá sắc nhiễn, ngò ghía sắc nhiễn Và hành trém phi", "đốt ghiêu ghiêu", "cháo hào" | từ điển sửa lỗi chỉ có cụm người dùng khai báo + tên nguyên liệu ≥ 3 âm tiết | `vocab.fix_common`: bảng cụm nghe nhầm hay gặp của giọng miền Tây (hột ngọt → bột ngọt, hạt niêm → hạt nêm, sắc nhiễn → xắt nhuyễn, giải nhiễn → giã nhuyễn, ngò ghía → ngò gai, hành trém → hành tím, ghiêu ghiêu → riu riu, sữa cay → sả cây, đậu hành → đầu hành, cháo/con/nước hào → hàu (giữ "dầu hào"), gà đốt câu thơm/u thông → gà đốt Ô Thum, "niêm" → "nêm" trừ "niêm yết/phong"); áp cho cả đường Kaggle (`from_whisper`) và Groq/Gemini trước khi AI viết, nên lời gốc đưa cho AI đã đúng chính tả |

Không đổi: Gemini 503 lúc chọn ảnh bìa đã tự lấy ảnh điểm cao nhất (đúng thiết kế). Nhắc: bạn chưa đặt
`ALLOWED_USERS`/`ADMIN_CHAT_ID` nên cảnh báo "đã dừng" chỉ nằm trong log, không tới Telegram.

## Bản 37: viết lại giao diện web theo chuẩn semantic / SEO / tiếp cận (skill ui-craft)

Hai trang `static/index.html`, `static/login.html` viết lại toàn bộ phần khung, giữ nguyên mọi id, API và luồng JS
(bộ test web 95 ca + toàn bộ 429 ca vẫn xanh):
- **SEO kỹ thuật**: `<title>` theo mẫu «Trang · Video Bot», `meta description`, `theme-color` sáng/tối, favicon SVG
  (hết lỗi 404 /favicon.ico mỗi lần mở), `lang="vi"`, một `<h1>` + `<h2>` cho từng mục, landmark `header/main/section/
  footer`. Bảng điều khiển là trang riêng nên đặt `meta robots noindex,nofollow` và header `X-Robots-Tag` cho mọi
  phản hồi: máy tìm kiếm không bao giờ lập chỉ mục trang đăng nhập hay bảng điều khiển.
- **Tiếp cận (WCAG AA)**: mọi ô nhập có `<label for>` (kể cả ô cài đặt sinh động), nút «Hủy / Duyệt / Copy / Đăng xuất»
  là `<button>` thật thay cho `<a href="#">`, nút Xoá có `aria-label` kèm tên mục, vùng thông báo `role=status
  aria-live`, skip link, `:focus-visible` rõ, bảng có `caption` + `th scope`, ảnh có `alt` + kích thước (không nhảy
  bố cục). Bảng màu đo lại: mọi cặp chữ/nền ≥ 4.5:1 ở cả sáng và tối (nút cam trước đây 3.6:1, nút xám 2.5:1).
- **Form**: `type/inputmode=url`, `autocomplete=off`, `spellcheck=false` cho link và key; `enterkeyhint` ở đăng nhập;
  cỡ chữ ô nhập 16px (iOS không tự phóng to); ô nhập và nút cao ≥ 44px; nhắc trước khi rời trang nếu còn cài đặt
  chưa lưu; hỏi xác nhận trước khi xoá kênh/link/nhạc hoặc hủy job; dấu «…» thay «...».
- **Điện thoại**: dưới 640px bảng hàng đợi đổi thành từng khối (trước đây 4 cột ép vào 390px làm vỡ chữ «Cop y con
  tent»); tôn trọng `prefers-reduced-motion` khi cuộn tới màn duyệt; `safe-area-inset`; không cuộn ngang.
- Kiểm chứng: bộ dò Impeccable 0 cảnh báo (bản cũ 8), kịch bản Playwright tự kiểm nhãn/heading/landmark/kích thước
  nút/tràn ngang ở 390·768·1440px, sáng và tối, kèm thao tác thật (đăng nhập, đổi chế độ, dán link, mở duyệt kịch bản).

## Bản 36: kênh nguồn + link dán tay ngay trong mục Tự động đăng; Cài đặt gom nhóm dễ hiểu

**🤖 Tự động đăng** trên web (`static/index.html`, `autopost.py`, `web_panel.py`):
- **Kênh nguồn**: danh sách kênh Facebook/TikTok đang dùng (nút Xoá từng kênh) + ô dán link kênh «Thêm kênh» — bao nhiêu
  kênh cũng được, bot tự nhận ra nền tảng theo link (`autopost.add_source/remove_source`, lưu vào `AUTO_SOURCES` /
  `AUTO_TIKTOK_SOURCES` như cũ). API: `POST /api/autopost/source {url[, delete]}`.
- **Link dán tay**: ô «Xếp vào lượt kế tiếp» nhận link MỘT video (TikTok / Facebook / YouTube): bot xem thử ngay (tiêu đề,
  độ dài ≤ 5 phút, không trùng video đã làm, không trùng trong hàng chờ) rồi xếp vào hàng chờ riêng (`autopost.json`
  mục `manual`, có nút Xoá). Lượt lấy video kế tiếp (tự động hoặc «Lấy video ngay») làm link này TRƯỚC video chọn ngẫu
  nhiên; xong thì hẹn đăng vào khung giờ vàng còn trống, hết khung thì đăng ngay. Có link dán thì không bắt buộc có kênh
  nguồn. Link hỏng lúc tới lượt: báo admin và bỏ qua, không kẹt. API: `POST /api/autopost/queue {url[, delete]}`;
  `GET /api/autopost` trả thêm `sources` và `manual`.
- Dòng trạng thái có thêm «Link bạn dán đang chờ (n)».

**⚙️ Cài đặt** (`config.META`, `config.GROUPS`, `describe_settings`, `/api/settings` trả `{fields, groups}`):
- Gom 7 nhóm: 🔑 Tài khoản & API (mở sẵn), 🗣️ Giọng đọc, 🎬 Video & lời, ☁️ Kaggle, 🤖 Tự động đăng, 💬 Telegram,
  🔧 Nâng cao (thu gọn, bấm để mở).
- Mỗi mục có nhãn tiếng Việt, một câu «dùng để làm gì», mức cần (bắt buộc / nên có / chỉ khi cần), trạng thái ✅ đã điền
  hay chưa, link «Lấy ở đây ↗» tới trang tạo key (AI Studio, Kaggle, Groq, OpenRouter, Graph API Explorer); nhóm API
  báo «thiếu n mục bắt buộc» khi chưa có key Gemini. Tên khoá kỹ thuật vẫn hiện nhỏ bên cạnh để tra tài liệu.

Kiểm tra: `ruff` sạch; 429 test xanh + 5 bỏ qua; giao diện chụp thật bằng Playwright (khổ điện thoại, nền tối).

## Bản 35: rà soát production (kiến trúc, bảo mật, độ tin cậy) + vá khẩn

Tài liệu đầy đủ 4 phần: `docs/DANH_GIA_KIEN_TRUC_PRODUCTION.md` (kiến trúc & luồng dữ liệu, bảo mật & độ tin cậy,
đề xuất tái cấu trúc Clean Architecture, kế hoạch + code mẫu). Code mẫu chuẩn production ở `samples/rmvideo/`
(tiến trình con có timeout + giết cả nhóm; cài đặt có kiểu; bộ định tuyến AI) có test riêng, chưa nối vào bot.

Vá ngay trong bản này (mỗi mục có test hồi quy trong `tests/test_review35.py`):

| Rủi ro | Sửa |
| --- | --- |
| Trần body web 305MB áp cho cả `/api/login` (đường công khai): vài request lớn song song là OOM máy 2GB | trần JSON 1MB; login từ chối body > 4KB trước khi đọc; upload vẫn đi multipart đọc từng khúc |
| `/api/logo`, `/api/voice_ref` gom cả phần vào RAM rồi mới kiểm cỡ | đọc từng khúc, vượt trần dừng ngay |
| Gửi 2 file video trong một request: file đầu bị bỏ rơi trong `uploads_in/` tới khi đầy ổ | phần thứ hai → 400, file đầu được xoá |
| Đăng xuất không thu hồi được phiên (cookie sao chép dùng được 30 ngày) | mốc thu hồi `.session_key.epoch`: đăng xuất là mọi cookie cũ hết hiệu lực |
| Huỷ vì quá hạn / bot tắt không dừng phiên Kaggle; cờ dừng dùng chung giữa các lượt; API huỷ chạy đồng bộ trong handler (treo web/Telegram tới 120s) | `abort()` ở cả 3 đường huỷ, cờ riêng từng lượt, gọi huỷ trong luồng riêng |
| Logo > ~530KB làm notebook Kaggle quá 1MB → mọi job Kaggle âm thầm đổ về Botkeep | trần 400KB khi tải lên (báo lý do); logo quá cỡ bị bỏ kèm cảnh báo thay vì hỏng cả việc |
| `stt_cache.json` / `speed.json` ghi không atomic, hỏng là tắt cache mãi / ETA kẹt 6.0 | `cache.read_json_file/write_json_file` tự chữa |
| `/tmp/tmpXXXX` sót sau OOM/SIGKILL không ai dọn; `clean` xoá thư mục job đang chạy; tiếng nền đã tách nằm 2 bản | tiền tố `rmv_` + dọn lúc khởi động; `clean` giữ `work/` và cache khi có job; move vào cache |
| `settings.json.tmp` 0644 trong khoảnh khắc trước chmod | tạo đã là 0600 + fsync |
| SSRF: NAT64 `64:ff9b::/96` coi là công cộng; link có tab/xuống dòng | bóc IPv4 bên trong; chặn ký tự điều khiển |
| Liệt kê kênh TikTok là lời gọi yt-dlp duy nhất không tắt extractor generic, không dùng proxy | đặt `allowed_extractors` + proxy |
| Lỗi 500 với id không phải số, body không phải JSON, POST không multipart; thiếu header bảo mật; bảng đếm sai mật khẩu phình | 404/400 rõ ràng; `X-Frame-Options`, `nosniff`, `Referrer-Policy`; dọn bảng; cảnh báo mật khẩu < 12 ký tự |

Chưa vá, cần bạn quyết (xem Phần 2/4 tài liệu): `YTDLP_PROXY`/`PUBLIC_URL`/token Kaggle sửa được từ web (đề xuất
chuyển sang biến môi trường); ghim phiên bản + hash cho gói cài qua console và trên Kaggle; dừng yt-dlp khi huỷ job.

Kiểm tra: `ruff` sạch; 423 test xanh + 5 bỏ qua (cần key/model).

## Bản 34: thử model offline thay Groq/Gemini trên Kaggle

**Bóc lời (thay Groq):** từ bản 27 đã bóc lời offline trên Kaggle bằng faster-whisper large-v3; Groq chỉ còn là dự phòng.
Thử thêm **PhoWhisper-large** (VinAI, Whisper tinh chỉnh tiếng Việt), cùng một file giọng đã tách của video cá kèo
(notebook `rmvideo-phowhisper`, chuyển sang CTranslate2 fp16 2.9GB, giữ ở đầu ra notebook):

| Model | Thời gian | Kết quả trên video cá kèo 220s |
| --- | --- | --- |
| Whisper large-v3 (hiện tại) | 52s | 64 câu, 842 chữ, phủ 152s, có dấu câu; sai vài chữ ("lắc xê", "gây mơ", "rau găm") |
| PhoWhisper-large | 27s | 7 đoạn khổng lồ (35-73s, 73-108s...) KHÔNG có dấu câu; **bỏ hẳn quãng 9.7-35.5s** (lắc xê, bỏ đá, cho nước, ngâm 30 phút); bịa câu "đó là lý do vì sao báo chí lại tồn tại" ở cuối; sai chữ khác ("cá kẹo chua giòn", "trái kẹo", "rọi dầu") |

Kết luận: giữ large-v3 mặc định. Tuỳ chọn `KAGGLE_ASR=phowhisper` vẫn có (chỉ video tiếng Việt; thiếu notebook
model thì tự về large-v3) để thử với kênh khác.

**Viết lời (thay Gemini):** notebook `rmvideo-lab-llm` chạy model VLM mở trên Kaggle (2×T4, nén 4-bit nf4) với ĐÚNG
prompt + ảnh từng đoạn của bot cho video cá kèo (44 đoạn, lô 15 đoạn vì lô 28 đoạn kèm ảnh hết VRAM), chấm bằng bộ
kiểm của bot và so với lời Gemini trong log bản 32:

| Model | Chép lời gốc TB / đoạn chép ≥45% | Đúng khoảng chữ | Bịa/thiếu nguyên liệu, số | Thời gian | Nhận xét khi đọc |
| --- | --- | --- | --- | --- | --- |
| Gemini 3.5 flash-lite | 9% / 1 | 19/44 (20 đoạn viết dư, bước rút gọn xử lý) | bịa "1 phút" | ~15s cả bài | tự nhiên, đúng việc đang làm |
| Qwen3-VL 8B | 25% / 9 | 12/44 | sạch | nạp 141s + 93s/lô ≈ 7 phút GPU | câu ngắn, hay nói việc của đoạn SAU ("Thả cá vào chảo" ở đoạn bắt chảo dầu), chép lỗi bóc lời ("giàn rồi", "dắt ra", "gãy da"), 1 đoạn trống |
| Qwen3-VL 4B | 43% / 22 | 15/44 | bịa "nước mắm", thiếu "10 giây" | nạp 58s + 88s/lô | gần như chép lời gốc kể cả lỗi ("gây mơ", "rất là miền", "quét cục cục") |
| Gemma 3 12B | — | — | — | — | kho model bị khoá (cần chấp nhận giấy phép + token HF) |

Kết luận: model mở ≤ 8B chạy được trên Kaggle nhưng kém Gemini rõ (chép lời, lệch đoạn, giữ lỗi bóc lời); lớp 30B
cần nhiều VRAM hơn 2×T4 với cách nén hiện tại. **Giữ Gemini (OpenRouter dự phòng)**, không nối model offline vào bot.
Sửa thêm: `kaggle_api.wait` chịu được mạng chập chờn lúc hỏi trạng thái (một lần "Connection reset" trước đây làm
cả job Kaggle bị coi là lỗi).

## Bản 33: dùng lại tiếng nền khi chạy lại video cũ; lượt tách 2 chỉ khi GPU; bớt báo động giả

Log bản 32 (chạy lại link cá kèo): phân tích lấy từ cache nên không có mã tiếng nền -> phiên dựng tự tách lại trên
CPU Kaggle, 2 lượt, 418s (job 15.6 phút thay vì 12). AI bị bắt viết lại 2 lượt vì "rau răm" bị coi là bịa (lời gốc
máy nghe ra "rau găm") rồi bỏ cuộc, chép luôn lỗi "rau găm" vào lời đọc.

| Sửa | Cách làm |
| --- | --- |
| Phân tích từ cache vẫn mang mã tiếng nền | Phiên dựng gắn đầu ra notebook phân tích, khớp mã thì dùng lại (đã bị video khác ghi đè thì mã lệch, tự tách) |
| Phiên dựng Kaggle thử GPU cho tách giọng | Không có CUDA thì tự về CPU như cũ |
| Lượt tách thứ 2 chỉ khi GPU thật sự chạy | Trên CPU tốn gấp đôi mà mặt nạ phổ đã lọc được phần lớn giọng sót |
| AI sửa lỗi bóc lời không phải bịa | Tên nguyên liệu trong lời mới gần giống cụm trong lời gốc (sai một chữ cái: "rau găm" = "rau răm", "nước mắn" = "nước mắm") -> không báo bịa; đổi thật ("thịt gà" -> "thịt bò") vẫn bắt |
| Số liệu | "nửa tiếng" = "30 phút"; "một lát là / sau / nữa" là thời gian ngắn, không phải "1 lát" nguyên liệu |

## Bản 32: giọng gốc còn sót nhỏ trong tiếng nền đã tách

Video cá kèo bản 31 (13/11/2026): nghe còn lẫn giọng gốc nhỏ ở vài đoạn. Đo (tách giọng của video ra, so từng cửa sổ
250ms với giọng gốc): giọng gốc còn trong tiếng nền ở mức ~-25 dB so với giọng gốc (71% số cửa sổ có lời); nghe rõ
nhất ở 206-212s vì ở đó giọng mới đang im (khe giữa hai câu) và tiếng nền rất nhỏ (-40 dB) nên tiếng thì thầm lộ ra.

| Thử | Giọng gốc còn trong nền (trung vị / p90) | Phần giọng lượt 1 bỏ sót hẳn còn lại | Tiếng xèo >3.5kHz lúc có lời |
| --- | --- | --- | --- |
| Hiện tại (Kim_Vocal_2 một lượt) | -25 / -24 dB | 100% | — |
| Tách thêm lượt 2 | -41 / -26 dB | 3% (p90 38%) | -0.4 dB |
| **Mặt nạ phổ** (mới) | **-52 / -46 dB** | **6% (p90 12%)** | -2.5 dB |
| Lượt 2 + mặt nạ | -64 / -45 dB | 1% (p90 6%) | -2.9 dB |

Sửa (`vocal_sep.suppress_residual`): sau khi tách, lọc tiếng nền bằng mặt nạ phổ Wiener dựa trên chính giọng đã tách
(ô tần số-thời gian nào giọng trội hơn nền thì hạ nền ở ô đó, tối đa 26 dB; ô không có giọng giữ nguyên), xử lý từng
khối 20s (Botkeep 2GB RAM). Áp cho mọi lần tách (Kaggle lẫn Botkeep). Trên Kaggle (GPU rẻ) tách thêm lượt 2
(`SEP_PASSES=2`). Tắt mặt nạ: `SEP_MASK=0`. Kiểm: test mặt nạ với nhiễu + giọng giả; chạy mã mới trên nguồn cá kèo
(số đo ở dòng "Mặt nạ phổ").

## Bản 31: rà toàn bộ repo (13/11/2026) — sửa 30 lỗi ảnh hưởng video ra

Rà 4 mảng song song (dựng hình/tiếng, luồng xử lý, lời thoại, Kaggle/ảnh bìa/tự đăng), mỗi lỗi đều tái hiện bằng
dữ liệu cụ thể trước khi sửa; đo thêm video thật bản 29 (cá kèo): không lọt giọng gốc (0/180 giây có lời), -14.1 LUFS,
H.264 High 4.1 / bt709 / moov đầu file / khung khoá 2s. Test mới: `tests/test_review31.py`.

| Phần | Lỗi (kịch bản tái hiện) | Sửa |
| --- | --- | --- |
| Tự động đăng | Mô tả bài Fanpage là NGUYÊN cả gói nội dung 3 nền tảng: có «📌», «▶ TikTok:», «▶ YouTube Shorts:», «#Shorts», caption lặp 3 lần | Chỉ lấy phần «▶ Facebook» |
| Dựng | Dải chữ gốc sát mép trên/dưới (vd phụ đề in ở y=0) -> dải che < 80px, boxblur từ chối bán kính -> **cả lần dựng lỗi** (QUALITY fast/balanced) | Trượt cửa sổ 96px vào trong khung; bán kính mờ ≤ h/4 |
| Cắt phần | ✂️ Cắt 90s không có Kaggle: phần dài 90-112s bị cắt còn 90s, 20s cuối mất không báo | Phần cắt là remake trọn phần (long_mode full) |
| Lời thoại | "cá này mình mua ở chợ về đó" + "chiên vàng là xong rồi" bị coi là quảng cáo cuối -> cắt mất bước cuối | Chỉ cắt khi có dấu hiệu MẠNH (giỏ hàng, link, mã giảm, shop...); "mua ở", "giá rất" là dấu hiệu yếu |
| Lời thoại | Câu gốc không dấu "các bạn nhớ đăng ký kênh ủng hộ mình nha rồi cho 2 muỗng đường vào" bị bỏ cả câu -> mất bước 2 muỗng đường | Tách theo từ nối (nha / rồi / và / sau đó), chỉ bỏ mẩu kêu gọi; lời gốc đưa AI đã bỏ sẵn vế kêu gọi |
| Lời thoại | Whisper: câu thật chỉ KẾT bằng "nhớ đăng ký kênh" bị coi là bịa -> bỏ cả câu (cả bước làm trong đó) | Chỉ coi là bịa khi lời kêu gọi chiếm gần hết câu |
| Lời thoại | "Theo dõi để thịt không bị cháy" bị coi là kêu gọi theo dõi | "theo dõi để" chỉ tính khi để xem/nhận/không bỏ lỡ... |
| Lời thoại | AI viết "Các bạn mua cá kèo về rửa sạch..." / "Bí quyết độc quyền giúp cá giòn" bị coi là bán hàng -> 2 lượt viết lại vô ích | "mua" phải đi với ngay/ủng hộ/sản phẩm/shop...; "độc quyền của em/shop" |
| Lời thoại | Khoảng số chữ tính theo chữ VIẾT: câu "100g đường, 50ml nước mắm, 2 muỗng... 15 phút" được giao 14-17 chữ nhưng đọc ra đã 21 chữ phải giữ nguyên | Tính theo chữ ĐỌC RA (spoken_words) |
| Lời thoại | Có đoạn mở đầu: câu hook được giao số chữ của 5.5s (12-15 chữ) dù chỉ có 3.4s -> tràn | Theo đúng khe 3.4s (7-9 chữ) |
| Lời thoại | "Tiến hành ướp" báo bịa hành lá; "hột gà" thay "trứng" báo bịa trứng gà; "cá nhân", "ăn với cơm nóng", "đợi một lát", "cắn một miếng", "1 phần 3" ↔ "1/3" đều báo thiếu/bịa -> viết lại 2 lượt với chỉ dẫn sai | Thêm ngữ cảnh loại trừ; "trứng" thuộc nhóm trứng gà; bỏ "một lát/miếng/xíu" sau đợi/chờ/cắn/ăn/thử; "1 phần 3" = "1/3" |
| Lời thoại | "Cho một muỗng đường" -> "Cho một muỗng đường nữa" (bước tiếp) bị bỏ như lặp vòng | Câu NỐI DÀI câu trước không phải lặp |
| Lời thoại | "chợ Bà Chiểu" (Groq, từng chữ): chữ hoa tên riêng bị coi là câu mới -> cắt giữa cụm | Chữ hoa mà chữ kế cũng hoa thì không phải câu mới |
| Nội dung đăng | TikTok: caption < 110 ký tự vẫn bị cắt mất chữ cuối khi hashtag dài; video 4-7s khoảng số chữ ngược (15-9) | Chỉ cắt caption khi > 110; kẹp khoảng |
| Kaggle | Mốc cắt lẻ (quảng cáo cuối 40.32s, đoạn mở đầu 74.35s) bị int() trên Kaggle -> video ngắn hơn tới 0.99s, chữ cuối cụt | Giữ số lẻ |
| Kaggle | Kết quả không có mã việc: có thể nhận nhầm video của phiên trước (phân tích đã có, dựng chưa) | Mỗi việc có mã riêng, Botkeep đối chiếu |
| Kaggle | Các phần video dài chạy chung một phiên: video về thư mục gốc, ảnh bìa nằm ở thư mục phần -> không giao ảnh bìa | Đưa video về thư mục phần trước khi giao |
| Đoạn mở đầu | Đẩy cận neo góc trái trên (crop x=y=0 tính một lần): hình TRÔI xuống góc phải thay vì zoom vào món | crop tâm theo từng khung |
| Đoạn mở đầu | So khung nới 1s lấn sang cảnh kế (cũng có trong phần mở đầu) -> báo "gốc đã chiếu trước" nhầm | So đúng khúc [a, a+3s]; phần mở đầu chỉ tới trước a |
| Đoạn mở đầu | Video full 299s + 3s = 302s > HARD_MAX 300: lời/phụ đề lên lịch tới 302 nhưng hình cắt ở 300 | Tổng ≤ giới hạn |
| Nguồn | Video KHÔNG có luồng tiếng (quay màn hình, xuất -an): ffmpeg lỗi ở bước bóc lời -> hỏng job | Không bóc lời, đi đường nhạc nền; extract_audio xuất im lặng; ✨ đoạn hay cũng vậy |
| Nguồn | Video 31-45 fps (quay màn hình VFR) bị chia đôi còn 15-22 fps giật | Giữ nguyên |
| Nguồn | Điện thoại quay dọc mã hoá 1920x1080 + thẻ xoay 90°: coi là 1080px cao -> ra 720p | Đọc thẻ xoay, đổi chiều |
| Video không lời | AI viết bài đăng lỗi (mẫu "Video hot hôm nay") vẫn tự đăng; ghi "🔊 Giọng đọc AI" dù không có giọng | Không tự đăng; không ghi |
| Dự phòng | Đường đọc một mạch (AI lỗi) dùng độ dài/lời TRƯỚC khi cắt quảng cáo / thêm mở đầu | Theo độ dài sẽ dựng |
| Worker | Lỗi mạng TimeoutError (tải file Telegram) bị báo nhầm là "Quá thời gian cho phép" | Lớp lỗi riêng cho ngân sách thời gian |

Đã kiểm tra đúng (không sửa): mọi mốc thời gian qua kéo chậm × đoạn mở đầu × cắt quảng cáo; bản duyệt dựng lại y hệt;
gom lô Kaggle; tách giọng (ranh giới khúc, độ dài); cache (khoá gồm mọi đầu vào); loudness 2 lượt; phụ đề karaoke;
tương thích ffmpeg 5.1.

## Bản 30: không chiếu trước cảnh món khi video gốc đã tự mở đầu bằng món

Video cá kèo bạn gửi (13/11/2026): đoạn mở đầu lặp y hệt đầu video. Video gốc tự mở đầu bằng ~10 giây "xem trước"
(chiên → trút ra dĩa → dĩa cá kèo với rau → chén mắm me), dùng lại đúng các cảnh cuối video; AI chỉ được xem MỘT khung ở
giây 0.5 (đang chiên trong chảo) nên trả lời "video gốc chưa mở đầu bằng món" -> bot chiếu thêm 3 giây dĩa cá (giây
209.5) ngay trước phần xem trước có sẵn.

| Sửa | Cách làm | Kiểm tra |
| --- | --- | --- |
| AI xem cả phần mở đầu | Gửi 4 khung trải trên phần mở đầu video gốc (15% độ dài, 3-12 giây; video 220s: giây 0.5 / 4.2 / 7.8 / 11.5) thay vì 1 khung; hỏi có khung nào đã cho thấy món xong chưa, kể cả thoáng qua hay khác góc máy | test |
| So khung, không cần AI | So cảnh sẽ chiếu trước với từng khung trong phần mở đầu (tương quan trên ảnh màu thu nhỏ): giống ≥ 0.9 = video gốc dùng lại đúng cảnh đó -> bỏ đoạn mở đầu | video thật: cá kèo giây 3.5 giống cảnh 209.5s **0.97**; mì xào bò giây 8 giống cảnh cuối **0.98** (cũng mở đầu bằng 9.5s xem trước món); cảnh giữa video chỉ 0.24-0.27. Chạy lại đúng câu trả lời sai của AI trong log: cả hai video đều bỏ đoạn mở đầu |
| Khung đẹp nhất nằm trong phần mở đầu | Bỏ đoạn mở đầu (trước đây chỉ xét 4 giây đầu) | test |

Video bị bỏ đoạn mở đầu vẫn có giọng ngay đầu: câu hook đọc ở giây 0 trên phần xem trước có sẵn của video gốc (như bản 27).

## Bản 29: mở đầu bằng món thành phẩm + câu hook có giọng, ảnh bìa AI chọn cho Reels

| Phần | Cách làm | Kiểm tra |
| --- | --- | --- |
| Chọn khoảnh khắc | Một lượt AI (Gemini) chọn ảnh bìa trong 6 khung đẹp nhất, gửi kèm khung mở đầu video gốc để AI cho biết thêm: ảnh chọn có phải MÓN ĐÃ XONG không, video gốc đã tự mở đầu bằng món chưa. Ảnh bìa và đoạn mở đầu dùng chung khoảnh khắc đó (ảnh trên bảng tin = cảnh đầu video), không tốn thêm lượt AI | test |
| Đoạn mở đầu 3 giây (`TEASER=1`) | Chỉ video nấu ăn có lời. Lấy 3 giây trong cùng cảnh với khung AI chọn (không vắt qua chuyển cảnh: dò chuyển cảnh riêng quanh khung đó, vài giây video); cảnh ngắn hơn 3 giây thì đứng hình. Cùng chuỗi màu với video, đẩy cận nhẹ, vào thẳng cảnh món (không mờ từ đen: khung đầu hay được lấy làm ảnh bìa). Dựng trong CÙNG lần mã hoá (đầu vào tua sẵn riêng, không thêm một lượt mã hoá cả video) | dựng thật bằng FFmpeg: khung đầu đúng cảnh chọn, sau 3 giây vào video từ đầu, dài thêm đúng 3 giây (cả khi kéo chậm video) |
| Tiếng | Dưới câu hook là tiếng xèo/giòn của chính cảnh món (bản đã tách giọng gốc); chưa tách giọng thì đoạn mở đầu chỉ có giọng hook (tiếng gốc cảnh đó có thể còn lời người gốc). Mọi mốc (giọng, phụ đề, cổng tiếng nền, đoạn giữ tiếng gốc) lùi 3 giây | đo: có tiếng xèo -38 dB / không tách giọng -64 dB; ra -14 LUFS |
| Câu hook | AI viết câu hook cho đúng cảnh món đang thấy (giòn, thơm, màu…), đọc vừa 3 giây ngay giây 0, không kể bước làm; chữ hook to hiện ngay khung đầu tới hết đoạn mở đầu; câu hook không hiện thêm phụ đề karaoke | test |
| Không làm khi | AI không thấy món đã xong rõ ràng, video gốc đã mở đầu bằng món (hoặc khung đẹp nhất nằm trong 4 giây đầu), không có key Gemini, video không lời, chế độ review / nhạc / ảnh, phần cắt từ video dài, `TEASER=0`. Có ghi chú lý do | test |
| Độ dài | Video ≤ 90s: thêm mở đầu cũng không vượt 90s (bớt phần cuối) để vẫn đăng Reels; chọn 30/60/90s thì giữ đúng độ dài | test |
| Duyệt kịch bản | Bản duyệt dùng lại đúng đoạn mở đầu đã chọn (không hỏi AI lại). Sửa luôn lỗi cũ: bản duyệt bị mất chữ hook (lấy tiêu đề bài thay vào) | test |
| Kaggle | Đoạn mở đầu đi kèm việc dựng trên Kaggle (cùng hàm dựng) | test |
| Ảnh bìa Reels | Trước đây Reels (≤ 90s, phần lớn video tự đăng) KHÔNG được gửi ảnh bìa — API đăng Reels không có chỗ gửi. Giờ đăng xong thử gắn ảnh bìa AI chọn (`/{video-id}/thumbnails`); Facebook không nhận thì bỏ qua, bài vẫn giữ | test với Graph API giả; Facebook thật có nhận với Reels không phải thử trên Page |

## Bản 28: video không lời chèn nhạc nền, thêm nguồn TikTok cho Tự động đăng

| Phần | Cách làm | Kiểm tra |
| --- | --- | --- |
| Video không lời | Bóc lời ra dưới 6 chữ (không ai nói, hoặc chỉ "ừm", "ngon quá") hoặc chỉ một câu (trước đây AI viết cả bài đọc một mạch từ đúng câu đó) -> **chèn nhạc nền, KHÔNG để AI xem hình rồi bịa lời** (dễ đoán sai món, sai nguyên liệu, bịa bước). Vẫn dựng như remake: tiêu đề + chữ hook, logo, che chữ gốc, ảnh bìa, màu. Bài đăng (tiêu đề, caption, hashtag, hook) chỉ viết từ tiêu đề + mô tả gốc, dặn AI không thêm chi tiết; không có tiêu đề lẫn mô tả thì dùng mẫu. Có người nói thì vẫn viết lại lời như cũ | test cả luồng: không gọi AI viết lời, không đọc giọng |
| Thư viện nhạc nền | Web → ô **🎵 Nhạc nền cho video không lời**: dán link (TikTok / YouTube / mp3) hoặc tải file lên (tối đa 40 bài, 15MB/bài, kiểm tra đọc được nhạc). Mỗi video chọn ngẫu nhiên một bài, không lặp 3 bài vừa dùng; lấy đoạn hay nhất (điệp khúc) của bài; nhạc vào 1s, ra 2s, ngắn thì lặp; bài tải lỗi thì lấy bài khác | test: xoay vòng 4 bài không lặp trong 4 lượt; file hỏng bị từ chối |
| Tiếng gốc (`BGM_ORIG`) | **off** (mặc định): chỉ nhạc mới — video không lời thường đã có nhạc riêng, giữ lại thì hai bài chồng nhau; **low**: giữ tiếng gốc nhỏ hơn ~12 dB (video ASMR: tiếng xèo, tiếng dao); **keep**: tiếng gốc là chính, nhạc nằm dưới và tự nhỏ lại khi tiếng gốc to | đo bằng ffmpeg: off còn tiếng gốc -72 dB, low thấp hơn keep 12 dB, ra đúng -14 LUFS |
| Thư viện trống | Giữ nguyên tiếng gốc, không thêm lời, ghi chú cách thêm nhạc; Tự động đăng KHÔNG đăng video đó (gần như đăng lại nguyên bản) | test |
| Kaggle | Việc mới `bed`: dựng video + nhạc nền trên Kaggle **CPU** (không đọc giọng, không tách giọng, không tốn giờ GPU); phần của video dài chạy chung một phiên với các phần khác; Kaggle lỗi thì dựng trên Botkeep. Không có `PUBLIC_URL` thì chỉ chọn nhạc dạng link (Kaggle tự tải được) | test với Kaggle giả + chạy thật việc `bed` cục bộ |
| Nguồn TikTok | `AUTO_TIKTOK_SOURCES` (@tên hoặc tiktok.com/@tên): yt-dlp đọc ~30 video mới nhất của kênh (đo thật: có id, link, chú thích, độ dài). Bỏ video không phải của chủ kênh, quá dài/ngắn như nguồn Facebook | test |
| Ô tick nguồn | Ô **🤖 Tự động đăng** trên web: ☑ Facebook ☑ TikTok (`AUTO_PLATFORMS`). Tick cả hai thì **xen kẽ**: nền tảng được lấy ít hơn trong 6 video gần nhất đi trước; nền tảng hết video mới thì lấy bên kia. Không cho bỏ tick cả hai | test |
| Chống trùng | Ngoài danh sách video đã dùng, video mới được so với MỌI video đã làm: độ dài lệch ≤ 1.5s và chú thích giống ≥ 60% (bỏ hashtag/emoji) = cùng một video người gốc đăng ở cả Facebook lẫn TikTok (hoặc đăng lại) -> bỏ qua. Thiếu chú thích thì không đoán | test |
| Cài đặt mới | `NO_SPEECH` (music / narrate = cách cũ), `BGM_LINKS`, `BGM_ORIG`, `AUTO_TIKTOK_SOURCES`, `AUTO_PLATFORMS` | |

## Bản 27: bóc lời + phân tích hình trên Kaggle, câu hook, bỏ lời kêu gọi đăng ký

Chạy thật trên Kaggle T4 với video cá kèo 220s (13/11/2026):

| Phần | Cách làm | Đo thật |
| --- | --- | --- |
| Bóc lời | Notebook riêng `rmvideo-analyze`: tách giọng gốc khỏi nhạc trên GPU (onnxruntime-gpu, nạp CUDA qua `preload_dlls`) -> **Whisper large-v3 nghe giọng đã tách** (faster-whisper; tự giải mã âm thanh vì PyAV trên Kaggle lệch phiên bản; nạp sẵn libcublas/libcudnn của các gói nvidia-*; GPU lỗi thì chạy CPU). Botkeep lọc câu bịa/chào kết/lặp vòng, chia đoạn THEO CÂU CỦA WHISPER (Whisper trên Kaggle hay bỏ dấu câu ở khung sau: ghép từng chữ thì 8 chỗ cắt giữa câu, theo câu còn 2), câu > 9s tách ở quãng nghỉ lớn nhất | 94 câu, 840 chữ; bóc được 0-29s ("mẹo làm cá kèo chiên giòn… không nhảy ra", "bỏ đá vào", "nghỉ ngơi 30 phút") và 52-83s mà Groq bỏ sót. Tách giọng GPU 34s (CPU 209s), Whisper 55s gồm tải model 3GB |
| Phân tích hình | Cùng phiên, CPU song song: điểm chuyển cảnh + chữ in cứng + ảnh 2 khung/giây ở mức Kỹ; ảnh gửi về Botkeep cho AI nhìn và chấm ảnh bìa | 59s (Botkeep: ~380s) |
| Dựng | Notebook `rmvideo-worker` gắn đầu ra của `rmvideo-analyze` (kernelDataSources, đo thật: gắn ở `/kaggle/input/notebooks/<tên>/<slug>/`) -> dùng lại tiếng nền đã tách nếu khớp mã job | 6.4 phút, tách giọng 0s |
| Cả phiên phân tích | Hàng chờ + cài thư viện + tải model + chạy | 3.6-3.9 phút. Ước tính cả job video này ~12 phút (bản 25: 19.3 phút) |
| Câu hook | Đoạn 0 luôn là câu hook (luật riêng, chỉ ở lô đầu); AI chào hỏi ("Xin chào cả nhà...") thì bị bắt viết lại; lời gốc bắt đầu sau 2s thì có câu hook riêng ở 0s; AI trả 3-7 chữ IN HOA in màn hình 3 giây đầu + ảnh bìa, ngắt dòng cân nhau | test |
| Không kêu gọi đăng ký | Câu gốc chỉ là lời kêu gọi đăng ký/theo dõi -> bỏ trước khi đưa AI; AI viết -> bắt viết lại; còn sót -> lọc từng vế trước khi đọc (cả lời video không lời, rút gọn, kịch bản liền); màn kết bỏ dòng "Theo dõi để xem thêm"; "theo dõi nhiệt độ/lửa" không bị tính | test |
| Ngắt câu | Câu kết bằng hư từ ("là", "đã", "thì"...) là câu chưa xong (cần khi không có dấu câu); chữ HOA giữa chừng = câu mới | test, chạy trên lời thật |
| Cài đặt mới | `KAGGLE_ANALYZE` (1 = bóc lời + phân tích trên Kaggle) | |

Phần cắt từ video dài (✂️ / ✨) vẫn bóc lời + phân tích trên Botkeep (các phần đã gom chung một phiên dựng Kaggle).

## Video thật bản 25 (bản 26): 30 giây đầu không có giọng, phân tích hình lâu

Đo trên video cá kèo 220s bạn gửi: tách giọng cả video gốc và video ra, so từng giây.

| Hiện tượng | Nguyên nhân (đo được) | Sửa |
| --- | --- | --- |
| 0-29s video ra không có giọng mới (giọng gốc đã tách sạch, còn -45 dB) | Video gốc 0-29s người gốc NÓI liên tục: âm tiết 60-140ms, ít nốt giữ (giống hệt phần có lời, không phải bài hát); giọng hơn nhạc 10-18 dB, không tệ hơn phần bóc được. Whisper turbo lượt đầu bịa "Các bạn hãy đăng ký kênh để ủng hộ kênh", lượt nghe lại CÙNG model chỉ ra "Cá vào gãy là". 52-82s cũng vậy (8 chữ cho 30s lời) | Nghe lại bằng `whisper-large-v3` (bản đầy đủ) + khoá ngôn ngữ; vẫn < 0.4 chữ/giây thì nhờ Gemini nghe quãng đó, lấy bản nhiều lời hơn. Lời gốc bắt đầu sau 3s thì AI viết câu mở đầu ở 0s |
| Whisper lặp "Các cá kèo sẽ giòn lâu từ trong ra ngoài." 4 lần (84-100s), "Các bạn có thể nhìn thấy cá kèo..." 2 lần | Whisper lặp vòng | Bỏ đoạn gần y hệt 1-2 câu trước (trong 30s) hoặc là câu đó lặp hai lần; câu nói TIẾP câu trước không tính |
| Giọng mới chỉ phủ 68/220s, lặng giữa câu trung vị 2.4s | 60s lời bị sót, và lỗi của bản 25: lời nhắc đổi thành "tối đa n từ" -> AI chỉ viết 67% số chữ (bản 24 "khoảng n từ": 100%), giọng phủ ~53% mỗi khe | Giao KHOẢNG "lo-hi từ" (lo = 80% hi) |
| "xuống." đọc một mình; "...thì Các cá" \| "kèo sẽ giòn..." (cắt giữa tên cá kèo) | Whisper kéo dài mốc chữ cuối; câu gộp sẽ > 6s | Mẩu kết câu đứng lẻ về câu trước (cách ≤ 3s); câu bị cắt ngang gộp tới 9s |
| AI bị bắt viết lại 2 lượt vì "thiếu cua" (bóc lời "Các c. cua, cá kèo"); các lần trước "thiếu mè, bịa dầu mè" (bóc lời "dòng mè"), "thiếu ớt" ("ớt" = ướp) | Báo động giả do lỗi bóc lời — lần chạy nào cũng có, tốn 2 lượt AI, có nguy cơ AI nhét cua vào món cá | Lúc quyết định viết lại: bỏ qua nguyên liệu chỉ nhắc 1 lần; "mè"/"dầu mè", "dừa"/"nước cốt dừa" coi là một. Vẫn bắt đổi sang thứ khác (gà -> trứng gà, hoa hồi -> cá hồi) |
| "Bóc lời + phân tích hình" 400s cho video 220s | Bóc lời (cả nghe lại) chỉ ~17s. Phân tích hình giải mã ĐỦ 30 khung/giây (6.600 khung 720p) trên Botkeep ~380s — 80% là giải mã | `SCENE_ANALYSIS` (Cài đặt): **Nhẹ** (mặc định) chỉ đọc khung chính — dò chữ in cứng, ảnh bìa, ảnh cho AI vẫn đủ; đo 1 luồng 26.2s -> 1.05s (~25 lần nhanh hơn, Botkeep ~15-20s); **Vừa** thêm dò chuyển cảnh, bỏ khung phụ khi giải mã (26.2 -> 14.2s, 11/12 điểm chuyển cảnh, lệch < 0.1s); **Kỹ** như cũ. Video không lời / cắt phần / đoạn hay tự dò chuyển cảnh mức Vừa; khung chính quá thưa thì tự làm mức Vừa |

| Job 2, 3 lỗi "Video dài 220s, vượt giới hạn 90s" (gửi lại link 3 lần mới chạy) | Ô thời lượng mặc định «Giữ nguyên» vẫn bị giới hạn 90s — giới hạn đặt ra vì Botkeep dựng chậm | «Giữ nguyên» + Kaggle bật: video ≤ 5 phút tự làm nguyên cả video (kèm ghi chú). Chọn 30/60/90 giây, cắt phần, đoạn hay: như cũ. Không có Kaggle: như cũ |

Gemini nghe lại mỗi quãng tối đa 45 giây (Gemini quá tải/treo không làm job chờ hàng chục phút).

Phân tích hình dùng để làm gì: (1) dò chữ in cứng — che phụ đề gốc và đặt phụ đề mới đúng chỗ (quan trọng nhất,
giữ ở mọi mức); (2) ảnh bìa — chấm điểm khung đẹp; (3) ảnh từng đoạn cho AI nhìn khi viết lời (2 lần gần đây Gemini
quá tải nên viết không kèm ảnh); (4) điểm chuyển cảnh — câu mới bắt đầu đúng lúc đổi cảnh (video cá kèo chỉ có 12
điểm, 150 giây giữa là một cảnh liền) và bắt buộc cho video không lời (mỗi cảnh một câu).

## Video thật bản 24 (bản 25): cuối video còn giọng gốc, giọng đọc chưa trơn

Đo trên video bạn gửi (mì xào bò 173s, dựng trên Kaggle) bằng cách tách giọng cả video gốc lẫn video ra rồi so từng giây.

| Hiện tượng | Nguyên nhân (đo được) | Sửa |
| --- | --- | --- |
| Giây 143.7-166.7 của video ra trùng y hệt âm thanh gốc (tương quan 1.00), có giọng người gốc, không có giọng mới | Whisper bịa "Đừng quên đăng ký kênh để nhận thêm những video mới nhé." ở 140.4s rồi nhảy qua ~27s lời thật (rắc tiêu, ngò rí, "nhân công thức lên", chốt món — các lần chạy trước bóc được), câu kế là tiêu đề VIẾT HOA chép lại từ prompt. Kaggle chỉ tách giọng các khúc 5.75s có chạm quãng bóc lời thấy người nói, nên 4 khúc đó giữ nguyên âm thanh gốc. Bản 23 chạy Botkeep (video > 120s không tách giọng, tắt tiếng nền theo lời bóc được, lần đó bóc đủ) nên không bị | Kaggle tách giọng CẢ BÀI (4 luồng, chạy song song với đọc giọng — không chậm hơn), kể cả khi bóc lời không thấy chữ nào. Bóc lời: bỏ câu chào kết kiểu YouTube, câu lặp vòng, câu VIẾT HOA; nghe lại riêng từng quãng ≥ 8s không có chữ (không kèm prompt, lọc chặt hơn); tiêu đề VIẾT HOA đổi thành chữ thường trước khi làm prompt; cache bóc lời cũ bị bỏ (có thể thiếu cả quãng lời) |
| Giọng mới: 50 câu, 22 chỗ lặng > 1s, 9 chỗ > 2s; "sau" đọc một mình rồi im 6.1s; "Thêm vào.", "Phi thơm lên." | Lời gốc bị máy nghe cắt vụn ("...70g." \| "cái thìa." \| "70g cải thảo.") — Whisper kéo dài mốc chữ cuối tới tận câu sau nên quy tắc gộp cũ (theo độ dài mẩu) không bắt được | Mẩu 1-2 chữ KẾT câu về với câu trước ("70g cải thìa" về đúng câu); mẩu cụt ≤ 4 chữ MỞ câu mới dời tới sát câu sau và đọc liền |
| 16/46 đoạn bị AI rút gọn ("AI nén lời") | Khe trung vị chỉ 2.8s: giọng Mỹ Duyên ~3.1 chữ/giây chỉ được 4-6 chữ/đoạn ở 21 đoạn; AI vượt số từ giao ở 19/46 đoạn (trung bình +2.6 từ) rồi bị nén | Khe < 3s mà người gốc nói liền thì gộp với câu sau (câu gộp ≤ 6s): trên đúng lời của video này 43 -> 31 đoạn, khe trung vị 2.8s -> 4.5s, đoạn chỉ được ≤ 6 chữ 21 -> 2. Xếp giọng: lấn sang khe dư của câu sau tới 1s (câu sau lùi theo, vẫn xong trong khe của nó) TRƯỚC khi nói nhanh hay bắt AI rút gọn. AI được giao "TỐI ĐA n từ" (số đọc thành chữ cũng tính: 100g = 3 từ); ước lượng độ dài đếm chữ đọc ra |

## Sửa lỗi từ log Botkeep (bản 24)

| Lỗi thật | Nguyên nhân | Sửa |
| --- | --- | --- |
| `Kaggle lỗi 409 ở SaveKernel: title "rmvideo worker" is already in use` -> mọi job lùi về Botkeep (giọng edge, chậm) | `KAGGLE_USERNAME` không khớp chủ token (dán cả link, có `@`, gõ sai): Kaggle tưởng là notebook mới trùng tên. Biến môi trường Botkeep không qua bước kiểm tra của web | Tên tài khoản lấy theo token (Kaggle `IntrospectToken`, hỏi 1 lần rồi nhớ); `KAGGLE_USERNAME` chỉ để dự phòng, nhận cả dạng link. `kaggle_test` in tên tài khoản thật và báo nếu điền khác. Đo thật: link, tên sai, để trống đều đẩy đúng notebook |
| Tải giọng mẫu: `ffprobe lỗi: voice_ref.mp3.tmp.mp3: No such file` (lỗi 500) | Bấm Lưu 2 lần -> 2 lần tải chạy song song dùng chung tên file tạm, lần này xoá file của lần kia | Tên tạm riêng mỗi lần; nút Lưu khoá trong lúc lưu; đọc độ dài lỗi thì báo 400 dễ hiểu |

`edge-tts ... NoAudioReceived` trong log là Microsoft chập chờn khi đã lùi về Botkeep: bot đã đọc tối đa 3 đoạn cùng lúc
và thử lại 6 lần nên job vẫn xong. Kaggle chạy được thì giọng VieNeu đọc trên Kaggle, không gặp lỗi này.

## Rà soát trước deploy (lần 2: Kaggle + trang đăng nhập)

Rà độc lập tìm 7 lỗi, đã sửa hết, mỗi lỗi có test:

| Lỗi | Sửa |
| --- | --- |
| Trang đăng nhập nhận `?next=/\\evil.com` -> trình duyệt chuyển sang trang lạ (open redirect) | Bỏ hẳn tham số `next`, luôn về `/` |
| `vi_text` gặp "12.5.2026", "1.000,5", "v1.2.3" thì ném lỗi -> cả phiên Kaggle đổ, tốn giờ GPU rồi mới lùi về Botkeep | Số lạ đọc từng cụm ("mười hai chấm năm chấm ..."), không bao giờ ném lỗi |
| "5-7kg" -> "năm đến bảykg"; ngày "12/11" thành phân số; giờ "10:30" đọc sai | Khoảng + đơn vị/% xử lý trước; ngày/giờ đọc đúng kiểu |
| Lô nhiều phần với giọng nhân bản: đoạn mẫu gói lặp theo từng phần -> notebook > 1MB, cả lô bị từ chối | Gói đoạn mẫu một lần cho cả lô |
| `produce_batch` chỉ bắt `KaggleError`: lỗi khác làm mất hết các phần đang chờ, không lùi về Botkeep | Bắt mọi lỗi, từng phần làm trên Botkeep |
| Phần Kaggle lỗi làm lại trên Botkeep thì bóc lời + gọi AI viết lại từ đầu (tốn tiền, lời khác) | Giữ lời đã chốt, đi đường "kịch bản đã duyệt" |
| Hạn thời gian job cộng 50 phút một lần dù lô nhiều phần chờ lâu hơn; huỷ job thì phiên Kaggle vẫn chạy tốn giờ GPU | Hạn theo số phần; huỷ job gọi huỷ phiên Kaggle, dừng chờ ngay |

## Trang đăng nhập riêng cho web

`/login` (static/login.html): `/` chưa có phiên hợp lệ thì chuyển hướng sang đó; đăng nhập xong về `/` (hoặc `next` nếu
là đường dẫn nội bộ); đã đăng nhập mà mở `/login` thì về `/`; đăng xuất về `/login`. Bỏ ô mật khẩu trên trang chính.
Kiểm: test đủ luồng; khởi động bot thật đi 9 bước bằng cookie (chuyển hướng, sai/đúng mật khẩu, API, đăng xuất).

## Mọi chế độ dựng trên Kaggle

| Việc | Cách làm | Kiểm |
| --- | --- | --- |
| 1. Video tải lên / gửi Telegram | Link tạm `/kin/<mã>` trên web panel (cần PUBLIC_URL; mã 32 byte, hết hạn 4 giờ, huỷ khi Kaggle xong); Kaggle ưu tiên bản Botkeep, không được thì link nền tảng | test; chạy thật: link nền tảng hỏng -> tải bản dự phòng qua http |
| 2. Giọng edge / CapCut | Đọc ngay trên Kaggle (dịch vụ mạng), chạy CPU không tốn giờ GPU; AI rút gọn trước theo tốc độ giọng | chạy thật: edge 7.4s, CapCut 4s, dựng 15s, cả lô 87s |
| 3. 🎵 nhạc/nhảy, 📸 ảnh + nhạc | Botkeep tính beat / chọn seed + lịch sử công thức hiệu ứng; Kaggle chỉ dựng (render_music / slideshow.render) | test với Kaggle giả chạy đúng hàm thật; chạy thật lô nhạc nền (dựng 36s) + ảnh (15s, công thức pastel_soft trả về Botkeep), 86s CPU |
| 4. Video dài nhiều phần | Mỗi phần chuẩn bị xong thì chờ (Deferred), mọi phần chạy chung MỘT phiên; có PUBLIC_URL thì Kaggle tải từng phần đã cắt, không có thì tự tải nguồn một lần rồi cắt y như Botkeep; phần lỗi làm lại trên Botkeep | test (cả trường hợp một phần lỗi); chạy thật lô 2 việc chung nguồn |

Notebook Kaggle tối đa 1MB (đo thật: 3MB bị từ chối) nên file lớn luôn đi qua link. Cài đặt mới `KAGGLE_USE` (tắt nhanh
Kaggle không cần xoá token).

## 🎙 Giọng miền Nam VieNeu (Mỹ Duyên / Adam) + phần nặng chạy trên Kaggle

Người dùng chọn: Kaggle cho mọi video nhưng chỉ phần nặng; giọng nữ Mỹ Duyên, nam Adam; chỉ model cho phép thương mại.

| Thay đổi | Kiểm |
| --- | --- |
| `TTS_PROVIDER=vieneu` (mặc định), `VIENEU_VOICE_FEMALE/MALE`, `KAGGLE_USERNAME`, `KAGGLE_API_TOKEN` (che như các key khác) | test |
| `kaggle_worker.py` (Botkeep): khi lời đã chốt, gửi MỘT notebook riêng tư (code nén + kịch bản JSON, không key API) -> chờ -> tải video; hết giờ GPU thì chạy CPU; lỗi bất kỳ -> làm trên Botkeep bằng giọng edge đúng giới tính | máy chủ Kaggle giả + pipeline giả lập Kaggle lỗi |
| `kaggle_job.py` (trên Kaggle): VieNeu đọc giọng -> xếp giọng một tốc độ chung -> phụ đề -> tách giọng gốc -> dựng 1080p | chạy tại máy thử với giọng giả (dựng thật); chạy thật trên Kaggle |
| `kaggle_api.py`: API kagglesdk (`api.kaggle.com/v1/...`, Bearer token kiểu mới, User-Agent `kaggle-api/` — thiếu là 404) | đo thật |
| `vi_text.py`: số -> chữ kiểu miền Nam (100g, 1/3, 60%, 5-7, 1,5kg, 1.000.000đ) cho VieNeu | test |
| Tốc độ đọc theo giọng (Mỹ Duyên 3.08, Adam 4.15 chữ/giây, đo thật) -> AI viết lời vừa khung hình | test |
| Giọng nhân bản: tải đoạn mẫu 3-15 giây trong Cài đặt, chọn `clone` | test |
| Console `kaggle_test` (token + giờ GPU còn lại) | — |

Chạy thật trên Kaggle (video mì xào bò 64s, giọng Mỹ Duyên): tải video Facebook, nạp model ~12s, đọc 21 câu ~15s, tách
giọng gốc 68s, dựng 1080p 130s (Botkeep ~19 phút). Lỗi tìm được khi chạy thật: `/tmp` và `/kaggle/working` khác ổ ->
`os.replace` lỗi, đổi sang `shutil.move`.

## Rà soát trước deploy (tự động đăng, xếp giọng)

Rà độc lập phần mới tìm 9 lỗi, đã sửa hết, mỗi lỗi có test:

| Lỗi | Sửa |
| --- | --- |
| Hai lượt tự đăng chạy cùng lúc (vòng nền + nút web/console) đăng trùng một video | Khoá: mỗi lúc một lượt |
| Đăng xong mà ghi `autopost.json` lỗi (ổ đầy) thì 2 phút sau đăng lại | Ghi dấu "đang đăng" trước khi tải, ghi ngay sau khi đăng, nhớ trong bộ nhớ; dừng giữa chừng thì không tự đăng lại, báo kiểm tra |
| AI lỗi (kịch bản mẫu) / lời gần như chép lời gốc vẫn được đăng công khai | Job gắn cờ `no_autopost` (kịch bản mẫu, lời mới khác < 70%): không đăng, chọn video khác |
| Lỗi tạm (xem video lỗi, job lỗi, Facebook giới hạn) đốt sạch video nguồn trong vài phút | Video nghỉ 6 giờ rồi thử lại, lỗi 2 lần mới bỏ; đăng lỗi chờ 5 → 60 phút; 3 video liên tiếp lỗi / lỗi token, sai Page, bị chặn thì dừng + báo |
| Đọc kênh / lượt xem lỗi thì gọi lại Facebook mỗi 2 phút (~3.600 lần/ngày); hết 7 ngày ghi 0 lượt xem | Nhớ lần lỗi, thử lại sau 1-6 giờ; không ghi số 0 giả |
| `facebook.com/kenh` (không có https) thành kênh sai | Nhận đúng |
| Đổi `AUTO_TIMES` / `AUTO_PER_DAY` ~2 ngày sau mới áp | Áp ngay cho các ngày chưa có bài; `AUTO_PER_DAY` 1-4 |
| `autopost.json` hỏng thì lặng lẽ mất lịch sử (đăng lại video cũ) | Giữ bản cũ `.bad`, dừng chờ người kiểm tra |
| `plan_voice`: đoạn sau bị đẩy qua mốc thì có thể đọc chậm lại / atempo < 0.5 làm hỏng job; đoạn TTS rỗng chia cho 0 | Không bao giờ chậm hơn tốc độ chung; đoạn rỗng giữ chỗ |

Thêm: dòng ghi nguồn tắt mặc định (`SOURCE_CREDIT=0`). Khởi động thật (chỉ-web) 2 lần: tự kiểm tra ffmpeg, đo tốc độ
dựng, các API mới, chặn kênh không phải Facebook, SIGTERM thoát gọn. Giọng: đọc thật bằng Hoài My 64 giây đầu video mì xào
bò trong log: tốc độ từng đoạn cũ 0.92-1.35x (20/29 đoạn "quá dài"), mới 1.10-1.21x (3/21).

## 🤖 Tự động đăng Fanpage; giọng Hoài My, đều tốc độ, ngắt câu tự nhiên

Log Botkeep 12/11: video 173s ra 720p, cả job 36.9 phút (render 1674s). Người dùng: "voice lúc nhanh lúc chậm và
ngắt câu chưa hợp lý"; muốn Hoài My (edge) làm mặc định, lỗi thì CapCut; và chế độ tự lấy video từ kênh Facebook,
tự đăng Fanpage giờ vàng 2 video/ngày.

| Thay đổi | Kiểm |
| --- | --- |
| Cả video đọc một tốc độ chung (phân vị 80% tốc độ cần, 1.0-1.12x), từng đoạn lệch ≤5% (≤10% nếu vẫn tràn sau khi AI rút gọn), không bao giờ làm chậm. Trước: mỗi đoạn 0.92x-1.35x | test |
| Gộp mẩu lời cụt ("Sau khi mình" + "luộc ... vớt ra", "Rồi" + câu sau) thành câu trọn ≤6s trước khi AI viết lại; giữ riêng từng món trong danh sách nguyên liệu; nguồn bóc lời không có dấu câu thì chỉ gộp mẩu 1-2 chữ | test trên đúng các mẩu trong log |
| `TTS_PROVIDER=edge` mặc định, Hoài My cho mọi chế độ; edge lỗi hẳn -> đoạn đó đọc bằng giọng nữ CapCut trong Cài đặt. CapCut "Hoai My"/"Nam Minh" gọi thật trả `TTSInvalidSpeaker` nên bỏ khỏi danh sách giọng | gọi thật CapCut |
| `autopost.py`: đọc tab Reels + Video của kênh nguồn (không cần đăng nhập, ~10 video/tab), chọn ngẫu nhiên video chưa dùng, bỏ video > 5 phút / không phải của chủ kênh; chỉ thêm job khi hàng đợi trống; làm sẵn cho khung giờ trong 36 giờ tới; đăng Reels (≤90s) hoặc video, **hẹn giờ phía Facebook**; giờ vàng 11:30 + 20:30 rồi học theo lượt xem sau 24 giờ; token lỗi thì dừng + báo admin | đọc thật 2 kênh (12 và 10 video, chủ kênh khớp); 11 test với máy chủ Graph API giả |
| Web: ô 🤖 Tự động đăng (trạng thái, lấy video ngay, thử token, chạy lại); console: `auto`, `auto_now`, `auto_resume`, `fb_test` | test |

## Máy chậm: tự ra 720p khi bản 1080p dựng quá lâu

Log Botkeep 16:17-16:28: video đùi gà 88s (nguồn 1080p) mất gần 30 phút. Bước nặng nhất là dựng hình 1080p.
Đo trên chính video đó, 30s, 1 lõi:

| Phần | Thời gian |
| --- | --- |
| Giải mã (AV1) | 3.4s |
| Cắt + scale lanczos | +2.8s |
| hqdn3d (khử nhiễu) | +8.6s |
| vibrance (tăng màu, phải đổi sang RGB) | +23.5s |
| unsharp (làm nét) | +8.8s |
| x264 veryfast 1080p | ~28s |
| **Dựng 1080p / 720p** | **75.4s / 37.6s** (720p nhanh gấp 2) |

Công thức màu đã duyệt giữ nguyên (thử thay vibrance bằng bảng Hald CLUT: chậm hơn, 53s). Thay vào đó:

| Thay đổi | Kiểm |
| --- | --- |
| `QUALITY=balanced` (mặc định): ước tính thời gian dựng 1080p theo tốc độ đo được của chính máy; quá `RENDER_BUDGET` (mặc định 600s) thì ra 720p và báo người dùng | test; chạy thật với tốc độ giả lập 13.6 giây/giây: video 60s ra 720p kèm lời nhắn |
| Tốc độ máy: đo nhanh 3 giây 1080p lúc khởi động (lần đầu), sau mỗi lần dựng thì cập nhật bằng số thật (`render_speed.json`) | test |
| `QUALITY=fast` luôn 720p (như chế độ 📸); `high` luôn 1080p | test |
| Hết mỗi job ghi một dòng tổng thời gian từng giai đoạn (tải, bóc lời, AI, đọc giọng, render...) | — |
| Lỗi tạm của Gemini khi AI viết lại: một dòng cảnh báo thay vì cả trang traceback | — |

## Giọng edge-tts lỗi làm hỏng cả job; đoạn giọng bị coi là "quá dài" oan

Log Botkeep 15:44: link chia sẻ Facebook đã tải được, nhưng job hỏng ở bước đọc giọng (`NoAudioReceived` của
edge-tts, giọng Nam Minh); các đoạn khác vẫn chạy tiếp sau khi job hỏng và ghi vào thư mục tạm đã xoá.

| Lỗi | Sửa | Đo / kiểm |
| --- | --- | --- |
| edge-tts trả `NoAudioReceived` ngẫu nhiên phía Microsoft, thử 3 lần chưa đủ | Thử tối đa 6 lần, chờ tăng dần + ngẫu nhiên; vẫn lỗi thì đoạn đó đọc bằng giọng CapCut cùng giới tính (rồi Piper nếu bật) thay vì hỏng job | Gọi thật 14 câu của job: Nam Minh lỗi 0-35% số lần tuỳ lúc, cùng câu gọi lại là được, không do câu chữ / tốc độ; test |
| Một đoạn đọc giọng lỗi thì các đoạn khác vẫn chạy (gọi TTS vô ích, `No such file or directory`) | `_gather_all`: một việc lỗi thì huỷ các việc còn lại; lỗi thiếu thư mục không thử lại | test |
| "Rút gọn 13 đoạn quá dài" | Độ dài đoạn giọng tính tới hết tiếng nói, không tính ~0.78s lặng edge-tts để ở cuối mọi file | 28 câu: tốc độ thật 3.9 từ/giây, tính cả khoảng lặng chỉ còn 3.1; test |
| Video 110s ở chế độ thường: lời báo bảo cắt ngắn rồi upload | Chỉ đúng nút «🎞 Video dài» / «✂️ Cắt thành phần» / «✨ Đoạn hay nhất» | test |

## Link chia sẻ Facebook, Whisper chép nhầm prompt

Log Botkeep (bản cũ, khởi động 14:43): `No suitable extractor found for URL https://www.facebook.com/share/r/...`.
Link Facebook bấm "Chia sẻ" giờ có dạng `facebook.com/share/r|v|p/...` (hoặc `fb.watch/...`): yt-dlp không nhận
dạng được, chỉ extractor "generic" mới đi theo chuyển hướng — mà generic bị tắt để chặn SSRF. Lỗi `text_align`
trong cùng log đã sửa ở bản trước (89e513b): cập nhật code là hết.

| Thay đổi | Kiểm |
| --- | --- |
| `core_video.resolve_url`: link chia sẻ Facebook được mở ra link reel/video thật trước khi đưa yt-dlp (header chuẩn của yt-dlp, mỗi bước chuyển hướng kiểm lại nền tảng + IP nội bộ, dừng ngay khi có link thật, không tải trang). Áp ở cả 4 lối tải | 2 link trong log → `facebook.com/reel/<id>/`, tải trọn 28s/15MB; test với máy chủ chuyển hướng cục bộ |
| Video cần đăng nhập / link hỏng / link trang báo lỗi rõ ràng (cookies, sao chép link của chính video) | test |
| Tiêu đề Facebook bỏ phần "2.6M views · 29K reactions \|" trước khi đưa AI / Whisper | test |
| Prompt Groq bỏ nhãn "Từ khóa:" (Whisper chép nguyên nhãn thành phụ đề ở đoạn chỉ có nhạc: "Đoạn 0 0.4s \| gốc: Từ khóa") | test |
| Bỏ đoạn Whisper "nghe" ra ở chỗ im lặng/nhạc (quy tắc no_speech_prob > 0.6 và avg_logprob < -1 của Whisper) và câu bịa quen thuộc ("Ghiền Mì Gõ", "Vietsub by"); lọc cả kết quả đã lưu cache | test |

Ghi chú Botkeep: máy cho **1.5 lõi** (CPU 150%). Tách giọng Kim_Vocal_2 ~148s/khúc nên bị bỏ qua (vượt ngân sách
180s): gõ `setup_offline` để có Spleeter (nhanh hơn ~30 lần) nếu cần tách giọng.

## Botkeep thật: ffmpeg 5.1, hiệu ứng trend, dựng nhanh hơn

Bài tự kiểm tra ffmpeg trên Botkeep cho biết máy dùng **ffmpeg 5.1 của Debian 12** (không phải bản static 8.0) và
bắt được lỗi `text_align` (chỉ có từ 6.1) -> tiêu đề mở đầu và chữ ảnh bìa hỏng: thay bằng mỗi dòng một drawtext căn
giữa. Job 📸 trên Botkeep: 14s 1080p, -14.0 LUFS, đúng; nhưng dựng mất ~4 phút.

| Thay đổi | Đo |
| --- | --- |
| Công thức hiệu ứng trend (10 công thức, trendfx.py), chọn theo kiểu nhạc, ngẫu nhiên thật, tránh công thức vừa dùng | Dựng thử đủ 10 công thức không lỗi; hai lần làm cùng ảnh + nhạc ra hai công thức khác nhau (test) |
| Một ảnh: chuyển động mạnh hơn (×1.7) | Video thật trên Botkeep với 1 ảnh nhìn gần như ảnh tĩnh |
| Dựng 2 khúc song song khi máy ≥ 1.4 lõi và RAM đủ | 2 lõi: 16.0s → 14.6s (1.68 → 1.86 lõi); x264 1080p chiếm ~75% thời gian |
| `QUALITY=fast` → 📸 ra 720p | 14s video: 16.2s → 8.3s |
| Log "Dựng hình …: dùng X lõi" | Để biết Botkeep có bóp CPU không |

## Sửa lỗi cài trên Botkeep: `No space left on device`

Pip đổ lỗi đầy ổ khi đang tải deno (42MB tải, 96MB cài) — gói nặng nhất, chỉ cần cho YouTube.
- Bỏ deno khỏi `requirements.txt`; lệnh console `setup_youtube` / `remove_youtube` cài/gỡ deno vào `tools/deno`
  (pip `--no-cache-dir`), bot tự đưa vào PATH. Chưa cài thì lỗi YouTube nói rõ cách cài, kiểm tra định kỳ bỏ qua
  YouTube (không báo động giả).
- `.config/pip/pip.conf`: tắt bộ nhớ đệm pip (HOME = thư mục bot trên Botkeep nên bộ nhớ đệm tính vào ổ).
- Đo cài sạch: 346MB, không bộ nhớ đệm (trước: ~440MB + 150–250MB bộ nhớ đệm + file tạm lúc tải).
- Lệnh console `clean` (xoá bộ nhớ đệm pip + cache + work/), `status` báo thêm `.cache`, `.local`; khởi động mà ổ còn
  < 400MB thì cảnh báo kèm cách dọn.
- Không hạ static-ffmpeg dù bản 3.0 kéo theo `twine` (~40MB thừa): bản cuối không kéo `twine` (2.8) tải ffmpeg 5.0,
  quá cũ cho các bộ lọc đang dùng.

## Kiểm tra trước khi merge

Cài sạch từ `requirements.txt` trên Python 3.11 và 3.12 (như CI): 176 test xanh mỗi bản, ruff sạch. Quét lịch sử
git: không có key/token, không có file nhạy cảm. Chạy thật bot (web) với job 📸 và 🎵 nhạc nền qua API như người
dùng. Tìm và sửa thêm:

| Lỗi | Sửa / đo |
| --- | --- |
| Tắt bot (SIGTERM) giữa job: job bị ghi "Đã hủy theo yêu cầu" + xoá file tải lên (không chạy lại được), worker bốc tiếp job sau, tiến trình không thoát (luồng đọc console kẹt) — có từ trước | Phân biệt bot tắt / người dùng huỷ; giữ job + file; console đọc stdin bằng luồng daemon. Đo: thoát sau 0.4s, khởi động lại thì job chạy lại và xong |
| 📸 RAM tăng theo số cảnh (60s nhạc nhanh: 2GB ở 1080p) | Dựng theo khúc ≤ 8 cảnh + ghép chép luồng: 540–585MB ở 1080p bất kể độ dài |
| 📸 Video dài hơn phần nhạc còn lại (đuôi im lặng) | Giới hạn theo nhạc + báo |
| Telegram: nút cũ biến luồng ảnh thành job video không link | Chặn, giữ ảnh |
| Nhạc TikTok lỗi giữa chừng để lại file dở bị đường dự phòng nhặt nhầm | Tải ra .part rồi mới đổi tên |
| Link media bên thứ ba chỉ kiểm link đầu, không kiểm chuyển hướng | Kiểm từng lần chuyển hướng (cả tải video tikwm) |
| Dọn ổ đĩa xoá ảnh/nhạc của job đang chờ | Giữ lại |
| Nhạc nền tắt khi tiếng gốc ngắn hơn hình | Đệm tiếng gốc tới hết video |
| Web: file gửi kèm không dùng tới bị bỏ lại | Xoá ngay |

## Đợt 4 — 📸 Ảnh + nhạc, nhạc nền / nhạc TikTok

| Thay đổi | Đo / kiểm |
| --- | --- |
| Chế độ 📸: 1–4 ảnh + nhạc → video theo nhịp (slideshow.py) | BPM đúng 8/8 bản nhạc thật có BPM công bố (trước khi thêm thử tỉ lệ 3:4 và nhịp chậm: 6/8 tuyệt đối); nhạc thử có drop ở giây 15.0 → bắt được 15.0; dựng 12–15s/720p trong 8–14 giây trên 1 lõi |
| Link video TikTok làm nhạc: lấy bản nhạc gốc qua tikwm | Thử thật: tải được sound mp3 của video mẫu; lỗi thì yt-dlp |
| 🎵 làm nhạc nền (giữ tiếng gốc) | Test: thời lượng video không đổi, tiếng gốc vẫn còn trong bản trộn |
| Web + Telegram cho cả hai | Test luồng album 5 ảnh (lấy 4) → nhạc → thời lượng; nhạc → nhạc nền → thời lượng; upload web 2 ảnh, 5 ảnh (từ chối), thiếu nhạc (từ chối) |

Sửa sau rà soát đợt 3 (commit riêng): render bản đã duyệt nghe lại lời gốc; đoạn hay không bám khung khoá; golden.py
giải mã mọi khung (2.3GB RAM) và dùng chung jobs.db; tiêu đề có '%' làm mất chữ trên ảnh bìa/tiêu đề mở đầu.

## Đợt 3 — 7 nâng cấp chất lượng

| Nâng cấp | Đo / kiểm |
| --- | --- |
| Từ điển bóc lời `ASR_VOCAB` (vocab.py): prompt cho Groq Whisper, sửa chính tả sau khi nghe, đưa vào lời nhắc AI | Groq lỗi khi kèm prompt thì gọi lại không kèm. Gemini transcribe trả 400 nếu dùng `custom_vocabulary` cùng mốc từng từ nên không dùng ở đó. Sửa chính tả chỉ cụm ≥2 âm tiết (tránh "đâu đó"→"đậu đỏ") |
| Karaoke khớp giọng CapCut: rải chữ trên khoảng có tiếng của giọng đã tạo | 105 từ edge-tts có mốc thật: lệch trung bình 271ms → 69ms (qua compose_voice + atempo 1.1: 61ms), 90% số từ < 124ms; STT CapCut 85ms và 7–11 giây/lần |
| Chuẩn hoá âm lượng hai lượt | Giọng thưa: một lượt -14.5/-15.3 LUFS, nền giữa câu -17.9 nhưng cuối video -24; hai lượt -14.1, nền -21.0/-20.7. Render không chậm hơn |
| Bộ video mẫu `golden.py` + lệnh console `golden` | Chạy thật trên 2 video tự tạo: report.md, ảnh bìa, ảnh 4 khung; so chuẩn theo ngưỡng |
| Thời gian từng giai đoạn trên web | Gom bước thành giai đoạn cố định; thêm bước "Gửi" để không tính vào render |
| Ảnh bìa tự động (cover.py) | Chấm điểm khung (nét, màu, sáng, vị trí), AI chọn trong 6 ứng viên; ~1 giây CPU, chạy song song render; thumbnail Telegram 180x320 |
| ✨ Đoạn hay (highlights.py) | AI chấm điểm lời + ảnh, ≤3 đoạn 30–88.5s, ranh giới về khoảng lặng/chuyển cảnh; chạy thật 150s nguồn → 2 đoạn 45s + 42s kèm ảnh bìa |

Không đổi chất lượng hình: chuỗi lọc video được tách thành `core_video.look_chain` (dùng chung với ảnh bìa), so chuỗi
lọc trước/sau giống hệt từng ký tự.

## Tăng tốc không giảm chất lượng (đo trên 1 lõi, video 60s 1080p chế độ nấu ăn)

| Thay đổi | Kết quả đo |
| --- | --- |
| Làm ấm màu bằng bảng tra 1 chiều `lutrgb` thay cho `colortemperature` (công thức của FFmpeg với pl=0 chỉ là nhân hằng số từng kênh) | Ảnh trước mã hoá: SSIM 0.99987, PSNR 55 dB so với cách cũ. Render 20s: 57.0s → 45.9s (−19.5%); cả job 60s: 176s → 144s (−18%) |
| Tách giọng gốc bắt đầu ngay khi biết đoạn có lời, chạy trong lúc chờ AI viết kịch bản (CPU đang rảnh) | Tiết kiệm đúng bằng thời gian chờ AI (thường 5–20s) ở mỗi video nấu ăn có tách giọng |

Đã thử và không dùng: bảng màu 3D (Hald CLUT) cho cả công thức màu — chậm hơn 34%; lọc màu/khử nhiễu trước khi phóng
nhẹ 1036→1080 — nhanh hơn 5% nhưng ảnh khác thấy được (SSIM 0.9925, PSNR 43 dB); bỏ bộ lọc khử khối khi giải mã để
phân tích hình — chỉ nhanh 1s/phút video.

Đo cả job 60s 1080p (giả lập phần mạng): tải/nhận 0.2s, bóc lời + phân tích hình 8.6s, đọc giọng 1s, render 133.6s.
Render chiếm 93%: trong đó lọc hình ~70% (vibrance, hqdn3d, unsharp là nặng nhất), mã hoá x264 ~25%.

## Chưa làm (để lại, có lý do)

| Việc | Lý do |
| --- | --- |
| pydantic-settings | `config.py` đã kiểm kiểu mọi khoá có giá trị cố định; thêm thư viện không đem lại gì thêm |
| HTMX | Đã có Server-Sent Events; HTMX chỉ đổi cách viết giao diện, không thêm chức năng |
| Worker render trên VPS | Cần máy thứ hai để thử (xem bảng Giai đoạn 4) |
