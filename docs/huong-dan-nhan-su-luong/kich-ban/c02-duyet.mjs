// Người duyệt (tổ trưởng là trưởng đơn vị), máy tính 1440x950. GHI DỮ LIỆU THẬT.
// BUOC=viec (Công việc và ngăn đơn) | tangca | vang | lich | duyet (duyệt đơn nghỉ 30/12 của Hoàng Anh Tú)
//      | huy (sau khi nhân viên xin hủy đơn đã duyệt)
const B = process.env.BUOC;
export default async ({ page: p, chup, khoanh, mo }) => {
  const nut = (t) => p.getByRole("button", { name: t }).filter({ visible: true });
  const tab = (t) => p.locator("button,[role=tab]").filter({ hasText: t }).filter({ visible: true }).first();
  const dong = (...t) => t.reduce((l, x) => l.filter({ hasText: x }), p.locator("table tbody tr")).first();
  const cho = (ms = 1200) => p.waitForTimeout(ms);
  // Cắt bỏ thanh bên và thanh trên, chỉ giữ phần nội dung cao `h`.
  const cat = (h) => ({ x: 244, y: 56, width: p.viewportSize().width - 244, height: h });
  const hopViec = async () => { await mo("cong-viec"); await cho(); };
  const ngan = () => p.locator(".kt-ngan").last();
  const catNgan = async (h) => { const b = await ngan().boundingBox(); return { x: b.x, y: 0, width: p.viewportSize().width - b.x, height: h }; };

  if (B === "viec") {
    await hopViec();
    const a = dong("Hoàng Anh Tú", "Nghỉ phép"), b = dong("Đặng Quốc Bảo", "Nghỉ phép");
    await a.locator("input[type=checkbox]").check(); await b.locator("input[type=checkbox]").check(); await cho(500);
    await khoanh([{ loc: a.locator("input[type=checkbox]") }, { loc: nut(/Duyệt 2 đơn/), tren: true },
      { loc: a.getByRole("button", { name: "Mở", exact: true }), tren: true }, { loc: a.getByRole("button", { name: "Duyệt", exact: true }), tren: true }]);
    await chup("ns-20-viec-duyet", cat(520));
    await a.locator("input[type=checkbox]").uncheck(); await b.locator("input[type=checkbox]").uncheck();
    await p.setViewportSize({ width: 1440, height: 560 });
    await a.getByRole("button", { name: "Mở", exact: true }).click(); await cho(2500);
    await khoanh([{ loc: p.locator("textarea").last() }, { loc: nut(/Mở chứng từ/).last() }, { loc: nut(/Từ chối/).last() }, { loc: nut(/^Duyệt$/).last() }]);
    const x = (await p.locator("textarea").last().boundingBox()).x - 24;
    await chup("ns-24-ngan-viec", { x, y: 0, width: p.viewportSize().width - x, height: 560 });
    await p.setViewportSize({ width: 1440, height: 950 });
    await mo("nghi-phep"); await tab("Tất cả đơn").click(); await cho(2500);
    await dong("Hoàng Anh Tú", "Chờ duyệt").click(); await cho(3000);
    await khoanh([{ loc: ngan().getByRole("button", { name: "Từ chối" }) }, { loc: ngan().getByRole("button", { name: "Duyệt", exact: true }) }]);
    await chup("ns-25-ngan-don", await catNgan(440));
  }
  if (B === "tangca") {
    await mo("tang-ca"); await tab("Tất cả phiếu").click(); await cho(2500);
    await khoanh([{ loc: tab("Tất cả phiếu") }, { loc: nut(/Đơn chờ bạn duyệt/) }, { loc: nut(/Khai hộ/) }]);
    await chup("ns-22-tat-ca-tang-ca", cat(268));
  }
  if (B === "vang") {
    await mo("cham-cong"); await tab(/Đi muộn/).click(); await cho(); await tab("Tất cả phiếu").click().catch(() => {}); await cho(2000);
    await khoanh([{ loc: tab("Tất cả phiếu") }, { loc: nut(/Đơn chờ bạn duyệt/), tren: true }, { loc: nut(/Khai hộ/), tren: true }]);
    await chup("ns-23-duyet-vang", cat(380));
  }
  if (B === "lich") {
    await mo("nghi-phep"); await tab("Lịch nghỉ").click(); await cho(2500);
    await chup("ns-34-lich-nghi", cat(520));
  }
  if (B === "duyet") {
    for (const loai of ["Nghỉ phép", "Tăng ca"]) {
      await hopViec(); await dong("Hoàng Anh Tú", loai).getByRole("button", { name: "Duyệt", exact: true }).click(); await cho(1500);
      const h = p.locator(".cdlg-overlay,[role=alertdialog]").last();
      if (await h.count()) await h.getByRole("button", { name: /Duyệt/ }).last().click();
      await cho(2500); console.log("đã duyệt", loai);
    }
  }
  if (B === "huy") {
    await mo("nghi-phep"); await tab("Tất cả đơn").click(); await cho(2500);
    await dong("Hoàng Anh Tú", "30/12/2026").click(); await cho(3000);
    await khoanh([{ loc: ngan().getByRole("button", { name: "Giữ nguyên đơn" }) }, { loc: ngan().getByRole("button", { name: "Đồng ý hủy" }) }]);
    await chup("ns-21-xin-huy", await catNgan(640));
  }
};
