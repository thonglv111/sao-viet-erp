/** Danh sách phiếu trên điện thoại: mỗi phiếu một thẻ. Ở tab Giao hôm nay thẻ có hai nút Gọi người
 *  nhận và Mở phiếu (người đi giao bấm ngay, khỏi mở phiếu tìm số). */
import { Phone } from "lucide-react";

import type { PhieuGiaoDong } from "../../../api/phieuGiaoHang";
import { ngayVN, soVN } from "../../../components/LuoiDs";
import { PhanTrangDayDu } from "../../../components/PhanTrangDayDu";
import { TrangThaiPhieuGiao } from "./TrangThaiPhieuGiao";

export function TheDienThoai({
  rows, loading, loi, onTaiLai, homNay, onMo, coTien, trang, size, tong, onTrang, onSize,
}: {
  rows: PhieuGiaoDong[];
  loading: boolean;
  loi: string | null;
  onTaiLai: () => void;
  /** Đang ở tab Giao hôm nay: hiện nút gọi và mở. */
  homNay: boolean;
  onMo: (id: number) => void;
  coTien: boolean;
  trang: number;
  size: number;
  tong: number;
  onTrang: (n: number) => void;
  onSize: (n: number) => void;
}) {
  return (
    <div className="pgh-the-ds" aria-busy={loading || undefined}>
      {loi && rows.length === 0 ? (
        <p className="pgh-the-trong">
          <span className="lds-do" role="alert">{loi}</span>{" "}
          <button type="button" className="lds-lk" onClick={onTaiLai}>Thử lại</button>
        </p>
      ) : rows.length === 0 ? (
        <p className="pgh-the-trong">{loading ? "Đang tải…" : "Chưa có phiếu nào."}</p>
      ) : (
        rows.map((p) => (
          <article key={p.id} className="pgh-the" aria-label={p.ma}>
            <button type="button" className="pgh-the__than" onClick={() => onMo(p.id)}>
              <span className="pgh-the__hang">
                <span>{p.ma}</span>
                <TrangThaiPhieuGiao p={p} />
              </span>
              <span className="pgh-the__hang">
                <span className="pgh-khach" title={p.khach_ten ?? undefined}>{p.khach_ten}</span>
                {coTien && <span className="pgh-the__tien">{soVN(p.tam_tinh)}</span>}
              </span>
              <span className="pgh-the__mo">{`Giao ngày ${ngayVN(p.ngay_giao)}`}</span>
              {homNay && p.nguoi_nhan && <span className="pgh-the__mo">{`Người nhận ${p.nguoi_nhan}`}</span>}
            </button>
            {homNay && (
              <div className="pgh-the__nut">
                {p.sdt_nguoi_nhan && (
                  <a className="lds-btn" href={`tel:${p.sdt_nguoi_nhan.replace(/\s/g, "")}`}>
                    <Phone size={14} aria-hidden="true" /> Gọi người nhận
                  </a>
                )}
                <button type="button" className="lds-btn" onClick={() => onMo(p.id)}>Mở phiếu</button>
              </div>
            )}
          </article>
        ))
      )}
      {!loi && tong > 0 && (
        <PhanTrangDayDu trang={trang} size={size} tong={tong} soDong={rows.length} onTrang={onTrang} onSize={onSize}
          loading={loading} donVi="phiếu" ariaLabel="Phân trang phiếu giao hàng" />
      )}
    </div>
  );
}
