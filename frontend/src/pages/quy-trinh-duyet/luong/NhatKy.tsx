// Tab Nhật ký: bên trái mọi lần đổi cách duyệt của loại (mới nhất trên cùng, gom theo ngày), bên phải bản
// đang chọn, xem riêng hoặc so với bản khác trên cùng một sơ đồ. Theo `flow/log-tab.tsx` và
// `flow/version-pane.tsx` của qt-mold.
import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, X } from "lucide-react";

import { duyetApi, type FlowVersionRow, type LocNhatKy, type LogLine, type NguoiChon, type VersionDetail } from "../../../api/duyet";
import { ChonNgay } from "../../../components/ChonNgay";
import { EmptyState } from "../../../components/EmptyState";
import { Select } from "../../../components/Select";
import {
  diffFlows, mergeFlows, type ChangeOp, type FlowChange, type FlowGraph,
} from "../../../lib/so-do-duyet/index.ts";
import { ChonNguoi } from "../ChonNguoi";
import { Chip, ngayGio, useTai } from "../chung";
import type { NguCanh } from "./BangCauHinh";
import { taoMoTa, type TenGoi } from "./chu";
import { SoDo } from "./SoDo";
import { canSoDo, cauThayDoi, keTheoNhanh } from "./thayDoi";

const DAU: Record<ChangeOp, "them" | "bo" | "doi"> = { add: "them", remove: "bo", change: "doi" };
const TEN_DAU: Record<ChangeOp, string> = { add: "thêm", remove: "bỏ", change: "đổi" };
const THU = ["Chủ nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];
const hai = (n: number) => String(n).padStart(2, "0");
const ngayDay = (d: Date) => `${THU[d.getDay()]}, ${hai(d.getDate())}/${hai(d.getMonth() + 1)}/${d.getFullYear()}`;
const gioPhut = (d: Date) => `${hai(d.getHours())}:${hai(d.getMinutes())}`;
const khong = () => {};

// Bản gốc còn loại "Tham số"; bên mình không ghi nhật ký tham số nên không bày lựa chọn luôn rỗng.
type Loai = "" | "flow" | "active";
const LOAI: [Loai, string][] = [["", "Tất cả"], ["flow", "Bản luồng"], ["active", "Bật tắt"]];
interface Bo { loai: Loai; nguoi: NguoiChon | null; tu: string; den: string }
const BO_TRONG: Bo = { loai: "", nguoi: null, tu: "", den: "" };
/** Chỉ gửi ô đã chọn; máy chủ lọc rồi mới cắt trang. */
const thamSo = (b: Bo): Omit<LocNhatKy, "cursor"> => ({
  ...(b.loai ? { kinds: b.loai } : {}),
  ...(b.nguoi ? { actorId: b.nguoi.id } : {}),
  ...(b.tu ? { from: b.tu } : {}),
  ...(b.den ? { to: b.den } : {}),
});

export function NhatKy({ nc, onDung }: { nc: NguCanh; onDung: () => void }) {
  const { token, loai } = nc;
  const [dong, setDong] = useState<readonly LogLine[] | null>(null);
  const [tiep, setTiep] = useState<string | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangNap, setDangNap] = useState(false);
  const [bo, setBo] = useState<Bo>(BO_TRONG);
  const [ban, setBan] = useState<number | null>(null);
  const [so, setSo] = useState<number | null>(null);
  // Đổi bộ lọc liên tiếp: chỉ nhận câu trả lời của lần hỏi cuối.
  const lan = useRef(0);
  const moSan = useRef(false);

  const nap = (cursor?: string) => {
    const toi = ++lan.current;
    setDangNap(true);
    setLoi(null);
    duyetApi.log(token, loai, cursor, thamSo(bo)).then(
      (trang) => {
        if (toi !== lan.current) return;
        setDong((cu) => (cursor ? [...(cu ?? []), ...trang.data] : trang.data));
        setTiep(trang.meta.nextCursor);
        setDangNap(false);
        // Màn rộng mở sẵn bản đang dùng để khỏi thấy nửa trang trống (chỉ lần mở tab).
        if (!moSan.current) {
          moSan.current = true;
          if (window.innerWidth >= 1024) setBan(trang.data.find((l) => l.kind === "flowVersion")?.version ?? null);
        }
      },
      (e: unknown) => {
        if (toi !== lan.current) return;
        setLoi(e instanceof Error && e.message ? e.message : "Không tải được nhật ký.");
        setDangNap(false);
      },
    );
  };
  useEffect(() => { nap(); }, [token, loai, bo]); // eslint-disable-line react-hooks/exhaustive-deps
  const dangLoc = Object.keys(thamSo(bo)).length > 0;

  if (loi && !dong) return <EmptyState trangThai="loi" loi={loi} onThuLai={() => nap()} />;
  if (!dong) return <EmptyState trangThai="dang-tai" nhanTai="Đang tải nhật ký" />;
  if (!dong.length && !dangLoc && !dangNap) {
    return (
      <EmptyState trangThai="rong" title="Chưa có bản nào được lưu"
        sub="Lịch sử thay đổi hiện ở đây sau khi lưu bản đầu tiên."
        action={<button type="button" className="btn btn--primary" onClick={onDung}>Dựng luồng duyệt</button>} />
    );
  }

  const nhom: { khoa: string; dong: LogLine[] }[] = [];
  for (const l of dong) {
    const khoa = ngayDay(new Date(l.at));
    const cuoi = nhom.at(-1);
    if (cuoi?.khoa === khoa) cuoi.dong.push(l);
    else nhom.push({ khoa, dong: [l] });
  }

  const than = (l: LogLine) => {
    const ai = l.actor?.name ?? "Hệ thống";
    return (
      <>
        <span className="qtl__nk-dau">
          <span>{l.kind === "flowVersion" ? `Bản ${l.version}` : l.active ? "Bật Cần duyệt" : "Tắt Cần duyệt"}</span>
          {l.current && <Chip sac="la">Đang dùng</Chip>}
          <span className="qtl__phu">{gioPhut(new Date(l.at))}</span>
        </span>
        {l.kind === "flowVersion" && (
          l.first ? <span>Bản đầu tiên có {l.steps ?? 0} bước</span>
            : l.changes?.length ? (
              <ul>
                {l.changes.map((c, i) => <li key={i} className={`is-${DAU[c.op]}`}><CauThayDoi c={c} nc={nc} version={l.version!} /></li>)}
                {l.more ? <li className="qtl__phu">và {l.more} thay đổi nữa</li> : null}
              </ul>
            ) : <span className="qtl__phu">Không đổi gì trên sơ đồ</span>
        )}
        <span className="qtl__phu">{ai}</span>
      </>
    );
  };

  return (
    <div className={`qtl__nk${ban ? " co-ban" : ""}`}>
      <aside aria-label="Các lần thay đổi">
        <div className="qtl__nk-bo">
          <div className="qtl__nk-loc" role="group" aria-label="Loại thay đổi">
            {LOAI.map(([id, ten]) => (
              <button key={id} type="button" className={`seg${bo.loai === id ? " is-on" : ""}`} aria-pressed={bo.loai === id}
                onClick={() => setBo((cu) => ({ ...cu, loai: id }))}>{ten}</button>
            ))}
          </div>
          <ChonNguoi token={token} nhan="Người thay đổi" goiY="Người thay đổi" value={bo.nguoi}
            onChange={(n) => setBo((cu) => ({ ...cu, nguoi: n }))} />
          <div className="qtl__nk-ky">
            <ChonNgay aria-label="Từ ngày" placeholder="Từ ngày" value={bo.tu} max={bo.den || undefined}
              onChange={(v) => setBo((cu) => ({ ...cu, tu: v }))} />
            <ChonNgay aria-label="Đến ngày" placeholder="Đến ngày" value={bo.den} min={bo.tu || undefined}
              onChange={(v) => setBo((cu) => ({ ...cu, den: v }))} />
          </div>
          {dangLoc && <button type="button" className="qtl__nk-xoa" onClick={() => setBo(BO_TRONG)}>Xóa lọc</button>}
        </div>
        <div className="qtl__nk-ds" aria-busy={dangNap}>
          {!dong.length && !dangNap && <p className="qtl__phu qtl__nk-trong">Không có thay đổi nào khớp bộ lọc.</p>}
          {nhom.map((n) => (
            <section key={n.khoa} aria-label={n.khoa}>
              <h3>{n.khoa}</h3>
              {n.dong.map((l) => (l.kind === "flowVersion" ? (
                <button key={l.id} type="button" className={`qtl__nk-dong${ban === l.version ? " is-chon" : ""}`}
                  aria-pressed={ban === l.version} onClick={() => { setBan(l.version!); setSo(null); }}>
                  {than(l)}
                </button>
              ) : <div key={l.id} className="qtl__nk-dong">{than(l)}</div>))}
            </section>
          ))}
          {loi && <p className="qtl__loi-o">{loi}</p>}
          {tiep && (
            <button type="button" className="btn btn--secondary" disabled={dangNap} onClick={() => nap(tiep)}>
              {dangNap ? "Đang tải…" : "Tải thêm"}
            </button>
          )}
        </div>
      </aside>
      <div className="qtl__nk-ban">
        {ban
          ? <Ban key={ban} nc={nc} version={ban} soVoi={so} onSo={setSo} onDong={() => setBan(null)} />
          : <p className="qtl__phu qtl__nk-trong">Chọn một bản ở bên trái để xem.</p>}
      </div>
    </div>
  );
}

