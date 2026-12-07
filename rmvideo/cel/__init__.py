"""🎞 Hoạt hình cel vẽ hoàn toàn bằng code (1.15.0, bản dựng thử C0 — docs/KE_HOACH_HOAT_HINH_CEL.md).

Không model ảnh, không SVG, không ảnh tải về: nhân vật là rig (bộ phận + điểm xoay) vẽ bằng polygon qua hàm mực `ink`
(Pillow 3× rồi thu về), bối cảnh 3 lớp parallax, máy quay đẩy / trôi / lia nhanh, hậu kỳ 9 bước NumPy, phụ đề vẽ thẳng,
khung thô pipe vào ffmpeg. Chạy được ở bất cứ đâu có Pillow + NumPy + ffmpeg (Kaggle CPU là đích).

Hằng số mỹ thuật lấy nguyên từ «Prompt đạo diễn hoạt hình cel (bản chuẩn)» (phụ lục A của kế hoạch)."""
from __future__ import annotations

W, H = 1080, 1920          # khung xuất (dọc 9:16)
FPS = 30
SS = 3                     # vẽ ở 3× rồi thu về (khử răng cưa cho nét mực); mục 1 của kế hoạch: không dựng cả khung ở 2×

# Mực (prompt 5.1)
INK = (23, 11, 8)          # #170b08
INK_SOFT = (77, 20, 10)    # #4d140a — nếp nhăn, tóc, vân
INK_W = 4.0                # 3–5 px ở khung 1080

# Bảng màu cơ sở (prompt 5.2): 1 lam, 1 da, 1 sáng lót, 2 nhấn; mỗi màu tối đa 2 bậc sáng / tối
PALETTE = {
    "blue": (47, 93, 138),         # #2f5d8a
    "blue_dark": (30, 61, 92),
    "blue_light": (112, 150, 190),
    "skin": (242, 201, 160),       # #f2c9a0
    "skin_dark": (217, 166, 124),
    "skin_light": (250, 226, 200),
    "cream": (246, 236, 216),      # #f6ecd8 — nền lót, cổ áo, giấy
    "cream_dark": (214, 196, 166),
    "red": (201, 65, 43),          # #c9412b
    "red_dark": (140, 40, 28),
    "yellow": (232, 182, 58),      # #e8b63a
    "yellow_dark": (170, 125, 30),
    "hair": (58, 31, 18),          # tóc: bậc tối của mực nâu
    "hair_light": (92, 54, 32),
    # màu riêng của dàn nhân vật (C1): mỗi người một màu nhận diện, vẫn tô phẳng + 2 bậc
    "pink": (226, 120, 150), "pink_dark": (168, 78, 110),        # Brenda
    "gray": (128, 132, 140), "gray_dark": (84, 88, 98),          # Sam
    "silver": (196, 192, 186), "silver_light": (228, 224, 216),  # Haskett (tóc)
    "blond": (206, 158, 62), "blond_light": (236, 200, 110),    # Brenda (tóc)
    "black": (44, 28, 24), "black_light": (90, 66, 60),          # Maya / Sam (tóc)
    "slate": (70, 64, 78), "slate_dark": (46, 42, 52),           # Sam (quần)
}

# Giao diện (prompt 7)
SUB_FILL = (255, 226, 26)  # #ffe21a
SUB_STROKE = INK
SUB_STROKE_W = 6
SUB_SHADOW = 3
SUB_BOTTOM = 500           # mép dưới chữ cách đáy khung. 1.19.0: 380 -> 500 (đáy chữ ~1420 px, ~74 % chiều cao): ở 380 dòng
                           # chữ nằm sát / dưới tên kênh + tiêu đề mà Shorts phủ lên đáy khung trên nhiều điện thoại
SUB_MARGIN = 90
SUB_SIZE = 80              # 72–88 px
SUB_FADE = 3               # khung vào / ra
SUB_MIN, SUB_MAX = 1.1, 2.5
SUB_WORDS_EN = 3

# Hậu kỳ (prompt 9.4)
BLACK_LIFT = (26, 15, 11)  # #1a0f0b
