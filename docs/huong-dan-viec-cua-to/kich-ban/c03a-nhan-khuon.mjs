// Chương 3: nhận khuôn ở việc có khuôn đang nằm trong Kho khuôn. Mở việc của lệnh LENH ở tổ TO
// (mặc định LSX26-0003, tổ 2), chụp nút Yêu cầu xuất khuôn. Không bấm nút.
import { moViec, clipNgan } from "./chung.mjs";

export default async ({ page, chup, khoanh }) => {
  const ngan = await moViec(page, `thuc-hien-sx:${process.env.TO || 2}`, process.env.LENH || "LSX26-0003", Number(process.env.THU || 0));
  const xin = ngan.getByRole("button", { name: /Yêu cầu xuất khuôn/ });
  await xin.first().scrollIntoViewIfNeeded();
  await khoanh([{ loc: xin, so: 1 }]);
  await chup("vtt-25-nhan-khuon", await clipNgan(page));
};
