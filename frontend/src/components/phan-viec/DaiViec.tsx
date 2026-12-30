// Dải việc đầu một màn lập mở từ việc được giao (theo `work-form-bar.tsx` của qt-mold): một chuỗi người nối
// nhau từ lúc lập chứng từ nguồn tới bộ phận nhận tiếp; nút "Trả lại việc" đứng ở chân màn lập.
import { useCallback, useEffect, useState } from "react";
import { Undo2 } from "lucide-react";

import { useCan } from "../../auth/permissions";
import { viecDuocGiaoApi, type DuongViec, type ViecDuocGiao } from "../../api/viecDuocGiao";
import { nhacHopThu, SU_KIEN_HOP_THU } from "../../lib/demHopThu";
import { phatToast } from "../../lib/toastNoi";
import { fmtDate, fmtDateTimePhut } from "../../utils/format";
import { docThamSoMan, useDongBoUrl } from "../../pages/ke-toan/shared/urlMan";
import { ConfirmDialog } from "../ConfirmDialog";
import { AnhNguoi } from "../duyet/ChuoiNguoi";
import { moQuyTrinh, TEN_NGUON } from "./lamViec";
import "./dai-viec.css";

/** Phân hệ của chứng từ nguồn: thiếu quyền Xem thì không đưa nút mở. */
const PHAN_HE_NGUON: Record<string, string> = {
  bao_gia: "bao_gia", don_hang_ban: "don_hang_ban", yeu_cau_kho: "kho",
  yeu_cau_mua_hang: "yeu_cau_mua_hang", don_mua_hang: "thu_mua", dot_nhan_hang: "thu_mua",
};

const loiCua = (e: unknown) => (e instanceof Error ? e.message : "Chưa thực hiện được. Thử lại.");

export interface ViecTrenPhieu {
  viecId: number | null;
  du: (ViecDuocGiao & { duong: DuongViec & { source: { customerId?: number | null; supplierId?: number | null } } }) | null;
  loi: boolean;
  /** Rời việc: màn về lại bình thường. */
  bo: () => void;
}

/** Việc mà màn `man` đang làm. Nằm trên địa chỉ (`workItem`) nên tải lại trang vẫn đúng việc. */
export function useViecTrenPhieu(token: string | null, man: string, viecMo?: number | null): ViecTrenPhieu {
  const [viecId, setViecId] = useState<number | null>(
    () => viecMo ?? (Number(docThamSoMan(man)?.get("workItem")) || null));
  useEffect(() => { if (viecMo) setViecId(viecMo); }, [viecMo]);
  useDongBoUrl(man, { workItem: viecId ? String(viecId) : undefined });

  const [du, setDu] = useState<ViecTrenPhieu["du"]>(null);
  const [loi, setLoi] = useState(false);
  const [lan, setLan] = useState(0);
  const taiLai = useCallback(() => setLan((n) => n + 1), []);
  useEffect(() => {
    window.addEventListener(SU_KIEN_HOP_THU, taiLai);
    return () => window.removeEventListener(SU_KIEN_HOP_THU, taiLai);
  }, [taiLai]);
  useEffect(() => {
    if (!token || !viecId) { setDu(null); setLoi(false); return; }
    let song = true;
    Promise.all([viecDuocGiaoApi.xem(token, viecId), viecDuocGiaoApi.duong(token, viecId)])
      .then(([viec, duong]) => { if (song) { setDu({ ...viec, duong }); setLoi(false); } })
      .catch(() => { if (song) { setDu(null); setLoi(true); } });
    return () => { song = false; };
  }, [token, viecId, lan]);

  const bo = useCallback(() => { setViecId(null); setDu(null); }, []);
  // Vừa đổi việc thì số liệu cũ không còn nói về việc này.
  return { viecId, du: du?.item.id === viecId ? du : null, loi, bo };
}

/** Câu nói khi việc không còn làm được; `null` = vẫn đang là việc của người này. */
function hetViec(du: NonNullable<ViecTrenPhieu["du"]>, toiId: number | null): string | null {
  if (du.item.status === "done") {
    const { doneBy, doneAt } = du.item;
    if (doneBy && doneBy.id === toiId) return null; // tự mình vừa làm xong thì không có gì phải báo
    const luc = doneAt ? ` lúc ${fmtDateTimePhut(doneAt)}` : "";
    return doneBy ? `${doneBy.name} đã làm xong việc này${luc}. Không cần lập nữa.`
      : `Việc này đã xong${luc}. Không cần lập nữa.`;
  }
  if (du.item.status === "cancelled") return "Việc này đã hủy.";
  if (du.item.status !== "assigned" || du.item.assignee?.id !== toiId)
    return "Việc này không còn của bạn: đã trả lại hoặc chuyển người khác.";
  return null;
}

interface Moc {
  key: string;
  nguoi: { id: number; name: string } | null;
  ten: string;
  duoi: string;
  nay?: boolean;
}

