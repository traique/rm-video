"""Dàn nhân vật: mỗi tệp một nhân vật, `build(view, res, ink)` trả `rig.Character` với bộ phận đã vẽ và cache.
view: «front» / «three_quarter» / «side» (prompt 5.3: turnaround 3 góc); res: vẽ ở res× cho cận cảnh (bộ phận sắc khi
máy zoom); ink: độ dày mực ở hệ thế giới (cận cảnh dùng mỏng hơn để trên màn hình vẫn 3–5 px)."""
from __future__ import annotations

VIEWS = {"front": 0.0, "three_quarter": 0.5, "side": 1.0}
FACES = ("neutral", "blink", "angry", "smile", "surprised")
