// Hai ảnh dòng quyền Tính giá: 21-dong-quyen (vai sale) và 71-quyen-tinh-gia (vai Trưởng phòng kinh doanh).
// Bản Hà Phương dùng chung hai ảnh này, chụp xong thì chép sang. Không lưu gì. Chạy trong thư mục này:
//   CHUP_BASE=<frontend thử> node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs quyen-tinh-gia.mjs ../hinh
export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  page.setDefaultTimeout(15000);
  const nghi = (ms = 900) => page.waitForTimeout(ms);
  await page.setViewportSize({ width: 1440, height: 1100 });
  const hang = page.locator(".rdx-perm__row").filter({ has: page.locator(".rdx-perm__mod", { hasText: /^Tính giá/ }) }).first();
  const chip = hang.locator(".rdx-perm__finechip");
  const o = page.locator('.rdx-perm__fine[aria-label="Quyền chi tiết — Tính giá"]');
  const congTac = (cot) => hang.locator(".rdx-perm__cell--act").nth(cot).locator(".switch");
  const vai = async (ten) => {
    await page.reload();
    await mo("phong-ban");
    await page.locator("main").getByText("Phòng Kinh Doanh", { exact: true }).first().click();
    await nghi();
    await page.getByText(/^Vai trò & Quyền/).first().click();
    await nghi();
    await page.getByRole("button", { name: new RegExp(`^${ten}`) }).first().click();
    await nghi(1800);
    const gap = page.locator(".rdx-perm__group:not(.is-open) .rdx-perm__ghead");
    while (await gap.count()) await gap.first().click();
    await chip.click();
    await nghi(600);
    await hang.evaluate((e) => e.scrollIntoView({ block: "center" }));
    await nghi(400);
  };
  const cat = async (anh, tren) => {
    const g = await hang.locator("xpath=ancestor::section[contains(@class,'rdx-perm__group')][1]").boundingBox();
    const a = await hang.boundingBox(), b = await o.boundingBox();
    await chup(anh, { x: g.x - 10, y: a.y - tren, width: g.width + 20, height: b.y + b.height - a.y + tren + 22 });
    await xoaKhoanh();
  };

  await vai("Trưởng phòng kinh doanh");
  await khoanh([{ loc: chip, so: 1 }, { loc: o, so: 2 }]);
  await cat("71-quyen-tinh-gia", 26);

  await vai("sale");
  await khoanh([
    { loc: hang.locator('input[type="checkbox"]').first(), so: 1 },
    { loc: congTac(0), so: 2 },
    { loc: congTac(1), so: 3 },
    { loc: hang.locator(".rdx-perm__scope"), so: 4 },
    { loc: chip, so: 5 },
    { loc: o, so: 6 },
  ]);
  await cat("21-dong-quyen", 56);
};
