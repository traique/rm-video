#!/usr/bin/env bash
# Biên dịch lại file chạy `vieneu` mà lệnh setup_vieneu tải về (vendor/vieneu-<bản>-<commit>-linux-x86_64.xz).
#
# Vì sao tự biên dịch: bản phát hành Linux của https://github.com/vuisme/VieNeu-TTS-Rust dựng trên ubuntu-latest nên đòi
# glibc 2.43 — không chạy được trên Ubuntu 24.04 (2.39) hay Debian 12 (2.36). Ở đây dựng bằng cargo-zigbuild nhắm glibc
# 2.28 (bằng mức ONNX Runtime 1.31.1 cần), từ ĐÚNG commit ghim trong vieneu_local.BIN_COMMIT, không sửa dòng mã nào.
#
# Dùng:  scripts/build_vieneu.sh [thư_mục_làm_việc]
# Cần: rustup (cargo), python3 + pip, xz. Xong thì in SHA-256 để chép vào vieneu_local.py (BIN_XZ_SHA256, BIN_SHA256,
# BIN_SIZE). Bản dựng lại có thể khác từng byte với bản đang lưu (phiên bản rustc / zig khác nhau): đổi file thì đổi cả ba
# số, tests/test_v1220.py kiểm chúng khớp file trong vendor/.
# Bản đang lưu: rustc 1.97.0, zig 0.17.1 (pip ziglang), cargo-zigbuild từ pip, dựng 19/12/2026.
set -euo pipefail

COMMIT=617999fdecdeca3f331b3c804c74e8a6ba2a7558
VERSION=0.1.2
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${1:-$(mktemp -d)}"

python3 -m pip install -q ziglang cargo-zigbuild
[ -d "$WORK/src/.git" ] || git clone https://github.com/vuisme/VieNeu-TTS-Rust "$WORK/src"
git -C "$WORK/src" fetch -q origin "$COMMIT" || true
git -C "$WORK/src" checkout -q "$COMMIT"
(cd "$WORK/src" && cargo zigbuild --release --locked -p vieneu-cli --target x86_64-unknown-linux-gnu.2.28)

BIN="$WORK/src/target/x86_64-unknown-linux-gnu/release/vieneu"
OUT="$ROOT/vendor/vieneu-$VERSION-${COMMIT:0:7}-linux-x86_64.xz"
mkdir -p "$ROOT/vendor"
xz -9e -T1 -c "$BIN" > "$OUT"
cp "$WORK/src/LICENSE" "$ROOT/vendor/VieNeu-TTS-Rust-LICENSE.txt"
echo "glibc cần: $(objdump -T "$BIN" | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1)"
echo "BIN_XZ_SHA256 = $(sha256sum "$OUT" | cut -d' ' -f1)"
echo "BIN_SHA256    = $(sha256sum "$BIN" | cut -d' ' -f1)"
echo "BIN_SIZE      = $(stat -c %s "$BIN")"
