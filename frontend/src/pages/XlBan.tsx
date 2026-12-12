// Lưới phẳng của màn Xếp lịch (mockup `docs/mockups/xep-lich-lam-lai/phuong-an-a.html`, 12/12/2026).
// Mỗi lệnh một dòng, xếp theo hạn giao. Tab Chờ đẩy: ô tick, Lệnh, Sản phẩm, Khách hàng, Số lượng,
// Hạn giao, Vật tư, Còn thiếu. Chỉ dòng `can_tick` mới tick được; tick một lệnh trong cụm là tick cả
// cụm. Tab Đã đẩy: không ô tick, cột Lúc đẩy thay Vật tư và Còn thiếu.
import type { ReactNode } from "react";

import type { XlDongBan, XlMonThieu, XlTab } from "../api/client";
import type { CotLuoi } from "../components/LuoiDs";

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

type Chip = { lop: "la" | "vang" | "do" | "xam"; chu: string };

/** Chip cột Vật tư theo `tinh_trang_day` của máy chủ. */
export function chipVatTu(d: XlDongBan): Chip | null {
  switch (d.tinh_trang_day) {
    case "khong_can": return { lop: "xam", chu: "Không cần vật tư" };
    case "du": return { lop: "la", chu: "Đủ" };
    case "thieu": {
      const n = d.thieu?.length ?? 0;
      return { lop: "do", chu: n > 0 ? `Thiếu ${n} món` : "Thiếu" };
    }
    case "chua_giu": return { lop: "vang", chu: "Chưa giữ chỗ" };
    case "khong_ro": return { lop: "do", chu: "Chưa quy đổi được" };
    default: return null;
  }
}

export function chuMon(m: XlMonThieu): string {
  const kho = m.kho_rong && m.kho_dai ? ` ${m.kho_rong} × ${m.kho_dai}` : "";
  return `${m.ten}${kho} ${so(m.so)}${m.don_vi ? ` ${m.don_vi}` : ""}`;
}

/** Hạn giao kèm "quá N ngày" đỏ hoặc "còn N ngày" khi còn tối đa 2 ngày. */
function CotHan({ d }: { d: XlDongBan }) {
  if (!d.han_giao) return <span className="xh-mo">Chưa có</span>;
  const qua = d.qua_han_ngay != null && d.qua_han_ngay > 0;
  const gan = d.con_ngay != null;
  return (
    <span className={qua ? "xh-han-qua" : gan ? "xh-han-gan" : undefined}>
      {ngayNgan(d.han_giao)}
      {qua && <span className="xh-phu-han">quá {d.qua_han_ngay} ngày</span>}
      {!qua && gan && <span className="xh-phu-han">{d.con_ngay === 0 ? "hôm nay" : `còn ${d.con_ngay} ngày`}</span>}
    </span>
  );
}

type CotXl = CotLuoi & { w?: number; n?: boolean };

/** Cột lưới tab Chờ đẩy; người xem ẩn/hiện và đổi thứ tự ở nút Cột (mã lệnh luôn hiện). */
export const COT_CHO_DAY: CotXl[] = [
  { key: "ma", label: "Lệnh", coDinh: true, w: 140 },
  { key: "sp", label: "Sản phẩm", w: 170 },
  { key: "kh", label: "Khách hàng", w: 140 },
  { key: "sl", label: "Số lượng", w: 110, n: true },
  { key: "han", label: "Hạn giao", w: 130 },
  { key: "vt", label: "Vật tư", w: 130 },
  { key: "thieu", label: "Còn thiếu" },
];
export const COT_DA_DAY: CotXl[] = [
  { key: "ma", label: "Lệnh", coDinh: true, w: 140 },
  { key: "sp", label: "Sản phẩm", w: 170 },
  { key: "kh", label: "Khách hàng", w: 140 },
  { key: "sl", label: "Số lượng", w: 110, n: true },
  { key: "han", label: "Hạn giao", w: 130 },
  { key: "day", label: "Lúc đẩy" },
];

/** Chữ đầy đủ của ô Còn thiếu, dùng cho gợi ý khi rê chuột lúc ô bị cắt. */
function chuThieuDu(d: XlDongBan, mon: XlMonThieu[], cho: string | null): string {
  const cum = (d.cum_lsx?.length ?? 0) >= 2 ? [`Cụm ${d.cum_lsx!.length} lệnh`] : [];
  const m = mon.map((x) => `${x.ten}${x.kho_rong && x.kho_dai ? ` ${x.kho_rong} × ${x.kho_dai}` : ""} thiếu ${so(x.so)}${x.don_vi ? ` ${x.don_vi}` : ""}`);
  const ve = mon.length > 0 && d.ve ? [`về ${ngayNgan(d.ve.ngay)}${d.ve.ma_mua ? ` theo ${d.ve.ma_mua}` : ""}`] : [];
  return [...cum, ...m, ...ve, ...(cho ? [cho] : [])].join("; ");
}

/** Một dòng duy nhất: chip cụm, rồi từng món (tên một thẻ, khổ một thẻ, số thiếu chữ đỏ), rồi ngày hàng về.
 *  Dài quá thì cắt bằng "…", rê chuột hiện đủ. */
