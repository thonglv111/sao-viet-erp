// Ngăn một lượt chạy: ai gửi gì lúc nào, đang đứng ở đâu (kẹt thì nói vì sao và lối ra), đường đã đi trên
// sơ đồ và nhật ký từng người duyệt. Theo `run-detail.tsx` của qt-mold.
import { ExternalLink } from "lucide-react";
import { useMemo, useState } from "react";

import {
  duyetApi, type PhongChon, type RoleHolders, type RunDetail, type TruongLoai, type TypeFlow,
} from "../../api/duyet";
import { useAuth } from "../../auth/useAuth";
import { tenBuocRieng } from "../../components/duyet/duongDi";
import { EmptyState } from "../../components/EmptyState";
import { NganPhai } from "../ke-toan/shared/NganPhai";
import { Chip, useTai, type SacChip } from "./chung";
import { taoMoTa, type TenGoi } from "./luong/chu";
import { gomNhanh, NHANH_KHAC, taiTenDanhMuc } from "./luong/duongChay";
import { SoDo } from "./luong/SoDo";
import type { NavParams } from "../../components/AppShell";
import { money } from "../../utils/format";
import { daCho, lucGui, trangLuot, VI_KET } from "./LuotChay";
import "./luong/luong.css";
import "../ke-toan/ke-toan.css";

const TRANG_BUOC: Record<string, { ten: string; sac: SacChip }> = {
  waiting: { ten: "Chưa tới", sac: "xam" },
  active: { ten: "Đang chờ", sac: "vang" },
  passed: { ten: "Đã qua", sac: "la" },
  carried: { ten: "Đã duyệt từ lần trước", sac: "la" },
  skipped: { ten: "Bỏ qua", sac: "slate" },
  rejected: { ten: "Từ chối", sac: "do" },
};
const TRANG_NGUOI: Record<string, string> = {
  pending: "đang chờ duyệt", queued: "chưa tới lượt", approved: "đã duyệt", rejected: "đã từ chối",
  notNeeded: "không cần duyệt nữa", cancelled: "đã hủy", transferred: "đã chuyển người khác",
};

/** Vì sao kẹt, nói gọn để vừa trong một khối. */
const KET_GON: Record<string, string> = {
  nobody: "không còn ai duyệt", locked: "người duyệt bị khóa", overdue: "quá hạn", noUnit: "chưa thuộc phòng nào", longWait: "chờ quá lâu",
};
const gioNgan = (iso: string) => lucGui(iso).replace(/\/\d{4}$/, "");

/** Dòng hai và viền của từng bước trên sơ đồ của một lượt. */
export function tinhTrangBuoc(d: RunDetail) {
  const ra = new Map<string, { chu: string; loai: "qua" | "cho" | "ket" | "chua" }>();
  for (const b of d.levels) {
    if (!b.node) continue;
    // Tên bước là chính danh sách người (bước chưa đặt tên) thì dòng hai không kê lại cả danh sách đó.
    const tenDaNeu = !tenBuocRieng(b.title, b.people);
    const ten = (ds: typeof b.people) => tenDaNeu && ds.length === b.people.length ? "" : ds.map((p) => p.name ?? "Người đã nghỉ").join(", ");
    if (b.status === "passed" || b.status === "carried") {
      const xong = b.people.filter((p) => p.status === "approved");
      const luc = xong.map((p) => p.decidedAt).filter(Boolean).sort().at(-1);
      ra.set(b.node, { chu: `Đã duyệt${ten(xong) ? `: ${ten(xong)}` : ""}${luc ? ` ${gioNgan(luc)}` : ""}`, loai: "qua" });
    } else if (b.status === "rejected") {
      ra.set(b.node, { chu: ["Từ chối", ten(b.people.filter((p) => p.status === "rejected"))].filter(Boolean).join(": "), loai: "ket" });
    } else if (b.status === "active") {
      const ket = d.run.stuck?.level === b.index ? d.run.stuck : null;
      const mo = b.people.filter((p) => p.status === "pending" || p.status === "queued");
      ra.set(b.node, ket
        ? { chu: `Kẹt ${daCho(ket.since ?? d.run.waitingSince)}: ${KET_GON[ket.code]}`, loai: "ket" }
        : { chu: `${tenDaNeu && mo.length === b.people.length ? "Đã chờ" : `Đang chờ ${ten(mo) || "người duyệt"} đã`} ${daCho(mo[0]?.createdAt ?? d.run.waitingSince)}`, loai: "cho" });
    } else {
      ra.set(b.node, b.status === "skipped" ? { chu: "Bỏ qua", loai: "chua" } : { chu: "Chưa tới", loai: "chua" });
    }
  }
  return ra;
}

