/** Bảng danh sách Hóa đơn bán — khuôn lưới đặc `lds-*` như Phiếu thu: Mã — Ngày chứng từ — Khách — Ký hiệu — Số
 *  hóa đơn — Ngày hóa đơn — Các đơn — Tiền trước thuế — Tiền thuế GTGT — Tổng thanh toán — Còn nợ — Loại —
 *  Trạng thái — Ngày tạo, cuối bảng có dòng Cộng của mọi chứng từ còn hiệu lực khớp bộ lọc (máy chủ cộng).
 *
 *  Cột Còn nợ lấy `remaining_amount` máy chủ tính theo phần (chứng từ không sinh nợ thì 0).
 *  Mẩu thông tin đứng cạnh nhau không nối bằng "·" hay dấu phẩy: ký hiệu, số và mã đơn là thẻ nhỏ. */
import type { HoaDonBan } from "../../../api/client";
import { EmptyRow } from "../../../components/EmptyState";
import {
  ChipTT, CuonLuoi, rongLuoi, soCotGhim, soVN, type CauHinhLuoi, type CotLuoi, type MauTT,
} from "../../../components/LuoiDs";
import { PhanTrangDayDu } from "../../../components/PhanTrangDayDu";
import { diChuyen } from "../shared/BangPhieu";
import { NHAN_TIEN, ngay, ngayGio } from "../shared/dinhDang";
import { NHAN_LOAI, NHAN_TRANG_THAI } from "./loc";

export interface CotHDB extends CotLuoi {
  w?: number;
  n?: boolean;
}

export const COT_HDB: CotHDB[] = [
  { key: "ma", label: "Mã", coDinh: true, w: 100 },
  { key: "ngay", label: "Ngày chứng từ", coDinh: true, w: 112 },
  { key: "khach", label: "Khách", w: 200 },
  // Tổng thanh toán và Còn nợ đứng ngay sau Khách để thấy trọn ở màn 1440 (27/12/2026).
  { key: "tong", label: NHAN_TIEN.tong, n: true, w: 140 },
  { key: "con_no", label: "Còn nợ", n: true, w: 128 },
  { key: "ky_hieu", label: "Ký hiệu", w: 104 },
  { key: "so", label: "Số hóa đơn", w: 124 },
  { key: "ngay_hd", label: "Ngày hóa đơn", w: 112 },
  { key: "don", label: "Các đơn", w: 170 },
  { key: "truoc", label: NHAN_TIEN.truocThue, n: true, w: 132 },
  { key: "thue", label: NHAN_TIEN.thue, n: true, w: 132 },
  { key: "loai", label: "Loại", w: 104 },
  { key: "trang_thai", label: "Trạng thái", w: 124 },
  { key: "ngay_tao", label: "Ngày tạo" },
];

/** Mỗi loại và mỗi trạng thái một sắc, hai bộ không trùng nhau (bộ `--tt-*`). */
export const MAU_LOAI: Record<string, MauTT> = { goc: "slate", thay_the: "tim", dieu_chinh: "ngoc" };
export const MAU_TT: Record<string, MauTT> = { issued: "la", replaced: "cam", cancelled: "xam" };

/** Tối đa ngần này mã đơn hiện thẻ, phần còn lại gộp thành "+n" (đủ mã nằm trong chữ nổi). */
const TOI_DA_DON = 2;

function O({ cot, hd }: { cot: string; hd: HoaDonBan }) {
  switch (cot) {
    case "ma":
      return <td>{hd.ma}</td>;
    case "ngay":
      return <td>{ngay(hd.ngay_chung_tu)}</td>;
    case "khach":
      return <td title={hd.customer_name}>{hd.customer_name}</td>;
    case "ky_hieu":
      return <td>{hd.invoice_symbol ? <span className="lds-tag">{hd.invoice_symbol}</span> : null}</td>;
    case "so":
      return <td>{hd.invoice_number ? <span className="lds-tag">{hd.invoice_number}</span> : <span className="lds-mu">Không số</span>}</td>;
    case "ngay_hd":
      return <td>{hd.invoice_date ? ngay(hd.invoice_date) : <span className="lds-mu">chưa có</span>}</td>;
    case "don": {
      const hien = hd.don_hang.slice(0, TOI_DA_DON);
      const du = hd.don_hang.length - hien.length;
      return (
        <td title={hd.don_hang.join("\n")}>
          {hien.map((m) => <span key={m} className="lds-tag">{m}</span>)}
          {du > 0 && <span className="lds-mu">{` +${du}`}</span>}
        </td>
      );
    }
    case "truoc":
      return <td className="n">{soVN(hd.tien_truoc_thue)}</td>;
    case "thue":
      return <td className="n">{soVN(hd.tien_thue)}</td>;
    case "tong":
      return <td className="n">{soVN(hd.amount_vnd)}</td>;
    case "con_no":
      return <td className="n">{hd.remaining_amount > 0 ? soVN(hd.remaining_amount) : <span className="lds-mu">0</span>}</td>;
    case "loai":
      return <td><ChipTT mau={MAU_LOAI[hd.loai] ?? "slate"}>{NHAN_LOAI[hd.loai] ?? hd.loai}</ChipTT></td>;
    case "trang_thai":
      return <td><ChipTT mau={MAU_TT[hd.status] ?? "xam"}>{NHAN_TRANG_THAI[hd.status] ?? hd.status}</ChipTT></td>;
    case "ngay_tao":
      return <td className="lds-mu" title={ngayGio(hd.created_at)}>{ngay(hd.created_at)}</td>;
    default:
      return <td />;
  }
}

