/** Ngăn GHI hóa đơn mua — một màn, cùng khuôn ngăn ghi chứng từ bán (07/12/2026).
 *
 *  Chọn nhà cung cấp là có ngay bảng hàng của mọi đợt giao còn phần chưa ghi, mọi dòng tích sẵn, mỗi đợt một
 *  dòng đầu nhóm. Bỏ tích cả đợt thì hàng của đợt thu lại; bỏ tích một mặt hàng thì dòng mờ đi (số đã sửa vẫn
 *  giữ để tích lại). Đơn giá khoá theo phiếu mua. Cột phải: tổng tiền rồi thông tin hóa đơn. Hóa đơn giấy ghi
 *  khác thì bấm mở ngay trong thẻ tổng, ba số thành ô gõ; ô chưa sửa theo số máy cộng; khác quá 1đ thì đánh dấu
 *  Lệch, vẫn ghi được. Ô đã xoá trắng thì ở nguyên ô trống, báo thiếu ngay tại ô và chưa ghi: không lặng lẽ lấy
 *  số máy thay cho số người ghi đang gõ dở.
 *
 *  Truyền `sua` thì sửa hóa đơn đó: dòng của hóa đơn tích sẵn, dòng còn lại của nhà cung cấp hiện nhưng không
 *  tích. Tiền ở màn này là số tạm; máy chủ chốt khi lưu. Lỗi 409 và 422 hiện nguyên câu ở chân ngăn. */
