// Trang lệnh (tab Lệnh in) và trang bài ghép (tab Bài in), khsx-20 tới khsx-29.
// Đoạn lenh GHI DỮ LIỆU (tạo khuôn, Lưu thay đổi, Sẵn sàng): chạy trên bản sao DB, ví dụ
//   API=http://localhost:8011 BUOC=lenh node chup-ui.mjs c11-lenh-va-bai.mjs ../hinh
//   BUOC=lenh  lệnh LENH (Nháp, chỉ thiếu khuôn ở bước BUOC_KHUON): khsx-20, 21, 22, 22b, 23, 24.
//   BUOC=tick  tick hai lệnh LENH1, LENH2 ở Hàng chờ tiếp nhận (không bấm Ghép): khsx-25.
//   BUOC=bai   bài BAI: khsx-26, 27, 28; lệnh LENH3 nằm trong bài: khsx-29.
const { BUOC = "lenh", LENH = "LSX26-0021", BUOC_KHUON = "Khuôn hộp",
  LENH1 = "LSX26-0048", LENH2 = "LSX26-0047", BAI = "GB26-0003", LENH3 = "LSX26-0036" } = process.env;

export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  await page.addStyleTag({ content: "[data-sonner-toaster]{display:none!important}" }).catch(() => {});
  const main = page.locator("main").first();
  const cho = (ms) => page.waitForTimeout(ms);
  // Khối trên trang: thẻ .bi-the có tiêu đề `ten`.
  const khoi = (ten) => page.locator(".bi-the").filter({ has: page.getByText(ten, { exact: true }) }).first();
  // Cắt cột nội dung từ mép trên của `tu` tới mép dưới của `den`; khung cao đủ chứa nên không phải cuộn.
  const cat = async (ten, tu, den, le) => {
    await tu.scrollIntoViewIfNeeded();
    const b = await main.boundingBox();
    const a = await tu.boundingBox(); const z = await den.boundingBox();
    const y = Math.max(a.y - (le ?? 14), 0);
    await chup(ten, { x: b.x, y, width: b.width, height: Math.min(z.y + z.height + 14, page.viewportSize().height) - y });
    await xoaKhoanh();
  };
  const moDong = async (ma) => {
    await mo("ke-hoach-sx");
    await page.locator("tbody tr").first().waitFor({ timeout: 30000 });
    await page.getByPlaceholder(/Tìm mã lệnh/).fill(ma);
    await cho(2000);
    await page.locator("tbody").getByText(ma, { exact: true }).first().click();
    await page.getByRole("tab", { name: "Tệp đính kèm" }).waitFor({ timeout: 30000 });
    await cho(3500);
  };
  const nut = (ten) => page.getByRole("button", { name: ten }).first();

  if (BUOC === "tick") {
    await mo("ke-hoach-sx");
    const dong = (ma) => page.locator("tbody tr").filter({ hasText: ma }).first();
    await dong(LENH1).waitFor({ timeout: 30000 });
    await dong(LENH1).getByRole("checkbox").check();
    await dong(LENH2).getByRole("checkbox").check();
    await cho(1000);
    await khoanh([
      { loc: dong(LENH1).getByRole("checkbox"), so: 1 },
      { loc: dong(LENH2).getByRole("checkbox"), so: null },
      { loc: page.getByRole("button", { name: /^Ghép/ }).first(), so: 2 },
    ]);
    const b = await main.boundingBox();
    const z = await dong(LENH2).boundingBox();
    const g = await page.getByRole("button", { name: /^Ghép/ }).first().boundingBox();
    const day = Math.max(z.y + z.height, g.y + g.height);
    await chup("khsx-25-ghep-tick", { x: b.x, y: b.y, width: b.width, height: day - b.y });
    return;
  }

  if (BUOC === "bai") {
    await moDong(BAI);
    const dau = page.locator("main").getByText(BAI, { exact: true }).first();
    const vl = page.locator(".bai-vl").first();
    await khoanh([]);
    await cat("khsx-26-bai-chung", dau, khoi("Quy cách từng lệnh"));
    await cat("khsx-27-bai-quy-cach", vl, vl);
    await cat("khsx-28-bai-cong-doan", page.locator(".bi-doi").first(), page.locator(".bi-doi").first());
    await moDong(LENH3);
    await cat("khsx-29-lenh-trong-bai", page.locator("main").getByText(LENH3, { exact: true }).first(), page.locator(".lenh-doi").first());
    return;
  }

  await moDong(LENH);
  const tieuDe = page.locator("main").getByText(LENH, { exact: true }).first();
  const chonKhuon = () => page.getByRole("button", { name: `Chọn khuôn cho bước ${BUOC_KHUON}` }).first();
  await cat("khsx-20-tong-quan", tieuDe, page.locator(".lenh-doi").first(), 34);
  await cat("khsx-21-thong-tin", page.locator(".lenh-cuoi").first(), page.locator(".lenh-cuoi").first());
  await cat("khsx-22-cong-doan", page.locator(".lenh-vl").first(), page.locator(".lenh-doi").first());

  const hop = () => page.locator(".khsx-khuon-hop").first().locator("xpath=..");
  // Danh sách phải có sẵn ít nhất một khuôn của khách (tạo trước bằng nút Khuôn mới).
  await chonKhuon().click();
  await hop().waitFor();
  await cho(1000);
  await khoanh([
    { loc: hop().locator(".khsx-khuon-hop__ds") },
    { loc: hop().getByRole("button", { name: "Khuôn mới" }) },
  ]);
  // Cắt đúng mép hàng để không xén chữ: từ hàng 30 tới hàng 80 của bảng.
  const h = await hop().boundingBox();
  const hang = page.locator(".lenh-doi tbody tr");
  const tren = (await hang.nth(2).boundingBox()).y, cuoi = await hang.nth(6).boundingBox();
  const duoi = Math.max(h.y + h.height + 12, cuoi.y + cuoi.height);
  await chup("khsx-22b-chon-khuon", { x: cuoi.x, y: tren, width: h.x + h.width + 40 - cuoi.x, height: duoi - tren });
  await xoaKhoanh();
  await hop().locator(".khsx-khuon-hop__ds").getByText(/KB-/).first().click();
  await cho(800);
  await page.keyboard.press("Escape");
  await cho(500);

  await page.setViewportSize({ width: 1440, height: 1100 });
  await page.locator("tbody").getByRole("button", { name: new RegExp(`^${BUOC_KHUON}`) }).first().click();
  const nhan = page.getByText(/^bộ phận nhận$/i).first();
  await nhan.waitFor();
  await cho(1500);
  await khoanh([
    { loc: page.getByText("Cấu hình & Số lượng", { exact: true }).first().locator("xpath=..") },
    { loc: page.getByText(/^loại bước thực hiện$/i).first().locator("xpath=.."), ngoai: true },
    { loc: nhan.locator("xpath=.."), ngoai: true },
    { loc: page.getByText(/^Khuôn của bước/i).first().locator("xpath=../..") },
    { loc: page.getByText(/Sửa ở đây chưa ghi lại/).first() },
  ]);
  const n = await nhan.evaluate((e) => {
    let p = e; while (p && p.getBoundingClientRect().height < innerHeight * 0.9) p = p.parentElement;
    const r = p.getBoundingClientRect(); return { x: r.x, y: 0, width: Math.min(r.width, innerWidth - r.x), height: innerHeight };
  });
  await chup("khsx-23-ngan-buoc", n);
  await xoaKhoanh();
  await nut("Xong").click();
  await cho(800);

  await nut("Lưu thay đổi").click();
  await cho(4000);
  await nut("Sẵn sàng").click();
  await nut(/Mở lại để sửa/).waitFor({ timeout: 20000 });
  await cho(6000);
  await khoanh([]);
  await cat("khsx-24-san-sang", tieuDe, khoi("Quy cách"), 34);
};
