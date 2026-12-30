// Ngăn một việc được giao, theo `item-drawer.tsx` của qt-mold: đường đi của chứng từ từ người lập tới bộ
// phận sau, và những gì người đang xem làm được ở bước này ghim ở chân (máy chủ quyết nút nào hiện).
import { useCallback, useEffect, useState, type ReactNode } from "react";
import {
  Banknote, Building2, Download, ExternalLink, FileInput, FileText, Hammer, ReceiptText, ShoppingBasket, ShoppingCart,
  Truck, Wallet, Warehouse, X, type LucideIcon,
} from "lucide-react";

import { useTat } from "../../auth/permissions";
import { viecDuocGiaoApi, type CachNhanViec, type DuongViec, type ViecDuocGiao } from "../../api/viecDuocGiao";
import { nhacHopThu, SU_KIEN_HOP_THU } from "../../lib/demHopThu";
import { phatToast } from "../../lib/toastNoi";
import { luc } from "../../pages/cong-viec/chu";
import { chuNut, chuSo, chuThieuQuyen } from "../../pages/cong-viec/viecChu";
import { money } from "../../utils/format";
import type { NavParams } from "../AppShell";
import { ConfirmDialog } from "../ConfirmDialog";
import { AnhNguoi } from "../duyet/ChuoiNguoi";
import { EmptyState } from "../EmptyState";
import { ChonNguoi, xepNguoi, type UngVien } from "./ChonNguoi";
import { moDeLam, moNguon, TEN_NGUON } from "./lamViec";
import "../../pages/hop-thu/hop-thu.css";
import "./ngan-viec.css";

const loiCua = (e: unknown) => (e instanceof Error ? e.message : "Chưa thực hiện được. Thử lại.");

/** Mỗi khâu một biểu tượng và một sắc riêng (`STEP_LOOK` của qt-mold, theo bảng màu `--tt-*`). */
export const HINH_KHAU: Record<string, { hinh: LucideIcon; sac: string }> = {
  lap_don_ban: { hinh: ShoppingCart, sac: "cam" },
  lap_lenh_sx: { hinh: Hammer, sac: "vang" },
  lap_phieu_giao: { hinh: Truck, sac: "ngoc" },
  lap_hoa_don_ban: { hinh: ReceiptText, sac: "tim" },
  dat_mua: { hinh: ShoppingBasket, sac: "xanh" },
  nhan_hang: { hinh: Download, sac: "cyan" },
  ghi_hoa_don_mua: { hinh: FileInput, sac: "cham" },
  lap_phieu_kho: { hinh: Warehouse, sac: "xam" },
  lap_phieu_thu: { hinh: Wallet, sac: "la" },
  lap_phieu_chi: { hinh: Banknote, sac: "do" },
};
export const HINH_KHAC = { hinh: FileText, sac: "slate" };

// Câu chữ theo `work-steps/vi-VN.ts` của qt-mold.
const CACH: Record<CachNhanViec, string> = {
  dispatch: "trưởng phòng chia", pool: "ai rảnh thì nhận", direct: "luôn giao một người",
};

/** Chuyện gì xảy ra thì việc của khâu này về. */
const KHI_VE: Record<string, string> = {
  lap_don_ban: "Khách đồng ý báo giá", lap_lenh_sx: "Đơn hàng bán chốt xong",
  lap_phieu_giao: "Đơn hàng bán chốt xong", lap_hoa_don_ban: "Khách nhận hàng xong",
  dat_mua: "Có yêu cầu mua hàng", nhan_hang: "Đơn mua hàng duyệt xong", ghi_hoa_don_mua: "Nhận hàng xong",
  lap_phieu_kho: "Yêu cầu kho duyệt xong", lap_phieu_thu: "Đơn hàng bán có khoản cần thu",
  lap_phieu_chi: "Đơn mua hàng có khoản cần trả",
};

