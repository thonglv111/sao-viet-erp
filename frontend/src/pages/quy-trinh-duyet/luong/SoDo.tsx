// Sơ đồ luồng: thẻ HTML đặt tuyệt đối trên một lớp SVG vẽ đường, vị trí lấy từ `layoutFlow`. Không thư
// viện đồ thị. Chuyển từ `flow/canvas.tsx` của qt-mold.
import { Fragment, useMemo, useRef, useSyncExternalStore, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import type { ThieuNguoiDuyet } from "../../../api/duyet";
import { AlertCircle, ArrowRight, CheckCircle2, GitBranch, Plus, Send, Split, UserCheck, XCircle } from "lucide-react";

import {
  indexNodes, layoutFlow, locate, placeKey,
  type FlowGraph, type FlowIssue, type Layout, type Place, type PlacedNode,
} from "../../../lib/so-do-duyet/index.ts";
import type { MoTa } from "./chu";
import { NHANH_KHAC } from "./duongChay";
import { CO, caoBuoc, caoRe } from "./kichThuoc";
import { loiTai, nhanhTrong, soBuoc } from "./sua";

export interface SoDoProps {
  graph: FlowGraph;
  issues: readonly FlowIssue[];
  /** Bước đang không ra người duyệt. */
  thieu?: readonly ThieuNguoiDuyet[];
  moTa: MoTa;
  chon: string | null;
  sua: ReadonlySet<string>;
  /** Bước đang vẽ đường từ chối (rê, chọn hay đang mở menu). */
  tuChoiCua: string | null;
  zoom: number;
  chiXem: boolean;
  /** Đường một chứng từ thử đi qua: nút ngoài đường thì mờ. */
  duong?: ReadonlySet<string>;
  /** Nhánh chứng từ thử đã vào ở mỗi chỗ rẽ theo điều kiện. */
  nhanhDi?: Readonly<Record<string, string>>;
  /** So hai bản: nút (hoặc `re:nhanh`) thêm, bỏ hay đổi. */
  dau?: ReadonlyMap<string, "them" | "bo" | "doi">;
  /** Một lượt chạy: dòng hai của mỗi bước nói đã xảy ra gì, viền theo tình trạng. */
  tinhTrang?: ReadonlyMap<string, { chu: string; loai: "qua" | "cho" | "ket" | "chua" }>;
  onChon: (id: string | null) => void;
  onRe?: (id: string | null) => void;
  onThem?: (cho: Place, neo: HTMLElement) => void;
  onMenu?: (id: string, neo: HTMLElement) => void;
  onTuChoi?: (id: string, neo: HTMLElement) => void;
}

interface Diem { x: number; y: number }

function veDuong(graph: FlowGraph, layout: Layout) {
  const dat = new Map(layout.nodes.map((n) => [n.id, n]));
  const cot = new Map(layout.slots.map((s) => [`${s.fork}:${s.branch}`, s]));
  const byId = indexNodes(graph);
  const duong: { id: string; d: string; tu: string; den: string; nhanh?: string }[] = [];
  const cong: { cho: Place; tai: Diem; luon: boolean }[] = [];
  const giua = (n: PlacedNode) => n.x + n.width / 2;
  for (const e of layout.edges) {
    const tu = dat.get(e.from);
    const den = dat.get(e.to);
    if (!tu || !den) continue;
    const nTu = byId.get(e.from)!;
    const nDen = byId.get(e.to)!;
    const laRe = nTu.kind === "condition" || nTu.kind === "parallel";
    const o = e.branch ? cot.get(`${e.from}:${e.branch}`) : undefined;
    const x1 = giua(tu);
    const y1 = tu.y + tu.height;
    const x2 = nDen.kind === "join" ? (o?.cx ?? x1) : giua(den);
    const y2 = den.y;
    const xs = !laRe && nTu.kind !== "join" && nDen.kind === "join" ? x1 : x2;
    const mid = laRe ? y1 + CO.hoRe / 2 - 6 : (y1 + y2) / 2;
    duong.push({
      id: e.id, tu: e.from, den: e.to, nhanh: e.branch,
      d: xs === x1 ? `M${x1} ${y1}V${y2}` : `M${x1} ${y1}V${mid}H${xs}V${y2}`,
    });
    const cho: Place = laRe ? { from: e.from, branch: e.branch! } : { from: e.from };
    if (nDen.kind === "join" && nTu.kind !== "join" && !laRe) {
      cong.push({ cho, tai: { x: xs, y: y2 - CO.ho / 2 }, luon: true });
    } else {
      cong.push({
        cho,
        tai: { x: xs, y: laRe && o ? y2 - 14 : y2 - CO.ho / 2 },
        // Đầu nhánh và cuối luồng luôn hiện dấu cộng: đó là chỗ đặt thứ mới.
        luon: nDen.kind === "join" || nDen.kind === "end",
      });
    }
  }
  return { duong, cong };
}

/** Chữ "Bị từ chối" đứng bên phải điểm cuối, rộng chừng này. */
const BI_TU_CHOI_O = 96;
const BI_TU_CHOI_RONG = 140;
const RONG_DAU = 160;
const THOANG = 12;

interface Hop { x: number; y: number; w: number; h: number }
const dung = (h: Hop, x1: number, y1: number, x2: number, y2: number) =>
  Math.max(x1, x2) > h.x - THOANG && Math.min(x1, x2) < h.x + h.w + THOANG
  && Math.max(y1, y2) > h.y - THOANG && Math.min(y1, y2) < h.y + h.h + THOANG;

/** Đường đứt nét của lần từ chối: ra từ mép trái thẻ, đi một làn không chạm thẻ nào, vào mép trái nơi trả về. */
function duongTuChoi(nodes: readonly PlacedNode[], tu: PlacedNode, den: PlacedNode, kieu: "dau" | "the" | "cuoi"): string {
  const hop = nodes.filter((n) => n.kind !== "join").map((n) => {
    const cx = n.x + n.width / 2;
    const h: Hop = n.kind === "start" ? { x: cx - RONG_DAU / 2, y: n.y, w: RONG_DAU, h: n.height }
      : n.kind === "end" ? { x: cx - 68, y: n.y, w: BI_TU_CHOI_O + BI_TU_CHOI_RONG + 68, h: 40 }
        : { x: n.x, y: n.y, w: n.width, h: n.height };
    return { id: n.id, h };
  });
  const khac = hop.filter((i) => i.id !== tu.id && i.id !== den.id);
  const y1 = tu.y + tu.height / 2;
  const hopDen = hop.find((i) => i.id === den.id)!.h;
  const x2 = kieu === "dau" ? hopDen.x - 6 : kieu === "cuoi" ? den.x + den.width / 2 + BI_TU_CHOI_O + 8 : den.x - 2;
  const y2 = kieu === "cuoi" ? den.y + 52 : den.y + (kieu === "dau" ? den.height / 2 : Math.min(den.height / 2, 40));
  const lan = new Set<number>([Math.min(...hop.map((i) => i.h.x)) - 16]);
  for (const i of hop) {
    lan.add(i.h.x - 16);
    lan.add(i.h.x + i.h.w + 16);
  }
  const trong = (l: number) => khac.every((i) =>
    !dung(i.h, l, y1, l, y2) && !dung(i.h, Math.min(l, tu.x), y1, Math.max(l, tu.x), y1)
    && (kieu === "cuoi" || !dung(i.h, Math.min(l, x2), y2, Math.max(l, x2), y2)));
  const muon = [...lan].filter((l) => l <= tu.x - THOANG && (kieu === "cuoi" || l <= x2 - THOANG)).sort((a, b) => b - a);
  const l = muon.find(trong) ?? muon.at(-1) ?? tu.x - 16;
  return kieu === "cuoi" ? `M${tu.x} ${y1}H${l}V${y2}H${x2}V${den.y + 30}` : `M${tu.x} ${y1}H${l}V${y2}H${x2}`;
}

const HEP = "(max-width: 639px)";
/** Điện thoại: sơ đồ thành danh sách dọc (mục 5.7 của thiết kế). */
function useHep(): boolean {
  return useSyncExternalStore(
    (bao) => { const m = window.matchMedia?.(HEP); m?.addEventListener("change", bao); return () => m?.removeEventListener("change", bao); },
    () => window.matchMedia?.(HEP).matches ?? false,
    () => false,
  );
}

export function SoDo(props: SoDoProps) {
  const hep = useHep();
  const { graph, moTa, zoom, issues, tinhTrang, thieu } = props;
  const byId = useMemo(() => indexNodes(graph), [graph]);
  const so = useMemo(() => soBuoc(graph), [graph]);
  // Lỗi chặn lưu thay chỗ dòng "ai duyệt", nên thẻ được đo theo đúng chữ đó.
  const the = useMemo(() => {
    const ra = new Map<string, { title: string; who: string; reject: string; loi: boolean; nhac?: string; boQua?: boolean }>();
    for (const node of graph.nodes) {
      if (node.kind !== "step") continue;
      const chu = moTa.buoc(node, so.get(node.id) ?? 0);
      const loi = loiTai(issues, node.id).find((i) => i.level === "error");
      const tt = tinhTrang?.get(node.id);
      const n = thieu?.find((x) => x.node === node.id);
      ra.set(node.id, loi ? { ...chu, who: moTa.cauLoi(loi), loi: true }
        : { ...chu, who: tt?.chu ?? chu.who, loi: false, nhac: n?.message, boQua: n?.skip });
    }
    return ra;
  }, [graph, moTa, so, issues, tinhTrang, thieu]);
  const layout = useMemo(() => layoutFlow(graph, {
    nodeWidth: CO.rong, stepHeight: CO.buoc, forkHeight: CO.re, forkGap: CO.hoRe,
    joinGap: CO.ho, gapY: CO.ho, gapX: 32, labelHeight: CO.nhan,
    heightFor: (node) => node.kind === "step" ? caoBuoc(the.get(node.id)!)
      : node.kind === "condition" || node.kind === "parallel" ? caoRe(moTa.re(node)) : undefined,
  }), [graph, the, moTa]);
  const { duong, cong } = useMemo(() => veDuong(graph, layout), [graph, layout]);
  const vi = useMemo(() => locate(graph), [graph]);
  const dat = useMemo(() => new Map(layout.nodes.map((n) => [n.id, n])), [layout]);
  const le = 24;
  const cuoi = layout.nodes.find((n) => n.kind === "end");
  const giuaCuoi = cuoi ? cuoi.x + cuoi.width / 2 : layout.width / 2;
  const rong = Math.max(layout.width + le * 2, giuaCuoi + BI_TU_CHOI_O + BI_TU_CHOI_RONG + le * 2);
  const cao = layout.height + le * 2 + 56;
  const goc = useRef<HTMLDivElement>(null);

  const tuChoi = useMemo(() => {
    const id = props.tuChoiCua;
    const node = id ? byId.get(id) : undefined;
    const tu = id ? dat.get(id) : undefined;
    if (node?.kind !== "step" || !tu) return null;
    const dich = node.returnTo === "submitter" ? "start" : node.returnTo === "end" ? "end"
      : node.returnTo === "previous" ? vi.above.get(node.id) ?? "start" : node.returnTo === "step" ? node.returnStep : undefined;
    const den = dich ? dat.get(dich) : undefined;
    return den ? duongTuChoi(layout.nodes, tu, den, dich === "start" ? "dau" : dich === "end" ? "cuoi" : "the") : null;
  }, [props.tuChoiCua, byId, dat, vi, layout]);

  const thuTu = useMemo(
    () => layout.nodes.filter((n) => n.kind !== "join").sort((a, b) => a.y - b.y || a.x - b.x),
    [layout],
  );
  const diChuyen = (e: KeyboardEvent, id: string) => {
    const o = thuTu.findIndex((n) => n.id === id);
    const day = thuTu[o];
    if (!day) return;
    let sau: PlacedNode | undefined;
    if (e.key === "ArrowDown") sau = thuTu[o + 1];
    else if (e.key === "ArrowUp") sau = thuTu[o - 1];
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      const dau = e.key === "ArrowLeft" ? -1 : 1;
      sau = thuTu.filter((n) => (n.x - day.x) * dau > 0)
        .sort((a, b) => Math.abs(a.y - day.y) - Math.abs(b.y - day.y) || Math.abs(a.x - day.x) - Math.abs(b.x - day.x))[0];
    } else return;
    if (!sau) return;
    e.preventDefault();
    goc.current?.querySelector<HTMLElement>(`[data-nut="${sau.id}"]`)?.focus();
  };

  const mo = Boolean(props.duong);
  const tren = (id: string) => !props.duong || props.duong.has(id);
  const diNhanh = (re: string, khoa?: string) => !khoa || !props.nhanhDi?.[re] || props.nhanhDi[re] === khoa;
  const lop = (id: string, them = "") => {
    const d = props.dau?.get(id);
    return [
      "qtl__the",
      props.sua.has(id) && "is-sua",
      d && `is-${d}`,
      loiTai(issues, id).some((i) => i.level === "error") && "is-loi",
      props.chon === id && "is-chon",
      mo && !tren(id) && "is-mo",
      mo && tren(id) && "is-di",
      them,
    ].filter(Boolean).join(" ");
  };
  const phim = (e: KeyboardEvent, id: string) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      props.onChon(id);
    } else diChuyen(e, id);
  };

  // Thẻ của một bước hay một chỗ rẽ, dùng chung cho sơ đồ và danh sách dọc.
  const theBuoc = (id: string, vuong?: CSSProperties) => {
    const chu = the.get(id)!;
    return (
      <div key={id} role="button" tabIndex={0} data-nut={id} aria-pressed={props.chon === id}
        className={lop(id, tinhTrang?.get(id) && `is-tt-${tinhTrang.get(id)!.loai}`)} style={vuong}
        onClick={() => props.onChon(id)}
        onPointerEnter={() => props.onRe?.(id)} onPointerLeave={() => props.onRe?.(null)}
        onFocus={() => props.onRe?.(id)} onBlur={() => props.onRe?.(null)}
        onKeyDown={(e) => phim(e, id)}
        onContextMenu={(e) => { if (props.onMenu) { e.preventDefault(); props.onMenu(id, e.currentTarget); } }}>
        <span className="qtl__ten"><UserCheck size={16} aria-hidden="true" /><span>{chu.title}</span></span>
        {chu.who && (
          <span className={`qtl__ai${chu.loi ? " is-loi" : ""}`}>
            {chu.loi && <AlertCircle size={14} aria-hidden="true" />}<span title={chu.who}>{chu.who}</span>
          </span>
        )}
        {chu.nhac && <span className={`qtl__nhac${chu.boQua ? " is-bo-qua" : ""}`}>{chu.nhac}</span>}
        {props.chiXem || !props.onTuChoi ? <span className="qtl__tu-choi">{chu.reject}</span> : (
          <button type="button" className="qtl__tu-choi"
            onClick={(e) => { e.stopPropagation(); props.onTuChoi?.(id, e.currentTarget); }}
            onKeyDown={(e) => e.stopPropagation()}>
            {chu.reject}
          </button>
        )}
      </div>
    );
  };
  const theRe = (id: string, vuong?: CSSProperties) => {
    const nguon = byId.get(id);
    if (nguon?.kind !== "condition" && nguon?.kind !== "parallel") return null;
    const chu = moTa.re(nguon);
    const Icon = nguon.kind === "condition" ? GitBranch : Split;
    return (
      <div key={id} role="button" tabIndex={0} data-nut={id} aria-pressed={props.chon === id}
        className={lop(id)} style={vuong}
        onClick={() => props.onChon(id)} onKeyDown={(e) => phim(e, id)}
        onContextMenu={(e) => { if (props.onMenu) { e.preventDefault(); props.onMenu(id, e.currentTarget); } }}>
        <span className="qtl__ten"><Icon size={16} aria-hidden="true" /><span>{chu.title}</span></span>
        <span className="qtl__ai qtl__ai--le">{chu.sub}</span>
      </div>
    );
  };
  const nutNhanh = (fork: string, khoa: string, vuong?: CSSProperties) => {
    const re = byId.get(fork);
    if (re?.kind !== "condition" && re?.kind !== "parallel") return null;
    const i = re.branches.findIndex((b) => b.key === khoa);
    const nhanh = re.branches[i]!;
    const id = `${fork}:${khoa}`;
    const loi = loiTai(issues, fork, khoa).some((x) => x.level === "error");
    const d = props.dau?.get(id);
    return (
      <button key={id} type="button" data-nut={id}
        className={["qtl__nhanh", props.chon === id && "is-chon", loi && "is-loi", !nhanh.active && "is-tat",
          d && `is-${d}`, mo && (!tren(fork) || !diNhanh(fork, khoa)) && "is-mo",
          mo && tren(fork) && props.nhanhDi?.[fork] === khoa && "is-di"].filter(Boolean).join(" ")}
        style={vuong} onClick={() => props.onChon(id)} onKeyDown={(e) => diChuyen(e, id)}>
        {loi && <AlertCircle size={14} aria-hidden="true" />}
        {moTa.nhanh(re, i)}{nhanh.active ? "" : " (tắt)"}
      </button>
    );
  };

  if (hep) {
    const cong = (cho: Place) => (props.chiXem || !props.onThem ? null : (
      <button key={`+${placeKey(cho)}`} type="button" className="qtl__ds-them" aria-label="Thêm vào đây"
        onClick={(e) => props.onThem?.(cho, e.currentTarget)}>
        <Plus size={16} aria-hidden="true" />
      </button>
    ));
    const chuoi = (tu: string, dung: string | undefined, truoc: Place): ReactNode[] => {
      const ra: ReactNode[] = [cong(truoc)];
      let id = tu;
      for (let buoc = 0; buoc < 500 && id !== dung; buoc += 1) {
        const n = byId.get(id);
        if (!n || n.kind === "end") break;
        if (n.kind === "start") { id = n.next; continue; }
        if (n.kind === "step") {
          ra.push(theBuoc(n.id), cong({ from: n.id }));
          id = n.next;
          continue;
        }
        if (n.kind !== "condition" && n.kind !== "parallel") break;
        ra.push(
          <div key={n.id} className="qtl__ds-re">
            {theRe(n.id)}
            {n.branches.map((b) => {
              const trong = n.kind === "condition" && b.key !== NHANH_KHAC ? nhanhTrong(graph, n, b) : null;
              return (
                <div key={b.key} className="qtl__ds-nhanh">
                  {nutNhanh(n.id, b.key)}
                  <div className="qtl__ds-con">
                    {trong && <span className="qtl__ds-trong">{trong}</span>}
                    {chuoi(b.next, n.join, { from: n.id, branch: b.key })}
                  </div>
                </div>
              );
            })}
          </div>,
          cong({ from: n.join }),
        );
        const gop = byId.get(n.join);
        id = gop?.kind === "join" ? gop.next : "";
      }
      return ra;
    };
    return (
      <div ref={goc} className="qtl__ds">
        <span className="qtl__ds-moc"><Send size={14} aria-hidden="true" />Người lập gửi duyệt</span>
        {chuoi("start", undefined, { from: "start" })}
        <span className="qtl__ds-moc"><CheckCircle2 size={14} aria-hidden="true" />Đã duyệt<ArrowRight size={14} aria-hidden="true" />Xong</span>
        <span className="qtl__ds-moc"><XCircle size={14} aria-hidden="true" />Bị từ chối thì {moTa.ket.sentence}</span>
      </div>
    );
  }

  return (
    <div className="qtl__khung" style={{ width: rong * zoom, height: cao * zoom }}>
      <div ref={goc} className="qtl__to" style={{ width: rong, height: cao, transform: `scale(${zoom})` }}
        onPointerDown={(e) => { if (e.target === e.currentTarget) props.onChon(null); }}>
        <svg width={rong} height={cao} className="qtl__net" aria-hidden="true">
          <defs>
            <marker id="qtl-mui" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">
              <path d="M0 0L10 5L0 10z" className="qtl__mui" />
            </marker>
          </defs>
          <g transform={`translate(${le} ${le})`} fill="none">
            {duong.map((l) => {
              const sang = !mo || (tren(l.tu) && tren(l.den) && diNhanh(l.tu, l.nhanh));
              return <path key={l.id} d={l.d} className={`qtl__duong${mo ? (sang ? " is-sang" : " is-mo") : ""}`} />;
            })}
            {tuChoi && <path d={tuChoi} className="qtl__tu-choi-net" markerEnd="url(#qtl-mui)" />}
          </g>
        </svg>
        <div className="qtl__lop" style={{ left: le, top: le }}>
          {layout.nodes.map((n) => {
            const nguon = byId.get(n.id)!;
            if (nguon.kind === "join") {
              // Vạch chỉ chạy giữa tâm hai nhánh ngoài cùng đang vẽ; khi xem đường đi thì chỉ sáng đoạn có đi.
              const cot = layout.slots.filter((o) => { const re = byId.get(o.fork); return (re?.kind === "condition" || re?.kind === "parallel") && re.join === n.id; });
              const vach = (xs: number[], lop: string) => (
                <div className={`qtl__gop${lop}`} aria-hidden="true"
                  style={{ left: Math.min(...xs), top: n.y - 1, width: Math.max(...xs) - Math.min(...xs) }} />
              );
              const di = cot.filter((o) => tren(o.fork) && diNhanh(o.fork, o.branch));
              return (
                <Fragment key={n.id}>
                  {vach(cot.map((o) => o.cx), mo ? " is-mo" : "")}
                  {mo && tren(n.id) && di.length > 0 && vach([n.x + n.width / 2, ...di.map((o) => o.cx)], " is-sang")}
                </Fragment>
              );
            }
            if (nguon.kind === "start") {
              return (
                <div key={n.id} className="qtl__dau-luong"
                  style={{ left: n.x + n.width / 2 - RONG_DAU / 2, top: n.y, width: RONG_DAU, height: n.height }}>
                  <Send size={14} aria-hidden="true" />Người lập gửi duyệt
                </div>
              );
            }
            if (nguon.kind === "end") {
              const x = n.x + n.width / 2;
              return (
                <div key={n.id}>
                  <div className="qtl__cuoi" style={{ left: x - 68, top: n.y, width: 136 }}>
                    <CheckCircle2 size={14} aria-hidden="true" />Đã duyệt<ArrowRight size={14} aria-hidden="true" />Xong
                  </div>
                  <div className="qtl__bi-tu-choi" style={{ left: x + BI_TU_CHOI_O, top: n.y, width: BI_TU_CHOI_RONG }}>
                    <span><XCircle size={14} aria-hidden="true" />Bị từ chối</span>
                    <span>{moTa.ket.short}</span>
                  </div>
                </div>
              );
            }
            const vuong = { left: n.x, top: n.y, width: n.width, height: n.height };
            return nguon.kind === "step" ? theBuoc(n.id, vuong) : theRe(n.id, vuong);
          })}
          {layout.slots.map((o) => nutNhanh(o.fork, o.branch, { left: o.cx, top: o.y - CO.hoRe + 20 }))}
          {layout.slots.map((o) => {
            const re = byId.get(o.fork);
            if (re?.kind !== "condition") return null;
            const nhanh = re.branches.find((b) => b.key === o.branch);
            const gop = dat.get(re.join);
            const chu = nhanh && nhanh.key !== NHANH_KHAC ? nhanhTrong(graph, re, nhanh) : null;
            if (!chu || !gop || gop.y - o.y < 56) return null;
            return <span key={`trong:${o.fork}:${o.branch}`} className={`qtl__trong-nhanh${mo && (!tren(o.fork) || !diNhanh(o.fork, o.branch)) ? " is-mo" : ""}`}
              style={{ left: o.cx, top: (o.y + gop.y) / 2 - 12 }}>{chu}</span>;
          })}
          {!props.chiXem && props.onThem && cong.map((c) => (
            <div key={placeKey(c.cho)} className="qtl__cong" style={{ left: c.tai.x, top: c.tai.y, height: CO.ho }}>
              <button type="button" aria-label="Thêm vào đây" className={c.luon ? "is-luon" : undefined}
                onClick={(e) => props.onThem?.(c.cho, e.currentTarget)}>
                <Plus size={14} aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
