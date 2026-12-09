# Sao Việt Nhật: sổ tay vận hành app Android và iPhone

App là một vỏ Capacitor nạp thẳng trang chủ ERP (hiện mặc định là STAGING, `https://stgsvn.superbai.io/`) và thêm hai plugin native: mã điện thoại (`ThietBi`) và vị trí có cờ GPS giả (`ViTriThat`). Không đóng gói giao diện web trong app, nên sửa web xong deploy là app có giao diện mới; chỉ khi đổi phần native (thư mục này) mới phải build lại app. Thiết kế đầy đủ: `docs/superpowers/specs/2026-12-05-app-cham-cong-design.md`.

Cấu trúc: `capacitor.config.ts` (địa chỉ ERP, `SVN_URL`), `www/offline.html` (trang báo mất mạng có nút Thử lại), `android/` và `ios/` (dự án native, có sẵn hai plugin), `src/plugins.d.ts` (kiểu TypeScript cho gói web). Plugin Android ở `android/app/src/main/java/vn/saovietnhat/erp/`, plugin iPhone ở `ios/App/App/`.

**Hiện app chỉ trỏ staging** (`https://stgsvn.superbai.io`), production chưa mở phần app. Khi chủ dự án mở cho production thì build lại với `svn_url=https://svn.superbai.io` (hoặc `SVN_URL=https://svn.superbai.io npx cap sync` khi chạy tay); app đã cài là bản cũ trỏ staging nên người dùng phải cài lại bản mới.

Máy dev Windows không build được app (không có JDK 21, Android SDK, Mac). Việc build chạy trên GitHub Actions bằng workflow `.github/workflows/app-build.yml`.

## Phát bản: tự động, không ai nhập gì

Mỗi lần push nhánh `dev` của repo Sao Việt Nhật, `deploy.yml` tự lo phần app Android:

1. Tính phiên bản từ lịch sử git: `N = git rev-list --count HEAD -- mobile/`, bản là `1.0.N` (`versionName`), số build là `N` (`versionCode`). Bản chỉ tăng khi thư mục `mobile/` có commit mới; sửa web thì app không cần bản mới vì app nạp thẳng trang thật.
2. Hỏi staging (`/api/attendance/app-info`) xem đã có APK `1.0.N` chưa. Có rồi thì bỏ qua build, ghi rõ trong summary của lần chạy. Chưa có, hoặc không hỏi được, thì gọi `app-build.yml` build APK ký, artifact tên `apk-staging`.
3. Job deploy chép APK lên VPS, và sau khi web lên (qua kiểm `/api/health`) chạy `python -m app.nap_apk` trong container backend để nạp bản mới. Người dùng tải ở trang `#tai-app`; tab Máy chấm công có hộp "Bản app" chỉ đọc cho người có quyền.
4. Kết quả `app-android` không chặn deploy web: build hoặc nạp app lỗi thì lượt chạy đỏ để thấy, web vẫn chạy bản mới. Production (`main`) và repo In Hà Phương không chạy gì liên quan app.

Muốn có bản mới thì chỉ việc commit thay đổi trong `mobile/` rồi push `dev`. Chạy tay `app-build.yml` (Actions, "Build app Sao Việt Nhật", Run workflow, điền `svn_url`, `version_name`, `version_code`) chỉ dùng để thử hoặc build cho địa chỉ khác; APK ra ở Artifacts, không tự nạp lên máy chủ.

Phiên bản mặc định trong repo (`1.0.0`, build `1`) chỉ dùng khi mở bằng tay trong Android Studio hoặc Xcode; workflow truyền `-PversionName`/`-PversionCode` cho Gradle và `MARKETING_VERSION`/`CURRENT_PROJECT_VERSION` cho Xcode.

Ký APK cần 4 secret của repo (Settings, Secrets and variables, Actions): `ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` (cách tạo ở mục Android bên dưới). Chưa có secret thì job `app-android` đỏ kèm lời chỉ dẫn; deploy web không bị ảnh hưởng.

## Android

### Tạo keystore (một lần duy nhất)

