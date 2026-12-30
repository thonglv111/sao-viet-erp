// Tab Lượt chạy: mọi lượt duyệt của mọi loại chứng từ, đang chờ xếp trước. Tìm, lọc và phân trang ở máy
// chủ. Bấm một dòng mở ngăn bên phải. Theo `runs.tsx` của qt-mold.
import { useEffect, useState } from "react";
import { FileText, Search } from "lucide-react";

import { duyetApi, type FlowRow, type RunCounts, type RunRow, type RunsPage, type RunView, type StuckCode } from "../../api/duyet";
import { useAuth } from "../../auth/useAuth";
import { tenBuocRieng } from "../../components/duyet/duongDi";
import { EmptyState } from "../../components/EmptyState";
import { ChonCot, useCauHinhLuoi, type CotLuoi } from "../../components/LuoiDs";
import { PhanTrangDayDu } from "../../components/PhanTrangDayDu";
import { khoangKy, type KyDS } from "../thanh-loc/ky-danh-sach";
import { ThanhLoc } from "../thanh-loc/ThanhLoc";
import type { DieuKien } from "../thanh-loc/thanh-loc";
import { Chip, useTai, type SacChip } from "./chung";
import { ChuaMo } from "./ChuaMo";
import { NganLuot } from "./NganLuot";
import type { NavParams } from "../../components/AppShell";

export const VI_KET: Record<StuckCode, string> = {
  nobody: "Không còn ai để duyệt",
  locked: "Người duyệt đã bị khóa tài khoản",
  overdue: "Quá hạn duyệt",
  noUnit: "Người lập chưa thuộc đơn vị nào",
  longWait: "Chờ lâu hơn bình thường",
};

export const TRANG_LUOT: Record<string, { ten: string; sac: SacChip }> = {
  running: { ten: "Đang chờ", sac: "vang" },
  approved: { ten: "Đã duyệt", sac: "la" },
  rejected: { ten: "Bị từ chối", sac: "do" },
  returned: { ten: "Bị trả lại", sac: "cam" },
  withdrawn: { ten: "Đã rút lại", sac: "xam" },
  cancelled: { ten: "Đã hủy", sac: "xam" },
};
export const trangLuot = (s: string) => TRANG_LUOT[s] ?? { ten: "Đã dừng", sac: "xam" as SacChip };

/** Khoảng đã chờ, nói gọn: "35 phút", "2 giờ", "3 ngày". */
export function daCho(iso: string | null | undefined): string {
  if (!iso) return "";
  const phut = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  if (phut < 60) return `${phut} phút`;
  if (phut < 48 * 60) return `${Math.floor(phut / 60)} giờ`;
  return `${Math.floor(phut / 1440)} ngày`;
}

const hai = (n: number) => String(n).padStart(2, "0");
export function lucGui(iso: string): string {
  const d = new Date(iso);
  return `${hai(d.getHours())}:${hai(d.getMinutes())} ${hai(d.getDate())}/${hai(d.getMonth() + 1)}/${d.getFullYear()}`;
}

type Cot = CotLuoi & { w?: number };
const COT: Cot[] = [
  { key: "so", label: "Chứng từ", coDinh: true, w: 170 },
  { key: "lap", label: "Người lập", w: 180 },
  { key: "dau", label: "Đang ở" },
  { key: "cho", label: "Chờ", w: 190 },
  { key: "gui", label: "Gửi lúc", w: 150 },
];

