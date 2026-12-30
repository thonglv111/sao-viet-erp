// Công việc, theo `work/index.tsx` của qt-mold. Phần Duyệt theo `approvals-tab.tsx`: chờ tôi duyệt, tôi đã gửi,
// đã xong. "Việc của tôi" và tab "Việc {vai}" (vai người xem chia việc hay nhận chung) đang ẩn theo
// `AN_KHAI_PHAN_VIEC`: cờ bật thì màn chỉ còn Duyệt, không có dải tab. Máy chủ lọc, sắp và chia trang.
// Duyệt chờ 5 giây như mọi nơi.
import { useCallback, useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import { Clock, MoreVertical, X } from "lucide-react";

import { ApiError } from "../../api/client";
import { maLoiDuyet } from "../../api/duyet";
import { duyetViecApi, type ChiTietViec } from "../../api/duyetViec";
import {
  hopThuApi, type CanhBaoDuyet, type CheDoDuyet, type DongBang, type TrangBang, type VuongDuyet,
} from "../../api/hopThu";
import { viecBangApi, type TabViec } from "../../api/phanViec";
import { useAuth } from "../../auth/useAuth";
import type { NavParams } from "../../components/AppShell";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { AnhNguoi, ChuoiNguoi } from "../../components/duyet/ChuoiNguoi";
import { cauDaQuyet } from "../../components/duyet/daQuyet";
import { chuDaTuChoi } from "../../components/duyet/duongDi";
import { baoChuaGui, duyetSau5Giay, ghiViecDaXong, useKhiDuyetXong } from "../../components/duyet/HoanDuyet";
import { HopDuyetMot } from "../../components/duyet/HopDuyetMot";
import { HopDuyetNhieu } from "../../components/duyet/HopDuyetNhieu";
import { cauDau, lyDoKhoa, useVuongDuyet } from "../../components/duyet/vuongDuyet";
import { HopTraLai, type DongCanSua } from "../../components/duyet/HopTraLai";
import { EmptyState } from "../../components/EmptyState";
import { AN_KHAI_PHAN_VIEC } from "../../components/phan-viec/anPhanViec";
import { NganViecGiao } from "../../components/phan-viec/NganViecGiao";
import {
  ChipTT, ChonCot, CuonLuoi, LocNhanhTrangThai, OTim, rongLuoi, TieuDeSapXep, useCauHinhLuoi,
  type CotLuoi,
} from "../../components/LuoiDs";
import { PhanTrangDayDu } from "../../components/PhanTrangDayDu";
import { PopoverO } from "../../components/PopoverO";
import { Select } from "../../components/Select";
import { nhacHopThu, SU_KIEN_HOP_THU } from "../../lib/demHopThu";
import { useBackDong } from "../../lib/lichSuNgan";
import { ghiDaDuyet, mocDuyet, useViecDaTru } from "../../lib/duyetDaTru";
import { phatToast } from "../../lib/toastNoi";
import { useLaDienThoai } from "../../utils/dienThoai";
import { money } from "../../utils/format";
import { docThamSoMan, useDongBoUrl } from "../ke-toan/shared/urlMan";
import { useDebounced } from "../../utils/useDebounced";
import { NganViec } from "../hop-thu/NganDoc";
import { UyQuyenCuaToi } from "../hop-thu/UyQuyenCuaToi";
import {
  duyetDuoc, ghiDuongDi, luc, maDong, tenDong, TINH_TRANG_GUI, TINH_TRANG_XONG, treBaoLau, tuoi,
} from "./chu";
import { BangCuaToi } from "./BangCuaToi";
import { BangPhong } from "./BangPhong";
import { NganGui } from "./NganGui";
import { IconLoai } from "../../components/duyet/IconLoai";
import { useKhiViecDoi } from "./useBang";
import "../../components/duyet/thanh-quyet.css";
import "../hop-thu/hop-thu.css";
import "../quy-trinh-duyet/qtd.css";
import "./cong-viec.css";
import "./viec.css";

const MAN = "cong-viec-duyet";

type Cot = CotLuoi & { w?: number; so?: boolean; sap?: string };

const COT: Record<CheDoDuyet, Cot[]> = {
  waiting: [
    { key: "chungTu", label: "Chứng từ", coDinh: true, sap: "number" },
    { key: "tien", label: "Tổng tiền", w: 144, so: true },
    { key: "nguoiGui", label: "Người gửi", w: 160, sap: "sender" },
    { key: "duong", label: "Đi qua ai", w: 224 },
    { key: "tuoi", label: "Đã chờ", w: 104, sap: "time" },
    { key: "quyet", label: "Quyết định", w: 148 },
  ],
  sent: [
    { key: "chungTu", label: "Chứng từ", coDinh: true, sap: "number" },
    { key: "tien", label: "Tổng tiền", w: 144, so: true },
    { key: "duong", label: "Đi qua ai", w: 280 },
    { key: "tuoi", label: "Gửi lúc", w: 108, sap: "time" },
    { key: "tinhTrang", label: "Tình trạng", w: 120 },
  ],
  handled: [
    { key: "chungTu", label: "Chứng từ", coDinh: true, sap: "number" },
    { key: "tien", label: "Tổng tiền", w: 144, so: true },
    { key: "nguoiGui", label: "Người gửi", w: 190, sap: "sender" },
    { key: "duong", label: "Đi qua ai", w: 280 },
    { key: "tuoi", label: "Xong lúc", w: 108, sap: "time" },
    { key: "tinhTrang", label: "Kết quả", w: 120 },
  ],
};

/** Màn hẹp hơn 1366px: thu cột để không phải cuộn ngang mới thấy nút Duyệt; chữ thừa cắt đuôi, riêng tiền thì không
 *  (cột tiền đủ cho 99.999.999.999 đ; cột Chứng từ còn chừng 190px ở 1280). */
const RONG_HEP: Record<string, number> = { tien: 132, nguoiGui: 172, duong: 176, tuoi: 84, quyet: 156, tinhTrang: 120 };
const MQ_HEP = "(max-width: 1365px)";

function useManHep(): boolean {
  return useSyncExternalStore(
    (bao) => {
      const m = window.matchMedia?.(MQ_HEP);
      m?.addEventListener("change", bao);
      return () => m?.removeEventListener("change", bao);
    },
    () => window.matchMedia?.(MQ_HEP).matches ?? false,
  );
}

const TRONG: Record<CheDoDuyet, string> = {
  waiting: "Không có đơn nào chờ bạn duyệt.",
  sent: "Bạn chưa gửi đơn nào đi duyệt.",
  handled: "Bạn chưa quyết đơn nào.",
};

const loiCua = (e: unknown) => (e instanceof Error ? e.message : "Chưa thực hiện được. Thử lại.");

/** "Việc phòng Kho", "Việc tổ Bế": chữ đầu của tên đơn vị viết thường khi nó là loại đơn vị. */
const tenTab = (ten: string) =>
  `Việc ${/^(Phòng|Tổ|Ban|Bộ phận|Xưởng|Nhóm|Nhân viên|Trưởng)\b/.test(ten) ? ten[0]!.toLocaleLowerCase("vi") + ten.slice(1) : ten}`;

/** Tab ghi trên địa chỉ; chữ lạ thì coi như chưa chọn, không để màn trắng. */
const tabTrenDiaChi = () => {
  if (AN_KHAI_PHAN_VIEC) return "approvals";
  const t = docThamSoMan("cong-viec")?.get("tab") ?? "";
  return t === "mine" || t === "approvals" || /^unit-\d+$/.test(t) ? t : null;
};

export function CongViecPage({ onMo, viecMo, navSeq }: {
  onMo: (nav: string, params?: NavParams) => void;
  viecMo?: number;
  navSeq?: number;
}) {
  const auth = useAuth();
  const token = auth.token ?? "";
  // Ngăn một việc: mở từ tin hay từ địa chỉ `?workItem=`, địa chỉ đi theo ngăn đang mở.
  const [viecId, setViecId] = useState<number | null>(
    () => viecMo ?? (Number(docThamSoMan("cong-viec")?.get("workItem")) || null));
  useEffect(() => { if (viecMo) setViecId(viecMo); }, [viecMo, navSeq]);
  // Tab đang xem: "mine", "approvals" hay "unit-{vai}"; `null` = chưa chọn, đợi biết số việc.
  const [tab, setTab] = useState<string | null>(tabTrenDiaChi);
  const [xemViec, setXemViec] = useState<"open" | "done">(
    () => (docThamSoMan("cong-viec")?.get("view") === "done" ? "done" : "open"));
  const [tabs, setTabs] = useState<TabViec | null>(null);
  const [loiTab, setLoiTab] = useState<string | null>(null);
  useDongBoUrl("cong-viec", {
    workItem: viecId ? String(viecId) : undefined,
    tab: AN_KHAI_PHAN_VIEC ? undefined : tab ?? undefined,
    view: xemViec === "done" && tab !== "approvals" ? "done" : undefined,
  });
  const [che, setChe] = useState<CheDoDuyet>("waiting");
  const [q, setQ] = useState("");
  const qTre = useDebounced(q, 300);
  const [loai, setLoai] = useState("");
  const [tre, setTre] = useState(false);
  const [tinhTrang, setTinhTrang] = useState("");
  const [sort, setSort] = useState("-time");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [du, setDu] = useState<(TrangBang & { moc: number }) | null>(null);
  const [dangTai, setDangTai] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [nhip, setNhip] = useState(0);
  const [bayGio, setBayGio] = useState(() => Date.now());
  const [chon, setChon] = useState<ReadonlySet<string>>(new Set());
  const [xem, setXem] = useState<DongBang | null>(null);
  // Nút lùi đóng ngăn đang mở, không rời Công việc.
  useBackDong(viecId !== null || xem !== null, () => { setViecId(null); setXem(null); });
  const [menu, setMenu] = useState<{ anchor: HTMLElement; dong: DongBang } | null>(null);
  const [hopDuyet, setHopDuyet] = useState<{ viec: DongBang[]; vuong: VuongDuyet[]; canhBao: CanhBaoDuyet[] } | null>(null);
  const [tra, setTra] = useState<{ viec: ChiTietViec; dong: DongCanSua[] } | null>(null);
  const [rut, setRut] = useState<DongBang | null>(null);
  const [dangGui, setDangGui] = useState(false);
  const [loiGui, setLoiGui] = useState<string | null>(null);
  const [hopUyQuyen, setHopUyQuyen] = useState(false);
  const luoi = useCauHinhLuoi(`${MAN}-${che}`);
  const daTru = useViecDaTru(du?.moc ?? 0);
  const laDT = useLaDienThoai();
  const manHep = useManHep();

  const taiLai = useCallback(() => setNhip((n) => n + 1), []);
  const taiTab = useCallback(() => {
    if (AN_KHAI_PHAN_VIEC) return;
    viecBangApi.tabs(token)
      .then((ra) => { setTabs(ra); setLoiTab(null); })
      .catch((e: unknown) => setLoiTab(loiCua(e)));
  }, [token]);
  useEffect(taiTab, [taiTab]);
  useKhiViecDoi(taiTab);

  useEffect(() => {
    let song = true;
    setDangTai(true);
    const moc = mocDuyet();
    hopThuApi
      .bang(token, {
        view: che, q: qTre.trim(), loai, overdue: che === "waiting" && tre, status: che === "waiting" ? "" : tinhTrang,
        sort: sort.replace("-", ""), dir: sort.startsWith("-") ? "desc" : "asc", page, size,
      })
      .then((ra) => {
        if (!song) return;
        // Duyệt hết trang cuối thì lùi về trang còn dòng.
        if (ra.items.length === 0 && ra.total > 0 && page > 1) setPage(Math.ceil(ra.total / size));
        setDu({ ...ra, moc });
        setBayGio(Date.now());
        setLoi(null);
      })
      .catch((e: unknown) => song && setLoi(loiCua(e)))
      .finally(() => song && setDangTai(false));
    return () => { song = false; };
  }, [token, che, qTre, loai, tre, tinhTrang, sort, page, size, nhip]);

  // Có người gửi, duyệt, trả (SSE) hay vừa thao tác xong: đọc lại trang đang xem.
  useEffect(() => {
    let hen: ReturnType<typeof setTimeout> | undefined;
    const doi = () => { clearTimeout(hen); hen = setTimeout(taiLai, 300); };
    window.addEventListener(SU_KIEN_HOP_THU, doi);
    return () => { clearTimeout(hen); window.removeEventListener(SU_KIEN_HOP_THU, doi); };
  }, [taiLai]);
  useKhiDuyetXong(() => nhacHopThu());

  // Chọn tab lúc mở (một lần): có việc của tôi, rồi có đơn chờ duyệt, rồi vai có việc chờ chia.
  const choDuyet = du?.counts.waiting;
  useEffect(() => {
    if (tab !== null || !tabs || (choDuyet === undefined && !loi)) return;
    const cho = tabs.units.find((u) => u.queued > 0);
    setTab(tabs.mine ? "mine" : choDuyet ? "approvals" : cho ? `unit-${cho.id}` : "mine");
  }, [tab, tabs, choDuyet, loi]);
  const donVi = tabs?.units.find((u) => tab === `unit-${u.id}`);
  // Địa chỉ cũ trỏ tới vai mình không còn chia việc nữa.
  useEffect(() => {
    if (tab?.startsWith("unit-") && tabs && !donVi) setTab("mine");
  }, [tab, tabs, donVi]);
  const doiTab = (moi: string) => {
    setTab(moi);
    setXemViec("open");
    setViecId(null);
    setXem(null);
  };

  const doiChe = (moi: CheDoDuyet) => {
    setChe(moi);
    setDu(null);
    setDangTai(true);
    setPage(1);
    setSort("-time");
    setTinhTrang("");
    setChon(new Set());
    setXem(null);
  };
  function veDau<T>(dat: (v: T) => void) {
    return (v: T) => { dat(v); setPage(1); setChon(new Set()); };
  }

  // Việc đã bấm Duyệt rời bảng ngay, mọi số trừ cùng lúc.
  const rows = (du?.items ?? []).filter((d) => che !== "waiting" || !daTru.has(d.taskId ?? ""));
  const chonDuoc = che === "waiting" ? rows.filter(duyetDuoc) : [];
  const daChon = chonDuoc.filter((d) => chon.has(maDong(d)));
  const vuongDuyet = useVuongDuyet(token, chonDuoc.map((d) => d.taskId!), nhip);
  const [hopMot, setHopMot] = useState<string | null>(null);
  const cotDay = COT[che];
  const cot = luoi.rongHien(luoi.xep(cotDay)
    .filter((c) => !luoi.an.has(c.key))
    .map((c) => {
      // Ngoài tab Chờ tôi duyệt không có ô tick và cột Quyết định, nên dải người được rộng hơn.
      // Cột thời gian ở hai tab kia là giờ kèm ngày, dài hơn số giờ đã chờ.
      const hep = !manHep ? undefined
        : che === "waiting" ? RONG_HEP[c.key]
        : c.key === "duong" ? (che === "sent" ? 280 : 256) : c.key === "tuoi" ? 108 : RONG_HEP[c.key];
      return hep ? { ...c, w: hep } : c;
    }));
  // Điện thoại: nút ba chấm đứng chung ô với Mở, Duyệt (hoặc với chip trạng thái), không chiếm một hàng.
  const oKemMenu = che === "waiting" ? "quyet" : "tinhTrang";
  const menuTrong = laDT && cot.some((c) => c.key === oKemMenu);
  const coLoc = !!(q.trim() || loai || (che === "waiting" && tre) || (che !== "waiting" && tinhTrang));
  const dem = du && { ...du.counts, waiting: Math.max(0, du.counts.waiting - daTru.size) };
  // Đơn đang trong 5 giây chờ không tính vào chân bảng.
  const tong = du ? du.total - (du.items.length - rows.length) : 0;

  async function moChungTu(d: DongBang) {
    try {
      const mo = d.taskId
        ? (await duyetViecApi.chiTiet(token, d.taskId)).summary.open
        : (await hopThuApi.chungTuDaGui(token, d.runId!)).open;
      if (mo) onMo(mo.nav, mo.params as NavParams);
      else phatToast("Bạn không mở được màn của chứng từ này.", "warn");
    } catch (e) {
      phatToast(loiCua(e), "warn");
    }
  }

  async function duyet(viec: DongBang[]) {
    try {
      const { blocked, warnings = [] } = await hopThuApi.xemTruocDuyet(token, viec.map((d) => d.taskId!));
      const mot = viec.length === 1 ? viec[0]! : null;
      if (!mot || (!blocked[0] && warnings[0])) setHopDuyet({ viec, vuong: blocked, canhBao: warnings });
      else if (blocked[0]?.input) setHopMot(mot.taskId!);
      else if (blocked[0]) {
        phatToast(`${tenDong(mot)}: ${blocked[0].reason}`, "warn");
        setXem(mot);
      } else duyetSau5Giay(token, [{ taskId: mot.taskId!, tieuDe: tenDong(mot) }]);
    } catch (e) {
      const mot = viec.length === 1 ? viec[0]! : null;
      if (mot && baoChuaGui(token, { taskId: mot.taskId!, tieuDe: tenDong(mot) }, e)) return;
      phatToast(e instanceof ApiError && e.status === 0 ? `Chưa gửi được. ${loiCua(e)}` : loiCua(e), "warn");
    }
  }

  async function moTraLai(d: DongBang) {
    try {
      const viec = await duyetViecApi.chiTiet(token, d.taskId!);
      const dong = await hopThuApi.dongHang(token, d.taskId!).then((r) => r.items).catch(() => []);
      setLoiGui(null);
      setTra({ viec, dong });
    } catch (e) {
      phatToast(loiCua(e), "warn");
    }
  }

  async function rutLai(d: DongBang) {
    setDangGui(true);
    try {
      await hopThuApi.rutLai(token, d.type, d.recordId);
      phatToast(`Đã rút lại ${tenDong(d)}.`, "ok");
      setRut(null);
      setXem(null);
    } catch (e) {
      phatToast(loiCua(e), "warn");
    } finally {
      setDangGui(false);
      nhacHopThu();
    }
  }

  const nutMenu = (d: DongBang) => (
    <button type="button" className="cv-ba" aria-label={`Thao tác ${tenDong(d)}`} aria-haspopup="menu"
      onClick={(e) => { e.stopPropagation(); setMenu({ anchor: e.currentTarget, dong: d }); }}>
      <MoreVertical size={16} aria-hidden="true" />
    </button>
  );

  function o(d: DongBang, key: string): ReactNode {
    switch (key) {
      case "chungTu": {
        // Đơn đứng tên chính người gửi thì không nhắc lại: tên họ đã ở cột Người gửi, còn tab Tôi đã gửi là mình.
        const doiTac = d.party === (d.submitter?.name ?? (che === "sent" ? auth.user?.name : null)) ? null : d.party;
        return (
          <div className="cv-ct-o">
          <IconLoai type={d.type} />
          <div className="cv-ct">
            <span className="cv-ct__ten" title={[d.typeTitle, doiTac].filter(Boolean).join(" ")}>
              <span>{d.typeTitle}</span>
              {doiTac && <span className="cv-ct__ai">{doiTac}</span>}
            </span>
            {d.note && <span className="cv-ct__mota">{d.note}</span>}
            <button type="button" className="cv-ma" onClick={(e) => { e.stopPropagation(); void moChungTu(d); }}>
              {d.number ?? "Mở chứng từ"}
            </button>
          </div>
          </div>
        );
      }
      case "tien":
        return d.amount === null ? "" : money(d.amount);
      case "nguoiGui":
        return d.submitter ? (
          <span className="cv-gui" title={d.submitter.name ?? ""}>
            <AnhNguoi nguoi={d.submitter} />
            <span>{d.submitter.name}</span>
          </span>
        ) : "";
      case "duong":
        return (
          <span className="cv-duong">
            <ChuoiNguoi buoc={d.steps} />
            <span className="lds-mu cv-duong__ghi" title={ghiDuongDi(d, che)}>{ghiDuongDi(d, che)}</span>
          </span>
        );
      case "tuoi":
        if (che === "sent") return d.submittedAt ? luc(d.submittedAt) : "";
        if (che === "handled") return d.decidedAt ? luc(d.decidedAt) : "";
        if (d.overdue && d.dueAt) {
          return <span className="cv-tre"><Clock size={12} aria-hidden="true" />{treBaoLau(d.dueAt, bayGio)}</span>;
        }
        return d.createdAt ? tuoi(d.createdAt, bayGio) : "";
      case "tinhTrang": {
        const goc = (che === "sent" ? TINH_TRANG_GUI : TINH_TRANG_XONG)[d.status];
        const t = che !== "sent" && d.status === "rejected" && goc
          ? { ...goc, chu: chuDaTuChoi(d.type, typeof d.level === "object" ? d.level?.returnTo : undefined) }
          : goc;
        return (
          <span className="cv-tt">
            {t && <ChipTT mau={t.mau}>{t.chu}</ChipTT>}
            {menuTrong && nutMenu(d)}
          </span>
        );
      }
      case "quyet": {
        const khoa = duyetDuoc(d) ? lyDoKhoa(vuongDuyet.get(d.taskId!)) : undefined;
        return (
          <span className="cv-quyet" onClick={(e) => e.stopPropagation()}>
            <button type="button" className="btn btn--secondary" onClick={() => setXem(d)}>Mở</button>
            {duyetDuoc(d) && (
              <button type="button" className="btn cv-duyet" disabled={!!khoa} title={khoa} onClick={() => void duyet([d])}>Duyệt</button>
            )}
            {menuTrong && nutMenu(d)}
            {khoa && <span className="cv-khoa">{cauDau(khoa)}</span>}
          </span>
        );
      }
      default:
        return "";
    }
  }

  return (
    <div className="lds cv">
      <header className="lds-dau">
        <h1 className="lds-dau__ten">Công việc</h1>
      </header>
      {!AN_KHAI_PHAN_VIEC && <div className="cv-tab" role="tablist" aria-label="Công việc">
        {[
          { key: "mine", chu: "Việc của tôi", so: tabs?.mine },
          { key: "approvals", chu: "Duyệt", so: dem?.waiting },
          ...(tabs?.units ?? []).map((u) => ({ key: `unit-${u.id}`, chu: tenTab(u.title), so: u.open })),
        ].map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} onClick={() => doiTab(t.key)}>
            {t.chu}{t.so ? <span className="cv-tab__so">{t.so}</span> : null}
          </button>
        ))}
      </div>}

      {tab === null && (loiTab
        ? <EmptyState trangThai="loi" tieuDeLoi="Không tải được danh sách" loi={loiTab} onThuLai={taiTab} />
        : <EmptyState trangThai="dang-tai" />)}
      {tab === "mine" && (
        <BangCuaToi token={token} che={xemViec} dem={tabs?.mine} onChe={setXemViec} onViec={setViecId} onMo={onMo} />
      )}
      {donVi && (
        <BangPhong key={`bang-${donVi.id}`} token={token} toiId={auth.user?.id ?? null} donVi={donVi} che={xemViec}
          onChe={setXemViec} onViec={setViecId} onMo={onMo} />
      )}

      {tab === "approvals" && (<>
      <section className="lds-loc">
        <LocNhanhTrangThai
          ariaLabel="Chế độ xem"
          muc={[
            { key: "waiting", label: "Chờ tôi duyệt", count: dem?.waiting },
            { key: "sent", label: "Tôi đã gửi", count: dem?.sent || undefined },
            { key: "handled", label: "Đã xong" },
          ]}
          dang={che}
          onChon={(k) => k !== che && doiChe(k as CheDoDuyet)}
        />
        <div className="lds-loc__thanh" role="search">
          <OTim value={q} onChange={veDau(setQ)} placeholder="Số chứng từ, loại, người gửi"
            ariaLabel="Tìm trong danh sách duyệt" />
          <div className="cv-chon">
            <Select ariaLabel="Loại chứng từ" value={loai} onChange={veDau(setLoai)}
              options={[{ value: "", label: "Mọi loại" }, ...(du?.types ?? []).map((t) => ({ value: t.type, label: t.title }))]} />
          </div>
          {che !== "waiting" && (
            <div className="cv-chon">
              <Select ariaLabel={che === "sent" ? "Tình trạng" : "Kết quả"} value={tinhTrang} onChange={veDau(setTinhTrang)}
                options={[
                  { value: "", label: che === "sent" ? "Mọi tình trạng" : "Mọi kết quả" },
                  ...Object.entries(che === "sent" ? TINH_TRANG_GUI : TINH_TRANG_XONG)
                    .map(([value, t]) => ({ value, label: t.chu })),
                ]} />
            </div>
          )}
          {che === "waiting" && (
            <button type="button" className={`btn btn--secondary cv-loc-tre${tre ? " on" : ""}`} aria-pressed={tre}
              onClick={() => veDau(setTre)(!tre)}>
              <Clock size={14} aria-hidden="true" />Quá hạn
            </button>
          )}
          {daChon.length > 0 && (
            <span className="cv-lo">
              <span>Đã chọn {daChon.length}</span>
              <button type="button" className="btn btn--accent" onClick={() => void duyet(daChon)}>
                Duyệt {daChon.length} đơn
              </button>
              <button type="button" className="btn btn--secondary" onClick={() => setChon(new Set())}>Bỏ chọn</button>
            </span>
          )}
          {!laDT && <ChonCot cot={cotDay} {...luoi.chonCot} />}
        </div>
      </section>

      <div className="lds-sheet" aria-busy={dangTai || undefined}>
        {!du && loi ? (
          <EmptyState trangThai="loi" tieuDeLoi="Không tải được danh sách" loi={loi} onThuLai={taiLai} />
        ) : !du ? (
          <EmptyState trangThai="dang-tai" />
        ) : rows.length === 0 ? (
          <div className="lds-trong cv-trong">
            {coLoc ? (
              <>
                Không có đơn nào khớp điều kiện đang lọc.{" "}
                <button type="button" className="lds-lk"
                  onClick={() => { setQ(""); setLoai(""); setTre(false); setTinhTrang(""); setPage(1); }}>
                  Xoá bộ lọc
                </button>
              </>
            ) : TRONG[che]}
          </div>
        ) : (
          <CuonLuoi ghim={luoi.soGhim(cot)}>
            <table className="lds-g cv-g" style={{ minWidth: rongLuoi(cot, 200) }}>
              <colgroup>
                {che === "waiting" && <col style={{ width: 40 }} />}
                {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
                {!menuTrong && <col style={{ width: 48 }} />}
              </colgroup>
              <thead>
                <tr>
                  {che === "waiting" && (
                    <th className="cv-tick">
                      <input type="checkbox" aria-label="Chọn cả trang"
                        checked={chonDuoc.length > 0 && daChon.length === chonDuoc.length}
                        onChange={(e) => setChon(new Set(e.target.checked ? chonDuoc.map(maDong) : []))} />
                    </th>
                  )}
                  {cot.map((c) => (
                    <th key={c.key} className={c.so ? "n" : undefined}>
                      {c.sap
                        ? <TieuDeSapXep label={String(c.label)} cot={c.sap} sort={sort} onSort={veDau(setSort)} />
                        : c.label}
                      {luoi.keo(c.key)}
                    </th>
                  ))}
                  {!menuTrong && <th aria-label="Thao tác" />}
                </tr>
              </thead>
              <tbody>
                {rows.map((d) => (
                  <tr key={maDong(d)} onClick={() => setXem(d)} className="cv-dong">
                    {che === "waiting" && (
                      <td className="cv-tick" onClick={(e) => e.stopPropagation()}>
                        {duyetDuoc(d) && (
                          <input type="checkbox" aria-label={`Chọn ${tenDong(d)}`} checked={chon.has(maDong(d))}
                            onChange={(e) => {
                              const moi = new Set(chon);
                              if (e.target.checked) moi.add(maDong(d));
                              else moi.delete(maDong(d));
                              setChon(moi);
                            }} />
                        )}
                      </td>
                    )}
                    {cot.map((c) => (
                      // Vai trên thẻ điện thoại: tiền không in đậm, chip trạng thái lên góc, nút xuống chân.
                      <td key={c.key} className={c.so ? "n" : c.key === "chungTu" ? "lead" : undefined}
                        data-vai-the={c.key === "tien" ? "" : c.key === "quyet" ? "nut" : c.key === "tinhTrang" ? "tt" : undefined}>
                        {o(d, c.key)}
                      </td>
                    ))}
                    {!menuTrong && (
                      <td className="cv-menu" onClick={(e) => e.stopPropagation()}>{nutMenu(d)}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </CuonLuoi>
        )}
        {du && tong > 0 && (
          <PhanTrangDayDu trang={page} size={size} tong={tong} soDong={rows.length} onTrang={setPage}
            onSize={veDau(setSize)} loading={dangTai} donVi="đơn" ariaLabel="Phân trang danh sách duyệt" />
        )}
      </div>

      </>)}

      {menu && (
        <PopoverO anchor={menu.anchor} role="menu" label="Thao tác" width={240} onDong={() => setMenu(null)}>
          <div className="dy-quyet__menu" onClick={() => setMenu(null)}>
            <button type="button" role="menuitem" onClick={() => setXem(menu.dong)}>Mở</button>
            <button type="button" role="menuitem" onClick={() => void moChungTu(menu.dong)}>Mở chứng từ</button>
            {che === "waiting" && duyetDuoc(menu.dong) && (
              <button type="button" role="menuitem" onClick={() => void moTraLai(menu.dong)}>
                {typeof menu.dong.level === "object" && menu.dong.level?.returnTo === "end" ? "Từ chối" : "Trả lại"}
              </button>
            )}
            {che === "waiting" && (
              <button type="button" role="menuitem" onClick={() => setHopUyQuyen(true)}>Ủy quyền của tôi</button>
            )}
            {che === "sent" && menu.dong.status === "running" && (
              <button type="button" role="menuitem" onClick={() => setRut(menu.dong)}>Rút lại</button>
            )}
          </div>
        </PopoverO>
      )}

      {xem && (
        <NganDuyet tieuDe={tenDong(xem)} onDong={() => setXem(null)}>
          {xem.taskId ? (
            <NganViec
              key={xem.taskId}
              token={token}
              dong={{ taskId: xem.taskId, amount: xem.amount, dueAt: xem.dueAt ?? null, overdue: !!xem.overdue }}
              phien={nhip}
              coViecKe={false}
              onDuyet={() => setXem(null)}
              onThayDoi={nhacHopThu}
              onMo={onMo}
            />
          ) : (
            <NganGui key={xem.runId} token={token} dong={rows.find((d) => maDong(d) === maDong(xem)) ?? xem} onMo={onMo} />
          )}
        </NganDuyet>
      )}

      {viecId !== null && (
        <NganViecGiao key={`viec-${viecId}`} token={token} toiId={auth.user?.id ?? null} viecId={viecId} onDong={() => setViecId(null)}
          // Nút làm của khâu điền sẵn: màn đích nhận mã việc đang mở.
          onMo={(nav, p) => onMo(nav, p?.deLam ? { ...p, workItem: viecId } : p)} />
      )}

      <HopDuyetMot token={token} taskId={hopMot} onDong={() => setHopMot(null)} />
      <HopDuyetNhieu
        hop={hopDuyet && {
          viec: hopDuyet.viec.map((d) => ({ taskId: d.taskId!, ten: tenDong(d), amount: d.amount, moTa: d.note })),
          vuong: hopDuyet.vuong, canhBao: hopDuyet.canhBao,
        }}
        onDong={() => setHopDuyet(null)}
        onDuyet={(ds) => {
          duyetSau5Giay(token, ds.map((d) => ({ taskId: d.taskId, tieuDe: d.ten })));
          setHopDuyet(null);
          setChon(new Set());
        }}
      />
      {tra && (
        <HopTraLai
          mo
          tenLoai={tra.viec.typeTitle}
          returnTo={tra.viec.level?.returnTo ?? "submitter"}
          nguoiGui={tra.viec.submitter?.name ?? null}
          dich={tra.viec.returnTargets}
          guiLaiDuoc={tra.viec.canResubmit}
          dong={tra.dong}
          yKienSan=""
          dangGui={dangGui}
          loi={loiGui}
          onDong={() => setTra(null)}
          onGui={(than) => {
            setDangGui(true);
            duyetViecApi.lam(token, tra.viec.taskId, "reject", than)
              .then(() => {
                // Dòng rời danh sách và nút của việc này ẩn ngay, không đợi lượt đọc lại.
                ghiDaDuyet([tra.viec.taskId]);
                ghiViecDaXong([tra.viec.taskId], "reject");
                phatToast(tra.viec.level?.returnTo === "end" ? "Đã từ chối." : "Đã trả lại.", "ok");
                setTra(null);
                nhacHopThu();
              })
              .catch(async (e: unknown) => {
                // Người khác quyết trước: hộp và lý do đã gõ giữ nguyên, nói rõ ai và lúc nào.
                if (maLoiDuyet(e) === "TASK_NOT_PENDING") {
                  const ai = await hopThuApi.ketQuaViec(token, tra.viec.taskId).then(cauDaQuyet).catch(() => null);
                  setLoiGui(ai ?? loiCua(e));
                  nhacHopThu();
                  return;
                }
                setLoiGui(e instanceof ApiError && e.status === 0 ? `Chưa gửi được. ${loiCua(e)}` : loiCua(e));
              })
              .finally(() => setDangGui(false));
          }}
        />
      )}
      <ConfirmDialog
        open={rut !== null}
        title={rut ? `Rút lại ${tenDong(rut)}?` : ""}
        message="Đơn thôi chờ duyệt và trở về phía bạn để sửa hoặc gửi lại."
        confirmLabel="Rút lại"
        cancelLabel="Thôi"
        busy={dangGui}
        onCancel={() => setRut(null)}
        onConfirm={() => rut && void rutLai(rut)}
      />
      <UyQuyenCuaToi token={token} mo={hopUyQuyen} onDong={() => setHopUyQuyen(false)} />
    </div>
  );
}

/** Ngăn phải cùng khuôn ngăn đọc của Hộp thư. */
function NganDuyet({ tieuDe, onDong, children }: { tieuDe: string; onDong: () => void; children: ReactNode }) {
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.querySelector(".cdlg-overlay")) onDong();
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [onDong]);
  return (
    <>
      <div className="cv-phu" onClick={onDong} aria-hidden="true" />
      <div className="ht-ngan" role="dialog" aria-label={tieuDe}>
        <div className="ht-ngan__dau">
          <span className="ht-ngan__vitri" />
          <button type="button" className="ht-nut" aria-label="Đóng" onClick={onDong}>
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        {children}
      </div>
    </>
  );
}
