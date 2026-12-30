// Ảnh viec-01, viec-02: nhận việc Lập đơn hàng bán, đơn nháp mở từ việc.
// Cần dữ liệu thử (không chạy trên DB thật, vì kịch bản bấm Nhận việc và ghi chứng từ). Chạy trong thư mục này:
//   CHUP_BASE=<địa chỉ bản thử> CHUP_USER=phuc CHUP_MK=<mật khẩu thử> CHUP_CAO=900 \
//     node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs <file này> ../hinh

const TRANG = (cao) => ({ x: 244, y: 56, width: 1196, height: cao });
const cho = async (page, ms = 1500) => { await page.waitForLoadState("networkidle").catch(() => {}); await page.waitForTimeout(ms); };
const nut = (page, ten) => page.getByRole("button", { name: ten, exact: true });

export default async ({ page, chup, khoanh, mo }) => {
  // Chụp lại riêng viec-02: CHI_DAI=1, đăng nhập người đang giữ việc, VIEC=<tên khách hay số chứng từ của việc>.
  const chiDai = !!process.env.CHI_DAI;
  await mo("cong-viec");
  if (!chiDai) {
  await page.getByRole("tab", { name: /^Việc nhân viên/ }).click();
  await cho(page);
  await khoanh([
    { loc: page.getByRole("tab", { name: /^Việc nhân viên/ }), so: 1 },
    { loc: nut(page, "Nhận việc"), so: 2 },
  ]);
  await chup("viec-01-nhan", TRANG(330));
  await nut(page, "Nhận việc").first().click();
  await cho(page);
  }
  await page.getByRole("tab", { name: /^Việc của tôi/ }).click();
  await cho(page);
  await page.locator("tbody tr").filter({ hasText: process.env.VIEC || "" }).first().locator("button.vc-nut").click();
  await cho(page, 2000);
  await khoanh([
    { loc: page.getByRole("region", { name: "Việc đang làm" }), so: 1 },
    { loc: nut(page, "Sửa"), so: 2 },
    { loc: nut(page, "Chốt đơn").last(), so: 3 },
    { loc: page.getByRole("button", { name: /Trả lại việc/ }), so: 4 },
  ]);
  await chup("viec-02-dai", { x: 260, y: 0, width: 1180, height: 900 });
  if (chiDai) return;
  // Điền ngày giao rồi chốt: việc tự xong, lộ ra ở tab Đã xong (kịch bản c04b).
  await nut(page, "Sửa").click();
  await page.getByPlaceholder("dd/mm/yyyy").fill("20/01/2027");
  await page.keyboard.press("Tab");
  await nut(page, "Lưu").click();
  await cho(page);
  await nut(page, "Chốt đơn").last().click();
  const hop = page.locator(".cdlg-overlay");
  if (await hop.waitFor({ timeout: 3000 }).then(() => true, () => false)) await hop.getByRole("button").last().click();
  await cho(page, 2000);
};
