// Ảnh kd-60 tới kd-65: việc Lập phiếu giao hàng và phiếu giao đi qua Quy trình duyệt.
// Chụp 26/12/2026 trên máy thử. KỊCH BẢN NÀY GHI DỮ LIỆU (bật luồng duyệt, khai vai nhận việc, lập phiếu):
// chỉ chạy trên cơ sở dữ liệu thử vừa tạo, cùng bộ dữ liệu với c07 nhưng chưa chạy c07.
// Cần: quản trị; vai Trợ lý kinh doanh (hanh) đủ quyền Phiếu giao hàng; vai Kế toán bán hàng (mai) làm
// người duyệt; đơn DH-2612-018 đã chốt, kho thiếu 2.000 Túi giấy quai xách.
// Chạy trong thư mục này:
//   CHUP_BASE=http://localhost:5190 CHUP_USER=hanh CHUP_MK=... ADMIN_USER=admin ADMIN_MK=... \
//   DUYET_USER=mai DUYET_MK=... node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs c08-duyet-viec-pgh.mjs ../hinh
import path from "path";
// Số ảnh: kd-60 việc, kd-61 gửi duyệt, kd-62 người duyệt, kd-63 bị trả, kd-64 tab Quy trình, kd-65 điện thoại.

const BASE = process.env.CHUP_BASE || "http://localhost:5173";

