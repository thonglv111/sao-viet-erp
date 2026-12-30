// Chương 8: Hộp thư và Công việc của tổ trưởng, thợ (chỉ chụp), đăng nhập bằng CHUP_USER/CHUP_MK.
// BUOC=1 tổ trưởng: vtt-70 (Hộp thư), 72 (Công việc), 73 (ngăn duyệt chỉnh công).
// BUOC=2 thợ: vtt-71 (tin kho đã hoàn tất, không có nút Mở chứng từ).
// BUOC=3 tổ trưởng, DT=1: vtt-74 (Công việc trên điện thoại).
export default async ({ page, chup, khoanh, mo }) => {
  const nghi = (ms = 3000) => page.waitForTimeout(ms);
  const b = process.env.BUOC ?? "1";
  const tab = (ten) => page.locator("button,[role=tab]").filter({ hasText: ten }).first();
  if (b === "1") {
    await mo("hop-thu"); await nghi(7000);
    await tab(/^Tất cả$/).click(); await nghi(2500);
    await khoanh([
      { loc: page.locator("aside,nav").getByText("Hộp thư", { exact: true }).locator(".."), so: 1 },
      { loc: tab(/^Chưa đọc/), so: 2 },
      { loc: page.getByText("Tổ có việc mới", { exact: true }).locator("xpath=ancestor::*[2]"), so: 3 },
      { loc: page.getByText("Nghỉ phép NP4 chờ bạn duyệt").locator("xpath=ancestor::*[2]"), so: 4 },
    ]);
    await chup("vtt-70-hop-thu");
    await mo("cong-viec"); await nghi(6000);
    await khoanh([
      { loc: tab(/^Chờ tôi duyệt/), so: 1 },
      { loc: page.locator("input[type=checkbox]").nth(1).locator(".."), so: 2 },
      { loc: page.getByRole("button", { name: "Mở", exact: true }).first().locator(".."), so: 3 },
    ]);
    await chup("vtt-72-duyet");
    await page.getByRole("button", { name: "Mở", exact: true }).first().click(); await nghi(4000);
    await khoanh([
      { loc: page.getByText("Giờ chấm bù", { exact: true }).locator(".."), so: 1 },
      { loc: page.getByText("Lỗi do ai", { exact: false }).last().locator(".."), so: 2 },
      { loc: page.getByRole("button", { name: /Duyệt$/ }).last(), so: 3 },
      { loc: page.getByRole("button", { name: /Từ chối$/ }).last(), so: 4 },
    ]);
    const vp = page.viewportSize();
    await chup("vtt-73-chinh-cong", { x: Math.round(vp.width * 0.58), y: 0, width: Math.round(vp.width * 0.42), height: vp.height });
  } else if (b === "2") {
    await mo("hop-thu"); await nghi(7000);
    await page.getByText("Yêu cầu đã hoàn tất").first().click(); await nghi(3000);
    await khoanh([
      { loc: page.getByText("Yêu cầu đã hoàn tất", { exact: true }).first().locator("xpath=ancestor::*[2]"), so: 1 },
      { loc: page.getByRole("button", { name: /^Xoá$/ }), so: 2 },
      { loc: page.getByRole("button", { name: /Đánh dấu chưa đọc/ }), so: null },
    ]);
    await chup("vtt-71-tin-kho");
  } else {
    await mo("cong-viec"); await nghi(7000);
    await chup("vtt-74-dt-duyet");
  }
};
