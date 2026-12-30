// Ảnh viec-03: tab Đã xong sau khi chốt đơn (chạy sau c04).
// Cần dữ liệu thử (không chạy trên DB thật, vì kịch bản bấm Nhận việc và ghi chứng từ). Chạy trong thư mục này:
//   CHUP_BASE=<địa chỉ bản thử> CHUP_USER=phuc CHUP_MK=<mật khẩu thử> CHUP_CAO=900 \
//     node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs <file này> ../hinh

const TRANG = (cao) => ({ x: 244, y: 56, width: 1196, height: cao });
const cho = async (page, ms = 1500) => { await page.waitForLoadState("networkidle").catch(() => {}); await page.waitForTimeout(ms); };
const nut = (page, ten) => page.getByRole("button", { name: ten, exact: true });

export default async ({ page, chup, khoanh, mo }) => {
  await mo("cong-viec&tab=mine&view=done");
  await cho(page);
  await khoanh([
    { loc: page.getByRole("button", { name: /^Đã xong/ }).or(page.getByRole("tab", { name: /^Đã xong/ })), so: 1 },
    { loc: page.locator("tbody tr button.vc-nut").or(nut(page, "Mở")).first(), so: 2 },
  ]);
  await chup("viec-03-xong", TRANG(330));
};
