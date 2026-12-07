/** Hộp "Đã giao chưa ghi" (04/12/2026): lượt khách đã nhận mà chưa ghi chứng từ bán, mỗi khách một dòng.
 *  Nút Ghi mở ngăn ghi vào thẳng Bước 1 với khách và mọi lượt của khách đã tích sẵn. Ghi đủ thì lượt tự
 *  rụng khỏi đây. */
import type { HoaDonBanHangCho } from "../../../api/client";
import { ChonCot, CuonLuoi, rongLuoi, soVN, useCauHinhLuoi, type CotLuoi } from "../../../components/LuoiDs";
import { ngay } from "../shared/dinhDang";
import { NganPhai } from "../shared/NganPhai";

interface Cot extends CotLuoi { w?: number; n?: boolean }
// Cột Khách không đặt bề rộng: ăn hết phần còn lại của ngăn.
const COT: Cot[] = [
  { key: "khach", label: "Khách", coDinh: true },
  { key: "so_don", label: "Số đơn", w: 84, n: true },
  { key: "so_luot", label: "Số lượt giao", w: 108, n: true },
  { key: "ngay", label: "Nhận sớm nhất", w: 124 },
  { key: "gia_tri", label: "Giá trị chưa ghi", w: 136, n: true },
  { key: "nut", label: "", coDinh: true, w: 72 },
];

export function HangCho({ ds, loi, coGhi, onGhi, onDong }: {
  ds: HoaDonBanHangCho[] | null;
  loi: string | null;
  /** Có ô Thêm của module ⇒ có nút Ghi. */
  coGhi: boolean;
  onGhi: (k: HoaDonBanHangCho) => void;
  onDong: () => void;
}) {
  const luoi = useCauHinhLuoi("ke-toan-hdb-hang-cho");
  const cot = luoi.rongHien(luoi.xep(COT).filter((c) => !luoi.an.has(c.key)));
  const o = (key: string, k: HoaDonBanHangCho) => {
    switch (key) {
      case "khach": return <td key={key}>{k.customer_name}</td>;
      case "so_don": return <td key={key} className="n">{soVN(k.so_don)}</td>;
      case "so_luot": return <td key={key} className="n">{soVN(k.so_luot)}</td>;
      case "ngay": return <td key={key}>{k.ngay_giao_som_nhat ? ngay(k.ngay_giao_som_nhat) : null}</td>;
      case "gia_tri": return <td key={key} className="n">{soVN(k.gia_tri_con)}</td>;
      default:
        return (
          <td key={key} className="lds-nut">
            {coGhi && (
              <button type="button" className="kt-btn kt-btn--nho" aria-label={`Ghi chứng từ cho ${k.customer_name}`}
                onClick={() => onGhi(k)}>
                Ghi
              </button>
            )}
          </td>
        );
    }
  };

  return (
    <NganPhai duongDan="Hóa đơn bán" tieuDe="Đã giao chưa ghi" onDong={onDong}>
      <div className="hdb-dan hdb-dan--cot">
        <p>
          Lượt khách đã nhận mà chưa ghi chứng từ bán. Ghi đủ thì lượt tự rụng khỏi đây.
        </p>
        {ds !== null && ds.length > 0 && <ChonCot cot={COT.filter((c) => c.key !== "nut")} {...luoi.chonCot} />}
      </div>
      {loi ? (
        <p className="kt-o__loi" role="alert">{loi}</p>
      ) : ds === null ? (
        <p className="lds-mu">Đang tải…</p>
      ) : ds.length === 0 ? (
        <p className="lds-mu">Không còn lượt nào chờ ghi.</p>
      ) : (
        <div className="lds-bang hdb-bang">
          <CuonLuoi ghim={luoi.soGhim(cot)}>
            <table className="lds-g" aria-label="Khách có lượt đã giao chưa ghi" style={{ minWidth: rongLuoi(cot, 300) }}>
              <colgroup>
                {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
              </colgroup>
              <thead>
                <tr>
                  {cot.map((c) => <th key={c.key} className={c.n ? "n" : undefined}>{c.label}{luoi.keo(c.key)}</th>)}
                </tr>
              </thead>
              <tbody>
                {ds.map((k) => (
                  <tr key={k.customer_id} className="lds-dong">{cot.map((c) => o(c.key, k))}</tr>
                ))}
              </tbody>
            </table>
          </CuonLuoi>
        </div>
      )}
    </NganPhai>
  );
}