export const TEN_DICH: Record<string, string> = {
  don_hang_ban: "đơn hàng bán", lenh_san_xuat: "lệnh sản xuất", phieu_giao_hang: "phiếu giao hàng",
  hoa_don_ban: "hóa đơn bán", don_mua_hang: "đơn mua hàng", dot_nhan_hang: "đợt nhận hàng",
  hoa_don_mua: "hóa đơn mua", phieu_kho: "phiếu kho", phieu_thu: "phiếu thu", phieu_chi: "phiếu chi",
};

const tenGon = (ten: string) => ten.trim().split(/\s+/).pop() ?? ten;
const anh = (n: { id: number; name: string }) => <AnhNguoi nguoi={{ id: String(n.id), name: n.name }} co={28} />;

/** Một chặng trên đường đi: hình bên trái, việc gì, ai, chi tiết; chữ tình trạng ở góc. */
function Buoc({ kieu, hinh, tren, ten, duoi, chu, children }: {
  kieu: "done" | "current" | "later" | "rejected";
  hinh?: ReactNode;
  tren: ReactNode;
  ten?: ReactNode;
  duoi?: ReactNode;
  chu?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <li className={`nv-buoc is-${kieu}`}>
      <span className="nv-buoc__hinh" aria-hidden="true">{hinh}</span>
      <div className="nv-buoc__than">
        <div className="nv-buoc__dau">
          <span className="nv-mu">{tren}</span>
          {chu && <span className="nv-buoc__chu">{chu}</span>}
        </div>
        {ten && <span>{ten}</span>}
        {duoi && <div className="nv-buoc__duoi">{duoi}</div>}
        {children}
      </div>
    </li>
  );
}

