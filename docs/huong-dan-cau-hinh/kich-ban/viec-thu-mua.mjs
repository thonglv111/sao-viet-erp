// Ảnh cv-03, cv-04, cv-05: nhận việc Đặt mua, form có dải việc, hộp Trả lại việc. Bỏ hộp, không trả.
// Cần dữ liệu thử (không chạy trên DB thật, vì kịch bản bấm Nhận việc và ghi chứng từ). Chạy trong thư mục này:
//   CHUP_BASE=<địa chỉ bản thử> CHUP_USER=hoa CHUP_MK=<mật khẩu thử> CHUP_CAO=900 \
//     node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs <file này> ../hinh

const TRANG = (cao) => ({ x: 244, y: 56, width: 1196, height: cao });
const cho = async (page, ms = 1500) => { await page.waitForLoadState("networkidle").catch(() => {}); await page.waitForTimeout(ms); };
const nut = (page, ten) => page.getByRole("button", { name: ten, exact: true });

export default async ({ page, chup, khoanh, mo }) => {
  await mo("cong-viec");
  await page.getByRole("tab", { name: /^Việc nhân viên/ }).click();
  await cho(page);
  await khoanh([
    { loc: page.getByRole("tab", { name: /^Việc nhân viên/ }), so: 1 },
    { loc: nut(page, "Nhận việc"), so: 2 },
  ]);
  await chup("cv-03-nhan", TRANG(330));
  await nut(page, "Nhận việc").first().click();
  await cho(page);
  await page.getByRole("tab", { name: /^Việc của tôi/ }).click();
  await cho(page);
  await page.locator("tbody tr button.vc-nut").first().click();
  await cho(page, 2000);
  await khoanh([
    { loc: page.getByRole("region", { name: "Việc đang làm" }), so: 1 },
    { loc: page.getByRole("button", { name: /Trả lại việc/ }), so: 2 },
    { loc: nut(page, "Lưu đơn"), so: 3 },
  ]);
  await chup("cv-04-dai", { x: 260, y: 0, width: 1180, height: 900 });
  await page.getByRole("button", { name: /Trả lại việc/ }).click();
  await page.waitForTimeout(800);
  await chup("cv-05-tra-lai", { x: 470, y: 295, width: 500, height: 310 });
  await nut(page, "Thôi").click();
};
