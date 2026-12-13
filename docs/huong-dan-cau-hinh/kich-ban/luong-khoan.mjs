// Ảnh mục "Lương khoán khối Sản xuất" (chỉ chụp, không lưu gì). Chụp trên app thử SQLite có sẵn tổ
// Dán - nhóm 1 (chỉ tiêu ngày, tổ trưởng ăn chia 5%) và các lần ghi tháng 12/2026:
//   BASE=http://localhost:5197 node ../../huong-dan-viec-cua-to/kich-ban/chup-ui.mjs luong-khoan.mjs ../hinh
// 3g-luong-khoan-co-che: Cấu hình lương > Cơ chế lương theo bộ phận, chọn tổ khối Sản xuất.
// 3g-khoan-theo-to: Lương > Khoán theo tổ của cùng tổ.
const TO = "Dán - nhóm 1";

export default async ({ page, chup, khoanh, mo }) => {
  await page.setViewportSize({ width: 1440, height: 1500 });
  await mo("luong");
  await page.getByRole("button", { name: "Cấu hình lương", exact: true }).click();
  await page.getByRole("button", { name: "Chọn phòng ban cần cấu hình lương" }).click();
  await page.getByRole("option", { name: new RegExp(`^${TO}`) }).click();
  await page.waitForTimeout(1500);
  const the = (ten) => page.locator(".cl-card").filter({ has: page.locator("h3", { hasText: new RegExp(`^${ten}`) }) }).first();
  const note = page.locator(".cl-override-note", { hasText: "tính 2 lương" }).first();
  const chiTieu = the("Chỉ tiêu ngày");
  const toTruong = the("Tổ trưởng");
  await note.evaluate((e) => e.scrollIntoView({ block: "start" }));
  await page.evaluate(() => window.scrollBy(0, -20));
  await page.waitForTimeout(500);
  const a = await note.boundingBox();
  const b = await toTruong.boundingBox();
  const main = await page.locator("main").boundingBox();
  await khoanh([{ loc: note, so: 1 }, { loc: chiTieu, so: 2 }, { loc: toTruong, so: 3 }]);
  await chup("3g-luong-khoan-co-che", { x: main.x, y: Math.max(0, a.y - 16), width: main.width, height: b.y + b.height + 16 - Math.max(0, a.y - 16) });

  await page.getByRole("button", { name: "Khoán theo tổ", exact: true }).click();
  await page.waitForTimeout(1500);
  await page.getByLabel("Tổ", { exact: true }).selectOption({ label: TO });
  await page.waitForTimeout(1500);
  const thanh = page.locator(".lg-toolbar").first();
  const tom = page.locator(".ktt-tom").first();
  const muc = (ten) => page.locator("h3", { hasText: new RegExp(`^${ten}$`) }).first();
  await thanh.evaluate((e) => e.scrollIntoView({ block: "start" }));
  await page.waitForTimeout(500);
  const t = await thanh.boundingBox();
  const soSl = muc("Sổ sản lượng");
  const s = await soSl.boundingBox();
  await khoanh([{ loc: thanh, so: 1 }, { loc: tom, so: 2 }, { loc: muc("Chia cho người"), so: 3 }, { loc: soSl, so: 4 }]);
  await chup("3g-khoan-theo-to", { x: main.x, y: Math.max(0, t.y - 10), width: main.width, height: Math.min(s.y + 232, 1500) - Math.max(0, t.y - 10) });
};
