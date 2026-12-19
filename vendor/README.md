# vendor/ — file chạy đóng kèm

`vieneu-0.1.2-617999f-linux-x86_64.xz` là file chạy `vieneu` (CLI của
[VieNeu-TTS-Rust](https://github.com/vuisme/VieNeu-TTS-Rust), Apache-2.0, giấy phép ở `VieNeu-TTS-Rust-LICENSE.txt`), nén xz.

- Biên dịch từ commit `617999fdecdeca3f331b3c804c74e8a6ba2a7558`, không sửa mã, nhắm glibc 2.28 (bản phát hành của dự án
  gốc đòi glibc 2.43). Cách dựng lại: `scripts/build_vieneu.sh`.
- Lệnh console `setup_vieneu` tải file này từ nhánh chính rồi kiểm SHA-256 ghim trong `vieneu_local.py`. Thư mục này
  không nằm trong zip Botkeep (zip chỉ được 4 MB).
- Model, từ điển phiên âm và ONNX Runtime không lưu ở đây: `setup_vieneu` tải thẳng từ HuggingFace / GitHub của các dự
  án gốc, cũng kiểm SHA-256.

Đổi file thì đổi tên theo phiên bản + commit mới (giữ file cũ một thời gian: bot bản cũ vẫn tải theo tên cũ).
