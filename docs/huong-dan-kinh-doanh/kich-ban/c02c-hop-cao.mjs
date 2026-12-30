// Chương Tính giá: ảnh kd-12 (khối 1: Dài, Rộng, Cao + sơ đồ bình bài hộp trải phẳng). Chụp lại 18/12/2026.
// Chạy: CHUP_BASE=http://localhost:5192 CHUP_RONG=1200 CHUP_CAO=1000 node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs c02c-hop-cao.mjs ../hinh
// Dữ liệu mẫu: phiếu PTG-2026-0212, sản phẩm "Hộp bánh tiramisu" (95 × 95 × 240, 1.000 cái, Duplex 300).
// Khổ tờ in gõ ngay trên màn hình thành 415 × 750 để ra 2 con xếp đối đầu. KHÔNG bấm Xong / Đóng: chỉ đổi trên màn hình rồi chụp.
const PHIEU = process.env.PHIEU || "PTG-2026-0212";
const SP = process.env.SP || "Hộp bánh tiramisu";

export default async ({ page, chup, khoanh, mo }) => {
  await mo("tinh-gia");
  await page.addStyleTag({ content: "[data-sonner-toaster]{display:none!important}" }).catch(() => {});
  await page.getByPlaceholder(/Tìm mã phiếu/).fill(PHIEU);
  await page.waitForTimeout(1500);
  await page.getByText(PHIEU, { exact: true }).first().click();
  await page.getByText(SP, { exact: true }).first().waitFor({ timeout: 20000 });
  await page.waitForTimeout(1500);
  await page.getByText(SP, { exact: true }).first().click();
  await page.getByRole("button", { name: "Xong", exact: true }).waitFor({ timeout: 20000 });
  await page.waitForTimeout(2500);

  // Khổ tờ in 415 × 750: hai con xếp đối đầu, nắp lồng nhau.
  const lb = (nhan) => page.locator("label.tg-field").filter({ has: page.getByText(nhan, { exact: true }) }).first();
  // Sản phẩm mẫu còn trống thì gõ quy cách hộp ngay trên màn hình.
  if (SP !== "Hộp bánh tiramisu") {
    const go = async (nhan, v) => { const o = lb(nhan).locator("input"); await o.fill(v); await o.press("Tab"); };
    await go("Tên sản phẩm", "Hộp bánh tiramisu");
    await go("Số lượng", "1000");
    await go("Dài", "95"); await go("Rộng", "95"); await go("Cao", "240");
    await go("Dài nguyên", "1100"); await go("Rộng nguyên", "800");
    // Ô Giấy là danh sách thả riêng của phần mềm, không phải select gốc.
    const o = page.locator(".tg-field").filter({ has: page.getByText("Giấy", { exact: true }) }).first();
    await o.getByText(/Chọn giấy/).click();
    await page.getByText(/^Duplex 300/).first().click();
    await page.waitForTimeout(800);
  }
  const dai = lb("Khổ tờ in dài").locator("input");
  const rong = lb("Khổ tờ in rộng").locator("input");
  await dai.fill("415"); await dai.press("Tab");
  await rong.fill("750"); await rong.press("Tab");
  await page.waitForTimeout(2500);

  const gop = async (...locs) => {
    const bs = [];
    for (const l of locs) bs.push(await l.first().boundingBox());
    const x = Math.min(...bs.map((b) => b.x)), y = Math.min(...bs.map((b) => b.y));
    const r = Math.max(...bs.map((b) => b.x + b.width)), d = Math.max(...bs.map((b) => b.y + b.height));
    const box = { x, y, width: r - x, height: d - y };
    return { first: () => ({ boundingBox: async () => box }) };
  };
  // Đưa khối 1 lên đầu vùng cuộn bên trái.
  await page.evaluate(() => {
    const t = [...document.querySelectorAll(".rc-sec__title")].find((e) => e.textContent.includes("Sản phẩm"));
    const sec = t.closest("section");
    let p = sec.parentElement;
    while (p && !(p.scrollHeight > p.clientHeight + 4 && getComputedStyle(p).overflowY !== "visible")) p = p.parentElement;
    p.scrollTop = 0;
    document.querySelector(".tg-imp")?.scrollIntoView({ block: "nearest" });
  });
  await page.waitForTimeout(800);

  await khoanh([
    { loc: lb("Tên sản phẩm") },
    { loc: await gop(lb("Số lượng"), lb("ĐVT")) },
    { loc: lb("Dài") },
    { loc: lb("Rộng") },
    { loc: lb("Cao") },
    { loc: await gop(lb("Số trang"), page.getByText(/^= \d+ tờ mỗi/)) },
    { loc: page.locator(".tg-imp").first() },
    { loc: await gop(page.getByText(/Số tờ máy tự tính/i).last(), page.getByText(/Tờ nguyên \(giấy to\)/).last()) },
  ]);

  // Cắt đúng thẻ (hộp thoại) sản phẩm.
  const the = await page.evaluate(() => {
    const xong = [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Xong");
    let p = xong;
    while (p && (p.getBoundingClientRect().width < innerWidth * 0.6 || p.getBoundingClientRect().height < innerHeight * 0.6)) p = p.parentElement;
    const r = (p ?? xong).getBoundingClientRect();
    return { x: r.x, y: r.y, width: r.width, height: r.height };
  });
  await chup("kd-12-sp-1", the);
};
