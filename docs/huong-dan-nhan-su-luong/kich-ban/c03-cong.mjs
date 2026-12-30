// Nhân sự theo dõi và chốt công, máy tính. GHI DỮ LIỆU THẬT.
// BUOC=nhatky | chinhcong | bangcong | ngay (chấm bù) | nguoi | duyetcc | tangca (xác nhận tăng ca) | chot (chốt công tháng 11) | lichnghi
const B = process.env.BUOC;
export default async ({ page: p, chup, khoanh, mo }) => {
  const R = p.viewportSize().width - 244;
  const cat = (h, y = 56) => ({ x: 244, y, width: R, height: h });
  const nut = (t) => p.getByRole("button", { name: t }).filter({ visible: true });
  const tab = (t) => p.locator("button,[role=tab]").filter({ hasText: t }).filter({ visible: true }).first();
  const dong = (t) => p.locator("table tbody tr").filter({ hasText: t }).first();
  const cho = (ms = 900) => p.waitForTimeout(ms);
  const chu = async (l) => (await l.innerText()).replace(/\s*\n+\s*|\t/g, " | ");
  const xong = async () => { await p.waitForFunction(() => !/Đang tải/.test(document.body.innerText), null, { timeout: 7000 }).catch(() => {}); await cho(600); };
  const hop = p.locator("[role=dialog]").first();
  const kyO = () => p.getByLabel("Kỳ chấm công").first();
  const thang = async (t) => { await kyO().click(); await cho(400); await nut(new RegExp("^Tháng " + t + "$")).last().click(); await xong(); };
  if (B === "nhatky") { await mo("cham-cong"); await tab("Nhật ký chấm công").click(); await xong(); await khoanh([{ loc: p.getByText("Quên chấm RA").first().locator("xpath=.."), pad: 6 }, { loc: nut("Lọc") }, { loc: dong("Chưa chấm ra") }]); await chup("ns-30-nhat-ky", cat(720)); }
  if (B === "chinhcong") { await mo("cham-cong"); await tab("Yêu cầu chỉnh công").click(); await xong(); console.log(await chu(dong("Hoàng Anh Tú")));
    const d = dong("Hoàng Anh Tú"); await khoanh([{ loc: d.locator("input,select").first() }, { loc: d.getByRole("button", { name: "Duyệt" }), tren: true }, { loc: d.getByRole("button", { name: "Từ chối" }), tren: true }]); await chup("ns-31-yeu-cau-chinh-cong", cat(640)); }
  if (B === "bangcong") { await mo("cham-cong"); await tab("Bảng công tháng").click(); await xong(); await khoanh([{ loc: kyO() }, { loc: p.getByText("ngày treo (bấm").first().locator("xpath=.."), pad: 3 }, { loc: nut("Xác nhận TC theo phiếu") }, { loc: nut("Chốt công tháng") }]); await chup("ns-32-bang-cong", cat(894));
    await p.getByText("ngày treo (bấm").first().click(); await cho(); console.log((await chu(p.locator("body"))).slice(400, 2200)); }
  if (B === "ngay") { await mo("cham-cong"); await tab("Bảng công tháng").click(); await xong();
    await dong("Nguyễn Thu Hà").locator("td").nth(3 + 15).locator("button,div,span").first().click(); await cho(1000);
    const o = hop.locator("input:not([type=checkbox])"); console.log(await o.evaluateAll((e) => e.map((x) => x.type + "=" + x.value + "/" + x.placeholder)));
    const ra = hop.locator("select").filter({ has: p.locator("option[value=out]") }).first(); await ra.selectOption("out"); await o.nth(0).click(); await o.nth(0).fill("17:05"); await p.keyboard.press("Tab"); await o.last().fill("Quên bấm Ra, có camera cổng"); await cho(300);
    const b = await hop.locator("> *").first().boundingBox();
    await khoanh([{ loc: ra }, { loc: o.nth(0) }, { loc: hop.locator("select").last() }, { loc: o.last() }, { loc: hop.getByRole("button", { name: "Thêm chấm bù" }) }]);
    await chup("ns-33-cham-bu", { x: b.x - 12, y: Math.max(0, b.y - 12), width: b.width + 24, height: Math.min(b.height + 24, 950) });
    await hop.getByRole("button", { name: "Thêm chấm bù" }).click(); await cho(1500); console.log((await chu(hop)).slice(0, 400)); }
  if (B === "nguoi") { await mo("cham-cong"); await tab("Bảng công tháng").click(); await xong(); await thang(11); await p.getByText("Hoàng Anh Tú").first().click(); await cho(1200); await chup("ns-35-cong-mot-nguoi"); }
  if (B === "duyetcc") { await mo("cham-cong"); await tab("Yêu cầu chỉnh công").click(); await xong(); for (const t of ["Hoàng Anh Tú", "Vũ Thị Thu"]) { await dong(t).getByRole("button", { name: "Duyệt" }).click(); await cho(1300); } console.log((await chu(p.locator("body"))).split("Nội quy công ty").pop().slice(300, 900)); }
  if (B === "tangca") { await mo("cham-cong"); await tab("Bảng công tháng").click(); await xong(); await thang(11); await nut(/Xác nhận TC theo phiếu/).click(); await cho(1200);
    const o = hop.locator("input:not([type=checkbox])").first(); await o.click(); await o.fill("18/11/2026"); await p.keyboard.press("Tab"); await cho(1200); const ld = hop.getByPlaceholder(/Lý do xác nhận/); await ld.fill("Tổ In làm tới 19h30 theo lệnh sản xuất"); await cho(300);
    const x = hop.getByRole("button", { name: /^Xác nhận \(/ }); const b = await hop.locator("> *").first().boundingBox();
    await khoanh([{ loc: o }, { loc: hop.locator("tbody tr, [class*=row]").filter({ hasText: "Phạm Văn Nam" }).first().locator("input[type=checkbox]") }, { loc: ld }, { loc: x }]);
    await chup("ns-37-xac-nhan-tang-ca", { x: b.x - 12, y: Math.max(0, b.y - 12), width: b.width + 24, height: Math.min(b.height + 24, 950) });
    await x.click(); await cho(1500); console.log(await hop.count() ? (await chu(hop)).slice(0, 500) : "đã đóng hộp"); }
  if (B === "chot") { await mo("cham-cong"); await tab("Bảng công tháng").click(); await xong(); await thang(11); console.log((await chu(p.locator("body"))).split("Nội quy công ty").pop().slice(200, 1100)); await khoanh([{ loc: kyO() }, { loc: nut("Chốt công tháng") }]); await chup("ns-36-chot-cong", cat(620));
    await nut("Chốt công tháng").click(); await cho(1500); if (await hop.count()) { console.log("hộp", await chu(hop)); await hop.getByRole("button").last().click(); await cho(1500); }
    console.log("sau", (await chu(p.locator("body"))).split("Nội quy công ty").pop().slice(200, 900)); }
  if (B === "lichnghi") { await mo("nghi-phep"); await tab("Lịch nghỉ").click(); await xong(); await chup("ns-34-lich-nghi", cat(520)); }
};
