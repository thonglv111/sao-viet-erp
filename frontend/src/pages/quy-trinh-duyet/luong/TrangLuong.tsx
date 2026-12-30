// Trang luồng của một loại chứng từ: sơ đồ, bảng cấu hình bên phải và thanh lưu. Theo `flow/page.tsx`
// của qt-mold.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle, CheckCircle2, ChevronLeft, ClipboardPaste, FlaskConical, GitBranch, Info, Maximize2, Redo2, Split, Undo2,
  UserCheck, ZoomIn, ZoomOut,
} from "lucide-react";

import {
  duyetApi, maLoiDuyet, type FlowRow, type PhongChon, type RoleHolders, type Suggestion, type ThieuNguoiDuyet,
  type TruongLoai, type TypeFlow,
} from "../../../api/duyet";
import { useAuth } from "../../../auth/useAuth";
import { useChanRoiTrang } from "../../../lib/chanRoiTrang";
import { phatToast } from "../../../lib/toastNoi";
import { ConfirmDialog } from "../../../components/ConfirmDialog";
import { EmptyState } from "../../../components/EmptyState";
import {
  checkFlow, copyOfStep, insertCondition, insertParallel, insertStep, removeNode, stepCount,
  type FlowGraph, type FlowIssue, type Place, type StepNode, type WithinUnit,
} from "../../../lib/so-do-duyet/index.ts";
import { canDuyetKhi, CongTac, DaiTab, ngayNgan, useTai } from "../chung";
import { IconLoai } from "../../../components/duyet/IconLoai";
import type { MucLuong } from "../QuyTrinhDuyetPage";
import { BangCauHinh, type NguCanh, type TabBang } from "./BangCauHinh";
import { dichTuChoi, dienTenBuoc, laDanhMuc, taoMoTa, type TenGoi } from "./chu";
import { LuongTrong } from "./LuongTrong";
import { MenuNoi, MucMenu } from "./Menu";
import { SoDo } from "./SoDo";
import { cacChoSua, soBuoc, soChoSua, themBuocTrong, thieuGiaTri, useLichSu } from "./sua";
import { MenuTuChoi } from "./MenuTuChoi";
import { NhatKy } from "./NhatKy";
import { duongDaTraLoi, Thu, THU_TRONG, useThu, type TrangThu } from "./Thu";
import { TrangThai } from "./TrangThai";
import "./luong.css";

const MUC: { id: MucLuong; ten: string }[] = [
  { id: "so-do", ten: "Luồng duyệt" },
  { id: "trang-thai", ten: "Trạng thái" },
  { id: "nhat-ky", ten: "Nhật ký" },
];

interface DuLieu {
  flow: TypeFlow;
  loai: FlowRow | undefined;
  truong: TruongLoai[];
  giu: RoleHolders;
  phong: PhongChon[];
  goiY: Suggestion[];
}

export function TrangLuong({ loai, buocMo, suaDuoc, muc, onMuc, onVe }: {
  loai: string;
  /** Bước chọn sẵn khi mở trang. */
  buocMo?: string | null;
  suaDuoc: boolean;
  muc: MucLuong;
  onMuc: (m: MucLuong) => void;
  onVe: () => void;
}) {
  const { token } = useAuth();
  const [luot, setLuot] = useState(0);
  const tai = useTai<DuLieu>(token ? `luong:${loai}:${luot}` : null, async () => {
    const t = token!;
    const [flow, ds, truong, giu, phong] = await Promise.all([
      duyetApi.flow(t, loai), duyetApi.types(t), duyetApi.fields(t, loai), duyetApi.roleHolders(t, loai), duyetApi.units(t),
    ]);
    const goiY = flow.flowId ? [] : await duyetApi.suggestions(t, loai).catch(() => []);
    return { flow, loai: ds.find((d) => d.type === loai), truong, giu, phong, goiY };
  });
  // Giữ bản đang hiện trong lúc tải lại sau khi lưu để trang không nháy.
  const [giu, setGiu] = useState<{ du: DuLieu; lan: number } | null>(null);
  useEffect(() => {
    if (tai.data) setGiu((cu) => (cu?.du === tai.data ? cu : { du: tai.data!, lan: (cu?.lan ?? 0) + 1 }));
  }, [tai.data]);

  if (!token) return null;
  if (!giu) {
    return (
      <main className="qtd qtd--luong">
        {tai.loi
          ? <EmptyState trangThai="loi" loi={tai.loi} onThuLai={tai.nap} action={<button type="button" className="btn btn--secondary" onClick={onVe}>Về danh sách</button>} />
          : <EmptyState trangThai="dang-tai" nhanTai="Đang tải luồng duyệt" />}
      </main>
    );
  }
  return <SuaLuong key={giu.lan} token={token} loai={loai} buocMo={buocMo} du={giu.du} suaDuoc={suaDuoc} muc={muc} onMuc={onMuc} onVe={onVe}
    onTaiLai={() => setLuot((n) => n + 1)} />;
}