import { CircleAlert } from "lucide-react";
import { Fragment, useEffect, useId, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";

import {
  ApiError, api, type HoaDonMua, type HoaDonMuaDongChuaGhi, type HoaDonMuaDong,
} from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { ChonNgay } from "../../../components/ChonNgay";
import { OGoDinhDang } from "../../../components/OGoDinhDang";
import { OSoLe } from "../../../components/OSoLe";
import { ChipTT, CuonLuoi, rongLuoi, soVN, useCauHinhLuoi } from "../../../components/LuoiDs";
import { useLaDienThoai } from "../../../utils/dienThoai";
import { homNayVN } from "../../../utils/ky";
import { tenDonVi, useNapTenDonVi } from "../../tenDonVi";
import { NHAN_TIEN, ngay, vietSo } from "../shared/dinhDang";
import { ChanTong, Loi, NutDong, TheTong } from "../shared/ghiHoaDon";
import { ChenhMay } from "../shared/xemHoaDon";
import { OF, idO, nhayToiLoi, type LoiForm } from "../shared/KhungFormPhieu";
import { NganPhai } from "../shared/NganPhai";
import { useMucThuChi } from "../shared/OChonMuc";
import {
  COT_MUA, dongDichVuMoi, dongGuiDi, dongTuGoiY, loiDong, soNguyen, soThuc, tienDong, tongDong, type DongMua,
} from "./dongGhi";
import { ChonNcc, type NccDaChon } from "./ChonNcc";

/** Chuỗi chữ số gõ vào → hiện có dấu chấm nghìn. */
const hienSo = (v: string) => (v === "" ? "" : soNguyen(v).toLocaleString("vi-VN"));
const chiSo = (v: string) => v.replace(/\D/g, "");
const idDongNguon = (d: DongMua) => d.goc!.purchase_delivery_line_id;

/** Dòng đợt giao nguồn của một dòng đã ghi, khi máy chủ không còn trả nó trong danh sách còn ghi được. */
function nguonTuDongDaGhi(l: HoaDonMuaDong): HoaDonMuaDongChuaGhi {
  return {
    purchase_delivery_line_id: l.purchase_delivery_line_id ?? 0,
    purchase_request_id: l.purchase_request_id ?? 0,
    phieu_ma: l.phieu_ma ?? "",
    delivery_id: l.delivery_id ?? 0,
    dot_seq: l.dot_seq ?? 0,
    delivery_date: l.delivery_date ?? "",
    item_name: l.item_name ?? "",
    unit: l.unit ?? "",
    so_nhan: l.so_nhan ?? l.qty,
    da_ghi: 0,
    con_lai: l.qty,
    don_gia: l.don_gia,
    vat_pct: l.vat_pct,
    tien_truoc_thue_goi_y: l.tien_truoc_thue,
    tien_thue_goi_y: l.tien_thue,
    thanh_tien_goi_y: l.thanh_tien,
  };
}

function dichVuDaGhi(l: HoaDonMuaDong): DongMua {
  return {
    khoa: `dv-cu-${l.id}`,
    kind: "dich_vu",
    qty: String(l.qty),
    dien_giai: l.dien_giai ?? "",
    don_gia: String(l.don_gia),
    vat_pct: String(l.vat_pct),
    muc_thu_chi_id: l.muc_thu_chi_id,
  };
}

/** Ba số của hóa đơn giấy. `null` = chưa ai sửa, theo số máy cộng; chuỗi rỗng = ô bị xoá trắng, còn thiếu. */
type SoGiay = { truoc: string | null; thue: string | null; tong: string | null };
const THEO_MAY: SoGiay = { truoc: null, thue: null, tong: null };
const O_GIAY = ["truoc", "thue", "tong"] as const;
const THIEU_GIAY: Record<keyof SoGiay, string> = {
  truoc: "Nhập tiền trước thuế trên hóa đơn.",
  thue: "Nhập tiền thuế trên hóa đơn, không có thì gõ 0.",
  tong: "Nhập tổng thanh toán trên hóa đơn.",
};

/** Khi mở sửa: số đã lưu bằng số máy cộng thì coi như chưa ai sửa. */
function giayBanDau(sua: HoaDonMua | null): SoGiay {
  if (!sua) return THEO_MAY;
  const d = sua.doi_chieu;
  return {
    truoc: sua.tien_truoc_thue_go === d.tien_truoc_thue_dong ? null : String(sua.tien_truoc_thue_go),
    thue: sua.tien_thue_go === d.tien_thue_dong ? null : String(sua.tien_thue_go),
    tong: sua.tong_go === sua.tien_truoc_thue_go + sua.tien_thue_go ? null : String(sua.tong_go),
  };
}

export function NganGhi({
  sua = null, nccSan = null, dotSan, dauPhieu, nutTra, onDong, onDaGhi,
}: {
  /** Hóa đơn đang sửa (đã nạp đủ dòng). Trống = ghi mới. */
  sua?: HoaDonMua | null;
  /** Ghi mới với nhà cung cấp chọn sẵn (mở từ hàng chờ). */
  nccSan?: NccDaChon | null;
  /** Mở từ việc: chỉ tích dòng của đợt này và khoá nhà cung cấp. */
  dotSan?: number;
  dauPhieu?: ReactNode;
  nutTra?: ReactNode;
  onDong: () => void;
  onDaGhi: (hd: HoaDonMua) => void;
}) {
  const { token } = useAuth();
  useNapTenDonVi();
  const suaId = sua?.id ?? null;
  const [ncc, setNcc] = useState<NccDaChon | null>(
    sua ? { id: sua.supplier_id, name: sua.supplier_name ?? "", code: sua.supplier_code } : nccSan,
  );
  /** Dòng đợt giao đang bày. `null` = chưa nạp xong. */
  const [nguon, setNguon] = useState<HoaDonMuaDongChuaGhi[] | null>(null);
  const [loiDs, setLoiDs] = useState<string | null>(null);
  const [tich, setTich] = useState<Set<number>>(new Set());
  /** Đợt người ghi bỏ cả đợt: hàng thu lại. */
  const [thuLai, setThuLai] = useState<Set<number>>(new Set());
  const [dong, setDong] = useState<DongMua[]>([]);
  const [kyHieu, setKyHieu] = useState(sua?.invoice_symbol ?? "");
  const [soHd, setSoHd] = useState(sua?.invoice_number ?? "");
  const [ngayHd, setNgayHd] = useState(sua?.invoice_date ?? "");
  const [ghiChu, setGhiChu] = useState(sua?.note ?? "");
  const [giay, setGiay] = useState<SoGiay>(() => giayBanDau(sua));
  const [moGiay, setMoGiay] = useState(sua?.lech ?? false);
  /** Vừa bấm mở ô gõ: đưa con trỏ vào ô đầu. */
  const nhayVaoGiay = useRef(false);
  const [thu, setThu] = useState(false);
  const [loiMayChu, setLoiMayChu] = useState<string | null>(null);
  const [dangGhi, setDangGhi] = useState(false);
  /** Người ghi đã tự sửa gì chưa: chỉ khi đó đóng ngăn mới hỏi. */
  const [daSua, setDaSua] = useState(false);
  const demDv = useRef(0);
  const muc = useMucThuChi("chi");
  const mucChon = muc.ds.filter((m) => !m.co_dinh);
  const luoi = useCauHinhLuoi("ke-toan-hdm-ghi");
  const cot = luoi.rongHien(COT_MUA);
  const dienThoai = useLaDienThoai();
  const idForm = useId();

  // Nạp dòng còn ghi được mỗi khi đổi nhà cung cấp. Đang sửa thì bỏ phần của chính hóa đơn này ra khỏi số
  // đã ghi.
  const nccId = ncc?.id ?? null;
  const daNapCho = useRef<number | null>(null);
  useEffect(() => {
    if (!token || nccId == null) {
      setNguon(null);
      return;
    }
    let conHieuLuc = true;
    setLoiDs(null);
    api.hoaDonMua.dongChuaGhi(token, { supplier_id: nccId, bo_qua_hoa_don_id: suaId })
      .then((r) => {
        if (!conHieuLuc) return;
        const dongCu = sua?.lines ?? [];
        const hangCu = dongCu.filter((l) => l.kind === "hang" && l.purchase_delivery_line_id);
        const thieu = hangCu
          .filter((l) => !r.some((g) => g.purchase_delivery_line_id === l.purchase_delivery_line_id))
          .map(nguonTuDongDaGhi);
        const tatCa = [...r, ...thieu];
        setNguon(tatCa);
        // Nạp lại (đổi phiên đăng nhập) không được đè số người ghi đã sửa.
        if (daNapCho.current === nccId) return;
        daNapCho.current = nccId;
        const cuaViec = dotSan == null ? tatCa : tatCa.filter((g) => g.delivery_id === dotSan);
        setTich(new Set(sua ? hangCu.map((l) => l.purchase_delivery_line_id!) : cuaViec.map((g) => g.purchase_delivery_line_id)));
        setDong((cu) => [
          ...tatCa.map((g) => {
            const daGhi = hangCu.find((l) => l.purchase_delivery_line_id === g.purchase_delivery_line_id);
            return dongTuGoiY(g, daGhi?.qty);
          }),
          ...(sua ? dongCu.filter((l) => l.kind === "dich_vu").map(dichVuDaGhi) : cu.filter((d) => d.kind === "dich_vu")),
        ]);
      })
      .catch((e) => conHieuLuc && setLoiDs(e instanceof ApiError ? e.message : "Không tải được các dòng đợt giao chưa ghi."));
    return () => {
      conHieuLuc = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, nccId, suaId]);

  // Gom theo phiếu mua rồi tới đợt (giữ thứ tự máy chủ trả), thành một dãy đợt liền nhau.
  const cacDot = useMemo(() => {
    const theoPhieu = new Map<number, Map<number, { id: number; ma: string; seq: number; ngay: string; ds: number[] }>>();
    for (const g of nguon ?? []) {
      const p = theoPhieu.get(g.purchase_request_id) ?? new Map();
      const dot = p.get(g.delivery_id) ?? { id: g.delivery_id, ma: g.phieu_ma, seq: g.dot_seq, ngay: g.delivery_date, ds: [] };
      dot.ds.push(g.purchase_delivery_line_id);
      p.set(g.delivery_id, dot);
      theoPhieu.set(g.purchase_request_id, p);
    }
    return [...theoPhieu.values()].flatMap((p) => [...p.values()]);
  }, [nguon]);

  const dongHang = new Map(dong.filter((d) => d.kind === "hang").map((d) => [idDongNguon(d), d]));
  const dongDichVu = dong.filter((d) => d.kind === "dich_vu");
  const moiId = cacDot.flatMap((d) => d.ds);
  const soTich = moiId.filter((id) => tich.has(id)).length;
  const tichHet = moiId.length > 0 && soTich === moiId.length;
  /** Những dòng sẽ ghi, đúng thứ tự đang thấy trên màn. */
  const dongGhiVao = [
    ...moiId.filter((id) => tich.has(id)).map((id) => dongHang.get(id)).filter((d): d is DongMua => !!d),
    ...dongDichVu,
  ];

  const doiNcc = (k: NccDaChon) => {
    setNcc(k);
    setNguon(null);
    setTich(new Set());
    setThuLai(new Set());
    setDong([]);
    setGiay(THEO_MAY);
    setMoGiay(false);
    setLoiMayChu(null);
    setThu(false);
    setDaSua(false);
  };
  const datTich = (ids: number[], co: boolean) => {
    setDaSua(true);
    setTich((cu) => {
      const moi = new Set(cu);
      for (const id of ids) {
        if (co) moi.add(id);
        else moi.delete(id);
      }
      return moi;
    });
  };
  /** Tích hoặc bỏ nguyên đợt: bỏ thì hàng thu lại, tích thì mở ra. */
  const datDot = (ds: { id: number; ds: number[] }[], co: boolean) => {
    datTich(ds.flatMap((d) => d.ds), co);
    setThuLai((cu) => {
      const moi = new Set(cu);
      for (const d of ds) {
        if (co) moi.delete(d.id);
        else moi.add(d.id);
      }
      return moi;
    });
  };
  const suaDong = (khoa: string, ph: Partial<DongMua>) => {
    setDaSua(true);
    setDong((cu) => cu.map((d) => (d.khoa === khoa ? { ...d, ...ph } : d)));
  };
  const boDong = (khoa: string) => {
    setDaSua(true);
    setDong((cu) => cu.filter((d) => d.khoa !== khoa));
  };
  function themDichVu() {
    demDv.current += 1;
    setDaSua(true);
    setDong((cu) => [...cu, dongDichVuMoi(demDv.current)]);
  }
  const datO = (dat: (v: string) => void) => (v: string) => {
    setDaSua(true);
    dat(v);
  };
  const datGiay = (o: keyof SoGiay, v: string) => {
    setDaSua(true);
    setMoGiay(true);
    setGiay((cu) => ({ ...cu, [o]: v }));
  };

  const loiSo = !soHd.trim() ? "Nhập số hóa đơn." : undefined;
  const loiNgay = !ngayHd ? "Chọn ngày hóa đơn." : ngayHd > homNayVN() ? "Ngày hóa đơn không được sau hôm nay." : undefined;

  // Số máy cộng từ dòng, và số đang có hiệu lực (ô chưa sửa hoặc đang trống = lấy số máy; ô Tổng = trước thuế
  // cộng thuế đang có hiệu lực). Gõ 0 vẫn là 0.
  const may = tongDong(dongGhiVao);
  const truocGiay = giay.truoc ? soNguyen(giay.truoc) : may.truoc;
  const thueGiay = giay.thue ? soNguyen(giay.thue) : may.thue;
  const tongGiay = giay.tong ? soNguyen(giay.tong) : truocGiay + thueGiay;
  // Máy chủ bỏ qua chênh 1đ do làm tròn từng dòng.
  const coLech = [truocGiay - may.truoc, thueGiay - may.thue, tongGiay - may.tong].some((x) => Math.abs(x) > 1);
  const loiGiay = (o: keyof SoGiay) => (giay[o] === "" ? THIEU_GIAY[o] : undefined);
  // Đang lệch hoặc còn ô trống thì không bao giờ giấu ô gõ.
  const dangGoGiay = moGiay || coLech || O_GIAY.some((o) => giay[o] === "");
  const duoiO = (o: keyof SoGiay, hieuLuc: number, soMay: number) => {
    const loi = loiGiay(o);
    return loi ? <Loi chu={loi} /> : <ChenhMay go={hieuLuc} may={soMay} />;
  };

  async function ghi(e?: FormEvent) {
    e?.preventDefault();
    setThu(true);
    setLoiMayChu(null);
    if (!token || !ncc || dongGhiVao.length === 0) return;
    // Lỗi gom theo ô, con trỏ nhảy tới ô sai đầu tiên theo thứ tự trên màn: dòng hàng, số hóa đơn, ngày hóa đơn.
    const loiO: LoiForm = {};
    for (const d of dongGhiVao) { const l = loiDong(d); if (l) loiO[`dong-${d.khoa}`] = l; }
    for (const o of O_GIAY) { const l = loiGiay(o); if (l) loiO[`hdm-giay-${o}`] = l; }
    if (loiSo) loiO["hdm-so"] = loiSo;
    if (loiNgay) loiO["hdm-ngayhd"] = loiNgay;
    if (Object.keys(loiO).length > 0) {
      nhayToiLoi(loiO, [
        ...dongGhiVao.map((d) => `dong-${d.khoa}`), ...O_GIAY.map((o) => `hdm-giay-${o}`), "hdm-so", "hdm-ngayhd",
      ]);
      return;
    }
    setDangGhi(true);
    try {
      const chung = {
        invoice_symbol: kyHieu.trim() || null,
        invoice_number: soHd.trim(),
        invoice_date: ngayHd,
        tien_truoc_thue_go: truocGiay,
        tien_thue_go: thueGiay,
        tong_go: tongGiay,
        note: ghiChu.trim() || null,
        lines: dongGhiVao.map(dongGuiDi),
      };
      const hd = suaId != null
        ? await api.hoaDonMua.sua(token, suaId, chung)
        : await api.hoaDonMua.tao(token, { supplier_id: ncc.id, ...chung });
      onDaGhi(hd);
    } catch (e) {
      setLoiMayChu(e instanceof ApiError ? e.message : "Không ghi được hóa đơn mua.");
    } finally {
      setDangGhi(false);
    }
  }

  const daNap = ncc != null && nguon != null;
  const coBang = daNap && (cacDot.length > 0 || dongDichVu.length > 0);
  const oTatCa = (
    <input type="checkbox" aria-label="Tích tất cả dòng" checked={tichHet}
      ref={(o) => { if (o) o.indeterminate = !tichHet && soTich > 0; }}
      onChange={() => datDot(cacDot, !tichHet)} />
  );

  const hangDot = (d: DongMua, dot: { ma: string; seq: number }) => {
    const g = d.goc!;
    const id = g.purchase_delivery_line_id;
    const co = tich.has(id);
    const dv = tenDonVi(g.unit) ?? g.unit;
    const t = tienDong(d);
    const loi = co ? loiDong(d) : undefined;
    const khac = Math.abs(soThuc(d.qty) - g.con_lai) > 1e-9;
    return (
      <tr key={d.khoa} className={co ? undefined : "hdm-bo"}>
        <td>
          <label className="hdm-hang">
            <input type="checkbox" checked={co} onChange={() => datTich([id], !co)}
              aria-label={`${g.item_name} đợt ${dot.seq} của ${dot.ma}`} />
            <span>{g.item_name}</span>
          </label>
        </td>
        <td className="n">
          <div className="hdm-sl">
            {co ? (
              <OSoLe id={idO(`dong-${d.khoa}`)} className="hdb-in n" form={idForm}
                aria-label={`Số lượng ${g.item_name} đợt ${dot.seq} của ${dot.ma}`}
                aria-invalid={loi ? true : undefined} value={soThuc(d.qty)}
                onChange={(v) => suaDong(d.khoa, { qty: String(v) })} />
            ) : (
              <span>{vietSo(soThuc(d.qty))}</span>
            )}
            <span className="hdm-dv">{dv}</span>
          </div>
          {co && !loi && (khac || g.da_ghi > 0) && <span className="hdm-phu">{`Còn ${vietSo(g.con_lai)}`}</span>}
          {co && g.da_ghi > 0 && <span className="hdm-phu">{`Đã ghi ${vietSo(g.da_ghi)}`}</span>}
          {loi && <Loi chu={loi} />}
        </td>
        <td className="n" title="Đơn giá theo phiếu mua, không sửa ở đây">{soVN(g.don_gia)}</td>
        <td className="n">{vietSo(g.vat_pct)}</td>
        <td className="n">{soVN(t.tong)}</td>
      </tr>
    );
  };

  const hangDichVu = (d: DongMua) => {
    const loi = thu ? loiDong(d) : undefined;
    return (
      <tr key={d.khoa}>
        <td>
          <textarea id={idO(`dong-${d.khoa}`)} className="hdb-in hdb-khac__ten" rows={1} form={idForm}
            aria-label="Diễn giải dòng dịch vụ" placeholder="Cước vận chuyển, gia công…" maxLength={500}
            aria-invalid={loi ? true : undefined} value={d.dien_giai}
            onKeyDown={(e) => { if (e.key === "Enter") e.preventDefault(); }}
            onChange={(e) => suaDong(d.khoa, { dien_giai: e.target.value })} />
          <div className="hdb-khac__chan hdm-dv-chan">
            <span className="lds-tag">Dịch vụ</span>
            <select className="hdb-in hdm-muc" aria-label="Mục chi của dòng dịch vụ" value={d.muc_thu_chi_id ?? ""}
              disabled={muc.dangTai || mucChon.length === 0}
              onChange={(e) => suaDong(d.khoa, { muc_thu_chi_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="">Không chọn mục chi</option>
              {mucChon.map((m) => <option key={m.id} value={m.id}>{m.ten}</option>)}
            </select>
            <button type="button" className="lds-lk" onClick={() => boDong(d.khoa)}>Bỏ dòng</button>
          </div>
          {loi && <Loi chu={loi} />}
        </td>
        <td className="n">
          <OSoLe className="hdb-in n" form={idForm} aria-label="Số lượng dòng dịch vụ" value={soThuc(d.qty)}
            onChange={(v) => suaDong(d.khoa, { qty: String(v) })} />
        </td>
        <td className="n">
          <OGoDinhDang className="hdb-in n" inputMode="numeric" form={idForm} aria-label="Đơn giá dòng dịch vụ"
            value={hienSo(d.don_gia)} onChange={(e) => suaDong(d.khoa, { don_gia: chiSo(e.target.value) })} />
        </td>
        <td className="n">
          <OSoLe className="hdb-in n" form={idForm} aria-label="VAT % dòng dịch vụ" hienSo0 value={soThuc(d.vat_pct)}
            onChange={(v) => suaDong(d.khoa, { vat_pct: String(v) })} />
        </td>
        <td className="n">{soVN(tienDong(d).tong)}</td>
      </tr>
    );
  };

  const oGiay = (khoa: keyof SoGiay, nhan: string, hieuLuc: number) => (
    <OGoDinhDang className="hdb-in n hdm-o" inputMode="numeric" form={idForm}
      aria-label={`${nhan} trên hóa đơn giấy`} id={idO(`hdm-giay-${khoa}`)}
      aria-invalid={loiGiay(khoa) ? true : undefined}
      ref={khoa === "truoc"
        ? (el: HTMLInputElement | null) => { if (el && nhayVaoGiay.current) { nhayVaoGiay.current = false; el.focus(); } }
        : undefined}
      value={giay[khoa] === null ? hienSo(String(hieuLuc)) : hienSo(giay[khoa])}
      onFocus={(e) => e.target.select()}
      // Không cho cú nhấp chuột bỏ mất phần vừa bôi.
      onMouseUp={(e) => e.preventDefault()}
      onChange={(e) => datGiay(khoa, chiSo(e.target.value))} />
  );
  const moOGiay = () => {
    nhayVaoGiay.current = true;
    setMoGiay(true);
  };
  const layTheoMay = () => {
    setDaSua(true);
    setGiay(THEO_MAY);
    setMoGiay(false);
  };

  const cotPhai = daNap ? (
    <div className="hdb-phai">
      <TheTong truoc={truocGiay} thue={thueGiay} tong={tongGiay}
        oGo={dangGoGiay ? {
          truoc: oGiay("truoc", NHAN_TIEN.truocThue, truocGiay),
          thue: oGiay("thue", NHAN_TIEN.thue, thueGiay),
          tong: oGiay("tong", NHAN_TIEN.tong, tongGiay),
        } : undefined}
        sau={dangGoGiay ? {
          truoc: duoiO("truoc", truocGiay, may.truoc),
          thue: duoiO("thue", thueGiay, may.thue),
          tong: duoiO("tong", tongGiay, may.tong),
        } : undefined}>
        <div className="hdm-giay">
          <button type="button" className="lds-lk" onClick={dangGoGiay ? layTheoMay : moOGiay}>
            {dangGoGiay ? "Lấy theo số máy cộng" : "Hóa đơn giấy ghi khác"}
          </button>
          {coLech && <ChipTT mau="cam">Lệch</ChipTT>}
        </div>
      </TheTong>
      <section className="hdb-the hdb-the--o" aria-label="Hóa đơn">
        <OF khoa="hdm-so" nhan="Số hóa đơn" batBuoc loi={thu ? loiSo : undefined}>
          <input id="pcf-hdm-so" type="text" form={idForm} maxLength={64} value={soHd}
            aria-invalid={thu && loiSo ? true : undefined} onChange={(e) => datO(setSoHd)(e.target.value)} />
        </OF>
        <OF khoa="hdm-ngayhd" nhan="Ngày hóa đơn" batBuoc ngay loi={thu ? loiNgay : undefined}>
          <ChonNgay id="pcf-hdm-ngayhd" aria-label="Ngày hóa đơn" max={homNayVN()} value={ngayHd} onChange={datO(setNgayHd)} required />
        </OF>
        <OF khoa="hdm-kyhieu" nhan="Ký hiệu hóa đơn">
          <input id="pcf-hdm-kyhieu" type="text" form={idForm} maxLength={64} value={kyHieu}
            onChange={(e) => datO(setKyHieu)(e.target.value)} />
        </OF>
        <OF khoa="hdm-ghichu" nhan="Ghi chú">
          <input id="pcf-hdm-ghichu" type="text" form={idForm} maxLength={500} value={ghiChu}
            onChange={(e) => datO(setGhiChu)(e.target.value)} />
        </OF>
      </section>
    </div>
  ) : undefined;

  return (
    <NganPhai
      tang={sua ? 1 : 0}
      duongDan="Hóa đơn mua"
      tieuDe={sua ? `Sửa hóa đơn ${sua.ma}` : "Ghi hóa đơn mua"}
      onDong={onDong}
      chanDong={() => daSua}
      cauHoiBo="Bỏ hóa đơn đang ghi?"
      cot={cotPhai}
      chan={(
        <>
          <span className="hdb-chan-trai">
            {daNap && <ChanTong tong={tongGiay} />}
            {loiMayChu && <Loi chu={loiMayChu} />}
          </span>
          <span className="hdb-chan-phai">
            {nutTra}
            <NutDong />
            <button type="submit" form={idForm} className="kt-btn kt-btn--chinh" disabled={dangGhi || dongGhiVao.length === 0}>
              {dangGhi ? "Đang lưu…" : sua ? "Lưu" : "Ghi hóa đơn mua"}
            </button>
          </span>
        </>
      )}
    >
      {dauPhieu}
      <form id={idForm} className="hdb-ghi" noValidate onSubmit={(e) => void ghi(e)}>
        <div className="hdb-ghi__khach">
          <ChonNcc value={ncc} onChange={doiNcc} khoa={sua != null || dotSan != null} />
        </div>
        {ncc && nguon === null && !loiDs && <p className="lds-mu">Đang tìm các đợt giao chưa ghi…</p>}
        {loiDs && <p className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loiDs}</p>}
        {daNap && cacDot.length === 0 && (
          <p className="lds-mu">Nhà cung cấp này không còn đợt giao nào chưa ghi. Vẫn ghi được hóa đơn chỉ có dịch vụ.</p>
        )}
        {coBang && (
          <>
            {/* Điện thoại: bảng thành thẻ nên không còn đầu cột để đặt ô chọn tất cả. */}
            {dienThoai && cacDot.length > 0 && <label className="hdb-lan__tich">{oTatCa}<span>Tất cả dòng</span></label>}
            <div className="lds-bang hdb-bang">
              <CuonLuoi>
                <table className="lds-g hdb-g hdb-g--ghi" aria-label="Dòng của hóa đơn" style={{ minWidth: rongLuoi(cot, 200) }}>
                  <colgroup>
                    {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
                  </colgroup>
                  <thead>
                    <tr>
                      {cot.map((c) => (
                        <th key={c.key} className={c.n ? "n" : undefined}>
                          {c.key === "hang" && !dienThoai && cacDot.length > 0
                            ? <label className="hdb-lan__tich">{oTatCa}<span>{c.label}</span></label>
                            : c.label}
                          {luoi.keo(c.key)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {cacDot.map((dot) => {
                      const n = dot.ds.filter((id) => tich.has(id)).length;
                      const ca = n === dot.ds.length;
                      const gon = n === 0 && thuLai.has(dot.id);
                      const cuaDot = dot.ds.map((id) => dongHang.get(id)).filter((d): d is DongMua => !!d);
                      return (
                        <Fragment key={dot.id}>
                          <tr className="hdb-lan">
                            <td colSpan={cot.length}>
                              <div className="hdb-lan__dong">
                                <label className="hdb-lan__tich">
                                  <input type="checkbox" checked={ca} aria-label={`Cả đợt ${dot.seq} của ${dot.ma}`}
                                    ref={(o) => { if (o) o.indeterminate = !ca && n > 0; }}
                                    onChange={() => datDot([dot], !ca)} />
                                  <span>{dot.ma}</span>
                                </label>
                                <span className="lds-tag">{`Đợt ${dot.seq}`}</span>
                                {dot.ngay && <span className="lds-mu">{`nhận ${ngay(dot.ngay)}`}</span>}
                                {gon && (
                                  <>
                                    <span className="lds-mu">chưa đưa vào</span>
                                    <span className="lds-mu hdb-lan__so">{soVN(tongDong(cuaDot).tong)}</span>
                                  </>
                                )}
                              </div>
                            </td>
                          </tr>
                          {!gon && cuaDot.map((d) => hangDot(d, dot))}
                        </Fragment>
                      );
                    })}
                    {dongDichVu.map(hangDichVu)}
                  </tbody>
                </table>
              </CuonLuoi>
            </div>
          </>
        )}
        {daNap && (
          <div>
            <button type="button" className="kt-btn kt-btn--nho" onClick={themDichVu}
              title="Cước vận chuyển, gia công: không thuộc đợt giao nào, sinh nợ phải trả riêng">
              Thêm dòng dịch vụ
            </button>
          </div>
        )}
      </form>
    </NganPhai>
  );
}
