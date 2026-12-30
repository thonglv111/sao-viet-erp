// "Thử với chứng từ": chọn chứng từ mẫu hoặc tự nhập giá trị cho các trường mà chỗ rẽ nhánh đọc, thấy ngay
// đường đi trên sơ đồ, vì sao vào nhánh đó, ai duyệt từng bước và từ chối thì về đâu. Chuyển từ
// `flow/try-panel.tsx` của qt-mold; phần "vì sao" là thêm để người cấu hình kiểm điều kiện.
import { useEffect, useState } from "react";
import { X } from "lucide-react";

import { duyetApi, type SampleDoc, type Trial, type TruongLoai } from "../../../api/duyet";
import { ChonNgay } from "../../../components/ChonNgay";
import { Select } from "../../../components/Select";
import {
  conditionsHold, indexNodes, type ConditionNode, type FlowCondition, type FlowGraph, type WithinUnit,
} from "../../../lib/so-do-duyet/index.ts";
import { useTai } from "../chung";
import type { NguCanh } from "./BangCauHinh";
import { cauDieuKien, giaTriChu, KET_MAC_DINH, laDanhMuc, laNgay, laSo, tenNhanh, tenTruong } from "./chu";
import { ChonDanhMuc, OTien } from "./DieuKien";
import { ChonNhieuNguoi } from "./NguonDuyet";
import { OSo } from "./OSo";

export interface TrangThu {
  record: Record<string, unknown>;
  documentId: string;
  rejectAt: string;
}
export const THU_TRONG: TrangThu = { record: {}, documentId: "", rejectAt: "" };

/** Các trường mà chỗ rẽ nhánh đọc: mỗi trường một ô nhập. */
export function truongCanNhap(graph: FlowGraph): string[] {
  const ten = new Set<string>();
  for (const n of graph.nodes) {
    if (n.kind !== "condition") continue;
    if (n.rule.kind === "ranges") ten.add(n.rule.field);
    else for (const b of n.branches) for (const c of b.when ?? []) ten.add(c.field);
  }
  ten.delete("");
  return [...ten];
}

const trong = (v: unknown) => v === undefined || v === null || v === "";

function giaTriDangCo(field: string, v: unknown, truong: readonly TruongLoai[], nc: NguCanh): string {
  if (trong(v)) return "để trống";
  return giaTriChu({ field, op: "eq", value: v as FlowCondition["value"] }, truong.find((t) => t.name === field), nc.ten);
}

interface LyDo { re: string; nhanh: string; cau: string[]; ket: string | null }

/** Vì sao đường đi vào nhánh đó, theo đúng phép thử máy chủ dùng. */
function lyDoCua(graph: FlowGraph, route: Trial["route"], record: Record<string, unknown>, within: WithinUnit, nc: NguCanh): LyDo[] {
  const nodes = indexNodes(graph);
  const ra: LyDo[] = [];
  const dang = (f: string) => `${tenTruong(nc.truong, f)} đang ${trong(record[f]) ? "" : "là "}${giaTriDangCo(f, record[f], nc.truong, nc)}`;
  for (const id of route.nodes) {
    const node = nodes.get(id);
    if (node?.kind !== "condition") continue;
    const khoa = route.choices[id];
    const i = node.branches.findIndex((b) => b.key === khoa);
    const chon = node.branches[i];
    if (!chon) continue;
    const ten = (o: number) => tenNhanh(node as ConditionNode, o, nc.truong, nc.ten);
    const cau: string[] = [];
    if (node.rule.kind === "ranges") {
      cau.push(dang(node.rule.field));
      if (trong(record[node.rule.field])) cau.push("Trường để trống thì vào nhánh đã chọn ở tab Khác");
    } else {
      node.branches.slice(0, i).forEach((b, o) => {
        if (!b.active) { cau.push(`Nhánh "${ten(o)}" đang tắt`); return; }
        const hong = (b.when ?? []).find((c) => !conditionsHold([c], record, within));
        if (hong) cau.push(`Không vào "${ten(o)}" vì cần ${cauDieuKien(hong, nc.truong, nc.ten)}, ${dang(hong.field)}`);
      });
      if (chon.when?.length) {
        for (const c of chon.when) cau.push(`Đạt ${cauDieuKien(c, nc.truong, nc.ten)}, ${dang(c.field)}`);
      } else if (i === node.branches.length - 1) cau.push("Không nhánh nào phía trên đạt");
      else cau.push("Nhánh này chưa đặt điều kiện nên nhận tất cả");
    }
    ra.push({
      re: id, nhanh: ten(i), cau,
      ket: chon.end === "approve" ? "Đi hết nhánh này thì duyệt xong luôn." : chon.end === "refuse" ? "Nhánh này không cho gửi duyệt." : null,
    });
  }
  return ra;
}

