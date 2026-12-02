"""📚 Video học từ sách giáo khoa (1.14.0, docs/KE_HOACH_SGK_VIDEO.md).

Botkeep: PDF sách (PyMuPDF cắt bài, render trang) -> Gemini đọc ảnh trang thành «bộ sự kiện bài học» (lesson.json, cache)
-> Gemini viết kịch bản theo KHO MẪU CẢNH (mỗi cảnh = mẫu + dữ liệu + lời + trang nguồn) -> bộ kiểm bám sách bằng mã
(ground.py) -> gửi Kaggle. Kaggle (rmvideo/edu/job.py): VieNeu đọc, FLUX vẽ ảnh minh hoạ, Chromium (Playwright) chụp từng
khung của mẫu HTML theo thời gian xác định (scene.html: setup(data) + seek(t)), FFmpeg ghép khung + giọng + phụ đề + nhạc."""
