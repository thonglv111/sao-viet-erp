# App Sao Việt Nhật (Android + iPhone) chạy song song web: phần chấm công (05/12/2026)

> **Sửa 06/12/2026 (lần 2):** deploy staging tự build APK, phiên bản tự tăng theo lịch sử `mobile/`, hộp trên tab Máy chấm công chỉ đọc, không còn ô nhập nào. Xem mục "Phát bản tự động, không ô nhập".
>
> **Sửa 06/12/2026:** app là app của cả phần mềm ERP, chấm công chỉ là một phần, không có "app chấm công" riêng. Chữ trên UI chỉ ghi "app" / "Tải app", không ghi tên app. Bỏ công tắc "Điện thoại phải chấm bằng app": chủ dự án chốt app VÀ web đều dùng được, kể cả web trên điện thoại. Luật K nay là chặn web khi trình duyệt trùng vân tay với điện thoại đã cài app của người khác.

Nối tiếp [2026-12-04-may-cham-cong-design.md](2026-12-04-may-cham-cong-design.md) (luật A–G của đợt 1 và đợt 2 giữ nguyên, file này đánh tiếp từ H).

## Vấn đề

Đợt 2 chặn được "một điện thoại nhiều trình duyệt nhiều tài khoản" bằng cookie máy + vân tay phần cứng, nhưng web không đọc được mã phần cứng thật nên vân tay chỉ là gợi ý: hai điện thoại cùng đời trùng vân tay, nên vân tay chỉ được giữ lại chờ duyệt chứ không chặn hẳn. Web cũng không phát hiện được GPS giả. Chủ dự án muốn có app cài trên Android và iPhone, chạy song song web, giải quyết đúng các ca web đang chặn, thêm bắt GPS giả, và quan trọng nhất là biết chắc cùng một điện thoại: không để tài khoản A chấm qua app còn tài khoản B chấm qua web trên cùng máy đó.

## Mục tiêu và ngoài phạm vi

Trong phạm vi:
- App Android (APK cài tay) và iPhone (TestFlight), không phát hành lên Google Play hay App Store.
- Một điện thoại trong app chỉ thuộc một người, nhận theo mã phần cứng.
- App từ chối lượt chấm có vị trí giả.
- Web vẫn chấm được như cũ trên mọi máy, kể cả điện thoại. Không có công tắc nào buộc điện thoại phải dùng app.
- Trên cùng một điện thoại, app của người A và trình duyệt của người B không cùng chấm được (luật K).

Ngoài phạm vi (chủ dự án đã chốt hoặc tự chốt, ghi để khỏi hỏi lại):
- Không mở khoá vân tay hay khuôn mặt, không chụp ảnh mặt lúc chấm.
- Web giả IP hoặc giả GPS bằng công cụ lập trình của trình duyệt: chưa xử lý.
- Máy đã root hoặc jailbreak có mô-đun giấu vị trí giả, và APK bị sửa rồi ký lại: không chặn. Tác dụng phụ có lợi là APK ký khác thì `ANDROID_ID` khác, nên không mượn được máy đã duyệt.
- App chỉ là vỏ: không chấm offline, không thông báo đẩy.

## Chỉ bật ở staging (chủ dự án chốt 06/12/2026)

Mọi thứ liên quan đến app chỉ bật trên staging, production mặc định ẩn.
- Phân hệ `app_dien_thoai` trong `phan_he.py`, thuộc nhóm `CHI_BAT_KHI_KHAI`, nên mặc định tắt. Phân hệ bật khi env `APP_DIEN_THOAI=true` hoặc khi `PHAN_HE_BAT` có `app_dien_thoai`.
- Bật ở staging: `deploy.yml` chỉ `export APP_DIEN_THOAI=true` khi deploy nhánh `dev`, và `docker-compose.yml` truyền biến này vào backend. Production không đặt biến nên cờ tắt.
- Khi tắt:
  - Máy chủ trả 404 cho các endpoint app.
  - Máy chủ bỏ qua header app, `gps_gia` và `X-Van-Tay`, nên luật H, I, J, K, L, M không áp; hành vi y hệt đợt 2.
  - Web ẩn nút Cài đặt app, trang `#tai-app` và các nút Tải app, không gọi plugin.
