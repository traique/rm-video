"""Lời nhắc cho model chữ (llama.cpp trên Kaggle) và cách ghép prompt ảnh từ character bible — thuần chuỗi.

Model KHÔNG được đụng khối mô tả nhân vật và khối phong cách của prompt ảnh: model chỉ viết `action_en` (hành động trong
hình, 1-2 nhân vật); mã ghép [nhân vật nguyên văn từ bible] + [hành động] + [bối cảnh + thế giới] + [phong cách cố định].
Đó là cách rẻ nhất để 8 ảnh cùng một chất và nhân vật đỡ đổi dáng."""
from __future__ import annotations

import re

from rmvideo.kids import story as story_mod

# Ngắn gọn: T5 của FLUX chỉ đọc 256 token; prompt 2 nhân vật + bối cảnh dài dễ bị cắt mất phần cuối (đo thật 18/11).
STYLE_EN = ("Pixar style 3D animation, cute children's storybook, soft rounded shapes, big expressive eyes, bright cheerful "
            "colors, soft warm light, vertical 9:16, no text")
# 19/11: nhân vật mỗi cảnh một kích cỡ (sóc to gấp đôi thỏ, thỏ mặt dài như người lớn) -> khoá tỉ lệ: tất cả cùng chiều cao,
# dáng bé con (đầu tròn to, má phúng phính, thân ngắn)
PROPORTION_EN = "All friends are small kid-sized and the same height: big round head, chubby cheeks, short body, standing on two legs"
# 20/11 (job 1: Gấu ôm HAI Thỏ, cảnh kết thêm một gấu con): câu tỉ lệ nói theo đúng số bạn — «All friends» ở cảnh 1 bạn gợi ý
# vẽ thêm bạn; nhắc lại «chỉ một bản» ngay sau số bạn thay vì chỉ có «no other animals» ở cuối prompt (T5 đọc nhẹ phần cuối)
# 22/11 (job 8): chữ «toddler» làm FLUX vẽ tã / quần lót trắng cho cả thỏ lẫn gấu -> «small kid-sized»
PROPORTION_ONE_EN = "The character is small kid-sized: big round head, chubby cheeks, short body, standing on two legs"
PROPORTION_TWO_EN = "Both friends are small kid-sized and the same height: big round head, chubby cheeks, short body, standing on two legs"
# thứ FLUX không vẽ được mà vẽ bừa: job 8 (22/11) «a huge black shadow falls over the flowers» -> khối tròn đen lơ lửng sau
# lưng Thỏ. Vế câu có các chữ này bị bỏ khỏi hành động (visible_action); còn lại quá ngắn thì dùng hành động dự phòng.
UNDRAWABLE_EN = re.compile(r"\b(shadows?|silhouettes?|darkness|dark shapes?|sounds?|noises?|voices?|echo(?:es)?|smells?|"
                           r"scents?|wind|breeze|invisible|ghosts?|monsters?|thunder)\b", re.IGNORECASE)
# nói khẳng định (FLUX schnell không có prompt âm; chữ «copies» trong prompt lại gợi ra bản sao)
ONLY_EN = {1: "alone", 2: "each appearing only once"}
# từ dạy là vật / thiên nhiên mà câu dạy gọi «mặt trời đó» -> vật phải có trong hình (job 1 cảnh 1: dạy «sun», hình không có
# mặt trời); con vật không ép (bộ kiểm ảnh sẽ đếm nhầm là đầu nhân vật thừa)
SHOW_GROUPS = {"thing", "nature"}
SKY_WORDS = {"sun", "moon", "star", "rainbow", "cloud"}
# Hành động dự phòng theo vai của cảnh khi model không viết action_en bằng tiếng Anh (đo thật: viết tiếng Việt)
FALLBACK_ACTIONS_EN = ("looking around curiously", "playing together happily", "arguing, upset faces",
                       "sad and looking down", "a friend comforting the other, talking gently",
                       "helping each other, smiling", "hugging and making up, happy",
                       "all friends laughing and playing together")

SOUTH_VI = ("ba, má, trái banh, cái nón, cây dù, đôi vớ, chén, muỗng, dĩa, té, coi, mắc cỡ, tụi mình, mấy bạn, nha, hen, "
            "dễ thương, ngộ ghê")
NORTH_VI = "bố, quả bóng, cái mũ, cái ô, bít tất, bát, thìa, ngã, xem, xấu hổ, ạ, nhé, các cậu, tớ"


EXAMPLE_HOOK = ("Ôi, con diều cứ rớt hoài, Sóc Nhỏ phải làm sao đây?", "DIỀU RỚT HOÀI!")
EXAMPLE_ANSWER = ("Gấu Nâu cầm diều", 6)    # 1.8.0: đáp án câu móc + cảnh lộ đáp án của truyện mẫu
EXAMPLE_PROP = "con diều"       # ví dụ chỉ ghi tiếng Việt: KHÔNG đưa từ tiếng Anh trong kho (kite, candy, box…) vào lời nhắc
# Ánh sáng theo lời kể (đo thật mẫu 32: «trời sắp tối» mà ảnh nắng trưa; FLUX bỏ qua «as evening approaches» nhẹ nhàng)
LIGHTING_VI = (
    (r"sắp tối|chiều tà|hoàng hôn|mặt trời lặn|xế chiều|chiều muộn|nắng chiều|chạng vạng",
     "golden hour sunset light, orange and pink sky, long soft shadows"),
    (r"ban đêm|nửa đêm|trời tối|tối om|tối mịt|tối thui|ánh trăng|trăng|sao lấp lánh|đom đóm",
     "night scene, moonlight, starry dark blue sky, warm lamp glow"),
    (r"sáng sớm|bình minh|mặt trời mọc|sương sớm|tinh mơ", "early morning light, soft sunrise glow, dewy grass"),
    (r"mưa|sấm|ướt sũng|mây đen", "rainy weather, grey cloudy sky, raindrops, puddles"),
)
# Cảm xúc theo lời kể (lấy cụm xuất hiện SAU CÙNG trong cảnh: ảnh đứng yên suốt cảnh nên theo trạng thái cuối); mẫu 32:
# «vấp té» mà Thỏ cười bay giữa trời, «tai cụp xuống» mà tai dựng
EMOTION_VI = (
    (r"buồn thiu|buồn|rưng rưng|khóc|nước mắt|rũ xuống|cụp xuống|thút thít|tủi thân|xụ mặt",
     "sad face, teary eyes, drooping ears, slumped shoulders"),
    (r"giật mình|hết hồn|hoảng|hốt hoảng|sợ|run cầm cập|ngạc nhiên|tròn mắt|há hốc", "startled face, wide eyes, mouth open"),
    (r"vấp té|té nhào|té lăn|té|ngã|trượt chân", "tripping and falling down, tumbling on the ground, surprised face"),
    (r"giận|bực|cau mày|hừ|phụng phịu|dỗi", "angry pout, furrowed brows, puffed cheeks"),
    (r"cười|reo|vui|nhảy tưng tưng|hí hửng|khoái chí|thích thú", "happy laughing face"),
)
# góc máy đổi theo cảnh (phản hồi 21/11: 8 ảnh đều nhân vật đứng giữa nhìn thẳng, xem chán): cụm phụ, thiếu chỗ thì bỏ trước
SHOTS_EN = ("dynamic low angle shot", "medium shot", "close-up on the faces", "wide shot", "medium shot from the side",
            "close-up on the faces", "medium shot", "wide shot")
