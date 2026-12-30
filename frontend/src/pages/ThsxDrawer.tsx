// NGĂN một công việc của màn Việc của tổ (`/work-items/{id}`), bố cục một màn (28/12/2026, mẫu
// `docs/mockups/viec-cua-to-mot-man.html`): đầu ngăn gọn kèm nút chạy máy; tab Làm việc, Vật tư, KCS,
// Lịch sử. Tab Làm việc: việc phải làm trước khi bắt đầu, khối Nhận từ | Tổ mình | Giao sang, khối Sản
// lượng, cột phải Dặn dò, Người và máy, Quy cách, Tệp. Điện thoại xếp một cột, nút chạy máy ở đáy.
//
// Component KHÔNG tự gọi API ghi: phát ý định qua callback; controller lo dialog lý do + version lạc quan.
// Mọi mặt GHI của pha sau (sản lượng · bàn giao · vật tư) đi qua `exec.*`.
// Màn Kế hoạch của bộ phận (`boPhan`) giữ ngăn cũ ở `thsx/ThsxDrawerBoPhan`.
import { useEffect, useRef, useState, type ReactNode } from "react";
import type {
  SxLichSuViec, SxNhanVienChon, SxTepLenhNhom, SxWorkItemChiTiet, SxHoTroUngVien,
} from "../api/client";
import type { MayChon } from "../api/kyThuatMay";
import { useTat } from "../auth/permissions";
import { Button } from "../components/Button";
import { ChipLoaiBuoc } from "../components/ChipBuoc";
import { EmptyState } from "../components/EmptyState";
import { Icon } from "../components/Icons";
import { ChipTT } from "../components/LuoiDs";
import { gioNgan, num } from "./keHoachSxShared";
import { nhanChangLenh } from "./lsxBuoc";
import { MAU_TT, NHAN_TT } from "./ThsxDanhSach";
import { ThsxDoiMay } from "./ThsxDoiMay";
import { BatchForm, choBenNhan, GHI_DUOC, ThsxExecPanels, type ThsxExec } from "./ThsxExecPanels";
import type { SxChoCuaViec } from "./thsxChoXacNhan";
import { ThsxKetQuaKcs } from "./ThsxKetQuaKcs";
import { khuonCuaViec, NganCotViec, tachKhach } from "./thsx/NganCotViec";
import { NganDongChay } from "./thsx/NganDongChay";
import { ThanhKeoNgan, useCuaSoHep, useDoRongNganChung, useNganHep } from "./thsx/nganKhung";
import { NganSanLuong } from "./thsx/NganSanLuong";
import { ThsxDrawerBoPhan } from "./thsx/ThsxDrawerBoPhan";
import { ThsxTabLichSu } from "./thsx/ThsxTabLichSu";
import "./thsx/thsx-hop.css";
import "./thsx/ngan-viec.css";