- In Hà Phương ẩn app hoàn toàn, cả staging lẫn production. Dòng export trong `deploy.yml` chỉ chạy khi `github.repository` là repo Sao Việt Nhật. Khi đồng bộ sang HP, thêm `app_dien_thoai` vào `PHAN_HE_TAT` mặc định trong `docker-compose.yml` của HP.
- App mặc định nạp `https://stgsvn.superbai.io`. Khi mở cho production thì build lại với `svn_url=https://svn.superbai.io` và đặt `APP_DIEN_THOAI=true` cho production.

## Phát bản tự động, không ô nhập (chủ dự án chốt 06/12/2026)

Chủ dự án: deploy phải tự build bản app tương ứng, phiên bản tự tăng, không nhập liệu gì. Mục này thay mọi chỗ khác trong file nói về tải APK lên tay, ô phiên bản tối thiểu và ô link TestFlight.

Android, mỗi lần push `dev` của repo Sao Việt Nhật:
- `deploy.yml` thêm job `app-android`, chạy song song với `build-test` và chỉ chạy khi nhánh `dev` và repo `thonglv111/sao-viet-erp` (In Hà Phương không bao giờ chạy).
- Số bản tính từ lịch sử git, không lưu trạng thái ở đâu: `N = git rev-list --count HEAD -- mobile/` (checkout `fetch-depth: 0`). `versionName` = `1.0.N`, `versionCode` = `N`. Bản chỉ tăng khi thư mục `mobile/` đổi. Sửa web thì app không cần bản mới, vì app nạp thẳng trang thật.
- Job đọc `https://stgsvn.superbai.io/api/attendance/app-info`. Nếu `apk_phien_ban` đã là `1.0.N` thì bỏ qua build, job vẫn xanh và ghi rõ trong summary. Nếu khác hoặc chưa có thì build APK ký và tải lên artifact.
- Các bước build dùng chung với `app-build.yml`: đổi file này thành reusable (`workflow_call`) nhận `svn_url`, `version_name`, `version_code`, và vẫn chạy tay được.
- Job `deploy` cần cả hai job trên. Nó chạy khi cổng `build-test` qua (hoặc bị bỏ tay như cũ); kết quả `app-android` không chặn deploy web. Nếu `app-android` có ra APK:
  1. Tải artifact về.
  2. `scp` lên VPS vào `<APP_DIR_STG>/.apk-moi/`.
  3. Trong script SSH, sau bước kiểm `/api/health` qua nginx: `docker compose cp` tệp vào container backend, chạy `docker compose exec -T backend python -m app.nap_apk <tệp> 1.0.N`, rồi xoá tệp tạm.
  4. Nạp lỗi thì in lỗi và `exit 1` ở cuối script, sau khi web đã lên. Lượt chạy đỏ để thấy, web vẫn chạy bản mới.
- `python -m app.nap_apk <tệp> <phiên bản>`:
  - Kiểm phiên bản đúng dạng x.y.z, kiểm tệp là zip có `AndroidManifest.xml`, tối đa 100 MB.
  - Lưu qua `storage.save`, cập nhật `apk_key`, `apk_phien_ban`, `apk_ten_tep` = `sao-viet-nhat-<phiên bản>.apk`, `apk_kich_thuoc`, `updated_at`.
  - Đặt `phien_ban_toi_thieu` = chính phiên bản đó. Bản mới chỉ ra khi phần native đổi, nên buộc mọi máy cập nhật là đúng (luật M).
  - Xoá tệp cũ sau khi lưu xong tệp mới.
  - Ghi nhật ký `nap_ban_app` "Tự nạp bản app mới khi deploy", người làm là hệ thống.
  - Phân hệ tắt thì in một dòng rồi thoát 0, không ghi gì.
  - Không cần migration mới.
- Ký APK cần keystore cố định: APK ký khác thì không cài đè được lên bản cũ. Keystore tạo một lần, cất trong 4 secret `ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` của repo. Chưa có secret thì `app-android` đỏ với lời chỉ dẫn, deploy web không bị ảnh hưởng.

iPhone:
- Đưa app lên TestFlight bắt buộc có tài khoản Apple Developer của công ty (99 USD/năm). Chưa có tài khoản thì không thể có link, vì link TestFlight do Apple cấp.
- Khi có tài khoản: reusable workflow có thêm job iPhone, tự đẩy lên TestFlight trong cùng chuỗi deploy. Thiếu secret Apple thì bỏ qua, không làm đỏ.
- Link công khai TestFlight tạo một lần trên App Store Connect và cất vào biến repo `IOS_TESTFLIGHT_LINK`. Deploy staging truyền nó thành env `IOS_TESTFLIGHT_LINK` cho backend (thêm vào `docker-compose.yml` và `config.py`). `app-info.link_ios` đọc từ env.
- Cột `link_ios` không dùng nữa: giữ cột, ghi rõ trong `DB_SCHEMA.md`.

