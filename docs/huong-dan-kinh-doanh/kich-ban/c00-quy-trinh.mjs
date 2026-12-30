// Ảnh kd-01: sơ đồ màn Kinh doanh > Quy trình kinh doanh. Chỉ xem, không ghi gì. Đăng nhập tài khoản thấy màn này.
// Chạy trong thư mục này:
//   CHUP_BASE=<địa chỉ bản thử> CHUP_USER=admin CHUP_MK=<mật khẩu thử> \
//     node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs c00-quy-trinh.mjs ../hinh
import path from "path";

export default async ({ page, mo }) => {
  // Khung cao đủ để cả sơ đồ nằm trong một ảnh.
  await page.setViewportSize({ width: 1440, height: 1100 });
  await mo("quy-trinh-kinh-doanh");
  await page.locator(".qtkd__khung").screenshot({ path: path.join(process.argv[3], "kd-01-quy-trinh.png") });
  console.log("đã chụp kd-01-quy-trinh");
};
