// Bảng bên phải của một nút: bước duyệt, điều kiện hay song song. Theo `flow/panel.tsx` của qt-mold.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, Copy, MoreHorizontal, Plus, Trash2, X } from "lucide-react";

import type { PhongChon, RoleHolders, ThieuNguoiDuyet, TruongLoai } from "../../../api/duyet";
import { ChonNgay } from "../../../components/ChonNgay";
import { Select } from "../../../components/Select";
import {
  addBound, addBranch, canMoveDown, canMoveUp, GRAPH_LIMITS, moveBranch, moveStep, moveStepInto, patchBranch, patchFork,
  patchStep, placeKey, rangesToRules, removeBound, removeBranch, returnSteps, rulesAsRanges, rulesToRanges, setBound,
  setBranchConditions, setEmptyBranch, setRangeField, setReject, setRejectEverywhere,
  type ConditionNode, type DecisionMode, type FlowGraph, type FlowIssue, type OverdueAction, type ParallelNode, type Place,
  type ReturnTarget, type StepNode,
} from "../../../lib/so-do-duyet/index.ts";
import { CongTac, DaiTab, ngayNgan } from "../chung";
import { dichTuChoi, giaiThichCachDuyet, type KetTuChoi, homNay, laNgay, laSo, tenNhanh, type MoTa, type TenGoi } from "./chu";
import { DieuKien, OTien } from "./DieuKien";
import { MenuNoi, MucMenu } from "./Menu";
import { NguonDuyet } from "./NguonDuyet";
import { OSo } from "./OSo";
import { loiDauBang, loiTai, sangMoc, soBuoc } from "./sua";

export interface NguCanh {
  token: string;
  /** Khoá loại chứng từ, để hỏi danh mục. */
  loai: string;
  truong: readonly TruongLoai[];
  giu: RoleHolders;
  phong: readonly PhongChon[];
  ten: TenGoi;
  nhoNguoi: (id: string, name: string) => void;
  nhoMuc: (field: string, id: string, name: string) => void;
  chiXem: boolean;
  ket?: KetTuChoi;
}

export type TabBang = "ai" | "tu-choi" | "nhanh" | "khac";

export interface BangProps {
  graph: FlowGraph;
  /** Id nút, hoặc `nút:nhánh` khi bấm vào tên nhánh. */
  chon: string;
  issues: readonly FlowIssue[];
  thieu?: readonly ThieuNguoiDuyet[];
  nc: NguCanh;
  moTa: MoTa;
  tab: TabBang;
  onTab: (t: TabBang) => void;
  sua: (g: FlowGraph) => void;
  onDong: () => void;
  onChep: (id: string) => void;
  onXoa: (id: string) => void;
  onChon: (id: string) => void;
}

export function TruongBang({ nhan, children }: { nhan: string; children: ReactNode }) {
  return (
    <div className="qtl__truong">
      <span>{nhan}</span>
      {children}
    </div>
  );
}