API:
- Bỏ `PUT /app-config` và `POST /app-config/apk`.
- `GET /app-config` chỉ đọc, ô quyền như cũ. Trả `apk_ten_tep`, `apk_phien_ban`, `apk_kich_thuoc`, `apk_luc` (lúc nạp), `link_ios`.
- `GET /app-info` giữ nguyên dạng.

Hộp trên tab Máy chấm công:
- Đổi tên nút và hộp thành "Bản app", vì không còn gì để cài. Hộp chỉ đọc, một nút "Đóng" ở chân, không ô nhập nào.
- Khối Bản Android:
  - Thẻ tệp gồm tên tệp, thẻ "Bản 1.0.N", dung lượng và dòng nhỏ "Tự build lúc 14:20 06/12/2026".
  - Chưa có bản thì ghi "Chưa có bản Android. Bản đầu tiên tự build ở lần deploy staging tới."
- Khối Bản iPhone:
  - Có link thì hiện link kèm nút Sao chép.
  - Chưa có link thì ghi "Chưa có bản iPhone. Cần tài khoản Apple Developer của công ty để đưa app lên TestFlight."
- Khối Link gửi nhân viên giữ như cũ.

## Quyết định kiến trúc

Chọn vỏ Capacitor nạp thẳng trang web thật (`server.url` = `https://svn.superbai.io`, bản thử trỏ staging), KHÔNG đóng gói bản build frontend vào app. Lý do:
- Đăng nhập dùng cookie làm mới HttpOnly `SameSite=Lax` cùng nguồn. Đóng gói thì nguồn của app là `capacitor://localhost` / `https://localhost`, tức khác site, nên phải làm lại toàn bộ đăng nhập sang `SameSite=None` cộng CORS có credentials. WKWebView của iPhone còn chặn cookie bên thứ ba. Rủi ro lớn, đụng mọi người dùng web.
- Deploy web là app có giao diện mới ngay, chỉ phải build lại app khi đổi phần native.
- Khuyến cáo "không dùng `server.url` cho production" của Capacitor là chuyện duyệt lên chợ ứng dụng. Ở đây không lên chợ. Riêng TestFlight cho người ngoài có Beta App Review: app có phần native thật (mã máy, định vị native có cờ giả, trang báo mất mạng đóng gói sẵn) để giảm rủi ro bị loại vì "chỉ là trang web". Bị loại thì dùng Ad Hoc (tối đa 100 máy mỗi năm), hoặc chủ dự án đăng ký Apple Developer Enterprise Program.
- Cầu nối plugin của Capacitor vẫn được nạp vào trang tải từ `server.url` (live reload chạy đúng cơ chế này). Phía web gọi plugin qua `@capacitor/core` `registerPlugin`; mở trên trình duyệt thường thì `Capacitor.isNativePlatform()` là false và mọi đường app được bỏ qua.
- `allowNavigation` chỉ gồm tên miền SVN. Link ngoài mở bằng trình duyệt hệ thống. Mất mạng hoặc máy chủ lỗi thì hiện trang `offline.html` đóng gói trong app, có nút Thử lại.

## Nhận diện điện thoại trong app

- **Mã máy (`ma_thiet_bi`):**
  - Android: `Settings.Secure.ANDROID_ID`. Từ Android 8 mã này duy nhất theo (khoá ký app, người dùng, máy), còn nguyên khi gỡ cài lại, chỉ đổi khi khôi phục cài đặt gốc.
  - iPhone: một UUID sinh lần đầu và cất vào Keychain. Mã này còn nguyên khi gỡ cài lại, chỉ mất khi xoá sạch máy. Không dùng `identifierForVendor`, vì gỡ app thì nó đổi.
  - Native tính SHA-256 hex của mã gốc rồi mới đưa cho trang web. Máy chủ băm thêm một lần nữa (`bam_ma`) rồi mới lưu, giống cách lưu cookie.
- App gửi trên MỌI request API ba header:
  - `X-Ma-Thiet-Bi: <64 hex>`
  - `X-He-Dieu-Hanh: android|ios`
  - `X-App-Phien-Ban: <x.y.z>`
