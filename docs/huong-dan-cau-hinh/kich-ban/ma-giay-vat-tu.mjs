// Ảnh 45-giay và 47-vat-tu: ngăn sửa một dòng Giấy và một dòng Vật tư khác, chỉ mở rồi chụp, không lưu gì.
// Chạy trong thư mục này, dùng khung chụp của cuốn Việc của tổ:
//   BASE=http://localhost:5191 node ../../huong-dan-viec-cua-to/kich-ban/chup-ui.mjs ma-giay-vat-tu.mjs <thu-muc-ra>
// Cần sẵn hai dòng: Giấy BRISTOL-300 (Giấy, định lượng 300, đơn giá 19537) và Vật tư khác NVL-KPUV1402-1
// (ĐVT kg, đơn vị chuyển đổi thùng = 15 và lon = 2,5, một chip riêng "Diện tích phủ UV (%)").
// Chụp lại 15/12/2026 khi bảng Đơn vị chuyển đổi thay ô Đơn vị thêm (tỷ lệ khai ở danh mục).

async function moDong(page, man, ma) {
  await page.goto(`${process.env.BASE ?? "http://localhost:5173"}/?man=${man}`);
  await page.locator("tbody tr td").first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(1500);
  const o = page.locator("td").filter({ hasText: new RegExp(`^${ma}$`) }).first();
  await o.waitFor({ timeout: 15000 });
  await o.click();
  const dr = page.locator(".rc-drawer");
  await dr.waitFor();
  await page.waitForTimeout(1500);
  return dr;
}

export default async ({ page, chup, khoanh }) => {
  let dr = await moDong(page, "giay", "BRISTOL-300");
  await khoanh([
    { nhan: "Loại", so: 1, pad: 6 },
    { nhan: "Định lượng", so: 2, pad: 6 },
    { nhan: "Đơn giá", so: 3, pad: 6 },
    { loc: dr.locator(".bdv"), so: 4 },
    { loc: dr.getByRole("button", { name: "Công thức tính giá" }), so: 5 },
  ]);
  await chup("45-giay", "ngan");

  // Ngăn Vật tư khác dài thêm vì bảng Đơn vị chuyển đổi: kéo cao khung để thấy đủ khối Chip riêng.
  await page.setViewportSize({ width: 1440, height: 1180 });
  dr = await moDong(page, "vat-tu-in-an", "NVL-KPUV1402-1");
  await khoanh([
    { nhan: "Đơn vị tính chính, kho đếm theo đơn vị này", so: 1, pad: 6 },
    { loc: dr.locator(".bdv"), so: 2, pad: 6 },
    { nhan: "Chip riêng của vật tư", so: 3, pad: 6 },
    { loc: dr.getByRole("button", { name: "Công thức tính giá" }), so: 4 },
    { loc: dr.getByRole("button", { name: "Công thức định mức" }), so: 5 },
  ]);
  await chup("47-vat-tu", "ngan");
};
