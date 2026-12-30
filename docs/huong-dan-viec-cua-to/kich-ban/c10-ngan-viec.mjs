// Ảnh ngăn việc một màn (tab Làm việc, Vật tư, Lịch sử): vtt-13, 21, 23 đến 26, 30 đến 32, 40 đến 44,
// 50, 51, 60 đến 63. Chạy trên BẢN SAO DB (máy chủ riêng, biến API) vì đoạn cần sửa vài dòng trên bản sao.
//   API=http://localhost:8011 BUOC=13,23 node chup-ui.mjs c10-ngan-viec.mjs ../hinh
// Dữ liệu (28/12/2026): LSX26-0026 (Gỡ hàng tổ 38, Dán tổ 30), LSX26-0007 (tổ 14, 21), LSX26-0009 (tổ 13),
// T08-197 (tổ 14), LSX26-0007 Cân hàng (tổ 70).
// Cần sửa bản sao trước khi chụp:
//   25: việc Khuôn hộp (đã xong) của LSX26-0007 cho về released, khuon_nhan_luc = khuon_tra_luc = null.
//   44: cộng thêm 200 vào số tốt của lần ghi ở LSX26-0007 Cân hàng để còn hàng chưa gửi.
//   26: trả việc đó về completed, giữ khuon_nhan_luc, khuon_tra_luc = null.
//   40, 41: LSX26-0026 Gỡ hàng → Dán: lần giao 600 về 'proposed' (chưa xác nhận), bỏ lần giao 399.
import { moViec, moTab, clipNgan } from "./chung.mjs";

