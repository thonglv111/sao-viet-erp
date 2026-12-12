// Chương 3: trả khuôn ở việc Khuôn hộp của LSX26-0007 (Bế TD - Kiệt, tổ 21, việc thứ 2).
// Nút Trả khuôn chỉ hiện khi việc đã xong: bấm Kết thúc, chụp nút, bấm nó (GHI dữ liệu).
// Chụp ở bản chạy thử: LENH, TO, THU đổi lệnh, tổ, thứ tự việc. TRA=0 thì chỉ chụp, không bấm Trả khuôn.
import { moViec, clipNgan } from "./chung.mjs";

export default async ({ page, chup, khoanh }) => {
  const ngan = await moViec(page, `thuc-hien-sx:${process.env.TO || 21}`, process.env.LENH || "LSX26-0007", Number(process.env.THU || 1));
  const ket = ngan.getByRole("button", { name: /Kết thúc/ });
  if (await ket.count()) { await ket.click(); await page.waitForTimeout(2500); }
  const tra = ngan.getByRole("button", { name: /Trả khuôn/ });
  await tra.first().scrollIntoViewIfNeeded();
  await khoanh([{ loc: tra, so: 1 }]);
  await chup("vtt-26-tra-khuon", await clipNgan(page));
  if (process.env.TRA === "0") return;
  await tra.first().click();
  await page.waitForTimeout(2000);
  console.log((await ngan.locator(".thsx-b-phai").innerText()).replace(/\s+/g, " ").slice(-400));
};