- Có header `X-App-Phien-Ban` thì request được coi là từ app. Cookie `cham_cong_may` vẫn dùng như web, vì WebView cùng nguồn nên giữ cookie bình thường. Mã máy là lớp nhận diện thứ hai, đứng trên cookie.
- Vân tay đợt 2 vẫn tính trong WebView và gửi như web. WebView Android cùng nhân Blink với Chrome, WKWebView cùng nhân với Safari, nên vân tay app và web trên cùng máy dự kiến trùng nhau. Phải đo trên máy thật (xem Kế hoạch thử).

## Luật (đánh tiếp từ đợt 2)

H. **Mỗi điện thoại một người, trong app.** Chặn sớm, trả 400, không tạo gì: `X-Ma-Thiet-Bi` khớp một máy `dang_dung` hoặc `cho_duyet` của NGƯỜI KHÁC thì báo "Điện thoại này đang là máy chấm công của người khác. Hãy chấm công trên điện thoại của bạn." Đăng xuất rồi đăng nhập tài khoản khác trong app trên cùng máy rơi vào luật này. Mã máy là mã phần cứng thật, không trùng giữa hai máy, nên luật này chặn hẳn chứ không chỉ giữ chờ duyệt như vân tay.

I. **Cài lại app không phải xin duyệt.** Cookie không khớp (gỡ cài lại, xoá dữ liệu app), nhưng `X-Ma-Thiet-Bi` khớp máy `dang_dung` của CHÍNH người đó: dùng máy đó, sinh mã cookie mới, ghi đè `token_hash`, đặt lại cookie, ghi lượt chấm. Nhật ký `rebind_attendance_device`. Mã máy khớp yêu cầu `cho_duyet` của chính mình thì báo như luật E.

J. **Chuyển từ web sang app trên cùng điện thoại thì tự chuyển.** Đủ cả bốn điều kiện sau thì app thành máy `dang_dung` ngay (như tự nhận), máy web chuyển `thu_hoi` với ghi chú "Chuyển sang app", nhật ký `auto_switch_attendance_device`, không đẩy SSE:
1. Người đó đang có máy `dang_dung` loại `web` mà User-Agent là điện thoại.
2. Lượt chấm đến từ app, có vân tay, và vân tay đó TRÙNG vân tay của máy web ấy.
3. Không có máy `dang_dung` hay `cho_duyet` nào của người khác trùng vân tay đó.
4. Lượt chấm đã qua đủ kiểm tra giờ, toạ độ, sai số, trong vùng.

Thiếu một điều kiện thì theo luật C (gửi yêu cầu đổi máy). Luật này có để người đang chấm web trên điện thoại của mình mà cài app thì chuyển được ngay, không đổ cả vào hàng chờ duyệt. Rủi ro: người khác cầm điện thoại cùng đời, có mật khẩu của A, chiếm được máy của A mà không qua duyệt. Bù lại, máy cũ của A bị thu hồi nên A thấy ngay ở lần chấm sau, còn người duyệt thấy dòng "Tự chuyển sang app" trong Đang dùng.

K. **Trình duyệt trùng điện thoại đã cài app của người khác ⇒ chặn web.** Lượt chấm WEB (không có header app) mà `van_tay` trùng `van_tay` của một máy loại `app` đang `dang_dung` hoặc `cho_duyet` của NGƯỜI KHÁC thì coi trình duyệt này là máy chấm công của người khác. Chặn sớm, trả 400, không tạo gì, dùng đúng lời và trạng thái của luật E: `trang_thai_may_nay = "cua_nguoi_khac"`, lời "Máy này đang là máy chấm công của người khác. Hãy chấm công trên máy của bạn." Không nêu tên người kia. `may_cham.trung_may_app = true` để web thêm một dòng chữ nhỏ "Đây là điện thoại của bạn? Cài app rồi chấm trong app." có link Tải app; không có khung hay nút riêng (chủ dự án 06/12: lời riêng của luật K khó hiểu).

Luật này xét ở MỌI lượt chấm web, không chỉ lúc nhận máy, nên máy web đã duyệt trước đó cũng bị chặn ngay khi người khác cài app trên cùng điện thoại. `GET /me/status` cũng áp luật này để khoá nút sẵn: trình duyệt gửi vân tay qua header `X-Van-Tay`.

