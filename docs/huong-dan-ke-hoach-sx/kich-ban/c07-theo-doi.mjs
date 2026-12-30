// Chương 7: Theo dõi sản xuất (đơn DH003) và Hồ sơ lệnh sản xuất (LSX26-0007).
const BUOC = process.env.BUOC || "1";
export default async ({ page, chup, khoanh, mo }) => {
  await page.addStyleTag({ content: "[data-sonner-toaster]{display:none!important}" }).catch(() => {});
  const b = { x: 244, y: 56, width: 1440 - 244, height: 950 - 56 };
  const ngan = async (chu) => page.locator("main").getByText(chu, { exact: true }).last().evaluate((e) => {
    let p = e; while (p && p.getBoundingClientRect().height < innerHeight * 0.9) p = p.parentElement;
    const r = p.getBoundingClientRect(); return { x: r.x, y: 0, width: Math.min(r.width, innerWidth - r.x), height: innerHeight };
  });
  // Chụp lại riêng ngăn đơn (khsx-61): BUOC=ngan DON=<đơn có lệnh đã xuống xưởng> MON=<mặt hàng cần bung>.
  if (BUOC === "ngan") {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mo("don-hang-ban");
    await page.getByText("Theo dõi sản xuất", { exact: true }).first().click();
    await page.waitForTimeout(3000);
    await page.addStyleTag({ content: "[data-sonner-toaster],.hover-tip,[role=tooltip]{display:none!important}" });
    await page.locator("tbody tr").filter({ hasText: process.env.DON }).first().locator("td").nth(1).click();
    await page.waitForTimeout(3000);
    await page.getByRole("row").filter({ hasText: process.env.MON }).last().click();
    await page.waitForTimeout(1500);
    await page.mouse.move(1400, 890);
    const x = await page.getByText(/mặt hàng và \d+ lệnh/).first().evaluate((el) => {
      let p = el;
      while (p.parentElement && p.getBoundingClientRect().height < innerHeight * 0.95) p = p.parentElement;
      return Math.max(0, Math.floor(p.getBoundingClientRect().left));
    });
    await chup("khsx-61-ngan-don", { x, y: 0, width: 1440 - x, height: 760 });
    return;
  }
  if (BUOC === "1") {
    await mo("theo-doi-san-xuat");
    await page.getByText("DH003", { exact: true }).first().waitFor({ timeout: 30000 });
    await page.waitForTimeout(1500);
    const dong = page.locator("tr").filter({ hasText: "DH003" }).first();
    await khoanh([
      { loc: page.getByText(/^Tất cả/).first().locator("xpath=..") },
      { loc: page.locator("th").filter({ hasText: /Lệnh\s*SX\s*Kho\s*Giao/ }).first() },
      { loc: dong.locator("td").nth(4) },
      { loc: dong.locator("td").nth(6) },
      { loc: dong.locator("td").nth(7) },
    ]);
    await chup("khsx-60-theo-doi", { x: b.x, y: b.y, width: b.width, height: 380 });
    await dong.click();
    await page.waitForTimeout(3000);
    await chup("khsx-61-ngan-don", await ngan("Tổng quan"));
  } else {
    await mo("lenh-san-xuat");
    await page.getByText("LSX26-0007", { exact: true }).first().waitFor({ timeout: 30000 });
    await page.waitForTimeout(1500);
    const d7 = page.locator("tr").filter({ hasText: "LSX26-0007" }).first();
    await khoanh([
      { loc: page.getByText(/^Tất cả/).first().locator("xpath=..") },
      { loc: d7.locator("td").nth(5) },
      { loc: d7.locator("td").nth(6) },
      { loc: page.locator("tr").filter({ hasText: "LSX26-0008" }).first().locator("td").nth(5) },
    ]);
    await chup("khsx-62-ho-so-lenh", { x: b.x, y: b.y, width: b.width, height: 420 });
    await page.locator("tr").filter({ hasText: "LSX26-0007" }).first().click();
    await page.waitForTimeout(3000);
    await khoanh([
      { loc: page.getByText("Kho và giao", { exact: true }).last().locator("xpath=..") },
      { loc: page.locator("button:visible").filter({ hasText: /In phiếu công nghệ/ }).first() },
      { loc: page.getByText("Hàng đang tới đâu").last() },
      { loc: page.getByText(/Mới giữ được một phần/).last() },
    ]);
    await chup("khsx-63-ngan-ho-so", await ngan("Sản lượng"));
    await page.getByText("Sản lượng", { exact: true }).first().click();
    await page.waitForTimeout(2000);
    await chup("khsx-64-san-luong", await ngan("Sản lượng"));
  }
};
