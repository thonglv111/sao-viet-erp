/** Mảnh dùng chung của ngăn ghi một màn ở Hóa đơn bán và Hóa đơn mua: nút Đóng ở chân ngăn, câu lỗi,
 *  thẻ tổng tiền ở cột phải và dòng tổng ở chân ngăn (chỉ hiện trên điện thoại). */
import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { soVN } from "../../../components/LuoiDs";
import { amountInWords } from "../../../utils/format";
import { NHAN_TIEN } from "./dinhDang";
import { useDongNgan } from "./NganPhai";

/** Nút Đóng ở chân ngăn: đi qua `useDongNgan` để gõ dở thì hỏi trước như Esc và nút ✕. */
export function NutDong() {
  const dong = useDongNgan();
  return <button type="button" className="kt-btn kt-btn--tron" onClick={dong}>Đóng</button>;
}

export function Loi({ chu }: { chu: string }) {
  return <span className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{chu}</span>;
}

export function TheTong({ truoc, thue, tong, children }: {
  truoc: number; thue: number; tong: number; children?: ReactNode;
}) {
  return (
    <section className="hdb-the" aria-label="Tổng tiền">
      <dl className="hdb-tong">
        <dt>{NHAN_TIEN.truocThue}</dt><dd>{soVN(truoc)}</dd>
        <dt>{NHAN_TIEN.thue}</dt><dd>{soVN(thue)}</dd>
        <div className="hdb-tong__chot"><dt>{NHAN_TIEN.tong}</dt><dd>{soVN(tong)}</dd></div>
      </dl>
      {tong > 0 && <p className="hdb-bangchu">{amountInWords(tong)}</p>}
      {children}
    </section>
  );
}

export function ChanTong({ tong }: { tong: number }) {
  return <span className="hdb-chan-tong">{NHAN_TIEN.tong} <span>{soVN(tong)}</span></span>;
}
