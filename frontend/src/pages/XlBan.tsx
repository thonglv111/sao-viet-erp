// Lưới của màn Xếp lịch, dựng trên khuôn lưới chung `lds` (cùng khuôn Báo giá, Đơn hàng bán).
// Tab Chờ đẩy trả lời theo thứ tự người điều phối đọc: lệnh nào, hạn giao, đẩy được chưa, còn vướng gì,
// bao giờ hàng về. Chỉ lệnh `can_tick` mới có ô tick; tick một lệnh trong cụm là tick cả cụm.
// Tab Đã đẩy: không ô tick, cột Lúc đẩy.
import type { ReactNode } from "react";

import type { XlDongBan, XlMonThieu, XlTab } from "../api/client";
import { EmptyRow } from "../components/EmptyState";
import { ChipTT, CuonLuoi, rongLuoi, tenKhachGon, type CotLuoi, type MauTT } from "../components/LuoiDs";

const so = (n: number) => n.toLocaleString("vi-VN", { maximumFractionDigits: 2 });

/** "10/12" — ngày ngắn. */
export function ngayNgan(s: string): string {
  return `${s.slice(8, 10)}/${s.slice(5, 7)}`;
}

/** "10/12/2026 07:30" — đủ ngày giờ cho cột Lúc đẩy. */
export function ngayGioDu(s: string | null | undefined): string {
  if (!s) return "";
  const g = s.length >= 16 ? ` ${s.slice(11, 16)}` : "";
  return `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}${g}`;
}

/** Một chip cho cả câu "đẩy được chưa": gộp tình trạng vật tư của lệnh với việc chờ lệnh cùng cụm.
 *  Tên chip bám tên nút lọc nhanh phía trên lưới. */
export function chipTinhTrang(d: XlDongBan): { mau: MauTT; chu: string } {
  if (d.can_tick) return { mau: "la", chu: "Đẩy được" };
  switch (d.tinh_trang_day) {
    case "thieu": {
      const n = d.thieu?.length ?? 0;
      return { mau: "do", chu: n > 0 ? `Thiếu ${n} món` : "Thiếu vật tư" };
    }
    case "chua_giu": return { mau: "vang", chu: "Chưa giữ hàng" };
    case "khong_ro": return { mau: "xam", chu: "Chưa quy đổi" };
    default: return { mau: "tim", chu: "Chờ cùng cụm" };
  }
}

/** Tên món kèm khổ. Tên đã ghi sẵn đúng khổ đó (theo mm hay cm, "79×109" là 790 × 1090) thì không ghi lần nữa. */
export function tenMon(m: { ten: string; kho_rong: number | null; kho_dai: number | null }): string {
  if (!m.kho_rong || !m.kho_dai) return m.ten;
  const ten = m.ten.replace(/\s*[x×X]\s*/g, "×").replace(/,/g, ".");
  if ([1, 10].some((c) => ten.includes(`${m.kho_rong! / c}×${m.kho_dai! / c}`))) return m.ten;
  return `${m.ten} ${m.kho_rong}×${m.kho_dai}`;
}

const luong = (m: XlMonThieu) => `${so(m.so)}${m.don_vi ? ` ${m.don_vi}` : ""}`;

/** Mã các lệnh phải đi cùng (trừ chính nó). */
export function maCungCum(d: XlDongBan): string[] {
  const tv = d.cum_lsx ?? [];
  return tv.length >= 2 ? tv.filter((m) => m.id !== d.lsx_id).map((m) => m.ma) : [];
}

export type CotXl = CotLuoi & { w?: number; n?: boolean };

/** Cột ẩn sẵn ở tab Chờ đẩy: chỗ dành cho Sản phẩm và Còn vướng; số lượng có trong ngăn, bật lại ở nút Cột. */
export const COT_AN_SAN = ["sl"];
/** Cột lưới tab Chờ đẩy; người xem ẩn/hiện, đổi thứ tự, kéo rộng ở nút Cột (mã lệnh luôn hiện). Còn vướng đủ
 *  chỗ cho tên món, khổ, số và thẻ "+N"; Sản phẩm co giãn, ăn phần còn lại của màn. */
