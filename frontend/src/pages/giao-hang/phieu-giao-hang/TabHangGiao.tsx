/** Tab Hàng giao của ngăn phiếu: dải Đơn bán, Giao hàng, Hóa đơn, Thu tiền → bảng hàng (nhóm theo đơn
 *  khi phiếu gộp nhiều đơn) → tiền hàng. Điện thoại: mỗi món một thẻ, có ô tick đã lên xe.
 *  Người không có Xem tiền chỉ thấy hai ô Đơn bán, Giao hàng và không cột tiền. */
import { Fragment, type ReactNode } from "react";

import type { PhieuGiaoChiTiet, PhieuGiaoHangDongCT } from "../../../api/phieuGiaoHang";
import { ChipTT, ngayVN, soVN } from "../../../components/LuoiDs";
import type { MoDon } from "./BangPhieu";

const CHUA_GUI = ["nhap", "cho_duyet", "bi_tra_lai", "da_huy"];

function chuGiaoHang(p: PhieuGiaoChiTiet): string {
  switch (p.trang_thai_hien) {
    case "cho_kho": return "Chờ kho xuất";
    case "xuat_mot_phan": return "Kho xuất một phần";
    case "da_tra_hang": return "Đã trả hàng";
    case "da_huy": return "Đã hủy";
    case "nhap": case "cho_duyet": case "bi_tra_lai": return "Chưa gửi kho";
    default: return p.giao_thieu ? "Giao thiếu" : `Đủ ${p.tong_quan.so_mat_hang} mặt hàng`;
  }
}

/** `phan` / `tong` = hai số đã có của ô; thanh tiến độ chỉ vẽ lại chúng. */
function O({ nhan, chip, chinh, phu, phan, tong }: {
  nhan: string; chip?: ReactNode; chinh: ReactNode; phu?: ReactNode; phan?: number; tong?: number;
}) {
  const pt = tong != null && tong > 0 ? Math.min(100, Math.max(0, ((phan ?? 0) / tong) * 100)) : 0;
  return (
    <div className="pgh-dai__o" role="group" aria-label={nhan}>
      <span className="pgh-dai__nhan">{nhan}{chip}</span>
      <span className="pgh-dai__chinh">{chinh}</span>
      {phu != null && <span className="pgh-dai__phu">{phu}</span>}
      {tong != null && (
        <span className="pgh-thanh__ray pgh-dai__ray" role="progressbar" aria-label={`Tiến độ ${nhan.toLowerCase()}`}
          aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pt)}>
          <span style={{ width: `${pt}%` }} />
        </span>
      )}
    </div>
  );
}

function SoDon({ o, moDon }: { o: PhieuGiaoChiTiet["orders"][number]; moDon: MoDon }) {
  return moDon.duoc(o)
    ? <button type="button" className="lds-lk" onClick={() => moDon.mo(o)}>{o.no}</button>
    : <span>{o.no}</span>;
}

function DaiTongQuan({ p, coTien, moDon }: { p: PhieuGiaoChiTiet; coTien: boolean; moDon: MoDon }) {
  const hd = p.tong_quan.hoa_don;
  const thu = p.tong_quan.thu;
  return (
    <div className={`pgh-dai${coTien ? "" : " pgh-dai--hai"}`}>
      <O nhan="Đơn bán"
        chinh={p.orders.length > 1 ? `${p.orders.length} đơn` : <SoDon o={p.orders[0]} moDon={moDon} />}
        phu={p.orders.length > 1
          ? <span className="pgh-dai__ds">{p.orders.map((o) => <SoDon key={o.id} o={o} moDon={moDon} />)}</span>
          : undefined} />
      <O nhan="Giao hàng" chinh={chuGiaoHang(p)} phu={ngayVN(p.ngay_giao)}
        phan={p.dong.reduce((t, d) => t + (d.so_giao ?? 0), 0)} tong={p.dong.reduce((t, d) => t + d.so_luong, 0)} />
      {coTien && (
        <O nhan="Hóa đơn"
          chip={!CHUA_GUI.includes(p.trang_thai_hien) && hd.chung_tu.length === 0 && (hd.tien_con_lai ?? 0) > 0
            ? <ChipTT mau="do" vuong>Chưa lập</ChipTT> : undefined}
          chinh={soVN(hd.tien_da_ghi ?? 0)}
          phan={hd.tien_da_ghi ?? 0} tong={(hd.tien_da_ghi ?? 0) + (hd.tien_con_lai ?? 0)}
          phu={<span className="pgh-dai__ds">
            <span>{`còn ${soVN(hd.tien_con_lai ?? 0)}`}</span>
            {hd.chung_tu.map((c) => <span key={c.id} className="lds-tag">{c.ma}</span>)}
          </span>} />
      )}
      {coTien && thu && (
        <O nhan="Thu tiền" chinh={soVN(thu.da_thu)} phan={thu.da_thu} tong={thu.tong}
          // Tiền thu đi theo cả hóa đơn (hóa đơn có thể gộp hàng của phiếu khác) nên ghi kèm tổng hóa đơn.
          phu={hd.chung_tu.length ? `trên hóa đơn ${soVN(thu.tong)}` : "sau hóa đơn"} />
      )}
    </div>
  );
}

