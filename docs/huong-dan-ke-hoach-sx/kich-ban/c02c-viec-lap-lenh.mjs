// Ảnh viec-01, viec-02: việc Lập lệnh sản xuất và màn lệnh mở từ việc.
// Cần dữ liệu thử (không chạy trên DB thật, vì kịch bản bấm Nhận việc và ghi chứng từ). Chạy trong thư mục này:
//   CHUP_BASE=<địa chỉ bản thử> CHUP_USER=thanh CHUP_MK=<mật khẩu thử> CHUP_CAO=900 \
//     node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs <file này> ../hinh

const TRANG = (cao) => ({ x: 244, y: 56, width: 1196, height: cao });
const cho = async (page, ms = 1500) => { await page.waitForLoadState("networkidle").catch(() => {}); await page.waitForTimeout(ms); };
const nut = (page, ten) => page.getByRole("button", { name: ten, exact: true });

export default async ({ page, chup, khoanh, mo }) => {
  await mo("cong-viec&tab=mine");
  await cho(page);
  await khoanh([
    { loc: page.getByRole("tab", { name: /^Việc của tôi/ }), so: 1 },
    { loc: page.locator("tbody tr button.vc-nut").first(), so: 2 },
  ]);
  await chup("viec-01-lap-lenh", TRANG(330));
  await page.locator("tbody tr button.vc-nut").first().click();
  await cho(page, 2000);
  await khoanh([
    { loc: page.getByRole("region", { name: "Việc đang làm" }), so: 1 },
    { loc: page.getByRole("button", { name: /Trả lại việc/ }), so: 2 },
  ]);
  await chup("viec-02-man-lenh", TRANG(510));
};
