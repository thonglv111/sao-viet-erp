// Chương Theo dõi: ảnh kd-40-theo-doi (ngăn đơn ở Theo dõi sản xuất). Chụp lại 26/12/2026.
// Chạy bằng tài khoản sale phụ trách khách; chỉ MỞ và XEM. Biến môi trường DON: đơn đã xuống xưởng.
//   node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs c05b-theo-doi.mjs ../hinh
const DON = process.env.DON || "DH023";

export default async ({ page, chup, khoanh, mo }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  page.setDefaultTimeout(15000);
  await mo("don-hang-ban");
  await page.getByText("Theo dõi sản xuất", { exact: true }).first().click();
  await page.waitForTimeout(3000);
  await page.addStyleTag({ content: "[data-sonner-toaster],.hover-tip,[role=tooltip]{display:none!important}" });
  await page.locator("tbody tr").filter({ hasText: DON }).first().locator("td").nth(1).click();
  const tieuDe = page.getByText("2 mặt hàng và 2 lệnh").first();
  await tieuDe.waitFor();
  const dong = page.getByRole("row").filter({ hasText: "Hộp A" }).last();
  await dong.click();
  await page.waitForTimeout(1500);
  await page.mouse.move(1400, 850);

  const hopLenh = page.getByText(/^LSX26-/).first();
  const lenh = await hopLenh.evaluate((el) => {
    let p = el;
    while (p.parentElement && p.getBoundingClientRect().width < 600) p = p.parentElement;
    p.setAttribute("data-chup", "lenh");
    return true;
  });
  // Cột phải không bọc riêng mục Giao hàng: dựng một khung vô hình từ tiêu đề tới dòng cuối để khoanh.
  await page.getByText("Giao hàng", { exact: true }).last().evaluate((el) => {
    const r = el.getBoundingClientRect();
    const cuoi = [...el.parentElement.querySelectorAll("*")].filter((x) => x.textContent.trim() === "8.000 cái").pop();
    const day = cuoi.getBoundingClientRect().bottom;
    const d = document.createElement("div");
    d.setAttribute("data-chup", "giao");
    Object.assign(d.style, { position: "fixed", left: `${r.left - 4}px`, top: `${r.top - 4}px`, width: "240px", height: `${day - r.top + 8}px`, pointerEvents: "none" });
    document.body.appendChild(d);
  });
  await khoanh([
    { loc: dong },
    ...(lenh ? [{ loc: page.locator("[data-chup=lenh]"), ngoai: true }] : []),
    { loc: page.locator("[data-chup=giao]") },
  ]);
  const x = await tieuDe.evaluate((el) => {
    let p = el;
    while (p.parentElement && p.getBoundingClientRect().height < innerHeight * 0.95) p = p.parentElement;
    return Math.max(0, Math.floor(p.getBoundingClientRect().left));
  });
  await chup("kd-40-theo-doi", { x, y: 0, width: 1440 - x, height: 600 });
};