interface Du { run: RunDetail; truong: TruongLoai[]; giu: RoleHolders; phong: PhongChon[]; flow: TypeFlow | null; muc: Record<string, string> }

const KHONG_SUA: ReadonlySet<string> = new Set();
const khong = () => {};

export function NganLuot({ id, suaDuoc, onDong, onMoLoai, onMo }: {
  id: string;
  suaDuoc: boolean;
  onDong: () => void;
  onMoLoai: (loai: string, buoc?: string) => void;
  onMo?: (man: string, params?: NavParams) => void;
}) {
  const token = useAuth().token!;
  const [tab, setTab] = useState("duong");
  const [chon, setChon] = useState<string | null>(null);
  const tai = useTai<Du>(`luot-ct:${id}`, async () => {
    const run = await duyetApi.run(token, id);
    const loai = run.run.type;
    const [truong, giu, phong, flow] = await Promise.all([
      duyetApi.fields(token, loai).catch(() => []), duyetApi.roleHolders(token, loai).catch(() => ({})),
      duyetApi.units(token).catch(() => []), duyetApi.flow(token, loai).catch(() => null),
    ]);
    const muc = run.graph ? await taiTenDanhMuc(token, loai, run.graph, truong) : {};
    return { run, truong, giu, phong, flow, muc };
  });
  const du = tai.data;

  const ten = useMemo<TenGoi>(() => {
    const nguoi = new Map(Object.entries(du?.flow?.refs.users ?? {}));
    for (const b of du?.run.levels ?? []) for (const p of b.people) if (p.name) nguoi.set(p.id, p.name);
    for (const v of Object.values(du?.giu ?? {})) for (const n of v.people) nguoi.set(n.id, n.name);
    return {
      nguoi: (x) => nguoi.get(x) ?? "Người đã nghỉ",
      vai: (x) => du?.giu[x]?.name ?? "vai trò không còn",
      phong: (x) => du?.phong.find((p) => p.id === x)?.name ?? du?.flow?.refs.units[x] ?? "đơn vị không còn",
      danhMuc: (f, x) => du?.muc[`${f}:${x}`] ?? "mục đã xóa",
    };
  }, [du]);

  const run = du?.run.run;
  const graph = du?.run.graph;
  const duongDi = du?.run.route?.nodes;
  const gon = useMemo(() => (graph ? gomNhanh(graph, duongDi) : null), [graph, duongDi]);
  const tinhTrang = useMemo(() => (du ? tinhTrangBuoc(du.run) : undefined), [du]);
  const moTa = useMemo(() => {
    if (!graph || !du) return null;
    const goc = taoMoTa(graph, du.truong, ten, du.giu);
    // Nhánh đã gom thì nói số nhánh; nhánh giữ lại đọc theo đủ sơ đồ, vì mốc của nó tính cả các nhánh khác.
    return {
      ...goc,
      nhanh: (node: Parameters<typeof goc.nhanh>[0], i: number) => {
        const khoa = node.branches[i]?.key;
        if (khoa === NHANH_KHAC) return `${gon?.gom.get(node.id) ?? 1} nhánh khác: không khớp`;
        const day = graph.nodes.find((n) => n.id === node.id);
        if (day?.kind !== "condition" && day?.kind !== "parallel") return goc.nhanh(node, i);
        return goc.nhanh(day, day.branches.findIndex((b) => b.key === khoa));
      },
    };
  }, [graph, du, ten, gon]);
  const tien = du?.run.amount;
  const trang = run ? trangLuot(run.status) : null;
  const dung = run?.active[0];
  // Bước chưa đặt tên lưu tên là danh sách người: chỗ nào đã kê người thì không nói lại tên đó.
  const oBuoc = (i: number | undefined, chu: string) => {
    const b = du?.run.levels.find((x) => x.index === i);
    const ten = b ? tenBuocRieng(b.title, b.people) : "";
    return ten ? `${chu}${ten}` : "";
  };
  const mo = du?.run.open;
  const nutMo = mo && onMo && (
    <button type="button" className="btn btn--secondary" onClick={() => onMo(mo.nav, mo.params as NavParams)}>
      <ExternalLink size={16} aria-hidden="true" />Mở chứng từ
    </button>
  );

  return (
    <NganPhai tieuDe={run?.number ?? "Lượt duyệt"} onDong={onDong}
      the={run && (run.stuck ? <Chip sac="do" cham>Kẹt</Chip> : <Chip sac={trang!.sac} cham>{trang!.ten}</Chip>)}
      tabs={[{ id: "duong", nhan: "Đường đi" }, { id: "nhat-ky", nhan: "Nhật ký" }]} tab={tab} onTab={setTab}>
      {tai.loi ? <EmptyState trangThai="loi" loi={tai.loi} onThuLai={tai.nap} />
        : !du || !run ? <EmptyState trangThai="dang-tai" nhanTai="Đang tải lượt duyệt" />
          : (
            <div className="qtd__form">
              <dl className="qtd__dl">
                <div><dt>Loại</dt><dd>{run.typeTitle ?? du.run.flow.title}</dd></div>
                <div><dt>Người lập</dt><dd>{run.submitter.name ?? "Người đã nghỉ"}</dd></div>
                {tien && <div><dt>{tien.title}</dt><dd>{money(Number(tien.value))}</dd></div>}
                <div><dt>Gửi lúc</dt><dd>{lucGui(run.submittedAt)}</dd></div>
              </dl>
              {run.stuck ? (
                <div className="qtd__ket" role="status">
                  <span>Kẹt {daCho(run.stuck.since)}{oBuoc(run.stuck.level, " ở bước ")}. {VI_KET[run.stuck.code]}.</span>
                  {suaDuoc && (
                    <button type="button" className="btn btn--primary"
                      onClick={() => onMoLoai(run.type, du.run.levels[run.stuck!.level]?.node ?? undefined)}>Sửa bước này</button>
                  )}
                  {nutMo}
                </div>
              ) : run.status === "running" && dung && !graph ? (
                <p className="qtd__mo">
                  Đang chờ{oBuoc(dung.index, " ở bước ")} được {daCho(run.waitingSince ?? run.submittedAt)}.
                </p>
              ) : run.endedAt ? <p className="qtd__mo">{trang!.ten} lúc {lucGui(run.endedAt)}.</p> : null}
              {!run.stuck && nutMo && <div>{nutMo}</div>}

              {tab === "duong" ? (
                <>
                  {gon && moTa ? (
                    <div className="qtd__so-do">
                      <SoDo graph={gon.graph} issues={[]} moTa={moTa} chon={chon} sua={KHONG_SUA}
                        tuChoiCua={null} zoom={0.85} chiXem onChon={setChon} onRe={khong} tinhTrang={tinhTrang}
                        duong={duongDi ? new Set(duongDi) : undefined} nhanhDi={du.run.route?.choices} />
                    </div>
                  ) : <p className="qtd__mo">Lượt này không lưu sơ đồ.</p>}
                  <ol className="qtd__buoc">
                    {du.run.levels.map((b) => {
                      const t = TRANG_BUOC[b.status] ?? { ten: b.status, sac: "xam" as SacChip };
                      return (
                        <li key={b.index}>
                          <span className="qtd__buoc-dau"><span>{tenBuocRieng(b.title, b.people) || "Duyệt"}</span><Chip sac={t.sac}>{t.ten}</Chip></span>
                          {b.people.map((p, i) => (
                            <span key={i} className="qtd__mo">
                              {p.name ?? "Người đã nghỉ"}
                              {b.status === "waiting" ? " sẽ duyệt" : b.status === "active" && p.status === "pending" ? "" : ` ${TRANG_NGUOI[p.status] ?? p.status}`}
                              {p.delegatedFrom ? ` duyệt thay ${p.delegatedFrom}` : ""}
                            </span>
                          ))}
                          {b.status === "skipped" && <span className="qtd__mo">Không tìm ra người duyệt</span>}
                        </li>
                      );
                    })}
                  </ol>
                </>
              ) : (
                <ol className="qtd__buoc">
                  {nhatKy(du.run).map((d, i) => (
                    <li key={i}><span>{d.cau}</span><span className="qtd__mo">{lucGui(d.luc)}</span></li>
                  ))}
                </ol>
              )}
            </div>
          )}
    </NganPhai>
  );
}

/** Các mốc của một lượt theo giờ: gửi, từng người quyết, kết thúc. */
function nhatKy(d: RunDetail): { luc: string; cau: string }[] {
  const ra = [{ luc: d.run.submittedAt, cau: `${d.run.submitter.name ?? "Người lập"} gửi duyệt` }];
  for (const b of d.levels) {
    if (!b.node) continue;
    const ten = tenBuocRieng(b.title, b.people);
    for (const p of b.people) {
      if (p.decidedAt) ra.push({ luc: p.decidedAt, cau: `${p.name ?? "Người đã nghỉ"} ${TRANG_NGUOI[p.status] ?? p.status}${ten ? ` bước ${ten}` : ""}` });
    }
  }
  if (d.run.endedAt) ra.push({ luc: d.run.endedAt, cau: trangLuot(d.run.status).ten });
  return ra.sort((a, b) => a.luc.localeCompare(b.luc));
}
