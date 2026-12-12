// Chương 5: Xếp lịch (màn làm lại 12/12/2026, lưới phẳng theo hạn giao). Không ghi dữ liệu: chỉ tick, mở hộp
// xác nhận rồi Huỷ, mở ngăn. Cần ít nhất: một cụm 2 lệnh đủ vật tư, một lệnh thiếu vật tư, một lệnh Đã đẩy.
// Ảnh: khsx-40-luoi, khsx-41-chon-cum, khsx-42-xac-nhan, khsx-43-ngan-thieu, khsx-44-ngan-da-day.
export default async ({ page, chup, khoanh, mo }) => {
  await page.addStyleTag({ content: "[data-sonner-toaster]{display:none!important}" }).catch(() => {});
  await mo("xep-lich");
  await page.getByRole("tab", { name: /Chờ đẩy/ }).waitFor({ timeout: 20000 });
  await page.waitForTimeout(2500);
  const hopNgan = async () => { const b = await page.locator("[role=dialog]").first().boundingBox(); return { x: b.x, y: 0, width: Math.min(b.width, 1440 - b.x), height: 950 }; };
  const hang = (ma) => page.locator("table.xh-bang tbody tr").filter({ hasText: ma }).first();

  // 1. Lưới Chờ đẩy
  await khoanh([
    { loc: page.getByRole("tab", { name: /Chờ đẩy/ }) },
    { loc: page.locator("button.xa-ln").first().locator("xpath=..") },
    { loc: page.getByRole("columnheader", { name: "Vật tư" }).first() },
    { loc: page.getByRole("columnheader", { name: "Còn thiếu" }).first() },
    { loc: page.getByRole("button", { name: /Hạn giao:/ }) },
    { loc: page.getByRole("button", { name: "Lọc", exact: true }) },
    { loc: page.getByRole("button", { name: "Cột", exact: true }) },
  ]);
  await chup("khsx-40-luoi", { x: 244, y: 40, width: 1440 - 244, height: 600 });

  // 2. Tick một lệnh trong cụm: cả cụm được chọn
  await hang("LSX26-0236").getByRole("checkbox").check();
  await page.waitForTimeout(500);
  await khoanh([
    { loc: hang("LSX26-0236").getByRole("checkbox") },
    { loc: hang("LSX26-0237").getByRole("checkbox") },
    { loc: page.getByRole("region", { name: "Lệnh đã chọn" }) },
  ]);
  await chup("khsx-41-chon-cum", { x: 244, y: 40, width: 1440 - 244, height: 800 });

  // 3. Hộp xác nhận (Huỷ, không đẩy)
  await page.getByRole("button", { name: /Đẩy \d+ lệnh xuống xưởng/ }).click();
  await page.getByRole("button", { name: /^Đẩy \d+ lệnh$/ }).waitFor();
  await khoanh([
    { loc: page.getByRole("dialog").first().locator("table").first() },
    { loc: page.getByRole("button", { name: /^Đẩy \d+ lệnh$/ }) },
  ]);
  await chup("khsx-42-xac-nhan");
  await page.getByRole("button", { name: "Huỷ" }).click();
  await page.getByRole("button", { name: "Bỏ chọn" }).click();

  // 4. Ngăn của lệnh thiếu vật tư
  await hang("LSX26-0245").getByRole("button", { name: "LSX26-0245" }).click();
  await page.getByRole("tab", { name: "Vật tư" }).waitFor();
  await page.waitForTimeout(1500);
  await khoanh([
    { loc: page.getByRole("columnheader", { name: "Đã giữ trong kho" }) },
    { loc: page.getByRole("columnheader", { name: "Đã giữ hàng đang về" }) },
  ]);
  await chup("khsx-43-ngan-thieu", await hopNgan());
  await page.keyboard.press("Escape");

  // 5. Tab Đã đẩy, ngăn có Thu hồi
  await page.getByRole("tab", { name: /Đã đẩy/ }).click();
  await page.waitForTimeout(1500);
  await hang("LSX26-0222").getByRole("button", { name: "LSX26-0222" }).click();
  await page.getByRole("button", { name: "Thu hồi" }).waitFor();
  await page.waitForTimeout(1000);
  await khoanh([
    { loc: page.getByRole("button", { name: "Thu hồi" }) },
    { loc: page.getByRole("button", { name: "Đẩy cập nhật" }) },
    { loc: page.getByRole("tab", { name: "Lịch sử" }) },
  ]);
  await chup("khsx-44-ngan-da-day", await hopNgan());
};