export const COT_CHO_DAY: CotXl[] = [
  { key: "ma", label: "Lệnh", coDinh: true, w: 192 },
  { key: "sp", label: "Sản phẩm" },
  { key: "han", label: "Hạn giao", w: 130 },
  { key: "tt", label: "Tình trạng", w: 134 },
  { key: "vuong", label: "Còn vướng", w: 270 },
  { key: "ve", label: "Hàng về", w: 76 },
  { key: "kh", label: "Khách hàng", w: 126 },
  { key: "sl", label: "Số lượng", w: 100, n: true },
];
export const COT_DA_DAY: CotXl[] = [
  { key: "ma", label: "Lệnh", coDinh: true, w: 176 },
  { key: "sp", label: "Sản phẩm" },
  { key: "kh", label: "Khách hàng", w: 220 },
  { key: "sl", label: "Số lượng", w: 130, n: true },
  { key: "han", label: "Hạn giao", w: 120 },
  { key: "day", label: "Lúc đẩy", w: 160 },
];

/** Hạn giao kèm "quá N ngày" đỏ, hoặc "còn N ngày" khi còn tối đa 2 ngày. */
function OHan({ d }: { d: XlDongBan }) {
  if (!d.han_giao) return <span className="lds-mu3">Chưa có</span>;
  const qua = d.qua_han_ngay != null && d.qua_han_ngay > 0;
  const gan = !qua && d.con_ngay != null;
  return (
    <span className={qua ? "lds-do" : gan ? "lds-cam" : undefined}>
      {ngayNgan(d.han_giao)}
      {qua && <span className="xh-han-phu">quá {d.qua_han_ngay} ngày</span>}
      {gan && <span className="xh-han-phu">{d.con_ngay === 0 ? "hôm nay" : `còn ${d.con_ngay} ngày`}</span>}
    </span>
  );
}

/** Còn vướng gì: món đầu ghi đủ tên và số (số không bao giờ bị cắt; số thiếu màu đỏ, chip bên trái đã nói "Thiếu"), từ hai món trở lên thì các món sau
 *  gom vào thẻ "+N" rê chuột. Lệnh đủ vật tư mà chờ cụm thì ghi chờ lệnh nào. */
function OVuong({ d }: { d: XlDongBan }) {
  if (d.can_tick) return d.tinh_trang_day === "khong_can" ? <span className="lds-mu3">Không cần vật tư</span> : null;
  // Máy chủ không trả tên món chưa quy đổi được; chip bên trái đã nói vì sao, ô này nói hệ quả.
  if (d.tinh_trang_day === "khong_ro") return <>Chưa tính được số cần</>;
  const mon = d.tinh_trang_day === "thieu" || d.tinh_trang_day === "chua_giu" ? d.thieu ?? [] : [];
  if (mon.length === 0) return <span title={d.ly_do_khong_tick ?? undefined}>{d.ly_do_khong_tick}</span>;
  const thieu = d.tinh_trang_day === "thieu";
  const chuSo = (m: XlMonThieu) => `${thieu ? "thiếu" : "cần"} ${luong(m)}`;
  const [dau, ...sau] = mon;
  return (
    <span className="xh-vuong">
      <span className="xh-vuong__ten" title={`${tenMon(dau)} ${chuSo(dau)}`}>{tenMon(dau)}</span>
      <span className={`xh-vuong__so ${thieu ? "lds-do" : "lds-mu"}`}>{thieu ? luong(dau) : chuSo(dau)}</span>
      {sau.length > 0 && (
        <span className="lds-tag xh-vuong__them" title={sau.map((m) => `${tenMon(m)} ${chuSo(m)}`).join("\n")}>+{sau.length}</span>
      )}
    </span>
  );
}

/** Ngày món cuối cùng về kho, mã phiếu mua ở bong bóng. Đỏ khi về sau hạn giao (lệnh đã quá hạn thì khỏi báo thêm). */
function OVe({ d }: { d: XlDongBan }) {
  if (d.can_tick || d.tinh_trang_day !== "thieu") return null;
  if (!d.ve) return <span className="lds-mu3">Chưa có</span>;
  const tre = !!d.han_giao && !(d.qua_han_ngay && d.qua_han_ngay > 0) && d.ve.ngay > d.han_giao;
  const chu = [d.ve.ma_mua && `Phiếu mua ${d.ve.ma_mua}`, tre && `Về sau hạn giao ${ngayNgan(d.han_giao!)}`].filter(Boolean).join("\n");
  return <span className={tre ? "lds-do" : undefined} title={chu || undefined}>{ngayNgan(d.ve.ngay)}</span>;
}

