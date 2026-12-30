/** Bảng danh sách phiếu giao hàng — lưới đặc `lds-*`. Phiếu nhiều đơn hiện số đơn đầu và "+2 đơn",
 *  rê chuột hay bấm thấy đủ, mỗi số đơn bấm được. Không có Xem tiền thì không có cột tiền. */
import { useState, type ReactNode } from "react";

import { NHAN_CACH_GIAO } from "../../../api/giaoHangHp";
import type { DonCuaPhieuGiao, PhieuGiaoDong } from "../../../api/phieuGiaoHang";
import { EmptyRow } from "../../../components/EmptyState";
import {
  CuonLuoi, ngayVN, rongLuoi, soCotGhim, soVN, tenKhachGon, TieuDeSapXep, type CauHinhLuoi, type CotLuoi,
} from "../../../components/LuoiDs";
import { PhanTrangDayDu } from "../../../components/PhanTrangDayDu";
import { PopoverO } from "../../../components/PopoverO";
import { diChuyen } from "../../ke-toan/shared/BangPhieu";
import { TrangThaiPhieuGiao } from "./TrangThaiPhieuGiao";

/** Mở màn đơn: đơn sản xuất và đơn thương mại là hai màn, hai ô quyền. */
export interface MoDon {
  duoc: (o: DonCuaPhieuGiao) => boolean;
  mo: (o: DonCuaPhieuGiao) => void;
}

export interface CotPGH extends CotLuoi {
  w?: number;
  n?: boolean;
  /** Cột tiền: ẩn với người không có Xem tiền. */
  tien?: boolean;
  /** Chỉ bản cài Hà Phương. */
  hp?: boolean;
  /** Khoá sắp ở máy chủ. */
  sx?: string;
}

export const COT_PGH: CotPGH[] = [
  { key: "ma", label: "Số", coDinh: true, w: 88, sx: "ma" },
  { key: "khach", label: "Khách hàng" },
  { key: "tam_tinh", label: "Tạm tính chưa thuế", n: true, tien: true, w: 148, sx: "tam_tinh" },
  { key: "trang_thai", label: "Trạng thái", w: 164, sx: "trang_thai" },
  { key: "ngay_giao", label: "Ngày giao", w: 104, sx: "ngay_giao" },
  { key: "kho", label: "Kho xuất", w: 132 },
  { key: "don", label: "Đơn bán", w: 160 },
  { key: "cach_giao", label: "Cách giao", w: 132, hp: true },
  { key: "nguoi_giao", label: "Người giao", w: 120, hp: true },
  { key: "nguoi_lap", label: "Người lập", w: 110 },
];

/** Số đơn đầu bấm được; còn đơn nữa thì nút "+n đơn" mở đủ danh sách. */
export function DonCuaPhieu({ orders, onMoDon }: {
  orders: DonCuaPhieuGiao[];
  /** Vắng = chỗ dùng không điều hướng được; trả false cho đơn vai này không mở được. */
  onMoDon?: MoDon;
}) {
  const [neo, setNeo] = useState<HTMLElement | null>(null);
  const soDon = (o: DonCuaPhieuGiao) =>
    onMoDon?.duoc(o) ? (
      <button type="button" className="lds-lk" onClick={(e) => { e.stopPropagation(); onMoDon.mo(o); }}>{o.no}</button>
    ) : (
      <span>{o.no}</span>
    );
  if (!orders.length) return null;
  const con = orders.length - 1;
  return (
    <span className="pgh-don" title={orders.length > 1 ? orders.map((o) => o.no).join("\n") : undefined}>
      {soDon(orders[0])}
      {con > 0 && (
        <button type="button" className="pgh-don__them" aria-expanded={neo != null}
          onClick={(e) => { e.stopPropagation(); setNeo(neo ? null : e.currentTarget); }}>
          {`+${con} đơn`}
        </button>
      )}
      {neo && (
        // Bấm trong hộp không được lọt xuống dòng bảng (hộp treo ở body nhưng sự kiện React vẫn nổi lên).
        <span onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
          <PopoverO anchor={neo} onDong={() => setNeo(null)} width={220} label="Các đơn của phiếu">
            <span className="pgh-don__ds">{orders.map((o) => <span key={o.id}>{soDon(o)}</span>)}</span>
          </PopoverO>
        </span>
      )}
    </span>
  );
}

function O({ cot, p, onMoDon }: { cot: string; p: PhieuGiaoDong; onMoDon?: MoDon }): ReactNode {
  switch (cot) {
    case "ma":
      return <td>{p.ma}</td>;
    case "khach":
      return <td className="pgh-o-khach"><span className="pgh-khach" title={p.khach_ten ?? undefined}>{tenKhachGon(p.khach_ten)}</span></td>;
    case "tam_tinh":
      return <td className="n">{soVN(p.tam_tinh)}</td>;
    case "trang_thai":
      return <td className="pgh-o-tt"><TrangThaiPhieuGiao p={p} /></td>;
    case "ngay_giao":
      return <td>{ngayVN(p.ngay_giao)}</td>;
    case "kho":
      return <td title={p.kho_ten ?? undefined}>{p.kho_ten}</td>;
    case "don":
      return <td><DonCuaPhieu orders={p.orders} onMoDon={onMoDon} /></td>;
    case "cach_giao":
      return <td>{p.cach_giao ? NHAN_CACH_GIAO[p.cach_giao] : ""}</td>;
    case "nguoi_giao":
      return <td className="pgh-ten">{p.nguoi_giao_ten}</td>;
    case "nguoi_lap":
      return <td className="pgh-ten">{p.nguoi_lap_ten}</td>;
    default:
      return <td />;
  }
}