Chạy ở máy nào có JDK, ghi ra NGOÀI repo (ví dụ `D:\bi-mat\sao-viet-nhat.keystore`):

```powershell
keytool -genkeypair -v -keystore sao-viet-nhat.keystore -alias svn -keyalg RSA -keysize 2048 -validity 10000
```

Nhập một mật khẩu mạnh cho keystore và cho khoá (có thể dùng chung). Ghi lại bốn thứ: tệp, mật khẩu keystore, bí danh (`svn`), mật khẩu khoá. Sao lưu ít nhất hai nơi tách biệt (ví dụ ổ đĩa ngoài và kho mật khẩu của công ty).

Đưa vào GitHub, Settings, Secrets and variables, Actions, bốn secret:

- `ANDROID_KEYSTORE_B64`: nội dung tệp keystore mã hoá base64. Windows PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("sao-viet-nhat.keystore")) | Set-Clipboard`, rồi dán.
- `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`.

Không commit keystore. `.gitignore` đã chặn `*.jks`, `*.keystore`, nhưng đừng để sát repo cho chắc.

### Mất keystore thì sao

Không ký lại được. Android chỉ cho cập nhật đè khi cùng khoá ký, nên mọi người dùng phải GỠ app cũ rồi cài bản mới ký bằng khoá mới. Mã điện thoại Android phụ thuộc khoá ký (ANDROID_ID tính theo khoá ký, người dùng, máy), nên sau đó mọi điện thoại đổi mã và phải được duyệt lại. Vì vậy sao lưu keystore là việc bắt buộc, không phải khuyến nghị.

### Cài APK cho người dùng

APK không qua Google Play nên người dùng phải bật "Cho phép cài ứng dụng không rõ nguồn" cho trình duyệt họ dùng để tải. Trang `#tai-app` hướng dẫn 3 bước và có nút tải bản mới nhất. Cập nhật bản mới cũng là tải APK mới và cài đè (cùng khoá ký nên giữ nguyên dữ liệu). Không có bước tải APK lên tay: deploy staging tự nạp.

## iPhone

### Tài khoản và ứng dụng

1. Đăng ký Apple Developer Program (99 USD/năm, tài khoản tổ chức cần mã D-U-N-S). Hết hạn thì không đẩy được bản mới và các bản TestFlight đang có ngừng chạy.
2. Trên App Store Connect, My Apps, tạo app mới: Bundle ID `vn.saovietnhat.erp` (đăng ký Bundle ID này ở Certificates, Identifiers & Profiles trước), tên "Sao Việt Nhật", ngôn ngữ chính Tiếng Việt.
3. Ở Certificates, Identifiers & Profiles:
   - Tạo chứng chỉ phân phối "Apple Distribution", xuất ra tệp `.p12` kèm mật khẩu (Keychain Access trên một máy Mac, hoặc tạo CSR bằng `openssl` rồi ghép p12).
   - Tạo hồ sơ cấp phép (Profile) loại "App Store Connect" cho Bundle ID trên, dùng đúng chứng chỉ vừa tạo, tải về tệp `.mobileprovision`.
4. Ở App Store Connect, Users and Access, Integrations, App Store Connect API: tạo khoá với quyền App Manager, tải tệp `.p8` (chỉ tải được một lần), ghi Key ID và Issuer ID.

### Secret cho GitHub Actions

`ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_KEY_P8_B64` (base64 của tệp `.p8`), `IOS_DIST_CERT_P12_B64` (base64 của `.p12`), `IOS_DIST_CERT_PASSWORD`, `IOS_PROFILE_B64` (base64 của `.mobileprovision`). Thiếu bất kỳ cái nào thì job iPhone tự bỏ qua kèm thông báo, job Android không bị ảnh hưởng. Có đủ secret thì job iPhone chạy trong cùng chuỗi với job Android mỗi khi deploy staging build app.

Chứng chỉ phân phối và hồ sơ cấp phép có hạn (thường một năm); hết hạn thì tạo lại và cập nhật hai secret tương ứng.

### TestFlight cho người ngoài và link công khai

