// Danh sách chọn MỘT người, gõ tên hoặc phòng để tìm. Dùng ở hộp Giao và hộp Ghép.
import { useState } from "react";

import { useAuth } from "../../auth/useAuth";
import { khopGanDung } from "../../utils/timGanDung";

export interface NguoiChon {
  id: number;
  ten: string;
  phong?: string | null;
}

export function ChonNguoi({ ds, chon, onChon, trong, dangTai }: {
  /** `null` = chưa có danh sách. */
  ds: NguoiChon[] | null;
  chon: number | null;
  onChon: (id: number) => void;
  /** Câu hiện khi danh sách rỗng. */
  trong: string;
  dangTai: boolean;
}) {
  const { user } = useAuth();
  const [tim, setTim] = useState("");
  const loc = (ds ?? []).filter((n) => khopGanDung(`${n.ten} ${n.phong ?? ""}`, tim));
  return (
    <div className="khsx-giao">
      <input
        type="search"
        className="khsx-giao__tim"
        placeholder="Gõ tên người hoặc phòng"
        aria-label="Tìm người phụ trách"
        value={tim}
        onChange={(e) => setTim(e.target.value)}
        autoFocus
      />
      <div className="khsx-giao__ds" role="radiogroup" aria-label="Người phụ trách">
        {ds === null ? (
          dangTai && <p className="khsx-giao__mu">Đang tải…</p>
        ) : loc.length === 0 ? (
          <p className="khsx-giao__mu">{ds.length === 0 ? trong : "Không có ai khớp chữ đang gõ."}</p>
        ) : (
          loc.map((n) => (
            <label key={n.id} className={`khsx-giao__nguoi${chon === n.id ? " is-chon" : ""}`}>
              <input type="radio" name="nguoi-phu-trach" checked={chon === n.id} onChange={() => onChon(n.id)} />
              <span>{n.id === user?.id ? `${n.ten} (bạn)` : n.ten}</span>
              {n.phong ? <span className="khsx-giao__phong">{n.phong}</span> : null}
            </label>
          ))
        )}
      </div>
    </div>
  );
}
