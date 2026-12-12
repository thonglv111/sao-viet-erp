// Ba ảnh của cuốn Cấu hình sau khi khuôn có bốn loại (12/12/2026), chỉ chụp, không lưu gì:
// 57-khuon (form Thêm khuôn), 49-cong-doan (tab Thông tin của công đoạn), 50-cong-doan-may (ô Loại khuôn).
// Chạy từ docs/huong-dan-ke-hoach-sx/kich-ban với bản chạy thử (CHUP_BASE, CHUP_USER, CHUP_MK):
//   node chup-ui.mjs ../../huong-dan-cau-hinh/kich-ban/khuon-loai.mjs <thư mục ra>
// CD là mã công đoạn cần khuôn (mặc định CD-BE-T).

export default async ({ page, chup, khoanh }) => {
  const base = process.env.CHUP_BASE || "http://localhost:5173";

  // 57: form Thêm khuôn, khoanh Tên, Khách hàng, Loại.
  await page.goto(`${base}/?man=khuon-be`);
  await page.getByRole("button", { name: /Thêm/ }).first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(800);
  await page.getByRole("button", { name: /Thêm/ }).first().click();
  const dr = page.locator(".rc-drawer");
  await dr.waitFor();
  await page.waitForTimeout(1200);
  await khoanh([{ nhan: "Tên", so: 1 }, { nhan: "Khách hàng", so: 2 }, { nhan: "Loại", so: 3 }]);
  const b57 = await dr.boundingBox();
  await chup("57-khuon", { x: b57.x, y: 0, width: b57.width, height: Math.min(b57.y + b57.height, 950) });
  await page.keyboard.press("Escape");

  // 49 và 50: công đoạn cần khuôn.
  const ma = process.env.CD || "CD-BE-T";
  await page.goto(`${base}/?man=cong-doan`);
  const tim = page.getByPlaceholder(/Tìm mã/);
  await page.locator("tbody tr td").first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(1000);
  const o = page.locator("td").filter({ hasText: new RegExp(`^${ma}$`) }).first();
  for (let lan = 0; lan < 5 && !(await o.isVisible()); lan++) {
    await tim.fill("");
    await tim.pressSequentially(ma, { delay: 80 });
    await o.waitFor({ timeout: 15000 }).catch(() => {});
  }
  await o.click();
  const d2 = page.locator(".rc-drawer");
  await d2.waitFor();
  await page.waitForTimeout(1500);
  const b = await d2.boundingBox();
  await khoanh([{ nhan: "Giai đoạn", so: 1 }, { nhan: "Phòng ban / Tổ phụ trách", so: 2 }]);
  await chup("49-cong-doan", { x: b.x, y: 0, width: b.width, height: Math.min(b.y + b.height, 950) });
  await khoanh([]);
  await page.evaluate(() => {
    const nhan = [...document.querySelectorAll("*")].find((e) => e.children.length === 0 && /Bước này cần khuôn/.test(e.textContent));
    nhan?.scrollIntoView({ block: "start" });
    const body = document.querySelector(".rc-drawer__body");
    if (body) body.scrollTop -= 120;
  });
  await page.waitForTimeout(600);
  await khoanh([{ nhan: "Bước này cần khuôn", so: 1 }, { nhan: "Loại khuôn", so: 2 }, { loc: page.locator(".rc-drawer table").first(), so: 3 }]);
  await chup("50-cong-doan-may", { x: b.x, y: 0, width: b.width, height: Math.min(b.y + b.height, 950) });
};
