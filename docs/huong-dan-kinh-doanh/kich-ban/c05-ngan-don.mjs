// Chương Đơn hàng: ảnh ngăn đơn kd-30-dh-nhap, kd-31-dh-sua, kd-32-dh-coc, kd-33-dh-sx. Ảnh chặng Giao kd-50 ở c07.
// Chụp lại 26/12/2026 sau khi ngăn đơn dùng vỏ ngăn chung (nút lên xuống, mở rộng, đóng).
// Chạy bằng tài khoản sale phụ trách khách:
//   node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs c05-ngan-don.mjs ../hinh
// Biến môi trường (bỏ trống thì không chụp ảnh đó):
//   DON_NHAP đơn nháp vừa tạo từ báo giá (bấm Tạo đơn hàng), chưa có ngày giao. KỊCH BẢN GHI DỮ LIỆU:
//     chụp kd-30, kd-31 rồi điền ngày giao, cọc 30%, Lưu, Chốt đơn và chụp kd-32. Chỉ chạy trên CSDL thử.
//   DON_COC đơn đang chờ cọc (bỏ trống thì dùng DON_NHAP sau khi chốt).
//   DON_SX đơn có lệnh chưa xuống xưởng.
const { DON_NHAP, DON_SX } = process.env;

export default async ({ page, chup, khoanh, mo }) => {
  await page.setViewportSize({ width: DON_SX ? 1440 : 1240, height: 900 });
  page.setDefaultTimeout(10000);
  const chu = (t) => page.getByText(t).first();
  const chang = (t) => page.locator(".dhb__path [role=tab]").filter({ hasText: t });
  const thanhChang = page.locator(".dhb__path");
  const moDon = async (ma) => {
    await mo("don-hang-ban");
    await page.addStyleTag({ content: "[data-sonner-toaster],.hover-tip{display:none!important}" }).catch(() => {});
    await page.getByPlaceholder("Tìm mã đơn, khách, PO, hàng").fill(ma);
    await page.waitForTimeout(1500);
    await page.locator("tbody tr").filter({ hasText: ma }).first().locator("td").nth(1).click();
    await page.locator(".dhb__viec").waitFor({ timeout: 20000 });
    await page.waitForTimeout(1800);
  };
  // Cắt từ mép trái ngăn đơn tới hết màn, đáy ngay dưới khối nội dung cuối.
  const cat = async (ten, cao) => {
    const x = await page.locator(".dhb__viec").evaluate((el) => {
      let p = el;
      while (p.parentElement && p.getBoundingClientRect().height < innerHeight * 0.95) p = p.parentElement;
      return Math.max(0, Math.floor(p.getBoundingClientRect().left));
    });
    await chup(ten, { x, y: 0, width: page.viewportSize().width - x, height: cao });
  };

  if (DON_NHAP) {
    await moDon(DON_NHAP);
    await khoanh([
      { loc: page.getByRole("button", { name: "Sửa", exact: true }) },
      { loc: thanhChang },
      { loc: chu("Thiếu ngày giao cam kết"), pad: 6 },
      { loc: page.getByRole("button", { name: "Chốt đơn" }).last() },
    ]);
    await cat("kd-30-dh-nhap", 640);

    await page.getByRole("button", { name: "Sửa", exact: true }).click();
    const tieuDeSua = page.getByRole("heading", { name: `Sửa đơn ${DON_NHAP}` });
    await tieuDeSua.waitFor();
    await page.waitForTimeout(800);
    const hop = await tieuDeSua.evaluate((el) => {
      let p = el.parentElement;
      while (p && getComputedStyle(p).backgroundColor === "rgba(0, 0, 0, 0)") p = p.parentElement;
      const r = p.getBoundingClientRect();
      return { x: r.x, y: r.y, width: r.width, height: r.height };
    });
    const hopThoai = tieuDeSua.locator("xpath=..");
    await khoanh([
      { nhan: "Số PO khách" },
      { nhan: "Cọc phải thu" },
      { nhan: "Ngày giao cam kết" },
      { nhan: "Lưu ý sản xuất" },
      { loc: page.getByText("Hàng gấp (ưu tiên sản xuất)") },
      { loc: hopThoai.getByRole("button", { name: "Lưu", exact: true }) },
    ]);
    await chup("kd-31-dh-sua", hop);

    const ngay = page.getByRole("textbox", { name: "Ngày giao cam kết" });
    await ngay.fill("15/01/2027");
    await ngay.press("Tab");
    await page.getByPlaceholder("vd 30").fill("30");
    await page.getByRole("button", { name: "Lưu", exact: true }).click();
    await page.getByText("Đủ điều kiện chốt").waitFor();
    await page.getByRole("button", { name: "Chốt đơn" }).last().click();
    await page.waitForTimeout(1200);
    // Chốt xong đơn chờ cọc (đơn có cọc 30%), không có hộp hỏi lại.
    await page.getByText("Chờ kế toán thu cọc.", { exact: true }).last().waitFor();
  }
  const donCoc = process.env.DON_COC || DON_NHAP;
  if (donCoc) {
    await moDon(donCoc);
    await khoanh([
      { loc: thanhChang },
      { loc: page.locator(".dhb__viec-cau"), ngoai: true },
      { loc: page.getByText("Chờ kế toán thu cọc.", { exact: true }).last(), pad: 6, ngoai: true },
    ]);
    await cat("kd-32-dh-coc", 590);
  }
  if (DON_SX) {
    await moDon(DON_SX);
    await khoanh([
      { loc: page.locator(".dhb__the-bang tbody tr").first().locator("td").nth(1).getByText(/^LSX/).first() },
      { loc: page.locator(".dhb__viec-cau"), ngoai: true },
    ]);
    await cat("kd-33-dh-sx", 730);
  }
};