Vì sao chặn hẳn được: máy app gắn với mã phần cứng thật, còn vân tay trình duyệt trên cùng điện thoại trùng vân tay WebView của app (cùng nhân trình duyệt).
- Ca gian lận: B mở web trên điện thoại của A. Web bị chặn. App trên máy đó là của A nên B cũng bị chặn theo luật H.
- Ca oan: B dùng điện thoại riêng nhưng cùng đời với điện thoại của A nên trùng vân tay. B cài app là chấm được, vì app nhận theo mã phần cứng riêng của máy B. Lời báo chỉ đúng hướng đó.

Trùng vân tay giữa hai máy web vẫn theo luật D đợt 2 (giữ chờ duyệt), không chặn.

L. **GPS giả trong app.** Native trả kèm toạ độ một cờ `gps_gia`:
- Android: `Location.isMock()` (API 31+), máy cũ hơn dùng `LocationCompat.isMock()`.
- iPhone: iOS 15+ có `CLLocation.sourceInformation.isSimulatedBySoftware || isProducedByAccessory`; iOS cũ hơn thì false.

`gps_gia = true` thì máy chủ từ chối trước mọi kiểm tra khác (400): "Điện thoại đang dùng vị trí giả. Tắt ứng dụng giả vị trí rồi chấm lại." Ghi nhật ký `fake_gps_attempt` kèm toạ độ, không tạo lượt chấm hay yêu cầu nào. Trong app, phía web BẮT BUỘC lấy vị trí qua plugin native, không dùng `navigator.geolocation`.

M. **App quá cũ.** `X-App-Phien-Ban` nhỏ hơn "phiên bản app tối thiểu" trong cấu hình thì `POST /check` trả 400: "Bản app đã cũ. Hãy tải bản mới." Thiếu hoặc sai dạng `X-Ma-Thiet-Bi` khi có `X-App-Phien-Ban` thì cũng 400: "App không đọc được mã điện thoại. Cài lại app."

N. **Vân tay trùng với máy đang dùng (vá lỗ hở đợt 2, áp cho cả web và app).** Đợt 2 chỉ báo trùng ở dòng `cho_duyet`, còn máy `dang_dung` từ đợt 1 chưa có vân tay thì được điền vân tay ở lượt chấm sau mà không ai so. Nay `trung_voi` tính cho cả dòng `dang_dung` và `cho_duyet`: là tên những người khác có máy `dang_dung` hoặc `cho_duyet` cùng vân tay, so cả máy web lẫn app. Dòng nào có `trung_voi` thì hiện cảnh báo cam ở cả hai chip Chờ duyệt và Đang dùng. Hai máy cùng loại `app` mà khác `ma_thiet_bi` chắc chắn là hai điện thoại khác nhau, nên không cảnh báo trùng giữa chúng. Ngoài luật K, vân tay chỉ để cảnh báo hoặc giữ chờ duyệt.

Thứ tự kiểm trong `POST /check`:
1. M (app cũ hoặc thiếu mã máy).
2. L (GPS giả).
3. K (web trùng vân tay điện thoại đã cài app của người khác).
4. E và H (chặn sớm theo cookie và mã máy).
5. Giờ, ca, toạ độ, sai số, vùng như cũ.
6. `chon_may_de_ghi`: I, J, rồi B, C, D.

`GET /me/status` áp K, H, M để khoá nút sẵn, kèm đúng lời trên.

## Dữ liệu

Migration mới trong `backend/app/db_migrations.py` (có guard, chạy lại không lỗi). Ghi đủ vào `docs/DB_SCHEMA.md`:

- `attendance_devices` thêm bốn cột:
  - `loai` String(8) NOT NULL, mặc định `'web'`: `web` | `app`.
  - `he_dieu_hanh` String(10) NULL: `android` | `ios`, chỉ máy app.
  - `ma_thiet_bi` String(64) NULL, có index: `bam_ma` của header, chỉ máy app. KHÔNG unique, vì một điện thoại có thể có lịch sử nhiều dòng (bị từ chối, bị thu hồi, rồi đổi chủ).
  - `phien_ban_app` String(20) NULL: phiên bản app ở lượt dùng gần nhất.
- Bảng mới `attendance_app_config`, một dòng. KHÔNG đặt tên `attendance_settings`, vì migration đợt 2 có `DROP TABLE IF EXISTS attendance_settings`. Các cột:
  - `id`
  - `phien_ban_toi_thieu` String(20) NOT NULL default `'1.0.0'`
  - `apk_key` String(300) NULL: khoá tệp trong `storage.py`
  - `apk_phien_ban` String(20) NULL
  - `apk_ten_tep` String(200) NULL
  - `apk_kich_thuoc` Integer NULL
  - `link_ios` String(500) NULL: link TestFlight công khai
  - `updated_by` Integer NULL
  - `updated_at`
