// Chương Xếp lịch (màn làm lại 12/12, sửa lại 23/12/2026). Không ghi dữ liệu: tick, mở hộp rồi Huỷ, mở ngăn.
//   BUOC=cho  cần một cụm đủ vật tư (CUM1, CUM2) và một lệnh thiếu (THIEU): khsx-40, 41, 42, 43.
//   BUOC=da   cần lệnh DA_DAY ở tab Đã đẩy, chưa việc nào bắt đầu: khsx-44.
const { CUM1 = "LSX26-0022", CUM2 = "LSX26-0023", THIEU = "LSX26-0018", DA_DAY = "LSX26-0020", BUOC = "cho" } = process.env;
export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  await page.addStyleTag({ content: "[data-sonner-toaster]{display:none!important}" }).catch(() => {});
  await mo("xep-lich");
  await page.getByRole("tab", { name: /Chờ đẩy/ }).waitFor({ timeout: 20000 });
  await page.waitForTimeout(2500);
  const main = page.locator("main").first();
  const hang = (ma) => page.locator("main tbody tr").filter({ hasText: ma }).first();
  const cot = (ten) => page.getByRole("columnheader", { name: ten }).first();
  const cat = async (ten, duoi, du = 24) => {
    const b = await main.boundingBox(); const d = await duoi.boundingBox();
    await chup(ten, { x: b.x, y: b.y, width: b.width, height: Math.min(d.y + d.height + du, page.viewportSize().height) - b.y });
    await xoaKhoanh();
  };
  const catHop = async (ten, hop, du = 0) => {
    const h = await hop.boundingBox();
    await chup(ten, { x: Math.max(h.x - du, 0), y: Math.max(h.y - du, 0), width: Math.min(h.width + 2 * du, 1440 - Math.max(h.x - du, 0)), height: Math.min(h.height + 2 * du, page.viewportSize().height) });
    await xoaKhoanh();
  };

  if (BUOC === "da") {
    await page.getByRole("tab", { name: /Đã đẩy/ }).click();
    await page.waitForTimeout(1500);
    await hang(DA_DAY).getByText(DA_DAY).first().click();
    const ngan = page.getByRole("dialog").first();
    await ngan.getByRole("button", { name: "Thu hồi" }).waitFor();
    await page.waitForTimeout(1200);
    await khoanh([
      { loc: ngan.getByRole("button", { name: "Thu hồi" }) },
      { loc: ngan.getByRole("button", { name: "Đẩy cập nhật" }) },
      { loc: ngan.getByRole("tab", { name: "Lịch sử" }) },
    ]);
    return catHop("khsx-44-ngan-da-day", ngan);
  }

  await hang(CUM1).waitFor();
  await page.waitForTimeout(500);
  await khoanh([
    { loc: page.getByRole("tablist", { name: "Nhóm lệnh" }) },
    { loc: page.locator("main .lds-flt").first() },
    { loc: cot("Tình trạng") }, { loc: cot("Còn vướng") }, { loc: cot("Hàng về") },
    { loc: page.getByRole("button", { name: /^Cột/ }) },
  ]);
  const cuoi = page.locator("main tbody tr").last();
  await cat("khsx-40-luoi", cuoi, 0);

  await hang(CUM1).getByRole("checkbox").check();
  await page.waitForTimeout(500);
  const thanh = page.getByRole("region", { name: "Lệnh đã chọn" });
  await khoanh([{ loc: hang(CUM1).getByRole("checkbox") }, { loc: hang(CUM2).getByRole("checkbox") }, { loc: thanh }]);
  await cat("khsx-41-chon-cum", thanh);

  await thanh.getByRole("button", { name: "Đẩy xuống xưởng" }).click();
  const hop = page.getByRole("dialog").last();
  const nutDay = hop.getByRole("button", { name: /^Đẩy \d+ lệnh$/ });
  await nutDay.waitFor();
  await page.waitForTimeout(500);
  await catHop("khsx-42-xac-nhan", hop, 24);
  await hop.getByRole("button", { name: /^Hu[ỷỵ]$|^Hủy$/ }).click();
  await thanh.getByRole("button", { name: "Bỏ chọn" }).click();

  await hang(THIEU).getByText(THIEU).first().click();
  const ngan = page.getByRole("dialog").first();
  await ngan.getByRole("tab", { name: "Vật tư" }).waitFor();
  await page.waitForTimeout(1500);
  const c = (re) => ngan.getByRole("columnheader", { name: re }).first();
  await khoanh([{ loc: c(/trong kho/i) }, { loc: c(/đang về/i) }, { loc: c(/Tình trạng/) }]);
  const h = await ngan.boundingBox();
  await chup("khsx-43-ngan-thieu", { x: h.x, y: h.y, width: h.width, height: 440 });
};
