/** Hộp "Đã nhận chưa có hóa đơn" (04/12/2026): đợt giao đã nhận mà chưa ghi hóa đơn mua, mỗi nhà cung cấp
 *  một dòng. Nút Ghi mở ngăn ghi vào thẳng Bước 1 với nhà cung cấp và mọi dòng đợt đã tích sẵn. Ghi đủ thì
 *  nhà cung cấp tự rụng khỏi đây. */
import type { HoaDonMuaHangCho } from "../../../api/client";
import { ChonCot, CuonLuoi, rongLuoi, soVN, useCauHinhLuoi, type CotLuoi } from "../../../components/LuoiDs";
import { ngay } from "../shared/dinhDang";
import { NganPhai } from "../shared/NganPhai";

interface Cot extends CotLuoi { w?: number; n?: boolean }
// Cột Nhà cung cấp không đặt bề rộng: ăn hết phần còn lại của ngăn.
const COT: Cot[] = [
  { key: "ncc", label: "Nhà cung cấp", coDinh: true },
  { key: "so_dot", label: "Số đợt", w: 84, n: true },
  { key: "gia_tri", label: "Giá trị chưa ghi", w: 136, n: true },
  { key: "ngay", label: "Nhận sớm nhất", w: 124 },
  { key: "nut", label: "", coDinh: true, w: 72 },
];

export function HangCho({ ds, loi, coGhi, onGhi, onDong }: {
  ds: HoaDonMuaHangCho[] | null;
  loi: string | null;
  /** Có ô Thêm của module ⇒ có nút Ghi. */
  coGhi: boolean;
  onGhi: (k: HoaDonMuaHangCho) => void;
  onDong: () => void;
}) {
  const luoi = useCauHinhLuoi("ke-toan-hdm-hang-cho");
  const cot = luoi.rongHien(luoi.xep(COT).filter((c) => !luoi.an.has(c.key)));
  const o = (key: string, k: HoaDonMuaHangCho) => {
    switch (key) {
      case "ncc": return <td key={key}>{k.supplier_name}</td>;
      case "so_dot": return <td key={key} className="n">{soVN(k.so_dot)}</td>;
      case "gia_tri": return <td key={key} className="n">{soVN(k.gia_tri_chua_ghi)}</td>;
      case "ngay": return <td key={key}>{ngay(k.ngay_nhan_som_nhat)}</td>;
      default:
        return (
          <td key={key} className="lds-nut">
            {coGhi && (
              <button type="button" className="kt-btn kt-btn--nho" aria-label={`Ghi hóa đơn cho ${k.supplier_name}`}
                onClick={() => onGhi(k)}>
                Ghi
              </button>
            )}
          </td>
        );
    }
  };

  return (
    <NganPhai duongDan="Hóa đơn mua" tieuDe="Đã nhận chưa có hóa đơn" onDong={onDong}>
      <div className="hdb-dan hdb-dan--cot">
        <p>
          Đợt giao đã nhận mà chưa ghi hóa đơn mua. Ghi đủ thì nhà cung cấp tự rụng khỏi đây.
        </p>
        {ds !== null && ds.length > 0 && <ChonCot cot={COT.filter((c) => c.key !== "nut")} {...luoi.chonCot} />}
      </div>
      {loi ? (
        <p className="kt-o__loi" role="alert">{loi}</p>
      ) : ds === null ? (
        <p className="lds-mu">Đang tải…</p>
      ) : ds.length === 0 ? (
        <p className="lds-mu">Không còn đợt nào chờ ghi hóa đơn.</p>
      ) : (
        <div className="lds-bang hdb-bang">
          <CuonLuoi ghim={luoi.soGhim(cot)}>
            <table className="lds-g" aria-label="Nhà cung cấp có đợt đã nhận chưa ghi hóa đơn" style={{ minWidth: rongLuoi(cot, 300) }}>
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
                  <tr key={k.supplier_id} className="lds-dong">{cot.map((c) => o(c.key, k))}</tr>
                ))}
              </tbody>
            </table>
          </CuonLuoi>
        </div>
      )}
    </NganPhai>
  );
}