export function XlBan({
  dong, tab, cot, keo, ghim = 0, coChon, chon, chonId, trong, onChon, onChonTrang, onMo,
}: {
  dong: XlDongBan[];
  tab: XlTab;
  /** Các cột đang hiện, đã xếp thứ tự và đặt bề rộng. */
  cot: CotXl[];
  /** Tay kéo bề rộng ở đầu cột (từ `useCauHinhLuoi`). */
  keo?: (key: string) => ReactNode;
  /** Số cột dữ liệu ghim bên trái khi cuộn ngang. */
  ghim?: number;
  /** Có quyền Đẩy (xep_lich:approve) — không có thì không có ô tick. */
  coChon: boolean;
  chon: Set<number>;
  chonId: number | null;
  /** Hàng thay thế khi không có dòng nào (đang tải, trống, lỗi). */
  trong?: Omit<Parameters<typeof EmptyRow>[0], "colSpan">;
  onChon: (d: XlDongBan) => void;
  /** Chọn hoặc bỏ mọi lệnh tick được trên trang (kể cả thành viên cụm ở trang khác). */
  onChonTrang: (chonHet: boolean) => void;
  onMo: (id: number) => void;
}) {
  const co = coChon && tab === "cho_day";
  const tickDuoc = dong.filter((d) => d.can_tick);
  const soTick = tickDuoc.filter((d) => chon.has(d.lsx_id)).length;
  const chonHet = tickDuoc.length > 0 && soTick === tickDuoc.length;

  const o = (d: XlDongBan, key: string): ReactNode => {
    switch (key) {
      case "ma": {
        const cung = maCungCum(d);
        return (
          <>
            {d.ma}
            {d.is_rush && <span className="lds-tag lds-do">Gấp</span>}
            {cung.length > 0 && <span className="lds-tag" title={`Đẩy cùng lúc với ${cung.join(", ")}`}>Cụm {cung.length + 1}</span>}
          </>
        );
      }
      case "sp": return <span title={d.san_pham}>{d.san_pham}</span>;
      case "kh": return d.khach ? <span title={d.khach}>{tenKhachGon(d.khach)}</span> : null;
      case "sl": return <>{so(d.so_luong)}{d.don_vi && <span className="lds-u">{d.don_vi}</span>}</>;
      case "han": return <OHan d={d} />;
      case "tt": { const c = chipTinhTrang(d); return <ChipTT mau={c.mau}>{c.chu}</ChipTT>; }
      case "vuong": return <OVuong d={d} />;
      case "ve": return <OVe d={d} />;
      case "day": return ngayGioDu(d.luc_day);
      default: return null;
    }
  };

  return (
    <CuonLuoi ghim={ghim > 0 ? ghim + (co ? 1 : 0) : 0}>
      <table className="lds-g" style={{ minWidth: rongLuoi(cot, tab === "cho_day" ? 180 : 190) + (co ? 38 : 0) }}>
        <colgroup>
          {co && <col style={{ width: 38 }} />}
          {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
        </colgroup>
        <thead>
          <tr>
            {co && (
              <th className="c">
                <input type="checkbox" className="lds-cb" aria-label="Chọn mọi lệnh đẩy được trên trang"
                  title="Chọn mọi lệnh đẩy được trên trang" disabled={tickDuoc.length === 0} checked={chonHet}
                  ref={(el) => { if (el) el.indeterminate = soTick > 0 && !chonHet; }}
                  onChange={(e) => onChonTrang(e.target.checked)} />
              </th>
            )}
            {cot.map((c) => <th key={c.key} className={c.n ? "n" : undefined}>{c.label}{keo?.(c.key)}</th>)}
          </tr>
        </thead>
        <tbody>
          {dong.length === 0 && trong && <EmptyRow colSpan={cot.length + (co ? 1 : 0)} {...trong} />}
          {dong.map((d) => {
            const daChon = chon.has(d.lsx_id);
            return (
              <tr key={d.lsx_id} tabIndex={0}
                className={`lds-dong${daChon ? " is-tick" : ""}${chonId === d.lsx_id ? " is-chon" : ""}`}
                onClick={() => onMo(d.lsx_id)}
                onKeyDown={(e) => {
                  if (e.target !== e.currentTarget) return;
                  if (e.key === "Enter") { e.preventDefault(); onMo(d.lsx_id); }
                  if (e.key === " ") { e.preventDefault(); if (co && d.can_tick) onChon(d); }
                }}>
                {co && (
                  <td className="c xh-tick" onClick={(e) => { if (d.can_tick) e.stopPropagation(); }}>
                    {d.can_tick && (
                      <label>
                        <input type="checkbox" className="lds-cb" aria-label={`Chọn ${d.ma}`} checked={daChon} onChange={() => onChon(d)} />
                      </label>
                    )}
                  </td>
                )}
                {cot.map((c) => <td key={c.key} className={c.n ? "n" : c.key === "ma" ? "xh-ma" : undefined}>{o(d, c.key)}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </CuonLuoi>
  );
}
