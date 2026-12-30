// Ảnh ht-01, ht-02 và viec-03: Hộp thư và hàng việc của vai Kế hoạch SX.
// Cần dữ liệu thử (không chạy trên DB thật): một người vai Kế hoạch SX có tin chưa đọc, một tin "Lệnh sản xuất ...
// được giao cho bạn", và một việc Lập lệnh sản xuất đang chờ nhận. Bấm một tin là tin đó thành đã đọc.
//   CHUP_BASE=<địa chỉ bản thử> CHUP_USER=<người thử> CHUP_MK=<mật khẩu thử> CHUP_CAO=600 \
//     node chup-ui.mjs c09-hop-thu-cong-viec.mjs ../hinh

const cho = async (page, ms = 2000) => { await page.waitForLoadState("networkidle").catch(() => {}); await page.waitForTimeout(ms); };

export default async ({ page, chup, khoanh, mo }) => {
  await mo("hop-thu");
  await page.mouse.move(1100, 300);
  await cho(page);
  await khoanh([
    { loc: page.getByRole("link", { name: /Hộp thư/ }).or(page.getByRole("button", { name: /^Hộp thư/ })), so: 1, pad: 2 },
    { loc: page.getByRole("tab", { name: /^Chưa đọc/ }).or(page.getByRole("button", { name: /^Chưa đọc/ })), so: 2, pad: 2 },
  ]);
  await chup("ht-01-hop-thu", { x: 0, y: 56, width: 746, height: 532 });

  await page.getByText(/được giao cho bạn/).first().click();
  await cho(page);
  await khoanh([{ loc: page.getByRole("button", { name: "Mở trang liên quan" }), so: 1 }]);
  await chup("ht-02-doc-tin", { x: 244, y: 56, width: 1196, height: 544 });

  await mo("cong-viec&tab=mine");
  await cho(page);
  await page.getByRole("tab", { name: /^Việc Kế hoạch SX/ }).click();
  await cho(page);
  await khoanh([
    { loc: page.getByRole("tab", { name: /^Việc Kế hoạch SX/ }), so: 1 },
    { loc: page.getByRole("button", { name: "Nhận việc" }).first(), so: 2 },
  ]);
  await chup("viec-03-tab-vai", { x: 244, y: 56, width: 1196, height: 330 });
};