/** Cột ô tick: chọn phiếu để Xuất Excel đúng các phiếu đó. */
const COT_CHON: CotPGH = { key: "chon", label: "", coDinh: true, w: 36 };

export function BangPhieu({
  cot, luoi, rows, loading, loi, onTaiLai, dangXem, onMo, onMoDon, coLoc, onBoLoc,
  trang, size, tong, onTrang, onSize, sapXep, onSapXep, chon, onChon,
}: {
  cot: CotPGH[];
  luoi?: CauHinhLuoi;
  rows: PhieuGiaoDong[];
  loading: boolean;
  loi: string | null;
  onTaiLai: () => void;
  dangXem: number | null;
  onMo: (id: number) => void;
  onMoDon?: MoDon;
  coLoc: boolean;
  onBoLoc: () => void;
  trang: number;
  size: number;
  tong: number;
  onTrang: (n: number) => void;
  onSize: (n: number) => void;
  /** "cot" (tăng) hoặc "-cot" (giảm); vắng = thứ tự mặc định. */
  sapXep?: string;
  onSapXep: (sx: string | undefined) => void;
  chon: ReadonlySet<number>;
  onChon: (ids: number[], tick: boolean) => void;
}) {
  const cotBang = [COT_CHON, ...cot];
  const idTrang = rows.map((r) => r.id);
  const hetTrang = idTrang.length > 0 && idTrang.every((i) => chon.has(i));
  // Vòng ba nấc: giảm, tăng, rồi về thứ tự mặc định.
  const bamSap = (c: string, moi: string) => onSapXep(sapXep === c && moi === `-${c}` ? undefined : moi);
  return (
    <div className="lds-sheet" aria-busy={loading || undefined}>
      <CuonLuoi ghim={soCotGhim(cotBang, luoi?.ghim)}>
        <table className="lds-g pgh-bang" style={{ minWidth: rongLuoi(cotBang, 200) }}>
          <colgroup>
            {cotBang.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
          </colgroup>
          <thead>
            <tr>
              <th className="c">
                <input type="checkbox" className="lds-cb" checked={hetTrang} disabled={!idTrang.length}
                  aria-label="Chọn tất cả phiếu trên trang" onChange={(e) => onChon(idTrang, e.target.checked)} />
              </th>
              {cot.map((c) => (
                <th key={c.key} className={c.n ? "n" : undefined}
                  aria-sort={c.sx ? (sapXep === c.sx ? "ascending" : sapXep === `-${c.sx}` ? "descending" : "none") : undefined}>
                  {c.sx
                    ? <TieuDeSapXep label={c.label} cot={c.sx} sort={sapXep ?? ""} onSort={(m) => bamSap(c.sx!, m)} />
                    : c.label}
                  {luoi?.keo(c.key)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading && rows.length === 0 ? (
              <EmptyRow colSpan={cotBang.length} trangThai="dang-tai" />
            ) : loi && rows.length === 0 ? (
              <tr>
                <td colSpan={cotBang.length} className="lds-trong">
                  <span className="lds-do" role="alert">{loi}</span>{" "}
                  <button type="button" className="lds-lk" onClick={onTaiLai}>Thử lại</button>
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={cotBang.length} className="lds-trong">
                  {coLoc ? (
                    <>
                      Không có phiếu nào khớp điều kiện đang lọc.{" "}
                      <button type="button" className="lds-lk" onClick={onBoLoc}>Xoá bộ lọc</button>
                    </>
                  ) : "Chưa có phiếu giao hàng nào."}
                </td>
              </tr>
            ) : (
              rows.map((p) => (
                <tr key={p.id}
                  className={`lds-dong${p.id === dangXem ? " is-chon" : ""}${p.trang_thai_hien === "da_huy" ? " kt-da-huy" : ""}`}
                  tabIndex={0} onClick={() => onMo(p.id)}
                  onKeyDown={(e) => { if (e.target === e.currentTarget) diChuyen(e, () => onMo(p.id)); }}>
                  <td className="c" onClick={(e) => e.stopPropagation()}>
                    <input type="checkbox" className="lds-cb" checked={chon.has(p.id)} aria-label={`Chọn phiếu ${p.ma}`}
                      onChange={(e) => onChon([p.id], e.target.checked)} />
                  </td>
                  {cot.map((c) => <O key={c.key} cot={c.key} p={p} onMoDon={onMoDon} />)}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </CuonLuoi>
      {!loi && tong > 0 && (
        <PhanTrangDayDu trang={trang} size={size} tong={tong} soDong={rows.length} onTrang={onTrang} onSize={onSize}
          loading={loading} donVi="phiếu" ariaLabel="Phân trang phiếu giao hàng" />
      )}
    </div>
  );
}