Nhân viên không nằm trong tài khoản Apple của công ty nên dùng nhóm thử nghiệm bên ngoài (External Testing):

1. Ở App Store Connect, app, TestFlight, thêm nhóm bên ngoài (External Group).
2. Chọn bản build (lần đầu cần điền thông tin thử nghiệm và gửi Beta App Review, Apple duyệt thường trong 1 đến 2 ngày; các bản sau thường được duyệt nhanh hơn).
3. Bật Public Link cho nhóm, đặt giới hạn số người (tối đa 10.000), copy link.
4. Đặt link vào biến repo `IOS_TESTFLIGHT_LINK` (Settings, Secrets and variables, Actions, tab Variables). Deploy staging truyền biến này cho máy chủ, trang `#tai-app` sẽ hiện nút mở link cho người dùng iPhone. Không còn ô nhập link trong ERP.

Người dùng cài app TestFlight của Apple, mở link mời, bấm Cài đặt.

Nếu Apple loại bản vì "chỉ là trang web": app đã có phần native thật (mã máy, định vị có cờ giả, trang báo mất mạng đóng gói). Vẫn bị loại thì hai đường dự phòng: phát Ad Hoc (tối đa 100 máy mỗi năm, phải đăng ký UDID từng máy) hoặc đăng ký Apple Developer Enterprise Program.

### Bản TestFlight hết hạn sau 90 ngày

Mỗi bản build chỉ chạy được 90 ngày kể từ lúc tải lên. Deploy chỉ build lại khi `mobile/` đổi, nên phải chủ động: commit một thay đổi nhỏ trong `mobile/` (số build tự tăng) hoặc chạy tay `app-build.yml` với `version_code` lớn hơn bản trước, để có bản mới trên TestFlight TRƯỚC khi bản cũ hết hạn, nếu không app ngừng mở được trên iPhone. Đặt nhắc lịch ở mốc 75 ngày sau mỗi lần phát.

## Mã điện thoại và vị trí (cho người viết gói web)

Trang web gọi plugin bằng `registerPlugin` của `@capacitor/core`, kiểu ở `src/plugins.d.ts`:

- `ThietBi.layThongTin()` trả `{ maThietBi, heDieuHanh, phienBan }`. `maThietBi` là SHA-256 hex 64 ký tự. Android: `ANDROID_ID`. iPhone: UUID sinh lần đầu cất Keychain (còn khi gỡ cài lại app, mất khi xoá sạch máy).
- `ViTriThat.layViTri({ doChinhXacCao, hetGioMs })` trả `{ latitude, longitude, accuracy, gpsGia }`, tự xin quyền khi dùng. Lỗi có `code` là `TU_CHOI_QUYEN` hoặc `HET_GIO`.
- Mở trên trình duyệt thường thì `Capacitor.isNativePlatform()` là false, đừng gọi hai plugin.

## Thử tại chỗ

Trong thư mục `mobile/`:

```powershell
npm install
npm run typecheck
$env:SVN_URL = "https://svn.superbai.io"; npx cap sync
```

`cap sync` tạo lại cấu hình trỏ đúng `SVN_URL` (thư mục `android/app/src/main/assets` và `ios/App/App/capacitor.config.json` là tệp sinh ra, đã nằm trong `.gitignore`). Chạy thử trên máy: Android Studio mở `mobile/android` (JDK 21), Xcode mở `mobile/ios/App/App.xcodeproj`.

Đổi logo: thay `assets/icon-only.png` và `assets/logo.png` (1024 điểm ảnh vuông càng tốt) rồi chạy `npx capacitor-assets generate --iconBackgroundColor "#ffffff" --splashBackgroundColor "#ffffff"`.

## Việc phải làm trên máy thật (chưa kiểm được ở máy dev)

Build thật trên GitHub Actions lần đầu có thể lộ lỗi biên dịch Kotlin/Swift hoặc cấu hình ký, vì mã native ở đây mới được soát bằng mắt. Lần chạy đầu: chạy Android trước, đọc log nếu đỏ; sau đó mới lo iPhone. Các phép thử trên điện thoại thật nằm ở mục "Kế hoạch thử" của spec.
