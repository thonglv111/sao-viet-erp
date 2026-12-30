// Hàm dùng chung cho các kịch bản chụp cuốn Việc của tổ.

// Mở Việc của tổ (`man` = "thuc-hien-sx:<id tổ>"), bấm vào việc của lệnh `ma` (dòng thứ `thu` nếu
// lệnh có nhiều việc ở tổ đó; `loc` là các chữ dòng đó phải có, ví dụ công đoạn, trạng thái),
// trả về locator ngăn chi tiết đang mở.
export async function moViec(page, man, ma, thu = 0, ...loc) {
  await page.goto(`${process.env.BASE ?? "http://localhost:5173"}/?man=${man}`);
  let dong = page.locator("tbody tr").filter({ has: page.getByText(ma, { exact: true }) });
  for (const chu of loc) dong = dong.filter({ hasText: chu });
  await dong.nth(thu).waitFor({ timeout: 30000 });
  await page.waitForTimeout(800);
  await dong.nth(thu).getByText(ma, { exact: true }).click();
  const ngan = page.locator("aside.thsx-panel--open");
  await ngan.waitFor();
  await ngan.getByRole("tab").first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(1500);
  return ngan;
}

// Mở một tab của ngăn việc.
export async function moTab(page, ten) {
  await page.locator("aside.thsx-panel--open").getByRole("tab", { name: new RegExp(`^${ten}`) }).click();
  await page.waitForTimeout(1200);
}

// Khung cắt đúng ngăn chi tiết (bỏ thanh bên tối và bảng mờ phía sau).
export async function clipNgan(page) {
  const b = await page.locator("aside.thsx-panel--open").boundingBox();
  return { x: b.x, y: 0, width: b.width, height: Math.min(b.height + b.y, 950) };
}
