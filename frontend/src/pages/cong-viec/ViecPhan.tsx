// Ô và hộp dùng chung cho "Việc của tôi" và "Việc phòng", theo `work/shared.tsx` và `work/filter.tsx` của qt-mold.
import { useState, type ReactNode } from "react";
import { ListFilter, MoreHorizontal } from "lucide-react";

import type { TheViec } from "../../api/phanViec";
import { useTat } from "../../auth/permissions";
import type { NavParams } from "../../components/AppShell";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { AnhNguoi } from "../../components/duyet/ChuoiNguoi";
import { moDeLam, moNguon, TEN_NGUON } from "../../components/phan-viec/lamViec";
import { HINH_KHAC, HINH_KHAU } from "../../components/phan-viec/NganViecGiao";
import { PopoverO } from "../../components/PopoverO";
import { chuHang, chuHan, chuLuc, chuNut, chuThieuQuyen, moDich, tenBen, tenNguoiGon } from "./viecChu";

export type MoMan = (nav: string, params?: NavParams) => void;

export function BieuTuongViec({ buoc }: { buoc: string }) {
  const { hinh: I, sac } = HINH_KHAU[buoc] ?? HINH_KHAC;
  return <span className="vc-hinh" data-sac={sac} aria-hidden="true"><I size={18} /></span>;
}

/** Tên khâu, dưới là bên liên quan; bấm mở ngăn chi tiết. */
export function OViec({ v, onMo, phu }: { v: TheViec; onMo?: () => void; phu?: ReactNode }) {
  return (
    <span className="vc-viec">
      <BieuTuongViec buoc={v.step} />
      <span className="vc-viec__chu">
        {onMo
          ? <button type="button" className="vc-viec__ten" onClick={(e) => { e.stopPropagation(); onMo(); }}>{v.title}</button>
          : <span className="vc-viec__ten">{v.title}</span>}
        {v.summary.party && <span className="vc-mu vc-cat" title={v.summary.party}>{tenBen(v.summary.party)}</span>}
        {phu}
      </span>
    </span>
  );
}

export function GhiTraLai({ v }: { v: TheViec }) {
  if (!v.note || v.status !== "queued" && v.status !== "assigned") return null;
  return (
    <span className="vc-tra">
      {v.returnedBy ? `${tenNguoiGon(v.returnedBy.name)} trả lại: ` : "Trả lại: "}{v.note}
    </span>
  );
}

export function OHang({ v, kemGhi }: { v: TheViec; kemGhi?: boolean }) {
  const h = chuHang(v);
  // "Còn gửi duyệt <số đơn>": số đơn đi liền một khối.
  const so = v.summary.toSubmit ? v.summary.drafts[0]?.number : undefined;
  const [truoc, sau] = so ? h.sl.split(so) : [h.sl, ""];
  return (
    <span className="vc-hang">
      {h.ten && <span className="vc-cat2">{h.ten}</span>}
      {(h.sl || h.da) && (
        <span className="vc-hang__so vc-mu">
          {h.sl && <span>{truoc}{so && <span className="vc-so">{so}</span>}{sau}</span>}
          {h.da && <span>{h.da}</span>}
          {h.con && <span>{h.con}</span>}
        </span>
      )}
      {kemGhi && <GhiTraLai v={v} />}
    </span>
  );
}

export function ONguon({ v, onMo }: { v: TheViec; onMo: MoMan }) {
  const mo = moNguon(v.source);
  if (!v.source.number) return null;
  // "DMH-… đợt 2": ô hẹp thì "đợt 2" xuống dòng, mã không gãy ở dấu gạch và không mất chữ nào.
  const [, ma, dot] = /^(.*?)(?: (đợt \d+))?$/.exec(v.source.number)!;
  const chu = <><span>{ma}</span>{dot && <> <span>{dot}</span></>}</>;
  return mo ? (
    <button type="button" className="cv-ma vc-nguon" onClick={(e) => { e.stopPropagation(); onMo(mo.nav, mo.params); }}>
      {chu}
    </button>
  ) : <span className="vc-nguon">{chu}</span>;
}

export function ONguoiGiao({ v, bayGio }: { v: TheViec; bayGio: number }) {
  const n = v.assignedBy;
  if (!n) return <span className="vc-mu">Máy giao</span>;
  return (
    <span className="cv-gui" title={n.name}>
      <AnhNguoi nguoi={{ id: String(n.id), name: n.name }} />
      <span className="vc-giao">
        <span className="vc-cat">{tenNguoiGon(n.name)}</span>
        <span className="vc-mu">{chuLuc(v.assignedAt, bayGio)}</span>
      </span>
    </span>
  );
}

export function OHan({ v, xong, bayGio }: { v: TheViec; xong?: boolean; bayGio: number }) {
  if (xong) return <span>{chuLuc(v.doneAt ?? v.updatedAt, bayGio)}</span>;
  const h = chuHan(v.due, bayGio);
  return <span className={h.tre ? "vc-tre" : v.due ? undefined : "vc-mu"}>{h.chu}</span>;
}

/** Nút làm của khâu: mở màn lập (điền sẵn nếu có), hay "Mở" khi đã xong. */
export function NutLam({ v, xong, onMo }: { v: TheViec; xong?: boolean; onMo: MoMan }) {
  if (xong) {
    const d = moDich(v);
    return d && v.status === "done" ? (
      <button type="button" className="btn btn--secondary vc-nut" onClick={(e) => { e.stopPropagation(); onMo(d.nav, d.params); }}>
        Mở
      </button>
    ) : <span className="vc-mu">{v.status === "cancelled" ? "Đã hủy" : ""}</span>;
  }
  if (!v.canMake) return <span className="vc-mu vc-khongquyen">{chuThieuQuyen(v.missing)}</span>;
  const d = moDeLam(v.step, v.source);
  if (!d) return null;
  return (
    <button type="button" className="btn cv-duyet vc-nut"
      onClick={(e) => {
        e.stopPropagation();
        onMo(d.nav, d.params.deLam ? { ...d.params, workItem: v.id } : d.params);
      }}>
      {chuNut(v)}
    </button>
  );
}