export interface Props {
  chiTiet: SxWorkItemChiTiet | null;
  /** Đang nạp — ngăn không cần đọc nữa: chưa có chi tiết mà chưa có lỗi thì luôn là đang tải. */
  loading: boolean;
  /** Lượt nạp chi tiết HỎNG thật (L-SX-09). Chỉ cờ này mới hiện "Không tải được…" — chưa có dữ
   *  liệu mà cờ tải chưa kịp bật (khung hình đầu sau khi mở việc) là đang tải, không phải lỗi. */
  loi?: boolean;
  /** Người chọn được cho ô "Giao người" (endpoint riêng của module, gác `san_xuat:read`). */
  candidates: SxNhanVienChon[];
  /** Ứng viên HỖ TRỢ CHÉO (§9) — thợ tổ SX khác đang làm (endpoint riêng module). */
  hoTroUngVien: SxHoTroUngVien[];
  /** Ngày XƯỞNG máy chủ trả kèm hai danh sách trên — ô chọn so đơn nghỉ phép với ngày này. */
  ungVienHomNay?: string | null;
  /** Mở ô chọn người (Giao người / Đề xuất hỗ trợ) — trang nạp lại tình trạng cho tươi. */
  onMoChonNguoi?: () => void;
  /** Danh mục máy (`may-chon` — không đòi quyền `dm_thiet_bi`), chỉ để dựng nhãn máy hiện tại cho
   *  ô "Đổi máy" — danh sách máy đổi được thì `ThsxDoiMay` tự nạp theo công đoạn + tình trạng. */
  mayOptions: MayChon[];
  /** Hợp đồng các mặt GHI của Giai đoạn 3+4+5. */
  exec: ThsxExec;
  /** Có một lệnh ghi đang bay (khoá nút để tránh double-submit). */
  busy: boolean;
  onGiao: (employeeId: number) => void;
  onRut: (phanCongId: number) => void;
  onBatDau: () => void;
  /** Tổ tích "đã nhận khuôn/khung" — cổng DUY NHẤT mở nút Bắt đầu cho bước cần dụng cụ. */
  onNhanKhuon: () => void;
  onYeuCauXuatKhuon?: () => void;
  /** Tích trả khuôn sau khi làm xong (không bắt buộc, chỉ để biết tổ còn giữ dao hay không). */
  onTraKhuon: () => void;
  onTamDung: () => void;
  onKetThuc: () => void;
  onClose: () => void;
  /** Tab mở sẵn — công đoạn đang có việc chờ tổ bấm thì mở thẳng chỗ bấm (bảng lần nhận / KCS).
   *  Chỉ đọc lúc mount. Không truyền ⇒ tab Làm việc. */
  tabDau?: ThsxDrawerTab;
  /** Bộ đếm SSE tệp đính kèm theo lệnh (AppShell) — thẻ "Tệp của lệnh" tự nạp lại khi lệnh của nó đổi. */
  dinhKemDem?: Record<number, number>;
  /** Nhịp nạp lại mục "Kết quả KCS" (SSE + sau mỗi lần ghi của bàn). */
  kcsTick?: number;
  /** Lỗi KCS người đang mở còn phải xem — mở tab KCS là ghi "tổ đã xem" cho các lỗi này. */
  kcsLoiChoXem?: ReadonlySet<number>;
  /** Việc chờ tổ bấm của CHÍNH công việc đang mở (§11.5) — chấm đỏ trên tab nơi bấm: Làm việc (bàn
   *  giao đến), KCS (lỗi chưa xem). */
  cho?: SxChoCuaViec;
  onXemKcs?: (loiIds: number[]) => void;
  /** Tên tổ của bàn — form Kho mở từ tab Vật tư ghi "Bàn tổ … ›". */
  tenTo?: string;
  /** Mở từ màn Kế hoạch của bộ phận (08/11/2026): ngăn chỉ xem, không có ⋯ Đổi máy và tab KCS;
   *  nút đầu ngăn là Giao / Rút lại của bộ phận (`nutDau`) thay cho nút chạy máy của tổ; tệp và
   *  lịch sử nạp qua đường gác theo bộ phận. */
  boPhan?: {
    nutDau: ReactNode;
    napLichSu: (token: string, congViecId: number) => Promise<SxLichSuViec>;
    napTep: (token: string, congViecId: number) => Promise<SxTepLenhNhom[]>;
  };
}

/** "lv" là tab Làm việc của ngăn một màn; "qc" | "sl" | "gn" là tên tab cũ (ngăn của Kế hoạch bộ phận
 *  còn dùng), ngăn Việc của tổ đưa cả về Làm việc. */
export type ThsxDrawerTab = "lv" | "tq" | "qc" | "sl" | "gn" | "vt" | "kcs" | "ls";

/** Tên tab cũ (trước ngăn B) → tab mới, cho đường dẫn/thông báo còn ghi tên cũ. */
export function tabTuCu(t: string): ThsxDrawerTab {
  if (t === "nhan" || t === "ban_giao") return "gn";
  if (t === "kcs") return "kcs";
  if (["lv", "tq", "qc", "sl", "gn", "vt", "ls"].includes(t)) return t as ThsxDrawerTab;
  return "lv";
}

export function ThsxDrawer(props: Props) {
  return props.boPhan ? <ThsxDrawerBoPhan {...props} boPhan={props.boPhan} /> : <NganViecCuaTo {...props} />;
}

type TabViec = "lv" | "vt" | "kcs" | "ls";
const tabViec = (t: ThsxDrawerTab | undefined): TabViec => (t === "vt" || t === "kcs" || t === "ls" ? t : "lv");

