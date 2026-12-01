# 🎵 Hướng dẫn kết nối TikTok để bot tự đưa video lên (bản 1.10.0)

Làm một lần, khoảng 30 phút. Xong thì mỗi video truyện bé (và kênh bếp nếu muốn) được bot **tự gửi vào hộp thư nháp
TikTok** đúng giờ, bạn chỉ chạm thông báo, dán chữ đăng và bấm **Đăng** (~15 giây), không phải tải video về máy rồi tải
lên lại như gói đăng qua Telegram.

> Tài liệu TikTok for Developers đọc ngày 01/12/2026 (các trang cập nhật 25–30/11/2026). TikTok hay đổi giao diện trang
> developer: tên nút có thể khác đôi chút, cứ tìm chữ gần giống.

## 0. Nói trước: TikTok cho tự động tới đâu

| Cách | Quyền | App chưa kiểm duyệt (Sandbox) | Bạn phải làm |
|---|---|---|---|
| **Gửi nháp** (mặc định của bot) | `video.upload` | ✅ Dùng được, tối đa 5 bản nháp chờ / 24 giờ mỗi tài khoản | Chạm thông báo → dán chữ → Đăng |
| Đăng thẳng công khai | `video.publish` | ❌ TikTok ép «chỉ mình tôi» và tài khoản phải để riêng tư | Không gì cả, nhưng **phải qua kiểm duyệt** |

Hướng dẫn kiểm duyệt của TikTok ghi rõ **không nhận** «công cụ giúp đăng nội dung lên tài khoản do bạn hoặc nhóm bạn quản
lý» và ứng dụng «dùng riêng / nội bộ». Bot này đúng loại đó nên gần như chắc chắn bị từ chối nếu nộp kiểm duyệt. Vì vậy
hướng dẫn dùng **Sandbox** (không phải nộp kiểm duyệt) + **gửi nháp**. Bot vẫn có chế độ «Đăng thẳng»: nếu sau này app
của bạn được duyệt thì chỉ cần đổi một ô cài đặt.

## 1. Cần chuẩn bị

- Ô **PUBLIC_URL** trong Cài đặt → 🔑 Tài khoản & API đã điền link https của bot, ví dụ `https://ten-may.bot-keep.xyz`.
  Dưới đây viết tắt là `PUBLIC_URL`.
- Bot đã chạy bản **1.10.0** trở lên (trang `PUBLIC_URL/privacy` có mục «Dữ liệu TikTok»).
- Tài khoản TikTok của kênh truyện bé (và kênh bếp nếu muốn), đăng nhập được trên trình duyệt.
- Ảnh đại diện cho app: [`docs/tiktok_app_icon.png`](tiktok_app_icon.png) (1024×1024, đã làm sẵn, không dùng logo
  TikTok vì TikTok cấm).

## 2. Tạo tài khoản developer

1. Mở <https://developers.tiktok.com/signup>, đăng ký bằng email (dùng email của bạn, không cần trùng tài khoản TikTok),
   mở thư xác nhận.
2. Đăng nhập <https://developers.tiktok.com/login/>. TikTok gợi ý tạo «Organization»: **không bắt buộc**, bỏ qua được.

## 3. Tạo app

