"""1.16.1: Botkeep KHÔNG cài Pillow (ổ 2GB; chỉ Kaggle dựng hình mới cần). 1.16.0 lỡ để `import cel_auto` kéo
rmvideo.cel.story -> camera -> rig -> `from PIL import Image` ở đầu tệp: bot chết ngay lúc khởi động
(ModuleNotFoundError: No module named 'PIL'). CI có cài Pillow nên không thấy. Test này chạy tiến trình riêng CHẶN PIL:
mọi module bot nạp lúc chạy + đường viết / kiểm truyện cel phải chạy được."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NO_PILLOW = r"""
import asyncio, importlib, json, sys
class _Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] == "PIL":
            raise ModuleNotFoundError("No module named 'PIL' (giả lập Botkeep)")
sys.meta_path.insert(0, _Block())
sys.modules.pop("PIL", None)
sys.path.insert(0, sys.argv[1])
# main.py + các module main() nạp trễ lúc khởi động + nơi gọi cel theo yêu cầu (lệnh, web, flow)
for m in ("main", "autopost", "kids_auto", "cel_auto", "rmvideo.app.youtube", "rmvideo.app.yt_insights",
          "rmvideo.app.tiktok_kit", "rmvideo.app.tiktok", "potoken_setup", "rmvideo.app.flow.cel",
          "rmvideo.app.flow.dispatch", "rmvideo.app.commands", "rmvideo.interfaces.web.routes_cel", "kaggle_worker"):
    importlib.import_module(m)
from rmvideo.cel import sets, story
for name in sets.SETS:
    assert sets.info(name).marks, name
assert story.schema() and story.cast_text() and story.sets_text() and story.stand_poses()
ex = story.example_story()
assert story.problems(ex) == [], story.problems(ex)
assert story.prompt_for(story.brief_for([], bonus=lambda d: 0.0), [], ["hint"])
brief = dict(story.brief_for([], door=ex["door"]), narrator=ex["narrator"], villain=ex["villain"])   # đề khớp truyện mẫu
async def fake_ask(prompt, models, log, *a, **kw):        # viết lời, biên tập, dựng cảnh (1.18.0)
    return json.dumps(ex)
story._ask = fake_ask
st = asyncio.run(story.write(brief, log=lambda s: None))
assert st["est_secs"] > 0 and st["shots"] and story.problems(st) == []
import cel_auto
cel_auto.status_text()
assert "PIL" not in sys.modules
print("ok")
"""


def test_bot_side_runs_without_pillow(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-I", "-c", NO_PILLOW, ROOT], cwd=str(tmp_path), capture_output=True, text=True,
                       env=env, timeout=180)
    assert r.returncode == 0 and r.stdout.strip().endswith("ok"), (r.stdout[-1000:], r.stderr[-3000:])