export function BangHoaDonBan({
  cot, luoi, rows, loading, loi, onTaiLai, dangXem, onMo, coLoc, onBoLoc, onGhi,
  trang, size, tong, onTrang, onSize, tongTien, soHieuLuc,
}: {
  cot: CotHDB[];
  luoi?: CauHinhLuoi;
  rows: HoaDonBan[];
  loading: boolean;
  loi: string | null;
  onTaiLai: () => void;
  dangXem: number | null;
  onMo: (id: number) => void;
  coLoc: boolean;
  onBoLoc: () => void;
  /** Không có = không có quyền ghi ⇒ bảng rỗng không mời ghi. */
  onGhi?: () => void;
  trang: number;
  size: number;
  tong: number;
  onTrang: (n: number) => void;
  onSize: (n: number) => void;
  /** Tổng thanh toán của MỌI chứng từ còn hiệu lực khớp bộ lọc (máy chủ cộng, không theo trang). */
  tongTien?: number | null;
  /** Số chứng từ còn hiệu lực khớp `tongTien`; 0 hoặc null ⇒ không vẽ dòng Cộng. */
  soHieuLuc?: number | null;
}) {
  // Số cộng đứng ngay dưới cột Tổng thanh toán; cột bị ẩn thì số đứng ngay sau nhãn.
  const viTriTien = cot.findIndex((c) => c.key === "tong");
  return (
    <div className="lds-sheet" aria-busy={loading || undefined}>
      <CuonLuoi ghim={soCotGhim(cot, luoi?.ghim)}>
        <table className="lds-g" style={{ minWidth: rongLuoi(cot) }}>
          <colgroup>
            {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
          </colgroup>
          <thead>
            <tr>{cot.map((c) => <th key={c.key} className={c.n ? "n" : undefined}>{c.label}{luoi?.keo(c.key)}</th>)}</tr>
          </thead>
          <tbody>
            {loading && rows.length === 0 ? (
              <EmptyRow colSpan={cot.length} trangThai="dang-tai" />
            ) : loi && rows.length === 0 ? (
              <tr>
                <td colSpan={cot.length} className="lds-trong">
                  <span className="lds-do" role="alert">{`Không tải được danh sách hóa đơn bán. ${loi}`}</span>{" "}
                  <button type="button" className="lds-lk" onClick={onTaiLai}>Thử lại</button>
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={cot.length} className="lds-trong">
                  {coLoc ? (
                    <>
                      Không có chứng từ nào khớp điều kiện đang lọc.{" "}
                      <button type="button" className="lds-lk" onClick={onBoLoc}>Xoá bộ lọc</button>
                    </>
                  ) : (
                    <>
                      Chưa có chứng từ bán nào trong kỳ này. Ghi chứng từ từ các lượt khách đã nhận mà chưa ghi.
                      {onGhi && (
                        <>
                          {" "}
                          <button type="button" className="lds-lk" onClick={onGhi}>Ghi chứng từ bán</button>
                        </>
                      )}
                    </>
                  )}
                </td>
              </tr>
            ) : (
              rows.map((hd) => (
                <tr key={hd.id}
                  className={`lds-dong${hd.id === dangXem ? " is-chon" : ""}${hd.status !== "issued" ? " kt-da-huy" : ""}`}
                  tabIndex={0} onClick={() => onMo(hd.id)} onKeyDown={(e) => diChuyen(e, () => onMo(hd.id))}>
                  {cot.map((c) => <O key={c.key} cot={c.key} hd={hd} />)}
                </tr>
              ))
            )}
            {/* Dòng Cộng: Σ tổng thanh toán của MỌI chứng từ còn hiệu lực khớp bộ lọc (máy chủ cộng). */}
            {rows.length > 0 && tongTien != null && soHieuLuc != null && soHieuLuc > 0 && (
              <tr className="lds-cong lds-nhom">
                <td className="lead kt-xuong" colSpan={viTriTien > 0 ? viTriTien : cot.length}>
                  <span className="lds-dinh-trai">
                    {`Cộng ${soVN(soHieuLuc)} chứng từ còn hiệu lực`}
                    {viTriTien < 0 ? <span>{soVN(tongTien)}</span> : null}
                    <span className="lds-mu3">không tính chứng từ đã hủy hoặc bị thay thế</span>
                  </span>
                </td>
                {viTriTien > 0 ? <td className="n">{soVN(tongTien)}</td> : null}
                {viTriTien > 0 && cot.length - viTriTien - 1 > 0 ? <td colSpan={cot.length - viTriTien - 1} /> : null}
              </tr>
            )}
          </tbody>
        </table>
      </CuonLuoi>
      {!loi && tong > 0 && (
        <PhanTrangDayDu
          trang={trang}
          size={size}
          tong={tong}
          soDong={rows.length}
          onTrang={onTrang}
          onSize={onSize}
          loading={loading}
          donVi="chứng từ"
          ariaLabel="Phân trang hóa đơn bán"
        />
      )}
    </div>
  );
}
