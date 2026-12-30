// Ảnh ma trận quyền cuốn Cấu hình Sao Việt Nhật: 20, 21, 21c (ba kiểu công tắc Thao tác), 30, 40, 70, 71.
// Không lưu gì. Chạy trong thư mục này:
//   CHUP_BASE=<frontend thử> node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs quyen-svn.mjs ../hinh
// 21c cần vai NV Sales có dòng Khách hàng bật Thêm mà tắt Sửa (đặt sẵn trong CSDL thử) để công tắc bật một phần.
export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  page.setDefaultTimeout(15000);
  const nghi = (ms = 900) => page.waitForTimeout(ms);
  const hang = (goc, ten) => goc.locator(".rdx-perm__row").filter({ has: page.locator(".rdx-perm__mod", { hasText: new RegExp(`^${ten}`) }) }).first();
  const chiTiet = (goc, ten) => goc.locator(`.rdx-perm__fine[aria-label="Quyền chi tiết — ${ten}"]`);
  const moHet = async () => {
    const gap = page.locator(".rdx-perm__group:not(.is-open) .rdx-perm__ghead");
    while (await gap.count()) await gap.first().click();
  };
  const vai = async (phong, tenVai) => {
    await page.reload();
    await mo("phong-ban");
    await page.locator("main").getByText(phong, { exact: true }).first().click();
    await nghi();
    await page.getByText(/^Vai trò & Quyền/).first().click();
    await nghi();
    await page.getByRole("button", { name: new RegExp(`^${tenVai}`) }).first().click();
    await nghi(2000);
    await moHet();
    await nghi();
  };
  const cat = async (ten, dau, cuoi, tren = 26, duoi = 22) => {
    await dau.evaluate((e) => e.scrollIntoView({ block: "center" }));
    await nghi(400);
    const g = await dau.locator("xpath=ancestor::section[contains(@class,'rdx-perm__group')][1]").boundingBox();
    const a = await dau.boundingBox(), b = await cuoi.boundingBox();
    await chup(ten, { x: g.x - 10, y: a.y - tren, width: g.width + 20, height: b.y + b.height - a.y + tren + duoi });
  };
  const moChip = async (ten) => { await hang(page, ten).locator(".rdx-perm__finechip").click(); await nghi(600); };
  const motDong = async (anh, ten, dauTren = 26) => {
    await moChip(ten);
    await hang(page, ten).evaluate((e) => e.scrollIntoView({ block: "center" }));
    await nghi(400);
    await khoanh([{ loc: hang(page, ten).locator(".rdx-perm__finechip"), so: 1 }, { loc: chiTiet(page, ten), so: 2 }]);
    await cat(anh, hang(page, ten), chiTiet(page, ten), dauTren);
    await moChip(ten);
  };
  const congTac = (ten, cot) => hang(page, ten).locator(".rdx-perm__cell--act").nth(cot).locator(".switch");
  await page.setViewportSize({ width: 1440, height: 1100 });

  await vai("Ban giám đốc", "Giám đốc");
  await motDong("30-quyen-phong-ban", "Phòng ban", 62);
  {
    await moChip("Giấy");
    await hang(page, "Giấy").evaluate((e) => e.scrollIntoView({ block: "center" }));
    await nghi(500);
    await khoanh([
      { loc: congTac("Đơn vị & quy đổi", 1), so: 1 },
      { loc: hang(page, "Giấy").locator(".rdx-perm__finechip"), so: 2 },
      { loc: chiTiet(page, "Giấy"), so: 3 },
    ]);
    const nhom = page.locator(".rdx-perm__group", { has: hang(page, "Giấy") }).first();
    const g = await nhom.boundingBox();
    const a = await hang(page, "Đơn vị & quy đổi").boundingBox();
    const y0 = Math.max(0, a.y - 130), y1 = Math.min(1100, a.y + 330);
    await chup("40-quyen-danh-muc", { x: g.x - 10, y: y0, width: g.width + 20, height: y1 - y0 });
  }

  await vai("Kinh doanh", "Trưởng phòng KD");
  await motDong("70-quyen-khach", "Khách hàng");
  await motDong("71-quyen-tinh-gia", "Tính giá");

  await vai("Kinh doanh", "NV Sales");
  {
    await page.setViewportSize({ width: 1440, height: 1350 });
    await page.evaluate(() => { document.querySelectorAll("*").forEach((e) => { e.scrollTop = 0; }); window.scrollTo(0, 0); });
    await nghi(1100);
    const tab = page.getByText(/^Vai trò & Quyền/).first();
    await khoanh([
      { loc: tab, so: 1, pad: 8 },
      { loc: page.getByRole("button", { name: /^NV Sales/ }).first(), so: 2 },
      { loc: page.getByRole("button", { name: /Vai trò$/ }).last(), so: 3 },
      { loc: page.getByRole("button", { name: "Lưu thay đổi" }), so: 4 },
    ]);
    const a = await page.locator("main").getByRole("heading", { name: "Kinh doanh" }).last().boundingBox();
    const l = await page.getByRole("button", { name: "Lưu thay đổi" }).boundingBox();
    const x = (await page.getByRole("button", { name: "Xóa vai trò" }).boundingBox()).x - 40;
    await chup("20-vai-tro", { x, y: a.y - 50, width: 1440 - x - 20, height: l.y + l.height + 16 - a.y + 50 });
    await xoaKhoanh();

    // Ba kiểu của công tắc Thao tác trên ba dòng liền nhau.
    await hang(page, "Đơn hàng bán").evaluate((e) => e.scrollIntoView({ block: "center" }));
    await nghi(500);
    await khoanh([
      { loc: congTac("Đơn hàng bán", 1), so: 1 },
      { loc: congTac("Phiếu giao hàng", 1), so: 2 },
      { loc: congTac("Khách hàng", 1), so: 3 },
    ]);
    await cat("21c-ba-kieu-cong-tac", hang(page, "Đơn hàng bán"), hang(page, "Khách hàng"), 14, 14);
    await xoaKhoanh();

    await moChip("Tính giá");
    const r = hang(page, "Tính giá");
    await r.evaluate((e) => e.scrollIntoView({ block: "center" }));
    await nghi(400);
    await khoanh([
      { loc: r.locator('input[type="checkbox"]').first(), so: 1 },
      { loc: congTac("Tính giá", 0), so: 2 },
      { loc: congTac("Tính giá", 1), so: 3 },
      { loc: r.locator(".rdx-perm__scope"), so: 4 },
      { loc: r.locator(".rdx-perm__finechip"), so: 5 },
      { loc: chiTiet(page, "Tính giá"), so: 6 },
    ]);
    await cat("21-dong-quyen", r, chiTiet(page, "Tính giá"), 56);
  }
};