function NganViecCuaTo({
  chiTiet, loi = false, candidates, hoTroUngVien, ungVienHomNay = null, onMoChonNguoi, mayOptions, exec, busy,
  onGiao, onRut, onBatDau, onNhanKhuon, onYeuCauXuatKhuon, onTraKhuon, onTamDung, onKetThuc, onClose, tabDau, dinhKemDem,
  kcsTick, kcsLoiChoXem, cho, onXemKcs, tenTo,
}: Props) {
  const rootRef = useRef<HTMLDivElement>(null);
  useDoRongNganChung();
  const hep = useNganHep(rootRef);
  const cuaSoHep = useCuaSoHep();
  const boKcs = useTat()("kcs");
  const boKhoan = useTat()("khoan");
  const [tabChon, setTab] = useState<TabViec>(() => tabViec(tabDau));
  // Bản cài không dùng KCS: đường dẫn / thông báo cũ còn trỏ tab KCS thì về Làm việc.
  const tab: TabViec = boKcs && tabChon === "kcs" ? "lv" : tabChon;
  const bodyRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (bodyRef.current) bodyRef.current.scrollTop = 0; }, [tab]);

  const [menuOpen, setMenuOpen] = useState(false);
  // Menu ⋯ đang mở thì Esc chỉ đóng menu: bắt ở pha capture, trước trình nghe đóng ngăn của trang.
  useEffect(() => {
    if (!menuOpen) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setMenuOpen(false); } };
    document.addEventListener("keydown", esc, true);
    return () => document.removeEventListener("keydown", esc, true);
  }, [menuOpen]);
  const [doiMayOpen, setDoiMayOpen] = useState(false);
  const [giaoOpen, setGiaoOpen] = useState(false);
  const [ghiOpen, setGhiOpen] = useState(false);
  const [nhacGiao, setNhacGiao] = useState(false);
  const dayRef = useRef<HTMLElement>(null);

  const cv = chiTiet?.cong_viec ?? null;
  useEffect(() => { setNhacGiao(false); setGiaoOpen(false); setGhiOpen(false); }, [cv?.id]);

  // Quyền TRÊN CHÍNH công việc này (máy chủ tính theo dòng quyền của tổ; mức "Của tôi" chỉ bật khi
  // việc đang giao cho mình). Vận hành = Thực hiện lệnh; KCS = KCS; nhập kho = Kho.
  const canAssign = !!chiTiet?.quyen?.run_order;
  // Nút tắt vì hai lý do khác nhau: không được cấp Thực hiện lệnh, hoặc có nhưng mức "Của tôi" mà
  // việc chưa giao cho mình. Câu báo phải nói đúng lý do.
  const chuaGiaoChoToi = !canAssign && chiTiet?.quyen_muc?.run_order === "own";
  const tt = chiTiet?.trang_thai ?? cv?.trang_thai ?? "released";
  const done = tt === "completed";
  const isMay = cv?.loai_buoc === "may" || cv?.loai_buoc === "thue_ngoai";
  const canDoiMay = canAssign && !busy && (tt === "running" || tt === "paused") && isMay;
  const mayHienTai = mayOptions.find((m) => m.id === cv?.may_id);
  const mayNhan = mayHienTai ? `${mayHienTai.ma} ${mayHienTai.ten}` : (cv?.may ?? "—");
  const phuDeViec = cv ? (cv.nguon_ma ? `${cv.ten_cong_doan} của ${cv.nguon_ma}` : cv.ten_cong_doan) : undefined;

  // ≥1 người đang giao — công nhật hay khoán đều được (09/10/2026 gỡ luật "≥1 thợ khoán").
  const coNguoi = (chiTiet?.phan_cong ?? []).some((p) => p.trang_thai === "active");
  const khuonChoNhan = (cv?.khuons?.length ?? 0) > 0 && !cv?.khuon_da_nhan;
  // Cổng routing (`dau_vao.kiem_bat_dau`): công đoạn trước chưa giao sang + mình chưa xác nhận nhận.
  const thieuDauVao = chiTiet?.thieu_dau_vao ?? [];
  // Cổng vật tư (`dau_vao.kiem_bat_dau`): chỉ chặn lần bắt đầu đầu, máy chủ đã tính sẵn câu.
  const vatTu = chiTiet?.vat_tu_chua_san_sang ?? null;
  // Cổng máy dừng (`thuc_thi.bat_dau`, lỗi #27): báo hỏng ghi "máy dừng" chưa sửa xong.
  const mayDung = chiTiet?.bao_hong_may?.find((b) => b.may_dung)?.ma ?? null;
  const choLam = tt === "released" || tt === "paused";
  const canBatDau =
    canAssign && !busy && choLam && coNguoi && !khuonChoNhan && thieuDauVao.length === 0 && !vatTu && !mayDung;
  const canTamDung = canAssign && !busy && tt === "running";
  const canKetThuc = canAssign && !busy && (tt === "running" || tt === "paused");
  // Kết thúc phải giao hết (10/10/2026): còn hàng tốt chưa đề xuất sang chặng sau thì bấm Kết thúc chỉ
  // đưa tới ô Giao sang kèm lời nhắc — máy chủ cũng chặn (`thuc_thi._kiem_giao_het`).
  const changSau = chiTiet?.ban_giao_chang_sau ?? [];
  const slCv = chiTiet?.san_luong;
  const conChuaGiao = changSau.length > 0 && slCv ? Math.max(0, slCv.tong_tot - slCv.da_giao) : 0;
  const bamKetThuc = () => {
    if (conChuaGiao > 0.0005) {
      setTab("lv");
      setNhacGiao(true);
      dayRef.current?.scrollIntoView?.({ block: "nearest" });
      return;
    }
    onKetThuc();
  };

  // Chip trạng thái kèm giờ của phiên cuối: "Đang chạy từ 11:41", "Tạm dừng từ 12:10", "Hoàn thành 12:40".
  const phien = chiTiet?.phien_chay ?? [];
  const phienCuoi = phien.length > 0 ? phien[phien.length - 1] : null;
  const gioChip =
    tt === "running" && phienCuoi ? ` từ ${gioNgan(phienCuoi.bat_dau)}`
      : tt === "paused" && phienCuoi?.ket_thuc ? ` từ ${gioNgan(phienCuoi.ket_thuc)}`
        : done && phienCuoi?.ket_thuc ? ` ${gioNgan(phienCuoi.ket_thuc)}`
          : "";

  const chamLv = !!cho?.nhan;
  const chamKcs = !!cho?.kcs || (kcsLoiChoXem?.size ?? 0) > 0;
  const tabs: { k: TabViec; ten: string; cham?: string | null }[] = [
    { k: "lv", ten: "Làm việc", cham: chamLv ? "Có bàn giao chờ tổ nhận" : null },
    { k: "vt", ten: "Vật tư" },
    ...(boKcs ? [] : [{ k: "kcs" as const, ten: "KCS", cham: chamKcs ? "Có lỗi KCS chờ tổ xem" : null }]),
    { k: "ls", ten: "Lịch sử" },
  ];

  const moGhi = () => { onMoChonNguoi?.(); setGhiOpen(true); };
  const nutGhiDuoc = !!chiTiet?.quyen?.run_order && GHI_DUOC.has(tt);

  const nutChay = cv && !done && (
    tt === "running" ? (
      <>
        <Button variant="secondary" onClick={onTamDung} disabled={!canTamDung}>
          <Icon name="pause" size={14} /> Tạm dừng
        </Button>
        <Button variant="secondary" onClick={bamKetThuc} disabled={!canKetThuc}>
          <Icon name="square" size={13} /> Kết thúc
        </Button>
      </>
    ) : tt === "paused" ? (
      <>
        <Button variant="secondary" onClick={bamKetThuc} disabled={!canKetThuc}>
          <Icon name="square" size={13} /> Kết thúc
        </Button>
        <Button variant="accent" onClick={onBatDau} disabled={!canBatDau}>
          <Icon name="play" size={14} /> Tiếp tục
        </Button>
      </>
    ) : (
      <Button variant="accent" onClick={onBatDau} disabled={!canBatDau}>
        <Icon name="play" size={14} /> Bắt đầu
      </Button>
    )
  );
  // Điện thoại: ghi sản lượng luôn nằm ngay ngón tay.
  const nutChan = done
    ? nutGhiDuoc && <Button variant="secondary" onClick={moGhi} disabled={busy}>Ghi bù sản lượng</Button>
    : tt === "running" && nutGhiDuoc
      ? <>{nutChay}<Button variant="accent" onClick={moGhi} disabled={busy}>Ghi số</Button></>
      : nutChay;

  // Việc phải làm trước khi Bắt đầu / Tiếp tục — mỗi lý do một dòng, xử lý được thì có nút trên dòng.
  const tiep = tt === "paused" ? "Tiếp tục" : "Bắt đầu";
  const khuon = chiTiet ? khuonCuaViec(chiTiet, canAssign, !!onYeuCauXuatKhuon) : null;
  const vuong: { key: string; chu: ReactNode; nut?: ReactNode }[] = [];
  let khuonCoNut = false;
  if (chiTiet && cv && khuon && choLam) {
    if (!canAssign) {
      vuong.push({
        key: "quyen",
        chu: chuaGiaoChoToi
          ? "Việc này chưa giao cho bạn, quyền của bạn ở tổ này chỉ chạy việc của mình."
          : "Bạn chưa có quyền chạy việc của tổ này.",
      });
    }
    if (thieuDauVao.length > 0) {
      const cho_ = (chiTiet.ban_giao_den ?? []).filter(choBenNhan);
      const canXacNhan = !!chiTiet.quyen?.confirm_output;
      thieuDauVao.forEach((ten, i) => {
        const khop = cho_.filter((g) => (g.nguon_cong_doan ?? g.doi_tac_ten) === ten);
        const cua = khop.length > 0 ? khop : thieuDauVao.length === 1 && i === 0 ? cho_ : [];
        vuong.push({
          key: `dauvao-${ten}`,
          chu: (
            <>
              Chưa nhận hàng từ {ten}
              {cua.length === 0 && <small>Tổ trước chưa giao sang</small>}
              {cua.length > 0 && !canXacNhan && <small>Cần quyền Xác nhận sản lượng của tổ mới nhận được</small>}
            </>
          ),
          nut: canXacNhan && cua.map((g) => (
            <Button key={g.id} variant="secondary" disabled={busy}
              onClick={() => void exec.xacNhanBanGiao(g.id, g.version)}>
              Nhận {num(g.so_luong)}{g.don_vi ? ` ${nhanChangLenh(g.don_vi, cv.don_vi_tinh)}` : ""}
            </Button>
          )),
        });
      });
    }
    if (khuonChoNhan) {
      const ma = khuon.ma ? ` ${khuon.ma}` : "";
      if (khuon.choXuat) {
        vuong.push({ key: "khuon", chu: `Đang chờ kho xuất khuôn${ma} theo yêu cầu ${cv.khuon_yeu_cau?.ma}` });
      } else if (khuon.duocXinXuat || khuon.duocNhan) {
        khuonCoNut = true;
        vuong.push({
          key: "khuon",
          chu: khuon.trongKho ? `Khuôn${ma} còn trong kho` : `Chưa nhận khuôn${ma}`,
          nut: (
            <Button variant="secondary" disabled={busy} onClick={khuon.duocXinXuat ? onYeuCauXuatKhuon : onNhanKhuon}>
              {khuon.tenNut}
            </Button>
          ),
        });
      } else {
        vuong.push({
          key: "khuon",
          chu: (
            <>
              {khuon.trongKho ? `Khuôn${ma} còn trong kho` : `Chưa nhận khuôn${ma}`}
              <small>
                {khuon.trongKho
                  ? "Cần quyền Kho ở tổ này mới yêu cầu xuất được"
                  : chuaGiaoChoToi
                    ? "Việc chưa giao cho bạn, quyền của bạn ở tổ này là “Của tôi”"
                    : "Cần quyền Thực hiện lệnh ở tổ này mới xác nhận được"}
              </small>
            </>
          ),
        });
      }
    }
    if (!coNguoi) {
      vuong.push({
        key: "nguoi",
        chu: "Chưa giao cho thợ nào",
        nut: canAssign && (
          <Button variant="secondary" disabled={busy}
            // Ô chọn đóng khi bấm ngoài nó — chặn mousedown để nút này không tự đóng ô vừa mở.
            onMouseDown={(e) => e.stopPropagation()}
            onClick={() => { onMoChonNguoi?.(); setGiaoOpen(true); }}>
            Giao người
          </Button>
        ),
      });
    }
    if (mayDung) vuong.push({ key: "maydung", chu: `Máy đang dừng chờ sửa (${mayDung}), sửa xong hoặc đổi máy rồi mới ${tiep} được` });
    if (vatTu) vuong.push({ key: "vattu", chu: vatTu });
  }

  const bang = tab === "vt" && chiTiet && (
    <ThsxExecPanels phan="vt" chiTiet={chiTiet} busy={busy} hoTroUngVien={hoTroUngVien}
      ungVienHomNay={ungVienHomNay} onMoChonNguoi={onMoChonNguoi} exec={exec} tenTo={tenTo} />
  );

  return (
    <div className={`thsx-panel__inner thsx-b nv${hep ? " is-hep" : ""}`} ref={rootRef}>
      {!cuaSoHep && <ThanhKeoNgan />}

      <header className="thsx-b-hd nv-hd">
        <div className="thsx-b-hd__chu">
          {cv ? (
            <>
              <div className="nv-hd__ma">
                {/* Tên bài ghép đã chứa mã ("Bài ghép GB…") — mã nói một lần. */}
                {!cv.nguon_ten?.includes(cv.nguon_ma) && <span>{cv.nguon_ma}</span>}
                {cv.nguon_ten && <span>{cv.nguon_ten}</span>}
                {!hep && tachKhach(cv.khach_hang).map((k) => <span key={k}>{k}</span>)}
              </div>
              <div className="nv-hd__ten">
                <h2>{cv.ten_cong_doan}</h2>
                {cv.loai_buoc === "thue_ngoai" && <ChipLoaiBuoc loai_buoc={cv.loai_buoc} nha_cung_cap={cv.nha_cung_cap} />}
                <ChipTT mau={MAU_TT[tt] ?? "xanh"}>{(NHAN_TT[tt] ?? NHAN_TT.released) + gioChip}</ChipTT>
              </div>
            </>
          ) : (
            <div className="nv-hd__ten"><h2>Chi tiết công việc</h2></div>
          )}
        </div>
        <div className="thsx-b-hd__acts">
          {!hep && nutChay}
          {cv && isMay && !done && (
            <span className="thsx-b-menu">
              <button type="button" className="thsx-b-ic" aria-label="Thêm thao tác" aria-haspopup="menu"
                aria-expanded={menuOpen} onClick={() => setMenuOpen((o) => !o)}>
                <span aria-hidden="true">⋯</span>
              </button>
              {menuOpen && (
                <span className="thsx-b-menu__pop" role="menu" onMouseLeave={() => setMenuOpen(false)}>
                  <button type="button" role="menuitem" disabled={!canDoiMay}
                    onClick={() => { setMenuOpen(false); setDoiMayOpen(true); }}>Đổi máy</button>
                </span>
              )}
            </span>
          )}
          <button type="button" className="thsx-b-ic" onClick={onClose} aria-label="Đóng">
            <Icon name="x" size={16} />
          </button>
        </div>
      </header>

      {doiMayOpen && cv && (
        <ThsxDoiMay congViecId={cv.id} mayHienTaiId={cv.may_id} mayHienTai={mayNhan}
          tenCongDoan={cv.ten_cong_doan} phuDe={phuDeViec} busy={busy}
          onDoi={exec.doiMay} onClose={() => setDoiMayOpen(false)} />
      )}

      {cv && (
        <div role="tablist" className="nv-tabs">
          {tabs.map((t) => (
            <button key={t.k} type="button" role="tab" aria-selected={tab === t.k}
              className={`nv-tab${tab === t.k ? " is-on" : ""}`} onClick={() => setTab(t.k)}>
              {t.ten}
              {t.cham && <span className="thsx-b-tab__cham" title={t.cham} />}
            </button>
          ))}
        </div>
      )}

      <div className="thsx-panel__body nv-than" ref={bodyRef}>
        {loi && !chiTiet ? (
          <div className="thsx-panel__empty">Không tải được chi tiết công việc.</div>
        ) : !chiTiet ? (
          <EmptyState trangThai="dang-tai" inline />
        ) : !cv ? (
          <div className="thsx-panel__empty">Không tải được chi tiết công việc.</div>
        ) : (
          <>
            {tab === "lv" && (
              <div className="nv-khoi">
                {tt === "paused" && phienCuoi?.ly_do && (
                  <div className="nv-dung"><span>Lý do tạm dừng</span><span>{phienCuoi.ly_do}</span></div>
                )}
                {vuong.length > 0 && (
                  <section className="nv-vuong" aria-label={`Việc cần làm trước khi ${tiep.toLowerCase()}`}>
                    <h3>{tt === "paused" ? "Chưa tiếp tục được" : "Làm các việc này rồi mới bắt đầu được"}</h3>
                    <ul>
                      {vuong.map((v) => (
                        <li key={v.key}>
                          <span>{v.chu}</span>
                          {v.nut && <span className="nv-nut">{v.nut}</span>}
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
                {nhacGiao && conChuaGiao > 0.0005 && (
                  <div className="thsx-bao thsx-bao--vang nv-bao" role="alert">
                    Còn {num(conChuaGiao)} {nhanChangLenh(cv.don_vi_ra || cv.don_vi_vao, cv.don_vi_tinh)} chưa đề xuất giao sang{" "}
                    {[...new Set(changSau.map((c) => c.ten_cong_doan).filter(Boolean))].join(", ") || "công đoạn sau"}.
                    Đề xuất giao hết rồi mới bấm Kết thúc.
                  </div>
                )}
                <div className="nv-luoi">
                  <div className="nv-trai">
                    <NganDongChay key={`day-${cv.id}`} chiTiet={chiTiet} busy={busy} exec={exec} tenTo={tenTo}
                      moSanNhan={tabDau === "gn"} khoiRef={dayRef} />
                    <NganSanLuong key={`sl-${cv.id}`} chiTiet={chiTiet} busy={busy} exec={exec} onGhi={moGhi}
                      toKhac={{ ds: hoTroUngVien, homNay: ungVienHomNay, onMo: onMoChonNguoi }}
                      anNutGhi={hep && (tt === "running" || done)} />
                  </div>
                  <NganCotViec key={`cot-${cv.id}`} chiTiet={chiTiet} candidates={candidates} ungVienHomNay={ungVienHomNay}
                    onMoChonNguoi={onMoChonNguoi} busy={busy} canAssign={canAssign} chuaGiaoChoToi={chuaGiaoChoToi}
                    giaoOpen={giaoOpen} setGiaoOpen={setGiaoOpen} khuonOVuong={khuonCoNut} onGiao={onGiao} onRut={onRut}
                    onNhanKhuon={onNhanKhuon} onTraKhuon={onTraKhuon} onYeuCauXuatKhuon={onYeuCauXuatKhuon}
                    dinhKemDem={dinhKemDem} hep={hep} />
                </div>
              </div>
            )}

            {bang}

            {/* KCS kiểm công đoạn này (theo lệnh, mg 0306): các lần kiểm, lỗi + ảnh. Mở tab là tổ đã xem. */}
            {tab === "kcs" && !boKcs && (
              <ThsxKetQuaKcs congViecId={cv.id} kcsTick={kcsTick} loiChoXem={kcsLoiChoXem} onXem={onXemKcs} donViTinh={cv.don_vi_tinh} />
            )}

            {tab === "ls" && <ThsxTabLichSu congViecId={cv.id} tick={chiTiet} />}
          </>
        )}
      </div>

      {ghiOpen && chiTiet && cv && (
        <BatchForm cv={cv} khoan={boKhoan ? null : chiTiet.khoan ?? null} busy={busy}
          tranGhi={chiTiet.tran_ghi ?? null} nguoiGhi={chiTiet.nguoi_ghi ?? []}
          toKhac={{ ds: hoTroUngVien, homNay: ungVienHomNay, onMo: onMoChonNguoi }}
          giaoSang={chiTiet.ban_giao_chang_sau.length === 1 && cv.nguon_loai !== "bai_ghep" ? chiTiet.ban_giao_chang_sau[0].ten_cong_doan : null}
          onXong={() => setGhiOpen(false)}
          exec={exec} />
      )}

      {hep && nutChan && <div className="thsx-b-chan">{nutChan}</div>}
    </div>
  );
}
