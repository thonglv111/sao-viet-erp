// Ba ảnh của cuốn Cấu hình (24/12/2026), chỉ chụp, không lưu gì:
// 41-don-vi-them (form Thêm đơn vị: Tạo mới trước, quy đổi sau) 49-cong-doan (gợi ý ô Tổ phụ trách),
// 50-cong-doan-may (ô khuôn và máy, thấy cả gợi ý trên).
// Chạy từ docs/huong-dan-ke-hoach-sx/kich-ban với bản chạy thử (CHUP_BASE, CHUP_USER, CHUP_MK):
//   node chup-ui.mjs ../../huong-dan-cau-hinh/kich-ban/don-vi-cong-doan.mjs <thư mục ra>
// CD là mã công đoạn mở ra chụp (mặc định CD-BE-T).

export default async ({ page, chup, khoanh }) => {
  const base = process.env.CHUP_BASE || "http://localhost:5173";
  const dr = page.locator(".rc-drawer");

  // Form chỉ ba ô: khung thấp để ảnh khỏi thừa khoảng trắng.
  await page.setViewportSize({ width: 1440, height: 440 });
  await page.goto(`${base}/?man=don-vi`);
  await page.getByRole("button", { name: /^Thêm/ }).first().click({ timeout: 30000 });
  await dr.waitFor();
  await page.waitForTimeout(1000);
  await khoanh([
    { nhan: "Mã", so: 1 },
    { nhan: "Tên", so: 2 },
    { loc: dr.getByRole("button", { name: "Tạo mới" }), so: 3 },
    { loc: dr.getByText("Quy đổi & số lượng", { exact: true }).locator("xpath=ancestor-or-self::button[1]"), so: 4 },
  ]);
  const a = await dr.boundingBox();
  await chup("41-don-vi-them", { x: a.x, y: a.y, width: a.width, height: a.height });
  await khoanh([]);

  await page.setViewportSize({ width: 1440, height: 950 });
  const ma = process.env.CD || "CD-BE-T";
  await page.goto(`${base}/?man=cong-doan`);
  await page.locator("tbody tr td").first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(800);
  const o = page.locator("td").filter({ hasText: new RegExp(`^${ma}$`) }).first();
  if (!(await o.isVisible())) {
    await page.getByPlaceholder(/Tìm mã/).pressSequentially(ma, { delay: 80 });
    await o.waitFor({ timeout: 15000 });
  }
  await o.click();
  await dr.waitFor();
  await page.waitForTimeout(1500);
  const b = await dr.boundingBox();
  await khoanh([{ nhan: "Giai đoạn", so: 1 }, { nhan: "Phòng ban / Tổ phụ trách", so: 2 }]);
  await chup("49-cong-doan", { x: b.x, y: 0, width: b.width, height: 563 });
  await khoanh([]);

  // 50: cùng tab, kéo xuống ô khuôn. CD2 (tổ, cách nhau dấu phẩy) tick thêm trên form cho thấy nhãn "chọn đầu".
  for (const t of (process.env.CD2 || "").split(",").filter(Boolean)) await dr.getByText(t, { exact: true }).click();
  await page.evaluate(() => {
    const nhan = [...document.querySelectorAll("*")].find((e) => e.children.length === 0 && /Bước này cần khuôn/.test(e.textContent));
    nhan?.scrollIntoView({ block: "start" });
    const body = document.querySelector(".rc-drawer__body");
    if (body) body.scrollTop -= 320;
  });
  await page.waitForTimeout(600);
  await khoanh([{ nhan: "Bước này cần khuôn", so: 1 }, { nhan: "Loại khuôn", so: 2 }, { loc: page.locator(".rc-drawer table").first(), so: 3 }]);
  await chup("50-cong-doan-may", { x: b.x, y: 0, width: b.width, height: Math.min(b.y + b.height, 950) });
};