/** Một câu thay đổi; thêm hay bỏ cả chỗ rẽ thì kể từng nhánh một dòng (cần sơ đồ của bản còn chỗ rẽ đó). */
function CauThayDoi({ c, nc, version, graph }: { c: FlowChange; nc: NguCanh; version: number; graph?: FlowGraph }) {
  const can = c.op === "remove" ? version - 1 : version;
  const tai = useTai<VersionDetail>(!graph && canSoDo(c) ? `ban:${nc.loai}:${can}` : null,
    () => duyetApi.version(nc.token, nc.loai, can));
  const ke = keTheoNhanh(c, graph ?? tai.data?.graph, nc.truong, nc.ten);
  if (!ke) return <>{cauThayDoi(c, nc.truong, nc.ket)}</>;
  return (
    <>
      {ke.dau}
      {ke.nhanh.map((n) => <span key={n} className="qtl__nk-nhanh">{n}</span>)}
    </>
  );
}

function Ban({ nc, version, soVoi, onSo, onDong }: {
  nc: NguCanh;
  version: number;
  /** Bản đang so cùng; null = chỉ xem. */
  soVoi: number | null;
  onSo: (v: number | null) => void;
  onDong: () => void;
}) {
  const { token, loai } = nc;
  const ds = useTai<FlowVersionRow[]>(`ds-ban:${loai}`, () => duyetApi.versions(token, loai));
  const nay = useTai<VersionDetail>(`ban:${loai}:${version}`, () => duyetApi.version(token, loai, version));
  const kia = useTai<VersionDetail>(soVoi ? `ban:${loai}:${soVoi}` : null, () => duyetApi.version(token, loai, soVoi!));
  const khac = (ds.data ?? []).filter((b) => b.version !== version);
  const truoc = khac.find((b) => b.version < version)?.version ?? khac[0]?.version ?? null;
  const dangSo = soVoi !== null;

  const cap = useMemo(() => {
    const a = nay.data;
    const b = dangSo ? kia.data : undefined;
    if (!a || !b) return null;
    const [cu, moi] = a.version < b.version ? [a, b] : [b, a];
    if (!cu.graph || !moi.graph) return null;
    return { gop: mergeFlows(cu.graph, moi.graph), doi: diffFlows(cu.graph, moi.graph) };
  }, [nay.data, kia.data, dangSo]);
  const dauSo = useMemo(() => {
    const ra = new Map<string, "them" | "bo" | "doi">();
    if (!cap) return ra;
    for (const id of cap.gop.added) ra.set(id, "them");
    for (const id of cap.gop.removed) ra.set(id, "bo");
    for (const id of Object.keys(cap.gop.changed)) ra.set(id, "doi");
    for (const [id, op] of Object.entries(cap.gop.branches)) ra.set(id, DAU[op]);
    return ra;
  }, [cap]);

  const graph: FlowGraph | null = cap?.gop.graph ?? nay.data?.graph ?? null;
  // Bản cũ có thể trỏ tới người hay phòng nay không còn trong danh sách: dùng tên máy chủ gửi kèm.
  const ten = useMemo<TenGoi>(() => ({
    ...nc.ten,
    nguoi: (id) => nay.data?.refs.users[id] ?? kia.data?.refs.users[id] ?? nc.ten.nguoi(id),
    phong: (id) => nay.data?.refs.units[id] ?? kia.data?.refs.units[id] ?? nc.ten.phong(id),
  }), [nc.ten, nay.data, kia.data]);

  const [chon, setChon] = useState<string | null>(null);
  const khung = useRef<HTMLDivElement>(null);
  const tim = (c: FlowChange) => {
    const id = c.what === "branch" && c.branch ? `${c.node}:${c.branch}` : c.node;
    setChon(id);
    khung.current?.querySelector(`[data-nut="${id}"]`)?.scrollIntoView({ block: "center", inline: "center" });
  };
  const san = Boolean(graph) && (!dangSo || Boolean(cap));
  const boCu = Boolean(nay.data && !nay.data.graph) || Boolean(dangSo && kia.data && !kia.data.graph);

  return (
    <section className="qtl__ban" aria-label={`Bản ${version}`}>
      <header>
        <div className="qtl__ban-dau">
          <button type="button" className="qtl__nut-icon qtl__ban-lui" aria-label="Về nhật ký" onClick={onDong}><ArrowLeft size={18} /></button>
          <h2>Bản {version}{dangSo ? " so với" : ""}</h2>
          {dangSo && (
            <Select portal ariaLabel="So với bản" value={String(soVoi)} onChange={(v) => onSo(Number(v))}
              options={khac.map((b) => ({ value: String(b.version), label: `Bản ${b.version}` }))} />
          )}
          <button type="button" className="qtl__nut-icon qtl__ban-dong" aria-label="Đóng" onClick={onDong}><X size={18} /></button>
        </div>
        {nay.data && (
          <p className="qtl__phu">
            {nay.data.savedByName ?? "Hệ thống"} lưu lúc {ngayGio(nay.data.savedAt)}.{" "}
            {nay.data.usedTo ? `Đã dùng từ ${ngayGio(nay.data.usedFrom)} đến ${ngayGio(nay.data.usedTo)}` : "Đang dùng"}
          </p>
        )}
        {truoc !== null && (
          <div className="qtl__nk-loc" role="group" aria-label="Cách xem">
            <button type="button" className={`seg${dangSo ? "" : " is-on"}`} aria-pressed={!dangSo} onClick={() => onSo(null)}>Xem bản này</button>
            <button type="button" className={`seg${dangSo ? " is-on" : ""}`} aria-pressed={dangSo}
              onClick={() => onSo(soVoi ?? truoc)}>So với bản {soVoi ?? truoc}</button>
          </div>
        )}
      </header>
      {nay.loi || kia.loi ? <EmptyState trangThai="loi" loi={nay.loi ?? kia.loi!} onThuLai={() => { nay.nap(); kia.nap(); }} />
        : boCu ? <p className="qtl__phu qtl__nk-trong">Bản này được lưu theo kiểu cũ nên không vẽ được sơ đồ.</p>
        : !san ? <EmptyState trangThai="dang-tai" nhanTai="Đang tải bản" />
          : (
            <>
              {cap && (
                <div className="qtl__ban-doi">
                  <p>
                    {(["add", "remove", "change"] as const).map((op) => {
                      const n = cap.doi.filter((c) => c.op === op).length;
                      return n ? <span key={op} className={`is-${DAU[op]}`}>{n} chỗ {TEN_DAU[op]}</span> : null;
                    })}
                  </p>
                  {cap.doi.length ? (
                    <ul>
                      {cap.doi.map((c, i) => (
                        <li key={i} className={`is-${DAU[c.op]}`}>
                          <button type="button" onClick={() => tim(c)}><CauThayDoi c={c} nc={nc} version={version} graph={cap.gop.graph} /></button>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="qtl__phu">Hai bản giống nhau.</p>}
                </div>
              )}
              <div ref={khung} className="qtl__ban-so">
                <SoDo graph={graph!} issues={[]} moTa={taoMoTa(graph!, nc.truong, ten, nc.giu, nc.ket)} chon={chon}
                  sua={KHONG_SUA} dau={cap ? dauSo : undefined} tuChoiCua={null}
                  zoom={window.innerWidth >= 1024 ? 0.9 : 0.7} chiXem onChon={setChon} onRe={khong} />
              </div>
            </>
          )}
    </section>
  );
}

const KHONG_SUA: ReadonlySet<string> = new Set();