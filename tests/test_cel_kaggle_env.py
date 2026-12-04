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
