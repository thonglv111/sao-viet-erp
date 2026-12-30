// Ảnh chương Giao hàng: kd-50-giao, kd-51 tới kd-59 (phiếu giao hàng).
// Chụp 26/12/2026 trên máy thử có dữ liệu thử riêng. KỊCH BẢN NÀY GHI DỮ LIỆU (lập phiếu, kho ghi sổ,
// khách trả hàng): chỉ chạy trên cơ sở dữ liệu thử vừa tạo, không chạy trên dữ liệu thật.
// Cần: vai Trợ lý kinh doanh (Phiếu giao hàng đủ ô), Thủ kho; bốn đơn đã chốt, kho đủ hàng trừ
// Túi giấy quai xách thiếu 2.000: DH-2612-018 và DH-2612-021 cùng khách, DH-2612-025 cùng khách,
// DH-2612-027 khách khác.
// Chạy trong thư mục này:
//   CHUP_BASE=http://localhost:5190 CHUP_USER=hanh CHUP_MK=... KHO_USER=dat KHO_MK=... \
//   node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs c07-phieu-giao-hang.mjs ../hinh
const BASE = process.env.CHUP_BASE || "http://localhost:5173";

export default async ({ page, chup, khoanh, mo }) => {
  page.setDefaultTimeout(20000);
  const doi = (ms = 1500) => page.waitForTimeout(ms);
  const rong = (width, height) => page.setViewportSize({ width, height });
  const nut = (ten, goc = page) => goc.getByRole("button", { name: ten, exact: true });
  const an = () => page.addStyleTag({ content: "[data-sonner-toaster],.hover-tip{display:none!important}" });
  const moMan = async (man) => { await mo(man); await an(); };
  const moPhieu = async (so) => {
    await moMan("phieu-giao-hang");
    await page.locator("tbody tr", { hasText: so }).locator("td").nth(1).click();
    await doi(2500);
  };

  // Thủ kho làm ở cửa sổ riêng: lập phiếu kho cho yêu cầu đang chờ trên cùng rồi ghi sổ.
  const khoGhiSo = async () => {
    const ctx = await page.context().browser().newContext({ viewport: { width: 1440, height: 900 }, locale: "vi-VN" });
    const k = await ctx.newPage();
    k.setDefaultTimeout(20000);
    await k.goto(BASE);
    await k.getByPlaceholder("vd: admin").fill(process.env.KHO_USER);
    await k.locator('input[type="password"]').first().fill(process.env.KHO_MK);
    await nut(/Đăng nhập hệ thống/, k).or(k.getByRole("button", { name: /Đăng nhập hệ thống/ })).first().click();
    await k.waitForTimeout(2500);
    await k.goto(`${BASE}/?man=kho-main`);
    await k.waitForTimeout(1500);
    await nut("Phiếu từ yêu cầu", k).click();
    await k.waitForTimeout(2000);
    await k.getByRole("button", { name: /^Lập phiếu/ }).first().click();
    await k.waitForTimeout(2000);
    await nut("Tạo và ghi sổ", k).click();
    await k.waitForTimeout(1500);
    const ghi = nut("Ghi sổ", k);
    if (await ghi.count()) await ghi.click();
    await k.waitForTimeout(3000);
    await ctx.close();
  };

  // Cắt sát hộp thoại hay ngăn phiếu (bỏ nền mờ và thanh bên) để chữ trong ảnh còn đọc được khi in.
  const khungCat = (x, y, width, height) => ({ x, y, width, height });
  await rong(1440, 900);

  // kd-50: chặng Giao của đơn. Chỉ chụp lại riêng ảnh này: DON_GIAO=<đơn đã chốt trên màn, kho có hàng> CHI_KD50=1.
  await moMan("don-hang-ban");
  await page.locator("tbody tr", { hasText: process.env.DON_GIAO || "DH-2612-018" }).first().locator("td").nth(1).click();
  await doi(2500);
  const chang = page.locator(".dhb__path [role=tab]").filter({ hasText: "Giao" });
  await chang.click();
  await doi();
  await khoanh([{ loc: chang }, { loc: nut("Lập phiếu giao hàng").last() }]);
  await chup("kd-50-giao", { x: 260, y: 0, width: 1180, height: 700 });
  if (process.env.CHI_KD50) return;

  // kd-51, kd-52: lập phiếu gộp hai đơn cùng khách.
  await moMan("phieu-giao-hang");
  await nut("Phiếu mới").click();
  await doi();
  await nut("Lấy từ đơn bán").click();
  await doi();
  await page.getByLabel("Chọn đơn DH-2612-018").click();
  await page.getByLabel("Chọn đơn DH-2612-021").click();
  await khoanh([
    { loc: page.getByLabel("Chọn đơn DH-2612-018") },
    { loc: page.getByRole("button", { name: "Lấy 2 đơn bán" }) },
  ]);
  await chup("kd-51-pgh-lay-don", khungCat(318, 204, 804, 490));
  await page.getByRole("button", { name: "Lấy 2 đơn bán" }).click();
  await doi(2000);
  const conThieu = page.getByRole("button", { name: /^Giao .* còn .* giao sau$/ });
  await khoanh([
    { loc: nut("Lấy từ đơn bán") },
    { loc: page.getByPlaceholder("Gõ hoặc quét mã hàng rồi Enter") },
    { loc: conThieu },
    { loc: nut("Lưu nháp").or(page.getByRole("button", { name: /^Lưu nháp/ })).first() },
    { loc: page.getByRole("button", { name: /^Xác nhận/ }) },
  ]);
  await chup("kd-52-pgh-lap", khungCat(233, 0, 1207, 900));
  await conThieu.click();
  await doi(800);
  await page.getByRole("button", { name: /^Xác nhận/ }).click();
  await doi(3000);
  await khoGhiSo();

  // PGH0002 từ chặng Giao của đơn DH-2612-025, để làm khách trả hàng.
  await moMan("don-hang-ban");
  await page.locator("tbody tr", { hasText: "DH-2612-025" }).first().locator("td").nth(1).click();
  await doi(2500);
  await page.locator(".dhb__path [role=tab]").filter({ hasText: "Giao" }).click();
  await doi();
  await nut("Lập phiếu giao hàng").last().click();
  await doi(3000);
  await page.getByRole("button", { name: /^Xác nhận/ }).click();
  await doi(3000);
  await khoGhiSo();

  // kd-54: ngăn phiếu kho đã xuất, kd-55: xem trước bản in.
  await moPhieu("PGH0001");
  await khoanh([
    { loc: page.getByRole("tab", { name: /Sổ kho/ }) },
    { loc: nut("Lập hóa đơn").or(nut("In phiếu")).last() },
    { loc: nut("Khách trả hàng") },
  ]);
  await chup("kd-54-pgh-ngan", khungCat(262, 0, 1178, 640));
  await nut("In phiếu").click();
  await doi(2500);
  await khoanh([
    { loc: page.getByText("Có giá", { exact: true }).first() },
    { loc: page.getByText(/^Không giá/).first() },
    { loc: page.getByRole("button", { name: "In / Lưu PDF" }) },
  ]);
  await chup("kd-55-pgh-in", khungCat(298, 12, 844, 815));

  // kd-56: khách trả hàng, kho nhập lại.
  await moPhieu("PGH0002");
  await nut("Khách trả hàng").click();
  await doi(800);
  await page.getByLabel(/Số trả Tem nhãn hộp quà/).fill("500");
  await doi(500);
  await khoanh([
    { loc: page.getByLabel(/Số trả Tem nhãn hộp quà/) },
    { loc: nut("Gửi kho nhập lại") },
  ]);
  await chup("kd-56-pgh-tra", khungCat(428, 302, 584, 296));
  await nut("Gửi kho nhập lại").click();
  await doi(2500);
  await khoGhiSo();

  // PGH0003 còn chờ kho: kd-57 hộp hủy phiếu (chỉ mở, không hủy).
  await moMan("phieu-giao-hang");
  await nut("Phiếu mới").click();
  await doi();
  await nut("Lấy từ đơn bán").click();
  await doi();
  await page.getByLabel("Chọn đơn DH-2612-027").click();
  await page.getByRole("button", { name: "Lấy 1 đơn bán" }).click();
  await doi(2000);
  await page.getByRole("button", { name: /^Xác nhận/ }).click();
  await doi(3000);
  const ba = page.getByRole("button", { name: /Thao tác|Thêm/ }).or(page.locator(".pgh-ngan button[aria-haspopup]")).first();
  await ba.click();
  await doi(800);
  await page.getByRole("menuitem", { name: /Hủy phiếu/ }).or(page.getByRole("button", { name: /Hủy phiếu/ })).first().click();
  await doi(800);
  await page.getByPlaceholder("VD: Khách hẹn lại ngày nhận").fill("Khách hẹn lại ngày nhận");
  await khoanh([
    { loc: page.getByPlaceholder("VD: Khách hẹn lại ngày nhận") },
    { loc: page.getByRole("button", { name: "Hủy phiếu", exact: true }).last() },
  ]);
  await chup("kd-57-pgh-huy", khungCat(262, 0, 1178, 765));

  // kd-53: danh sách.
  await moMan("phieu-giao-hang");
  await khoanh([
    { loc: page.getByRole("button", { name: /Chờ lập hóa đơn/ }) },
    { loc: page.getByPlaceholder("Tìm số phiếu, khách, đơn bán…") },
    { loc: nut("Phiếu mới") },
  ]);
  await chup("kd-53-pgh-ds", { x: 260, y: 0, width: 1180, height: 520 });

  // Điện thoại: kd-58 tab Giao hôm nay, kd-59 trong phiếu có ô Đã lên xe.
  await rong(390, 844);
  await moMan("phieu-giao-hang");
  await page.getByRole("button", { name: /Giao hôm nay/ }).or(page.getByRole("tab", { name: /Giao hôm nay/ })).first().click();
  await doi();
  await chup("kd-58-pgh-dt-ds");
  await page.getByRole("article", { name: "PGH0002" }).getByRole("button", { name: "Mở phiếu" }).click();
  await doi(2500);
  const len = page.getByRole("checkbox", { name: /Đã lên xe/ }).first();
  await len.scrollIntoViewIfNeeded();
  await len.click();
  await doi(2500);
  await chup("kd-59-pgh-dt-mo");
};
