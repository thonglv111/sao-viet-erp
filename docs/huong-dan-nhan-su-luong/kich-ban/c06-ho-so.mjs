// Thay đổi nhân sự, máy tính. GHI DỮ LIỆU THẬT.
// BUOC=menu | chinhthuc | dieuchuyen | nghiviec | capnhat
const B = process.env.BUOC;
export default async ({ page: p, chup, khoanh, mo }) => {
  const R = p.viewportSize().width - 244;
  const cat = (h, y = 56) => ({ x: 244, y, width: R, height: h });
  const nut = (t) => p.getByRole("button", { name: t }).filter({ visible: true });
  const cho = (ms = 900) => p.waitForTimeout(ms);
  const chu = async (l) => (await l.innerText()).replace(/\s*\n+\s*|\t/g, " | ");
  const xong = async () => { await p.waitForFunction(() => !/Đang tải/.test(document.body.innerText), null, { timeout: 7000 }).catch(() => {}); await cho(600); };
  const dong = (t) => p.locator("table tbody tr").filter({ hasText: t }).first();
  const mucmenu = async (ten, muc) => { await mo("nhan-su"); await xong(); await dong(ten).click(); await cho(1300); await nut(/Thao tác hồ sơ/).click(); await cho(500); if (muc) { await p.getByText(muc, { exact: false }).filter({ visible: true }).last().click(); await cho(1000); } };
  const hop = p.locator("[role=dialog],[role=alertdialog]").last();
  const xn = hop.getByRole("button", { name: "Xác nhận" });
  const chuphop = async (ten) => { const b = await hop.locator("> *").first().boundingBox(); await chup(ten, { x: b.x - 10, y: Math.max(0, b.y - 10), width: b.width + 20, height: b.height + 20 }); };
  if (B === "menu") { await mucmenu("Đặng Quốc Bảo"); await khoanh([{ loc: nut(/Thao tác hồ sơ/) }, { loc: p.getByText("Chuyển chính thức").last() }]); await chup("ns-60-thao-tac", { x: 360, y: 0, width: 1080, height: 480 }); }
  if (B === "chinhthuc") { await mucmenu("Đặng Quốc Bảo", "Chuyển chính thức"); await hop.locator("input,textarea").last().fill("Hết thử việc, tổ trưởng đề nghị nhận"); await khoanh([{ loc: hop.locator("input").first() }, { loc: xn }]); await chuphop("ns-61-chinh-thuc"); await xn.click(); await cho(1500); console.log((await chu(p.locator("body"))).split("Nhật ký").slice(1).join("").slice(0, 500)); }
  if (B === "dieuchuyen") { await mucmenu("Bùi Thanh Tùng", "Điều chuyển tổ"); await hop.locator("select").first().selectOption({ label: "Tổ Dán" }); await hop.locator("input,textarea").last().fill("Tổ Dán thiếu người mùa Tết"); await khoanh([{ loc: hop.locator("select").first() }, { loc: xn }]); await chuphop("ns-62-dieu-chuyen"); await hop.getByRole("button", { name: "Hủy" }).click(); }
  if (B === "nghiviec") { await mucmenu("Trương Minh Đức", "Thôi việc"); await hop.locator("input,textarea").last().fill("Xin nghỉ về quê"); await khoanh([{ loc: hop.locator("input,textarea").last() }, { loc: xn }]); await chuphop("ns-63-nghi-viec"); await hop.getByRole("button", { name: "Hủy" }).click(); }
  if (B === "capnhat") { await mo("nhan-su"); await xong(); await nut(/Yêu cầu cập nhật/).click(); await cho(1500); console.log(await chu(hop)); const m = hop.getByRole("button", { name: /Mở để duyệt|Xem quy trình/ }).first(); await khoanh([{ loc: m }]); await chuphop("ns-64-yeu-cau-cap-nhat");
    await m.click(); const ngan = p.locator(".don-ngan"); await ngan.waitFor(); await cho(2000); await khoanh([{ loc: ngan.getByRole("button", { name: "Duyệt", exact: true }) }, { loc: ngan.getByRole("button", { name: "Từ chối" }) }]); const k = await ngan.boundingBox(); await chup("ns-65-ngan-ho-so", { x: k.x, y: 0, width: k.width, height: 420 }); await ngan.getByRole("button", { name: "Duyệt", exact: true }).click(); await cho(7000); console.log(await chu(ngan)); }
};