export function HaiLua<T extends string>({ nhan, value, ds, khoa, onDoi, doc }: {
  nhan: string;
  value: T;
  ds: readonly { value: T; label: string }[];
  khoa?: boolean;
  onDoi: (v: T) => void;
  /** Xếp dọc khi các lựa chọn không nằm vừa một hàng. */
  doc?: boolean;
}) {
  return (
    <div className={`qtl__seg${doc ? " qtl__seg--doc" : ""}`} role="group" aria-label={nhan}>
      {ds.map((o) => (
        <button key={o.value} type="button" disabled={khoa} aria-pressed={value === o.value}
          className={`seg${value === o.value ? " is-active" : ""}`} onClick={() => onDoi(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Mọi nhánh mà một bước chuyển vào được, nói rõ của chỗ rẽ nào. */
function cacNhanh(p: BangProps): { cho: Place; ten: string }[] {
  return p.graph.nodes.flatMap((n) => (n.kind === "condition" || n.kind === "parallel")
    ? n.branches.map((b, i) => ({ cho: { from: n.id, branch: b.key }, ten: `${p.moTa.re(n).title}: ${p.moTa.nhanh(n, i)}` }))
    : []);
}

export function BangCauHinh(p: BangProps) {
  const [id = "", nhanh] = p.chon.split(":");
  const node = p.graph.nodes.find((n) => n.id === id);
  const [menu, setMenu] = useState<{ neo: HTMLElement; con: boolean } | null>(null);
  useEffect(() => setMenu(null), [p.chon]);
  if (!node || (node.kind !== "step" && node.kind !== "condition" && node.kind !== "parallel")) return null;
  const nhac = p.thieu?.find((x) => x.node === node.id);
  // Câu nhắc của máy chủ nói rõ hơn lưu ý "vai chưa có người" nên thay chỗ nó.
  const loi = loiTai(p.issues, node.id).filter((i) => !(nhac && i.code === "roleEmpty"));
  const tieuDe = node.kind === "step" ? node.title || `Bước ${soBuoc(p.graph).get(node.id) ?? ""}` : p.moTa.re(node).title;
  const loaiNut = node.kind === "step" ? "Bước duyệt" : node.kind === "condition" ? "Điều kiện" : "Song song";
  return (
    <section className="qtl__bang" aria-label={tieuDe}>
      <header className="qtl__bang-dau">
        <div>
          <span className="qtl__phu">{loaiNut}</span>
          <h2>{tieuDe}</h2>
        </div>
        {!p.nc.chiXem && (
          <button type="button" className="qtl__nut-icon" aria-label="Thao tác khác"
            onClick={(e) => setMenu({ neo: e.currentTarget, con: false })}><MoreHorizontal size={18} /></button>
        )}
        <button type="button" className="qtl__nut-icon" aria-label="Đóng" onClick={p.onDong}><X size={18} /></button>
      </header>
      {menu && (
        <MenuNoi neo={menu.neo} nhan="Thao tác khác" khoaVe={String(menu.con)} onDong={() => setMenu(null)}>
          {menu.con ? (
            cacNhanh(p).map((t) => (
              <MucMenu key={placeKey(t.cho)} onClick={() => {
                const chuyen = moveStepInto(p.graph, node.id, t.cho);
                setMenu(null);
                if (!chuyen.id) return;
                p.sua(chuyen.graph);
                p.onChon(chuyen.id);
              }}>{t.ten}</MucMenu>
            ))
          ) : (
            <>
              {node.kind === "step" && (
                <>
                  <MucMenu icon={<Copy size={15} />} onClick={() => { p.onChep(node.id); setMenu(null); }}>Chép bước</MucMenu>
                  <MucMenu icon={<ArrowUp size={15} />} khoa={!canMoveUp(p.graph, node.id)}
                    onClick={() => { p.sua(moveStep(p.graph, node.id, "up")); setMenu(null); }}>Chuyển lên</MucMenu>
                  <MucMenu icon={<ArrowDown size={15} />} khoa={!canMoveDown(p.graph, node.id)}
                    onClick={() => { p.sua(moveStep(p.graph, node.id, "down")); setMenu(null); }}>Chuyển xuống</MucMenu>
                  {cacNhanh(p).length > 0 && (
                    <MucMenu onClick={() => setMenu({ neo: menu.neo, con: true })}>Chuyển vào nhánh…</MucMenu>
                  )}
                </>
              )}
              <MucMenu nguy icon={<Trash2 size={15} />} onClick={() => { setMenu(null); p.onXoa(node.id); }}>Xóa</MucMenu>
            </>
          )}
        </MenuNoi>
      )}
      {loiDauBang(loi).length > 0 && (
        <ul className="qtl__ds-loi">
          {loiDauBang(loi).map((i, o) => <li key={o} className={i.level === "error" ? "is-loi" : "is-luu-y"}>{p.moTa.cauLoi(i)}</li>)}
        </ul>
      )}
      {nhac && <p className={`qtl__nhac${nhac.skip ? " is-bo-qua" : ""}`}>{nhac.message}</p>}
      {node.kind === "step" ? <BangBuoc {...p} node={node} />
        : node.kind === "condition" ? <BangDieuKien {...p} node={node} nhanhChon={nhanh} />
          : <BangSongSong {...p} node={node} />}
    </section>
  );
}

const CACH_DUYET: { value: DecisionMode; label: string }[] = [
  { value: "one", label: "Một người duyệt là đủ" },
  { value: "all", label: "Tất cả cùng duyệt" },
  { value: "sequential", label: "Lần lượt từng người" },
  { value: "quorum", label: "Đủ số người thì qua" },
];
const QUA_HAN: { value: OverdueAction; label: string }[] = [
  { value: "none", label: "Không làm gì" },
  { value: "escalate", label: "Chuyển lên cấp trên" },
  { value: "approve", label: "Tự duyệt" },
  { value: "reject", label: "Tự từ chối" },
];
const KHONG_AI = [
  { value: "skip" as const, label: "Bỏ qua bước" },
  { value: "error" as const, label: "Không cho gửi duyệt" },
];

/** "Hôm nay: …": ai đang giữ vai trò mà bước này gọi tên, và ai đang được ủy quyền. */
function HomNay({ node, nc }: { node: StepNode; nc: NguCanh }) {
  const ten: string[] = [];
  const thay: string[] = [];
  for (const s of node.who) {
    if (s.kind !== "role" || !s.role) continue;
    const v = nc.giu[s.role];
    if (!v?.people.length) continue;
    const them = v.total - v.people.length;
    ten.push(v.people.map((n) => n.name).join(", ") + (them > 0 ? ` và ${them} người khác` : ""));
    for (const n of v.people) if (n.delegate) thay.push(`${n.name} đang ủy quyền cho ${n.delegate.name} đến ${ngayNgan(n.delegate.until)}.`);
  }
  if (!ten.length && !thay.length) return null;
  return <p className="qtl__phu">{ten.length > 0 && `Hôm nay: ${ten.join("; ")}. `}{thay.join(" ")}</p>;
}

function BangBuoc(p: BangProps & { node: StepNode }) {
  const { node, nc, graph } = p;
  const va = (patch: Partial<StepNode>) => p.sua(patchStep(graph, node.id, patch));
  const tab: TabBang = p.tab === "tu-choi" ? "tu-choi" : "ai";
  return (
    <>
      <DaiTab<TabBang> nhan="Cài đặt của bước" chon={tab} onChon={p.onTab}
        ds={[{ id: "ai", ten: "Ai duyệt" }, { id: "tu-choi", ten: "Từ chối và hạn" }]} />
      {tab === "ai" ? (
        <div className="qtl__bang-than">
          <span className="qtl__phu">Người duyệt</span>
          {node.who.map((s, i) => (
            <div key={i} className="qtl__hang-nguon">
              <NguonDuyet nguon={s} nc={nc} onDoi={(moi) => va({ who: node.who.map((x, o) => (o === i ? moi : x)) })} />
              {!nc.chiXem && node.who.length > 1 && (
                <button type="button" className="qtl__nut-icon" aria-label="Bỏ người duyệt này"
                  onClick={() => va({ who: node.who.filter((_, o) => o !== i) })}><X size={16} /></button>
              )}
            </div>
          ))}
          {!node.who.length && (
            <NguonDuyet nguon={{ kind: "role", role: "" }} nc={nc} onDoi={(moi) => va({ who: [moi] })} />
          )}
          {!nc.chiXem && node.who.length > 0 && node.who.length < GRAPH_LIMITS.sources && (
            <button type="button" className="qtl__nut-chu" onClick={() => va({ who: [...node.who, { kind: "role", role: "" }] })}>
              <Plus size={15} />Thêm nguồn
            </button>
          )}
          <HomNay node={node} nc={nc} />
          <hr />
          <TruongBang nhan="Cách duyệt">
            <Select portal disabled={nc.chiXem} ariaLabel="Cách duyệt" value={node.decide} options={CACH_DUYET}
              onChange={(decide) => va({ decide, quorum: decide === "quorum" ? node.quorum ?? 2 : undefined })} />
            <span className="qtl__phu">{giaiThichCachDuyet(node.decide, node.quorum)}</span>
          </TruongBang>
          {node.decide === "quorum" && (
            <TruongBang nhan="Số người cần duyệt">
              <OSo nhan="Số người cần duyệt" khoa={nc.chiXem} value={node.quorum ?? null} onChange={(v) => va({ quorum: v ?? undefined })} />
            </TruongBang>
          )}
          <TruongBang nhan="Nếu không tìm ra người duyệt">
            <HaiLua nhan="Nếu không tìm ra người duyệt" khoa={nc.chiXem} value={node.whenEmpty} ds={KHONG_AI}
              onDoi={(whenEmpty) => va({ whenEmpty })} />
          </TruongBang>
          <TruongBang nhan="Tên bước">
            <input className="input" disabled={nc.chiXem} maxLength={200} value={node.title} placeholder="Để trống thì lấy theo người duyệt"
              aria-label="Tên bước" onChange={(e) => va({ title: e.target.value })} />
          </TruongBang>
        </div>
      ) : (
        <div className="qtl__bang-than">
          <TuChoi {...p} />
          <TruongBang nhan="Nhắc sau (giờ)">
            <OSo nhan="Nhắc sau (giờ)" khoa={nc.chiXem} value={node.remindAfterHours} onChange={(v) => va({ remindAfterHours: v })} />
          </TruongBang>
          <TruongBang nhan="Hạn duyệt (giờ)">
            <OSo nhan="Hạn duyệt (giờ)" khoa={nc.chiXem} value={node.dueAfterHours} onChange={(v) => va({ dueAfterHours: v })} />
          </TruongBang>
          <TruongBang nhan="Quá hạn thì">
            <Select portal disabled={nc.chiXem} ariaLabel="Quá hạn thì" value={node.onOverdue} options={QUA_HAN}
              onChange={(onOverdue) => va({ onOverdue })} />
          </TruongBang>
          {nc.loai === "cap_nhat_ho_so" && node.onOverdue === "approve" && (
            <p className="qtd-canh" role="alert">Đề nghị đổi số tài khoản cũng sẽ tự được duyệt.</p>
          )}
          <CongTac khoa={nc.chiXem} nhan="Cho thêm người duyệt" bat={node.allowAdd} onDoi={(allowAdd) => va({ allowAdd })} />
          <CongTac khoa={nc.chiXem} nhan="Cho chuyển người khác duyệt" bat={node.allowTransfer} onDoi={(allowTransfer) => va({ allowTransfer })} />
          <CongTac khoa={nc.chiXem} nhan="Bắt ghi ý kiến khi duyệt" bat={Boolean(node.requireComment)}
            onDoi={(v) => va({ requireComment: v || undefined })} />
        </div>
      )}
    </>
  );
}

function TuChoi({ graph, node, nc, moTa, sua }: BangProps & { node: StepNode }) {
  const tren = returnSteps(graph, node.id);
  const dat = (returnTo: ReturnTarget, returnStep?: string, resubmit = node.resubmit) =>
    sua(setReject(graph, node.id, { returnTo, resubmit, ...(returnStep ? { returnStep } : {}) }));
  return (
    <>
      <TruongBang nhan="Từ chối thì chuyển về">
        <Select portal disabled={nc.chiXem} ariaLabel="Từ chối thì chuyển về" value={node.returnTo}
          options={(Object.keys(dichTuChoi()) as ReturnTarget[]).filter((k) => k !== "step" || tren.length > 0)
            .map((k) => ({ value: k, label: dichTuChoi(nc.ket)[k] }))}
          onChange={(k) => dat(k, k === "step" ? node.returnStep ?? tren.at(-1) : undefined)} />
      </TruongBang>
      {node.returnTo === "step" && (
        <TruongBang nhan="Bước nào">
          <Select portal disabled={nc.chiXem} ariaLabel="Bước nào" value={node.returnStep ?? ""}
            options={tren.map((id) => ({ value: id, label: moTa.tenBuoc(id) }))} onChange={(id) => dat("step", id)} />
        </TruongBang>
      )}
      <TruongBang nhan="Người lập gửi lại thì">
        <HaiLua nhan="Người lập gửi lại thì" khoa={nc.chiXem} value={node.resubmit}
          ds={[{ value: "restart", label: "Duyệt lại từ đầu" }, { value: "resume", label: "Duyệt tiếp từ chỗ dừng" }]}
          onDoi={(resubmit) => dat(node.returnTo, node.returnStep, resubmit)} />
      </TruongBang>
      {!nc.chiXem && (
        <button type="button" className="btn btn--secondary qtl__nut-trai" onClick={() => sua(setRejectEverywhere(graph, {
          returnTo: node.returnTo === "step" ? "previous" : node.returnTo, resubmit: node.resubmit,
        }))}>Áp cách này cho mọi bước</button>
      )}
    </>
  );
}

const HET_NHANH = [
  { value: "continue" as const, label: "Đi tiếp luồng" },
  { value: "approve" as const, label: "Duyệt xong luôn" },
  { value: "refuse" as const, label: "Không cho gửi duyệt" },
];

function HetNhanh({ graph, node, khoa, nc, sua }: BangProps & { node: ConditionNode; khoa: string }) {
  const b = node.branches.find((x) => x.key === khoa)!;
  return (
    <>
      <TruongBang nhan="Đi hết nhánh thì">
        <Select portal disabled={nc.chiXem} ariaLabel="Đi hết nhánh thì" value={b.end ?? "continue"} options={HET_NHANH}
          onChange={(end) => sua(patchBranch(graph, node.id, b.key, { end }))} />
      </TruongBang>
      {b.end === "refuse" && (
        <input className="input" aria-label="Lời báo cho người lập" placeholder="Lời báo cho người lập" disabled={nc.chiXem}
          maxLength={300} value={b.refuseMessage ?? ""}
          onChange={(e) => sua(patchBranch(graph, node.id, b.key, { refuseMessage: e.target.value }))} />
      )}
    </>
  );
}

function BangDieuKien(p: BangProps & { node: ConditionNode; nhanhChon?: string }) {
  const { node, nc, graph, sua } = p;
  const moc = node.rule.kind === "ranges" ? node.rule : null;
  const soDuoc = nc.truong.filter((t) => laSo(t) || laNgay(t));
  const truongMoc = nc.truong.find((t) => t.name === moc?.field);
  const tab: TabBang = p.tab === "khac" ? "khac" : "nhanh";
  const chuaDat = !moc && node.branches.every((b) => !b.when?.length);
  const khung = useRef<HTMLDivElement>(null);
  // Bấm tên nhánh trên sơ đồ thì thẻ của nhánh đó cuộn vào tầm nhìn.
  useEffect(() => {
    if (p.nhanhChon) khung.current?.querySelector(`[data-nhanh="${p.nhanhChon}"]`)?.scrollIntoView({ block: "nearest" });
  }, [p.nhanhChon, tab]);
  /** Đổi trường chia mốc: khác loại (số, ngày) thì mốc cũ vô nghĩa, để trống cho nhập lại. */
  const doiTruong = (f: string) => {
    const moi = nc.truong.find((t) => t.name === f);
    const cungLoai = laNgay(moi) === laNgay(truongMoc) && Boolean(truongMoc);
    sua(setRangeField(graph, node.id, f, cungLoai ? undefined : moc?.bounds.map(() => "")));
  };
  const mocMoi = () => {
    const cuoi = moc?.bounds.at(-1);
    if (laNgay(truongMoc)) return homNay(1, cuoi ? new Date(`${cuoi}T00:00:00`) : new Date());
    return Number(cuoi || 0) * 2 || 1;
  };
  const conThem = moc ? moc.bounds.length < GRAPH_LIMITS.bounds : node.branches.length < GRAPH_LIMITS.conditionBranches;
  return (
    <>
      <DaiTab<TabBang> nhan="Cài đặt điều kiện" chon={tab} onChon={p.onTab}
        ds={[{ id: "nhanh", ten: "Nhánh" }, { id: "khac", ten: "Khác" }]} />
      {tab === "khac" ? (
        <div className="qtl__bang-than">
          {moc ? (
            <>
              <TruongBang nhan="Khi trường để trống thì vào">
                <Select portal disabled={nc.chiXem} ariaLabel="Khi trường để trống thì vào" value={moc.empty}
                  options={node.branches.map((b, i) => ({ value: b.key, label: tenNhanh(node, i, nc.truong, nc.ten) }))}
                  onChange={(k) => sua(setEmptyBranch(graph, node.id, k))} />
              </TruongBang>
              {!nc.chiXem && (
                <button type="button" className="btn btn--secondary qtl__nut-trai" onClick={() => sua(rangesToRules(graph, node.id))}>
                  Chuyển sang điều kiện tự viết
                </button>
              )}
            </>
          ) : !nc.chiXem && (rulesAsRanges(node) || (chuaDat && soDuoc.length > 0)) ? (
            <button type="button" className="btn btn--secondary qtl__nut-trai"
              onClick={() => { sua(chuaDat ? sangMoc(graph, node.id, soDuoc[0]!.name) : rulesToRanges(graph, node.id)); p.onTab("nhanh"); }}>
              Chuyển sang chia theo mốc
            </button>
          ) : (
            <p className="qtl__phu">
              {soDuoc.length
                ? "Chỉ chuyển sang chia theo mốc được khi mọi nhánh xét cùng một trường số hoặc ngày, theo từng khoảng nối nhau."
                : "Loại chứng từ này không có trường số hay ngày để chia theo mốc."}
            </p>
          )}
        </div>
      ) : (
        <div className="qtl__bang-than" ref={khung}>
          {moc && (
            <TruongBang nhan="Chia theo trường">
              <Select portal disabled={nc.chiXem} ariaLabel="Chia theo trường" placeholder="Chọn trường" value={moc.field}
                options={soDuoc.map((t) => ({ value: t.name, label: t.title }))}
                onChange={doiTruong} />
            </TruongBang>
          )}
          {node.branches.map((b, i) => {
            const cuoi = i === node.branches.length - 1;
            return (
              <div key={b.key} data-nhanh={b.key} className={`qtl__hop${p.nhanhChon === b.key ? " is-chon" : ""}`}>
                <div className="qtl__hop-dau">
                  {moc ? <span className="qtl__hop-ten">{tenNhanh(node, i, nc.truong, nc.ten)}</span> : (
                    <input className="input" aria-label="Tên nhánh" disabled={nc.chiXem} maxLength={80} value={b.label ?? ""}
                      placeholder={cuoi ? "Còn lại" : tenNhanh(node, i, nc.truong, nc.ten)}
                      onChange={(e) => sua(patchBranch(graph, node.id, b.key, { label: e.target.value }))} />
                  )}
                  <CongTac khoa={nc.chiXem} nhan={b.active ? "Bật" : "Tắt"} bat={b.active} onDoi={(active) => sua(patchBranch(graph, node.id, b.key, { active }))} />
                </div>
                {moc && i < moc.bounds.length && (
                  <div className="qtl__dk-hang">
                    {laNgay(truongMoc) ? (
                      <ChonNgay required disabled={nc.chiXem} aria-label="Mốc" value={String(moc.bounds[i])}
                        onChange={(v) => sua(setBound(graph, node.id, i, v))} />
                    ) : (
                      <OTien nhan="Mốc" khoa={nc.chiXem} tien={Boolean(truongMoc?.money)} value={moc.bounds[i]}
                        onChange={(v) => sua(setBound(graph, node.id, i, v))} />
                    )}
                    {!nc.chiXem && moc.bounds.length > 1 && (
                      <button type="button" className="qtl__nut-icon" aria-label="Bỏ mốc này"
                        onClick={() => sua(removeBound(graph, node.id, i))}><Trash2 size={15} /></button>
                    )}
                  </div>
                )}
                {!moc && (cuoi ? <p className="qtl__phu">Nhận mọi chứng từ không vào nhánh nào ở trên.</p> : (
                  <DieuKien ds={b.when ?? []} nc={nc} onDoi={(when) => sua(setBranchConditions(graph, node.id, b.key, when))} />
                ))}
                {loiTai(p.issues, node.id, b.key).filter((x) => x.params?.empty).map((x, o) => (
                  <p key={o} className="qtl__loi-o" role="alert">{p.moTa.cauLoi(x)}</p>
                ))}
                <HetNhanh {...p} khoa={b.key} />
                {!moc && !cuoi && !nc.chiXem && (
                  <div className="qtl__hop-nut">
                    <button type="button" className="qtl__nut-chu" disabled={i === 0}
                      onClick={() => sua(moveBranch(graph, node.id, b.key, "up"))}>Sang trái</button>
                    <button type="button" className="qtl__nut-chu" disabled={i >= node.branches.length - 2}
                      onClick={() => sua(moveBranch(graph, node.id, b.key, "down"))}>Sang phải</button>
                    {node.branches.length > 2 && (
                      <button type="button" className="qtl__nut-chu is-nguy"
                        onClick={() => sua(removeBranch(graph, node.id, b.key))}>Xóa nhánh</button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
          {!nc.chiXem && conThem && (
            <button type="button" className="btn btn--secondary qtl__nut-trai"
              onClick={() => sua(moc ? addBound(graph, node.id, mocMoi()) : addBranch(graph, node.id))}>
              <Plus size={15} />{moc ? "Thêm mốc" : "Thêm nhánh"}
            </button>
          )}
        </div>
      )}
    </>
  );
}

function BangSongSong({ node, nc, graph, sua }: BangProps & { node: ParallelNode }) {
  return (
    <div className="qtl__bang-than">
      <p className="qtl__phu">Các nhánh chạy cùng lúc, đủ cả mới đi tiếp. Một nhánh từ chối thì cả lượt bị từ chối.</p>
      {node.branches.map((b, i) => (
        <div key={b.key} className="qtl__dk-hang">
          <input className="input" aria-label="Tên nhánh" disabled={nc.chiXem} maxLength={80} value={b.label ?? ""}
            placeholder={`Nhánh ${i + 1}`} onChange={(e) => sua(patchBranch(graph, node.id, b.key, { label: e.target.value }))} />
          {!nc.chiXem && node.branches.length > 2 && (
            <button type="button" className="qtl__nut-icon" aria-label="Xóa nhánh"
              onClick={() => sua(removeBranch(graph, node.id, b.key))}><Trash2 size={15} /></button>
          )}
        </div>
      ))}
      {!nc.chiXem && node.branches.length < GRAPH_LIMITS.parallelBranches && (
        <button type="button" className="btn btn--secondary qtl__nut-trai" onClick={() => sua(addBranch(graph, node.id))}>
          <Plus size={15} />Thêm nhánh
        </button>
      )}
      <TruongBang nhan="Nếu mọi nhánh đều không có người">
        <HaiLua nhan="Nếu mọi nhánh đều không có người" khoa={nc.chiXem} value={node.whenAllEmpty} ds={KHONG_AI}
          onDoi={(whenAllEmpty) => sua(patchFork(graph, node.id, { whenAllEmpty }))} />
      </TruongBang>
    </div>
  );
}
