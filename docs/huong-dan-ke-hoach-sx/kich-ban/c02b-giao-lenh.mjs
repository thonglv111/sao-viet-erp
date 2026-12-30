// Chương 2: Hàng chờ tiếp nhận, hộp Giao, tab Lệnh sản xuất (màn mới 23/12/2026). Không bấm Giao cuối.
//   BUOC=giao  người có ô Giao lệnh, còn ít nhất hai lệnh Chưa giao: khsx-10, 12, 13. LENH1, LENH2 là hai lệnh tick,
//              NGUOI là người chọn trong hộp.
//   BUOC=lenh  người vừa được giao một bài ghép mà chưa mở: khsx-14. BAI là mã bài mới giao, BAI2 là một bài khác trên lưới.
//   BUOC=tao   XOÁ THẬT lệnh Nháp LENH1 rồi tạo lại từ chip Chưa có lệnh: khsx-11. Chỉ chạy trên DB thử.
const { LENH1 = "LSX26-0022", LENH2 = "LSX26-0023", NGUOI = "Lan", BAI = "GB26-0009", BAI2 = "GB26-0001", BUOC = "giao" } = process.env;
export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  await page.addStyleTag({ content: "[data-sonner-toaster]{display:none!important}" }).catch(() => {});
  await mo("ke-hoach-sx");
  const main = page.locator("main").first();
  const dong = (ma) => page.locator("tbody tr").filter({ hasText: ma }).first();
  const cot = (ten) => page.getByRole("columnheader", { name: ten }).first();
  const cat = async (ten, cao) => { const b = await main.boundingBox(); await chup(ten, { x: b.x, y: b.y, width: b.width, height: cao }); };

  if (BUOC === "giao") {
    await page.getByRole("tab", { name: /Hàng chờ tiếp nhận/ }).click();
    await dong(LENH1).waitFor({ timeout: 20000 });
    await page.waitForTimeout(1500);
    await khoanh([
      { loc: page.getByRole("tab", { name: /Hàng chờ tiếp nhận/ }) },
      { loc: page.getByRole("group", { name: "Lọc theo trạng thái" }) },
      { loc: cot("Giấy") },
      { loc: page.getByRole("button", { name: "Cột", exact: true }) },
    ]);
    await cat("khsx-10-hang-cho", 560);
    await xoaKhoanh();

    await dong(LENH1).getByRole("checkbox").check();
    await dong(LENH2).getByRole("checkbox").check();
    await page.waitForTimeout(500);
    await khoanh([
      { loc: dong(LENH1).getByRole("checkbox") },
      { loc: page.getByRole("region", { name: "Lệnh đã chọn" }) },
    ]);
    await cat("khsx-12-giao-lenh", 560);
    await xoaKhoanh();

    await page.getByRole("region", { name: "Lệnh đã chọn" }).getByRole("button", { name: "Giao", exact: true }).click();
    const hop = page.getByRole("dialog").last();
    await hop.getByRole("radio").first().waitFor({ timeout: 10000 });
    await hop.getByRole("radio", { name: new RegExp(NGUOI) }).check();
    await page.waitForTimeout(400);
    await khoanh([
      { loc: hop.getByRole("searchbox", { name: "Tìm người phụ trách" }) },
      { loc: hop.getByRole("radiogroup", { name: "Người phụ trách" }) },
      { loc: hop.getByRole("button", { name: "Giao", exact: true }) },
    ]);
    const h = await hop.boundingBox();
    await chup("khsx-13-hop-giao", { x: h.x - 24, y: h.y - 24, width: h.width + 48, height: h.height + 48 });
    return;
  }

  if (BUOC === "tao") {
    await page.getByRole("tab", { name: /Hàng chờ tiếp nhận/ }).click();
    await dong(LENH1).getByRole("checkbox").check();
    await page.getByRole("region", { name: "Lệnh đã chọn" }).getByRole("button", { name: "Xoá", exact: true }).click();
    await page.getByRole("dialog").last().getByRole("button", { name: /^Xoá/ }).click();
    const chip = page.getByRole("group", { name: "Lọc theo trạng thái" }).getByRole("button", { name: /Chưa có lệnh/ });
    await chip.waitFor({ timeout: 15000 });
    await chip.click();
    const o = page.locator("tbody tr").first().getByRole("checkbox");
    await o.waitFor({ timeout: 15000 });
    await o.check();
    await page.waitForTimeout(800);
    const nutTao = page.getByRole("region", { name: "Dòng đơn đã chọn" }).getByRole("button", { name: "Tạo lệnh" });
    await khoanh([{ loc: chip }, { loc: o }, { loc: nutTao }]);
    await cat("khsx-11-tao-lenh", 300);
    await xoaKhoanh();
    await nutTao.click();
    await page.waitForTimeout(3500);
    console.log((await main.innerText()).slice(0, 900));
    return;
  }

  const tab = page.getByRole("tab", { name: /^Lệnh sản xuất/ });
  if (await tab.count()) await tab.click();
  await dong(BAI).waitFor({ timeout: 20000 });
  await page.waitForTimeout(1500);
  await khoanh([
    { loc: page.locator(".khsx-loc-hang").first() },
    { loc: dong(BAI).locator("[aria-label='Mới giao cho bạn, chưa mở']").first(), pad: 6, tren: true },
    { loc: dong(BAI2).getByRole("button").first() },
  ]);
  await cat("khsx-14-tab-lenh", 520);
};
