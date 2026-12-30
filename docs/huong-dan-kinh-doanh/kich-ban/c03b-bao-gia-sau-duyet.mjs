// Chương Báo giá: kd-21 (nửa dưới báo giá nháp), kd-22 (đã gửi khách), kd-24 (khách đồng ý).
// Chỉ MỞ và XEM. Biến môi trường đổi mã báo giá theo dữ liệu đang chạy: BAO_GIA_NHAP, BAO_GIA_GUI, BAO_GIA_DONG_Y.
// Báo giá gửi khách và đồng ý phải còn hạn, không thì đầu trang có thêm dải báo hết hạn.
// Chạy: CHUP_CAO=1000 node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs c03b-bao-gia-sau-duyet.mjs ../hinh

export default async ({ page, chup, khoanh, mo }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const xem = async (ma) => {
    await mo("bao-gia");
    await page.getByText(ma).first().click();
    await page.getByRole("button", { name: "Danh sách" }).or(page.getByText("Danh sách", { exact: true })).first().waitFor();
    await page.waitForTimeout(2000);
    await page.mouse.move(700, 600);
  };
  const DAU = { x: 246, y: 0, width: 1194, height: 200 };
  const nut = (ten) => page.getByRole("button", { name: ten }).first();

  await xem(process.env.BAO_GIA_GUI || "BG26-0006");
  await khoanh([
    { loc: page.getByText("Đã gửi khách", { exact: true }) },
    { loc: nut(/^Khách từ chối/) },
    { loc: nut(/^Khách chốt/) },
  ]);
  await chup("kd-22-bg-gui", DAU);

  await xem(process.env.BAO_GIA_DONG_Y || "BG26-0006");
  await khoanh([{ loc: page.getByText("Khách đồng ý", { exact: true }) }, { loc: nut(/^Tạo đơn hàng/) }]);
  await chup("kd-24-bg-dong-y", DAU);

  // 1600 cho bảng nhiều cột không bị cắt cột cuối.
  await page.setViewportSize({ width: 1600, height: 1000 });
  await xem(process.env.BAO_GIA_NHAP || "BG26-0007");
  await page.mouse.wheel(0, 5000);
  await page.waitForTimeout(1000);
  await khoanh([
    { loc: page.getByText("Điều khoản áp dụng (Gửi khách hàng)") },
    { loc: page.getByText("Hạn hiệu lực báo giá", { exact: true }) },
    { loc: page.getByText("Giá bán đề xuất").first() },
    { loc: page.getByRole("button", { name: "10%", exact: true }).last().locator("xpath=../..") },
  ]);
  await chup("kd-21-bg-duoi", { x: 246, y: 0, width: 1354, height: 1000 });
};