export interface MucMenu {
  key: string;
  chu: string;
  lam: (neo: HTMLElement) => void;
}

export function MenuBa({ ten, muc }: { ten: string; muc: (MucMenu | false | null)[] }) {
  const [neo, setNeo] = useState<HTMLElement | null>(null);
  const ds = muc.filter(Boolean) as MucMenu[];
  return (
    <span onClick={(e) => e.stopPropagation()}>
      <button type="button" className="cv-ba" aria-label={`Thêm thao tác ${ten}`} aria-haspopup="menu"
        onClick={(e) => setNeo(neo ? null : e.currentTarget)}>
        <MoreHorizontal size={16} aria-hidden="true" />
      </button>
      {neo && (
        <PopoverO anchor={neo} role="menu" label="Thao tác" width={220} onDong={() => setNeo(null)}>
          {ds.map((m) => (
            <button key={m.key} type="button" role="menuitem" className="popo__item"
              onClick={() => { setNeo(null); m.lam(neo); }}>
              {m.chu}
            </button>
          ))}
        </PopoverO>
      )}
    </span>
  );
}

export const mucNguon = (v: TheViec, onMo: MoMan): MucMenu | null => {
  const mo = moNguon(v.source);
  return mo && {
    key: "nguon", chu: `Mở ${(TEN_NGUON[v.source.type] ?? "chứng từ").toLocaleLowerCase("vi")}`,
    lam: () => onMo(mo.nav, mo.params),
  };
};

export function HopTraViec({ mo, ban, onDong, onGui }: {
  mo: boolean;
  ban: boolean;
  onDong: () => void;
  onGui: (lyDo: string) => void;
}) {
  const chiaViec = !useTat()("chia_viec");
  const [lyDo, setLyDo] = useState("");
  const dong = () => { setLyDo(""); onDong(); };
  return (
    <ConfirmDialog open={mo} title="Trả lại việc" message={chiaViec ? "Việc quay về người chia kèm lý do." : "Việc quay về hàng chờ của vai kèm lý do."}
      confirmLabel="Trả lại" cancelLabel="Thôi" tieuDeNhe busy={ban} confirmDisabled={!lyDo.trim()}
      closeOnBackdrop={false} onCancel={dong}
      onConfirm={() => { onGui(lyDo.trim()); setLyDo(""); }}>
      <label className="nv-o">
        <span>Lý do trả lại (bắt buộc)</span>
        <textarea autoFocus rows={3} maxLength={500} value={lyDo} onChange={(e) => setLyDo(e.target.value)} />
      </label>
    </ConfirmDialog>
  );
}

export interface LocViecGiaTri {
  q: string;
  khau: string[];
  quaHan: boolean;
}

export const KHONG_LOC: LocViecGiaTri = { q: "", khau: [], quaHan: false };
export const coLoc = (l: LocViecGiaTri) => !!(l.q.trim() || l.khau.length || l.quaHan);

/** Nút phễu: chữ, loại việc, chỉ việc trễ hạn. */
export function LocViec({ giaTri, loai, onDoi }: {
  giaTri: LocViecGiaTri;
  loai: { step: string; title: string }[];
  onDoi: (g: LocViecGiaTri) => void;
}) {
  const [neo, setNeo] = useState<HTMLElement | null>(null);
  return (
    <>
      <button type="button" className={`vc-pheu${coLoc(giaTri) ? " on" : ""}`} aria-label="Lọc" title="Lọc"
        aria-haspopup="dialog" aria-expanded={!!neo} onClick={(e) => setNeo(neo ? null : e.currentTarget)}>
        <ListFilter size={16} aria-hidden="true" />
      </button>
      {neo && (
        <PopoverO anchor={neo} label="Lọc việc" width={288} onDong={() => setNeo(null)}>
          <div className="vc-loc">
            <input type="search" className="vc-loc__o" value={giaTri.q} placeholder="Tìm theo hàng, khách, số chứng từ"
              aria-label="Tìm theo hàng, khách, số chứng từ" onChange={(e) => onDoi({ ...giaTri, q: e.target.value })} />
            {loai.length > 1 && (
              <fieldset className="vc-loc__nhom">
                <legend className="vc-mu">Loại việc</legend>
                {loai.map((k) => (
                  <label key={k.step} className="vc-loc__dong">
                    <input type="checkbox" checked={giaTri.khau.includes(k.step)}
                      onChange={(e) => onDoi({
                        ...giaTri,
                        khau: e.target.checked ? [...giaTri.khau, k.step] : giaTri.khau.filter((x) => x !== k.step),
                      })} />
                    {k.title}
                  </label>
                ))}
              </fieldset>
            )}
            <label className="vc-loc__dong">
              <input type="checkbox" checked={giaTri.quaHan} onChange={(e) => onDoi({ ...giaTri, quaHan: e.target.checked })} />
              Chỉ việc trễ hạn
            </label>
            {coLoc(giaTri) && (
              <button type="button" className="btn btn--secondary" onClick={() => onDoi(KHONG_LOC)}>Bỏ lọc</button>
            )}
          </div>
        </PopoverO>
      )}
    </>
  );
}