PROMPT_WORDS_MAX = 165      # T5 của FLUX cắt ở 256 token (~1,4 token/từ): quá thì bỏ bớt cụm phụ (cảm xúc trước, rồi ánh sáng)
EXAMPLE = [
    # truyện mẫu (viết tay theo sách tranh hay: câu ngắn có từ nối, tiếng động, điệp khúc có nhịp, thất bại hài, hỏi bé giữa
    # truyện, cảm xúc qua hành động, nét riêng nhân vật, kết vòng lại mở đầu; «nha» chỉ 1 lần); CHỈ để model học giọng kể
    # — bộ kiểm chặn khi chép lại ≥ 2 câu. 1.7.0: rút còn ~105 chữ theo video 45-60 giây (trước ~220 chữ, model viết dài theo)
    ("Bịch! Con diều đỏ lại rớt. Sóc Nhỏ hỏi: «Hả? Sao diều không bay?»",
     ["little_squirrel"], "Little Squirrel looking at a red kite fallen on green grass, puzzled"),
    ("Sóc Nhỏ giơ diều thật cao rồi reo: «Chạy, chạy, chạy nào!»",
     ["little_squirrel"], "Little Squirrel holding a red kite up high and starting to run"),
    ("Vù! Diều rớt trúng bụng Gấu Nâu đang ngủ. Bé đoán xem Gấu Nâu có giật mình không?",
     ["little_squirrel", "brown_bear"], "A red kite landing on Brown Bear sleeping under a tree, Little Squirrel surprised"),
    ("Sóc Nhỏ lại chạy: «Chạy, chạy, chạy nào!» Bịch! Diều rớt vào bụi hoa.",
     ["little_squirrel"], "Little Squirrel running fast pulling a kite string, a kite stuck in yellow flowers"),
    ("Sóc Nhỏ ngồi bệt xuống cỏ, đuôi rũ xuống đất.",
     ["little_squirrel"], "Little Squirrel sitting on the grass, sad, a red kite beside"),
    ("Gấu Nâu nói: «Ừm… mình cầm diều, bạn chạy nha.» Vù… diều bay thật cao!",
     ["brown_bear", "little_squirrel"], "Brown Bear holding a red kite high, Little Squirrel running with the string"),
    ("Gấu Nâu cười hề hề: «Chưa được thì mình đổi cách.»",
     ["brown_bear", "little_squirrel"], "Brown Bear smiling and talking to Little Squirrel"),
    ("Diều đỏ bay giữa trời xanh. Sóc Nhỏ reo: «Hả? Bay cao thiệt rồi!»",
     ["little_squirrel", "brown_bear"], "Little Squirrel and Brown Bear looking up at a red kite flying in the blue sky"),
]


def example_sentences() -> list[str]:
    """Các câu ≥ 5 chữ của truyện mẫu (để bộ kiểm bắt chép mẫu)."""
    import re
    out = []
    for text, _, _ in EXAMPLE:
        for sent in re.split(r"[.!?…]+", text):
            sent = sent.strip(" «»\"")
            if len(sent.split()) >= 5 and sent not in out:        # điệp khúc lặp 3 lần chỉ tính một
                out.append(sent)
    return out


def _example_block() -> str:
    return (f"  hook: {EXAMPLE_HOOK[0]} · hook_text: {EXAMPLE_HOOK[1]} · answer_vi: {EXAMPLE_ANSWER[0]} · reveal_scene: "
            f"{EXAMPLE_ANSWER[1]} · prop_vi: {EXAMPLE_PROP}\n"
            + "\n".join(f"  Cảnh {i}: {t}\n    characters: {c} · action_en: {a}" for i, (t, c, a) in enumerate(EXAMPLE, 1)))


def system_prompt(channel: dict) -> str:
    return (f"Bạn là người kể chuyện của kênh «{channel.get('name', 'Kể Bé Nghe')}» cho bé 3-6 tuổi, giọng miền Nam Việt "
            "Nam: ấm, vui, chậm rãi, kể như cô giáo mầm non kể cho cả lớp nghe. Lời kể TRÔI CHẢY như kể miệng: câu 5-14 chữ, "
            "nối nhau bằng từ nối (thế là, rồi, nhưng mà, bỗng, lúc đó), không viết cụt lủn kiểu 2-3 chữ một câu; từ quen thuộc "
            "với bé, có tiếng động, có câu điệp khúc lặp lại, nhiều lời thoại. Lời thoại LUÔN đặt trong «…» và có tên người nói "
            "ngay trước ngoặc (Gấu Nâu nói: «…», Sóc Nhỏ reo: «…») — mỗi nhân vật được đọc bằng giọng riêng. Nhân vật xưng "
            f"«mình», gọi nhau «bạn» hoặc tên. Dùng từ miền Nam: {SOUTH_VI}. KHÔNG dùng từ miền Bắc: {NORTH_VI}. "
            "Không bạo lực, không đáng sợ, không ai bị phạt; người lớn (nếu có) luôn dịu dàng. "
            "Viết THUẦN tiếng Việt, không một chữ tiếng Anh. Chỉ trả lời bằng JSON đúng schema, không giải thích thêm.")