/** Chuỗi người của việc: lập chứng từ nguồn → từng người duyệt → người giao → người làm → bộ phận nhận tiếp. */
function cacMoc({ item: v, duong }: NonNullable<ViecTrenPhieu["du"]>, het: boolean): Moc[] {
  const ds: Moc[] = [];
  const { made, approvals = [] } = duong.source;
  if (made) {
    const nguon = TEN_NGUON[v.source.type];
    ds.push({
      key: "lap", nguoi: made, ten: made.name,
      duoi: made.kind === "confirm" ? (made.at ? `Chốt đơn ${fmtDate(made.at)}` : "Chốt đơn")
        : made.kind === "receive" ? "Nhận hàng" : `Lập ${nguon ? nguon.toLowerCase() : "chứng từ"}`,
    });
  }
  for (const d of approvals) ds.push({ key: `duyet-${d.id}`, nguoi: d, ten: d.name, duoi: `Duyệt ${fmtDate(d.at)}` });
  // Máy giao hay tự nhận thì không có mốc người giao.
  if (v.assignedBy && v.assignedBy.id !== v.assignee?.id) {
    ds.push({ key: "giao", nguoi: v.assignedBy, ten: v.assignedBy.name,
      duoi: v.assignedAt ? `Giao ${fmtDateTimePhut(v.assignedAt)}` : "Giao việc" });
  }
  if (v.assignee) ds.push({ key: "lam", nguoi: v.assignee, ten: v.assignee.name, duoi: v.title, nay: !het && v.status !== "done" });
  for (const b of duong.next) {
    const moi = { key: `toi-${b.unit}-${b.title}`, nguoi: null, ten: b.unit ?? b.title, duoi: b.unit ? b.title : "Bước kế" };
    if (!ds.some((m) => m.key === moi.key)) ds.push(moi);
  }
  return ds;
}

export function DaiViec({ viec, toiId, onMo }: {
  viec: ViecTrenPhieu;
  toiId: number | null;
  onMo?: (nav: string, params?: Record<string, unknown>) => void;
}) {
  const can = useCan();
  if (viec.loi) {
    return (
      <div className="dv dv--het" role="status">
        Không mở được việc này: có thể đã trả lại hoặc chuyển người khác.
      </div>
    );
  }
  if (!viec.du) return null;
  const { source } = viec.du.item;
  const quyTrinh = can(PHAN_HE_NGUON[source.type] ?? source.type, "read") ? moQuyTrinh(source) : null;
  // Chỉ gọi "Xem quy trình" khi thật sự mở đúng tab đó; nguồn không có tab thì gọi tên chứng từ.
  const chuMo = quyTrinh?.params.quyTrinh ? "Xem quy trình" : `Xem ${TEN_NGUON[source.type]?.toLowerCase() ?? "chứng từ"}`;
  const het = hetViec(viec.du, toiId);
  return (
    <section className="dv" aria-label="Việc đang làm">
      {het && <p className="dv__het" role="status">{het}</p>}
      <ol className="dv__chuoi">
        {cacMoc(viec.du, !!het).map((m, i) => (
          <li key={m.key} className={m.nay ? "dv__moc is-nay" : "dv__moc"}>
            {i > 0 && <span className="dv__noi" aria-hidden="true" />}
            {m.nguoi && <AnhNguoi nguoi={{ id: String(m.nguoi.id), name: m.nguoi.name }} />}
            <span className="dv__chu">
              <span className="dv__ten">{m.ten}</span>
              <span className="dv__duoi">{m.duoi}</span>
            </span>
          </li>
        ))}
      </ol>
      {quyTrinh && onMo && (
        <button type="button" className="dv__xem" onClick={() => onMo(quyTrinh.nav, { ...quyTrinh.params })}>
          {chuMo}
        </button>
      )}
    </section>
  );
}

/** "Trả lại việc" ở chân màn lập, cho người đang giữ việc. Trả xong thì gọi `onXong`. */
export function NutTraViec({ token, viec, onXong }: { token: string; viec: ViecTrenPhieu; onXong: () => void }) {
  const [mo, setMo] = useState(false);
  const [lyDo, setLyDo] = useState("");
  const [dangGui, setDangGui] = useState(false);
  const du = viec.du;
  if (!du?.actions.giveBack) return null;

  async function tra() {
    setDangGui(true);
    try {
      await viecDuocGiaoApi.traLai(token, du!.item.id, lyDo.trim());
      phatToast("Đã trả lại.", "ok");
      setMo(false);
      nhacHopThu();
      onXong();
    } catch (e) {
      phatToast(loiCua(e), "warn");
      nhacHopThu();
    } finally {
      setDangGui(false);
    }
  }

  return (
    <>
      <button type="button" className="btn btn--secondary dv-tra" onClick={() => setMo(true)}>
        <Undo2 size={16} aria-hidden="true" /> Trả lại việc
      </button>
      <ConfirmDialog open={mo} title="Trả lại việc" confirmLabel="Trả lại" cancelLabel="Thôi"
        busy={dangGui} confirmDisabled={!lyDo.trim()} closeOnBackdrop={false} onCancel={() => setMo(false)}
        onConfirm={() => void tra()}>
        <label className="dv-lydo">
          <span>Lý do trả lại (bắt buộc)</span>
          <textarea autoFocus rows={3} maxLength={500} value={lyDo} onChange={(e) => setLyDo(e.target.value)} />
        </label>
      </ConfirmDialog>
    </>
  );
}