export function NganViecGiao({ token, viecId, toiId, onDong, onMo }: {
  token: string;
  viecId: number;
  toiId: number | null;
  onDong: () => void;
  onMo: (nav: string, params?: NavParams) => void;
}) {
  const chiaViec = !useTat()("chia_viec");
  const [du, setDu] = useState<(ViecDuocGiao & { duong: DuongViec }) | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [lan, setLan] = useState(0);
  const [nguoi, setNguoi] = useState<UngVien[] | null>(null);
  const [chon, setChon] = useState<UngVien | "toi" | null>(null);
  const [hop, setHop] = useState<"tra" | "tach" | null>(null);
  const [lyDo, setLyDo] = useState("");
  const [dong, setDong] = useState<ReadonlySet<number>>(new Set());
  const [dangGui, setDangGui] = useState(false);

  const taiLai = useCallback(() => setLan((n) => n + 1), []);

  useEffect(() => {
    let song = true;
    Promise.all([viecDuocGiaoApi.xem(token, viecId), viecDuocGiaoApi.duong(token, viecId)])
      .then(async ([viec, duong]) => {
        const vai = viec.actions.dispatch ? viec.item.unit?.id : undefined;
        const ds = vai ? (await viecDuocGiaoApi.nguoiDeChia(token, vai)).people : null;
        if (!song) return;
        setDu({ ...viec, duong });
        setNguoi(ds);
        setLoi(null);
      })
      .catch((e: unknown) => { if (song) { setDu(null); setLoi(loiCua(e)); } });
    return () => { song = false; };
  }, [token, viecId, lan]);

  useEffect(() => {
    window.addEventListener(SU_KIEN_HOP_THU, taiLai);
    return () => window.removeEventListener(SU_KIEN_HOP_THU, taiLai);
  }, [taiLai]);

  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.querySelector(".cdlg-overlay")) onDong();
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [onDong]);

  /** `dongSau`: chia, tự làm, trả lại xong thì đóng ngăn (người trả lại còn không xem được việc nữa). */
  async function lam(viec: () => Promise<unknown>, xong: string, dongSau = false) {
    setDangGui(true);
    try {
      await viec();
      phatToast(xong, "ok");
      setHop(null);
      setLyDo("");
      setDong(new Set());
      if (dongSau) onDong();
    } catch (e) {
      phatToast(loiCua(e), "warn");
    } finally {
      setDangGui(false);
      // Số ở các nơi và chính ngăn này (nghe cùng tín hiệu) đọc lại, kể cả khi người khác làm trước.
      nhacHopThu();
    }
  }

  const khung = (than: ReactNode) => (
    <>
      <div className="cv-phu" onClick={onDong} aria-hidden="true" />
      <div className="ht-ngan" role="dialog" aria-label={du ? du.item.title : "Việc được giao"}>{than}</div>
    </>
  );
  const nutDong = (
    <button type="button" className="ht-nut" aria-label="Đóng" onClick={onDong}>
      <X size={18} aria-hidden="true" />
    </button>
  );

  if (loi || !du) {
    return khung(
      <>
        <div className="nv-dau nv-dau--trong">{nutDong}</div>
        {loi
          ? <EmptyState trangThai="loi" tieuDeLoi="Không mở được việc này" loi={loi} onThuLai={taiLai} />
          : <EmptyState trangThai="dang-tai" />}
      </>,
    );
  }

  const { item: v, actions: co, duong } = du;
  const { hinh: BieuTuong, sac } = HINH_KHAU[v.step] ?? HINH_KHAC;
  const nguon = moNguon(v.source);
  const tenNguon = TEN_NGUON[v.source.type] ?? "Chứng từ";
  const tenDich = TEN_DICH[v.target.type] ?? "chứng từ";
  // Người chia việc thì giao đi chứ không làm ở đây; tự nhận về mới có nút làm.
  const deLam = co.create && !(co.dispatch && !co.giveBack) ? moDeLam(v.step, v.source) : null;
  // Việc đang chờ thì theo đúng hàng nó nằm (khai người nhận có thể đã đổi sau đó).
  const tenCach = (c: CachNhanViec) => CACH[!chiaViec && c === "dispatch" ? "pool" : c];
  const cach = v.queue ?? duong.mode;
  const traId = duong.returned?.by.id ?? null;
  // Người đang xem không nằm trong danh sách để chọn: có dòng "Tôi tự làm" riêng.
  const ungVien = nguoi && co.selfAssign ? nguoi.filter((n) => n.id !== toiId) : nguoi;
  const goiY = xepNguoi(ungVien ?? [], traId).find((n) => n.id !== traId) ?? null;
  const daChon = chon ?? goiY;
  const tuLam = () => void lam(() => viecDuocGiaoApi.tuLam(token, v.id), "Bạn đã nhận làm việc này.", true);
  const chia = (n: UngVien) => void lam(() => viecDuocGiaoApi.chia(token, v.id, n.id), `Đã giao cho ${n.name}.`, true);
  const han = (v.status === "queued" || v.status === "assigned") && v.dueAt ? v.dueAt : null;
  const hanChu = han && !v.overdue ? <span>Hạn {luc(han)}</span> : null;
  const hangKhac = v.summary.goodsCount - 1;
  const so = chuSo(v.summary);

  return khung(
    <>
      <div className="nv-dau">
        <span className="nv-dau__hinh" data-sac={sac} aria-hidden="true"><BieuTuong size={20} /></span>
        <div className="nv-dau__ten">
          <h2>
            <span>{v.title}</span>
            {v.summary.party && <span className="nv-mu">{v.summary.party}</span>}
          </h2>
          {v.summary.goods[0] && (
            <p className="nv-mu">
              <span>{v.summary.goods[0]}</span>
              {hangKhac > 0 && <span>và {hangKhac} món nữa</span>}
              {hangKhac <= 0 && [so.sl, so.da, so.con].filter(Boolean).map((chu) => <span key={chu}>{chu}</span>)}
            </p>
          )}
        </div>
        {v.overdue && han && <span className="ht-chip ht-chip--do">Quá hạn từ {luc(han)}</span>}
        {nutDong}
      </div>

      <div className="ht-doc">
        <div className="ht-doc__than">
          <ol className="nv-duong">
            <Buoc kieu="done"
              hinh={duong.source.submitter ? anh(duong.source.submitter) : <FileText size={16} />}
              tren={<>
                {tenNguon}{" "}
                {nguon
                  ? <button type="button" className="nv-so" onClick={() => onMo(nguon.nav, nguon.params)}>{v.source.number}</button>
                  : <span>{v.source.number}</span>}
              </>}
              ten={duong.source.submitter?.name}
              duoi={(duong.source.approvers.length > 0 || v.summary.amount !== null) && <>
                {duong.source.approvers.length > 0 && <span>Đã duyệt bởi {duong.source.approvers.join(" và ")}</span>}
                {v.summary.amount !== null && <span>{money(v.summary.amount)}</span>}
              </>}
              chu={duong.source.approvedAt && `Duyệt lúc ${luc(duong.source.approvedAt)}`}
            />
            {v.unit && (
              <Buoc kieu="done" hinh={<Building2 size={16} />}
                tren={`${KHI_VE[v.step] ?? tenNguon} thì việc ${v.title.toLocaleLowerCase("vi")} về`}
                ten={v.unit.title}
                duoi={cach && <span>Cách nhận: {tenCach(cach)}</span>}
                chu={v.arrivedAt && luc(v.arrivedAt)}
              />
            )}
            {duong.returned && (
              <Buoc kieu="rejected" hinh={anh(duong.returned.by)}
                tren="Đã trả lại"
                ten={duong.returned.by.name}
                duoi={<span className="nv-lydo">Lý do: {duong.returned.reason}</span>}
                chu={`Trả lúc ${luc(duong.returned.at)}`}
              />
            )}
            {v.status === "queued" && (co.dispatch ? (
              <Buoc kieu="current" tren="Giao cho" chu="Đang chờ bạn chia" duoi={hanChu}>
                <ChonNguoi nguoi={ungVien} traId={traId} khoa={dangGui}
                  dang={daChon === "toi" ? { id: toiId ?? 0, name: "Tôi tự làm" } : daChon}
                  tuLam={co.selfAssign ? () => setChon("toi") : undefined}
                  onChon={setChon} />
              </Buoc>
            ) : (
              <Buoc kieu="current" tren={v.queue === "pool" ? "Chờ người nhận việc" : "Chờ người chia việc giao"}
                chu={v.queue === "pool" ? "Chờ nhận" : "Chờ chia"} duoi={hanChu} />
            ))}
            {v.status !== "queued" && v.assignee && (
              <Buoc kieu={v.status === "assigned" ? "current" : "done"} hinh={anh(v.assignee)}
                tren={!v.assignedBy ? "Máy giao thẳng"
                  : v.assignedBy.id === v.assignee.id ? "Tự nhận việc" : `${v.assignedBy.name} giao`}
                // Người chia thấy tên ở ô chọn bên dưới, không nói hai lần.
                ten={co.dispatch && v.status === "assigned" ? undefined : v.assignee.name}
                duoi={(v.assignedAt || hanChu) && <>
                  {v.assignedAt && <span>Giao lúc {luc(v.assignedAt)}</span>}
                  {hanChu}
                </>}
                chu={v.status === "assigned" ? "Đang làm"
                  : v.status === "done" ? <>Đã xong{v.doneAt && ` lúc ${luc(v.doneAt)}`}</> : "Đã hủy"}
              >
                {co.dispatch && v.status === "assigned" && (
                  <ChonNguoi nguoi={ungVien} dang={v.assignee} traId={traId} khoa={dangGui}
                    onChon={(n) => { if (n.id !== v.assignee!.id) chia(n); }} />
                )}
              </Buoc>
            )}
            {/* Người làm xong không phải người giữ việc (hoặc việc đóng khi chưa ai nhận). */}
            {v.status === "done" && v.doneBy && v.doneBy.id !== v.assignee?.id && (
              <Buoc kieu="done" hinh={anh(v.doneBy)} tren="Người làm xong" ten={v.doneBy.name}
                chu={<>Đã xong{v.doneAt && ` lúc ${luc(v.doneAt)}`}</>} />
            )}
            {v.status === "cancelled" && !v.assignee && <Buoc kieu="done" tren="Việc đã hủy" />}
            {v.status !== "cancelled" && duong.next.map((b, i) => (
              <Buoc key={i} kieu="later"
                tren={`Có ${tenDich} thì việc ${b.title.toLocaleLowerCase("vi")} về`}
                ten={b.unit}
                duoi={b.mode && <span>Cách nhận: {tenCach(b.mode)}</span>}
              />
            ))}
          </ol>

          {du.lines.length > 0 && (
            <section className="nv-khoi">
              <h3>Còn phải làm</h3>
              <ul className="nv-mon">
                {du.lines.map((m) => (
                  <li key={m.id}>
                    <span>{m.name}</span>
                    {v.summary.uom !== "dòng" && <span className="nv-sl">{m.left.toLocaleString("vi-VN")} {v.summary.uom}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>

        <div className="ht-doc__day nv-day">
          {nguon && (
            <button type="button" className="btn btn--secondary" onClick={() => onMo(nguon.nav, nguon.params)}>
              <ExternalLink size={16} aria-hidden="true" />Mở {tenNguon.toLocaleLowerCase("vi")}
            </button>
          )}
          {v.status === "assigned" && co.giveBack && !!v.missing?.length && (
            <p className="nv-mu">{chuThieuQuyen(v.missing)}</p>
          )}
          <div className="nv-nut">
            {co.split && (
              <button type="button" className="btn btn--secondary" onClick={() => setHop("tach")}>Tách dòng</button>
            )}
            {co.takeBack && (
              <button type="button" className="btn btn--secondary" disabled={dangGui}
                onClick={() => void lam(() => viecDuocGiaoApi.thuLai(token, v.id), "Đã thu lại việc.")}>Thu lại</button>
            )}
            {co.giveBack && (
              <button type="button" className="btn btn--secondary" onClick={() => setHop("tra")}>Trả lại</button>
            )}
            {co.dispatch && v.status === "queued" && (
              <button type="button" className="btn btn--accent" disabled={dangGui || !daChon}
                onClick={() => (daChon === "toi" ? tuLam() : daChon && chia(daChon))}>
                {daChon === "toi" ? "Tự làm" : daChon ? `Chia cho ${tenGon(daChon.name)}` : "Chia cho…"}
              </button>
            )}
            {co.claim && (
              <button type="button" className="btn btn--accent" disabled={dangGui}
                onClick={() => void lam(() => viecDuocGiaoApi.nhan(token, v.id), "Bạn đã nhận việc.")}>Nhận việc</button>
            )}
            {deLam && (
              <button type="button" className="btn btn--accent" onClick={() => onMo(deLam.nav, deLam.params)}>
                {chuNut(v)}
              </button>
            )}
          </div>
        </div>
      </div>

      <ConfirmDialog open={hop === "tra"} title="Trả lại việc" confirmLabel="Trả lại" cancelLabel="Thôi"
        busy={dangGui} confirmDisabled={!lyDo.trim()} closeOnBackdrop={false} onCancel={() => setHop(null)}
        onConfirm={() => void lam(() => viecDuocGiaoApi.traLai(token, v.id, lyDo.trim()), "Đã trả lại.", true)}>
        <label className="nv-o">
          <span>Lý do trả lại (bắt buộc)</span>
          <textarea autoFocus rows={3} maxLength={500} value={lyDo} onChange={(e) => setLyDo(e.target.value)} />
        </label>
      </ConfirmDialog>
      <ConfirmDialog open={hop === "tach"} title="Tách dòng thành việc riêng" confirmLabel="Tách" cancelLabel="Thôi"
        busy={dangGui} confirmDisabled={!dong.size || dong.size >= du.lines.length} onCancel={() => setHop(null)}
        onConfirm={() => void lam(() => viecDuocGiaoApi.tachDong(token, v.id, [...dong]), "Đã tách thành việc riêng.")}>
        <ul className="nv-mon">
          {du.lines.map((m) => (
            <li key={m.id}>
              <label>
                <input type="checkbox" checked={dong.has(m.id)} onChange={(e) => {
                  const moi = new Set(dong);
                  if (e.target.checked) moi.add(m.id); else moi.delete(m.id);
                  setDong(moi);
                }} />
                <span>{m.name}</span>
              </label>
              {v.summary.uom !== "dòng" && <span className="nv-sl">{m.left.toLocaleString("vi-VN")} {v.summary.uom}</span>}
            </li>
          ))}
        </ul>
      </ConfirmDialog>
    </>,
  );
}