function DaLapHoaDon({ d }: { d: PhieuGiaoHangDongCT }) {
  if (d.so_giao == null) return <span className="lds-mu">chưa chốt giao</span>;
  // Hàng khách trả đang chờ kho nhập lại không còn lập được hóa đơn.
  const lapDuoc = Math.max(0, d.so_giao - d.cho_tra);
  const con = Math.max(0, lapDuoc - d.da_ghi);
  const pt = lapDuoc > 0 ? Math.min(100, (d.da_ghi / lapDuoc) * 100) : 0;
  return (
    <span className="pgh-thanh">
      <span className="pgh-thanh__chu">
        <span>{soVN(d.da_ghi)}</span>
        {con > 0 && <span className="lds-mu">{`còn ${soVN(con)}`}</span>}
      </span>
      <span className="pgh-thanh__ray" aria-hidden="true"><span style={{ width: `${pt}%` }} /></span>
    </span>
  );
}

/** Số khách thực nhận khi khác số giao, và phần khách trả đang chờ kho nhập lại. */
function SoTra({ d }: { d: PhieuGiaoHangDongCT }) {
  return (
    <>
      {d.so_giao != null && d.so_giao !== d.so_luong && <span className="pgh-phu">{`khách nhận ${soVN(d.so_giao)}`}</span>}
      {d.cho_tra > 0 && <span className="pgh-phu pgh-phu--mot">{`chờ nhập lại ${soVN(d.cho_tra)}`}</span>}
    </>
  );
}

function SoLuong({ d }: { d: PhieuGiaoHangDongCT }) {
  return (
    <>
      <span>{soVN(d.so_luong)}</span>
      <SoTra d={d} />
    </>
  );
}

export function TabHangGiao({
  p, coTien, moDon, dienThoai, onLenXe,
}: {
  p: PhieuGiaoChiTiet;
  coTien: boolean;
  moDon: MoDon;
  dienThoai: boolean;
  /** Vắng = không tick được (không có quyền, phiếu đã hủy). */
  onLenXe?: (dongId: number, len: boolean) => void;
}) {
  const nhieuDon = p.orders.length > 1;
  const nhom = p.orders.map((o) => ({ o, dong: p.dong.filter((d) => d.order_id === o.id) }));
  // Người giữ việc duyệt thấy giá bán của phiếu dù không có ô xem tiền: máy chủ trả số thì mới có cột.
  const coGia = p.tam_tinh != null;
  const soCot = coGia ? 8 : 6;
  let stt = 0;

  const dauDon = (o: PhieuGiaoChiTiet["orders"][number]) => (
    <span className="pgh-nhom">
      <SoDon o={o} moDon={moDon} />
      {o.chua_ghi_duoc_vi && <span className="lds-mu">{o.chua_ghi_duoc_vi}</span>}
    </span>
  );

  return (
    <div className="pgh-hang">
      <DaiTongQuan p={p} coTien={coTien} moDon={moDon} />
      {!nhieuDon && p.orders[0]?.chua_ghi_duoc_vi && (
        <p className="pgh-vi">
          {`Chưa lập hóa đơn được: ${p.orders[0].chua_ghi_duoc_vi.replace(/^./, (c) => c.toLocaleLowerCase("vi-VN"))}`}
        </p>
      )}
      {dienThoai ? (
        <ul className="pgh-mon">
          {nhom.map(({ o, dong }) => (
            <Fragment key={o.id}>
              {nhieuDon && <li className="pgh-mon__don">{dauDon(o)}</li>}
              {dong.map((d) => (
                <li key={d.id} className="pgh-mon__dong">
                  <span>{d.ten}</span>
                  <span className="pgh-mon__so">{`${soVN(d.so_luong)} ${d.dvt ?? ""}`}<SoTra d={d} /></span>
                  {onLenXe ? (
                    <label className="pgh-len">
                      <input type="checkbox" className="lds-cb" checked={!!d.gio_len_xe} onChange={(e) => onLenXe(d.id, e.target.checked)}
                        aria-label={`Đã lên xe ${d.ten}`} />
                      <span>Đã lên xe</span>
                    </label>
                  ) : null}
                </li>
              ))}
            </Fragment>
          ))}
        </ul>
      ) : (
        <div className="lds-sheet pgh-cuon">
          <table className={coGia ? "lds-g pgh-ct pgh-ct--gia" : "lds-g pgh-ct"}>
            <thead>
              <tr>
                <th className="c pgh-c-stt">#</th>
                <th>Mặt hàng</th>
                <th className="pgh-c-lo">Lô</th>
                <th className="n pgh-c-sl">Số lượng</th>
                <th className="pgh-c-dvt">ĐVT</th>
                <th className="pgh-c-hd">Đã lập hóa đơn</th>
                {coGia && <th className="n pgh-c-tien">Đơn giá</th>}
                {coGia && <th className="n pgh-c-tien">Thành tiền</th>}
              </tr>
            </thead>
            <tbody>
              {nhom.map(({ o, dong }) => (
                <Fragment key={o.id}>
                  {nhieuDon && <tr className="pgh-ct__don"><td colSpan={soCot}>{dauDon(o)}</td></tr>}
                  {dong.map((d) => (
                    <tr key={d.id}>
                      <td className="c">{++stt}</td>
                      <td className="pgh-ten">{d.ten}</td>
                      <td>{d.lo.map((m) => <span key={m} className="pgh-phu">{m}</span>)}</td>
                      <td className="n"><SoLuong d={d} /></td>
                      <td>{d.dvt}</td>
                      <td><DaLapHoaDon d={d} /></td>
                      {coGia && <td className="n">{soVN(d.don_gia)}</td>}
                      {coGia && <td className="n">{soVN(d.thanh_tien)}</td>}
                    </tr>
                  ))}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {p.tam_tinh != null && (
        <div className="pgh-tong">
          <span>Tiền hàng, chưa gồm thuế</span>
          <span className="pgh-tong__so">{`${soVN(p.tam_tinh)} đ`}</span>
        </div>
      )}
    </div>
  );
}
