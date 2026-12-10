/** Bảng danh sách Hóa đơn mua — khuôn lưới đặc `lds-*` như Hóa đơn bán: Ngày hóa đơn — Nhà cung cấp — Ký
 *  hiệu — Số hóa đơn — Phiếu mua liên quan — Loại dòng — Tiền trước thuế — Tiền thuế GTGT — Tổng thanh toán
 *  — Lệch — Trạng thái — Ngày tạo, cuối bảng có dòng Cộng của mọi hóa đơn còn hiệu lực khớp bộ lọc. */
import type { HoaDonMua } from "../../../api/client";
import { EmptyRow } from "../../../components/EmptyState";
import {
  ChipTT, CuonLuoi, rongLuoi, soCotGhim, soVN, type CauHinhLuoi, type CotLuoi, type MauTT,
} from "../../../components/LuoiDs";
import { PhanTrangDayDu } from "../../../components/PhanTrangDayDu";
import { diChuyen } from "../shared/BangPhieu";
import { NHAN_TIEN, ngay, ngayGio } from "../shared/dinhDang";
import { NHAN_TRANG_THAI } from "./loc";

export interface CotHDM extends CotLuoi {
  w?: number;
  n?: boolean;
}

export const COT_HDM: CotHDM[] = [
  { key: "ma", label: "Mã", coDinh: true, w: 104 },
  { key: "ngay", label: "Ngày hóa đơn", coDinh: true, w: 112 },
  { key: "ncc", label: "Nhà cung cấp", w: 210 },
  { key: "ky_hieu", label: "Ký hiệu", w: 104 },
  { key: "so", label: "Số hóa đơn", w: 124 },
  { key: "phieu", label: "Phiếu mua liên quan", w: 300 },
  { key: "loai_dong", label: "Loại dòng", w: 150 },
  { key: "truoc", label: NHAN_TIEN.truocThue, n: true, w: 132 },
  { key: "thue", label: NHAN_TIEN.thue, n: true, w: 132 },
  { key: "tong", label: NHAN_TIEN.tong, n: true, w: 140 },
  { key: "lech", label: "Lệch", n: true, w: 112 },
  { key: "trang_thai", label: "Trạng thái", w: 124 },
  { key: "ngay_tao", label: "Ngày tạo" },
];

/** Hai trạng thái hai sắc khác nhau (bộ `--tt-*`). */
export const MAU_TT: Record<string, MauTT> = { issued: "la", cancelled: "xam" };

/** Tối đa ngần này mã phiếu hiện thẻ, phần còn lại gộp thành "+n" (đủ mã nằm trong chữ nổi). */
const TOI_DA_PHIEU = 2;

function O({ cot, hd }: { cot: string; hd: HoaDonMua }) {
  switch (cot) {
    case "ma":
      return <td>{hd.ma}</td>;
    case "ngay":
      return <td>{ngay(hd.invoice_date)}</td>;
    case "ncc":
      return <td title={hd.supplier_name ?? undefined}>{hd.supplier_name}</td>;
    case "ky_hieu":
      return <td>{hd.invoice_symbol ? <span className="lds-tag">{hd.invoice_symbol}</span> : null}</td>;
    case "so":
      return <td><span className="lds-tag">{hd.invoice_number}</span></td>;
    case "phieu": {
      const hien = hd.phieu_mua.slice(0, TOI_DA_PHIEU);
      const du = hd.phieu_mua.length - hien.length;
      return (
        <td title={hd.phieu_mua.map((p) => p.code).join("\n") || undefined}>
          {hien.map((p) => <span key={p.id} className="lds-tag">{p.code}</span>)}
          {du > 0 && <span className="lds-mu">{` +${du}`}</span>}
        </td>
      );
    }
    case "loai_dong":
      return (
        <td title={`${hd.so_dong_hang} dòng hàng và ${hd.so_dong_dich_vu} dòng dịch vụ`}>
          {hd.so_dong_hang > 0 && <span className="lds-tag">Hàng</span>}
          {hd.so_dong_dich_vu > 0 && <span className="lds-tag">Dịch vụ</span>}
        </td>
      );
    case "truoc":
      return <td className="n">{soVN(hd.tien_truoc_thue_go)}</td>;
    case "thue":
      return <td className="n">{soVN(hd.tien_thue_go)}</td>;
    case "tong":
      return <td className="n">{soVN(hd.tong_go)}</td>;
    case "lech":
      return hd.lech
        ? <td className="n lds-do" title="Số gõ theo hóa đơn khác số máy cộng từ dòng">{soVN(hd.doi_chieu.lech_tong)}</td>
        : <td className="n lds-mu">khớp</td>;
    case "trang_thai":
      return <td><ChipTT mau={MAU_TT[hd.status] ?? "xam"}>{NHAN_TRANG_THAI[hd.status] ?? hd.status}</ChipTT></td>;
    case "ngay_tao":
      return <td className="lds-mu" title={ngayGio(hd.created_at)}>{ngay(hd.created_at)}</td>;
    default:
      return <td />;
  }
}

export function BangHoaDonMua({
  cot, luoi, rows, loading, loi, onTaiLai, dangXem, onMo, coLoc, onBoLoc, onGhi,
  trang, size, tong, onTrang, onSize, tongTien, soHieuLuc,
}: {
  cot: CotHDM[];
  luoi?: CauHinhLuoi;
  rows: HoaDonMua[];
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
  /** Tổng thanh toán theo hóa đơn của MỌI hóa đơn còn hiệu lực khớp bộ lọc (máy chủ cộng, không theo trang). */
  tongTien?: number | null;
  /** Số hóa đơn còn hiệu lực khớp `tongTien`; 0 hoặc null ⇒ không vẽ dòng Cộng. */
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
                  <span className="lds-do" role="alert">{`Không tải được danh sách hóa đơn mua. ${loi}`}</span>{" "}
                  <button type="button" className="lds-lk" onClick={onTaiLai}>Thử lại</button>
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={cot.length} className="lds-trong">
                  {coLoc ? (
                    <>
                      Không có hóa đơn nào khớp điều kiện đang lọc.{" "}
                      <button type="button" className="lds-lk" onClick={onBoLoc}>Xoá bộ lọc</button>
                    </>
                  ) : (
                    <>
                      Chưa có hóa đơn mua nào trong kỳ này. Ghi hóa đơn từ các đợt đã nhận.
                      {onGhi && (
                        <>
                          {" "}
                          <button type="button" className="lds-lk" onClick={onGhi}>Ghi hóa đơn mua</button>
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
            {/* Dòng Cộng: Σ tổng thanh toán theo hóa đơn của MỌI hóa đơn còn hiệu lực khớp bộ lọc (máy chủ cộng). */}
            {rows.length > 0 && tongTien != null && soHieuLuc != null && soHieuLuc > 0 && (
              <tr className="lds-cong lds-nhom">
                <td className="lead" colSpan={viTriTien > 0 ? viTriTien : cot.length}>
                  <span className="lds-dinh-trai">
                    {`Cộng ${soVN(soHieuLuc)} hóa đơn còn hiệu lực`}
                    {viTriTien < 0 ? <span>{soVN(tongTien)}</span> : null}
                    <span className="lds-mu3">không tính hóa đơn đã hủy</span>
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
          donVi="hóa đơn"
          ariaLabel="Phân trang hóa đơn mua"
        />
      )}
    </div>
  );
}
