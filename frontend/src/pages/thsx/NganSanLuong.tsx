// Khối "Sản lượng" của ngăn Việc của tổ (mẫu `viec-cua-to-mot-man.html`): bốn số, thanh tiến độ, nút
// Ghi sản lượng, bảng các lần ghi. Bấm một dòng mở chi tiết lần đó kèm Sửa số, Chọn lại lần giao.
import { Fragment, useState } from "react";
import type { SxBanGiao, SxBatch, SxLenhTrongBai, SxWorkItem, SxWorkItemChiTiet } from "../../api/client";
import { chuConHoa } from "../../lib/chuCon";
import { useTat } from "../../auth/permissions";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icons";
import { ChipTT, type MauTT } from "../../components/LuoiDs";
import { gioNgan, num } from "../keHoachSxShared";
import { nhanChangLenh } from "../lsxBuoc";
import {
  ChiTietLanGhi, choBenNhan, choXacNhanLai, formatBatchTime, GHI_DUOC, lanTheoId, SuaMeForm, SuaSoMeForm,
  type NguoiToKhac, type ThsxExec,
} from "../ThsxExecPanels";
import { conPhaiLam, mocTienDo, tienDoThucTe } from "../thsxShared";

/** Dòng gấp bày chừng này tên, còn lại "+N người"; mở dòng mới hiện đủ. */
const NGUOI_GON = 3;

/** Lệnh nhập từ sổ có số kế hoạch điền tạm — máy chủ bỏ số đó và bật cờ này. */
export const chuaCoKeHoach = (cv: SxWorkItem) => !!(cv as SxWorkItem & { chua_co_ke_hoach?: boolean }).chua_co_ke_hoach;

function gioGhi(b: SxBatch): string {
  const bd = new Date(b.bat_dau);
  if (Number.isNaN(bd.getTime())) return "";
  if (bd.toDateString() === new Date().toDateString()) return gioNgan(b.bat_dau);
  return `${String(bd.getDate()).padStart(2, "0")}/${String(bd.getMonth() + 1).padStart(2, "0")}`;
}

/** Một lần ghi thường đi theo một lần giao; bài ghép tự chia thì mỗi lệnh một lần giao. */
function trangThaiGiao(ds: SxBanGiao[]): { txt: string; mau: MauTT } {
  if (ds.length === 0) return { txt: "Chưa giao", mau: "xam" };
  if (ds.some(choXacNhanLai)) return { txt: "Chờ nhận lại", mau: "cam" };
  return ds.some(choBenNhan) ? { txt: "Chờ nhận", mau: "vang" } : { txt: "Đã nhận", mau: "la" };
}

/** Việc của bài ghép: mỗi lệnh cần bao nhiêu, đã in được bao nhiêu. Bước chung chưa tách ra từng lệnh
 *  thì chỉ có số con và số cần. */