def user_prompt(brief: dict, data: dict, feedback: list[str] | None = None, previous: dict | None = None) -> str:
    """Lời nhắc viết truyện. 1.4.1 (phản hồi 21/11: «chưa gây cấn, na ná nhau», «ép khung có cứng nhắc không»): KHÔNG còn
    quy định từng cảnh làm gì. Truyện viết theo Ý TRUYỆN đã chọn (rmvideo/kids/pitch.py; không có thì ý gợi ý một câu của
    khung), chỉ giữ bộ xương (cảnh 1 có chuyện ngay, leo thang, gần cuối xoay chiều / bất ngờ, cảnh 8 kết) và các giới hạn
    kỹ thuật (8 cảnh, 1-2 bạn mỗi hình, số chữ, thuần Việt, action_en tiếng Anh, đồ vật chính)."""
    chars = data["characters"]
    main = chars[brief["main"]]
    lesson = story_mod.by_id(data["lessons"], brief["lesson"])
    setting = story_mod.by_id(data["settings"], brief["setting"])
    conflict = story_mod.by_id(data["conflicts"], brief["conflict"])
    cast = story_mod.cast_text(chars)
    must = ", ".join(f"«{w['vi']}»" for w in story_mod.must_mention(brief, data))   # KHÔNG đưa tiếng Anh cho model
    plot = story_mod.by_id(data.get("plots") or [], brief.get("plot") or "")
    pitch = brief.get("pitch") or {}
    keys = ", ".join(chars)
    names_en = ", ".join(c["name_en"] for c in chars.values())
    text = (f"Viết một truyện kể cho bé 3-6 tuổi, xảy ra ở {data['world']['name']}, nơi bốn bạn nhỏ sống cùng nhau.\n"
            f"HỒ SƠ bốn bạn (truyện phải đúng người: rắc rối nảy ra từ tính cách, mỗi bạn hành động và nói theo kiểu của mình; "
            f"thói quen là việc LÀM, không phải tiếng kêu; KHÔNG bịa câu cửa miệng):\n{cast}\n"
            f"Nhân vật chính hôm nay: {main['name_vi']}. Bối cảnh: {setting['vi']}.\n")
    if pitch.get("premise"):
        text += (f"Ý TRUYỆN đã chọn (giữ đúng ý này; diễn biến từng cảnh do bạn quyết): «{pitch.get('title', '')}» — "
                 f"{pitch['premise']}\n")
        if pitch.get("things"):        # 1.4.2 (job 12-13): ý không định trước đồ vật -> 4 lượt liền «mới nhắc tới 2»
            text += ("Ý này dùng: " + ", ".join(f"«{t}»" for t in pitch["things"])
                     + " — giữ đủ các thứ đó trong lời kể, viết đúng chữ như vậy.\n")
        if pitch.get("question"):      # 1.8.0: câu hỏi mở giữ bé tới cuối
            text += (f"Câu hỏi bé thắc mắc suốt truyện: «{pitch['question']}»"
                     + (f" — đáp án: «{pitch['answer']}», CHỈ lộ ở cảnh {story_mod.REVEAL_MIN} hoặc 7" if pitch.get("answer") else "")
                     + ".\n")
        if pitch.get("peek"):
            text += f"Chỗ bé thấy trước nhân vật: {pitch['peek']}\n"
        if pitch.get("door"):          # 1.12.0: cửa vào cho người lần đầu thấy kênh
            text += (f"Chuyện quen thuộc với mọi bé / ba mẹ mà truyện chạm vào: {pitch['door']} — câu móc và cảnh 1 cho thấy "
                     "ngay chuyện này để người chưa biết các bạn vẫn hiểu; người thân chỉ được nhắc tới, không xuất hiện.\n")
    else:
        idea = story_mod.plot_premise(brief, data)
        text += (f"Chuyện xảy ra: {main['name_vi']} {conflict['vi']}."
                 + (f" Ý gợi ý (có thể đổi cho hay hơn): {idea}" if idea else "") + "\n")
        recent = [str(x) for x in brief.get("recent") or [] if str(x).strip()]
        if recent:      # 1.5.3: không qua bước nghĩ ý (Gemini quá tải / Qwen trên Kaggle) thì người viết tự nghĩ cốt truyện
            text += ("Các truyện gần đây (KHÔNG lặp ý, rắc rối, đồ vật chính hay cách giải quyết của chúng):\n"
                     + "\n".join(f"- {x}" for x in recent) + "\n")
    text += (f"Giá trị nhẹ nhàng truyện gửi gắm: {lesson['vi']} — thể hiện qua việc nhân vật LÀM; nếu nói ra thì chỉ MỘT câu "
             f"ngắn tự nhiên như bạn bè nói với nhau (có một chữ trong: {', '.join(lesson.get('keywords', []))}), không giảng. "
             "Giá trị phải nằm NGAY TRONG cách giải quyết câu hỏi của truyện, KHÔNG bẻ lái sang chuyện khác ở cảnh 7-8 (truyện "
             "về «sách biết nói» thì không đột nhiên thành truyện «cùng chia sẻ»).\n")
    if must:
        text += (f"Đồ vật / con vật / việc có thể xuất hiện ở đây: {must}. Lồng ÍT NHẤT 3 thứ trong số đó vào truyện một cách tự "
                 "nhiên (là đồ bạn ấy cầm, thấy, dùng trong chuyện), KHÔNG ép thêm câu chỉ để nhắc tới; thứ nào không hợp thì bỏ.\n")
    refrain = (plot.get("refrain") or "").replace("{main}", main["name_vi"]) if plot and not pitch.get("premise") else ""
    if refrain:
        text += f"Nếu hợp, có thể dùng một câu điệp khúc kiểu «{refrain}» (không bắt buộc).\n"
    avoid = [str(x) for x in brief.get("avoid") or [] if str(x).strip()]
    if avoid:       # phản hồi 21/11: «lúc nào cũng chạy rồi té» — nhớ chi tiết các truyện gần đây để đổi chuyện
        text += ("Mấy truyện gần đây ĐÃ CÓ những chi tiết sau: " + ", ".join(avoid) + ". Truyện hôm nay KHÔNG dùng lại các "
                 "chi tiết / đồ vật đó; rắc rối và cách giải quyết phải khác hẳn.\n")
    text += (f"\nĐúng {story_mod.N_SCENES} cảnh. Chỉ có BỘ XƯƠNG HỒI HỘP sau, còn lại tự do (thử mấy lần, ai giúp, có điệp khúc "
             "hay không, bài học nói ra hay chỉ làm — tuỳ truyện; KHÔNG theo khuôn «thử ba lần, bạn tới giúp, nói bài học»). Bé "
             "xem tới cuối vì muốn biết ĐÁP ÁN của câu móc, nên truyện là MỘT câu hỏi mở được giữ bí mật tới gần cuối:\n"
             "  - Cảnh 1: câu ĐẦU TIÊN đã là điều lạ / rắc rối / tiếng động bất ngờ của truyện (người xem lướt đi ngay nếu 3 "
             "giây đầu chưa có gì xảy ra), và bé hiểu ngay CÂU HỎI của truyện (đúng câu hỏi của `hook`: ai? cái gì? có kịp "
             "không?); giới thiệu nhân vật, bối cảnh lồng vào câu sau. KHÔNG mở bằng tả thời tiết, «Hôm nay…», «Ngày xửa ngày "
             "xưa», «Một buổi sáng…».\n"
             f"  - Cảnh 2 tới {story_mod.REVEAL_MIN - 1}: MỖI cảnh thêm MỘT điều mới — một manh mối, một lần đoán sai buồn cười, "
             "hay chuyện tệ hơn (đồng hồ đếm ngược: «trời sắp mưa», «bánh sắp nguội», «mẹ sắp về») — nhưng KHÔNG trả lời câu "
             f"hỏi. Ít nhất {story_mod.CLIFF_MIN} cảnh KẾT bằng câu móc khiến bé muốn xem cảnh sau («Bỗng…», «Ai ngờ…», tiếng "
             "động lạ, câu hỏi, bỏ lửng «…»).\n"
             "  - Một lúc BÉ THẤY TRƯỚC nhân vật: người kể chỉ cho bé một manh mối nhỏ mà nhân vật chưa thấy («Bé có thấy cái "
             "đuôi vàng sau bụi hoa không? Gấu Nâu thì chưa thấy đâu!») — bé hồi hộp muốn nhắc nhân vật; `action_en` cảnh đó vẽ "
             "manh mối ấy.\n"
             f"  - Cảnh {story_mod.REVEAL_MIN} hoặc 7: LỘ ĐÁP ÁN — bất ngờ mà hợp lý (manh mối trước đó dẫn tới), có chi tiết "
             "hài; đây cũng là chỗ xoay chiều.\n"
             "  - Cảnh 8: kết vui hoặc ấm, câu cuối là một cú chốt hài gọi lại câu móc / hình ảnh cảnh 1 (bé muốn xem lại); "
             "KHÔNG «các bé ơi», không dặn dò.\n"
             "  - Đáp án phải VẼ ĐƯỢC: một trong bốn bạn, một đồ vật, hay thời tiết / thiên nhiên (gió, mưa, quả rơi…); KHÔNG "
             "thêm con vật hay người mới (hình chỉ vẽ bốn bạn).\n"
             "Cách kể:\n"
             f"- Mỗi cảnh 1-3 câu ngắn, {story_mod.SCENE_MIN + 6}-{story_mod.SCENE_MAX - 6} chữ; cả truyện "
             f"{story_mod.WORDS_MIN + 10}-{story_mod.WORDS_MAX - 15} chữ (video chỉ 45-60 giây, dài hơn là bị cắt; bỏ câu tả "
             "cảnh, giữ chuyện xảy ra và lời thoại). Một chuyện nhỏ kể "
             "liền mạch từ đầu tới cuối, cảnh sau xảy ra VÌ cảnh trước (nhân quả); câu đầu mỗi cảnh nối với cảnh trước.\n"
             "- Có 1-2 tiếng động hợp chuyện (Cốc cốc! Vù vù! Lách cách! Ối!); rắc rối KHÔNG phải lúc nào cũng là té ngã / va "
             "vấp. Điệp khúc (nếu có) ngắn dưới 8 chữ, lặp tối đa 3 lần, đúng nghĩa với tình huống; ngoài điệp khúc, không câu "
             "nào, cụm nào lặp lại.\n"
             "- Mỗi cảnh chỉ có 1-2 bạn trong hình: lời kể gọi TÊN bạn có mặt, KHÔNG «các bạn / cả nhóm / mấy bạn» khi chỉ có "
             "một bạn khác; mỗi bạn được nhắc trong lời phải có trong `characters` của cảnh.\n"
             f"- Tiểu từ «nha», «hen» ở cuối câu: cả truyện tối đa {story_mod.TAIL_MAX} lần (nhiều quá nghe ngang); câu móc "
             "không kết bằng «nha». Câu kết bình thường bằng dấu chấm / chấm than.\n"
             "- KHÔNG dùng thán từ «ôi chao» (ở đâu cũng vậy: lời kể, lời thoại, câu móc). Cần cảm thán thì để nhân vật làm / "
             "nói câu cụ thể.\n"
             f"- `hook`: câu nói ĐẦU video (3 giây đầu quyết định bé xem tiếp hay lướt), tốt nhất là CÂU HỎI mà cả truyện trả lời "
             "ở cảnh lộ đáp án: MỘT câu hỏi hoặc câu cảm "
             f"{story_mod.HOOK_WORDS[0]}-{story_mod.HOOK_WORDS[1]} chữ (tối đa 50 ký tự: câu này cũng là tiêu đề YouTube), "
             "gợi ngay chuyện sắp xảy ra và nhân vật chính, không "
             "kể trước cách giải quyết; nêu điều lạ / rắc rối CỤ THỂ (đồ gì, của ai, chuyện gì) như «Ai đã ăn sạch hộp bánh "
             "của Gấu Nâu?», KHÔNG chung chung kiểu «Mất đồ rồi!». `hook_text`: 2-5 chữ IN HOA tóm cái móc đó, có tên đồ vật "
             "/ chuyện cụ thể, hiện to trên màn hình.\n"
             "- Viết THUẦN tiếng Việt, không chữ tiếng Anh, không giải nghĩa từ (phần dạy tiếng Anh mã sẽ tự thêm).\n"
             "MẸO KỂ CHO CUỐN (dùng cái nào hợp truyện, không cần đủ):\n"
             "- Thất bại / rắc rối có chi tiết HÀI + tiếng động (bánh dính lên mũi, nón bay lên đầu Gấu Nâu).\n"
             "- Cảm xúc qua HÀNH ĐỘNG, không gọi tên: «tai thỏ cụp xuống», «đuôi rũ xuống đất» thay cho «Thỏ buồn».\n"
             "- Bạn chính LÀM theo thói quen trong hồ sơ một hai lần (ôm má, đếm một hai ba, xoa bụng, leo lên cao…); mỗi bạn "
             "có mặt nói ít nhất một câu đúng CÁCH NÓI của mình; không nhân vật nào lặp một tiếng kêu.\n"
             "- Có thể hỏi bé một câu như lật trang sách («Bé đoán xem ai giấu?») rồi cảnh sau mở bằng lời đáp.\n"
             "- Câu cuối có thể gọi lại hình ảnh / câu của cảnh 1 cho trọn.\n"
             "- Tiêu đề phải nói đúng đồ vật / chuyện CÓ trong truyện.\n"
             "- Mỗi cảnh ghi `characters`: 1-2 nhân vật CÓ MẶT trong hình (khoá: " + keys + "), và `action_en`: MỘT câu "
             f"TIẾNG ANH (English only), tối đa 25 từ, gọi nhân vật bằng tên tiếng Anh ({names_en}), tả hành động + cảm xúc + "
             "đồ vật trong hình, thì hiện tại; tư thế ĐANG LÀM rõ ràng (tiptoeing, crouching to look at footprints, jumping "
             "back in surprise, hugging tightly…), KHÔNG đứng yên nhìn thẳng; không tả ngoại hình hay quần áo (đã có sẵn), "
             "không chữ. CHỈ tả thứ VẼ ĐƯỢC: KHÔNG có bóng (shadow), bóng tối, tiếng động, mùi, gió, thứ vô hình — chuyện có cái "
             "bóng lạ / tiếng động lạ thì tả nhân vật đang phản ứng (hiding behind a tree, peeking out, ears perked up).\n"
             "- Trước cảnh lộ đáp án, `action_en` KHÔNG vẽ đáp án (bé nhìn hình là đoán ra mất): chỉ vẽ nhân vật đang tìm, đoán, "
             "phản ứng, hay một manh mối nhỏ (dấu chân, vụn bánh, cái đuôi ló ra).\n"
             "- `answer_vi`: đáp án ngắn (1-6 chữ) cho câu hỏi của câu móc, ví dụ «Sóc Nhỏ mượn giỏ», «cơn gió»; `reveal_scene`: "
             f"số cảnh lộ đáp án ({story_mod.REVEAL_MIN} hoặc 7), đáp án phải được nói rõ trong lời cảnh đó.\n"
             "- `prop_vi` / `prop_en`: MỘT đồ vật chính xuyên suốt truyện (ví dụ «cái thang gỗ» / «wooden ladder»): tiếng Việt "
             "1-3 chữ, tên tiếng Anh 1-3 từ. Đồ vật này phải có trong lời kể cảnh 1 hoặc 2 và được tả trong `action_en` của mọi "
             "cảnh nó xuất hiện (bé phải THẤY nó trong hình).\n"
             f"- `title`: tiêu đề tiếng Việt 20-{story_mod.TITLE_MAX} ký tự, có tên {main['name_vi']}, đặt theo CHUYỆN XẢY RA để "
             "gây tò mò (ví dụ «Thỏ Trắng và chiếc bình hoa vỡ»), KHÔNG lộ bài học hay kết («biết nhận lỗi», «học được…»), không "
             "chữ tiếng Anh.\n"
             "- `description`: 2-3 câu tiếng Việt cho ba mẹ: truyện kể chuyện gì và gửi gắm điều gì.\n"
             "- `hashtags`: 2 hashtag tiếng Việt không dấu theo nội dung (ví dụ: #giuloihua, #bengoan).\n\n"
             "Truyện MẪU (CHỈ học giọng kể: câu ngắn, từ nối, tiếng động, lời thoại, nét riêng; KHÔNG học cốt truyện — cốt "
             "truyện mẫu là khuôn «thử hoài, bạn giúp» mà truyện hôm nay KHÔNG đi theo; không chép câu nào, không mượn chuyện "
             "thả diều, chạy rồi rớt / té):\n" + _example_block() + "\n")
    if feedback and previous:
        draft = (f"Tiêu đề: {previous.get('title', '')}\nCâu móc: {previous.get('hook', '')} | Chữ to: {previous.get('hook_text', '')}\n"
                 + (f"Đáp án: {previous.get('answer_vi')} (lộ ở cảnh {previous.get('reveal_scene')})\n"
                    if previous.get("answer_vi") else "")
                 + "\n".join(f"Cảnh {i}: {sc.get('text', '')}" for i, sc in enumerate(previous.get("scenes") or [], 1)))
        text += ("\nBẢN NHÁP TRƯỚC (giữ cốt truyện, lời thoại hay, chỗ bất ngờ, nét riêng của bản này):\n" + draft
                 + "\nBản nháp chưa đạt vì:\n" + "\n".join(f"- {p}" for p in feedback)
                 + "\nSỬA đúng các lỗi trên, đổi càng ít càng tốt (dài quá thì cắt câu tả cảnh / câu đệm, không cắt lời thoại hay "
                 "chỗ bất ngờ), rồi trả lại TOÀN BỘ JSON đủ 8 cảnh với characters và action_en của từng cảnh.")
    elif feedback:
        text += ("\nBản trước chưa đạt vì:\n" + "\n".join(f"- {p}" for p in feedback)
                 + "\nViết lại TOÀN BỘ truyện, sửa đúng các lỗi trên và giữ ý hay. Kiểm lại trước khi trả: đủ 8 cảnh"
                 + (", có ít nhất 3 thứ trong: " + must if must else "")
                 + ", không chữ tiếng Anh trong lời, action_en bằng tiếng Anh, có hook, hook_text, answer_vi, reveal_scene, prop_vi "
                 "và prop_en.")
    return text


