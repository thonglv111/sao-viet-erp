// Ảnh qt-01, 02, 06 đến 09, 14 (Quy trình duyệt), cv-01, cv-02 (Công việc), ht-02 (Hộp thư).
// Cần dữ liệu thử: các luồng duyệt mẫu và vài đơn đang chờ. Không chạy trên DB thật.
//   BUOC=ds     quản trị: qt-01, qt-02, qt-14 (chạy khi luồng Tạm ứng còn bản 1)
//   BUOC=moc    quản trị: qt-06 đến qt-09 (sau khi luồng Tạm ứng đã chia mốc 1.000.000, bản 2)
//   BUOC=duyet  người đang giữ đơn chờ duyệt: cv-01, cv-02, ht-02
//   CHUP_BASE=<địa chỉ bản thử> CHUP_USER=<tài khoản> CHUP_MK=<mật khẩu thử> CHUP_CAO=1040 BUOC=ds \
//     node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs <file này> ../hinh

const TRANG = (cao) => ({ x: 244, y: 56, width: 1196, height: cao });
// Không chờ "networkidle": kênh SSE giữ kết nối mở nên trang không bao giờ lặng.
const cho = async (page, ms = 1500) => { await page.waitForTimeout(ms + 500); };
const tab = (page, ten) => page.getByRole("tab", { name: ten });

export default async ({ page, chup, khoanh, mo }) => {
  const buoc = process.env.BUOC || "ds";
  const veDanhSach = async () => { await mo("quy-trinh-duyet"); await cho(page); };
  const moLuong = async (ten) => {
    await veDanhSach();
    await page.locator("tbody tr").filter({ hasText: ten }).first().click();
    await cho(page, 2000);
    await page.mouse.move(1430, 60);
  };

  if (buoc === "ds") {
    await veDanhSach();
    await page.mouse.move(1430, 60);
    const tabDau = await tab(page, /^Luồng duyệt/).boundingBox();
    const tabCuoi = await tab(page, /^Ủy quyền/).boundingBox();
    const locDau = await page.getByText("Tất cả", { exact: true }).first().boundingBox();
    const locCuoi = await page.getByText("Không cần duyệt").first().boundingBox();
    const gop = (a, b) => ({ first: () => ({ boundingBox: async () => ({ x: a.x, y: a.y, width: b.x + b.width - a.x, height: a.height }) }) });
    await khoanh([
      { loc: gop(tabDau, tabCuoi), pad: 4 },
      { loc: gop(locDau, locCuoi), pad: 12 },
      { loc: page.locator("tbody tr").filter({ hasText: "Tạm ứng, lương đợt 1" }), pad: 0 },
    ]);
    await chup("qt-01-bang-loai", TRANG(790));
    await moLuong("Tạm ứng, lương đợt 1");
    await chup("qt-02-so-do", TRANG(420));
    await moLuong("Báo giá");
    await chup("qt-14-bao-gia", TRANG(660));
  }

  if (buoc === "moc") {
    await moLuong("Tạm ứng, lương đợt 1");
    await chup("qt-06-vi-du-moc", TRANG(844));
    await page.getByRole("button", { name: /Thử với chứng từ/ }).click();
    await cho(page);
    await page.getByText("Chứng từ mẫu").locator("..").locator("button, [role=combobox], input").first().click();
    await page.getByRole("option", { name: /1\.500\.000|TU-/ }).first().click();
    await cho(page, 2000);
    await chup("qt-07-thu", TRANG(760));
    await moLuong("Tạm ứng, lương đợt 1");
    await tab(page, /^Trạng thái/).click();
    await cho(page);
    await chup("qt-08-trang-thai", TRANG(560));
    await tab(page, /^Nhật ký/).click();
    await cho(page);
    await page.getByText("Bản 2").first().click();
    await cho(page);
    await chup("qt-09-nhat-ky", TRANG(560));
  }

  if (buoc === "duyet") {
    await mo("cong-viec");
    await page.mouse.move(1430, 60);
    const gop = async (a, b) => {
      const x = await a.first().boundingBox();
      const y = await b.first().boundingBox();
      return { first: () => ({ boundingBox: async () => ({ x: x.x, y: x.y, width: y.x + y.width - x.x, height: y.y + y.height - x.y }) }) };
    };
    const nutDuyet = page.locator("tbody tr").getByRole("button", { name: /^Duyệt/ });
    await khoanh([
      { loc: await gop(page.getByText("Chờ tôi duyệt"), page.getByText("Đã xong")), pad: 10 },
      { loc: await gop(page.locator("tbody tr").getByRole("button", { name: /^Mở/ }), nutDuyet.last()), pad: 6 },
    ]);
    await chup("cv-01-duyet", TRANG(590));
    await page.getByText("Tôi đã gửi").first().click();
    await cho(page);
    await page.mouse.move(1430, 60);
    await chup("cv-02-toi-gui", TRANG(590));
  }

  if (buoc === "duyet" || buoc === "ht") {
    await mo("hop-thu");
    await cho(page);
    const dong = page.getByText(/Tạm ứng TU-.* chờ bạn duyệt/);
    await dong.nth(1).click();
    await cho(page, 2000);
    const dau = await dong.first().boundingBox();
    const cuoi = await page.getByText(/Nghỉ phép NP.* chờ bạn duyệt/).first().boundingBox();
    const ds = { first: () => ({ boundingBox: async () => ({ x: 248, y: dau.y - 10, width: 364, height: cuoi.y + cuoi.height + 22 - dau.y + 10 }) }) };
    const nutTu = await page.getByRole("button", { name: /^Từ chối/ }).boundingBox();
    const nutCuoi = await page.getByRole("button", { name: /Duyệt và sang việc kế tiếp/ }).boundingBox();
    const nhom = { first: () => ({ boundingBox: async () => ({ x: nutTu.x, y: nutTu.y, width: nutCuoi.x + nutCuoi.width - nutTu.x, height: nutTu.height }) }) };
    await khoanh([{ loc: ds, pad: 2 }, { loc: page.getByPlaceholder(/Ghi ý kiến/), pad: 6 }, { loc: nhom, pad: 4 }]);
    await chup("ht-02-doc", TRANG(845));
  }
};