function BangLenhTrongBai({ ds }: { ds: SxLenhTrongBai[] }) {
  const coIn = ds.some((l) => l.da_in != null);
  return (
    <table className={`nv-lenh${coIn ? "" : " is-chung"}`} aria-label="Các lệnh trong bài">
      <thead>
        <tr>
          <th>Lệnh</th><th className="r">{chuConHoa()} trên tờ</th><th className="r">Cần</th>
          {coIn && <><th className="r">Đã in được</th><th className="r">Còn thiếu</th></>}
        </tr>
      </thead>
      <tbody>
        {ds.map((l) => (
          <tr key={l.lsx_id}>
            <td className="nv-lenh__ten"><span>{l.lsx_ma}</span><span className="nv-mo">{l.ten}</span></td>
            <td className="r thsx-num">{num(l.con)}</td>
            <td className="r thsx-num">{num(l.can)}</td>
            {coIn && (
              <>
                <td className="r thsx-num">{num(l.da_in ?? 0)}</td>
                <td className="r thsx-num">
                  {(l.con_thieu ?? 0) > 0 ? num(l.con_thieu ?? 0)
                    : <span className="nv-xong">{l.con_thieu ? `Dư ${num(-l.con_thieu)}` : "Đủ"}</span>}
                </td>
              </>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function NganSanLuong({
  chiTiet, busy, exec, toKhac, onGhi, anNutGhi = false,
}: {
  chiTiet: SxWorkItemChiTiet; busy: boolean; exec: ThsxExec; toKhac: NguoiToKhac;
  onGhi: () => void;
  /** Điện thoại: nút ghi đã cố định ở đáy ngăn. */
  anNutGhi?: boolean;
}) {
  const boKcs = useTat()("kcs");
  const cv = chiTiet.cong_viec;
  const sl = chiTiet.san_luong;
  const tt = chiTiet.trang_thai ?? cv.trang_thai;
  const done = tt === "completed";
  const canThucHien = !!chiTiet.quyen?.run_order;
  const canXacNhan = !!chiTiet.quyen?.confirm_output;
  const chuaBatDau = !GHI_DUOC.has(tt);

  const [mo, setMo] = useState<number | null>(null);
  const [sua, setSua] = useState<number | null>(null);
  const [chonLai, setChonLai] = useState<number | null>(null);
  const [giuCu, setGiuCu] = useState<Set<number>>(() => new Set());

  const buocCuoi = (chiTiet.ban_giao_chang_sau ?? []).length === 0;
  const nhapKho = buocCuoi ? chiTiet.nhap_kho : null;
  const dv = cv.don_vi_ra || (cv.ngoai_dong ? cv.don_vi_vao : null);
  const dvRa = dv ? nhanChangLenh(dv, cv.don_vi_tinh) : "";
  const moc = chuaCoKeHoach(cv) ? null : mocTienDo(cv);
  const daLam = cv.da_lam ?? sl.tong_tot ?? 0;
  const tienDo = moc == null ? null : tienDoThucTe(cv);
  const conLam = moc == null ? null : done ? (daLam >= moc ? 0 : null) : conPhaiLam(cv);
  const daGiao = buocCuoi ? nhapKho?.da_gui ?? null : sl.da_giao;
  const hong = sl.batches.reduce((s, b) => s + (b.hong || 0), 0);
  const loiKcs = chiTiet.tran_ghi?.loi_kcs ?? 0;

  const lan = lanTheoId(sl.batches);
  const ds = [...sl.batches].sort((a, b) => (lan.get(b.id) ?? 0) - (lan.get(a.id) ?? 0));
  const giaoCua = (b: SxBatch) => (chiTiet.ban_giao_di ?? []).find((g) => g.batch_ids.includes(b.id)) ?? null;
  const batchSua = sl.batches.find((b) => b.id === sua) ?? null;
  const giaoChon = (chiTiet.ban_giao_di ?? []).find((g) => g.id === chonLai) ?? null;
  const conChuaGiao = Math.max(0, sl.tong_tot - sl.da_giao);
  const soCot = buocCuoi ? 4 : 5;

  const bam = (id: number) => setMo((m) => (m === id ? null : id));

  return (
    <section className="nv-the nv-k-so" aria-label="Sản lượng">
      <div className="nv-the__dau">
        <h3 className="nv-the__h">Sản lượng</h3>
        {canThucHien && !anNutGhi && (
          <Button variant={tt === "running" ? "accent" : "secondary"} onClick={onGhi} disabled={busy || chuaBatDau}
            aria-haspopup="dialog" title={chuaBatDau ? "Bấm Bắt đầu trước rồi mới ghi sản lượng" : undefined}>
            <Icon name="plus" size={13} /> {done ? "Ghi bù sản lượng" : "Ghi sản lượng"}
          </Button>
        )}
      </div>

      {moc == null ? (
        <dl className="nv-so nv-so--hai">
          <div><dt>Đã làm</dt><dd>{num(daLam)} {dvRa && <small>{dvRa}</small>}</dd></div>
          <div><dt>Cần làm</dt><dd className="nv-so__chu">Chưa có số kế hoạch</dd></div>
        </dl>
      ) : (
        <dl className="nv-so">
          <div><dt>Cần làm</dt><dd>{num(moc)} {dvRa && <small>{dvRa}</small>}</dd></div>
          <div><dt>Đã làm</dt><dd>{num(daLam)}</dd></div>
          {daGiao != null && <div><dt>{buocCuoi ? "Đã gửi kho" : "Đã giao đi"}</dt><dd>{num(daGiao)}</dd></div>}
          {conLam != null && <div><dt>Còn phải làm</dt><dd>{num(conLam)}</dd></div>}
        </dl>
      )}
      {(hong > 0 || loiKcs > 0 || (cv.loi ?? 0) > 0) && (
        <p className="nv-loi">
          {hong > 0 && <span>Hỏng {num(hong)} {dvRa}</span>}
          {loiKcs > 0 && <span>{boKcs ? "Lỗi đã bắt" : "KCS bắt lỗi"} {num(loiKcs)} {dvRa}</span>}
          {(cv.loi ?? 0) > 0 && <span>Lỗi {num(cv.loi ?? 0)} {dvRa}</span>}
        </p>
      )}
      {tienDo && (
        <div className="nv-thanh" role="img" aria-label={`Đã làm ${tienDo.pct} phần trăm`}>
          <i style={{ width: `${tienDo.pct}%` }} />
        </div>
      )}

      {chiTiet.lenh_trong_bai && <BangLenhTrongBai ds={chiTiet.lenh_trong_bai} />}

      {ds.length === 0 ? (
        <p className="nv-trong">{chuaBatDau ? "Bắt đầu việc rồi ghi sản lượng ở đây" : "Chưa ghi lần nào"}</p>
      ) : (
        <table className="nv-lan">
          <thead>
            <tr>
              <th>Lần ghi</th><th>Người làm</th><th>Máy</th><th className="r">Số lượng</th>
              {!buocCuoi && <th>Giao đi</th>}
            </tr>
          </thead>
          <tbody>
            {ds.map((b) => {
              const dangMo = mo === b.id;
              const g = giaoCua(b);
              const st = trangThaiGiao(g ? [g]
                : (chiTiet.ban_giao_di ?? []).filter((x) => b.ban_giao_toa?.includes(x.id)));
              const nguoi = dangMo || b.nguoi_tham_gia.length <= NGUOI_GON + 1
                ? b.nguoi_tham_gia : b.nguoi_tham_gia.slice(0, NGUOI_GON);
              const meSua = g ? sl.batches.filter((x) => x.tot > 0 && (!x.da_ban_giao || g.batch_ids.includes(x.id))) : [];
              return (
                <Fragment key={b.id}>
                  <tr className={`nv-lan__dong${dangMo ? " is-mo" : ""}`} tabIndex={0} aria-expanded={dangMo}
                    onClick={() => bam(b.id)}
                    onKeyDown={(e) => {
                      if (e.target !== e.currentTarget || (e.key !== "Enter" && e.key !== " ")) return;
                      e.preventDefault();
                      bam(b.id);
                    }}>
                    <td className="nv-lan__lan" title={formatBatchTime(b.bat_dau, b.ket_thuc)}>
                      <span>Lần {lan.get(b.id)}</span> <span className="nv-mo">{gioGhi(b)}</span>
                      {b.danh_muc_doi.length > 0 && (
                        <ChipTT mau="vang" vuong title="Danh mục đã đổi so với lúc ghi sản lượng">danh mục đổi</ChipTT>
                      )}
                    </td>
                    <td className="nv-lan__nguoi">
                      {b.nguoi_tham_gia.length > 0 ? (
                        <>
                          {nguoi.map((x) => (
                            <span key={x.employee_id}>{x.ho_ten}{x.to_ten && <small className="nv-mo"> ({x.to_ten})</small>}
                              {x.so_luong != null && <small className="thsx-num"> {num(x.so_luong)}</small>}</span>
                          ))}
                          {nguoi.length < b.nguoi_tham_gia.length && (
                            <span className="nv-mo">+{b.nguoi_tham_gia.length - nguoi.length} người</span>
                          )}
                        </>
                      ) : b.so_nguoi > 0 ? `${b.so_nguoi} người` : null}
                    </td>
                    <td className="nv-lan__may">{b.may_ten}</td>
                    <td className="r nv-lan__sl thsx-num">
                      {num(b.tot)}{b.don_vi ? ` ${nhanChangLenh(b.don_vi, cv.don_vi_tinh)}` : ""}
                      {b.hong > 0 && <small>Hỏng {num(b.hong)}</small>}
                    </td>
                    {!buocCuoi && <td className="nv-lan__giao"><ChipTT mau={st.mau}>{st.txt}</ChipTT></td>}
                  </tr>
                  {dangMo && (
                    <tr className="nv-lan__ct">
                      <td colSpan={soCot}>
                        <ChiTietLanGhi b={b} canAssign={canThucHien} busy={busy} exec={exec}
                          giuCu={giuCu.has(b.id)}
                          setGiuCu={(v) => setGiuCu((cu) => {
                            const moi = new Set(cu);
                            if (v) moi.add(b.id); else moi.delete(b.id);
                            return moi;
                          })}
                          nut={canXacNhan && (
                            <div className="nv-nut">
                              <Button variant="secondary" disabled={busy} aria-haspopup="dialog"
                                onClick={() => { toKhac.onMo?.(); setSua(b.id); }}>Sửa số</Button>
                              {g && g.trang_thai === "proposed" && meSua.length > 0 && (
                                <Button variant="secondary" disabled={busy} aria-haspopup="dialog"
                                  onClick={() => setChonLai(g.id)}>Chọn lại lần giao</Button>
                              )}
                            </div>
                          )} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      )}

      {batchSua && (
        <SuaSoMeForm b={batchSua} lan={lan.get(batchSua.id)} dvt={cv.don_vi_tinh} tranGhi={chiTiet.tran_ghi ?? null}
          banGiao={giaoCua(batchSua)} busy={busy} nguoiGhi={chiTiet.nguoi_ghi ?? []} toKhac={toKhac}
          tuyChon={chiTiet.khoan?.tuy_chon ?? []} onXong={() => setSua(null)} exec={exec} />
      )}
      {giaoChon && (
        <SuaMeForm g={giaoChon} dvt={cv.don_vi_tinh} lan={lan} conLai={conChuaGiao} busy={busy}
          me={sl.batches.filter((x) => x.tot > 0 && (!x.da_ban_giao || giaoChon.batch_ids.includes(x.id)))}
          onXong={() => setChonLai(null)} exec={exec} />
      )}
    </section>
  );
}
