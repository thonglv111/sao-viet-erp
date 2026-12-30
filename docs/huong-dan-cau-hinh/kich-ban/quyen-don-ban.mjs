// Ảnh 73-quyen-don-ban: ma trận quyền của vai Trợ lý kinh doanh, dòng Đơn hàng bán mở chi tiết
// (hai ô Sửa, hủy đơn đã chốt; Trả lại cọc) và dòng Phiếu giao hàng ngay dưới mở chi tiết
// (hai ô Khách trả hàng; Xem tiền). Ô Xuất hàng cũ không còn ở bản Sao Việt Nhật.
// Chụp lại 26/12/2026. Chạy trong thư mục này, dùng khung chụp của cuốn Kế hoạch SX:
//   node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs quyen-don-ban.mjs ../hinh
// Mở hộp Thêm vai trò rồi bỏ đi, không lưu gì. CHUP_BASE, CHUP_USER, CHUP_MK đổi địa chỉ và tài khoản.

export default async ({ page, chup, khoanh, mo }) => {
  await page.setViewportSize({ width: 1440, height: 1100 });
  await mo("phong-ban");
  await page.getByText(/^Vai trò & Quyền/).first().click();
  await page.getByText("Vai trò", { exact: true }).last().click();
  const hop = page.getByRole("dialog");
  await hop.waitFor();
  await hop.getByPlaceholder(/Trưởng phòng/).fill("Trợ lý kinh doanh");
  await hop.getByText("Kinh doanh", { exact: true }).first().click();
  const hang = (ten) => hop.locator("div, tr, li").filter({ has: page.getByText(ten, { exact: true }) })
    .filter({ has: page.locator('input[type="checkbox"]') }).last();
  const don = hang("Đơn hàng bán");
  const phieu = hang("Phiếu giao hàng");
  await don.locator('input[type="checkbox"]').first().check();
  await don.getByRole("button", { name: /chi tiết/ }).click();
  await page.waitForTimeout(600);
  // Vai Kinh doanh chỉ thao tác đơn nháp: tắt ô Sửa, hủy đơn đã chốt.
  await hop.getByText("Sửa, hủy đơn đã chốt", { exact: true }).last().click();
  // Trợ lý lập phiếu: tích cả dòng Phiếu giao hàng rồi mở chi tiết.
  await phieu.locator('input[type="checkbox"]').first().check();
  await phieu.getByRole("button", { name: /chi tiết/ }).click();
  await page.waitForTimeout(800);

  const tra = hop.getByText("Xem tiền", { exact: true }).last();
  await tra.scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await khoanh([
    { loc: don.getByRole("button", { name: /chi tiết/ }), so: 1 },
    { loc: hop.getByText("Sửa, hủy đơn đã chốt", { exact: true }).last(), so: 2, pad: 4 },
    { loc: hop.getByText(/Trả lại cọc/).first(), so: 3, pad: 4 },
    { loc: hop.getByText("Khách trả hàng", { exact: true }).last(), so: 4, pad: 4 },
    { loc: tra, so: 5, pad: 4 },
  ]);
  const a = await don.boundingBox();
  const b = await tra.boundingBox();
  const d = await hop.boundingBox();
  const y0 = Math.max(0, a.y - 14);
  const y1 = Math.min(1100, b.y + b.height + 60);
  await chup("73-quyen-don-ban", { x: d.x, y: y0, width: d.width, height: y1 - y0 });
};
