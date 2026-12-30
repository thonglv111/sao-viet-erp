/** Ngăn LẬP phiếu giao hàng (và sửa phiếu Nháp, Bị trả lại): cột trái khách và thông tin giao, cột phải
 *  hàng lấy từ đơn bán. Số tồn, còn phải giao, đơn giá là của máy chủ. */
import { PackagePlus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ChangeEvent, type ReactNode } from "react";

import { ApiError } from "../../../api/client";
import {
  phieuGiaoHangApi, type DonLayDuoc, type HangCuaDon, type KhoXuat, type PhieuGiaoLapIn,
} from "../../../api/phieuGiaoHang";
import { useCan, useTat } from "../../../auth/permissions";
import { useAuth } from "../../../auth/useAuth";
import type { NavigateFn } from "../../../components/AppShell";
import { Button } from "../../../components/Button";
import { ChonNgay } from "../../../components/ChonNgay";
import { ConfirmDialog } from "../../../components/ConfirmDialog";
import { DaiGuiDuyet, useXemTruocCho } from "../../../components/duyet/DaiGuiDuyet";
import { chuNutGui } from "../../../components/duyet/duongDi";
import { soVN } from "../../../components/LuoiDs";
import { OGoDinhDang } from "../../../components/OGoDinhDang";
import { useLaDienThoai } from "../../../utils/dienThoai";
import { homNayVN } from "../../../utils/ky";
import {
  CACH_GIAO_TRONG, cachDeLuu, cachTuDaGhi, ChonCachGiao, loiCachGiao, type CachGiao,
} from "../../giao-hang-hp/ChonCachGiao";
import { NganPhai, useDongNgan } from "../../ke-toan/shared/NganPhai";
import { HopLayDon } from "./HopLayDon";
import {
  cacMonThieu, giaoPhanCo, goSoGiuConTro, soCua, thieuTon, tonSauKhiGiao, vuotConPhaiGiao, type DongLap,
} from "./lapPhieu";
import { useMoDon } from "./moDon";
import "../../ke-toan/ke-toan.css";
import "../../../components/luoi-ds.css";
import "./phieu-giao.css";

interface Khach {
  id: number;
  ten: string | null;
  mst: string | null;
  dia_chi: string | null;
}

interface ThongTin {
  ngay_giao: string;
  kho_id: number | null;
  bien_so_xe: string;
  nguoi_nhan: string;
  sdt_nguoi_nhan: string;
  dia_chi: string;
  ghi_chu: string;
}

const thongTinTrong = (): ThongTin => ({
  ngay_giao: homNayVN(), kho_id: null, bien_so_xe: "", nguoi_nhan: "", sdt_nguoi_nhan: "", dia_chi: "",
  ghi_chu: "",
});

const dongMoi = (h: HangCuaDon, so: number): DongLap => ({ ...h, so: String(so) });

function NutBo() {
  const dong = useDongNgan();
  return (
    <button type="button" className="lds-btn" onClick={dong}>
      Bỏ thay đổi <kbd className="pgh-kbd">Esc</kbd>
    </button>
  );
}

function O({ nhan, batBuoc, children }: { nhan: string; batBuoc?: boolean; children: ReactNode }) {
  return (
    <label className="pgh-nhap">
      <span>{nhan}{batBuoc && <span className="pgh-bat-buoc" aria-hidden="true"> *</span>}</span>
      {children}
    </label>
  );
}

/** CK của dòng đơn: theo % hoặc theo số tiền cho cả dòng. Không CK thì để trống. */
const chuCk = (d: { ck_pct?: number | null; ck_tien?: number | null }) =>
  d.ck_pct != null ? `${String(d.ck_pct).replace(".", ",")}%` : d.ck_tien != null ? `${soVN(d.ck_tien)} đ` : "";