- Nhãn nhật ký mới trong `audit_registry.py`:
  - `rebind_attendance_device`: "Nhận lại máy chấm công sau khi cài lại app"
  - `auto_switch_attendance_device`: "Tự chuyển máy chấm công sang app"
  - `fake_gps_attempt`: "Chấm công bằng vị trí giả"
  - `update_attendance_app_config`: "Sửa cài đặt app"

## API (prefix `/api/attendance`)

- `POST /check` body thêm hai trường:
  - `gps_gia: bool = false`: chỉ có nghĩa khi có `X-App-Phien-Ban`. Từ web thì bỏ qua.

  Router đọc ba header app (và `X-Van-Tay` cho `GET /me/status`) ở mục "Nhận diện điện thoại trong app" rồi chuyển xuống service. Kiểm `X-Ma-Thiet-Bi` đúng 64 hex; sai dạng thì coi như thiếu.
- `GET /me/status` đọc cùng các header đó. Đọc thêm `X-Van-Tay` (64 hex) để áp luật K. Khi có header app, `trang_thai_may_nay` xét cả mã máy theo luật H và I.
- `POST /me/device/cancel` cũng đọc header, để huỷ đúng yêu cầu của điện thoại này.
- `DeviceOut` thêm `loai`, `he_dieu_hanh`, `phien_ban_app`, `tu_chuyen: bool` (máy được tạo theo luật J). `trung_voi` tính theo luật N.
- `GET /app-info`: CÔNG KHAI, không cần đăng nhập. Trả `{ phien_ban_toi_thieu, apk_phien_ban, apk_kich_thuoc, co_apk, link_ios }`.
- `GET /app/android.apk`: CÔNG KHAI. Đọc luồng tệp APK từ `storage` với `Content-Type: application/vnd.android.package-archive` và `Content-Disposition: attachment; filename="sao-viet-nhat-<phien_ban>.apk"`. Chưa có tệp thì 404.
- `GET /app-config` (ô quyền `cham_cong:approve_devices`): chỉ đọc. `PUT /app-config` và `POST /app-config/apk` đã bỏ ngày 06/12/2026; xem mục "Phát bản tự động, không ô nhập".

Kiểm phiên bản bằng so sánh số theo từng phần x.y.z, không so chuỗi.

## Phía web (frontend chung, chạy cả trong app)

- `frontend/src/lib/appVo.ts` (mới) có các hàm:
  - `trongApp()`: `Capacitor.isNativePlatform()`.
  - `thongTinApp()`: Promise của `{ maThietBi, heDieuHanh, phienBan }`, gọi plugin `ThietBi` một lần rồi nhớ.
  - `viTriApp()`: Promise của `{ latitude, longitude, accuracy, gpsGia }`, gọi plugin `ViTriThat.layViTri()`.

  Thêm phụ thuộc `@capacitor/core` vào `frontend/package.json`.
- Api client: khi `trongApp()` thì gắn ba header vào mọi request.
- `MyCheckInTab.tsx`:
  - Trong app thì lấy vị trí bằng `viTriApp()` và gửi `gps_gia`; ngoài app giữ `navigator.geolocation`.
  - Ngoài app: `GET /me/status` gửi header `X-Van-Tay`. Bị chặn theo luật K hoặc M thì vòng nút hiện đúng lời máy chủ kèm nút "Tải app" mở `#tai-app`.
  - Lỗi quyền vị trí trong app: báo "Hãy cho phép app dùng vị trí trong Cài đặt của điện thoại."
- Trang công khai `#tai-app`, bắt trước cổng đăng nhập theo khuôn `#s=` của `PublicScanPage`:
  - Tự nhận Android hay iPhone theo UA, nút chính là đúng nền tảng.
  - Android: nút "Tải app Android (bản x.y.z, 8 MB)" và 3 bước bật "Cho phép cài ứng dụng không rõ nguồn".
  - iPhone: nút "Cài TestFlight" rồi "Mở link mời", và 3 bước. Chưa có link thì ghi "Chưa có bản iPhone".
  - Không lộ dữ liệu nội bộ nào.
