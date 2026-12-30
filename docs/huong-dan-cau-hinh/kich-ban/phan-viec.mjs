// Ảnh pv-01: tab Phân việc của màn Quy trình duyệt. Gõ thử hạn làm để hiện nút Lưu rồi bỏ, không lưu.
// Cần dữ liệu thử (không chạy trên DB thật, vì kịch bản bấm Nhận việc và ghi chứng từ). Chạy trong thư mục này:
//   CHUP_BASE=<địa chỉ bản thử> CHUP_USER=admin CHUP_MK=<mật khẩu thử> CHUP_CAO=1040 \
//     node ../../huong-dan-ke-hoach-sx/kich-ban/chup-ui.mjs <file này> ../hinh

const TRANG = (cao) => ({ x: 244, y: 56, width: 1196, height: cao });
const cho = async (page, ms = 1500) => { await page.waitForLoadState("networkidle").catch(() => {}); await page.waitForTimeout(ms); };
const nut = (page, ten) => page.getByRole("button", { name: ten, exact: true });

export default async ({ page, chup, khoanh, mo }) => {
  await mo("quy-trinh-duyet");
  await page.getByRole("tab", { name: /Phân việc/ }).click();
  await cho(page);
  // Khoanh trên dòng Lập phiếu giao hàng: dòng này phải đã có vai nhận. Đổi thử cách nhận để hiện cột người, không lưu.
  const dong = page.locator("tbody tr").filter({ hasText: "Lập phiếu giao hàng" });
  const han = page.getByLabel("Hạn làm của Lập phiếu giao hàng, tính bằng giờ");
  await han.fill("24");
  await dong.getByText("Ai rảnh thì nhận").click();
  await page.getByRole("option", { name: "Luôn giao một người" }).click();
  await page.waitForTimeout(600);
  await dong.locator("td").nth(5).locator("button, [role=combobox], input").first().click();
  await page.getByRole("option", { name: /Nguyễn Thị Hạnh/ }).click();
  await page.waitForTimeout(800);
  await khoanh([
    { loc: dong.locator("td").nth(1).locator("label, button, [role=switch]").first(), so: 1 },
    { loc: han, so: 2 },
    { loc: dong.locator("td").nth(3), so: 3 },
    { loc: dong.locator("td").nth(4), so: 4 },
    { loc: dong.locator("td").nth(5), so: 5 },
    { loc: page.getByRole("button", { name: /^Lưu/ }).last(), so: 6 },
  ]);
  await chup("pv-01-phan-viec", { x: 244, y: 56, width: 1196, height: 984 });
};