export function NganLapPhieu({ id, donId, navigate, dauViec, traViec, onDong, onXong }: {
  /** null = phiếu mới. */
  id: number | null;
  /** Phiếu mới mở từ ngăn đơn bán: khách và hàng của đơn này có sẵn. */
  donId?: number;
  navigate?: NavigateFn;
  /** Mở từ việc được giao: dải việc ở đầu ngăn, nút Trả lại việc ở chân. */
  dauViec?: ReactNode;
  traViec?: ReactNode;
  onDong: () => void;
  /** Đã lưu hoặc xác nhận xong: trang nạp lại bảng và mở phiếu. */
  onXong: (id: number) => void;
}) {
  const { token } = useAuth();
  const can = useCan();
  const coTien = can("phieu_giao_hang", "view_cost");
  const dienThoai = useLaDienThoai();
  const moDon = useMoDon(navigate);
  // Bản cài Hà Phương: phiếu ghi thêm cách giao và cước.
  const coCachGiao = !useTat()("giao_hang_hp");
  const [cach, setCach] = useState<CachGiao>(CACH_GIAO_TRONG);

  const [tt, setTt] = useState<ThongTin>(thongTinTrong);
  const [khach, setKhach] = useState<Khach | null>(null);
  const [thuongMai, setThuongMai] = useState(false);
  const [dong, setDong] = useState<DongLap[]>([]);
  const [kho, setKho] = useState<KhoXuat | null>(null);
  const [khoLoi, setKhoLoi] = useState(false);
  const [daLuu, setDaLuu] = useState<{ id: number; ban: number; ma: string } | null>(null);
  const [doi, setDoi] = useState(false);
  /** Dòng "Giao phần có" đã bỏ khỏi phiếu, giữ để lấy lại được. */
  const [daBo, setDaBo] = useState<{ khach: Khach | null; ds: { dong: DongLap; viTri: number }[] } | null>(null);
  const [dangTai, setDangTai] = useState(id != null);
  const [loiTai, setLoiTai] = useState<string | null>(null);
  const [loi, setLoi] = useState<{ cau: string; nguoiKhacSua?: boolean } | null>(null);
  const [dangGui, setDangGui] = useState(false);
  const [hopDon, setHopDon] = useState(false);
  const [quet, setQuet] = useState("");
  const [khongThay, setKhongThay] = useState<string | null>(null);
  const [hoiMoDon, setHoiMoDon] = useState<{ id: number; no: string; thuong_mai: boolean } | null>(null);
  const khoaGui = useRef(false);
  /** Nơi giao của mọi đơn đã từng nằm trên phiếu, kể cả đơn đã bỏ ra. */
  const noiDaThay = useRef(new Map<number, string>());
  const bangRef = useRef<HTMLDivElement>(null);
  /* Câu lỗi nằm đầu form, người bấm thường đang cuộn ở dưới: cuộn tới và đặt tiêu điểm vào đó. */
  const loiRef = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (!loi) return;
    loiRef.current?.scrollIntoView?.({ block: "center" });
    loiRef.current?.focus({ preventScroll: true });
  }, [loi]);

  const cauLoi = (e: unknown, macDinh: string) => (e instanceof ApiError ? e.message : macDinh);

  const tai = useCallback(async () => {
    if (!token) return;
    phieuGiaoHangApi.khoXuat(token).then(setKho).catch(() => setKhoLoi(true));
    if (id == null) return;
    setDangTai(true);
    setLoiTai(null);
    setLoi(null);
    setDaBo(null);
    try {
      const p = await phieuGiaoHangApi.chiTiet(token, id);
      const tm = p.orders.some((o) => o.thuong_mai);
      const hang = await phieuGiaoHangApi.hangCuaDon(token, p.orders.map((o) => o.id), tm ? p.kho_id : null);
      setDong(p.dong.map((d) => {
        const h = hang.find((x) => x.order_id === d.order_id && x.order_line_id === d.order_line_id);
        return dongMoi(h ?? {
          order_id: d.order_id, order_no: d.order_no, order_line_id: d.order_line_id, ten: d.ten, ma_hang: null,
          dvt: d.dvt, con_phai_giao: 0, giao_duoc: 0, ton: 0, ton_khoa: null, ton_kha_dung: 0, he_so: 1,
        }, d.so_luong);
      }));
      setKhach(p.customer_id == null ? null
        : { id: p.customer_id, ten: p.khach_ten, mst: p.khach_ma_so_thue, dia_chi: p.khach_dia_chi });
      setThuongMai(tm);
      setTt({
        ngay_giao: p.ngay_giao, kho_id: p.kho_id, bien_so_xe: p.bien_so_xe ?? "", nguoi_nhan: p.nguoi_nhan ?? "",
        sdt_nguoi_nhan: p.sdt_nguoi_nhan ?? "", dia_chi: p.dia_chi ?? "", ghi_chu: p.ghi_chu ?? "",
      });
      setCach(cachTuDaGhi(p.cach_giao));
      setDaLuu({ id: p.id, ban: p.ban_sua, ma: p.ma });
      setDoi(false);
    } catch (e) {
      setLoiTai(cauLoi(e, "Không tải được phiếu."));
    } finally {
      setDangTai(false);
    }
  }, [token, id]);
  useEffect(() => {
    void tai();
  }, [tai]);

  const sua = (moi: Partial<ThongTin>) => {
    setTt((t) => ({ ...t, ...moi }));
    setDoi(true);
  };
  const suaDong = (ds: DongLap[]) => {
    setDong(ds);
    setDoi(true);
    // Bỏ hết hàng thì phiếu chưa thuộc khách nào: lại chọn được khách khác.
    if (!ds.length && !daLuu) setKhach(null);
  };

  const layDon = async (don: DonLayDuoc[]) => {
    setHopDon(false);
    if (!token || !don.length) return;
    setDaBo(null);
    const dau = don[0];
    const khoId = dau.thuong_mai ? tt.kho_id ?? kho?.thuong_mai[0]?.id ?? null : null;
    try {
      const hang = await phieuGiaoHangApi.hangCuaDon(token, don.map((d) => d.order_id), khoId);
      setDong((cu) => {
        const co = new Set(cu.map((d) => `${d.order_id}:${d.order_line_id}`));
        return [...cu, ...hang
          .filter((h) => h.con_phai_giao > 0 && !co.has(`${h.order_id}:${h.order_line_id}`))
          .map((h) => dongMoi(h, h.con_phai_giao))];
      });
      setKhach({ id: dau.khach_id, ten: dau.khach_ten, mst: dau.khach_ma_so_thue, dia_chi: dau.khach_dia_chi });
      setThuongMai(dau.thuong_mai);
      setTt((t) => ({
        ...t, kho_id: khoId,
        dia_chi: t.dia_chi || dau.dia_chi_giao || "",
        nguoi_nhan: t.nguoi_nhan || dau.nguoi_nhan || "",
        sdt_nguoi_nhan: t.sdt_nguoi_nhan || dau.sdt_nguoi_nhan || "",
      }));
      setDoi(true);
      setLoi(null);
    } catch (e) {
      setLoi({ cau: cauLoi(e, "Không lấy được hàng của đơn.") });
    }
  };

  // Đợi danh sách kho: đơn thương mại cần kho mới đọc được tồn. Ref chặn lấy hai lần.
  const daLayDon = useRef(false);
  const layDonRef = useRef(layDon);
  layDonRef.current = layDon;
  useEffect(() => {
    if (!token || id != null || donId == null || !kho || daLayDon.current) return;
    daLayDon.current = true;
    phieuGiaoHangApi.donLayDuoc(token, { order_id: donId })
      .then((r) => {
        if (r.items.length) void layDonRef.current(r.items);
        else setLoi({ cau: "Đơn này không còn hàng để lập phiếu giao." });
      })
      .catch((e) => setLoi({ cau: cauLoi(e, "Không lấy được hàng của đơn.") }));
  }, [token, id, donId, kho]);

  /** Đọc lại tồn và số còn phải giao của các dòng, giữ số người lập đã gõ. */
  const napLaiTon = async (khoId: number | null) => {
    if (!token || !dong.length) return;
    const hang = await phieuGiaoHangApi.hangCuaDon(token, [...new Set(dong.map((d) => d.order_id))], khoId);
    setDong((cu) => cu.map((d) => {
      const h = hang.find((x) => x.order_id === d.order_id && x.order_line_id === d.order_line_id);
      return h ? { ...d, ...h, so: d.so } : d;
    }));
  };
  const doiKho = async (khoId: number) => {
    sua({ kho_id: khoId });
    try {
      await napLaiTon(khoId);
    } catch (e) {
      setLoi({ cau: cauLoi(e, "Không đọc được tồn của kho này.") });
    }
  };

  const giaoPhan = (khoa: string | null) => {
    const moi = giaoPhanCo(dong, khoa);
    const bo = dong.flatMap((d, viTri) =>
      moi.some((x) => x.order_id === d.order_id && x.order_line_id === d.order_line_id) ? [] : [{ dong: d, viTri }]);
    if (bo.length) setDaBo((cu) => ({ khach: cu?.khach ?? khach, ds: [...(cu?.ds ?? []), ...bo] }));
    suaDong(moi);
  };
  const layLai = () => {
    if (!daBo) return;
    const moi = [...dong];
    for (const b of [...daBo.ds].sort((a, z) => a.viTri - z.viTri)) moi.splice(b.viTri, 0, b.dong);
    setKhach((k) => k ?? daBo.khach);
    setDaBo(null);
    suaDong(moi);
  };

  const thieu = cacMonThieu(dong);
  const soDongThieu = dong.filter((d) => thieuTon(dong, d)).length;
  const coDong = !!khach && dong.length > 0 && dong.every((d) => soCua(d) > 0) && (!thuongMai || tt.kho_id != null);
  const thieuCach = coCachGiao ? loiCachGiao(cach) : null;
  // Địa chỉ lấy ở phiếu. Khách tự lấy hàng thì không đòi; bản cài không ghi cách giao thì đơn sản xuất
  // luôn đi giao (máy chủ kiểm lại y hệt).
  const canDiaChi = coCachGiao ? cach.loai !== "" && cach.loai !== "khong_giao" : !thuongMai;
  const thieuDiaChi = canDiaChi && !tt.dia_chi.trim() ? "Gõ địa chỉ giao" : null;
  const thieuGi = thieuCach ?? thieuDiaChi;
  const xacNhanDuoc = coDong && !thieu.length && !dong.some(vuotConPhaiGiao) && !thieuGi;

  const gui = async (xacNhan: boolean) => {
    if (!token || !khach || khoaGui.current || (xacNhan ? !xacNhanDuoc : !coDong)) return;
    khoaGui.current = true;
    setDangGui(true);
    setLoi(null);
    let luu = daLuu;
    try {
      if (!luu || doi) {
        const than: PhieuGiaoLapIn = {
          customer_id: khach.id, ...tt, ...(coCachGiao ? { phuong_thuc: cachDeLuu(cach) } : {}),
          dong: dong.map((d) => ({ order_id: d.order_id, order_line_id: d.order_line_id, so_luong: soCua(d) })),
        };
        const r = luu
          ? await phieuGiaoHangApi.sua(token, luu.id, { ...than, ban: luu.ban })
          : await phieuGiaoHangApi.lap(token, than);
        luu = { id: r.id, ban: r.ban_sua, ma: r.ma };
        setDaLuu(luu);
        setDoi(false);
      }
      if (xacNhan) await phieuGiaoHangApi.xacNhan(token, luu.id, luu.ban);
      onXong(luu.id);
    } catch (e) {
      const nguoiKhacSua = e instanceof ApiError && e.status === 409;
      const cau = cauLoi(e, "Không lưu được phiếu.");
      // Lưu xong mới hỏng ở bước xác nhận: nói rõ nháp đã còn đó.
      setLoi({ cau: xacNhan && luu && luu !== daLuu ? `Đã lưu nháp ${luu.ma}. ${cau}` : cau, nguoiKhacSua });
      // Bị từ chối có thể vì người khác vừa lấy mất tồn: cột tồn phải nói đúng số mới.
      void napLaiTon(thuongMai ? tt.kho_id : null).catch(() => undefined);
    } finally {
      khoaGui.current = false;
      setDangGui(false);
    }
  };

  const guiRef = useRef(gui);
  guiRef.current = gui;
  useEffect(() => {
    const bam = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (!document.querySelector(".cdlg-overlay")) void guiRef.current(false);
      }
    };
    document.addEventListener("keydown", bam);
    return () => document.removeEventListener("keydown", bam);
  }, []);

  const nhayToi = () => {
    const c = quet.trim().toLowerCase();
    if (!c) return;
    const i = [
      dong.findIndex((d) => d.ma_hang?.toLowerCase() === c),
      dong.findIndex((d) => `${d.ma_hang ?? ""} ${d.ten}`.toLowerCase().includes(c)),
    ].find((x) => x >= 0);
    if (i == null) {
      setKhongThay(quet.trim());
      return;
    }
    setKhongThay(null);
    const o = bangRef.current?.querySelectorAll<HTMLInputElement>("input[data-so]")[i];
    o?.scrollIntoView?.({ block: "center" });
    o?.focus();
    o?.select();
    setQuet("");
  };

  const donTrenPhieu = [...new Map(dong.map((d) => [d.order_id, d.order_no]))];
  const nhieuDon = donTrenPhieu.length > 1;
  // Đơn nào ghi nơi giao khác nơi đang điền trên phiếu. Đáng nói khi gộp nhiều đơn, hoặc khi phiếu còn
  // một đơn mà nơi đang điền là của đơn đã rời phiếu; người lập tự gõ nơi khác thì không nhắc.
  for (const d of dong) if (d.dia_chi_giao?.trim()) noiDaThay.current.set(d.order_id, d.dia_chi_giao.trim());
  const donCon = [...new Map(dong.map((d) => [d.order_id, d])).values()];
  const noiCuaDonDaRoi = [...noiDaThay.current].some(
    ([oid, noi]) => noi === tt.dia_chi.trim() && !donCon.some((d) => d.order_id === oid));
  const noiKhac = nhieuDon || noiCuaDonDaRoi
    ? donCon.filter((d) => !!d.dia_chi_giao?.trim() && d.dia_chi_giao.trim() !== tt.dia_chi.trim())
    : [];
  const tong = dong.reduce((t, d) => t + soCua(d) * (d.don_gia ?? 0), 0);
  // Loại đang bật duyệt thì hỏi trước phiếu này sẽ qua ai. Người không xem tiền thì không gửi tạm tính.
  const { xemTruoc, dangCho } = useXemTruocCho(token ?? "", "phieu_giao_hang", {
    id: daLuu?.id,
    giaTri: { so_don: donTrenPhieu.length, ...(coTien ? { tong: Math.round(tong) } : {}) },
    bat: kho?.nhan_gui === "submit" && coDong,
  });
  // Chưa biết kho bắt duyệt hay không, hoặc đang hỏi đường duyệt: nút mờ, chưa hứa "Xác nhận" hay "Gửi".
  const choDuong = (!kho && !khoLoi) || dangCho;
  const chuGui = xemTruoc ? chuNutGui(xemTruoc).nhan : kho?.nhan_gui === "submit" ? "Gửi duyệt" : "Xác nhận";
  const tenKho = thuongMai
    ? kho?.thuong_mai.find((k) => k.id === tt.kho_id)?.ten
    : kho?.san_xuat[0]?.ten;

  const goSo = (e: ChangeEvent<HTMLInputElement>, d: DongLap) =>
    goSoGiuConTro(e.target, (so) => suaDong(dong.map((x) => (x === d ? { ...x, so } : x))));
  const oSo = (d: DongLap) => (
    <OGoDinhDang className={`pgh-o pgh-o--so${vuotConPhaiGiao(d) ? " is-sai" : ""}`} inputMode="numeric" data-so
      aria-label={`Số lượng ${d.ten} của ${d.order_no}`} value={d.so ? soVN(Number(d.so)) : ""}
      onChange={(e) => goSo(e, d)} onFocus={(e) => e.target.select()} />
  );
  const tonCua = (d: DongLap) => {
    const { ton, conLai } = tonSauKhiGiao(dong, d);
    const hut = conLai < 0;
    return (
      <span className={`pgh-ton${hut ? " is-thieu" : ""}`}>
        <span className="pgh-ton__chu">
          <span>{`Tồn ${soVN(ton)}`}</span>
          <span>{hut ? `thiếu ${soVN(-conLai)}` : `còn ${soVN(conLai)}`}</span>
        </span>
        <span className="pgh-ton__ray" aria-hidden="true">
          <span style={{ width: `${hut ? 100 : ton > 0 ? (conLai / ton) * 100 : 0}%` }} />
        </span>
      </span>
    );
  };
  const nutXoa = (d: DongLap) => (
    <button type="button" className="kt-ic" aria-label={`Bỏ dòng ${d.ten} của ${d.order_no}`} title="Bỏ dòng"
      onClick={() => suaDong(dong.filter((x) => x !== d))}>
      <Trash2 size={15} aria-hidden="true" />
    </button>
  );
  const vuot = (d: DongLap) =>
    vuotConPhaiGiao(d) && <span className="pgh-sai">{`Chỉ còn phải giao ${soVN(d.con_phai_giao)}`}</span>;

  const theKhach = (
    <>
      <div className="pgh-khoi">
        <span className="pgh-khoi__nhan">Khách hàng</span>
        {khach ? (
          <>
            <span>{khach.ten}</span>
            {khach.mst && <span className="pgh-phu">{`Mã số thuế ${khach.mst}`}</span>}
            {khach.dia_chi && <span className="pgh-phu">{khach.dia_chi}</span>}
            <span className="pgh-don">
              {donTrenPhieu.map(([oid, no]) => {
                const o = { id: oid, no, thuong_mai: thuongMai };
                return moDon.duoc(o)
                  ? (
                    <button key={oid} type="button" className="lds-lk"
                      onClick={() => (doi ? setHoiMoDon(o) : moDon.mo(o))}>{no}</button>
                  )
                  : <span key={oid}>{no}</span>;
              })}
            </span>
          </>
        ) : (
          <span className="pgh-phu">Lấy hàng từ đơn bán thì phiếu nhận khách của đơn.</span>
        )}
      </div>
    </>
  );
  const thongTinGiao = (
    <>
      <div className="pgh-khoi pgh-nhap-ds">
        <O nhan="Ngày giao" batBuoc>
          <ChonNgay value={tt.ngay_giao} min={homNayVN()} aria-label="Ngày giao" required
            onChange={(v) => sua({ ngay_giao: v })} />
        </O>
        <O nhan="Kho xuất">
          {thuongMai ? (
            <select className="pgh-o" value={tt.kho_id ?? ""} onChange={(e) => void doiKho(Number(e.target.value))}>
              <option value="" disabled>Chọn kho</option>
              {kho?.thuong_mai.map((k) => <option key={k.id} value={k.id}>{k.ten}</option>)}
            </select>
          ) : (
            <span className="pgh-co-dinh">{tenKho}</span>
          )}
        </O>
        {/* Bản cài Hà Phương: biển số đi theo xe chọn ở Cách giao, không gõ tay. */}
        {!coCachGiao && (
          <O nhan="Biển số xe">
            <input className="pgh-o" maxLength={30} value={tt.bien_so_xe}
              onChange={(e) => sua({ bien_so_xe: e.target.value })} />
          </O>
        )}
        <O nhan="Người nhận">
          <input className="pgh-o" maxLength={255} value={tt.nguoi_nhan}
            onChange={(e) => sua({ nguoi_nhan: e.target.value })} />
        </O>
        <O nhan="Điện thoại">
          <input className="pgh-o" maxLength={30} inputMode="tel" value={tt.sdt_nguoi_nhan}
            onChange={(e) => sua({ sdt_nguoi_nhan: e.target.value })} />
        </O>
        <O nhan="Địa chỉ giao" batBuoc={canDiaChi}>
          <textarea className={`pgh-o${coDong && thieuDiaChi ? " is-sai" : ""}`} rows={2} maxLength={500}
            value={tt.dia_chi} onChange={(e) => sua({ dia_chi: e.target.value })} />
        </O>
        {coDong && thieuDiaChi && <span className="pgh-sai">{thieuDiaChi}</span>}
        {noiKhac.map((d) => (
          <div key={d.order_id} className="pgh-noi-khac">
            <span>{`Đơn ${d.order_no} ghi nơi giao khác: ${d.dia_chi_giao}`}</span>
            <button type="button" className="lds-lk"
              onClick={() => sua({
                dia_chi: d.dia_chi_giao ?? "", nguoi_nhan: d.nguoi_nhan ?? "",
                sdt_nguoi_nhan: d.sdt_nguoi_nhan ?? "",
              })}>{`Dùng nơi của ${d.order_no}`}</button>
          </div>
        ))}
        <O nhan="Ghi chú cho kho">
          <textarea className="pgh-o" rows={2} maxLength={1000} value={tt.ghi_chu}
            onChange={(e) => sua({ ghi_chu: e.target.value })} />
        </O>
      </div>
      {coCachGiao && (
        <div className="pgh-khoi">
          <ChonCachGiao value={cach} oInput="pgh-o" onChange={(v) => { setCach(v); setDoi(true); }} />
        </div>
      )}
    </>
  );
  const hangGiao = (
    <>
      <div className="pgh-phai">
        <div className="pgh-hang-dau">
          <h3>Hàng giao</h3>
          <span className="pgh-phu">{`${dong.length} mặt hàng`}</span>
          {soDongThieu > 0 && <span className="pgh-sai">{`${soDongThieu} còn thiếu`}</span>}
          <input className="pgh-o pgh-quet" value={quet} onChange={(e) => setQuet(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && nhayToi()} aria-label="Gõ hoặc quét mã hàng"
            placeholder="Gõ hoặc quét mã hàng rồi Enter" disabled={!dong.length} />
          <button type="button" className="lds-btn" onClick={() => setHopDon(true)}>
            <PackagePlus size={15} aria-hidden="true" /> Lấy từ đơn bán
          </button>
        </div>
        {khongThay && <p className="pgh-phu" role="status">{`Không có mặt hàng "${khongThay}" trên phiếu.`}</p>}
        {thieu.map((m) => (
          <div key={m.khoa ?? m.ten} className="pgh-dai-do">
            <span>{`${m.ten} thiếu ${soVN(m.thieu)} ${m.dvt} ở ${tenKho ?? "kho"}.`}</span>
            <button type="button" className="lds-btn" onClick={() => giaoPhan(m.khoa)}>
              {m.co > 0 ? `Giao ${soVN(m.co)}, còn ${soVN(m.thieu)} giao sau` : "Bỏ khỏi phiếu, giao sau"}
            </button>
          </div>
        ))}
        {daBo && (
          <div className="pgh-da-bo" role="status">
            <span className="pgh-da-bo__ds">
              {daBo.ds.map((b) => (
                <span key={`${b.dong.order_id}:${b.dong.order_line_id}`}>
                  {`Đã bỏ ${b.dong.ten} của đơn ${b.dong.order_no}`}
                </span>
              ))}
            </span>
            <button type="button" className="lds-btn" onClick={layLai}>Lấy lại</button>
          </div>
        )}

        {!dong.length ? (
          <p className="pgh-khoi pgh-trong">Chưa có mặt hàng nào. Bấm Lấy từ đơn bán để thêm hàng.</p>
        ) : dienThoai ? (
          <div className="pgh-lmon-ds" ref={bangRef}>
            {dong.map((d) => (
              <div key={`${d.order_id}:${d.order_line_id}`} className="pgh-lmon">
                <div className="pgh-lmon__dau">
                  <span>{d.ten}</span>
                  {nutXoa(d)}
                </div>
                {nhieuDon && <span className="pgh-phu">{d.order_no}</span>}
                <span className="pgh-phu">{`Còn phải giao ${soVN(d.con_phai_giao)} ${d.dvt ?? ""}`}</span>
                <label className="pgh-nhap">
                  <span>Số lượng giao</span>
                  {oSo(d)}
                </label>
                {vuot(d)}
                {tonCua(d)}
                {coTien && chuCk(d) && <span className="pgh-phu">{`CK ${chuCk(d)}`}</span>}
                {coTien && d.vat_pct != null && <span className="pgh-phu">{`Thuế ${d.vat_pct}%`}</span>}
                {coTien && <span className="pgh-phu">{`Thành tiền ${soVN(soCua(d) * (d.don_gia ?? 0))}`}</span>}
              </div>
            ))}
          </div>
        ) : (
          <div className="pgh-cuon-lap" ref={bangRef}>
            <table className="pgh-bang-lap" aria-label="Hàng giao">
              <thead>
                <tr>
                  <th>Mặt hàng</th>
                  {nhieuDon && <th>Đơn bán</th>}
                  <th className="n">Còn phải giao</th>
                  <th className="n">Số lượng</th>
                  <th>ĐVT</th>
                  <th className="pgh-c-ton">Tồn sau khi giao</th>
                  {coTien && <th className="n">Đơn giá</th>}
                  {coTien && <th className="n">{"CK\u00a0%"}</th>}
                  {coTien && <th className="n">Thuế</th>}
                  {coTien && <th className="n">Thành tiền</th>}
                  <th aria-label="Bỏ dòng" />
                </tr>
              </thead>
              <tbody>
                {dong.map((d) => (
                  <tr key={`${d.order_id}:${d.order_line_id}`}>
                    <td><span className="pgh-ten-mon">{d.ten}</span></td>
                    {nhieuDon && <td className="pgh-gon">{d.order_no}</td>}
                    <td className="n">{soVN(d.con_phai_giao)}</td>
                    <td className="n">{oSo(d)}{vuot(d)}</td>
                    <td>{d.dvt}</td>
                    <td>{tonCua(d)}</td>
                    {coTien && <td className="n">{soVN(d.don_gia_goc ?? d.don_gia ?? 0)}</td>}
                    {coTien && <td className="n">{chuCk(d)}</td>}
                    {coTien && <td className="n">{d.vat_pct != null ? `${d.vat_pct}%` : ""}</td>}
                    {coTien && <td className="n">{soVN(soCua(d) * (d.don_gia ?? 0))}</td>}
                    <td>{nutXoa(d)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {coTien && dong.length > 0 && (
          <div className="pgh-khoi pgh-tong">
            <span className="pgh-phu">Tiền hàng, chưa gồm thuế</span>
            <span>{`${soVN(tong)} đ`}</span>
          </div>
        )}
        <DaiGuiDuyet xemTruoc={xemTruoc} />
      </div>
    </>
  );

  return (
    <>
      <NganPhai
        lop="pgh-ngan pgh-lap"
        duongDan="Phiếu giao hàng"
        tieuDe={daLuu ? `Sửa ${daLuu.ma}` : id != null ? "Đang tải…" : "Phiếu giao mới"}
        onDong={onDong}
        chanDong={() => doi}
        cauHoiBo="Bỏ nội dung đang nhập?"
        rong={{ khoa: "pgh-lap-rong", macDinh: 1280 }}
        canhBao={dauViec}
        chan={dangTai || loiTai ? undefined : (
          <>
            {traViec}
            <span className="kt-ngan__xt" />
            {coDong && thieuCach && <span className="pgh-phu">{thieuCach}</span>}
            <NutBo />
            <button type="button" className="lds-btn" onClick={() => void gui(false)} disabled={!coDong || dangGui}>
              Lưu nháp <kbd className="pgh-kbd">Ctrl S</kbd>
            </button>
            <Button variant="accent" onClick={() => void gui(true)}
              disabled={!xacNhanDuoc || choDuong || dangGui || !!xemTruoc?.blocked}>
              {/* Màn hẹp: tên người duyệt làm nút tràn khỏi chân ngăn. */}
              {choDuong ? "Đang tải…" : dienThoai && chuGui.startsWith("Gửi ") ? "Gửi duyệt" : chuGui}
            </Button>
          </>
        )}
      >
        {dangTai && <p className="pgh-trong">Đang tải…</p>}
        {loiTai && (
          <p className="lds-do" role="alert">
            {loiTai} <button type="button" className="lds-lk" onClick={() => void tai()}>Thử lại</button>
          </p>
        )}
        {loi && (
          <p className="pgh-dai-do" role="alert" tabIndex={-1} ref={loiRef}>
            {loi.cau}{" "}
            {loi.nguoiKhacSua && <button type="button" className="lds-lk" onClick={() => void tai()}>Tải lại</button>}
          </p>
        )}
        {!dangTai && !loiTai && (
          <div className="pgh-ngan__than">
            {/* Điện thoại: khách, rồi hàng giao, rồi mới tới thông tin giao. Máy tính: hai cột. */}
            <aside className="pgh-trai" aria-label={dienThoai ? "Khách hàng" : "Thông tin giao"}>
              {theKhach}
              {!dienThoai && thongTinGiao}
            </aside>
            {hangGiao}
            {dienThoai && <aside className="pgh-trai" aria-label="Thông tin giao">{thongTinGiao}</aside>}
          </div>
        )}
      </NganPhai>
      {hopDon && token && (
        <HopLayDon token={token} khoa={khach ? { khach_id: khach.id, thuong_mai: thuongMai } : null}
          onThoi={() => setHopDon(false)} onLay={(ds) => void layDon(ds)} />
      )}
      <ConfirmDialog open={!!hoiMoDon} title="Bỏ nội dung đang nhập?" message="Mở đơn thì những gì đã gõ sẽ mất."
        cancelLabel="Nhập tiếp" confirmLabel="Bỏ và mở đơn" danger onCancel={() => setHoiMoDon(null)}
        onConfirm={() => hoiMoDon && moDon.mo(hoiMoDon)} />
    </>
  );
}
