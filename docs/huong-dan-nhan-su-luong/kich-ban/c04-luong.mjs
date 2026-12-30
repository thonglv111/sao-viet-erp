// Bảng lương tháng 11/2026, máy tính. GHI DỮ LIỆU THẬT, chạy lần lượt.
// BUOC=khoitao | tinhlai | sua | molai | chot | congbo | dachi (kế toán)
const B = process.env.BUOC;
export default async ({ page: p, chup, khoanh, mo }) => {
  const R = p.viewportSize().width - 244;
  const cat = (h, y = 56) => ({ x: 244, y, width: R, height: h });
  const nut = (t) => p.getByRole("button", { name: t }).filter({ visible: true });
  const tab = (t) => p.locator("button,[role=tab]").filter({ hasText: t }).filter({ visible: true }).first();
  const cho = (ms = 900) => p.waitForTimeout(ms);
  const chu = async (l) => (await l.innerText()).replace(/\s*\n+\s*|\t/g, " | ");
  const man = async (d = 1500) => console.log((await chu(p.locator("body"))).split("Nội quy công ty").pop().slice(0, d));
  const xong = async () => { await p.waitForFunction(() => !/Đang tải/.test(document.body.innerText), null, { timeout: 7000 }).catch(() => {}); await cho(600); };
  const hop = p.locator("[role=dialog],[role=alertdialog]").first();
  const ky = p.getByRole("button", { name: /^Kỳ lương/ }).first();
  const vao = async (t = 11) => { await mo("luong"); await xong(); await tab("Bảng lương tháng").click(); await xong(); await ky.click(); await cho(400); await nut(new RegExp("^Tháng " + t + "$")).last().click(); await xong(); };
  const dong = (t) => p.locator("table tbody tr").filter({ hasText: t }).first();
  if (B === "khoitao") { await vao(); await khoanh([{ loc: ky }, { loc: nut("Khởi tạo bảng lương").first() }]); await chup("ns-40-khoi-tao", cat(420));
    await nut("Khởi tạo bảng lương").first().click(); await cho(2000); await xong(); if (await hop.count()) console.log("hộp", await chu(hop)); await man(2500); }
  if (B === "tinhlai") { await vao(); await khoanh([{ loc: nut("Tính lại").first() }, { loc: nut("Chốt").first() }, { loc: nut("Xem tóm tắt").first() }, { loc: dong("Trần Quốc Việt").locator("button").first() }]); await nut("Tính lại").first().hover();
    await nut("Tính lại").first().click(); await cho(2500); await xong(); await man(700);
    await khoanh([{ loc: nut("Tính lại").first() }, { loc: nut(/Xem rút gọn|Xem tóm tắt/).first() }, { loc: p.locator(".lg-formula-bar") }, { loc: dong("Trần Quốc Việt").locator("button").first() }, { loc: dong("Trần Quốc Việt").locator("button").nth(1), tren: true }]); await chup("ns-41-bang-luong", cat(894)); }
  if (B === "sua") { await vao(); const d = dong("Hoàng Anh Tú"); await d.locator("button").first().scrollIntoViewIfNeeded(); await d.locator("button").first().click(); await cho(1200); console.log(await chu(hop));
    const o = (t) => hop.locator("label").filter({ hasText: t }).locator("input,textarea").first();
    await o("phạt 5S").fill("50000"); const gc = hop.locator("label").filter({ hasText: /^\s*Ghi chú\s*$/ }).locator("input,textarea").first(); await gc.fill("Chưa mặc đồng phục ngày 10/11");
    const dc = o("Điều chỉnh lương"); if (await dc.inputValue()) await dc.fill(""); await cho(400);
    await khoanh([{ loc: o("phạt 5S") }, { loc: hop.getByRole("button", { name: /Thêm khoản phát sinh/ }) }, { loc: gc }, { loc: hop.getByRole("button").last() }]);
    const b = await hop.locator("> *").first().boundingBox(); console.log(b); await chup("ns-42-sua-luong", { x: b.x - 10, y: Math.max(0, b.y - 10), width: b.width + 20, height: Math.min(b.height + 20, p.viewportSize().height - Math.max(0, b.y - 10)) });
    await hop.getByRole("button").last().click(); await cho(1800); console.log("còn hộp:", await hop.count()); console.log(await chu(d)); }
  if (B === "molai") { await vao(); await nut("Mở lại").click(); await cho(1500); if (await hop.count()) console.log("hộp", await chu(hop)); await man(600); }
  if (B === "chot") { await vao(); await khoanh([{ loc: nut("Chốt").first() }]); await chup("ns-43-chot", cat(400)); await nut("Chốt").first().click(); await cho(2000); await xong(); await man(700); }
  if (B === "congbo") { await vao(); await nut("Công bố phiếu").click(); await cho(500); await nut("14 ngày").click(); await cho(300);
    await khoanh([{ loc: nut("Công bố phiếu") }, { loc: nut("14 ngày") }, { loc: nut("Công bố").filter({ hasText: /^Công bố$/ }), tren: true }]); await chup("ns-44-cong-bo", cat(560)); await nut("Công bố").filter({ hasText: /^Công bố$/ }).click(); await cho(1500); await man(700);
    await khoanh([{ loc: nut("Xuất Excel") }, { loc: nut("File chuyển khoản") }, ...((await nut("Đã chi").count()) ? [{ loc: nut("Đã chi") }] : [])]); await chup("ns-45-da-chot", cat(430)); }
  if (B === "dachi") { await vao(); await khoanh([{ loc: nut("File chuyển khoản") }, { loc: nut("Đã chi") }]); await chup("ns-46-da-chi", cat(430)); await nut("Đã chi").click(); await cho(1500); await man(700); }
};
