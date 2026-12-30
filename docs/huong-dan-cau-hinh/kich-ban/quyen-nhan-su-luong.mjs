// Năm ảnh ma trận quyền: 31-quyen-nhan-su, 3d-quyen-cham-cong, 3d-quyen-nghi-phep, 3d-quyen-luong,
// 72-quyen-bao-gia. Mỗi ảnh là một dòng mở quyền chi tiết: khoanh 1 chip "chi tiết", khoanh 2 bảng ô.
// Chụp lại 26/12/2026 sau khi đổi tên các ô quản lý, gỡ ô Duyệt báo giá và Duyệt yêu cầu cập nhật.
// Chạy trong thư mục này, dùng khung chụp của cuốn Kế hoạch SX:
//   node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs quyen-nhan-su-luong.mjs ../hinh
// Mở hộp Thêm vai trò rồi bỏ đi, không lưu gì. CHI=3d-quyen-cham chụp riêng một ảnh.
// Ảnh Chấm công cần bản chạy bật KHUON_MAT (đủ 11 ô).

const ANH = [
  ["31-quyen-nhan-su", "Hồ sơ nhân sự"],
  ["3d-quyen-cham-cong", "Chấm công"],
  ["3d-quyen-nghi-phep", "Nghỉ phép"],
  ["3d-quyen-luong", "Lương"],
  ["72-quyen-bao-gia", "Báo giá in ấn"],
];

export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  page.setDefaultTimeout(8000);
  await page.setViewportSize({ width: 1440, height: 950 });
  for (const [ten, man] of ANH.filter(([t]) => !process.env.CHI || t.startsWith(process.env.CHI))) {
    await page.reload();
    await mo("phong-ban");
    await page.getByText(/^Vai trò & Quyền/).first().click();
    await page.getByText("Vai trò", { exact: true }).last().click();
    const hop = page.getByRole("dialog");
    await hop.waitFor();
    await hop.getByPlaceholder(/Trưởng phòng/).fill("Trưởng phòng");
    const hang = hop.locator(".rdx-perm__row").filter({ has: page.getByText(man, { exact: true }) }).first();
    // Dòng Báo giá nằm trong nhóm Kinh doanh đang gập.
    if (!(await hang.count())) await hop.getByText("Kinh doanh", { exact: true }).first().click();
    await hang.locator('input[type="checkbox"]').first().check();
    const pv = hang.locator(".rdx-perm__scope").first();
    if (await pv.count()) {
      if ((await pv.evaluate((e) => e.tagName)) === "SELECT") await pv.selectOption({ label: "Tất cả" });
      else if (!(await pv.innerText()).includes("Tất cả")) {
        await pv.click();
        await page.getByText("Tất cả", { exact: true }).last().click();
      }
    }
    const chip = hang.locator(".rdx-perm__finechip");
    await chip.click();
    const bang = hang.getByRole("group", { name: `Quyền chi tiết — ${man}` });
    await bang.waitFor();
    for (const o of await bang.locator('input[type="checkbox"], [role="switch"]').all()) {
      const bat = (await o.getAttribute("aria-checked")) === "true" || (await o.isChecked().catch(() => false));
      if (!bat && !(await o.isDisabled())) await o.click({ force: true });
    }
    await bang.evaluate((e) => e.scrollIntoView({ block: "center" }));
    await page.mouse.move(0, 0);
    await page.waitForTimeout(500);
    await khoanh([{ loc: chip, so: 1 }, { loc: bang, so: 2, pad: 6 }]);
    const h = await hang.boundingBox();
    const b = await bang.boundingBox();
    const y0 = h.y - 34;
    await chup(ten, { x: h.x - 14, y: y0, width: h.width + 28, height: b.y + b.height + 34 - y0 });
    await xoaKhoanh();
  }
};
