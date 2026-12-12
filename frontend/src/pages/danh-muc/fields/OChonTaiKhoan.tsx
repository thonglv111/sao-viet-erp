/** Ô chọn một người từ danh sách tài khoản đang hoạt động (ô `tai-khoan` của form danh mục). Gõ để lọc;
 *  không gõ tên tự do. Danh sách lấy ở `<prefix>/nguoi-phu-trach`. */
import { Check } from "lucide-react";
import { useEffect, useState } from "react";

import { authed } from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { OChonMot } from "../../../components/ChonKhachHang";

type Nguoi = { id: number; ten: string };

const boDau = (s: string) =>
  s.normalize("NFD").replace(/\p{Mn}/gu, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();

export function OChonTaiKhoan({ nhan, prefix, value, onChange, onBo, khoa }: {
  nhan: string;
  /** Tiền tố API của danh mục, vd `/api/khuon-be`. */
  prefix: string;
  value: Nguoi | null;
  onChange: (n: Nguoi) => void;
  onBo: () => void;
  khoa?: boolean;
}) {
  return (
    <OChonMot nhan={nhan} trong="Chọn người" value={value ? { name: value.ten } : null} khoa={khoa} gon onBo={onBo}>
      {(dong) => <DsNguoi prefix={prefix} chonId={value?.id ?? null} onChon={(n) => { dong(); onChange(n); }} />}
    </OChonMot>
  );
}

function DsNguoi({ prefix, chonId, onChon }: { prefix: string; chonId: number | null; onChon: (n: Nguoi) => void }) {
  const { token } = useAuth();
  const [ds, setDs] = useState<Nguoi[] | null>(null);
  const [loi, setLoi] = useState(false);
  const [tim, setTim] = useState("");

  useEffect(() => {
    if (!token) return;
    let con = true;
    authed<Nguoi[]>(`${prefix}/nguoi-phu-trach`, token)
      .then((r) => { if (con) setDs(r); })
      .catch(() => { if (con) setLoi(true); });
    return () => { con = false; };
  }, [token, prefix]);

  const k = boDau(tim.trim());
  const loc = (ds ?? []).filter((n) => !k || boDau(n.ten).includes(k));

  return (
    <div className="dkh__ds">
      <input
        autoFocus
        className="dkh__search"
        placeholder="Gõ tên người"
        aria-label="Tìm người"
        value={tim}
        onChange={(e) => setTim(e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== "Enter") return;
          e.preventDefault();
          if (loc.length === 1) onChon(loc[0]);
        }}
      />
      <div role="listbox" aria-label="Người phụ trách">
        {loc.map((n) => (
          <button type="button" key={n.id} role="option" aria-selected={n.id === chonId}
            className={`dkh__opt${n.id === chonId ? " is-sel" : ""}`} onClick={() => onChon(n)}>
            <span><span className="dkh__opt-t">{n.ten}</span></span>
            <Check size={14} className="dkh__ck" aria-hidden="true" />
          </button>
        ))}
      </div>
      {loi ? <div className="dkh__none">Không tải được danh sách người.</div>
        : ds == null ? <div className="dkh__none">Đang tải…</div>
        : loc.length === 0 && <div className="dkh__none">Không tìm thấy người này.</div>}
    </div>
  );
}
