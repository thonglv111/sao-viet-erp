// Tạm ứng và lương đợt 1 tháng 12/2026, máy tính. GHI DỮ LIỆU THẬT.
// BUOC=duyet | hangloat (CHI_CHUP=1 thì không bấm Lập) | duyetnhieu (nhân sự) | phieuchi (kế toán)
const B = process.env.BUOC;
export default async ({ page: p, chup, khoanh, mo }) => {
  const R = p.viewportSize().width - 244;
  const cat = (h, y = 56) => ({ x: 244, y, width: R, height: h });
  const nut = (t) => p.getByRole("button", { name: t }).filter({ visible: true });
  const tab = (t) => p.locator("button,[role=tab]").filter({ hasText: t }).filter({ visible: true }).first();
  const cho = (ms = 900) => p.waitForTimeout(ms);
  const chu = async (l) => (await l.innerText()).replace(/\s*\n+\s*|\t/g, " | ");
  const man = async (d = 900) => console.log((await chu(p.locator("body"))).split("Tạm ứng của tôi").pop().slice(0, d));
  const xong = async () => { await p.waitForFunction(() => !/Đang tải/.test(document.body.innerText), null, { timeout: 7000 }).catch(() => {}); await cho(600); };
  const hop = p.locator("[role=dialog],[role=alertdialog]").first();
  const vao = async () => { await mo("luong"); await xong(); await p.getByTitle(/Duyệt tạm ứng, lập phiếu chi/).first().click(); await xong(); };
  const dong = (t) => p.locator("table tbody tr").filter({ hasText: t }).first();
  if (B === "duyet") { await vao(); const d = dong("Hoàng Anh Tú"); await khoanh([{ loc: tab("Chờ duyệt") }, { loc: d.locator("button").nth(1), tren: true }, { loc: d.locator("button").nth(2), tren: true }, { loc: nut(/Lập phiếu/).first() }]); await chup("ns-50-duyet-tam-ung", cat(530));
    await d.locator("button").nth(1).click(); await cho(1500); if (await hop.count()) { console.log("hộp", await chu(hop)); await hop.getByRole("button").last().click(); await cho(1200); } await man(); }
  if (B === "hangloat") { await vao(); await nut(/Lập phiếu/).first().click(); await cho(1200); await hop.getByRole("button", { name: /Chọn đủ ĐK/ }).click(); await cho(500);
    // Người chưa khai mức lương đợt 1 (ô tiền trống) thì bỏ tick, không là nút Lập bị khoá.
    for (const r of await hop.locator("tbody tr").all()) if (!(await r.locator("input").last().inputValue()) || (await r.locator("input").last().inputValue()) === "0") await r.locator("input[type=checkbox]").uncheck();
    await hop.locator("tr").filter({ hasText: "Phạm Văn Nam" }).scrollIntoViewIfNeeded(); await cho(400); const lap = hop.getByRole("button", { name: /^Lập \d+ phiếu/ }); console.log(await lap.innerText());
    await khoanh([{ loc: hop.getByRole("radio").first() }, { loc: hop.getByRole("button", { name: /Chọn đủ ĐK/ }) }, { loc: hop.locator("tr").filter({ hasText: "Phạm Văn Nam" }).locator("input").last() }, { loc: lap }]);
    await chup("ns-51-lap-dot-1", { x: 250, y: 40, width: 940, height: 870 }); if (process.env.CHI_CHUP) return; await lap.click(); await cho(2500); console.log("còn hộp", await hop.count(), await hop.count() ? (await chu(hop)).slice(0, 400) : ""); await man(1500); }
  if (B === "duyetnhieu") { await vao(); await tab("Chờ duyệt").click(); await xong(); await p.locator("table thead input[type=checkbox]").first().check(); await cho(500); await man(400); const l = nut(/^(✓ )?Duyệt \d|^Duyệt/).first(); console.log(await l.innerText()); await l.click(); await cho(1500); if (await hop.count()) { console.log("hộp", await chu(hop)); await hop.getByRole("button").last().click(); await cho(1500); } await man(400); }
  if (B === "phieuchi") { await vao(); await tab("Chờ chi").click(); await xong(); await p.locator("table thead input[type=checkbox]").first().check(); await cho(500); const l = nut(/^Lập phiếu chi cho/); console.log(await l.innerText());
    await khoanh([{ loc: p.locator(".lg-tu-tabs button, [role=tab], button").filter({ hasText: /^Chờ chi\s*\d/ }).filter({ visible: true }).first() }, { loc: p.locator("table thead input[type=checkbox]").first() }, { loc: l }]); await chup("ns-52-cho-chi", cat(720)); await l.click(); await cho(1500); console.log(await chu(hop));
    const x = hop.getByRole("button", { name: /^Lập \d+ phiếu chi/ }).last(); const b = await hop.locator("> *").first().boundingBox(); await khoanh([{ loc: x }]); await chup("ns-53-phieu-chi", { x: b.x - 10, y: Math.max(0, b.y - 10), width: b.width + 20, height: Math.min(b.height + 20, 950) });
    await x.click(); await cho(2500); console.log("còn hộp", await hop.count(), await hop.count() ? (await chu(hop)).slice(0, 300) : ""); await man(700); }
};