function CotThieu({ d }: { d: XlDongBan }) {
  const cum = (d.cum_lsx?.length ?? 0) >= 2;
  const mon = d.tinh_trang_day === "thieu" || d.tinh_trang_day === "chua_giu" ? (d.thieu ?? []) : [];
  const cho = d.can_tick === false && d.tinh_trang_day !== "thieu" && d.tinh_trang_day !== "chua_giu" ? d.ly_do_khong_tick ?? null : null;
  if (!cum && mon.length === 0 && !cho) return null;
  return (
    <span className="xh-thieu" title={chuThieuDu(d, mon, cho)}>
      {cum && <span className="xh-chip xh-chip--tim"><span className="xh-dot" />Cụm {d.cum_lsx!.length} lệnh</span>}
      {mon.map((m, i) => (
        <span key={i} className="xh-mon">
          <span className="xh-the">{m.ten}</span>
          {m.kho_rong && m.kho_dai ? <span className="xh-the">{m.kho_rong} × {m.kho_dai}</span> : null}
          <span className="xh-so-thieu">thiếu {so(m.so)}{m.don_vi ? ` ${m.don_vi}` : ""}</span>
        </span>
      ))}
      {mon.length > 0 && d.ve && (
        <span className="xh-mo">về {ngayNgan(d.ve.ngay)}{d.ve.ma_mua ? ` theo ${d.ve.ma_mua}` : ""}</span>
      )}
      {cho && <span className="xh-mo">{cho}</span>}
    </span>
  );
}

export function XlBan({
  dong, tab, cot, keo, coChon, chon, chonId, onChon, onChonTrang, onMo,
}: {
  dong: XlDongBan[];
  tab: XlTab;
  /** Các cột đang hiện, đã xếp thứ tự và đặt bề rộng. */
  cot: CotXl[];
  /** Tay kéo bề rộng ở đầu cột (từ `useCauHinhLuoi`). */
  keo?: (key: string) => ReactNode;
  /** Có quyền Đẩy (xep_lich:approve) — không có thì không có ô tick. */
  coChon: boolean;
  chon: Set<number>;
  chonId: number | null;
  onChon: (d: XlDongBan) => void;
  /** Chọn hoặc bỏ mọi lệnh tick được trên trang (kể cả thành viên cụm ở trang khác). */
  onChonTrang: (chonHet: boolean) => void;
  onMo: (id: number) => void;
}) {
  const choDay = tab === "cho_day";
  const co = coChon && choDay;
  const tickDuoc = dong.filter((d) => d.can_tick);
  const chonHet = coChon && tickDuoc.length > 0 && tickDuoc.every((d) => chon.has(d.lsx_id));
  const minW = cot.reduce((t, c) => t + (c.w ?? 220), co ? 40 : 0);

  const o = (d: XlDongBan, key: string): ReactNode => {
    switch (key) {
      case "ma":
        return (
          <span className="xh-lenh1">
            <button type="button" className="xh-ma" onClick={(e) => { e.stopPropagation(); onMo(d.lsx_id); }}>{d.ma}</button>
            {d.is_rush && <span className="xh-chip xh-chip--gap">Gấp</span>}
          </span>
        );
      case "sp": return <span className="xh-cat" title={d.san_pham}>{d.san_pham}</span>;
      case "kh": return <span className="xh-cat" title={d.khach ?? ""}>{d.khach ?? "—"}</span>;
      case "sl": return <>{so(d.so_luong)}{d.don_vi ? ` ${d.don_vi}` : ""}</>;
      case "han": return <CotHan d={d} />;
      case "vt": {
        const chip = chipVatTu(d);
        return chip ? <span className={`xh-chip xh-chip--${chip.lop}`}><span className="xh-dot" />{chip.chu}</span> : <span className="xh-mo">—</span>;
      }
      case "thieu": return <CotThieu d={d} />;
      case "day": return <>{ngayGioDu(d.luc_day)}</>;
      default: return null;
    }
  };

  return (
    <div className="xh-khung">
      <table className="xh-bang" style={{ minWidth: minW }}>
        <colgroup>
          {co && <col className="c-o" />}
          {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
        </colgroup>
        <thead>
          <tr>
            {co && (
              <th className="xh-o">
                <input type="checkbox" aria-label="Chọn mọi lệnh đẩy được trên trang" title="Chọn mọi lệnh đẩy được trên trang"
                  disabled={tickDuoc.length === 0} checked={chonHet} onChange={(e) => onChonTrang(e.target.checked)} />
              </th>
            )}
            {cot.map((c) => <th key={c.key} className={c.n ? "num" : undefined}>{c.label}{keo?.(c.key)}</th>)}
          </tr>
        </thead>
        <tbody>
          {dong.map((d) => {
            const khoa = choDay && !d.can_tick;
            return (
              <tr key={d.lsx_id}
                className={`${chon.has(d.lsx_id) ? "is-chon" : ""}${chonId === d.lsx_id ? " is-mo" : ""}${khoa ? " is-khoa" : ""}`}
                onClick={() => onMo(d.lsx_id)}>
                {co && (
                  <td className="xh-o" onClick={(e) => e.stopPropagation()}>
                    <input type="checkbox" aria-label={`Chọn ${d.ma}`} checked={chon.has(d.lsx_id)} disabled={!d.can_tick}
                      title={d.can_tick ? undefined : d.ly_do_khong_tick ?? "Chưa đẩy được"} onChange={() => onChon(d)} />
                  </td>
                )}
                {cot.map((c) => <td key={c.key} className={c.n ? "num" : undefined}>{o(d, c.key)}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