export function LuotChay({ suaDuoc, luot, onLuot, onMoLoai, onMo }: {
  suaDuoc: boolean;
  luot: string | null;
  onLuot: (id: string | null) => void;
  onMoLoai: (loai: string, buoc?: string) => void;
  onMo?: (man: string, params?: NavParams) => void;
}) {
  const token = useAuth().token!;
  const [view, setView] = useState<RunView>("waiting");
  const [tim, setTim] = useState("");
  const [q, setQ] = useState("");
  const [loai, setLoai] = useState<string | undefined>();
  const [ky, setKy] = useState<KyDS>({ loai: "tat_ca", moc: "gui" });
  const [size, setSize] = useState(25);
  // Máy chủ phân trang bằng con trỏ: giữ con trỏ của các trang đã qua để lùi lại được.
  const [moc, setMoc] = useState<string[]>([]);
  const [trang, setTrang] = useState(1);
  const veDau = () => { setTrang(1); setMoc([]); };
  useEffect(() => {
    if (tim.trim() === q) return;
    const hen = window.setTimeout(() => { setQ(tim.trim()); setTrang(1); setMoc([]); }, 300);
    return () => window.clearTimeout(hen);
  }, [tim, q]);

  const khoang = khoangKy(ky);
  const con = trang > 1 ? moc[trang - 2] : undefined;
  const loc = { view, type: loai, q: q || undefined, cursor: con, limit: size, from: khoang?.tu, to: khoang?.den };
  const tai = useTai<RunsPage>(`luot:${JSON.stringify(loc)}`, () => duyetApi.runs(token, loc));
  const dem = useTai<RunCounts>(`dem:${luot ?? ""}`, () => duyetApi.runCounts(token));
  const cacLoai = useTai<FlowRow[]>("loai", () => duyetApi.types(token));

  const luoi = useCauHinhLuoi("qtd-luot");
  const cot = luoi.rongHien(luoi.xep(COT).filter((c) => !luoi.an.has(c.key)));
  const items = tai.data?.items ?? [];
  const tiep = tai.data?.nextCursor ?? null;
  const tenLoai = (k: string) => cacLoai.data?.find((l) => l.type === k)?.title ?? k;

  const dieuKien: DieuKien<string | undefined>[] = [{
    khoa: "loai", nhan: "Loại chứng từ", icon: FileText, kieu: "mot", tim: true,
    giaTri: (cacLoai.data ?? []).map((l) => ({ value: l.type, nhan: l.title })),
    doc: (l) => l, ghi: (_l, v) => v,
  }];
  const CAC: { id: RunView; ten: string; so?: number; itNhat?: boolean }[] = [
    { id: "waiting", ten: "Đang chờ", so: dem.data?.waiting, itNhat: dem.data?.waitingCapped },
    { id: "stuck", ten: "Kẹt", so: dem.data?.stuck, itNhat: dem.data?.stuckCapped },
    { id: "done", ten: "Đã xong" },
    { id: "all", ten: "Tất cả" },
  ];
  const goiY = view === "stuck" ? dem.data?.hint : null;
  const dangLoc = Boolean(q || loai || khoang);

  const o = (key: string, r: RunRow) => {
    if (key === "so") {
      return <span className="qtd__hai-dong"><span className="qtd__so">{r.number ?? "Chưa có số"}</span><span>{r.typeTitle ?? tenLoai(r.type)}</span></span>;
    }
    if (key === "lap") return r.submitter.name ?? "Người đã nghỉ";
    if (key === "dau") {
      if (r.status !== "running") return <Chip sac={trangLuot(r.status).sac} cham>{trangLuot(r.status).ten}</Chip>;
      return (
        <span className="qtd__hai-dong">
          {r.active.map((a) => (
            <span key={a.index} className="qtd__dang-o">
              {/* Bước chưa đặt tên lưu tên là danh sách người: nhãn người bên dưới đã nói đủ. */}
              {(!a.people.length || tenBuocRieng(a.title, a.members?.map((name) => ({ name })) ?? a.people)) && <span>{a.title}</span>}
              <span>{a.people.length ? a.people.map((p) => <span key={p.id} className="qtd__the">{p.name ?? "Người đã nghỉ"}</span>) : "Chưa có người"}</span>
            </span>
          ))}
        </span>
      );
    }
    if (key === "cho") {
      if (r.status !== "running") return null;
      return (
        <span className="qtd__cho">
          {daCho(r.waitingSince ?? r.submittedAt)}
          {r.stuck ? <Chip sac="do" cham title={VI_KET[r.stuck.code]}>Kẹt</Chip>
            : r.overdueSince ? <Chip sac="cam" cham>Quá hạn</Chip> : null}
        </span>
      );
    }
    return lucGui(r.submittedAt);
  };

  return (
    <div className="qtd__bang-khoi">
      <ChuaMo suaDuoc={suaDuoc} onDaMo={() => { tai.nap(); dem.nap(); }} />

      <div className="qtd__thanh">
        <label className="qtd__tim">
          <Search size={15} aria-hidden="true" />
          <input value={tim} placeholder="Tìm số chứng từ hoặc người lập" aria-label="Tìm số chứng từ hoặc người lập"
            onChange={(e) => setTim(e.target.value)} />
        </label>
        <div className="qtd__segs" role="group" aria-label="Lọc theo tình trạng">
          {CAC.map((c) => (
            <button key={c.id} type="button" className={`seg${view === c.id ? " is-active" : ""}`} aria-pressed={view === c.id}
              onClick={() => { setView(c.id); veDau(); }}>
              {c.ten}{c.so !== undefined && (
                <span className="chip-count" title={c.itNhat ? `Ít nhất ${c.so} lượt` : undefined}>{c.so}{c.itNhat && "+"}</span>
              )}
            </button>
          ))}
        </div>
        <ThanhLoc ky={ky} moc={[["gui", "Ngày gửi"]]} onKy={(k) => { setKy(k); veDau(); }}
          dieuKien={dieuKien} loc={loai} onLoc={(l) => { setLoai(l); veDau(); }} />
        <span className="qtd__cot-nut"><ChonCot cot={COT} {...luoi.chonCot} ghim={undefined} onGhim={undefined} /></span>
      </div>

      {goiY && (
        <div className="qtd__goi-y">
          <span>{goiY.count} trên {goiY.of} lượt kẹt đều ở bước {goiY.title} của {tenLoai(goiY.type)}.</span>
          {suaDuoc && <button type="button" className="btn btn--secondary" onClick={() => onMoLoai(goiY.type, goiY.node)}>Sửa bước này</button>}
        </div>
      )}

      {tai.loi ? <EmptyState trangThai="loi" loi={tai.loi} onThuLai={tai.nap} />
        : !tai.data ? <EmptyState trangThai="dang-tai" nhanTai="Đang tải lượt chạy" />
          : !items.length ? (
            <EmptyState 
              title={dangLoc ? "Chưa có lượt nào khớp bộ lọc" : view === "stuck" ? "Chưa có lượt nào bị kẹt" : view === "waiting" ? "Chưa có lượt nào đang chờ" : "Chưa có lượt nào"}
              sub={dangLoc ? "Đổi từ khóa, loại chứng từ hoặc khoảng ngày." : "Lượt duyệt hiện ở đây khi có chứng từ được gửi duyệt."} />
          ) : (
            <div className="qtd__khung" data-khong-the="">
              <table className="qtd__bang qtd__bang--the">
                <thead>
                  <tr>{cot.map((c) => <th key={c.key} style={c.w ? { width: c.w } : undefined}>{c.label}</th>)}</tr>
                </thead>
                <tbody>
                  {items.map((r) => (
                    <tr key={r.id} className={`qtd__dong${luot === r.id ? " is-chon" : ""}`} tabIndex={0} onClick={() => onLuot(r.id)}
                      onKeyDown={(e) => { if (e.key === "Enter") onLuot(r.id); }}>
                      {cot.map((c) => <td key={c.key} data-nhan={c.label}>{o(c.key, r)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      {tai.data && (items.length > 0 || trang > 1) && (
        <PhanTrangDayDu trang={trang} size={size} tong={null} conNua={Boolean(tiep)} soDong={items.length} loading={tai.dangTai}
          onTrang={(p) => {
            if (p > trang && tiep) setMoc((m) => [...m.slice(0, trang - 1), tiep]);
            setTrang(p);
          }}
          onSize={(s) => { setSize(s); veDau(); }} donVi="lượt" />
      )}

      {luot && <NganLuot key={luot} id={luot} suaDuoc={suaDuoc} onDong={() => onLuot(null)} onMoLoai={onMoLoai} onMo={onMo} />}
    </div>
  );
}