- Tab "Máy chấm công":
  - Thêm cột "Loại", ghi "Web" hoặc "App Android 1.0.2" / "App iPhone 1.0.2".
  - Cảnh báo cam `trung_voi` ở cả chip Đang dùng.
  - Cột duyệt của máy `tu_chuyen` ghi "Tự chuyển sang app".
  - Nút "Bản app" ở thanh công cụ của tab mở hộp chỉ đọc. Nội dung theo mục "Phát bản tự động, không ô nhập".
  - Nút chỉ hiện với ô `cham_cong:approve_devices`.
- Tài liệu: `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex` mục 4.3 "Máy chấm công" thêm các luật H–N bằng lời dễ hiểu, hộp Cài đặt app, trang Tải app, và chụp lại hình. Cuốn hướng dẫn nhân viên có phần chấm công thì thêm "Cài app" (đọc `.agents/rules/pdf-docs.md` để biết cuốn nào).

## Vỏ app (`mobile/` ở gốc repo)

- Capacitor (bản ổn định mới nhất), `appId` `vn.saovietnhat.erp`, tên hiển thị trên điện thoại "Sao Việt Nhật" (app của cả phần mềm, chấm công chỉ là một phần).
- `capacitor.config.ts`:
  - `server.url` lấy từ biến build `SVN_URL` (mặc định production), `allowNavigation` theo tên miền đó, `server.errorPath` = `offline.html`.
  - `webDir` = `www`, chỉ có `offline.html` và icon.
  - Trang mở đầu: `<SVN_URL>/` (trang chủ như web, không mở thẳng màn chấm công).
- Plugin native viết tại chỗ trong dự án app, không kéo plugin bên thứ ba:
  - `ThietBi.layThongTin()`: trả `{ maThietBi (sha256 hex), heDieuHanh, phienBan }`. Phiên bản lấy từ `versionName` hoặc `CFBundleShortVersionString`.
  - `ViTriThat.layViTri({ doChinhXacCao: true, hetGioMs: 15000 })`: trả `{ latitude, longitude, accuracy, gpsGia }`, tự xin quyền vị trí khi dùng.
    - Android dùng `FusedLocationProviderClient.getCurrentLocation(PRIORITY_HIGH_ACCURACY)`.
    - iPhone dùng `CLLocationManager.requestLocation`.
    - Bị từ chối quyền thì lỗi mã `TU_CHOI_QUYEN`, hết giờ thì `HET_GIO`.
- Quyền:
  - Android: `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`.
  - iPhone: `NSLocationWhenInUseUsageDescription` = "App dùng vị trí để xác nhận bạn đang ở điểm chấm công."
  - Không xin vị trí nền.
- Icon và màn chờ lấy logo Sao Việt Nhật đang có ở frontend.
- `.github/workflows/app-build.yml`, chỉ chạy bằng `workflow_dispatch`, có hai việc:
  - Android (ubuntu): JDK 17, Android SDK, `npx cap sync android`, `./gradlew assembleRelease`. Ký bằng keystore lấy từ secret (`ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`). Tải APK lên artifact.
  - iOS (macos): `npx cap sync ios`, `xcodebuild archive`, rồi export và tải lên TestFlight bằng App Store Connect API key (`ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_KEY_P8_B64`) và chứng chỉ ký (`IOS_DIST_CERT_P12_B64`, `IOS_DIST_CERT_PASSWORD`, `IOS_PROFILE_B64`). Thiếu secret thì việc iOS bỏ qua và báo rõ, không làm đỏ việc Android.
- `mobile/README.md` là sổ tay vận hành, gồm:
  - Tạo keystore một lần, cất ngoài repo và đưa vào secret. Mất keystore thì không cập nhật được APK đã cài, phải gỡ ra cài lại, và mã máy Android đổi.
  - Đăng ký Apple Developer (99 USD/năm).
  - Tạo app trên App Store Connect và nhóm TestFlight người ngoài, lấy link công khai.
  - Build mỗi bản mới: tăng `versionName` / `versionCode` và `CFBundleShortVersionString`.
  - Tải APK lên màn Cài đặt app.
  - Bản TestFlight hết hạn sau 90 ngày, nên phải build lại trước hạn.
- Không commit keystore, chứng chỉ, khoá API, `google-services.json`. Thêm chúng vào `.gitignore`.

## Kế hoạch thử

