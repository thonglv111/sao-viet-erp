// Tab Trạng thái (chỉ đọc): sơ đồ trạng thái của loại chứng từ bên trái, từng trạng thái đi tiếp đâu bên
// phải. Theo `flow/states-tab.tsx` của qt-mold; phần mềm mình không có tham số hay việc tự làm theo trạng
// thái nên cột phải chỉ có chip, người duyệt và các bước đi tiếp. Sơ đồ vẽ bằng SVG, không thư viện.
import { useCallback, useMemo, useRef, useState } from "react";

import { duyetApi, type ThieuNguoiDuyet, type TrangThaiLoai } from "../../../api/duyet";
import { EmptyState } from "../../../components/EmptyState";
import { Chip, useTai } from "../chung";
import { CAO, RONG, thanhNet, xepTrangThai } from "./xepTrangThai";
import { sacTrangThai } from "./chu";

export function TrangThai({ token, loai, thieu = [], onLuong }: {
  token: string; loai: string; thieu?: readonly ThieuNguoiDuyet[]; onLuong: () => void;
}) {
  const tai = useTai<TrangThaiLoai>(`trang-thai:${loai}`, () => duyetApi.states(token, loai));
  const [sang, setSang] = useState<string | null>(null);
  const khoi = useRef(new Map<string, HTMLElement>());
  const so = useMemo(() => (tai.data?.states.length ? xepTrangThai(tai.data) : null), [tai.data]);

  // Thu sơ đồ cho vừa bề ngang, không dưới 70% (hẹp hơn nữa thì cuộn).
  const [ti, setTi] = useState(1);
  const theo = useRef<ResizeObserver | null>(null);
  const rong = so?.rong ?? 0;
  const khung = useCallback((k: HTMLElement | null) => {
    theo.current?.disconnect();
    if (!k || !rong || typeof ResizeObserver === "undefined") return;
    theo.current = new ResizeObserver(() => setTi(Math.max(0.7, Math.min(1, (k.clientWidth - 24) / rong))));
    theo.current.observe(k);
  }, [rong]);

  if (tai.loi) return <EmptyState trangThai="loi" loi={tai.loi} onThuLai={tai.nap} />;
  const d = tai.data;
  if (!d || !so) {
    return d
      ? <EmptyState trangThai="rong" title="Loại này chưa khai trạng thái" />
      : <EmptyState trangThai="dang-tai" nhanTai="Đang tải trạng thái" />;
  }
  const tenCua = (k: string) => d.states.find((s) => s.key === k)?.label ?? k;
  const chon = (k: string) => {
    setSang(k);
    khoi.current.get(k)?.scrollIntoView({ block: "nearest" });
  };
  return (
    <div className="qtl__hai">
      <section ref={khung} className="qtl__tt-so" aria-label="Sơ đồ trạng thái">
        <div style={{ width: so.rong * ti, height: so.cao * ti, margin: "0 auto" }}>
        <div className="qtl__tt-to" style={{ width: so.rong, height: so.cao, transform: `scale(${ti})` }}>
          <svg width={so.rong} height={so.cao} className="qtl__net" aria-hidden="true">
            <defs>
              <marker id="qtl-tt-mui" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto">
                <path d="M0 0L10 5L0 10z" className="qtl__tt-mui" />
              </marker>
            </defs>
            {so.ve.map((c) => (
              <path key={`${c.tu}>${c.den}`} d={thanhNet(c.diem)} fill="none" markerEnd="url(#qtl-tt-mui)"
                className={`qtl__duong${sang ? (c.tu === sang ? " is-sang" : " is-mo") : ""}`} />
            ))}
          </svg>
          {so.ve.map((c) => (
            <span key={`${c.tu}>${c.den}`} className={`qtl__tt-chu${sang && c.tu !== sang ? " is-mo" : ""}`}
              style={{ left: c.nhan.x, top: c.nhan.y }}>{c.chu}</span>
          ))}
          {d.states.map((s) => {
            const o = so.cho.get(s.key)!;
            return (
              <button key={s.key} type="button" aria-pressed={sang === s.key}
                className={`qtl__tt-o qtd__chip--${sacTrangThai(s.tone)}${sang === s.key ? " is-chon" : ""}`}
                style={{ left: o.x - RONG / 2, top: o.y, width: RONG, height: CAO }} onClick={() => chon(s.key)}>
                {s.label}
              </button>
            );
          })}
        </div>
        </div>
      </section>
      <section className="qtl__tt-cot" aria-label="Theo trạng thái">
        <h2>Theo trạng thái</h2>
        {thieu.map((n) => (
          <p key={n.node} className={`qtl__nhac${n.skip ? " is-bo-qua" : ""}`}>{`Bước ${n.title}: ${n.message}`}</p>
        ))}
        {d.states.map((s) => {
          const tiep = d.moves.filter((m) => m.from === s.key);
          return (
            <article key={s.key} className={sang === s.key ? "is-chon" : undefined} onClick={() => setSang(s.key)}
              ref={(e) => { if (e) khoi.current.set(s.key, e); else khoi.current.delete(s.key); }}>
              <header>
                <Chip sac={sacTrangThai(s.tone)} cham>{s.label}</Chip>
                {s.key === d.cho_duyet && (
                  <button type="button" className="qtl__link" onClick={onLuong}>Ai duyệt: xem Luồng duyệt</button>
                )}
              </header>
              {tiep.length ? (
                <ul>
                  {tiep.map((m) => <li key={`${m.to}:${m.label}`}>{m.label} sang {tenCua(m.to)}</li>)}
                </ul>
              ) : <p className="qtl__phu">Trạng thái cuối</p>}
            </article>
          );
        })}
      </section>
    </div>
  );
}
