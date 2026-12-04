"""1.18.1 (job #50, 04/12): phiên Kaggle của kênh hoạt hình chỉ cài kokoro + soundfile (kaggle_worker.PIP_CEL), không có
yt_dlp / edge_tts. kaggle_job.run_one nạp core_video (-> rmvideo.media.fetch -> yt_dlp) TRƯỚC khi rẽ sang nhánh cel nên
job chết ngay «No module named 'yt_dlp'» sau 6 phút chờ máy. Chạy run_one kind=cel trong tiến trình riêng, chặn các gói
phiên cel không cài."""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = r"""
import asyncio, json, sys
BLOCK = ("yt_dlp", "edge_tts", "core_video", "kokoro")          # kokoro: engine «silent» không được nạp
class _Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCK:
            raise ModuleNotFoundError(f"No module named '{name}' (phiên cel không cài)")
        return None
sys.meta_path.insert(0, _Block())
sys.path.insert(0, sys.argv[1])
import kaggle_job
from rmvideo.cel import story
spec = {"kind": "cel", "story": story.example_story(), "preview": {"fps": 6, "shots": 2}, "tts": "silent", "procs": 1}
res = asyncio.run(kaggle_job.run_one(spec, sys.argv[2]))
assert res.get("kind") == "cel" and res.get("video"), res
bad = [m for m in sys.modules if m.split(".")[0] in BLOCK]
assert not bad, bad
print("ok", json.dumps(res.get("qa")))
"""


def test_cel_job_runs_without_packages_the_cel_kernel_does_not_install(tmp_path):
    import kaggle_worker
    assert "yt-dlp" not in kaggle_worker.PIP_CEL and "edge-tts" not in kaggle_worker.PIP_CEL   # đúng giả thiết của test
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-I", "-c", SCRIPT, ROOT, str(tmp_path / "job")], cwd=str(tmp_path),
                       capture_output=True, text=True, env=env, timeout=240)
    assert r.returncode == 0 and "ok" in r.stdout, (r.stdout[-1500:], r.stderr[-3000:])


# 1.18.2 (job #51, 04/12): Kaggle đã lên Python 3.13 mà kokoro / misaki >= 0.8 khai báo Python < 3.13. «pip install kokoro»
# lùi về kokoro 0.7.x (ghim numpy==1.26.4, spacy cũ phải biên dịch) -> «Failed to build 'spacy'», job chết «No module named
# 'kokoro'» sau 5 phút, lý do thật chỉ có trong log Kaggle.
KOKORO_DEPS = ("loguru", "huggingface_hub", "transformers")                                    # kokoro 0.9.4 (torch, numpy có sẵn)
MISAKI_EN_DEPS = ("addict", "regex", "espeakng-loader", "num2words", "phonemizer-fork", "spacy")   # misaki[en] 0.9.4


def test_cel_pip_installs_the_kokoro_that_runs_on_python_313():
    import kaggle_worker
    pip = kaggle_worker.PIP_CEL
    first, _, rest = pip.partition("&&")
    assert "--ignore-requires-python" in first and "--no-deps" in first
    assert "kokoro==0.9.4" in first and "misaki==0.9.4" in first
    assert "--ignore-requires-python" not in rest                     # gói phụ thuộc: pip vẫn chọn bản hợp Python
    for dep in (*KOKORO_DEPS, *MISAKI_EN_DEPS, "soundfile"):
        assert f" {dep}" in rest, dep
    assert kaggle_worker.pip_for({"kind": "cel"}) == pip


def _pip_err_seen(monkeypatch, cmd: str) -> str:
    """Chạy đoạn notebook từ lệnh pip tới trước khi nạp kaggle_job, với lệnh pip = cmd; trả RM_PIP_ERR mà job sẽ thấy."""
    import kaggle_worker
    monkeypatch.setattr(kaggle_worker, "pip_for", lambda spec: cmd)
    monkeypatch.setattr(kaggle_worker, "bundle_b64", lambda spec: "")
    text = kaggle_worker.kernel_text({"kind": "cel"})
    part = text[text.index("r = subprocess.run("):text.index("sys.path.insert(0, APP)")]
    probe = "import subprocess\n" + part + "print('PIPERR=' + os.environ['RM_PIP_ERR'].strip())"
    r = subprocess.run([sys.executable, "-I", "-c", probe], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout.split("PIPERR=", 1)[1].strip()


def test_kernel_keeps_the_pip_error_for_the_job(monkeypatch):
    fail = "echo 'ERROR: Failed to build spacy' >&2; exit 1"
    assert _pip_err_seen(monkeypatch, fail) == "ERROR: Failed to build spacy"
    assert _pip_err_seen(monkeypatch, "echo 'WARNING: chỉ cảnh báo' >&2; true") == ""      # pip xanh: không có lỗi


def test_kokoro_missing_names_the_pip_failure(tmp_path, monkeypatch):
    from rmvideo.cel import job, story

    def no_kokoro(*a, **k):
        raise ModuleNotFoundError("No module named 'kokoro'")
    monkeypatch.setattr(job.tts, "synth_lines", no_kokoro)
    monkeypatch.setenv("RM_PIP_ERR", "  note: This error originates from a subprocess\n"
                                     "ERROR: Failed to build 'spacy' when installing build dependencies for spacy\n")
    res = job.run_sync({"kind": "cel", "story": story.example_story(), "tts": "kokoro"}, str(tmp_path))
    assert not res["ok"] and "No module named 'kokoro'" in res["error"]
    assert "Failed to build 'spacy'" in res["error"]
    monkeypatch.setenv("RM_PIP_ERR", "")                                 # pip xanh: chỉ báo lỗi gốc
    res = job.run_sync({"kind": "cel", "story": story.example_story(), "tts": "kokoro"}, str(tmp_path))
    assert res["error"] == "Kokoro lỗi: No module named 'kokoro'"