Tự động:
- Pytest cho từng luật H–N:
  - H chặn và không tạo dòng.
  - I nhận lại và đổi `token_hash`.
  - J tự chuyển khi đủ bốn điều kiện; mỗi điều kiện thiếu thì thành `cho_duyet`.
  - K: web trùng vân tay máy app của người khác thì bị chặn ở `/check` và `/me/status`; trùng máy app của chính mình, hoặc trùng máy web của người khác, thì không bị K chặn.
  - L từ chối và ghi nhật ký, cờ `gps_gia` từ web bị bỏ qua.
  - M so phiên bản theo từng phần ("1.10.0" > "1.9.0").
  - N `trung_voi` ở dòng `dang_dung`.
  - `/app-info` và `/app/android.apk` không cần đăng nhập. `/app-config` cần ô quyền.
  - Migration chạy hai lần không lỗi.
- Vitest cho `appVo.ts` khi không có Capacitor.
- `npx tsc --noEmit`.

Bấm thử trên dev-browser bằng chuột và phím:
- Hộp Cài đặt app: tải một tệp `.apk` giả lên, đổi phiên bản tối thiểu.
- Trang `#tai-app` ở chế độ chưa đăng nhập, khổ 375 px.
- Web điện thoại (UA Android, khổ 375) cùng vân tay với điện thoại giả đã cài app cho người khác: nút chấm bị khoá đúng lời, có nút "Tải app". Đổi vân tay thì chấm như thường.
- Giả lập app bằng cách tiêm `window.Capacitor` giả với plugin trả mã máy cố định trong một kịch bản Playwright, để chạy luồng H, I, J, L qua UI thật.
- Tab Máy chấm công: cột Loại, cảnh báo cam ở chip Đang dùng, khổ 1180 và 375.

Trên máy thật (KHÔNG làm được ở máy dev này, chủ dự án hoặc người được giao làm sau khi có build):
- So vân tay app với vân tay Chrome, Samsung Internet và Cốc Cốc trên cùng Android; app iPhone với Safari trên cùng iPhone. Nếu lệch thì luật J không tự chuyển (về luật C), không sai an toàn, chỉ thêm việc duyệt.
- Bật ứng dụng giả vị trí (Fake GPS trên Android, Xcode simulate location trên iPhone) thì app phải bị từ chối.
- Gỡ cài lại app thì vẫn chấm được, không phải duyệt (luật I).
- Đăng nhập tài khoản thứ hai trong app trên cùng máy thì bị chặn (luật H).

## Gói việc

| Gói | Nội dung | Phụ thuộc | Người làm |
| --- | --- | --- | --- |
| G1 Máy chủ | Migration + model + DB_SCHEMA; luật H–N trong `may_cham_cong.py` / `attendance_service.py`; router đọc header; `/app-info`, `/app/android.apk`, `/app-config`, `/app-config/apk`; nhãn nhật ký; pytest | — | session Sonnet medium |
| G2 Web | `appVo.ts`, header trong api client, `MyCheckInTab` (vị trí native, `X-Van-Tay`, nút Tải app khi bị chặn), trang `#tai-app`, tab Máy chấm công (cột Loại, cảnh báo ở Đang dùng, hộp Cài đặt app), tài liệu `.tex` + chụp hình | hợp đồng API ở trên; bấm thử cần G1 | session Sonnet medium, sau G1 |
| G3 Vỏ app | `mobile/` Capacitor, hai plugin native Android (Kotlin) + iOS (Swift), `offline.html`, icon, workflow `app-build.yml`, `mobile/README.md`, `.gitignore` | hợp đồng plugin ở trên | session Sonnet medium, song song G1 |
| G4 Bấm thử | Kịch bản Playwright với `window.Capacitor` giả + bấm tay các luồng ở Kế hoạch thử | G1 + G2 | session Haiku low, điều phối tự rà ảnh |

Commit theo gói, tiền tố `feat(cham-cong)` / `feat(app-cham-cong)`. Không push khi chủ dự án chưa bảo.

## Giả định đã tự chốt

- APK lưu trong kho tệp đang có (`storage.py`) và được tải lên từ màn Cài đặt app, không sửa nginx hay docker-compose, không cần SSH lên VPS cho mỗi bản mới.
- App nạp cả ERP, mở thẳng màn chấm công; người dùng vẫn đi được các màn khác như trên web điện thoại.
- iPhone phát qua TestFlight người ngoài (tối đa 10.000 người, bản sống 90 ngày); Ad Hoc là đường dự phòng.
- Máy này không có JDK hay Android SDK, và không có máy Mac: không build thử được APK hay IPA tại chỗ. Việc build chạy trên GitHub Actions sau khi push workflow, và cần secret do chủ dự án tạo.
