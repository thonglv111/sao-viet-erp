/** Hộp "Lấy từ đơn bán": tick nhiều đơn của MỘT khách; tìm và phân trang ở máy chủ. */
import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../../../api/client";
import { phieuGiaoHangApi, type DonLayDuoc } from "../../../api/phieuGiaoHang";
import { ConfirmDialog } from "../../../components/ConfirmDialog";
import { ngayVN, tenKhachGon } from "../../../components/LuoiDs";
import { PhanTrangDayDu } from "../../../components/PhanTrangDayDu";
import { useLaDienThoai } from "../../../utils/dienThoai";
import { useTimTre } from "../../ke-toan/shared/trangPhieu";

const MOI_TRANG = 20;

export function HopLayDon({ token, khoa, onThoi, onLay }: {
  token: string;
  /** Phiếu đã có hàng: chỉ còn lấy đơn của khách này, cùng loại đơn. */
  khoa: { khach_id: number; thuong_mai: boolean } | null;
  onThoi: () => void;
  onLay: (don: DonLayDuoc[]) => void;
}) {
  const dienThoai = useLaDienThoai();
  const { tim, setTim, timTre } = useTimTre("");
  const [trang, setTrang] = useState(1);
  const [ds, setDs] = useState<{ items: DonLayDuoc[]; total: number } | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [chon, setChon] = useState<ReadonlyMap<number, DonLayDuoc>>(new Map());

  useEffect(() => setTrang(1), [timTre]);
  const tai = useCallback(() => {
    let conHieuLuc = true;
    setLoi(null);
    phieuGiaoHangApi.donLayDuoc(token, { q: timTre.trim() || undefined, khach_id: khoa?.khach_id, trang })
      .then((r) => conHieuLuc && setDs(r))
      .catch((e) => conHieuLuc && setLoi(e instanceof ApiError ? e.message : "Không tải được danh sách đơn."));
    return () => {
      conHieuLuc = false;
    };
  }, [token, timTre, khoa?.khach_id, trang]);
  useEffect(() => tai(), [tai]);

  const dau = chon.values().next().value;
  const gioi = khoa ?? (dau ? { khach_id: dau.khach_id, thuong_mai: dau.thuong_mai } : null);
  const tick = (d: DonLayDuoc, co: boolean) =>
    setChon((cu) => {
      const moi = new Map(cu);
      if (co) moi.set(d.order_id, d);
      else moi.delete(d.order_id);
      return moi;
    });

  return (
    <ConfirmDialog open wide tieuDeNhe closeOnBackdrop={false} title="Lấy từ đơn bán"
      cancelLabel="Thôi" confirmLabel={chon.size ? `Lấy ${chon.size} đơn bán` : "Lấy đơn bán"}
      confirmDisabled={!chon.size} onCancel={onThoi} onConfirm={() => onLay([...chon.values()])}>
      <input className="pgh-o pgh-hop__tim" value={tim} onChange={(e) => setTim(e.target.value)} autoFocus
        aria-label="Tìm đơn bán" placeholder="Tìm số đơn, PO khách, tên khách…" />
      {loi ? (
        <p className="lds-do" role="alert">
          {loi} <button type="button" className="lds-lk" onClick={tai}>Thử lại</button>
        </p>
      ) : (
        <div className="pgh-hop__cuon">
          <table className="pgh-bang-lap pgh-hop">
            <thead>
              <tr>
                <th aria-label="Chọn" />
                <th>Đơn bán</th>
                <th>Khách hàng</th>
                <th>PO khách</th>
                <th>Ngày đặt</th>
                <th>Ngày giao</th>
                <th className="n">Đã giao</th>
              </tr>
            </thead>
            <tbody>
              {!ds && <tr><td colSpan={7} className="pgh-trong">Đang tải…</td></tr>}
              {ds && !ds.items.length && (
                <tr><td colSpan={7} className="pgh-trong">Không có đơn nào còn hàng phải giao.</td></tr>
              )}
              {ds?.items.map((d) => {
                const khac = !!gioi && (d.khach_id !== gioi.khach_id || d.thuong_mai !== gioi.thuong_mai);
                return (
                  <tr key={d.order_id} className={khac ? "is-mo" : undefined}
                    onClick={() => !khac && tick(d, !chon.has(d.order_id))}>
                    <td>
                      <input type="checkbox" className="lds-cb" checked={chon.has(d.order_id)} disabled={khac}
                        aria-label={`Chọn đơn ${d.order_no}`} onClick={(e) => e.stopPropagation()}
                        onChange={(e) => tick(d, e.target.checked)} />
                    </td>
                    <td className="pgh-gon">{d.order_no}</td>
                    <td><span className="pgh-khach" title={d.khach_ten ?? undefined}>{dienThoai ? d.khach_ten : tenKhachGon(d.khach_ten)}</span></td>
                    <td>{d.po_khach}</td>
                    <td>{d.ngay_dat ? ngayVN(d.ngay_dat) : null}</td>
                    <td>{d.ngay_hen ? ngayVN(d.ngay_hen) : null}</td>
                    <td className="n">{`${d.da_giao_pct}%`}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {ds && ds.total > MOI_TRANG && (
        <PhanTrangDayDu trang={trang} size={MOI_TRANG} tong={ds.total} soDong={ds.items.length}
          onTrang={setTrang} donVi="đơn" />
      )}
      <p className="pgh-phu">Một phiếu chỉ giao cho một khách</p>
    </ConfirmDialog>
  );
}