export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  page.setDefaultTimeout(20000);
  const doi = (ms = 1500, p = page) => p.waitForTimeout(ms);
  const nut = (ten, goc = page) => goc.getByRole("button", { name: ten, exact: true });
  const an = (p) => p.addStyleTag({ content: "[data-sonner-toaster],.hover-tip{display:none!important}" });

  const cuaSo = async (ten, mk, viewport = { width: 1440, height: 900 }) => {
    const ctx = await page.context().browser().newContext({ viewport, deviceScaleFactor: 1.5, locale: "vi-VN" });
    const p = await ctx.newPage();
    p.setDefaultTimeout(20000);
    await p.goto(BASE);
    await p.getByPlaceholder("vd: admin").fill(ten);
    await p.locator('input[type="password"]').first().fill(mk);
    await p.getByRole("button", { name: /Đăng nhập hệ thống/ }).click();
    await doi(2500, p);
    return p;
  };
  const den = async (p, man) => { await p.goto(`${BASE}/?man=${man}`); await doi(3000, p); await an(p); };

  // Khai báo: bật một bước duyệt cho Phiếu giao hàng, giao việc lập phiếu cho vai Trợ lý.
  const ad = await cuaSo(process.env.ADMIN_USER, process.env.ADMIN_MK);
  await den(ad, "quy-trinh-duyet");
  await ad.getByText("Phiếu giao hàng", { exact: true }).last().click();
  await doi(2500, ad);
  await ad.getByRole("switch", { name: "Không cần duyệt" }).or(ad.getByLabel("Không cần duyệt")).first().click({ force: true });
  await doi(1500, ad);
  await ad.getByText("Chọn vai trò").first().click();
  await ad.getByText(/^Kế toán bán hàng/).first().click();
  await doi(1200, ad);
  await nut("Lưu luồng", ad).click();
  await doi(3000, ad);
  await den(ad, "quy-trinh-duyet");
  await ad.getByText("Phân việc", { exact: true }).last().click();
  await doi(2500, ad);
  await ad.locator("tr", { hasText: "Lập phiếu giao hàng" }).getByText("Không giao cho ai").click();
  await ad.getByRole("option", { name: /Trợ lý kinh doanh/ }).first().click();
  await doi(800, ad);
  await nut("Lưu", ad).click();
  await doi(3000, ad);
  await ad.context().close();

  // kd-60: nhận việc rồi mở ngăn việc.
  await page.setViewportSize({ width: 1440, height: 900 });
  await mo("cong-viec");
  await an(page);
  await page.getByRole("button", { name: "Nhận việc" }).first().click();
  await doi(2500);
  await mo("cong-viec");
  await an(page);
  await page.getByRole("button", { name: "Lập phiếu giao hàng" }).first().click();
  await doi(2000);
  const nutLap = nut("Lập phiếu giao").last();
  await khoanh([{ loc: nutLap, so: 1 }]);
  await chup("kd-60-pgh-viec", { x: 840, y: 0, width: 600, height: 900 });

  // kd-61: phiếu mở sẵn đơn, nút gửi ghi tên người duyệt.
  await nutLap.click();
  await doi(3500);
  await page.getByRole("button", { name: /còn 2\.000 giao sau/ }).click();
  await doi();
  const gui = page.getByRole("button", { name: /^Gửi .*duyệt$/ });
  await khoanh([
    { loc: page.getByText("Lập phiếu giao hàng", { exact: true }).last().locator("xpath=../.."), so: 1 },
    { loc: page.getByText("Xem quy trình").locator("xpath=.."), so: 2 },
    { loc: gui, so: 3 },
  ]);
  await chup("kd-61-pgh-gui", { x: 232, y: 0, width: 1208, height: 900 });
  await gui.click();
  await doi(4000);

  // Người duyệt trả lại.
  const m = await cuaSo(process.env.DUYET_USER, process.env.DUYET_MK);
  await den(m, "hop-thu");
  await m.getByText(/PGH0001/).first().click();
  await doi(2500, m);
  const veKhoanh = async (p, ds) => {
    for (const { loc, so } of ds) {
      const b = await loc.boundingBox();
      await p.evaluate(({ b, so }) => {
        const d = document.createElement("div");
        d.className = "__khoanh";
        Object.assign(d.style, { position: "fixed", left: `${b.x - 4}px`, top: `${b.y - 4}px`, width: `${b.width + 8}px`,
          height: `${b.height + 8}px`, border: "3px solid #e11d1d", borderRadius: "6px", zIndex: 2147483647,
          pointerEvents: "none", boxSizing: "border-box" });
        const n = document.createElement("div");
        n.textContent = so;
        Object.assign(n.style, { position: "absolute", left: "-14px", top: "-14px", width: "24px", height: "24px",
          borderRadius: "50%", background: "#e11d1d", color: "#fff", font: "bold 14px/24px Arial", textAlign: "center" });
        d.appendChild(n);
        document.body.appendChild(d);
      }, { b, so });
    }
  };
  await m.getByPlaceholder(/Ghi ý kiến/).fill("Khách hẹn nhận buổi chiều, ghi giờ giao vào ghi chú cho kho.");
  await veKhoanh(m, [
    { loc: m.getByPlaceholder(/Ghi ý kiến/), so: 1 },
    { loc: nut("Trả lại", m), so: 2 },
    { loc: nut("Duyệt", m), so: 3 },
  ]);
  await m.screenshot({ path: path.join(process.argv[3], "kd-62-pgh-duyet.png"), clip: { x: 244, y: 56, width: 1196, height: 844 } });
  console.log("đã chụp kd-62-pgh-duyet");
  await m.evaluate(() => document.querySelectorAll(".__khoanh").forEach((e) => e.remove()));
  await nut("Trả lại", m).click();
  await doi(2000, m);
  const xacNhan = m.getByRole("dialog").getByRole("button", { name: /Trả lại/ });
  if (await xacNhan.count()) { await xacNhan.last().click(); await doi(2500, m); }

  // kd-63: phiếu bị trả, sửa rồi gửi lại.
  const moPhieu = async () => {
    await mo("phieu-giao-hang");
    await an(page);
    await page.locator("tbody tr", { hasText: "PGH0001" }).locator("td").nth(1).click();
    await doi(2500);
  };
  await moPhieu();
  await khoanh([
    { loc: page.getByText(/Phạm Thu Mai trả lại/).locator("xpath=../.."), so: 1 },
    { loc: nut("Sửa phiếu"), so: 2 },
  ]);
  await chup("kd-63-pgh-bi-tra", { x: 260, y: 0, width: 1180, height: 620 });
  await nut("Sửa phiếu").click();
  await doi(2500);
  await page.locator("textarea").last().fill("Giao buổi chiều, sau 14 giờ.");
  await page.getByRole("button", { name: /^Gửi .*duyệt$/ }).click();
  await doi(3500);

  // kd-65: người duyệt bấm Duyệt trên điện thoại.
  await m.setViewportSize({ width: 390, height: 844 });
  await den(m, "hop-thu");
  await m.getByText(/PGH0001/).first().click();
  await doi(2500, m);
  await m.screenshot({ path: path.join(process.argv[3], "kd-65-pgh-duyet-dt.png") });
  console.log("đã chụp kd-65-pgh-duyet-dt");
  await nut("Duyệt", m).click();
  await doi(3500, m);
  await m.context().close();

  // kd-64: tab Quy trình sau khi duyệt, phiếu đã sang kho.
  await xoaKhoanh();
  await moPhieu();
  const tab = page.getByRole("tab", { name: "Quy trình" }).or(nut("Quy trình")).first();
  await tab.click();
  await doi(2000);
  await khoanh([{ loc: tab, so: 1 }]);
  await chup("kd-64-pgh-quy-trinh", { x: 260, y: 0, width: 1180, height: 560 });
};