export default async ({ page, chup, khoanh }) => {
  const chay = new Set((process.env.BUOC ?? "13").split(","));
  const hop = () => page.locator("[role=dialog]").last();
  // Khung bao các phần tử (hợp các hộp), chừa lề.
  const bao = async (locs, le = 10) => {
    const ds = [];
    for (const l of locs) { const b = await l.first().boundingBox(); if (b) ds.push(b); }
    const x = Math.max(0, Math.min(...ds.map((b) => b.x)) - le), y = Math.max(0, Math.min(...ds.map((b) => b.y)) - le);
    const x2 = Math.min(1440, Math.max(...ds.map((b) => b.x + b.width)) + le);
    const y2 = Math.min(950, Math.max(...ds.map((b) => b.y + b.height)) + le);
    return { x, y, width: x2 - x, height: y2 - y };
  };
  const the = (ngan, ten) => ngan.locator(`section.nv-the[aria-label="${ten}"]`);
  const go = (to, ma, ...loc) => moViec(page, `thuc-hien-sx:${to}`, ma, 0, ...loc);
  const chupHop = async (ten) => { await page.waitForTimeout(600); await chup(ten, await bao([hop()], 0)); };

  async function doan(so, ham) {
    if (!chay.has(so)) return;
    try { await ham(); } catch (e) { console.log("LỖI đoạn", so, e.message.slice(0, 300)); await page.screenshot({ path: `${process.env.NHAP ?? "."}/loi-${so}.png` }); }
  }

  await doan("13", async () => {
    const ngan = await go(38, "LSX26-0026");
    await chup("vtt-13-ngan-viec", await clipNgan(page));
  });
  await doan("21", async () => {
    const ngan = await go(30, "LSX26-0026");
    const nguoi = the(ngan, "Người và máy");
    await nguoi.getByRole("button", { name: /Giao( thêm)? người/ }).click();
    await page.waitForTimeout(1500);
    const c = await nguoi.boundingBox(), o = await ngan.getByPlaceholder(/Tìm tên/).boundingBox();
    const day = Math.max(c.y + c.height, o.y + 90);
    await chup("vtt-21-giao-nguoi", { x: Math.min(c.x, o.x) - 12, y: c.y - 8, width: c.width + 24, height: day - c.y + 16 });
    await page.keyboard.press("Escape");
  });
  await doan("23", async () => {
    const ngan = await go(38, "LSX26-0026");
    await khoanh([
      { loc: ngan.getByText(/^Đang chạy từ/).first(), so: 1 },
      { loc: ngan.getByRole("button", { name: /Tạm dừng/ }), so: 2 },
      { loc: ngan.getByRole("button", { name: /Kết thúc/ }), so: 3 },
    ]);
    const b = await clipNgan(page);
    await chup("vtt-23-dang-chay", { ...b, height: 190 });
  });
  await doan("24", async () => {
    const ngan = await go(13, "LSX26-0009", "In");
    await chup("vtt-24-chua-bat-dau-duoc", await bao([ngan.locator(".nv-hd__ten, h2"), ngan.getByRole("button", { name: /^Bắt đầu/ }), ngan.locator(".nv-vuong"), ngan.locator(".nv-khoi").first()]));
  });
  await doan("25", async () => {
    const ngan = await go(21, "LSX26-0007", "Khuôn hộp");
    const nguoi = the(ngan, "Người và máy");
    const nut = nguoi.getByRole("button", { name: /Yêu cầu xuất khuôn|Đã nhận( đủ)? khuôn/ }).first();
    await khoanh([{ loc: nut, so: 1 }]);
    await chup("vtt-25-nhan-khuon", await bao([nguoi], 16));
  });
  await doan("26", async () => {
    const ngan = await go(21, "LSX26-0007", "Khuôn hộp");
    const nguoi = the(ngan, "Người và máy");
    await khoanh([{ loc: nguoi.getByRole("button", { name: /Trả khuôn/ }), so: 1 }]);
    await chup("vtt-26-tra-khuon", await bao([nguoi], 16));
  });
  await doan("30", async () => {
    const ngan = await go(14, process.env.MA30 ?? "T08-197");
    await ngan.getByRole("button", { name: /Ghi sản lượng/ }).first().click();
    await page.waitForTimeout(1500);
    const h = hop();
    await h.getByLabel(/Số lượng làm được/).fill("150");
    await page.waitForTimeout(600);
    console.log("HOP 30:", await h.innerText());
    await khoanh([
      { loc: h.getByLabel(/Số lượng làm được/).locator(".."), so: 1 },
      { loc: h.getByRole("button", { name: "+10", exact: true }).locator(".."), so: 2 },
      { loc: h.getByText("Người làm lần này").locator("xpath=ancestor::div[2]"), so: 3 },
      { loc: h.getByText("Thêm người tổ khác"), so: 4 },
      { loc: h.getByRole("button", { name: "Ghi sản lượng" }).last(), so: 5 },
    ]);
    await chupHop("vtt-30-ghi-san-luong");
    await h.getByText("Ghi chú", { exact: true }).scrollIntoViewIfNeeded();
    await page.waitForTimeout(500);
    await khoanh([
      { loc: h.getByText("Khoán", { exact: true }).locator(".."), so: 6 },
      { loc: h.getByText("Tuỳ chọn lần này", { exact: true }).locator("xpath=ancestor::div[2]"), so: 7 },
      { loc: h.getByText("Việc phát sinh", { exact: true }).locator("../.."), so: 8 },
    ]);
    await chupHop("vtt-30b-ghi-san-luong-duoi");
    await page.keyboard.press("Escape");
  });
  await doan("31", async () => {
    const ngan = await go(38, "LSX26-0026");
    await ngan.getByText(/^Lần 2/).first().click();
    await page.waitForTimeout(1200);
    const sl = the(ngan, "Sản lượng");
    await sl.scrollIntoViewIfNeeded();
    await chup("vtt-31b-mo-lan", await bao([sl]));
    await ngan.getByRole("button", { name: /Sửa số/ }).first().click();
    await page.waitForTimeout(1500);
    await chupHop("vtt-32-sua-so");
    await page.keyboard.press("Escape");
  });
  await doan("43", async () => {
    const ngan = await go(30, "LSX26-0026");
    await ngan.getByRole("button", { name: /^Đã nhận/ }).or(ngan.getByRole("link", { name: /^Đã nhận/ })).first().click();
    await page.waitForTimeout(1500);
    await chup("vtt-43-da-nhan", await bao([the(ngan, "Nhận và giao")]));
  });
  await doan("40", async () => {
    const ngan = await go(38, "LSX26-0026");
    await ngan.getByRole("button", { name: /chờ tổ sau nhận|^Đã nhận/ }).last().click();
    await page.waitForTimeout(1500);
    await chup("vtt-40-giao-di", await bao([the(ngan, "Nhận và giao")]));
  });
  await doan("41", async () => {
    const ngan = await go(30, "LSX26-0026");
    await chup("vtt-41-nhan-vao", await bao([ngan.locator(".nv-hd__ten, h2"), the(ngan, "Nhận và giao")], 14));
  });
  await doan("44", async () => {
    const ngan = await go(70, "LSX26-0007", "Cân hàng");
    await chup("vtt-44-gui-nhap-kho", await bao([the(ngan, "Nhận và giao")], 14));
  });
  await doan("50", async () => {
    const ngan = await go(14, "LSX26-0007", "Hoàn thành");
    await moTab(page, "Vật tư");
    console.log("50:", (await ngan.innerText()).slice(0, 900));
    await khoanh([
      { loc: ngan.getByRole("button", { name: /Yêu cầu nhập kho/ }), so: 1 },
      { loc: ngan.getByRole("button", { name: /Yêu cầu bổ sung|Yêu cầu cấp vật tư|Sửa đề nghị/ }), so: 2 },
    ]);
    const b = await clipNgan(page);
    await chup("vtt-50-tab-vat-tu", { ...b, height: Number(process.env.CAO50 ?? 620) });
    await ngan.getByRole("button", { name: /Yêu cầu bổ sung/ }).click();
    await page.waitForTimeout(1500);
    await chupHop("vtt-51-bo-sung");
    await page.keyboard.press("Escape");
  });
  // Đoạn 62 cần việc chạy máy đang chạy: bản sao gắn máy cho In của T08-197 (may_id = 4).
  await doan("60", async () => {
    const ngan = await go(14, "T08-197");
    await ngan.getByRole("button", { name: /Tạm dừng/ }).click();
    await page.waitForTimeout(1000);
    await chupHop("vtt-60-tam-dung");
    await page.keyboard.press("Escape");
    await page.waitForTimeout(600);
    await ngan.locator(".thsx-b-menu > button").first().click();
    await page.waitForTimeout(800);
    await chup("vtt-62-menu-doi-may", { ...(await clipNgan(page)), height: 250 });
    await page.getByText("Đổi máy", { exact: true }).last().click();
    await page.waitForTimeout(1200);
    await chupHop("vtt-62b-doi-may");
    await page.keyboard.press("Escape");
  });
  await doan("61", async () => {
    const ngan = await go(14, "LSX26-0007", "Hoàn thành");
    const b = await clipNgan(page);
    await chup("vtt-61b-hoan-thanh", { ...b, height: 190 });
  });
  await doan("63", async () => {
    await page.goto(`${process.env.BASE ?? "http://localhost:5173"}/?man=thuc-hien-sx:14`);
    await page.getByRole("button", { name: /Báo dừng máy/ }).first().click();
    await page.waitForTimeout(1500);
    await chupHop("vtt-63-bao-dung-may");
  });
  // Bài ghép: chạy máy chủ riêng trỏ vào bản sao có bài GB26-0003 đã phát (BUOC=bai).
  await doan("bai", async () => {
    const ngan = await go(11, "GB26-0003");
    const sl = the(ngan, "Sản lượng");
    await sl.scrollIntoViewIfNeeded();
    await chup("vtt-33-bai-ghep", await bao([sl]));
  });
};