1. Bấm ảnh đại diện góc phải → **Manage apps** (<https://developers.tiktok.com/apps>) → **Connect an app**.
2. «Select the app owner»: chọn tài khoản của bạn (cá nhân) → **Confirm**.
3. Mục **Basic information**:
   - **App icon**: tải lên `docs/tiktok_app_icon.png`.
   - **App name**: ví dụ `Ke Be Nghe Studio`. Không được có chữ «TikTok» hay tên mạng xã hội khác.
   - **Category**: `Entertainment`.
   - **Description** (TikTok hiện câu này ở trang xin quyền), ví dụ:
     `Ke Be Nghe Studio prepares short story videos and sends them to the creator's TikTok inbox as drafts to review and post.`
   - **Terms of Service URL**: `PUBLIC_URL/terms`
   - **Privacy Policy URL**: `PUBLIC_URL/privacy`
   - **Platforms**: tick **Web** → **Website URL**: `PUBLIC_URL`
4. Mục **Products** → **Add products**:
   - **Login Kit** → phần cài đặt Web → **Redirect URI**: `PUBLIC_URL/tiktok/callback` (gõ đúng từng ký tự, https, không
     có dấu `/` ở cuối).
   - **Content Posting API**. Nếu thấy công tắc «Direct Post» thì **để tắt** (chỉ bật khi app đã qua kiểm duyệt).
5. Mục **Scopes**: phải có `user.info.basic` và `video.upload`. Không cần `video.publish`.
6. Bấm **Save**. **Không** bấm «Submit for review».

## 4. Xác minh link web của bot (URL properties)

TikTok bắt chứng minh bạn sở hữu các link đã điền. Bot tự trả file chữ ký nên không cần sửa gì trên máy chủ.

1. Ở đầu trang app, công tắc cạnh tên app đang là **Production** → bấm **URL properties** → **Verify properties**.
2. Chọn **URL prefix**, nhập `PUBLIC_URL/` (có dấu `/` ở cuối, ví dụ `https://ten-may.bot-keep.xyz/`) → **Verify**.
3. TikTok đưa file `tiktok….txt` để tải về. Tải về, mở bằng ứng dụng ghi chú (Notepad / Ghi chú), **chép toàn bộ nội
   dung** (thường dạng `tiktok-developers-site-verification=…`).
4. Web bot → Cài đặt → 🔑 Tài khoản & API → ô **«TikTok · Mã xác minh URL»** → dán → **Lưu** (nhập mật khẩu web).
5. Mở thử `PUBLIC_URL/<tên file vừa tải>` trên trình duyệt: phải thấy đúng nội dung vừa dán. Rồi quay lại TikTok bấm
   **Verify**.
6. Nếu ở Sandbox (bước 5) TikTok lại đòi xác minh với một file khác: dán thêm nội dung file mới vào cùng ô, **cách mã cũ
   một dấu cách**, Lưu, rồi Verify.

## 5. Tạo Sandbox và thêm tài khoản TikTok của kênh

Sandbox là môi trường thử, dùng được Content Posting API mà không phải nộp kiểm duyệt (tối đa 10 tài khoản TikTok).

1. Bấm công tắc cạnh tên app → **Sandbox** → **Create Sandbox** → đặt tên (ví dụ `bot`) → chọn sao chép từ Production
   (clone) → **Confirm**.
2. Kiểm lại trong Sandbox: Login Kit có Redirect URI `PUBLIC_URL/tiktok/callback`, có Content Posting API, scopes
   `user.info.basic` + `video.upload`. Thiếu thì thêm → **Apply changes**.
3. Mục **Target users** → **Add account** → đăng nhập **tài khoản TikTok kênh truyện bé** → đồng ý điều khoản. Làm lại
   với tài khoản kênh bếp nếu muốn. TikTok có thể mất tới 1 giờ mới nhận.

## 6. Điền khoá vào bot

1. Vẫn ở **Sandbox**, mục **Credentials**: chép **Client key** và **Client secret**. Khoá Sandbox **khác** khoá
   Production: phải dùng khoá đang hiện khi công tắc ở Sandbox.
2. Web bot → Cài đặt → 🔑 Tài khoản & API:
   - **TikTok · Client key** ← Client key
   - **TikTok · Client secret** ← Client secret
   - **TikTok · Cách đưa video lên**: để **«Gửi nháp vào hộp thư TikTok»**
   - **Lưu** (nhập mật khẩu web).

## 7. Kết nối tài khoản TikTok với bot

1. Mở trình duyệt, vào tiktok.com và đăng nhập **đúng tài khoản kênh truyện bé** (trang cho phép của TikTok dùng tài khoản
   đang đăng nhập).
2. Web bot → mục **🧸 Truyện bé** → **«🎵 Kết nối TikTok kênh bé»** → nhập mật khẩu web → trang TikTok hiện → **Authorize /
   Cho phép**.
3. TikTok chuyển về trang bot: «✅ Đã kết nối kênh truyện bé với tài khoản TikTok «…»». Bấm **«Thử TikTok»** để chắc chắn.
4. Kênh bếp (nếu muốn): đăng xuất TikTok trên trình duyệt, đăng nhập tài khoản kênh bếp, rồi mục **🤖 Tự động đăng** →
   **«🎵 Kết nối TikTok kênh bếp»**.

Chưa kết nối kênh nào thì kênh đó vẫn nhận gói đăng TikTok qua Telegram như trước.

## 8. Hằng ngày diễn ra thế nào

1. **10 phút trước giờ vàng** (giờ hẹn Fanpage) bot gửi video vào hộp thư TikTok của kênh.
2. Telegram / Zoom nhận tin «📥 TikTok kênh truyện bé: video #… đã vào hộp thư nháp…» và một **tin riêng chỉ có chữ đăng**.
3. Trên điện thoại: nhấn giữ tin chữ đăng → Sao chép → mở TikTok → **Hộp thư** → thông báo video mới → chạm để mở → dán
   chữ đăng → (truyện bé) **Thêm tuỳ chọn → bật «Nội dung do AI tạo»** (ảnh và giọng do AI làm, TikTok bắt khai) → **Đăng**.
4. Bot theo dõi tới khi bạn bấm Đăng. Trạng thái ở mục 🧸 Truyện bé ghi «nháp đã gửi … , đã đăng …».

Lưu ý:
- Mỗi tài khoản **tối đa 5 bản nháp chờ trong 24 giờ**. Nháp nào không đăng thì xoá bớt, không thì bot báo «quá nhiều nháp
  chờ» và thử lại sau 6 giờ.
- TikTok đổi mã kết nối mỗi lần làm mới; bot tự lưu, bạn không phải làm gì. Kết nối sống khoảng một năm; gần hết hạn,
  trạng thái nhắc bấm «🎵 Kết nối TikTok» lại.
- Kết nối hỏng (bạn gỡ quyền trong TikTok, đổi Client secret…): bot báo «⛔ TikTok đã dừng», video mới tự quay về gói đăng
  qua Telegram cho tới khi kết nối lại.
- Gỡ quyền phía TikTok: ứng dụng TikTok → Hồ sơ → ☰ → Cài đặt và quyền riêng tư → Bảo mật → Ứng dụng và dịch vụ. Hoặc bấm
  **«Ngắt TikTok»** trên web bot.

## 9. Muốn đăng thẳng hoàn toàn tự động?

Phải qua **hai lần duyệt** của TikTok: duyệt app (Submit for review: video demo toàn bộ luồng, website công khai hoàn chỉnh
có link Điều khoản / Chính sách ngay trang đầu, không phải trang đăng nhập) và kiểm duyệt Content Posting API
(<https://developers.tiktok.com/application/content-posting-api>). Như mục 0, TikTok ghi rõ không nhận công cụ dùng riêng
cho tài khoản của mình, nên **không khuyên làm**. Nếu sau này được duyệt: đổi **«TikTok · Cách đưa video lên»** sang
**«Đăng thẳng»**, bật `video.publish` trong app, rồi bấm «🎵 Kết nối TikTok» lại. Khi TikTok vẫn chặn, bot tự gửi nháp thay
và báo một lần.

## 9b. Quay video demo để nộp kiểm duyệt (nếu vẫn muốn nộp)

TikTok bắt video demo là **bản quay màn hình thật** toàn bộ luồng trên Sandbox, tên miền trong video phải trùng Website URL
(`PUBLIC_URL`), và phải thấy rõ từng sản phẩm / quyền đã chọn (Login Kit + `user.info.basic`, Content Posting API +
`video.upload`). Không dựng giả: video giả bị phát hiện thì tài khoản developer có thể bị khoá.

Chuẩn bị:
- App Sandbox đã xong (mục 5–6), bot đã có ít nhất một video của kênh (nút **«📤 Gửi thử video lên TikTok»** lấy video mới
  nhất trên máy).
- Đang kết nối rồi thì bấm **«Ngắt TikTok»** trước, để quay được cả bước kết nối.
- Bật ghi màn hình điện thoại (Android: kéo thanh thông báo → **Ghi màn hình**; iPhone: Trung tâm điều khiển → nút ghi).

Kịch bản (~2–3 phút):
1. Trình duyệt mở `PUBLIC_URL` (thanh địa chỉ thấy rõ tên miền) → đăng nhập bảng điều khiển.
2. Mở **🧸 Truyện bé** → **«🎵 Kết nối TikTok kênh bé»** → nhập mật khẩu → trang TikTok hiện tên app và các quyền xin →
   **Authorize / Cho phép** → về trang bot «✅ Đã kết nối…». *(Login Kit)*
3. Về bảng điều khiển → **«Thử TikTok»** → hiện tên tài khoản TikTok. *(`user.info.basic`)*
4. **«📤 Gửi thử video lên TikTok»** → OK → «📤 Đang gửi…». *(Content Posting API, `video.upload`)*
5. Chờ ~1 phút (đoạn chờ cắt được) → Telegram báo «đã vào hộp thư» → mở TikTok → **Hộp thư** → thông báo video mới → chạm
   để mở trình chỉnh sửa → dán chữ đăng → chọn ai được xem (quay thử thì để **Chỉ mình tôi**) → **Đăng**.
6. Quay lại bảng điều khiển: dòng «🎵 TikTok (API…)» hiện nháp đã gửi.

File: mp4 hoặc mov, ≤ 50 MB (tối đa 5 file). Quay xong có thể nhờ cắt đoạn chờ, chèn chú thích tiếng Anh cho từng bước
và nén cho vừa 50 MB rồi mới tải lên ô **Upload** ở mục App review.

## 10. Gặp lỗi

| Hiện tượng | Cách sửa |
|---|---|
| Trang TikTok báo lỗi `redirect_uri` / «Something went wrong» khi bấm Kết nối | Redirect URI trong Login Kit (cả Production lẫn Sandbox) phải đúng `PUBLIC_URL/tiktok/callback` |
| Báo `client_key` sai | Đang dùng khoá Production trong khi app chưa được duyệt: chép lại Client key / secret ở chế độ **Sandbox** |
| Đăng nhập xong TikTok báo không có quyền / `access_denied` | Tài khoản chưa có trong **Target users** của Sandbox, hoặc vừa thêm (chờ tới 1 giờ) |
| Bot báo `scope_not_authorized` | App thiếu Content Posting API / scope `video.upload`: thêm vào, Apply changes, bấm Kết nối lại |
| Verify URL không qua | Mở `PUBLIC_URL/tiktok….txt` xem có đúng nội dung không; chưa đúng thì dán lại vào ô «Mã xác minh URL» |
| `spam_risk_too_many_pending_share` | Quá 5 nháp chờ: mở TikTok đăng hoặc xoá bớt nháp |
| Không thấy thông báo trong TikTok | Kéo xuống làm mới Hộp thư; bot chỉ báo «đã vào hộp thư» khi TikTok xác nhận xong |
| Muốn thử ngay, không chờ giờ vàng | Bấm **«📤 Gửi thử video lên TikTok»**: video mới nhất của kênh vào hộp thư nháp trong 1–2 phút |
