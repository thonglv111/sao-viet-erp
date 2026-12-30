// Chi tiết 1 LỆNH SẢN XUẤT, cùng khuôn trang bài ghép (spec 2026-12-28): tab "Lệnh in" bày quy cách, vật
// liệu đầu vào, công đoạn và tờ in trên một trang; một nút Lưu gửi cả trang.
//
// Trạng thái `nhap ↔ cho_bo_sung` do SERVER lật sau mỗi lần lưu — client luôn lấy lại từ response,
// không tự đoán. `san_sang` là hành động của NGƯỜI (server trả 409 nếu còn thiếu).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  LSX_THIEU_LABELS,
  nhanMa,
  api,
  type DanhMucDoiBuoc,
  type DanhMucDoiVatTu,
  type KhuonChonDuoc,
  type KhuonMoiInput,
  type LsxActivity,
  type LsxDetail,
  type LsxDinhKem,
  type LsxPhuThuocOption,
  type LsxDen, type LsxTongQuanOut,
  type LsxUpdateBody,
  type LsxXemTruocRoutingRow,
} from "../api/client";
import { useAuth } from "../auth/useAuth";
import { chuCon } from "../lib/chuCon";
import { useCan, useTat } from "../auth/permissions";
import { Button } from "../components/Button";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { DinhKemTep } from "../components/DinhKemTep";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icons";
import { Timeline } from "../components/Timeline";
import { tgcApi, type TgcTrangThaiViec } from "../api/thueGiaCong";
import { TronGoiDialog } from "./thue-gia-cong/TronGoiDialog";
import { KhoiThueGiaCong } from "./thue-gia-cong/TrangThaiBuocNgoai";
import { LsxRoutingTable, type NhapCongDoan } from "./LsxRoutingTable";
import { KhoiVatLieu } from "./KhoiVatLieu";
import { donViChuoi, nhanPhanThieu, themKhuonVaoLenh } from "./lsxBuoc";
import { bangKeVatTu, buocRiengCuaLenh, giayVaVatTuQuyCach } from "./lsxVatTu";
import { useNapTenDonVi } from "./tenDonVi";
import { useDanhMucBuoc } from "./lenh-san-xuat/danhMucBuoc";
import { useThayDoiMoi } from "./lenh-san-xuat/bai/useThayDoiMoi";
import { DauLenhSx, type MucThem, type Tab } from "./lenh-san-xuat/lenh/DauLenhSx";
import { QuyCachLenh } from "./lenh-san-xuat/lenh/QuyCachLenh";
import { ToInLenh, coCotToIn, soToIn } from "./lenh-san-xuat/lenh/ToInLenh";
import { CuoiLenh, type NhapThongTin } from "./lenh-san-xuat/lenh/CuoiLenh";
import { VatTuLenh } from "./lenh-san-xuat/lenh/VatTuLenh";
import { BangLoi, ngayGio, num } from "./keHoachSxShared";
import "./lenh-san-xuat/bai/bai-in.css";
import "./lenh-san-xuat/lenh/lenh-in.css";

/** Khớp `MAX_BYTES` của `services/lsx_dinh_kem.py` — máy chủ vẫn là nơi chặn thật. */
export const DINH_KEM_MAX_BYTES = 50 * 1024 * 1024;

const cau = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

/** Việc thuê gia công TRỌN GÓI của lệnh (huỷ trọn gói xoá luôn việc nên có là còn sống). */
function timTronGoi(ds: TgcTrangThaiViec[]): TgcTrangThaiViec | null {
  return ds.find((x) => x.kieu === "tron_goi") ?? null;
}

/** Bước này lệch những gì. Bảng cũ → mới đầy đủ nằm trong hộp thoại — băng chỉ cần đủ để người lập
 *  kế hoạch quyết CÓ MỞ RA XEM hay không. */
function tomTatBuoc(b: DanhMucDoiBuoc): string[] {
  const y: string[] = [];
  if (b.vat_tu_them.length) y.push(`thêm ${b.vat_tu_them.length} vật tư`);
  if (b.vat_tu_lech.length) y.push(`${b.vat_tu_lech.length} vật tư lệch số`);
  if (b.vat_tu_bo.length) y.push(`${b.vat_tu_bo.length} vật tư danh mục không còn bung`);
  if (b.may_canh_bao) y.push(b.may_canh_bao);
  return y;
}

const nhapTuLenh = (d: LsxDetail): NhapThongTin => ({
  ten: d.ten,
  is_rush: d.is_rush,
  ghi_chu: d.ghi_chu ?? "",
  so_luong_dat: Number(d.so_luong_dat),
});

/** Chỉ những ô đã sửa. `null` = chưa sửa gì. */
function bodySua(d: LsxDetail, n: NhapThongTin): LsxUpdateBody | null {
  const cu = nhapTuLenh(d);
  const body: LsxUpdateBody = {};
  if (n.ten !== cu.ten) body.ten = n.ten;
  if (n.is_rush !== cu.is_rush) body.is_rush = n.is_rush;
  if (n.ghi_chu !== cu.ghi_chu) body.ghi_chu = n.ghi_chu || null;
  if (n.so_luong_dat !== cu.so_luong_dat) body.so_luong_dat = n.so_luong_dat;
  return Object.keys(body).length ? body : null;
}