REVISE_CHECK = (
    "1. Câu `hook` có khiến bé tò mò ngay giây đầu không (hỏi/cảm, nhắc nhân vật chính và chuyện CỤ THỂ sắp xảy ra, KHÔNG lộ "
    "cách giải quyết)?\n"
    "2. Câu ĐẦU của cảnh 1 đã có chuyện xảy ra chưa (không mở bằng thời tiết / «Hôm nay…»)?\n"
    "3. Mỗi cảnh có xảy ra VÌ cảnh trước không (nhân quả rõ, không nhảy cóc, không lặp ý)? Chuyện có LEO THANG, có lúc căng "
    "nhất, gần cuối có BẤT NGỜ thật không? Có rơi vào khuôn «thử - hỏng - thử - bạn giúp - nói bài học» máy móc không — có "
    "thì đổi cho bất ngờ hơn.\n"
    "4. Giá trị gửi gắm có hiện ra qua việc nhân vật làm không; nếu nói ra thì có đúng MỘT câu tự nhiên, không giảng?\n"
    "5. Câu ngắn (dưới 10 chữ), có tiếng động, lời thoại tự nhiên như trẻ con, giọng miền Nam? Lời kể có gọi «các bạn / cả "
    "nhóm» khi cảnh chỉ có 2 bạn không?\n"
    "6. Có câu nào khó hiểu với bé 3-6 tuổi, chữ thừa, lỗi chính tả, hay nhân vật đổi tên không?\n"
    "7. «nha/hen» cuối câu có quá 3 lần không? Có câu/cụm nào lặp lại ngoài điệp khúc không? Câu móc có kết bằng «nha» không?\n"
    "8. Có câu nào lạc đề, chỉ để nhắc tới một đồ vật cho có (như «ngoài đường xe hơi chạy ngang») không? Bỏ hẳn câu đó.\n"
    "9. Tiêu đề có lộ bài học / kết không? Phải gợi tò mò theo chuyện xảy ra.\n"
    "10. Đọc to lên có trôi chảy không? Câu cụt lủn thì nối lại bằng từ nối; lời thoại đã trong «…» và có tên người nói ngay "
    "trước ngoặc chưa?\n"
    "11. CUỐN chưa? Nhiều cảnh có kết bằng câu móc? Rắc rối có chi tiết hài + tiếng động? Cảm xúc tả qua hành động (tai cụp, "
    "đuôi rũ) thay vì gọi tên? Cảnh 8 có kết vui / ấm, có chi tiết hài?\n"
    "11b. ĐÚNG NGƯỜI chưa? Đổi tên nhân vật cho nhau thì truyện có còn y chang không — có thì chưa ra cá tính. Bạn chính có "
    "LÀM theo thói quen trong hồ sơ (việc làm, không phải tiếng kêu)? Mỗi bạn có mặt có nói đúng cách nói của mình (Gấu Nâu "
    "ngắn chậm, Sóc Nhỏ hỏi dồn, Mèo Cam khoe / đùa, Thỏ Trắng «lỡ … thì sao»)? Có tiếng kêu / câu cửa miệng nào lặp lại "
    "không — có thì thay bằng hành động.\n"
    "12. HỒI HỘP chưa? Câu hỏi của câu móc có bị trả lời (hay lộ qua hình / lời) TRƯỚC cảnh lộ đáp án không — có thì giấu lại? "
    "Manh mối «bé thấy trước» có gọi tên đáp án không (cái đuôi của AI thì không nói, chỉ «cái đuôi màu vàng»)? "
    "Mỗi cảnh trước đó có thêm một ĐIỀU MỚI (manh mối, đoán sai, chuyện tệ hơn, đếm ngược) không, hay chỉ kể lại? Có ít nhất 2 "
    "cảnh kết bằng câu móc? Có một lúc bé thấy manh mối trước nhân vật?\n"
    "13. Đáp án có BẤT NGỜ mà hợp lý (bé nghe xong «à, ra vậy!») không? Đáp án là bốn bạn / đồ vật / thiên nhiên, không thêm "
    "con vật hay người mới? Câu cuối có chốt hài gọi lại câu móc? Cảnh 7-8 có TIẾP câu chuyện của câu móc không, hay bẻ lái "
    "sang bài học / chuyện khác — có thì kết ngay trong chuyện đang kể.\n"
    "Không chỉ sửa lỗi: hãy NÂNG bản nháp lên mức một cuốn sách tranh hay — thêm chi tiết ngộ nghĩnh, bớt câu nhạt, giữ cốt truyện.")


