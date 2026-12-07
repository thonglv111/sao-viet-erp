/** Mảnh dùng chung của ngăn XEM ở Hóa đơn bán và Hóa đơn mua (phương án A, 07/12/2026): các số tiền chính ở đầu,
 *  bảng kéo được cột, khối tiền trước thuế và tiền thuế dưới bảng. */
import type { ReactNode } from "react";

import { CuonLuoi, rongLuoi, type CauHinhLuoi, type CotLuoi } from "../../../components/LuoiDs";
import { amountInWords } from "../../../utils/format";
import { NHAN_TIEN, vietSo } from "./dinhDang";

/** Hóa đơn mua: số máy cộng và phần chênh, chỉ hiện dưới đúng dòng tiền bị lệch (dung sai 1đ như máy chủ). */
export function ChenhMay({ go, may }: { go: number; may: number }) {
  const chenh = go - may;
  if (Math.abs(chenh) <= 1) return null;
  return (
    <div className="hdm-doi">
      <span>Máy cộng {vietSo(may)}</span>
      <span className="hdm-chenh">{chenh > 0 ? "Cao hơn" : "Thấp hơn"} {vietSo(Math.abs(chenh))}</span>
    </div>
  );
}

export function SoChinh({ muc }: { muc: { nhan: string; so: number; no?: boolean }[] }) {
  return (
    <dl className="hdb-so">
      {muc.map((m) => (
        <div key={m.nhan}><dt>{m.nhan}</dt><dd className={m.no ? "hdb-so__no" : undefined}>{vietSo(m.so)}</dd></div>
      ))}
    </dl>
  );
}

export function BangXem({ nhan, cot, keo, rong, children }: {
  nhan: string;
  cot: (CotLuoi & { w?: number; n?: boolean })[];
  keo: CauHinhLuoi["keo"];
  /** Bề rộng tối thiểu của cột đầu (cột không đặt bề rộng). */
  rong: number;
  children: ReactNode;
}) {
  return (
    <div className="lds-bang hdb-bang">
      <CuonLuoi>
        <table className="lds-g hdb-g" aria-label={nhan} style={{ minWidth: rongLuoi(cot, rong) }}>
          <colgroup>{cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}</colgroup>
          <thead>
            <tr>{cot.map((c) => <th key={c.key} className={c.n ? "n" : undefined}>{c.label}{keo(c.key)}</th>)}</tr>
          </thead>
          <tbody>{children}</tbody>
        </table>
      </CuonLuoi>
    </div>
  );
}

export function TongThue({ truoc, thue, tong, sauTruoc, sauThue, children }: {
  truoc: number; thue: number; tong: number;
  /** Ghi thêm ngay dưới dòng tiền trước thuế, dòng tiền thuế (đối chiếu khi lệch). */
  sauTruoc?: ReactNode; sauThue?: ReactNode; children?: ReactNode;
}) {
  return (
    <div className="hdb-duoi">
      <dl className="hdb-tong">
        <dt>{NHAN_TIEN.truocThue}</dt><dd>{vietSo(truoc)}</dd>
        {sauTruoc}
        <dt>{NHAN_TIEN.thue}</dt><dd>{vietSo(thue)}</dd>
        {sauThue}
        {children}
      </dl>
      {tong > 0 && <p className="hdb-bangchu">{amountInWords(tong)}</p>}
    </div>
  );
}