export function LsxDetailView({
  lsxId,
  onBack,
  onChanged: onChangedNgoai,
  navigate,
  onMoBai,
  moBuoc,
  eventTick = 0,
  dinhKemTick,
}: {
  lsxId: number;
  onBack: () => void;
  onChanged: () => void;
  navigate?: (id: string, params?: Record<string, unknown>) => void;
  /** Mở bài ghép chứa lệnh này, ngay trong màn Lệnh sản xuất. */
  onMoBai?: (baiId: number) => void;
  /** `step_key` của bước cần mở ngay khi vào (trang bài bấm từ mục còn thiếu hoặc từ bảng công đoạn). */
  moBuoc?: string;
  /** Tick SSE của `AppShell`. Màn này KHÔNG tự nạp lại theo nó (bản đang sửa sẽ mất), chỉ báo có mới. */
  eventTick?: number;
  /** Số lần tệp đính kèm của RIÊNG lệnh này đổi (SSE). Danh sách tệp không có ô nhập dở dang nên tự
   *  nạp lại ngay. */
  dinhKemTick?: number;
}) {
  const { token } = useAuth();
  const can = useCan();
  const canUpdate = can("san_xuat", "update");
  const canDelete = can("san_xuat", "delete");
  // Nhãn đơn vị đọc từ DANH MỤC; hook tự vẽ lại khi danh mục về.
  useNapTenDonVi();
  // Bản cài tắt Thuê gia công (In Hà Phương): không có mục thuê trọn gói.
  const coTgc = !useTat()("thue_gia_cong");
  const boKcs = useTat()("kcs");

  const [d, setD] = useState<LsxDetail | null>(null);
  const [n, setN] = useState<NhapThongTin | null>(null);
  const [nhapCd, setNhapCd] = useState<NhapCongDoan | null>(null);
  /** Đổi số này là bảng công đoạn dựng lại từ bản đã lưu (Hoàn tác). */
  const [lanVe, setLanVe] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangLuu, setDangLuu] = useState(false);
  const [dangDoi, setDangDoi] = useState(false);
  const [tab, setTab] = useState<Tab>("lenh");
  const [soDo, setSoDo] = useState(false);
  const [moBuocReq, setMoBuocReq] = useState<{ id: number; lan: number } | null>(null);
  const [tieuDiem, setTieuDiem] = useState<{ id: string } | null>(null);
  /** Việc đang chờ người dùng đồng ý bỏ thay đổi. */
  const [hoi, setHoi] = useState<{ lam: () => void } | null>(null);
  const [askDelete, setAskDelete] = useState(false);
  const [moTronGoi, setMoTronGoi] = useState(false);
  // Việc thuê gia công của lệnh (chỉ đọc). Có việc trọn gói thì lệnh không xuống xưởng.
  const [tgcDs, setTgcDs] = useState<TgcTrangThaiViec[]>([]);
  const tronGoi = timTronGoi(tgcDs);
  const trangThaiNgoai = useMemo(() => {
    const m: Record<string, TgcTrangThaiViec> = {};
    for (const v of tgcDs) for (const k of v.step_keys) m[k] = v;
    return m;
  }, [tgcDs]);
  const [xemDmDoi, setXemDmDoi] = useState(false);
  const [dongBo, setDongBo] = useState(false);
  const [dongBoErr, setDongBoErr] = useState<string | null>(null);
  const [xemTcDoi, setXemTcDoi] = useState(false);
  const [capNhatTc, setCapNhatTc] = useState(false);
  const [capNhatTcErr, setCapNhatTcErr] = useState<string | null>(null);
  const [acts, setActs] = useState<LsxActivity[] | null>(null);
  const [tepDk, setTepDk] = useState<LsxDinhKem[] | null>(null);
  const [loiTepDk, setLoiTepDk] = useState<string | null>(null);
  const napTepSeq = useRef(0);
  /** Ba đèn "vướng gì". Chưa về = `null` ⇒ chưa vẽ gì. */
  const [den, setDen] = useState<LsxTongQuanOut["items"][number] | null>(null);

  // Danh mục cho dropdown — nạp MỘT LẦN ở đây rồi truyền xuống bảng công đoạn.
  const { congDoanRefs, toRefs, mayRefs, vatTuRefs, giayRefs } = useDanhMucBuoc(token);
  const [khuonRefs, setKhuonRefs] = useState<KhuonChonDuoc[] | null>(null);
  const [phuThuocRefs, setPhuThuocRefs] = useState<LsxPhuThuocOption[]>([]);

  const { coMoi, danhDauXem, tuLam } = useThayDoiMoi(eventTick);
  const coMoiRef = useRef(coMoi);
  coMoiRef.current = coMoi;
  const daLam = useCallback(() => {
    tuLam();
    onChangedNgoai();
  }, [tuLam, onChangedNgoai]);

  /** Nhận bản của máy chủ, bỏ mọi chỗ đang sửa. */
  const nhan = useCallback((r: LsxDetail) => {
    danhDauXem();
    setD(r);
    setN(nhapTuLenh(r));
    setNhapCd(null);
  }, [danhDauXem]);

  // Lệnh + lần gia công ngoài: CHỜ cả hai rồi mới vẽ (trọn gói quyết bố cục). Đèn: không chờ.
  /** `d` mà đèn đã được hỏi cho nó — effect đèn bên dưới bỏ qua, khỏi gọi lần hai. */
  const denChoD = useRef<LsxDetail | null>(null);
  const load = useCallback(() => {
    if (!token) return;
    setLoading(true);
    setLoi(null);
    const hoiDen = api.lsx.tongQuan(token, [lsxId]).then((r) => r.items[0] ?? null, () => null);
    Promise.all([
      api.lsx.get(token, lsxId),
      // Khối thuê gia công hỏng thì lệnh vẫn mở được — khối tự nạp lại theo tick SSE sau.
      coTgc ? tgcApi.cuaLenh(token, lsxId).catch(() => null) : null,
    ])
      .then(([r, ds]) => {
        denChoD.current = r;
        tuLam();   // mở trang: máy chủ tắt chấm rồi báo lại cho chính mình
        nhan(r);
        setTgcDs(ds ?? []);
        hoiDen.then((x) => { if (denChoD.current === r) setDen(x); });
      })
      .catch((e: unknown) => setLoi(cau(e)))
      .finally(() => setLoading(false));
  }, [token, lsxId, coTgc, nhan, tuLam]);

  useEffect(() => load(), [load]);

  // Khối thuê gia công CHỈ ĐỌC nên tự nạp theo tick SSE.
  useEffect(() => {
    if (!token || !eventTick || !coTgc) return;
    let song = true;
    tgcApi.cuaLenh(token, lsxId).then((ds) => { if (song) setTgcDs(ds); }).catch(() => {});
    return () => { song = false; };
  }, [token, lsxId, eventTick, coTgc]);

  // Vào thẳng một bước: mở ngăn của bước đó, đúng một lần.
  const canMoBuoc = useRef(moBuoc);
  useEffect(() => {
    const buoc = canMoBuoc.current && d?.cong_doans.find((c) => c.step_key === canMoBuoc.current);
    if (!buoc) return;
    canMoBuoc.current = undefined;
    setMoBuocReq({ id: buoc.id, lan: Date.now() });
  }, [d]);

  const napKhuon = useCallback(() => {
    if (!token) return;
    api.lsx.khuonChonDuoc(token, lsxId).then(setKhuonRefs).catch(() => setKhuonRefs(null));
  }, [token, lsxId]);
  useEffect(() => napKhuon(), [napKhuon]);

  // Đèn gọi RỜI khỏi lệnh vì endpoint tổng quan chạy engine cân đối; nạp lại sau mỗi lần lưu.
  useEffect(() => {
    if (!token || !d || denChoD.current === d) return;
    denChoD.current = d;
    let huy = false;
    api.lsx
      .tongQuan(token, [lsxId])
      .then((r) => { if (!huy) setDen(r.items[0] ?? null); })
      .catch(() => { if (!huy) setDen(null); });   // đèn hỏng thì màn vẫn dùng được
    return () => { huy = true; };
  }, [token, lsxId, d]);

  useEffect(() => {
    if (!token) return;
    api.lsx.phuThuocOptions(token, lsxId).then(setPhuThuocRefs).catch(() => setPhuThuocRefs([]));
  }, [token, lsxId]);

  // Nạp NGAY khi mở lệnh để nhãn tab có số tệp; nạp lại khi SSE báo đổi.
  const napTepDk = useCallback(() => {
    if (!token) return;
    const luot = ++napTepSeq.current;
    setLoiTepDk(null);
    api.lsx
      .dinhKem(token, lsxId)
      .then((r) => { if (luot === napTepSeq.current) setTepDk(r.items); })
      .catch((e: unknown) => {
        if (luot === napTepSeq.current) {
          setLoiTepDk(e instanceof ApiError ? e.message : "Không tải được danh sách tệp");
        }
      });
  }, [token, lsxId]);
  useEffect(() => {
    napTepDk();
    setActs(null);   // thêm/xoá tệp thì sổ nhật ký đã cũ
  }, [napTepDk, dinhKemTick]);

  const taiDinhKem = useCallback(
    async (file: File) => {
      if (!token) throw new ApiError("Phiên đăng nhập đã hết", 401);
      const tep = await api.lsx.taiDinhKem(token, lsxId, file);
      setTepDk((ds) => [tep, ...(ds ?? []).filter((x) => x.id !== tep.id)]);
      setActs(null);
    },
    [token, lsxId],
  );
  const xoaDinhKem = useCallback(
    async (tep: { id: number }) => {
      if (!token) throw new ApiError("Phiên đăng nhập đã hết", 401);
      await api.lsx.xoaDinhKem(token, lsxId, tep.id);
      setTepDk((ds) => (ds ?? []).filter((x) => x.id !== tep.id));
      setActs(null);
    },
    [token, lsxId],
  );

  // Nhật ký nạp LƯỜI — chỉ khi mở tab.
  useEffect(() => {
    if (tab !== "nhatky" || !token || acts !== null) return;
    api.lsx.activity(token, lsxId).then((r) => setActs(r.items)).catch(() => setActs([]));
  }, [tab, token, lsxId, acts]);

  useEffect(() => {
    if (!tieuDiem) return;
    const el = document.getElementById(tieuDiem.id);
    el?.scrollIntoView?.({ block: "center" });
    el?.querySelector<HTMLElement>("button, input")?.focus({ preventScroll: true });
  }, [tieuDiem]);

  /** Thẻ việc lấy bộ tiêu chí KCS mới của danh mục. Không đụng lịch hay phân công. */
  async function capNhatTieuChi() {
    if (!token) return;
    setCapNhatTc(true);
    setCapNhatTcErr(null);
    try {
      nhanGiuSua(await api.lsx.capNhatTieuChiKcs(token, lsxId));
      setXemTcDoi(false);
      daLam();
    } catch (e: unknown) {
      setCapNhatTcErr(cau(e));
    } finally {
      setCapNhatTc(false);
    }
  }

  /** Lấy số mới nhất của danh mục cho CẢ lệnh. Server không xoá dòng vật tư nào. */
  async function capNhatTheoDanhMuc() {
    if (!token) return;
    setDongBo(true);
    setDongBoErr(null);
    try {
      nhanGiuSua(await api.lsx.dongBoDanhMuc(token, lsxId));
      setXemDmDoi(false);
      daLam();
    } catch (e: unknown) {
      setDongBoErr(cau(e));
    } finally {
      setDongBo(false);
    }
  }

  /** Nhận bản mới của máy chủ nhưng giữ các ô thông tin đang gõ dở. */
  function nhanGiuSua(r: LsxDetail) {
    const cu = d && nhapTuLenh(d);
    const khac = Object.fromEntries(
      Object.entries(n ?? {}).filter(([k, v]) => cu && v !== cu[k as keyof NhapThongTin]),
    ) as Partial<NhapThongTin>;
    nhan(r);
    setN({ ...nhapTuLenh(r), ...khac });
  }
  const nhanGiuSuaRef = useRef(nhanGiuSua);
  nhanGiuSuaRef.current = nhanGiuSua;
  /** Đổi vật liệu đầu vào ⇒ máy chủ đã dựng lại bước chuẩn bị. */
  const doiVatLieu = useCallback((r: LsxDetail) => {
    nhanGiuSuaRef.current(r);
    daLam();
  }, [daLam]);

  /** Tạo dao mới cho một bước. Khách + loại lấy từ lệnh và bước, không hỏi lại. */
  const taoKhuon = useCallback(
    async (input: KhuonMoiInput) => {
      if (!token) throw new Error("Chưa đăng nhập.");
      const row = await api.lsx.khuonMoi(token, lsxId, input);
      // Đang báo có thay đổi của người khác thì giữ mốc cũ, để lúc lưu vẫn chặn.
      const giuMoc = coMoiRef.current;
      setKhuonRefs((prev) => [...(prev ?? []), row]);
      napKhuon();
      daLam();
      setD((prev) => prev && themKhuonVaoLenh(prev, input.buoc_id, row));
      // Chỉ lấy phần "còn thiếu" và mốc sửa, không thay công đoạn: bảng có thể đang sửa dở.
      api.lsx.get(token, lsxId).then((r) => setD((prev) => prev && {
        ...nhanPhanThieu(prev, r), updated_at: giuMoc ? prev.updated_at : r.updated_at,
      })).catch(() => {});
      return row;
    },
    [token, lsxId, napKhuon, daLam],
  );

  const napGoiY = useCallback(
    async (buocId: number) => (token && d ? api.lsx.goiYVatTuBuoc(token, d.id, buocId) : []),
    [token, d],
  );
  const macDinhBuoc = useCallback(
    async (congDoanId: number) => {
      if (!token || !d) throw new Error("chưa sẵn sàng");
      return api.lsx.macDinhBuoc(token, d.id, congDoanId);
    },
    [token, d],
  );
  const xemTruocBuoc = useCallback(
    async (stepKey: string, dang: Parameters<typeof api.lsx.xemTruocBuoc>[3]) => {
      if (!token || !d) throw new Error("chưa sẵn sàng");
      return api.lsx.xemTruocBuoc(token, d.id, stepKey, dang);
    },
    [token, d],
  );
  const xemTruocRouting = useCallback(
    async (rows: LsxXemTruocRoutingRow[]) => {
      if (!token || !d) throw new Error("chưa sẵn sàng");
      return (await api.lsx.xemTruocRouting(token, d.id, rows)).cong_doans;
    },
    [token, d],
  );

  const thongTin = d && n ? bodySua(d, n) : null;
  const coDoi = !!thongTin || !!nhapCd;

  /** Rời chỗ đang đứng: còn thay đổi chưa lưu thì hỏi trước. */
  const roi = (lam: () => void) => (coDoi ? setHoi({ lam }) : lam());

  function lamMoi() {
    load();
    napKhuon();
  }

  async function luu() {
    if (!token || !d || !coDoi) return;
    setDangLuu(true);
    setLoi(null);
    let daGhi = false;
    try {
      // Soát mốc trước khi ghi thứ đầu tiên: người lưu sau phải tải lại.
      if ((await api.lsx.get(token, d.id)).updated_at !== d.updated_at) {
        setLoi(`${d.ma} vừa được người khác sửa. Bấm Tải lại để lấy bản mới rồi sửa lại phần của bạn.`);
        return;
      }
      if (thongTin) {
        const r = await api.lsx.update(token, d.id, thongTin);
        daGhi = true;
        // Còn công đoạn chờ ghi: giữ nguyên bảng đang sửa, chỉ nhận phần thông tin đã lưu.
        danhDauXem();
        setD((cu) => (nhapCd && cu ? { ...r, cong_doans: cu.cong_doans } : r));
        setN(nhapTuLenh(r));
      }
      if (nhapCd) {
        nhan(await api.lsx.saveRouting(token, d.id, nhapCd.body, nhapCd.lyDo));
        api.lsx.phuThuocOptions(token, d.id).then(setPhuThuocRefs).catch(() => {});
      }
      setActs(null);
      daLam();
    } catch (e: unknown) {
      if (daGhi) {
        setActs(null);
        daLam();
        setLoi(`Đã lưu thông tin lệnh. Chưa lưu được công đoạn: ${cau(e)}`);
      } else {
        setLoi(cau(e));
      }
    } finally {
      setDangLuu(false);
    }
  }

  function hoanTac() {
    if (!d) return;
    setN(nhapTuLenh(d));
    setNhapCd(null);
    setLanVe((v) => v + 1);
    setLoi(null);
  }

  async function doiTrangThai(tt: "nhap" | "san_sang") {
    if (!token || !d || dangDoi) return;
    setDangDoi(true);
    setLoi(null);
    try {
      nhanGiuSua(await api.lsx.setTrangThai(token, d.id, tt));
      setActs(null);
      daLam();
    } catch (e: unknown) {
      setLoi(cau(e));
    } finally {
      setDangDoi(false);
    }
  }

  async function xoa() {
    if (!token || !d) return;
    try {
      await api.lsx.remove(token, d.id);
      daLam();
      onBack();
    } catch (e: unknown) {
      setLoi(cau(e));
      setAskDelete(false);
    }
  }

  if (loading) {
    return (
      <div className="khsx-detail" role="status" aria-live="polite">
        <span className="sr-only">Đang tải lệnh sản xuất…</span>
        <header className="khsx-detail__head">
          <span className="khsx-skel__bar khsx-skel__bar--title" />
          <span className="khsx-skel__bar khsx-skel__bar--sub" />
        </header>
        <span className="khsx-skel__bar khsx-skel__bar--card" />
      </div>
    );
  }
  if (!d || !n) {
    return (
      <div className="khsx-detail__gone">
        <BangLoi text={loi ?? "Lệnh không còn tồn tại (có thể đã bị xoá)."} />
        <Button variant="secondary" onClick={onBack}>‹ Về danh sách lệnh</Button>
      </div>
    );
  }

  // Đơn đã hủy → không vẽ công đoạn và vật liệu đầu vào (server cũng chặn ghi), còn lại chỉ xem.
  const donHuy = d.order_status === "cancelled";
  const canSua = canUpdate && !donHuy && !dangLuu;
  const sanSang = d.trang_thai === "san_sang";
  const daQuaKeHoach = d.trang_thai === "da_lap_ke_hoach" || d.trang_thai === "da_phat_hanh" || d.trang_thai === "da_dong";
  const giuCho = !!d.giu_cho_bat;
  // Danh mục đã đổi sau lúc lệnh chụp ảnh. `null` = còn khớp hết ⇒ không băng.
  const dmDoi = d.danh_muc_doi ?? null;
  const tcDoi = boKcs ? null : d.tieu_chi_kcs_doi ?? null;

  const qc = (d.quy_cach_json ?? {}) as Record<string, unknown>;
  const so = (k: string) => Number(qc[k]) || 0;
  const dv = donViChuoi(d, d.don_vi_tinh);
  const ke = bangKeVatTu({ congDoans: d.cong_doans });
  const vatTus = (Array.isArray(qc.vat_tus) ? qc.vat_tus : []) as { ten?: string; so_luong?: number }[];
  const { giays, songs, vatTuKhac } = giayVaVatTuQuyCach(ke, qc.giay_ten as string | null, vatTus);
  const theoPhieu = vatTuKhac.filter((v) => !ke.tong.some((m) => m.ten === v.ten));

  // Sách gấp tay / tờ rời nhiều trang: giấy không tính theo số con, nói ra để khỏi đọc nhầm.
  const trangMoiTay = Math.max(so("trang_moi_tay") || 1, 1);
  const soTay = trangMoiTay > 1 ? Math.max(Math.ceil(Math.max(so("so_trang"), 1) / trangMoiTay), 1) : 1;
  const soToMoiSp = Math.max(so("so_to_per_sp") || 1, 1);
  const sp = d.don_vi_tinh || "sản phẩm";
  const giaiThich = trangMoiTay > 1
    ? `Sách gấp tay: giấy tính theo ${num(soTay)} ${dv.to} cho 1 ${d.don_vi_tinh || "cuốn"}, số ${chuCon()} chỉ để kiểm khổ.`
    : soToMoiSp > 1
      ? `Tờ rời nhiều trang: 1 ${sp} gồm ${num(soToMoiSp)} ${dv.to}.`
      : undefined;

  const soIn = soToIn(d, tronGoi);
  const coToIn = coCotToIn(soIn);
  const xemSoDo = soDo && !donHuy;
  // Đèn "vướng gì": mỗi đèn đứng ở đầu thẻ của việc đó, chữ thường. Đèn giữ hàng luôn nói (đã giữ
  // hay chưa); các đèn khác chỉ nói khi vướng.
  const denChu = (k: keyof LsxDen) => {
    const x = den?.den?.[k];
    if (!x?.chu || (k !== "vat_tu" && x.muc === "ok")) return null;
    const nhay = x.nhay;
    return (
      <span className={`lenh-den lenh-den--${x.muc}`}>
        {nhay && navigate
          ? <button type="button" className="bi-link" onClick={() => roi(() => navigate(nhay.man, { focusLsxMa: d.ma }))}>{x.chu}</button>
          : x.chu}
      </span>
    );
  };

  // Mục thiếu cấp bước đếm theo từng bước; mục còn lại là một ô.
  const hoiThieu = !donHuy && !sanSang && !daQuaKeHoach;
  const thuTuBuoc = (id: number) => d.cong_doans.findIndex((c) => c.id === id);
  const muc = hoiThieu ? d.thieu.flatMap((code) => {
    const ids = (d.thieu_buoc?.[code] ?? []).filter((id) => thuTuBuoc(id) >= 0);
    return ids.length ? ids.map((id) => ({ code, id: id as number | null })) : [{ code, id: null as number | null }];
  }) : [];
  const cauThieu = muc.filter((m) => m.id == null);

  function moBuocSo(id: number) {
    setTab("lenh");
    setMoBuocReq({ id, lan: Date.now() });
  }
  function toiThieu() {
    const buoc = muc.filter((m): m is { code: string; id: number } => m.id != null)
      .sort((a, b) => thuTuBuoc(a.id) - thuTuBuoc(b.id))[0];
    if (buoc) return moBuocSo(buoc.id);
    setTab("lenh");
    setSoDo(false);
    setTieuDiem({ id: muc.some((m) => m.code === "thieu_routing") ? "lenh-cong-doan" : "lenh-quy-cach" });
  }

  const moBai = d.bai_ghep && onMoBai ? () => roi(() => onMoBai(d.bai_ghep!.id)) : null;
  const moDon = can("don_hang_ban", "read") && navigate
    ? () => roi(() => navigate("don-hang-ban", { openOrderId: d.order_id })) : null;

  const them: MucThem[] = [];
  if (coTgc && canUpdate && !donHuy && ["nhap", "cho_bo_sung", "san_sang", "da_lap_ke_hoach"].includes(d.trang_thai)) {
    them.push({
      chu: "Thuê gia công trọn gói",
      icon: "truck",
      lyDo: d.tron_goi_chan ?? undefined,
      loiRa: d.tron_goi_chan && d.bai_ghep && moBai ? { chu: `Mở bài ghép ${d.bai_ghep.ma}`, lam: moBai } : undefined,
      lam: () => roi(() => setMoTronGoi(true)),
    });
  }
  if (canDelete) {
    them.push({
      chu: "Xoá lệnh",
      icon: "trash",
      danger: true,
      lyDo: d.bai_ghep ? `Lệnh đang nằm trong bài ghép ${d.bai_ghep.ma}, rút khỏi bài rồi mới xoá được.`
        : sanSang ? "Mở lại để sửa rồi mới xoá được."
          : daQuaKeHoach ? "Lệnh đã lập kế hoạch hoặc đã phát hành, không xoá được."
            : giuCho ? "Đang giữ hàng, chưa xoá được. Mở Kế hoạch vật tư, xem theo Lệnh, bấm Nhả hàng ở dòng lệnh này."
              : undefined,
      lam: () => setAskDelete(true),
    });
  }

  const doiSang = canUpdate && !donHuy && !d.bai_ghep && !daQuaKeHoach;

  return (
    <div className="khsx-detail bi lenh">
      <DauLenhSx
        ma={d.ma}
        trangThai={d.trang_thai}
        gap={n.is_rush}
        coMoi={coMoi}
        onQuayLai={() => roi(onBack)}
        onLamMoi={() => roi(lamMoi)}
        them={them}
        con={!hoiThieu || (muc.length === 0 && d.bai_ghep) ? null : muc.length}
        onToiThieu={toiThieu}
        dangLuu={dangLuu}
        dangDoi={dangDoi}
        coDoi={canUpdate && coDoi}
        chanLuu={!!nhapCd?.chan}
        onHoanTac={hoanTac}
        onLuu={() => void luu()}
        nutBai={d.bai_ghep && moBai ? { ma: d.bai_ghep.ma, mo: moBai } : null}
        sanSang={doiSang && !sanSang ? { tat: d.thieu.length > 0 } : null}
        onSanSang={() => void doiTrangThai("san_sang")}
        onMoLai={doiSang && sanSang ? () => void doiTrangThai("nhap") : null}
        tab={tab}
        onTab={setTab}
        chuaLuu={coDoi}
        soTep={tepDk?.length ?? 0}
      />

      {donHuy && (
        <div className="khsx-ghep-bang khsx-ghep-bang--khoa" role="status">
          <Icon name="lock" size={14} />
          <span>Đơn hàng đã hủy, lệnh chỉ còn để xem.</span>
        </div>
      )}
      {cauThieu.length > 0 && (
        <ul className="bi-thieu-cau">
          {cauThieu.map((m) => <li key={m.code}>{nhanMa(LSX_THIEU_LABELS, m.code, dv)}</li>)}
        </ul>
      )}
      {nhapCd?.chan && <p className="bi-loi" role="alert">{nhapCd.chan}</p>}
      {loi && <BangLoi text={loi} onRetry={() => roi(load)} />}

      {/* Danh mục đã đổi: các con số sắp đọc ở dưới là số CŨ. */}
      {dmDoi && (
        <div className="khsx-luuy khsx-dmdoi" role="status">
          <p className="khsx-luuy__title">
            <Icon name="refresh" size={15} />
            Danh mục đã đổi sau lần lệnh này lấy số, {dmDoi.so_buoc} công đoạn đang giữ số cũ
            <span className="khsx-dmdoi__nut">
              {dmDoi.co_the_cap_nhat && canUpdate && !donHuy ? (
                <button type="button" className="khsx-dmdoi__btn" onClick={() => setXemDmDoi(true)}>
                  Cập nhật theo danh mục
                </button>
              ) : (
                <span className="khsx-dmdoi__khoa">
                  <Icon name="lock" size={12} />{" "}
                  {!canUpdate ? "Bạn không có quyền sửa lệnh" : donHuy ? "Đơn đã hủy" : dmDoi.ly_do_khoa || "Chưa cập nhật được"}
                </span>
              )}
            </span>
          </p>
          <ul className="khsx-luuy__list">
            {dmDoi.buocs.map((b) => (
              <li key={b.buoc_id}>
                <span>Bước {b.thu_tu} {b.ten}</span>
                {tomTatBuoc(b).map((y) => <span key={y} className="khsx-tcdoi__the">{y}</span>)}
              </li>
            ))}
          </ul>
          <p className="khsx-luuy__foot">
            Giữ số cũ không chặn gì, lệnh vẫn xếp lịch và chạy được. Chỉ là định mức đang tính theo bản
            danh mục lúc bung lệnh.
          </p>
        </div>
      )}

      {tcDoi && (
        <div className="khsx-luuy khsx-dmdoi khsx-tcdoi" role="status">
          <p className="khsx-luuy__title">
            <Icon name="listChecks" size={15} />
            Tiêu chí KCS đã đổi sau lúc phát hành, {tcDoi.so_cong_doan} công đoạn đang giữ bộ cũ
            {canUpdate && !donHuy && (
              <span className="khsx-dmdoi__nut">
                <button type="button" className="khsx-dmdoi__btn" onClick={() => { setCapNhatTcErr(null); setXemTcDoi(true); }}>
                  Cập nhật tiêu chí
                </button>
              </span>
            )}
          </p>
          <ul className="khsx-luuy__list">
            {tcDoi.cong_doans.map((c) => (
              <li key={c.cong_viec_id}>
                <span className="khsx-tcdoi__ten">{c.ten}</span>
                {c.them.map((x) => <span key={`t${x}`} className="khsx-tcdoi__the">Thêm: {x}</span>)}
                {c.bo.map((x) => <span key={`b${x}`} className="khsx-tcdoi__the khsx-tcdoi__the--bo">Bỏ: {x}</span>)}
                {c.doi_thu_tu && <span className="khsx-tcdoi__the">Đổi thứ tự</span>}
              </li>
            ))}
          </ul>
          <p className="khsx-luuy__foot">
            Giữ bộ cũ không chặn gì, chỉ là bước KCS cuối sẽ xét theo bộ tiêu chí lúc phát hành.
          </p>
        </div>
      )}

      {/* Khối Thuê gia công chỉ đọc — không có việc nào thì không vẽ gì. */}
      <KhoiThueGiaCong
        ds={tgcDs}
        canHuyTronGoi={canUpdate}
        onMoViec={navigate && can("thue_gia_cong", "read")
          ? (id) => roi(() => navigate("thue-gia-cong", { openTgcViecId: id })) : undefined}
        onChanged={() => { load(); daLam(); }}
      />

      {/* Luôn dựng sẵn, chỉ ẩn: đổi tab không làm mất bước đang sửa dở. */}
      <div className="bi-trang" role="tabpanel" id="khsx-panel-lenh" aria-labelledby="khsx-tab-lenh" hidden={tab !== "lenh"}>
        {d.luu_y_gui_xuong && (
          <div className="khsx-spec__note">
            <Icon name="bell" size={16} />
            <div>
              <span className="khsx-spec__note-title">Lưu ý sản xuất</span>
              <span className="khsx-spec__note-content">{d.luu_y_gui_xuong}</span>
            </div>
          </div>
        )}

        <div className="bi-the" id="lenh-quy-cach">
          <div className="bi-tieu"><h2>Quy cách</h2></div>
          <QuyCachLenh
            d={d}
            soLuong={n.so_luong_dat}
            giays={giays}
            songs={songs}
            giaiThich={giaiThich}
            onMoDon={moDon}
          />
        </div>

        {!donHuy && !!qc.giay_id && (
          <div className={`bi-the lenh-vl${d.bai_ghep ? " is-trong-bai" : ""}`}>
            <KhoiVatLieu
              lsxId={d.id}
              token={token}
              phienBan={d.cong_doans.map((c) => `${c.id}:${c.so_luong_vao}`).join(",")}
              khoaNgoai={!canUpdate ? "Bạn không có quyền sửa lệnh"
                : nhapCd ? "Đang sửa công đoạn chưa lưu: lưu xong mới đổi vật liệu đầu vào được"
                  : null}
              onDoi={doiVatLieu}
            />
          </div>
        )}

        {(!donHuy || coToIn) && (
          <div className={`bi-doi lenh-doi${xemSoDo ? " is-so-do" : ""}${donHuy || !coToIn ? " is-mot-cot" : ""}`}>
            {!donHuy && (
              <div className="bi-the bi-cot" id="lenh-cong-doan">
                <div className="bi-tieu">
                  <h2>Công đoạn</h2>
                  {denChu("may_gio")}
                  {denChu("nguoi")}
                  {!dmDoi && denChu("danh_muc")}
                  <span className="bi-dau__cach" />
                  <div className="dag-view-switch">
                    {([[false, "table", "Bảng"], [true, "workflow", "Sơ đồ"]] as const).map(([v, icon, chu]) => (
                      <button
                        key={chu}
                        type="button"
                        aria-pressed={soDo === v}
                        className={`dag-view-switch__btn ${soDo === v ? "dag-view-switch__btn--active" : ""}`}
                        onClick={() => setSoDo(v)}
                      >
                        <Icon name={icon} size={14} /> {chu}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="lenh-buoc">
                  <LsxRoutingTable
                    key={lanVe}
                    soDo={xemSoDo}
                    onNhap={setNhapCd}
                    trangThaiNgoai={trangThaiNgoai}
                    giayId={so("giay_id") || null}
                    songId={so("song_id") || null}
                    congDoans={d.cong_doans}
                    soLuongDat={n.so_luong_dat}
                    soKemLenh={so("so_kem")}
                    leadTime={d.lead_time}
                    baiGhep={d.bai_ghep}
                    onMoBaiGhep={moBai ?? undefined}
                    congDoanRefs={congDoanRefs}
                    toRefs={toRefs}
                    mayRefs={mayRefs}
                    khuonRefs={khuonRefs}
                    tenSanPham={d.ten}
                    tenKhach={d.customer_name ?? ""}
                    onTaoKhuon={taoKhuon}
                    vatTuRefs={vatTuRefs}
                    giayRefs={giayRefs}
                    phuThuocRefs={phuThuocRefs}
                    canUpdate={canUpdate}
                    giuCho={giuCho}
                    khoa={
                      // Cùng ba cửa `replace_routing` chặn ở server, cùng câu chữ.
                      d.trang_thai === "da_lap_ke_hoach" ? "Lệnh đã lập kế hoạch — gỡ kế hoạch trước khi sửa công đoạn."
                        : d.trang_thai === "da_phat_hanh"
                          ? (tronGoi ? "Lệnh thuê gia công trọn gói — huỷ trọn gói trước khi sửa công đoạn."
                            : "Lệnh đã phát hành — thu hồi ở màn Xếp lịch trước khi sửa công đoạn.")
                          : d.trang_thai === "da_dong" ? "Lệnh đã đóng — không sửa công đoạn được nữa."
                            : null
                    }
                    onPatchLsx={(p) => p.so_luong_dat != null && setN((cu) => cu && { ...cu, so_luong_dat: p.so_luong_dat! })}
                    onMacDinhBuoc={macDinhBuoc}
                    napGoiY={napGoiY}
                    onXemTruocBuoc={xemTruocBuoc}
                    onXemTruocRouting={xemTruocRouting}
                    onDirtyChange={khongLam}
                    dvChuoi={dv}
                    yeuCauMo={moBuocReq}
                    onDaMo={() => setMoBuocReq(null)}
                  />
                </div>
              </div>
            )}
            {coToIn && <ToInLenh d={d} so={soIn} dv={dv} giaiThich={giaiThich} tronGoi={!!tronGoi} />}
          </div>
        )}

        <CuoiLenh
          d={d}
          n={n}
          canSua={canSua}
          onSua={(p) => setN((cu) => cu && { ...cu, ...p })}
          onMoDon={moDon}
          onMoPtg={() => roi(() => navigate?.("tinh-gia", { focusPhieuId: d.ptg_id }))}
        />
      </div>

      {tab === "vattu" && (
        <div role="tabpanel" id="khsx-panel-vattu" aria-labelledby="khsx-tab-vattu">
          <VatTuLenh trangThai={denChu("vat_tu")}
            ke={bangKeVatTu({ congDoans: buocRiengCuaLenh(d.cong_doans, d.bai_ghep?.buoc_bi_de) })}
            theoPhieu={theoPhieu}
            chuaLuu={coDoi}
            onMoBuoc={donHuy ? null : moBuocSo}
            onMoKeHoach={navigate && !["nhap", "cho_bo_sung"].includes(d.trang_thai) && can("ke_hoach_vat_tu", "read")
              ? () => roi(() => navigate("ke-hoach-vat-tu", { focusLsxMa: d.ma })) : null}
          />
        </div>
      )}

      {/* Luôn MOUNT, chỉ ẩn: đổi tab giữa lúc đang tải tệp thì hàng chờ vẫn chạy tiếp. */}
      <div role="tabpanel" id="khsx-panel-dinhkem" aria-labelledby="khsx-tab-dinhkem" hidden={tab !== "dinhkem"}>
        <div className="bi-the bi-duoi">
          <DinhKemTep
            items={tepDk}
            loiNap={loiTepDk}
            onNapLai={napTepDk}
            canEdit={canUpdate && !donHuy}
            lyDoKhoa={donHuy ? "Đơn đã hủy — chỉ xem và tải về, không thêm hay xoá tệp được." : null}
            maxBytes={DINH_KEM_MAX_BYTES}
            taiLen={taiDinhKem}
            xoa={xoaDinhKem}
          />
        </div>
      </div>

      {tab === "nhatky" && (
        <div role="tabpanel" id="khsx-panel-nhatky" aria-labelledby="khsx-tab-nhatky">
          <div className="bi-the bi-duoi">
            {acts === null ? (
              <EmptyState trangThai="dang-tai" inline nhanTai="Đang tải nhật ký…" />
            ) : (
              <Timeline
                emptyText="Chưa có hoạt động."
                items={acts.map((a) => ({
                  title: a.tieu_de,
                  tags: a.buoc ? [a.buoc, ...a.the] : a.the,
                  meta: [a.actor_name, a.at && `lúc ${ngayGio(a.at)}`].filter(Boolean).join(" "),
                  tone: a.tone ?? undefined,
                }))}
              />
            )}
          </div>
        </div>
      )}

      <ConfirmDialog
        open={!!hoi}
        title="Bỏ các thay đổi chưa lưu?"
        message={`${d.ma} có chỗ đã sửa mà chưa lưu.`}
        confirmLabel="Bỏ thay đổi"
        cancelLabel="Ở lại"
        onConfirm={() => {
          const lam = hoi?.lam;
          setHoi(null);
          hoanTac();
          lam?.();
        }}
        onCancel={() => setHoi(null)}
      />

      <ConfirmDialog
        open={askDelete}
        title={`Xoá lệnh ${d.ma}?`}
        message="Lệnh chưa phát hành nên xoá được. Dòng đơn sẽ quay lại hàng chờ để lên lệnh lại."
        confirmLabel="Xoá lệnh"
        danger
        onConfirm={xoa}
        onCancel={() => setAskDelete(false)}
      />

      {moTronGoi && (
        <TronGoiDialog
          lsx={d}
          open={moTronGoi}
          onClose={() => setMoTronGoi(false)}
          onDone={() => { setMoTronGoi(false); load(); daLam(); }}
        />
      )}

      <ConfirmDialog
        open={xemTcDoi && !!tcDoi}
        wide
        title={`Lấy tiêu chí KCS mới cho ${d.ma}?`}
        confirmLabel="Đồng ý cập nhật"
        cancelLabel="Để nguyên bộ cũ"
        busy={capNhatTc}
        error={capNhatTcErr}
        onConfirm={() => void capNhatTieuChi()}
        onCancel={() => { setXemTcDoi(false); setCapNhatTcErr(null); }}
      >
        <div className="khsx-dmdoi__bang">
          {(tcDoi?.cong_doans ?? []).map((c) => {
            const dong = [...c.moi, ...c.bo];
            return (
              <section key={c.cong_viec_id} className="khsx-dmdoi__buoc">
                <h4>
                  {c.ten}
                  {c.da_bat_dau && <span className="khsx-tcdoi__the khsx-tcdoi__the--chay">Đang làm</span>}
                </h4>
                <table className="khsx-dmdoi__tbl khsx-tcdoi__tbl">
                  <thead>
                    <tr><th>Tiêu chí</th><th>Đang giữ</th><th>Danh mục nay</th></tr>
                  </thead>
                  <tbody>
                    {dong.map((x, i) => {
                      const cu = c.cu.indexOf(x);
                      const moi = c.moi.indexOf(x);
                      return (
                        <tr key={`${i}${x}`}>
                          <td>{x}</td>
                          <td className={cu >= 0 ? undefined : "khsx-tcdoi__trong"}>{cu >= 0 ? `Số ${cu + 1}` : "chưa có"}</td>
                          <td className={moi >= 0 ? undefined : "khsx-tcdoi__trong"}>{moi >= 0 ? `Số ${moi + 1}` : "bỏ"}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </section>
            );
          })}
          <p className="khsx-dmdoi__foot">
            Chỉ đổi bộ tiêu chí bước KCS cuối xét. Không đổi lịch, không huỷ phân công, tổ không phải
            xác nhận lại. Công đoạn mà tiêu chí đã có kết quả kiểm thì giữ bộ cũ và không nằm trong bảng này.
          </p>
        </div>
      </ConfirmDialog>

      {/* Bảng CŨ → MỚI: nhìn thấy định mức đổi từ đâu sang đâu rồi mới đồng ý. */}
      <ConfirmDialog
        open={xemDmDoi && !!dmDoi}
        wide
        title={`Lấy số mới của danh mục cho ${d.ma}?`}
        confirmLabel="Đồng ý cập nhật"
        cancelLabel="Để nguyên số cũ"
        busy={dongBo}
        error={dongBoErr}
        onConfirm={() => void capNhatTheoDanhMuc()}
        onCancel={() => { setXemDmDoi(false); setDongBoErr(null); }}
      >
        <div className="khsx-dmdoi__bang">
          {(dmDoi?.buocs ?? []).map((b) => (
            <section key={b.buoc_id} className="khsx-dmdoi__buoc">
              <h4>Bước {b.thu_tu} {b.ten}</h4>
              {b.may_canh_bao && <p className="khsx-dmdoi__note">{b.may_canh_bao}</p>}
              {(b.vat_tu_them.length > 0 || b.vat_tu_lech.length > 0) && (
                <table className="khsx-dmdoi__tbl">
                  <thead>
                    <tr><th>Ô</th><th>Đang giữ</th><th>Danh mục nay</th></tr>
                  </thead>
                  <tbody>
                    {b.vat_tu_them.map((v) => (
                      <tr key={`t${v.vat_tu_id}`}>
                        <td>{tenVatTu(v)}</td>
                        <td className="khsx-dmdoi__cu">chưa có</td>
                        <td className="khsx-dmdoi__moi">{num(v.so_luong_moi ?? 0)} {v.don_vi ?? ""}</td>
                      </tr>
                    ))}
                    {b.vat_tu_lech.map((v) => (
                      <tr key={`l${v.vat_tu_id}`}>
                        <td>{tenVatTu(v)}</td>
                        <td className="khsx-dmdoi__cu">{num(v.so_luong_cu ?? 0)} {v.don_vi ?? ""}</td>
                        <td className="khsx-dmdoi__moi">{num(v.so_luong_moi ?? 0)} {v.don_vi ?? ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {b.vat_tu_bo.length > 0 && (
                <div className="khsx-dmdoi__note">
                  <p>
                    Giữ nguyên, không xoá các món dưới đây. Danh mục nay không bung ra nữa (thường vì ô
                    “Công thức định mức” bị bỏ trống). Muốn bỏ thì xoá tay ở bảng Công đoạn.
                  </p>
                  {b.vat_tu_bo.map((v) => <p key={v.vat_tu_id}>{tenVatTu(v)}</p>)}
                </div>
              )}
            </section>
          ))}
          <p className="khsx-dmdoi__foot">
            Cập nhật không đụng số nhân công đã sắp cho từng bước và không xoá dòng vật tư nào.
          </p>
        </div>
      </ConfirmDialog>
    </div>
  );
}

const khongLam = () => {};

/** Nhãn một món vật tư trên bảng cũ → mới: mã đứng trước, người xưởng đọc mã nhanh hơn đọc tên. */
function tenVatTu(v: DanhMucDoiVatTu) {
  return <>{v.ma && <span className="khsx-muted">{v.ma} </span>}{v.ten ?? (v.ma ? "" : `#${v.vat_tu_id}`)}</>;
}
