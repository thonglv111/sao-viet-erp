// Ảnh 77-kh-taichinh và 78-kh-taichinh-sua: thẻ Chính sách tài chính của khách (xem, rồi mở Sửa).
// Chụp lại 15/12/2026 sau khi đổi chữ "Markup" thành "Biên lợi nhuận". Mở Sửa rồi Hủy, không lưu gì.
//   node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs rao-gia-khach.mjs ../hinh

export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  await page.setViewportSize({ width: 1440, height: 950 });
  await mo("khach-hang");
  await page.locator("table tbody tr").first().click();
  await page.waitForTimeout(1500);
  const the = page.locator("div, section").filter({ has: page.getByText("Chính sách tài chính", { exact: true }) })
    .filter({ has: page.getByRole("button", { name: /^Sửa/ }) })
    .filter({ hasText: /Thuế TNDN trên kê/i }).last();
  await the.scrollIntoViewIfNeeded();
  await page.waitForTimeout(500);
  const sua = the.getByRole("button", { name: /^Sửa/ }).first();
  await khoanh([{ loc: the, so: 1, pad: 6 }, { loc: sua, so: 2 }]);
  const b = await the.boundingBox();
  await chup("77-kh-taichinh", { x: b.x - 16, y: b.y - 16, width: b.width + 32, height: b.height + 32 });
  await sua.click();
  await page.waitForTimeout(800);
  const the2 = page.locator("div, section").filter({ has: page.getByText("Chính sách tài chính", { exact: true }) })
    .filter({ has: page.getByRole("button", { name: /^Lưu/ }) }).last();
  await the2.scrollIntoViewIfNeeded();
  await page.waitForTimeout(500);
  const han = page.getByText("Hạn mức công nợ", { exact: true }).last();
  const ht = page.getByText("Hạn thanh toán", { exact: true }).last();
  const rao = page.getByText("Rào giá khi báo giá", { exact: true }).last();
  await khoanh([{ nhan: "Hạn mức công nợ" }, { nhan: "Hạn thanh toán" }, { loc: rao.locator("xpath=ancestor::*[.//text()[contains(.,'Để trống một đầu')]][1]"), so: 3, pad: 6 }]);
  const b2 = await the2.boundingBox();
  await chup("78-kh-taichinh-sua", { x: b2.x - 16, y: b2.y - 16, width: b2.width + 32, height: b2.height + 32 });
  await page.getByRole("button", { name: /^Hủy/ }).last().click();
};
