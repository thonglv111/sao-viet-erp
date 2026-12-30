// "Người làm": ai đang cầm việc và danh sách để chọn, theo `assignee.tsx` của qt-mold. Người ít việc nhất
// đứng đầu; người vừa trả lại được ghi rõ. Dùng ở ngăn việc và ở ô "Người làm" của bảng Việc phòng.
import { useState } from "react";
import { ChevronDown, CornerDownRight } from "lucide-react";

import type { NguoiViec } from "../../api/viecDuocGiao";
import { AnhNguoi } from "../duyet/ChuoiNguoi";
import { PopoverO } from "../PopoverO";
import "./ngan-viec.css";

export type UngVien = NguoiViec & { open: number; role?: "head" | "dispatcher" | "member" };

const VAI = { head: "Trưởng phòng", dispatcher: "Điều phối viên", member: "Nhân viên" } as const;

/** Ít việc đứng trước; người vừa trả lại xuống cuối. */
export const xepNguoi = (ds: readonly UngVien[], traId: number | null) =>
  [...ds].sort((a, b) => Number(a.id === traId) - Number(b.id === traId) || a.open - b.open);

const anh = (n: NguoiViec) => <AnhNguoi nguoi={{ id: String(n.id), name: n.name }} />;

/** Danh sách người để chọn, dùng trong hộp của ô chọn và của menu "Giao cho". */
export function DanhSachNguoi({ nguoi, dang, traId, tuLam, tach, onChon }: {
  nguoi: readonly UngVien[];
  dang: number | null;
  traId: number | null;
  /** Có thì cuối danh sách có "Tôi tự làm". */
  tuLam?: () => void;
  /** Có thì cuối danh sách có "Chia theo từng món". */
  tach?: () => void;
  onChon: (n: UngVien) => void;
}) {
  const ds = xepNguoi(nguoi, traId);
  return (
    <ul className="nv-ds">
      {ds.map((n, i) => {
        const vuaTra = n.id === traId;
        const ghi = vuaTra ? "Vừa trả lại việc này" : i === 0 ? "Ít việc nhất" : n.role ? VAI[n.role] : "";
        return (
          <li key={n.id}>
            <button type="button" className={dang === n.id ? "on" : undefined} aria-pressed={dang === n.id}
              onClick={() => onChon(n)}>
              {anh(n)}
              <span className="nv-ds__ai">
                <span>{n.name}</span>
                {ghi && <span className={vuaTra ? "nv-ds__tra" : "nv-mu"}>{ghi}</span>}
              </span>
              <span className="nv-mu">{n.open ? `${n.open} việc` : "rảnh"}</span>
            </button>
          </li>
        );
      })}
      {!ds.length && !tuLam && <li className="nv-mu nv-ds__het">Vai này chưa có người.</li>}
      {(tuLam || tach) && (
        <li className="nv-ds__toi">
          {tuLam && <button type="button" onClick={tuLam}>Tôi tự làm</button>}
          {tach && (
            <button type="button" onClick={tach}>
              <CornerDownRight size={16} aria-hidden="true" />Chia theo từng món
            </button>
          )}
        </li>
      )}
    </ul>
  );
}

export function ChonNguoi({ nguoi, dang, traId, tuLam, tach, khoa, onChon, gon }: {
  /** `null` = đang tải. */
  nguoi: readonly UngVien[] | null;
  dang: NguoiViec | null;
  traId: number | null;
  tuLam?: () => void;
  tach?: () => void;
  khoa: boolean;
  onChon: (n: UngVien) => void;
  /** Ô trong bảng: không viền khi đã có người, viền vàng khi chưa. */
  gon?: boolean;
}) {
  const [neo, setNeo] = useState<HTMLElement | null>(null);
  const dong = (lam: () => void) => () => { setNeo(null); lam(); };
  return (
    <span className="nv-chon-bao" onClick={(e) => e.stopPropagation()}>
      <button type="button" className={`nv-chon${gon ? " nv-chon--o" : ""}${dang ? "" : " is-trong"}`}
        disabled={khoa || !nguoi} aria-label="Người làm" aria-haspopup="dialog" aria-expanded={!!neo}
        onClick={(e) => setNeo(neo ? null : e.currentTarget)}>
        {dang && anh(dang)}
        <span className="nv-chon__ten">{dang?.name ?? (nguoi ? "Chọn người" : "Đang tải")}</span>
        <ChevronDown size={16} aria-hidden="true" />
      </button>
      {neo && (
        <PopoverO anchor={neo} label="Chọn người làm" width={320} onDong={() => setNeo(null)}>
          <DanhSachNguoi nguoi={nguoi ?? []} dang={dang?.id ?? null} traId={traId}
            tuLam={tuLam && dong(tuLam)} tach={tach && dong(tach)}
            onChon={(n) => { setNeo(null); onChon(n); }} />
        </PopoverO>
      )}
    </span>
  );
}