def revise_messages(story: dict, brief: dict, data: dict, channel: dict) -> list[dict[str, str]]:
    """Lượt tự soát: bản nháp + checklist -> bản sửa cùng schema (giữ đề, giữ các đồ vật phải nhắc tới)."""
    import json
    must = ", ".join(f"«{w['vi']}»" for w in story_mod.must_mention(brief, data))
    draft = {k: story.get(k) for k in ("title", "hook", "hook_text", "answer_vi", "reveal_scene", "scenes", "description",
                                       "hashtags")}
    text = ("Đây là bản nháp truyện (JSON):\n" + json.dumps(draft, ensure_ascii=False, indent=1)
            + "\n\nSoát theo checklist, chỗ nào chưa đạt thì SỬA, chỗ đã tốt thì giữ nguyên:\n" + REVISE_CHECK
            + f"\n\nGiữ đúng: 8 cảnh, đáp án chỉ lộ ở cảnh `reveal_scene` (6 hoặc 7), mỗi cảnh 1-3 câu ngắn, cả truyện tối đa {story_mod.WORDS_MAX} chữ (video 45-60 giây), "
            "thuần tiếng Việt (không chữ tiếng Anh), vẫn có ít nhất 3 thứ trong: "
            + (must + ", " if must else "") + "action_en bằng tiếng Anh, cùng nhân vật chính. Trả JSON đầy đủ cùng schema.")
    return [{"role": "system", "content": system_prompt(channel)}, {"role": "user", "content": text}]