function SuaLuong({ token, loai, buocMo, du, suaDuoc, muc, onMuc, onVe, onTaiLai }: {
  token: string;
  loai: string;
  buocMo?: string | null;
  du: DuLieu;
  suaDuoc: boolean;
  muc: MucLuong;
  onMuc: (m: MucLuong) => void;
  onVe: () => void;
  onTaiLai: () => void;
}) {
  const { flow } = du;
  const ls = useLichSu(flow.graph);
  const { graph } = ls;
  const [bat, setBat] = useState(flow.active);
  const [chon, setChon] = useState<string | null>(() => (flow.graph.nodes.some((n) => n.id === buocMo) ? buocMo! : null));
  const [re, setRe] = useState<string | null>(null);
  const [tab, setTab] = useState<TabBang>("ai");
  const [daVe, setDaVe] = useState(Boolean(flow.flowId) || stepCount(flow.graph) > 0);
  const [them, setThem] = useState<{ cho: Place; neo: HTMLElement } | null>(null);
  const [menuTc, setMenuTc] = useState<{ id: string; neo: HTMLElement } | null>(null);
  const [menuNut, setMenuNut] = useState<{ id: string; neo: HTMLElement } | null>(null);
  const [menuLoi, setMenuLoi] = useState<HTMLElement | null>(null);
  const [chep, setChep] = useState<Partial<StepNode> | null>(null);
  const [bao, setBao] = useState<{ chu: string; hoan?: boolean } | null>(null);
  const [dangLuu, setDangLuu] = useState(false);
  const [loiLuu, setLoiLuu] = useState<{ chu: string; taiLai: boolean } | null>(null);
  const [hoiBo, setHoiBo] = useState(false);
  const [hoiKhongBuoc, setHoiKhongBuoc] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [tenNguoi, setTenNguoi] = useState<Record<string, string>>(() => {
    const ra: Record<string, string> = { ...flow.refs.users };
    for (const v of Object.values(du.giu)) for (const n of v.people) ra[n.id] = n.name;
    return ra;
  });
  const khung = useRef<HTMLDivElement>(null);
  const [tenMuc, setTenMuc] = useState<Record<string, string>>({});
  const nhoMuc = useCallback((field: string, id: string, name: string) => setTenMuc((c) => ({ ...c, [`${field}:${id}`]: name })), []);
  // Luồng mở ra mang id khách hàng, nhà cung cấp: hỏi tên một lần cho những id chưa biết.
  const thieuTen = useMemo(() => {
    const ra: Record<string, Set<string>> = {};
    const danhMuc = new Set(du.truong.filter(laDanhMuc).map((t) => t.name));
    for (const n of graph.nodes) {
      if (n.kind !== "condition") continue;
      for (const c of n.branches.flatMap((b) => b.when ?? [])) {
        if (!danhMuc.has(c.field)) continue;
        for (const v of Array.isArray(c.value) ? c.value : [c.value]) {
          if (v !== undefined && v !== "" && !tenMuc[`${c.field}:${v}`]) (ra[c.field] ??= new Set()).add(String(v));
        }
      }
    }
    return Object.entries(ra).map(([f, ids]) => `${f}=${[...ids].join(",")}`).join(";");
  }, [graph, du, tenMuc]);
  useEffect(() => {
    for (const khoi of thieuTen ? thieuTen.split(";") : []) {
      const [field = "", ids = ""] = khoi.split("=");
      duyetApi.options(token, loai, field, { ids }).then((ds) => ds.forEach((m) => nhoMuc(field, m.id, m.name))).catch(() => {});
    }
  }, [thieuTen, token, loai, nhoMuc]);

  const chiXem = !suaDuoc;
  const ten = useMemo<TenGoi>(() => ({
    nguoi: (id) => tenNguoi[id] ?? "Người đã nghỉ",
    // Nhiều phòng đặt vai trùng tên (sáu "Tổ trưởng SX"): trùng thì kèm tên phòng để khỏi chọn nhầm.
    vai: (id) => {
      const v = du.giu[id];
      if (!v) return "vai trò không còn";
      const trung = Object.values(du.giu).filter((x) => x.name === v.name).length > 1;
      return trung && v.unit ? `${v.name} (${v.unit})` : v.name;
    },
    phong: (id) => du.phong.find((p) => p.id === id)?.name ?? flow.refs.units[id] ?? "đơn vị không còn",
    danhMuc: (field, id) => tenMuc[`${field}:${id}`] ?? "…",
  }), [tenNguoi, tenMuc, du, flow]);
  const nhoNguoi = useCallback((id: string, name: string) => setTenNguoi((c) => ({ ...c, [id]: name })), []);
  const moTa = useMemo(() => taoMoTa(graph, du.truong, ten, du.giu, du.loai?.onEnd), [graph, du, ten]);
  const issues = useMemo<readonly FlowIssue[]>(() => {
    if (!daVe) return [];
    const fields = Object.fromEntries(du.truong.map((t) =>
      [t.name, { kind: t.kind, ...(t.ref === "user" || t.ref === "unit" ? { ref: t.ref } : {}) }]));
    const roleHolders = Object.fromEntries(Object.entries(du.giu).map(([id, v]) => [id, { total: v.total }]));
    return [...thieuGiaTri(graph), ...themBuocTrong(graph, checkFlow(graph, {
      fields, facts: { roleHolders, goneUsers: flow.refs.goneUsers, unitIds: du.phong.map((p) => p.id) },
    }))];
  }, [graph, du, daVe]);
  // Máy chủ tính trên sơ đồ đang sửa. Chỉ nhắc, hỏi hỏng thì thôi.
  const [thieu, setThieu] = useState<readonly ThieuNguoiDuyet[]>([]);
  useEffect(() => {
    if (!daVe || !stepCount(graph)) { setThieu([]); return undefined; }
    let con = true;
    const hen = window.setTimeout(() => {
      Promise.resolve(duyetApi.vacancies?.(token, loai, graph)).then((ds) => { if (con) setThieu(ds ?? []); }).catch(() => {});
    }, 250);
    return () => { con = false; window.clearTimeout(hen); };
  }, [token, loai, graph, daVe]);
  const soLoi = issues.filter((i) => i.level === "error").length;
  const soLuuY = issues.length - soLoi;
  const suaSet = useMemo(() => cacChoSua(flow.graph, graph), [flow, graph]);
  const doiSoDo = suaSet.size > 0;
  const doi = doiSoDo || bat !== flow.active;
  const chan = soLoi > 0 && (doiSoDo || (bat && !flow.active));
  // Chưa có bước thì dù công tắc lưu đang bật, chứng từ gửi đi vẫn chốt luôn: đầu trang nói đúng như danh sách.
  const soBuocCo = stepCount(graph);
  const canDuyetLuong = canDuyetKhi(bat, soBuocCo);

  // Thêm bước đầu tiên là muốn có người duyệt: bật luôn.
  const sua = useCallback((g: FlowGraph) => {
    setLoiLuu(null);
    setBao(null);
    if (stepCount(graph) === 0 && stepCount(g) > 0) setBat(true);
    ls.sua(g);
  }, [ls, graph]);
  const nut = chon?.split(":")[0];
  const conNut = Boolean(nut && graph.nodes.some((n) => n.id === nut));
  // "Thử với chứng từ": bảng bên phải đổi thành ô thử, sơ đồ tô đường đi; bấm một khối thì về cấu hình.
  const [dangThu, setDangThu] = useState(false);
  const [thu, setThu] = useState<TrangThu>(THU_TRONG);
  const chonNut = useCallback((id: string | null) => {
    if (id) setDangThu(false);
    setChon(id);
    if (id?.includes(":")) setTab("nhanh");
  }, []);

  const xoa = (id: string) => {
    const n = graph.nodes.find((x) => x.id === id);
    if (!n || n.kind === "start" || n.kind === "end" || n.kind === "join") return;
    sua(removeNode(graph, id));
    setChon(null);
    setBao({ chu: n.kind === "step" ? "Đã xóa bước" : "Đã xóa chỗ rẽ nhánh", hoan: true });
  };
  const chepBuoc = (id: string) => {
    const c = copyOfStep(graph, id);
    if (c) {
      setChep(c);
      setBao({ chu: "Đã chép bước, bấm dấu cộng để dán" });
    }
  };
  const themVao = (kieu: "buoc" | "dieu-kien" | "song-song" | "dan") => {
    if (!them) return;
    const ra = kieu === "dieu-kien" ? insertCondition(graph, them.cho)
      : kieu === "song-song" ? insertParallel(graph, them.cho)
        : insertStep(graph, them.cho, kieu === "dan" ? chep ?? {} : {});
    setThem(null);
    if (!ra.id) return;
    sua(ra.graph);
    setChon(ra.id);
    setTab(kieu === "dieu-kien" ? "nhanh" : "ai");
  };

  const within = useMemo<WithinUnit>(() => (unit, root) => {
    // `unitOptions` xếp theo cây: con đứng ngay sau cha với bậc sâu hơn.
    const i = du.phong.findIndex((p) => p.id === root);
    if (i < 0) return false;
    if (unit === root) return true;
    for (let j = i + 1; j < du.phong.length && du.phong[j]!.depth > du.phong[i]!.depth; j += 1) {
      if (du.phong[j]!.id === unit) return true;
    }
    return false;
  }, [du]);
  const thuMo = dangThu && muc === "so-do" && daVe;
  const dap = useThu(token, loai, dienTenBuoc(graph, moTa), thu, thuMo);
  const route = thuMo && !dap.cu ? dap.kq?.route : undefined;
  const duong = useMemo(() => duongDaTraLoi(thuMo, dap), [thuMo, dap.cu, dap.kq]); // eslint-disable-line react-hooks/exhaustive-deps
  // Danh sách dọc trên điện thoại: cuộn tới nhánh chứng từ thử đi vào.
  useEffect(() => {
    khung.current?.querySelector(".qtl__ds .qtl__nhanh.is-di")?.scrollIntoView({ block: "start" });
  }, [duong]);
  const tenBuocCua = (id: string) => {
    const n = graph.nodes.find((x) => x.id === id);
    return n?.kind === "step" ? moTa.buoc(n, soBuoc(graph).get(id) ?? 0).title : "đã bỏ";
  };

  const doiCanDuyet = (v: boolean) => {
    setLoiLuu(null);
    const dau = graph.nodes.find((n) => n.kind === "start");
    if (!v || soBuocCo > 0 || !dau) {
      setBat(v);
      return;
    }
    const ra = insertStep(graph, { from: dau.id });
    if (!ra.id) return;
    sua(ra.graph);
    setDaVe(true);
    setChon(ra.id);
    setTab("ai");
    onMuc("so-do");
  };

  const luu = async (daHoi = false) => {
    if (!doi || chan || dangLuu) return;
    if (!daHoi && doiSoDo && soBuocCo === 0 && stepCount(flow.graph) > 0) {
      setHoiKhongBuoc(true);
      return;
    }
    setDangLuu(true);
    setLoiLuu(null);
    try {
      const kq = await duyetApi.saveFlow(token, loai, {
        ...(doiSoDo ? { definition: dienTenBuoc(graph, moTa) } : {}),
        ...(bat !== flow.active ? { active: bat } : {}),
        expectedVersion: flow.version,
      });
      // Trang tải lại ngay sau đây nên câu báo đi theo toast của AppShell.
      phatToast(doiSoDo && kq?.version ? `Đã lưu bản ${kq.version}.` : "Đã lưu.", "ok");
      setDaLuu(true);
      onTaiLai();
    } catch (e) {
      const ma = maLoiDuyet(e);
      setLoiLuu(ma === "FLOW_CONFLICT" ? { chu: "Có người vừa lưu luồng này. Tải lại để xem bản mới.", taiLai: true }
        : ma === "FLOW_INVALID" ? { chu: "Luồng chưa lưu được, xem chỗ báo lỗi trên sơ đồ.", taiLai: false }
          : { chu: e instanceof Error && e.message ? e.message : "Không lưu được luồng duyệt. Thử lại.", taiLai: false });
    } finally {
      setDangLuu(false);
    }
  };
  const boSua = useCallback(() => { ls.datLai(flow.graph); setBat(flow.active); setLoiLuu(null); setChon(null); }, [ls.datLai, flow]);
  const [daLuu, setDaLuu] = useState(false);
  const chanRoi = useChanRoiTrang(doi && !daLuu, onVe, boSua);

  // Phím tắt: hoàn tác, làm lại, lưu, xóa nút đang chọn, đóng bảng.
  const phim = useRef<(e: KeyboardEvent) => void>(() => {});
  phim.current = (e) => {
    const trongO = (e.target as HTMLElement | null)?.closest("input, textarea, select, [role=listbox], [role=menu]");
    const k = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && k === "s") { e.preventDefault(); void luu(); return; }
    if (trongO || chiXem || muc !== "so-do") return;
    if ((e.ctrlKey || e.metaKey) && k === "z") { e.preventDefault(); if (e.shiftKey) ls.lamLai(); else ls.hoan(); }
    else if ((e.ctrlKey || e.metaKey) && k === "y") { e.preventDefault(); ls.lamLai(); }
    else if (e.key === "Delete" && chon && !chon.includes(":")) { e.preventDefault(); xoa(chon); }
    else if (e.key === "Escape") setChon(null);
  };
  useEffect(() => {
    const f = (e: KeyboardEvent) => phim.current(e);
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, []);
  useEffect(() => {
    if (!bao) return;
    const t = window.setTimeout(() => setBao(null), 5000);
    return () => window.clearTimeout(t);
  }, [bao]);

  // Thu sơ đồ vừa bề ngang còn lại. Tự thu không nhỏ hơn 80% từ 1024 trở lên (chữ còn đọc được), 60% ở
  // màn hẹp hay khi bấm "Vừa khung"; rộng hơn nữa thì cuộn ngang.
  const vuaKhung = useCallback((caCao = false) => {
    const k = khung.current;
    const to = k?.querySelector<HTMLElement>(".qtl__to");
    if (!k || !to || !to.offsetWidth) return;
    const le = getComputedStyle(k);
    const rong = k.clientWidth - parseFloat(le.paddingLeft) - parseFloat(le.paddingRight);
    const ti = Math.min(rong / to.offsetWidth, caCao ? k.clientHeight / to.offsetHeight : 1, 1);
    setZoom(Math.max(window.innerWidth >= 1024 && !caCao ? 0.8 : 0.6, Math.floor(ti * 100) / 100));
  }, []);
  // Mở trang, mở hay đóng bảng bên, đổi cỡ cửa sổ: thu lại cho vừa.
  useLayoutEffect(() => {
    vuaKhung();
    const k = khung.current;
    if (!k || typeof ResizeObserver === "undefined") return;
    const theo = new ResizeObserver(() => vuaKhung());
    theo.observe(k);
    return () => theo.disconnect();
  }, [daVe, conNut, thuMo, muc, vuaKhung]);
  // Khối đang chọn luôn nằm trong khung; không chọn gì thì đầu luồng ở giữa.
  useEffect(() => {
    const k = khung.current;
    if (!k) return;
    if (chon) k.querySelector(`[data-nut="${nut}"]`)?.scrollIntoView({ block: "nearest", inline: "center" });
    else k.scrollLeft = (k.scrollWidth - k.clientWidth) / 2;
  }, [daVe, chon, nut, zoom, muc]);

  const tenLoai = du.loai?.title ?? "Luồng duyệt";
  const ghiChu = canDuyetLuong && flow.version > 0 ? `Bản ${flow.version}` : "";
  const nodeTc = menuTc ? graph.nodes.find((n) => n.id === menuTc.id) : undefined;
  const nc: NguCanh = { token, loai, truong: du.truong, giu: du.giu, phong: du.phong, ten, nhoNguoi, nhoMuc, chiXem, ket: du.loai?.onEnd };
  const NutTrangThai = soLoi ? AlertCircle : soLuuY ? Info : CheckCircle2;

  return (
    <main className="qtd qtd--luong">
      <header className="qtl__dau">
        <button type="button" className="qtl__nut-icon" aria-label="Về danh sách loại chứng từ"
          onClick={() => (doi ? setHoiBo(true) : onVe())}><ChevronLeft size={20} /></button>
        <IconLoai type={loai} />
        <h1>{tenLoai}</h1>
        <CongTac nhan={canDuyetLuong ? "Cần duyệt" : "Không cần duyệt"} bat={canDuyetLuong} khoa={chiXem}
          onDoi={doiCanDuyet} />
        <span className="qtl__phu">{ghiChu}{canDuyetLuong && du.loai?.flow?.savedAt ? ` dùng từ ${ngayNgan(du.loai.flow.savedAt)}` : ""}</span>
        {daVe && muc === "so-do" && (
          <div className="qtl__dau-phai">
          {(soBuocCo > 0 || issues.length > 0) && <button type="button" className={`qtl__trang-thai${soLoi ? " is-loi" : ""}`}
            onClick={(e) => setMenuLoi(e.currentTarget)}>
            <NutTrangThai size={16} aria-hidden="true" />
            {soLoi ? `${soLoi} lỗi` : soLuuY ? `${soLuuY} lưu ý` : "Không có lỗi"}
          </button>}
          <button type="button" className={`btn ${thuMo ? "btn--primary" : "btn--secondary"}`} aria-pressed={thuMo}
            onClick={() => { setDangThu(!thuMo); setChon(null); }}>
            <FlaskConical size={16} aria-hidden="true" />Thử với chứng từ
          </button>
          </div>
        )}
      </header>
      <div className="qtl__muc"><DaiTab ds={MUC} chon={muc} onChon={onMuc} nhan="Mục của loại chứng từ" /></div>

      {muc === "so-do" && soBuocCo === 0 && (
        <p className="qtl__khong-buoc">
          Chưa có bước duyệt nào, nên gửi là chốt luôn.
          {!chiXem && (daVe ? " Muốn có người duyệt thì bấm dấu cộng để thêm bước." : " Muốn có người duyệt thì chọn một mẫu bên dưới.")}
        </p>
      )}

      {muc === "trang-thai" ? (
        <TrangThai token={token} loai={loai} thieu={thieu} onLuong={() => onMuc("so-do")} />
      ) : muc === "nhat-ky" ? (
        <NhatKy nc={nc} onDung={() => onMuc("so-do")} />
      ) : !daVe && !chiXem ? (
        <LuongTrong token={token} tenLoai={tenLoai} goiY={du.goiY} truong={du.truong} onVe={(g) => { if (g) sua(g); setDaVe(true); }} />
      ) : (
        <div className={`qtl__than${conNut || thuMo ? " co-bang" : ""}${thuMo ? " dang-thu" : ""}`}>
          <div className="qtl__vung">
            <div ref={khung} className="qtl__cuon" onPointerDown={(e) => { if (e.target === e.currentTarget) setChon(null); }}>
              <SoDo graph={graph} issues={issues} thieu={thieu} moTa={moTa} chon={chon} sua={suaSet} zoom={zoom} chiXem={chiXem}
                tuChoiCua={menuTc?.id ?? re ?? (graph.nodes.some((n) => n.id === chon && n.kind === "step") ? chon : null)}
                duong={duong} nhanhDi={route?.choices} onChon={chonNut} onRe={setRe}
                onThem={(cho, neo) => setThem({ cho, neo })}
                onMenu={chiXem ? undefined : (id, neo) => setMenuNut({ id, neo })}
                onTuChoi={(id, neo) => setMenuTc({ id, neo })} />
            </div>
            <div className="qtl__zoom">
              <button type="button" className="qtl__nut-icon" aria-label="Thu nhỏ"
                onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.1).toFixed(2))))}><ZoomOut size={16} /></button>
              <button type="button" className="qtl__nut-icon" aria-label="Vừa khung" onClick={() => vuaKhung(true)}><Maximize2 size={16} /></button>
              <button type="button" className="qtl__nut-icon" aria-label="Phóng to"
                onClick={() => setZoom((z) => Math.min(1.6, Number((z + 0.1).toFixed(2))))}><ZoomIn size={16} /></button>
            </div>
          </div>
          {thuMo ? (
            <aside className="qtl__ben">
              <Thu graph={graph} nc={nc} dap={dap} within={within} tenBuocCua={tenBuocCua} state={thu} onDoi={setThu}
                onDong={() => setDangThu(false)} />
            </aside>
          ) : conNut && chon && (
            <aside className="qtl__ben">
              <BangCauHinh graph={graph} chon={chon} issues={issues} thieu={thieu} nc={nc} moTa={moTa} tab={tab} onTab={setTab}
                sua={sua} onDong={() => setChon(null)} onChep={chepBuoc} onXoa={xoa} onChon={setChon} />
            </aside>
          )}
        </div>
      )}

      {bao && (
        <div className="qtl__bao" role="status">
          <span>{bao.chu}</span>
          {bao.hoan && <button type="button" onClick={() => { ls.hoan(); setBao(null); }}>Hoàn tác</button>}
        </div>
      )}

      {!chiXem && muc === "so-do" && (doi || ls.hoanDuoc || ls.lamLaiDuoc || loiLuu) && (
        <footer className="qtl__luu">
          <button type="button" className="qtl__nut-icon" aria-label="Hoàn tác" disabled={!ls.hoanDuoc} onClick={ls.hoan}><Undo2 size={18} /></button>
          <button type="button" className="qtl__nut-icon" aria-label="Làm lại" disabled={!ls.lamLaiDuoc} onClick={ls.lamLai}><Redo2 size={18} /></button>
          <span className="qtl__luu-chu" aria-live="polite">
            {loiLuu ? <span className="is-loi">{loiLuu.chu}</span>
              : !doi ? <span className="qtl__phu">Luồng có {stepCount(graph)} bước, chưa có thay đổi</span>
                : (
                  <>
                    Đã sửa {Math.max(soChoSua(flow.graph, graph), 1)} chỗ.{" "}
                    {soLoi ? <span className="is-loi">Còn {soLoi} lỗi.</span> : <span className="qtl__phu">Chứng từ đã gửi vẫn đi luồng cũ.</span>}
                  </>
                )}
          </span>
          {loiLuu?.taiLai && <button type="button" className="btn btn--secondary" onClick={onTaiLai}>Tải lại</button>}
          <button type="button" className="btn btn--secondary" disabled={!doi || dangLuu} onClick={boSua}>Bỏ thay đổi</button>
          <button type="button" className="btn btn--primary" disabled={!doi || chan || dangLuu} onClick={() => void luu()}>
            {dangLuu ? "Đang lưu…" : "Lưu luồng"}
          </button>
        </footer>
      )}

      {them && (
        <MenuNoi neo={them.neo} nhan="Thêm vào đây" onDong={() => setThem(null)}>
          <MucMenu icon={<UserCheck size={15} />} onClick={() => themVao("buoc")}>Bước duyệt</MucMenu>
          <MucMenu icon={<GitBranch size={15} />} onClick={() => themVao("dieu-kien")}>Điều kiện</MucMenu>
          <MucMenu icon={<Split size={15} />} onClick={() => themVao("song-song")}>Song song</MucMenu>
          {chep && <MucMenu icon={<ClipboardPaste size={15} />} onClick={() => themVao("dan")}>Dán bước đã chép</MucMenu>}
        </MenuNoi>
      )}
      {menuNut && (
        <MenuNoi neo={menuNut.neo} nhan="Thao tác với khối" onDong={() => setMenuNut(null)}>
          {graph.nodes.some((n) => n.id === menuNut.id && n.kind === "step") && (
            <MucMenu onClick={() => { chepBuoc(menuNut.id); setMenuNut(null); }}>Chép bước</MucMenu>
          )}
          <MucMenu nguy onClick={() => { xoa(menuNut.id); setMenuNut(null); }}>Xóa</MucMenu>
        </MenuNoi>
      )}
      {menuTc && nodeTc?.kind === "step" && (
        <MenuTuChoi neo={menuTc.neo} graph={graph} node={nodeTc} moTa={moTa} dich={dichTuChoi(moTa.ket)}
          ten={nodeTc.title || moTa.buoc(nodeTc, soBuoc(graph).get(nodeTc.id) ?? 0).title}
          sua={sua} onDong={() => setMenuTc(null)} />
      )}
      {menuLoi && (
        <MenuNoi neo={menuLoi} nhan="Lỗi và lưu ý" rong={340} onDong={() => setMenuLoi(null)}>
          {!issues.length && <p className="qtl__menu-dau">Luồng không có lỗi hay lưu ý</p>}
          {issues.map((i, o) => (
            <MucMenu key={o} nguy={i.level === "error"} onClick={() => {
              setMenuLoi(null);
              if (i.node) chonNut(i.branch ? `${i.node}:${i.branch}` : i.node);
            }}>{moTa.cauLoi(i)}</MucMenu>
          ))}
        </MenuNoi>
      )}
      <ConfirmDialog open={hoiKhongBuoc} title="Lưu luồng không còn bước nào?"
        message="Chứng từ loại này gửi đi là chốt luôn, không ai duyệt." confirmLabel="Lưu không có bước" cancelLabel="Ở lại"
        onConfirm={() => { setHoiKhongBuoc(false); void luu(true); }} onCancel={() => setHoiKhongBuoc(false)} />
      <ConfirmDialog open={hoiBo || chanRoi.dangHoi} title="Bỏ thay đổi chưa lưu?" message="Luồng đang sửa sẽ giữ như bản đã lưu."
        confirmLabel="Bỏ thay đổi" cancelLabel="Ở lại" danger
        onConfirm={() => (chanRoi.dangHoi ? chanRoi.roi() : onVe())}
        onCancel={() => { setHoiBo(false); chanRoi.oLai(); }} />
    </main>
  );
}