export interface DapThu { cu: boolean; kq: Trial | null; loi: string | null }

/** Hỏi máy chủ chứng từ này đi đường nào (đợi 300 ms sau lần gõ cuối). Đường và giá trị đã đọc lấy từ
 *  câu trả lời để sơ đồ tô đúng như lúc gửi duyệt thật. */
export function useThu(token: string, loai: string, graph: FlowGraph, state: TrangThu, mo: boolean): DapThu {
  const hoi = JSON.stringify([graph, state]);
  const [dap, setDap] = useState<{ hoi: string; kq: Trial | null; loi: string | null }>({ hoi: "", kq: null, loi: null });
  useEffect(() => {
    if (!mo) return;
    let song = true;
    const hen = window.setTimeout(() => {
      duyetApi.trial(token, loai, {
        definition: graph,
        values: state.record,
        ...(state.documentId ? { documentId: state.documentId } : {}),
        ...(state.rejectAt ? { rejectAt: state.rejectAt } : {}),
      }).then(
        (kq) => { if (song) setDap({ hoi, kq, loi: null }); },
        (e: unknown) => {
          if (song) setDap({ hoi, kq: null, loi: e instanceof Error && e.message ? e.message : "Không thử được lúc này." });
        },
      );
    }, 300);
    return () => { song = false; window.clearTimeout(hen); };
  }, [hoi, mo]); // eslint-disable-line react-hooks/exhaustive-deps -- `hoi` đại diện cho sơ đồ và giá trị
  return { cu: dap.hoi !== hoi, kq: dap.kq, loi: dap.loi };
}

/** Đường được tô: chỉ khi máy chủ đã trả lời cho đúng bản đang sửa. */
export function duongDaTraLoi(mo: boolean, dap: DapThu): ReadonlySet<string> | undefined {
  return mo && !dap.cu && dap.kq ? new Set(dap.kq.route.nodes) : undefined;
}

