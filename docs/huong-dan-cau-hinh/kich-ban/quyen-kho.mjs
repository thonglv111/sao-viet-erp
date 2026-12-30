// Ảnh 79-quyen-kho: hai dòng Khai báo kho, Mục thu chi trong ma trận quyền của vai mới.
// Chụp lại 23/12/2026 (bỏ dòng Tiêu chí KCS, danh mục Khuôn đã thành Khuôn & phim). Chạy trong thư mục này,
// dùng khung chụp của cuốn Kế hoạch SX:
//   node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs quyen-kho.mjs ../hinh
// Mở hộp Thêm vai trò rồi bỏ đi, không lưu gì.

const CONG_TAC = 'input[type="checkbox"], [role=switch]';

export default async ({ page, chup, khoanh, mo }) => {
  await page.setViewportSize({ width: 1440, height: 950 });
  await mo("phong-ban");
  await page.getByText(/^Vai trò & Quyền/).first().click();
  await page.waitForTimeout(1000);
  await page.getByText("Vai trò", { exact: true }).last().click();
  const hop = page.getByRole("dialog").last();
  await hop.waitFor();
  await hop.getByText("Cấu hình danh mục", { exact: true }).click();
  await page.waitForTimeout(800);
  // Dòng của một module: khối nhỏ nhất chứa tên và đủ hai công tắc Xem, Thao tác.
  const hang = async (ten) => {
    const o = await hop.getByText(ten, { exact: true }).last().elementHandle();
    const h = await o.evaluateHandle((e, chon) => {
      let p = e;
      while (p && p.querySelectorAll(chon).length < 3) p = p.parentElement; // ô chọn cả dòng, Xem, Thao tác
      return p;
    }, CONG_TAC);
    return h.asElement();
  };
  await (await hang("Mục thu chi")).scrollIntoViewIfNeeded();
  for (const ten of ["Khai báo kho", "Mục thu chi"]) {
    const nut = await (await hang(ten)).$$(CONG_TAC);
    await nut[2].evaluate((e) => (e.closest("label") ?? e).click());
    await page.waitForTimeout(400);
  }
  const khung = (e) => e.evaluate((x) => {
    const r = (x.closest("label") ?? x).getBoundingClientRect();
    return { x: r.x, y: r.y, width: r.width, height: r.height };
  });
  const kho = await hang("Khai báo kho");
  const thu = await hang("Mục thu chi");
  const nut = await kho.$$(CONG_TAC);
  const moc = (b) => ({ first: () => ({ boundingBox: async () => b }) });
  await khoanh([{ loc: moc(await khung(nut[1])), so: 1 }, { loc: moc(await khung(nut[2])), so: 2 }]);
  const a = await kho.boundingBox();
  const b = await thu.boundingBox();
  await chup("79-quyen-kho", { x: a.x, y: a.y - a.height, width: a.width, height: b.y + b.height - a.y + a.height });
};