def messages(brief: dict, data: dict, channel: dict, feedback: list[str] | None = None,
             previous: dict | None = None) -> list[dict[str, str]]:
    """previous: bản nháp trước (đã chuẩn hoá) khi viết lại theo lỗi -> model SỬA bản đó thay vì viết truyện khác (19/11:
    Hydrogen nháp hay nhưng dài, flash-lite viết lại từ đầu thì mất cái hay và vẫn dài)."""
    return [{"role": "system", "content": system_prompt(channel)},
            {"role": "user", "content": user_prompt(brief, data, feedback, previous)}]


def schema(data: dict) -> dict:
    """JSON schema cho grammar của llama.cpp: model không thể trả JSON hỏng hay thiếu trường."""
    keys = list(data["characters"])
    scene = {"type": "object",
             # minLength ép độ dài từng cảnh ngay trong grammar (đo thật: model viết 9-11 chữ/cảnh khi chỉ nhắc bằng lời)
             # 1.7.0: cảnh 6-22 chữ (video 45-60 giây; trước 60-230 ký tự)
             "properties": {"text": {"type": "string", "minLength": 30, "maxLength": 150},
                            "characters": {"type": "array", "items": {"type": "string", "enum": keys},
                                           "minItems": 1, "maxItems": 2},
                            "action_en": {"type": "string", "minLength": 10, "maxLength": 300}},
             "required": ["text", "characters", "action_en"], "additionalProperties": False}
    return {"type": "object",
            "properties": {"title": {"type": "string", "minLength": 6, "maxLength": story_mod.TITLE_MAX + 10},
                           "hook": {"type": "string", "minLength": 10, "maxLength": 110},
                           "hook_text": {"type": "string", "minLength": 4, "maxLength": 32},
                           "answer_vi": {"type": "string", "minLength": 2, "maxLength": 60},     # 1.8.0
                           "reveal_scene": {"type": "integer"},
                           "prop_vi": {"type": "string", "minLength": 2, "maxLength": 40},
                           "prop_en": {"type": "string", "minLength": 3, "maxLength": 40},
                           "scenes": {"type": "array", "items": scene, "minItems": story_mod.N_SCENES,
                                      "maxItems": story_mod.N_SCENES},
                           "description": {"type": "string", "maxLength": 1200},
                           "hashtags": {"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 4}},
            "required": ["title", "hook", "hook_text", "answer_vi", "reveal_scene", "prop_vi", "prop_en", "scenes", "description",
                         "hashtags"],
            "additionalProperties": False}


def shirt_color(char: dict) -> str:
    """Màu áo trong prompt_en của nhân vật («plain red t-shirt» -> «red»); không có thì rỗng."""
    import re
    m = re.search(r"\b(red|green|blue|yellow)\b[^.,]*t-shirt", char.get("prompt_en") or "")
    return m.group(1) if m else ""


def _last_match(table: tuple, text: str) -> str:
    """Cụm tiếng Anh của mẫu khớp SAU CÙNG trong lời (trạng thái cuối cảnh); không khớp: rỗng."""
    low, best, best_at = text.lower(), "", -1
    for pat, en in table:
        for m in re.finditer(r"(?<![\wÀ-ỹ])(?:" + pat + r")(?![\wÀ-ỹ])", low):
            if m.end() > best_at:
                best, best_at = en, m.end()
    return best


def lighting_en(text: str) -> str:
    """Ánh sáng theo lời kể («trời sắp tối» -> hoàng hôn); mẫu đầu tiên khớp thắng (sắp tối xét trước trời tối)."""
    low = text.lower()
    for pat, en in LIGHTING_VI:
        if re.search(r"(?<![\wÀ-ỹ])(?:" + pat + r")(?![\wÀ-ỹ])", low):
            return en
    return ""


def emotion_en(text: str) -> str:
    return _last_match(EMOTION_VI, text)


# lời cảnh nói đồ vật đang MẤT / đang tìm -> không ép vẽ nó (mẫu 34, truyện tìm đồ: «cây dù mất tiêu!» mà prompt đòi «umbrella
# clearly visible», OWLv2 bắt vẽ lại 2 lần vì không thấy dù)
PROP_LOST_RE = re.compile(r"(?<![\wÀ-ỹ])(?:mất|mất tiêu|mất rồi|không thấy|chẳng thấy|chưa thấy|đâu rồi|ở đâu|đi đâu|biến đâu|"
                          r"tìm|kiếm|quên)(?![\wÀ-ỹ])")


def prop_required(idx: int, scene: dict, prop: tuple[str, str] | None) -> bool:
    """Cảnh này phải có đồ vật chính trong hình: cảnh 1 (sợi chỉ của truyện) và cảnh nào lời kể nhắc tới nó — trừ khi lời nói
    nó đang mất / đang tìm / bị quên (PROP_LOST_RE)."""
    text = str(scene.get("text") or "")
    if not (prop and prop[0] and prop[1]) or PROP_LOST_RE.search(text.lower()):
        return False
    return idx == 0 or story_mod.prop_mentioned(prop[0], text)


def visible_action(action: str) -> str:
    """Bỏ vế câu tả thứ không vẽ được (UNDRAWABLE_EN) khỏi action_en; vế khác giữ nguyên."""
    if not UNDRAWABLE_EN.search(action or ""):
        return action
    parts = re.split(r"\s*(?:[,;]|\bwhile\b|\bas\b|\bwhen\b)\s*", action)
    return ", ".join(p for p in parts if p and not UNDRAWABLE_EN.search(p)).strip(" ,")


def image_prompt(scene: dict, brief: dict, data: dict, idx: int = 0, use_lora: bool = False,
                 prop: tuple[str, str] | None = None) -> str:
    """[hành động model viết (tiếng Anh; không phải tiếng Anh thì dùng hành động dự phòng theo vai cảnh idx) + đồ vật chính
    + tư thế theo từ dạy + cảm xúc theo lời] + [mô tả nhân vật nguyên văn, áo màu gì nói trước] + [bối cảnh + thế giới +
    ánh sáng theo lời] + [phong cách cố định]. prop: (tên Việt, tên Anh) đồ vật chính của truyện — cảnh 1 và cảnh nào lời
    nhắc tới thì hình phải có (mẫu 32: «túi kẹo» là cốt chuyện mà cảnh 1-2 không thấy). Giữ ngắn cho vừa 256 token T5."""
    chars = data["characters"]
    keys = [k for k in scene.get("characters", []) if k in chars][:2] or [brief["main"]]
    text = str(scene.get("text") or "")
    action = (scene.get("action_en") or "").strip().rstrip(".")
    if story_mod.is_english(action):
        action = visible_action(action)
    if not story_mod.is_english(action) or len(action.split()) < 3:
        names = " and ".join(chars[k]["name_en"] for k in keys)
        action = f"{names} {FALLBACK_ACTIONS_EN[idx % len(FALLBACK_ACTIONS_EN)]}"
    must: list[str] = []                       # cụm bắt buộc (đồ vật, tư thế) — không cắt
    soft: list[str] = []                       # cụm phụ (ánh sáng, cảm xúc) — thiếu chỗ thì bỏ dần từ cuối
    if prop_required(idx, scene, prop):        # luôn nhắc lại dù action_en đã ghi: mẫu 33 «beside a toy box» mà 3/5 cảnh không vẽ hộp
        must.append(f"{prop[1]} clearly visible in the picture")       # type: ignore[index]
    taught = story_mod.beat_words(text, brief, data)
    poses = [w["pose"] for w in taught if w.get("pose")]
    must += poses                              # từ hành động / cảm xúc đang dạy: tư thế rõ (mẫu 32: «hug» mà không ai ôm)
    shown = (prop[1] if prop else "").lower()
    for w in taught:                           # vật đang dạy («mặt trời đó») có trong hình
        en = str(w.get("en") or "").strip()
        if w.get("group") in SHOW_GROUPS and not w.get("pose") and en and en.lower() not in shown:
            must.append(f"the {en} clearly visible" + (" in the sky" if en.lower() in SKY_WORDS else ""))
    light = lighting_en(text)
    shot = SHOTS_EN[idx % len(SHOTS_EN)]
    if "close-up" in shot and (prop_required(idx, scene, prop) or poses):
        shot = "medium shot"                   # đồ vật chính / tư thế đang dạy phải thấy trọn trong hình
    emo = "" if poses else emotion_en(text)    # nhắc lại dù action_en đã tả (mẫu 33: «falling down… then running» -> vẽ chạy)
    if emo:
        soft.append(emo)
    soft.append(shot)                          # cuối danh sách: prompt dài quá thì bỏ góc máy trước
    descs = ". ".join(((chars[k].get("lora_token", "") + " ") if use_lora and chars[k].get("lora_token") else "")
                      + chars[k]["prompt_en"] for k in keys)       # use_lora: từ khoá LoRA («thotrang») đứng trước mô tả
    setting = story_mod.by_id(data["settings"], brief["setting"]).get("en", "")
    style = STYLE_EN.replace("soft warm light, ", "") if light else STYLE_EN
    # «exactly»: đo thật 18/11, FLUX hay vẽ thêm bản sao nhân vật (hai thỏ, hai sóc) hoặc một con gấu con lạ
    who = "Exactly two friends in the picture" if len(keys) == 2 else "Exactly one character in the picture"
    who += ", " + ONLY_EN[2 if len(keys) == 2 else 1]
    if len(keys) == 2:
        # 22/11 (job 8 cảnh 6): hai bạn lẫn nét của nhau (Thỏ có tay chân lông nâu của Gấu) — đặt mỗi bạn một bên ngay
        # trong câu đầu (T5 đọc kỹ phần đầu prompt)
        who += f", {chars[keys[0]]['name_en']} on the left, {chars[keys[1]]['name_en']} on the right"
    proportion = PROPORTION_TWO_EN if len(keys) == 2 else PROPORTION_ONE_EN
    extras = [light] if light else []
    world = [data["world"]["prompt_en"]]
    while True:
        act = ", ".join([action] + must + soft)
        where = ", ".join([setting] + world + extras)
        out = f"{who}: {act}. {descs}. {proportion}. Setting: {where}. {style}, no other animals"
        if len(out.split()) <= PROMPT_WORDS_MAX or not (soft or extras or world):
            return out
        if soft:
            soft.pop()
        elif extras:
            extras.pop()
        else:
            world.pop()                        # cuối cùng mới bỏ câu tả thế giới chung (bối cảnh cảnh vẫn còn)


# Ảnh câu móc (1.7.0): khung đầu Shorts là ảnh bìa trên bảng tin — gương mặt nhân vật chính lấp khung, đang phản ứng (bài
# viết Vida de Bloco 29/11: đổi khung đầu từ cảnh rộng không mặt sang mặt đang phản ứng, «còn xem» 63,8% -> 82,2%).
HOOK_FACE_EN = "shocked surprised face, very wide eyes, mouth open in a big O, eyebrows raised"
HOOK_EMOTIONS_KEEP = ("sad face", "startled face", "angry pout")      # cảm xúc theo câu móc thì giữ; vui / té thì dùng mặt ngạc nhiên


def hook_image_prompt(story: dict, brief: dict, data: dict, use_lora: bool = False) -> str:
    """Prompt ảnh cận mặt nhân vật chính cho 3 giây đầu + ảnh bìa: mặt + vai lấp khung, cảm xúc theo câu móc (mặc định ngạc
    nhiên), đồ vật chính trong tay / cạnh mặt nếu câu móc không nói nó đang mất, nền bối cảnh mờ. Một nhân vật."""
    chars = data["characters"]
    key = brief.get("main") if brief.get("main") in chars else next(iter(chars))
    c = chars[key]
    hook = str(story.get("hook") or "")
    emo = emotion_en(hook)
    face = emo if emo.startswith(HOOK_EMOTIONS_KEEP) else HOOK_FACE_EN
    prop_en = str(story.get("prop_en") or "").strip()
    # 1.8.0: câu móc là CÂU HỎI («Ai lấy chiếc giỏ của Gấu Nâu?») thì chỉ vẽ gương mặt đang ngạc nhiên — cầm đồ vật trong tay
    # là lộ / ngược với câu hỏi; câu cảm về đồ vật («Cái giỏ cứ tự lăn đi!») thì cầm đồ vật lên cạnh mặt
    hold = (f", holding the {prop_en} up next to the face" if prop_en and story_mod.is_english(prop_en)
            and not PROP_LOST_RE.search(hook.lower()) and not hook.rstrip(" »\"'").endswith("?") else "")
    desc = ((c.get("lora_token", "") + " ") if use_lora and c.get("lora_token") else "") + c["prompt_en"]
    setting = story_mod.by_id(data["settings"], brief["setting"]).get("en", "")
    return (f"Exactly one character in the picture, {ONLY_EN[1]}: extreme close-up portrait of {c['name_en']}, the face and "
            f"shoulders fill the whole frame, {face}, looking straight at the viewer{hold}. {desc}, big round head, chubby "
            f"cheeks. Background: {setting}, softly blurred. {STYLE_EN}, no other animals")


YT_TITLE_MAX = 100          # tiêu đề YouTube tối đa (rmvideo/app/youtube.TITLE_MAX); 1.6.2: không còn nối « #Shorts»


FB_TAGS, YT_TAGS = 6, 12     # 1.6.1: số hashtag truyện bé trên Facebook / YouTube (kênh bếp 3 / 8)
# 1.7.0: tiêu đề YouTube Shorts = câu móc (câu hỏi gây tò mò có tên nhân vật chính), không nối đuôi từ khoá. Bảng tin Shorts
# chỉ hiện vài chữ đầu; 93% lượt xem kênh bé đến từ bảng tin, 7% từ tìm kiếm (YouTube Studio 30/11) nên đuôi «| Truyện kể bé
# nghe, học tiếng Anh» chỉ đẩy phần gây tò mò ra khỏi màn hình. Câu móc dài quá thì dùng tên truyện.
YT_SHORT_TITLE = 60


def yt_title(story: dict) -> str:
    """Tiêu đề YouTube Shorts của truyện: câu móc khi ≤ YT_SHORT_TITLE ký tự, không thì tên truyện (không đuôi từ khoá)."""
    hook = " ".join(str(story.get("hook") or "").split())
    if hook and len(hook) <= YT_SHORT_TITLE:
        return hook
    return " ".join(str(story.get("title") or "").split())


def hashtags(story: dict, brief: dict, channel: dict, data: dict) -> list[str]:
    """Hashtag theo thứ tự quan trọng (1.6.1). KIDS_HASHTAGS có chỗ giữ {truyen} (thẻ theo nội dung truyện, AI gợi ý) và
    {nhanvat} (tên nhân vật chính không dấu, vd #gaunau — bé hay tìm theo nhân vật) thì đặt đúng chỗ đó, thẻ theo truyện thứ
    hai trở đi xếp cuối; cài đặt cũ không có chỗ giữ thì như 1.5.0: 2 thẻ cố định, thẻ theo truyện, các thẻ cố định còn lại."""
    raw = [t for t in re.split(r"[,\s]+", str(channel.get("hashtags") or "")) if t]
    own = [t for t in story.get("hashtags", []) if str(t).startswith("#")]
    name = data["characters"].get(brief.get("main", ""), {}).get("name_vi", "")
    char = "#" + re.sub(r"[^0-9a-z]", "", story_mod._ascii(name).lower()) if name else ""
    if "{truyen}" in raw or "{nhanvat}" in raw:
        out: list[str] = []
        for t in raw:
            if t == "{truyen}":
                out += own[:1]
            elif t == "{nhanvat}":
                out += [char] if len(char) > 2 else []
            elif t.startswith("#"):
                out.append(t)
        out += own[1:]
    else:
        fixed = [t for t in raw if t.startswith("#")]
        out = fixed[:2] + own + fixed[2:]
    return list(dict.fromkeys(t for t in out if len(t) > 1))


def post_pack(story: dict, brief: dict, channel: dict, data: dict) -> tuple[str, str, str]:
    """(tiêu đề, mô tả, hashtag) cho bài đăng: mô tả model viết + khối từ vựng + bài học + tagline + CTA + dòng từ khoá tìm
    kiếm; hashtag theo hashtags() (1.6.1: Facebook lấy FB_TAGS thẻ đầu, YouTube YT_TAGS).
    1.5.0: tiêu đề nối đuôi từ khoá (channel["title_tag"]) khi còn chỗ trong 100 ký tự của YouTube."""
    lesson = story_mod.by_id(data["lessons"], brief["lesson"])
    words = "\n".join(f"🔤 {w['en']} = {w['vi']}" for w in brief["words"])
    kw = [str(k).strip() for k in (channel.get("keywords") or []) if str(k).strip()]
    cta = str(channel.get("cta") or "").strip()
    desc = (f"{story.get('description', '').strip()}\n\n{words}\n\n📖 Bài học: {lesson.get('vi', '')}."
            + (f"\n{channel['tagline']}" if channel.get("tagline") else "")
            + (f"\n👉 {cta}" if cta else "")
            + (f"\n\n🔎 {', '.join(kw)}." if kw else ""))
    tags = hashtags(story, brief, channel, data)
    title = str(story.get("title", "")).strip()
    tag = str(channel.get("title_tag") or "").strip()
    if title and tag and len(f"{title} | {tag}") <= YT_TITLE_MAX:
        title = f"{title} | {tag}"
    return title, desc.strip(), " ".join(tags)