export function Thu({ graph, nc, dap, within, tenBuocCua, state, onDoi, onDong }: {
  graph: FlowGraph;
  nc: NguCanh;
  dap: DapThu;
  within: WithinUnit;
  /** Tên đang hiện trên thẻ của một bước (bước chưa đặt tên thì là tên tự sinh). */
  tenBuocCua: (id: string) => string;
  state: TrangThu;
  onDoi: (s: TrangThu) => void;
  onDong: () => void;
}) {
  const nhap: NguCanh = { ...nc, chiXem: false };
  const mau = useTai<SampleDoc[]>(`mau:${nc.loai}`, () => duyetApi.samples(nc.token, nc.loai));

  const dat = (f: string, v: unknown) => {
    const record = { ...state.record };
    if (trong(v)) delete record[f];
    else record[f] = v;
    onDoi({ ...state, record });
  };
  const o = (f: string) => {
    const t = nc.truong.find((x) => x.name === f);
    const v = state.record[f];
    const nhan = tenTruong(nc.truong, f);
    if (t?.kind === "boolean") {
      return <Select portal ariaLabel={nhan} placeholder="Chưa chọn" value={String(v ?? "")} onChange={(x) => dat(f, x)}
        options={[{ value: "true", label: "Có" }, { value: "false", label: "Không" }]} />;
    }
    if (t?.ref === "user") {
      return <ChonNhieuNguoi nc={nhap} ids={v ? [String(v)] : []} onDoi={(ids) => dat(f, ids.at(-1) ?? "")} />;
    }
    if (t?.ref === "unit") {
      return <Select portal searchable ariaLabel={nhan} placeholder="Chọn phòng" value={String(v ?? "")} onChange={(x) => dat(f, x)}
        options={nc.phong.map((p) => ({ value: p.id, label: p.name }))} />;
    }
    if (t && laDanhMuc(t)) {
      return <ChonDanhMuc nc={nhap} truong={t} ids={v ? [String(v)] : []} nhieu={false} onDoi={(ids) => dat(f, ids[0] ?? "")} />;
    }
    if (t?.options) {
      return <Select portal ariaLabel={nhan} placeholder="Chưa chọn" value={String(v ?? "")} onChange={(x) => dat(f, x)}
        options={t.options.map((x) => ({ value: x.value, label: x.title }))} />;
    }
    if (laNgay(t)) return <ChonNgay xoaDuoc aria-label={nhan} value={String(v ?? "")} onChange={(x) => dat(f, x)} />;
    if (laSo(t)) {
      return t?.money
        ? <OTien nhan={nhan} khoa={false} tien value={typeof v === "number" ? v : undefined} onChange={(x) => dat(f, x)} />
        : <OSo nhan={nhan} value={typeof v === "number" ? v : null} onChange={(x) => dat(f, x)} />;
    }
    return <input className="input" aria-label={nhan} value={String(v ?? "")} onChange={(e) => dat(f, e.target.value)} />;
  };

  const cac = truongCanNhap(graph);
  const buoc = graph.nodes.filter((n) => n.kind === "step");
  const kq = dap.kq;
  const lyDo = kq ? lyDoCua(graph, kq.route, { ...state.record, ...kq.route.values }, within, nc) : [];
  return (
    <section className="qtl__bang" aria-label="Thử với chứng từ">
      <div className="qtl__bang-dau">
        <h2>Thử với chứng từ</h2>
        <button type="button" className="qtl__nut-icon" aria-label="Đóng" onClick={onDong}><X size={18} /></button>
      </div>
      <div className="qtl__bang-than">
        <div className="qtl__truong">
          <span className="qtl__nhan">Chứng từ mẫu</span>
          <Select portal ariaLabel="Chứng từ mẫu" value={state.documentId}
            options={[{ value: "", label: "Tự nhập giá trị" }, ...(mau.data ?? []).map((d) => ({
              value: d.id, label: d.number ?? d.id, sub: d.createdByName ?? undefined,
            }))]}
            onChange={(id) => {
              const d = mau.data?.find((x) => x.id === id);
              onDoi({ ...state, documentId: id, record: { ...d?.values } });
            }} />
        </div>
        {!state.documentId && cac.map((f) => (
          <div key={f} className="qtl__truong">
            <span className="qtl__nhan">{tenTruong(nc.truong, f)}</span>
            {o(f)}
          </div>
        ))}
        <div className="qtl__truong">
          <span className="qtl__nhan">Giả sử bước này từ chối</span>
          <Select portal ariaLabel="Giả sử bước này từ chối" value={state.rejectAt}
            options={[{ value: "", label: "Không giả sử" }, ...buoc.map((b) => ({
              value: b.id, label: tenBuocCua(b.id),
            }))]}
            onChange={(rejectAt) => onDoi({ ...state, rejectAt })} />
        </div>

        {lyDo.length > 0 && (
          <div className="qtl__thu-khoi">
            <h3>Vì sao đi đường này</h3>
            {lyDo.map((l) => (
              <div key={l.re} className="qtl__hop">
                <span>Vào nhánh "{l.nhanh}"</span>
                {l.cau.map((c, i) => <p key={i} className="qtl__phu">{c}</p>)}
                {l.ket && <p className="qtl__loi-o">{l.ket}</p>}
              </div>
            ))}
          </div>
        )}

        <div className={`qtl__thu-khoi${dap.cu ? " is-cu" : ""}`} aria-live="polite">
          <h3>Ai duyệt</h3>
          {dap.loi ? <p className="qtl__loi-o">{dap.loi}</p>
            : !kq ? <p className="qtl__phu">Đang tính…</p>
              : kq.refused ? <p className="qtl__loi-o">{kq.refused.message || "Không cho gửi duyệt theo nhánh này."}</p>
                : !kq.steps.length ? <p className="qtl__phu">Không có bước duyệt nào, chứng từ được duyệt ngay.</p>
                  : (
                    <ol className="qtl__thu-ds">
                      {kq.steps.map((s) => (
                        <li key={s.index} className="qtl__hop">
                          <span>{s.title || tenBuocCua(s.node)}</span>
                          {s.status === "skipped" ? <p className="qtl__phu">Bỏ qua vì không có người</p>
                            : s.status === "error" || !s.members.length ? <p className="qtl__loi-o">Chưa tìm ra người duyệt</p>
                              : s.members.map((m) => (
                                <p key={m.id} className="qtl__phu">
                                  {m.name ?? nc.ten.nguoi(m.id)}
                                  {m.delegate ? ` (ủy quyền cho ${m.delegate.name ?? nc.ten.nguoi(m.delegate.id)})` : ""}
                                </p>
                              ))}
                        </li>
                      ))}
                    </ol>
                  )}
          {kq?.rejected && (
            <p className="qtl__loi-o">
              {kq.rejected.target === "submitter" || kq.rejected.target === "start" ? "Từ chối ở đây thì chứng từ về người lập."
                : kq.rejected.target === "end" ? `Từ chối ở đây thì ${(nc.ket ?? KET_MAC_DINH).sentence}.`
                  : kq.rejected.target === "choose" ? "Từ chối ở đây thì người từ chối chọn bước quay về."
                    : `Từ chối ở đây thì quay về bước ${tenBuocCua(kq.rejected.target)}.`}
              {kq.rejected.target === "end" ? "" : kq.rejected.resubmit === "restart" ? " Gửi lại thì duyệt từ đầu." : " Gửi lại thì duyệt tiếp từ bước đó."}
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
