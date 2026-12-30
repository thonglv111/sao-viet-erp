/** Ô chọn nhà cung cấp của ngăn ghi hóa đơn mua, trình bày như ô chọn khách của Hóa đơn bán (`OChonMot`):
 *  bấm mở danh sách, gõ tên, mã hoặc mã số thuế rồi chọn bằng chuột hoặc mũi tên và Enter; Esc gập danh sách.
 *  Khoá khi sửa hóa đơn vì máy chủ không cho đổi nhà cung cấp. */
import { Building2, Check } from "lucide-react";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { api, type SupplierRow } from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { OChonMot } from "../../../components/ChonKhachHang";

export type NccDaChon = { id: number; name: string; code?: string | null };

export function ChonNcc({ value, onChange, khoa }: {
  value: NccDaChon | null;
  onChange: (n: NccDaChon) => void;
  khoa?: boolean;
}) {
  // Khoá thì là thông tin để đọc: không nút, không mũi tên.
  if (khoa && value) {
    return (
      <div className="dkh dkh--sua dkh--mot">
        <div className="dkh__o">
          <div className="dkh__k"><Building2 size={13} aria-hidden="true" />Nhà cung cấp</div>
          <div className="dkh__v">{value.name}</div>
          {value.code && <div className="dkh__s dkh__s--manh"><span>{value.code}</span></div>}
        </div>
      </div>
    );
  }
  return (
    <OChonMot nhan="Nhà cung cấp" trong="Chọn nhà cung cấp" value={value} khoa={khoa}>
      {(dong) => (
        <DsTimNcc
          chonId={value?.id ?? null}
          onChon={(n) => {
            dong();
            if (n.id !== value?.id) onChange({ id: n.id, name: n.name, code: n.code });
          }}
        />
      )}
    </OChonMot>
  );
}

function DsTimNcc({ chonId, onChon }: { chonId: number | null; onChon: (n: SupplierRow) => void }) {
  const { token } = useAuth();
  const idDs = useId();
  const [q, setQ] = useState("");
  const [kq, setKq] = useState<SupplierRow[] | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  /** Dòng đang tô bằng phím; -1 = chưa tô dòng nào. */
  const [tro, setTro] = useState(-1);
  const dsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!token) return;
    let conHieuLuc = true;
    const h = window.setTimeout(() => {
      api.suppliers.list(token, { q: q.trim() || undefined, status: "active", size: 20 })
        .then((r) => {
          if (!conHieuLuc) return;
          setKq(r.items);
          setLoi(null);
          setTro(-1);
        })
        .catch(() => conHieuLuc && setLoi("Không tải được danh sách nhà cung cấp."));
    }, q ? 300 : 0);
    return () => {
      conHieuLuc = false;
      window.clearTimeout(h);
    };
  }, [token, q]);

  useEffect(() => {
    if (tro < 0) return;
    dsRef.current?.querySelector<HTMLElement>(`[data-tro="${tro}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [tro]);

  function phim(e: KeyboardEvent<HTMLInputElement>) {
    const dem = kq?.length ?? 0;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (dem === 0) return;
      e.preventDefault();
      setTro((t) => (e.key === "ArrowDown" ? (t + 1) % dem : t <= 0 ? dem - 1 : t - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (tro >= 0 && kq?.[tro]) onChon(kq[tro]);
    }
  }

  return (
    <div ref={dsRef} className="dkh__ds">
      <input autoFocus className="dkh__search" placeholder="Gõ tên, mã hoặc mã số thuế" aria-label="Tìm nhà cung cấp"
        role="combobox" aria-expanded={!!kq && kq.length > 0} aria-controls={idDs} aria-autocomplete="list"
        aria-activedescendant={tro >= 0 && kq?.[tro] ? `${idDs}-${tro}` : undefined}
        value={q} onKeyDown={phim} onChange={(e) => setQ(e.target.value)} />
      <div id={idDs} role="listbox" aria-label="Nhà cung cấp">
        {(kq ?? []).map((n, i) => (
          <button type="button" key={n.id} id={`${idDs}-${i}`} role="option" tabIndex={-1} data-tro={i}
            aria-selected={n.id === chonId}
            className={`dkh__opt${n.id === chonId ? " is-sel" : ""}${i === tro ? " is-tro" : ""}`}
            onMouseEnter={() => setTro(i)} onClick={() => onChon(n)}>
            <span>
              <span className="dkh__opt-t">{n.name}</span>
              <span className="dkh__opt-d">
                {n.code && <span className="dkh__tag">{n.code}</span>}
                {n.tax_code && <span>MST {n.tax_code}</span>}
              </span>
            </span>
            <Check size={14} className="dkh__ck" aria-hidden="true" />
          </button>
        ))}
      </div>
      {loi && <div className="dkh__none" role="alert">{loi}</div>}
      {kq && kq.length === 0 && <div className="dkh__none">Không tìm thấy nhà cung cấp nào.</div>}
    </div>
  );
}
