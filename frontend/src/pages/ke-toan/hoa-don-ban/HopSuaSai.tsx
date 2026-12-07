/** Ba hộp sửa sai ở ngăn chi tiết Hóa đơn bán (04/12/2026, mockup mục 1.4):
 *  - `KhungSuaChungTu`: điền hoặc sửa số hóa đơn, và sửa dòng khi chưa có phiếu thu trỏ vào chứng từ;
 *  - `HopThayThe`: hóa đơn thật sai thông tin và đã phát hành lại. Chọn thêm gốc cùng khách, dòng mới điền
 *    sẵn từ dòng các gốc, sửa được; ký hiệu, số, ngày hóa đơn mới;
 *  - `HopDieuChinh`: bảng dòng của gốc, mỗi dòng nhập số lượng ± hoặc tiền ±, diễn giải.
 *
 *  Tiền ở các hộp là số tạm, máy chủ chốt khi lưu. Lỗi 409 và 422 của máy chủ hiện nguyên câu ngay trong hộp. */
import { CircleAlert, Trash2 } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { ApiError, api, type HoaDonBan } from "../../../api/client";
import { ChonNgay } from "../../../components/ChonNgay";
import { soVN } from "../../../components/LuoiDs";
import { OGoDinhDang } from "../../../components/OGoDinhDang";
import { homNayVN } from "../../../utils/ky";
import { NHAN_TIEN, ngay, tien } from "../shared/dinhDang";
import { OF, idO, nhayToiLoi, type LoiForm } from "../shared/KhungFormPhieu";
import {
  chiChuSo, chuSoCoDau, dongDaDoi, dongDieuChinhMoi, dongSuaGuiDi, dongSuaKhacMoi, dongSuaTuDong,
  loiDieuChinh, loiDongSua, thanDieuChinh, tienDongSua, type DongDieuChinh, type DongSua,
} from "./dongChungTu";

const hienSo = (v: string) => (v === "" ? "" : (Number(v.replace(/\D/g, "")) || 0).toLocaleString("vi-VN"));
/** Số có dấu chấm nghìn, giữ dấu trừ đứng đầu ("-12.000"; mới gõ "-" thì hiện "-"). */
const hienSoDau = (v: string) => {
  const am = v.startsWith("-");
  const so = v.replace(/\D/g, "");
  return (am ? "-" : "") + (so === "" ? "" : Number(so).toLocaleString("vi-VN"));
};
/** Diễn giải là một đoạn tự xuống dòng khi dài, không phải nhiều dòng gõ tay. */
const khongXuongDong = (e: KeyboardEvent) => {
  if (e.key === "Enter") e.preventDefault();
};
/** Báo ngăn chi tiết "đang có phần dở" mỗi khi trạng thái dở đổi; rời hộp thì báo hết dở. */
function useBaoDo(dirty: boolean, onDo?: (v: boolean) => void) {
  useEffect(() => {
    onDo?.(dirty);
    return () => onDo?.(false);
  }, [dirty, onDo]);
}
const LOI_CAP ="Ký hiệu và số đi cùng nhau: điền đủ cả hai hoặc để trống cả hai.";
const tenCt = (h: Pick<HoaDonBan, "id" | "invoice_number">) => h.invoice_number || `Không số #${h.id}`;

/** Bảng dòng sửa được của Sửa dòng và Thay thế. */
function BangDongSua({ dong, setDong, thu, donCoThe }: {
  dong: DongSua[];
  setDong: (f: (cu: DongSua[]) => DongSua[]) => void;
  /** Đã bấm Lưu một lần: hiện lỗi từng dòng. */
  thu: boolean;
  donCoThe: [number, string | null][];
}) {
  const dem = useRef(0);
  const sua = (khoa: string, ph: Partial<DongSua>) => setDong((cu) => cu.map((d) => (d.khoa === khoa ? { ...d, ...ph } : d)));
  const bo = (khoa: string) => setDong((cu) => cu.filter((d) => d.khoa !== khoa));
  const them = () => {
    const [id, ma] = donCoThe[0] ?? [];
    if (id == null) return;
    dem.current += 1;
    setDong((cu) => [...cu, dongSuaKhacMoi(id, ma ?? null, dem.current)]);
  };
  const tongTruoc = dong.reduce((t, d) => t + tienDongSua(d).truoc, 0);
  const tongThue = dong.reduce((t, d) => t + tienDongSua(d).thue, 0);

  return (
    <>
      <div className="lds-bang hdb-bang">
        {/* Cột Nội dung không đặt bề rộng: ăn phần còn lại, tên dài thì xuống dòng. */}
        <table className="lds-g hdb-g hdb-g--sua" aria-label="Dòng hàng đang sửa" style={{ minWidth: 1056 }}>
          <colgroup>
            {[100, 148, 0, 100, 112, 68, 124, 136, 44].map((w, i) => <col key={i} style={w ? { width: w } : undefined} />)}
          </colgroup>
          <thead>
            <tr>
              <th>Đơn</th>
              <th>Lượt</th>
              <th>Nội dung</th>
              <th className="n">Số lượng</th>
              <th className="n">Đơn giá</th>
              <th className="n">VAT %</th>
              <th className="n">{NHAN_TIEN.truocThue}</th>
              <th className="n">{NHAN_TIEN.thue}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {dong.map((d) => {
              const t = tienDongSua(d);
              const loi = thu ? loiDongSua(d) : undefined;
              return (
                <tr key={d.khoa} className={loi ? "hdb-dong-loi" : undefined}>
                  <td><span className="lds-tag">{d.order_code ?? `#${d.order_id}`}</span></td>
                  {d.kind === "hang" ? (
                    <>
                      <td>{d.luot_ma && <span className="lds-tag">{d.luot_ma}</span>}</td>
                      <td className="hdb-ten">{d.mo_ta}</td>
                      <td className="n">
                        <OGoDinhDang id={idO(`dong-${d.khoa}`)} className="hdb-in n" inputMode="numeric" aria-label={`Số lượng ${d.mo_ta ?? ""} ${d.luot_ma ?? ""}`.trim()}
                          aria-invalid={loi ? true : undefined} value={hienSo(d.qty)}
                          onChange={(e) => sua(d.khoa, { qty: chiChuSo(e.target.value) })} />
                        {loi && <span className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loi}</span>}
                      </td>
                      <td className="n">
                        <OGoDinhDang className="hdb-in n" inputMode="numeric" aria-label={`Đơn giá ${d.mo_ta ?? ""} ${d.luot_ma ?? ""}`.trim()}
                          value={hienSo(d.don_gia)} onChange={(e) => sua(d.khoa, { don_gia: chiChuSo(e.target.value) })} />
                      </td>
                      <td className="n">{d.vat_pct}</td>
                    </>
                  ) : (
                    <>
                      <td><span className="lds-tag">Dòng khác</span></td>
                      <td>
                        <textarea id={idO(`dong-${d.khoa}`)} className="hdb-in hdb-khac__ten" rows={1} aria-label="Diễn giải dòng khác"
                          placeholder="Cước giao hàng, làm tròn…" maxLength={500} aria-invalid={loi ? true : undefined} value={d.dien_giai}
                          onKeyDown={khongXuongDong} onChange={(e) => sua(d.khoa, { dien_giai: e.target.value })} />
                        {loi && <span className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loi}</span>}
                      </td>
                      <td className="n" />
                      <td className="n" />
                      <td className="n">
                        <OGoDinhDang className="hdb-in n" inputMode="numeric" aria-label="VAT % của dòng khác" value={d.vat_pct}
                          onChange={(e) => sua(d.khoa, { vat_pct: chiChuSo(e.target.value) })} />
                      </td>
                    </>
                  )}
                  <td className="n">
                    {d.kind === "khac" ? (
                      <OGoDinhDang className="hdb-in n" inputMode="numeric" aria-label="Số tiền trước thuế của dòng khác"
                        value={hienSo(d.tien)} onChange={(e) => sua(d.khoa, { tien: chiChuSo(e.target.value) })} />
                    ) : soVN(t.truoc)}
                  </td>
                  <td className="n">{soVN(t.thue)}</td>
                  <td>
                    <button type="button" className="kt-ic" aria-label="Bỏ dòng" title="Bỏ dòng này" onClick={() => bo(d.khoa)}>
                      <Trash2 size={15} aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              );
            })}
            <tr className="lds-cong">
              <td colSpan={6}>Cả chứng từ</td>
              <td className="n">{soVN(tongTruoc)}</td>
              <td className="n">{soVN(tongThue)}</td>
              <td />
            </tr>
          </tbody>
        </table>
      </div>
      <div className="hdb-them">
        <button type="button" className="kt-btn kt-btn--nho" onClick={them} disabled={donCoThe.length === 0}>Thêm dòng khác</button>
        <span className="lds-mu">{`${NHAN_TIEN.tong} ${tien(tongTruoc + tongThue)}, số tạm.`}</span>
      </div>
    </>
  );
}

const donCuaDong = (dong: DongSua[]): [number, string | null][] => {
  const ra = new Map<number, string | null>();
  for (const d of dong) ra.set(d.order_id, d.order_code);
  return [...ra.entries()];
};

/** Điền hoặc sửa số hóa đơn của CHÍNH chứng từ này; sửa được dòng khi chưa có phiếu thu trỏ vào. */
export function KhungSuaChungTu({ hd, token, choSuaDong, onXong, onDong, onDo }: {
  hd: HoaDonBan;
  token: string;
  /** Chưa có phiếu thu trỏ vào, chứng từ còn hiệu lực và không phải điều chỉnh. */
  choSuaDong: boolean;
  onXong: (r: HoaDonBan) => void;
  onDong: () => void;
  /** Báo ngăn chi tiết: đang có phần sửa dở (Esc hay đóng ngăn phải hỏi lại). */
  onDo?: (v: boolean) => void;
}) {
  const [kyHieu, setKyHieu] = useState(hd.invoice_symbol ?? "");
  const [so, setSo] = useState(hd.invoice_number ?? "");
  const [ngayHd, setNgayHd] = useState(hd.invoice_date ?? "");
  const [ghiChu, setGhiChu] = useState(hd.ghi_chu ?? "");
  const [dong, setDong] = useState<DongSua[]>(() => hd.lines.map((l) => dongSuaTuDong(l, null)));
  const [thu, setThu] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [dang, setDang] = useState(false);
  const idForm = useId();
  const doiDong = choSuaDong && dongDaDoi(dong, hd.lines);
  const loiCap = !!kyHieu.trim() !== !!so.trim() ? LOI_CAP : undefined;
  useBaoDo(
    doiDong || kyHieu !== (hd.invoice_symbol ?? "") || so !== (hd.invoice_number ?? "")
      || ngayHd !== (hd.invoice_date ?? "") || ghiChu !== (hd.ghi_chu ?? ""),
    onDo,
  );

  async function luu(e?: FormEvent) {
    e?.preventDefault();
    setThu(true);
    const k = kyHieu.trim();
    const s = so.trim();
    // Lỗi gom theo ô, con trỏ nhảy tới ô sai đầu tiên (dòng hàng trước, rồi ô số hóa đơn).
    const loiO: LoiForm = {};
    if (doiDong) for (const d of dong) { const l = loiDongSua(d); if (l) loiO[`dong-${d.khoa}`] = l; }
    if (loiCap) loiO["hdb-sua-so"] = loiCap;
    if (Object.keys(loiO).length > 0) {
      setLoi(null);
      nhayToiLoi(loiO, [...dong.map((d) => `dong-${d.khoa}`), "hdb-sua-so"]);
      return;
    }
    if (doiDong && dong.length === 0) {
      setLoi("Chứng từ phải còn ít nhất một dòng.");
      return;
    }
    setDang(true);
    setLoi(null);
    try {
      onXong(await api.hoaDonBan.sua(token, hd.id, {
        invoice_symbol: k || null,
        invoice_number: s || null,
        invoice_date: ngayHd || null,
        ghi_chu: ghiChu.trim() || null,
        ...(doiDong ? { lines: dong.map(dongSuaGuiDi) } : {}),
      }));
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : "Không lưu được chứng từ.");
    } finally {
      setDang(false);
    }
  }

  return (
    <form id={idForm} className="kt-khung" aria-label="Sửa chứng từ" noValidate onSubmit={(e) => void luu(e)}>
      <h3>{choSuaDong ? "Sửa chứng từ" : hd.invoice_number ? "Sửa số hóa đơn" : "Điền số hóa đơn"}</h3>
      <p className="kt-ghi">
        {choSuaDong
          ? "Sửa số hóa đơn, ghi chú và các dòng hàng khi chưa có phiếu thu nào trỏ vào chứng từ. Số hóa đơn chỉ điền cho chính chứng từ này và không đổi hạn trả."
          : "Đã có phiếu thu trỏ vào chứng từ nên chỉ sửa được số hóa đơn và ghi chú. Số hóa đơn chỉ điền cho chính chứng từ này và không đổi hạn trả."}
      </p>
      <div className="hdb-luoi-o">
        <OF khoa="hdb-sua-kyhieu" nhan="Ký hiệu hóa đơn">
          <input id="pcf-hdb-sua-kyhieu" type="text" value={kyHieu} onChange={(e) => setKyHieu(e.target.value)} maxLength={64} />
        </OF>
        <OF khoa="hdb-sua-so" nhan="Số hóa đơn" loi={thu ? loiCap : undefined}>
          <input id="pcf-hdb-sua-so" type="text" value={so} onChange={(e) => setSo(e.target.value)} maxLength={64}
            aria-invalid={thu && loiCap ? true : undefined} />
        </OF>
        <OF khoa="hdb-sua-ngay" nhan="Ngày hóa đơn" ngay>
          <ChonNgay id="pcf-hdb-sua-ngay" aria-label="Ngày hóa đơn" max={homNayVN()} value={ngayHd} onChange={setNgayHd} />
        </OF>
      </div>
      <OF khoa="hdb-sua-ghichu" nhan="Ghi chú" rong>
        <input id="pcf-hdb-sua-ghichu" type="text" value={ghiChu} onChange={(e) => setGhiChu(e.target.value)} maxLength={2000} />
      </OF>
      {choSuaDong && <BangDongSua dong={dong} setDong={setDong} thu={thu} donCoThe={donCuaDong(dong)} />}
      {loi && <p className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loi}</p>}
      <div className="kt-khung__nut">
        <button type="button" className="kt-btn kt-btn--tron" onClick={onDong}>Đóng</button>
        <button type="submit" className="kt-btn kt-btn--chinh" disabled={dang}>
          {dang ? "Đang lưu…" : "Lưu"}
        </button>
      </div>
    </form>
  );
}

/** Thay thế: chứng từ mới thay cho chứng từ này và các gốc cùng khách đã tích thêm. */
export function HopThayThe({ hd, token, onXong, onDong, onDo }: {
  hd: HoaDonBan;
  token: string;
  onXong: (r: HoaDonBan) => void;
  onDong: () => void;
  onDo?: (v: boolean) => void;
}) {
  const [ngayCt, setNgayCt] = useState(() => homNayVN());
  const [kyHieu, setKyHieu] = useState("");
  const [so, setSo] = useState("");
  const [ngayHd, setNgayHd] = useState("");
  const [ghiChu, setGhiChu] = useState("");
  const [dong, setDong] = useState<DongSua[]>(() => hd.lines.map((l) => dongSuaTuDong(l, hd.id)));
  const [ungVien, setUngVien] = useState<HoaDonBan[]>([]);
  const [tich, setTich] = useState<Set<number>>(new Set());
  const [dangNap, setDangNap] = useState<number | null>(null);
  const [thu, setThu] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [dang, setDang] = useState(false);

  // Các gốc khác còn hiệu lực của cùng khách.
  useEffect(() => {
    let conHieuLuc = true;
    api.hoaDonBan.danhSach(token, { customer_id: hd.customer_id, trang_thai: "issued", size: 100 })
      .then((r) => conHieuLuc && setUngVien(r.items.filter((h) => h.id !== hd.id && h.loai !== "dieu_chinh")))
      .catch(() => conHieuLuc && setUngVien([]));
    return () => {
      conHieuLuc = false;
    };
  }, [token, hd.customer_id, hd.id]);

  async function bamGoc(h: HoaDonBan) {
    if (tich.has(h.id)) {
      setTich((cu) => {
        const m = new Set(cu);
        m.delete(h.id);
        return m;
      });
      setDong((cu) => cu.filter((d) => d.nguon !== h.id));
      return;
    }
    setDangNap(h.id);
    setLoi(null);
    try {
      const ct = await api.hoaDonBan.chiTiet(token, h.id);
      setTich((cu) => new Set(cu).add(h.id));
      setDong((cu) => [...cu, ...ct.lines.map((l) => dongSuaTuDong(l, h.id))]);
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : "Không tải được chứng từ gốc.");
    } finally {
      setDangNap(null);
    }
  }

  const coKy = !!kyHieu.trim();
  const coSo = !!so.trim();
  const loiCap = coKy !== coSo ? LOI_CAP : undefined;
  const loiNgay = !ngayCt ? "Chọn ngày chứng từ." : ngayCt > homNayVN() ? "Ngày chứng từ không được sau hôm nay." : undefined;
  const gocIds = useMemo(() => [hd.id, ...tich], [hd.id, tich]);
  const idForm = useId();
  useBaoDo(
    tich.size > 0 || !!kyHieu || !!so || !!ngayHd || !!ghiChu || dongDaDoi(dong, hd.lines),
    onDo,
  );

  async function luu(e?: FormEvent) {
    e?.preventDefault();
    setThu(true);
    setLoi(null);
    // Lỗi gom theo ô, con trỏ nhảy tới ô sai đầu tiên theo thứ tự trên hộp: dòng, ngày chứng từ, ký hiệu.
    const loiO: LoiForm = {};
    for (const d of dong) { const l = loiDongSua(d); if (l) loiO[`dong-${d.khoa}`] = l; }
    if (loiNgay) loiO["hdb-tt-ngayct"] = loiNgay;
    if (loiCap) loiO["hdb-tt-kyhieu"] = loiCap;
    if (Object.keys(loiO).length > 0) {
      nhayToiLoi(loiO, [...dong.map((d) => `dong-${d.khoa}`), "hdb-tt-ngayct", "hdb-tt-kyhieu"]);
      return;
    }
    if (dong.length === 0) {
      setLoi("Chứng từ thay thế phải có ít nhất một dòng.");
      return;
    }
    setDang(true);
    try {
      onXong(await api.hoaDonBan.thayThe(token, {
        goc_ids: gocIds,
        ngay_chung_tu: ngayCt,
        invoice_symbol: so.trim() ? kyHieu.trim() : null,
        invoice_number: so.trim() || null,
        invoice_date: ngayHd || null,
        ghi_chu: ghiChu.trim() || null,
        lines: dong.map(dongSuaGuiDi),
      }));
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : "Không ghi được chứng từ thay thế.");
    } finally {
      setDang(false);
    }
  }

  return (
    <form id={idForm} className="kt-khung" aria-label="Thay thế chứng từ" noValidate onSubmit={(e) => void luu(e)}>
      <h3>Thay thế chứng từ</h3>
      <p className="kt-ghi">
        Dùng khi hóa đơn thật sai thông tin và đã phát hành lại. Chứng từ cũ thôi tính nợ nhưng vẫn xem lại được. Ghi nhầm trong phần mềm thì dùng Hủy chứng từ.
      </p>
      <div className="hdb-khoi">
        <h4>Chứng từ được thay</h4>
        <div className="lds-bang hdb-bang">
          <table className="lds-g hdb-g hdb-g--cu" aria-label="Chứng từ được thay">
            <thead>
              <tr><th>Chứng từ</th><th>Ngày chứng từ</th><th>Đơn</th><th className="n">{NHAN_TIEN.tong}</th></tr>
            </thead>
            <tbody>
              {[hd, ...ungVien].map((h) => (
                <tr key={h.id}>
                  <td>
                    <label className="hdb-lan__tich">
                      <input type="checkbox" checked={h.id === hd.id || tich.has(h.id)} disabled={h.id === hd.id || dangNap === h.id}
                        onChange={() => void bamGoc(h)}
                        aria-label={h.id === hd.id ? `Chứng từ đang thay ${tenCt(h)}` : `Thay thêm chứng từ ${tenCt(h)}`} />
                      <span>{tenCt(h)}</span>
                    </label>
                  </td>
                  <td>{ngay(h.ngay_chung_tu)}</td>
                  <td className="hdb-cu__don">{h.don_hang.map((m) => <span key={m}>{m}</span>)}</td>
                  <td className="n">{soVN(h.amount_vnd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {ungVien.length > 0 && <p className="lds-mu">Hóa đơn thật mới gộp nhiều chứng từ cũ thì tích thêm.</p>}
      </div>
      <h4 className="hdb-tieu-muc">Dòng của chứng từ mới</h4>
      <BangDongSua dong={dong} setDong={setDong} thu={thu} donCoThe={donCuaDong(dong)} />
      <div className="hdb-luoi-o">
        <OF khoa="hdb-tt-ngayct" nhan="Ngày chứng từ" batBuoc ngay loi={loiNgay}>
          <ChonNgay id="pcf-hdb-tt-ngayct" aria-label="Ngày chứng từ" max={homNayVN()} value={ngayCt} onChange={setNgayCt} required />
        </OF>
        <OF khoa="hdb-tt-kyhieu" nhan="Ký hiệu hóa đơn mới (để trống được)" loi={thu ? loiCap : undefined}>
          <input id="pcf-hdb-tt-kyhieu" type="text" maxLength={64} value={kyHieu} onChange={(e) => setKyHieu(e.target.value)} />
        </OF>
        <OF khoa="hdb-tt-so" nhan="Số hóa đơn mới (để trống được)">
          <input id="pcf-hdb-tt-so" type="text" maxLength={64} value={so} onChange={(e) => setSo(e.target.value)} />
        </OF>
        <OF khoa="hdb-tt-ngayhd" nhan="Ngày hóa đơn mới (để trống được)" ngay>
          <ChonNgay id="pcf-hdb-tt-ngayhd" aria-label="Ngày hóa đơn mới" max={homNayVN()} value={ngayHd} onChange={setNgayHd} />
        </OF>
      </div>
      <OF khoa="hdb-tt-ghichu" nhan="Ghi chú" rong>
        <input id="pcf-hdb-tt-ghichu" type="text" maxLength={2000} placeholder="Không bắt buộc" value={ghiChu}
          onChange={(e) => setGhiChu(e.target.value)} />
      </OF>
      {loi && <p className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loi}</p>}
      <div className="kt-khung__nut">
        <button type="button" className="kt-btn kt-btn--tron" onClick={onDong}>Đóng</button>
        <button type="submit" className="kt-btn kt-btn--chinh" disabled={dang}>
          {dang ? "Đang ghi…" : "Ghi chứng từ thay thế"}
        </button>
      </div>
    </form>
  );
}

/** Điều chỉnh: bảng dòng của gốc, mỗi dòng nhập số lượng ± hoặc tiền ±, kèm diễn giải. */
export function HopDieuChinh({ hd, token, onXong, onDong, onDo }: {
  hd: HoaDonBan;
  token: string;
  onXong: (r: HoaDonBan) => void;
  onDong: () => void;
  onDo?: (v: boolean) => void;
}) {
  const [dong, setDong] = useState<DongDieuChinh[]>(() => hd.lines.map(dongDieuChinhMoi));
  const [ngayCt, setNgayCt] = useState(() => homNayVN());
  const [kyHieu, setKyHieu] = useState("");
  const [so, setSo] = useState("");
  const [ngayHd, setNgayHd] = useState("");
  const [ghiChu, setGhiChu] = useState("");
  const [thu, setThu] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const [dang, setDang] = useState(false);

  const sua = (id: number, ph: Partial<DongDieuChinh>) =>
    setDong((cu) => cu.map((d) => (d.goc.id === id ? { ...d, ...ph } : d)));
  const coKy = !!kyHieu.trim();
  const coSo = !!so.trim();
  const loiCap = coKy !== coSo ? LOI_CAP : undefined;
  const loiNgay = !ngayCt ? "Chọn ngày chứng từ." : ngayCt > homNayVN() ? "Ngày chứng từ không được sau hôm nay." : undefined;
  const soDongNhap = dong.filter((d) => d.qty.trim() !== "" || d.tien.trim() !== "").length;

  const idForm = useId();
  useBaoDo(soDongNhap > 0 || !!kyHieu || !!so || !!ngayHd || !!ghiChu, onDo);
  /** Khoá ô sai của một dòng: ô số lượng nếu dòng nhập số lượng, ngược lại ô tiền. */
  const khoaDong = (d: DongDieuChinh) => (d.qty.trim() !== "" ? `dc-q-${d.goc.id}` : `dc-t-${d.goc.id}`);

  async function luu(e?: FormEvent) {
    e?.preventDefault();
    setThu(true);
    setLoi(null);
    // Lỗi gom theo ô, con trỏ nhảy tới ô sai đầu tiên theo thứ tự trên hộp: dòng, ngày chứng từ, ký hiệu.
    const loiO: LoiForm = {};
    for (const d of dong) { const l = loiDieuChinh(d); if (l) loiO[khoaDong(d)] = l; }
    if (loiNgay) loiO["hdb-dc-ngayct"] = loiNgay;
    if (loiCap) loiO["hdb-dc-kyhieu"] = loiCap;
    if (Object.keys(loiO).length > 0) {
      nhayToiLoi(loiO, [...dong.map(khoaDong), "hdb-dc-ngayct", "hdb-dc-kyhieu"]);
      return;
    }
    if (soDongNhap === 0) {
      setLoi("Nhập số lượng hoặc tiền điều chỉnh ở ít nhất một dòng.");
      return;
    }
    setDang(true);
    try {
      onXong(await api.hoaDonBan.dieuChinh(token, thanDieuChinh(dong, {
        ngay_chung_tu: ngayCt,
        invoice_symbol: so.trim() ? kyHieu.trim() : null,
        invoice_number: so.trim() || null,
        invoice_date: ngayHd || null,
        ghi_chu: ghiChu.trim() || null,
      })));
    } catch (e) {
      setLoi(e instanceof ApiError ? e.message : "Không ghi được chứng từ điều chỉnh.");
    } finally {
      setDang(false);
    }
  }

  return (
    <form id={idForm} className="kt-khung" aria-label="Điều chỉnh chứng từ" noValidate onSubmit={(e) => void luu(e)}>
      <h3>Điều chỉnh chứng từ</h3>
      <p className="kt-ghi">
        Dùng khi hóa đơn thật sai số lượng hay đơn giá, hoặc khách trả hàng hay được giảm giá. Chứng từ gốc vẫn giữ nguyên. Mỗi dòng nhập số lượng hoặc tiền trước thuế, trừ thì gõ dấu trừ phía trước.
      </p>
      <div className="lds-bang hdb-bang">
        <table className="lds-g hdb-g hdb-g--sua" aria-label="Dòng điều chỉnh" style={{ minWidth: 988 }}>
          <colgroup>
            {[104, 0, 104, 140, 110, 150, 180].map((w, i) => <col key={i} style={w ? { width: w } : undefined} />)}
          </colgroup>
          <thead>
            <tr>
              <th>Đơn</th>
              <th>Nội dung</th>
              <th className="n">Số lượng gốc</th>
              <th className="n">{`${NHAN_TIEN.truocThue} gốc`}</th>
              <th className="n">Số lượng ±</th>
              <th className="n">{`${NHAN_TIEN.truocThue} ±`}</th>
              <th>Diễn giải</th>
            </tr>
          </thead>
          <tbody>
            {dong.map((d) => {
              const g = d.goc;
              const ten = (g.kind === "khac" ? g.dien_giai : g.mo_ta_hang) ?? `dòng ${g.id}`;
              const loiD = thu ? loiDieuChinh(d) : undefined;
              return (
                <tr key={g.id} className={loiD ? "hdb-dong-loi" : undefined}>
                  <td><span className="lds-tag">{g.order_code ?? `#${g.order_id}`}</span></td>
                  <td className="hdb-ten">
                    {g.kind === "khac" && <><span className="lds-tag">Dòng khác</span>{" "}</>}
                    {ten}
                    {g.luot_ma && <span className="hdb-the-dong"><span className="lds-tag">{g.luot_ma}</span></span>}
                  </td>
                  <td className="n">{g.qty != null ? soVN(g.qty) : ""}</td>
                  <td className="n">{soVN(g.tien_truoc_thue)}</td>
                  <td className="n">
                    <OGoDinhDang id={idO(`dc-q-${g.id}`)} className="hdb-in n" inputMode="text" aria-label={`Số lượng điều chỉnh ${ten}`}
                      disabled={g.kind === "khac" || d.tien.trim() !== ""}
                      aria-invalid={loiD && d.qty.trim() !== "" ? true : undefined}
                      value={hienSoDau(d.qty)} onChange={(e) => sua(g.id, { qty: chuSoCoDau(e.target.value) })} />
                  </td>
                  <td className="n">
                    <OGoDinhDang id={idO(`dc-t-${g.id}`)} className="hdb-in n" inputMode="text" aria-label={`Tiền điều chỉnh ${ten}`}
                      disabled={d.qty.trim() !== ""}
                      aria-invalid={loiD && d.tien.trim() !== "" ? true : undefined}
                      value={hienSoDau(d.tien)} onChange={(e) => sua(g.id, { tien: chuSoCoDau(e.target.value) })} />
                    {loiD && <span className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loiD}</span>}
                  </td>
                  <td>
                    <textarea className="hdb-in hdb-khac__ten" rows={1} aria-label={`Diễn giải điều chỉnh ${ten}`} maxLength={500}
                      placeholder="Không bắt buộc" value={d.dien_giai} onKeyDown={khongXuongDong}
                      onChange={(e) => sua(g.id, { dien_giai: e.target.value })} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="hdb-luoi-o">
        <OF khoa="hdb-dc-ngayct" nhan="Ngày chứng từ" batBuoc ngay loi={loiNgay}>
          <ChonNgay id="pcf-hdb-dc-ngayct" aria-label="Ngày chứng từ" max={homNayVN()} value={ngayCt} onChange={setNgayCt} required />
        </OF>
        <OF khoa="hdb-dc-kyhieu" nhan="Ký hiệu hóa đơn điều chỉnh (để trống được)" loi={thu ? loiCap : undefined}>
          <input id="pcf-hdb-dc-kyhieu" type="text" maxLength={64} value={kyHieu} onChange={(e) => setKyHieu(e.target.value)} />
        </OF>
        <OF khoa="hdb-dc-so" nhan="Số hóa đơn điều chỉnh (để trống được)">
          <input id="pcf-hdb-dc-so" type="text" maxLength={64} value={so} onChange={(e) => setSo(e.target.value)} />
        </OF>
        <OF khoa="hdb-dc-ngayhd" nhan="Ngày hóa đơn điều chỉnh (để trống được)" ngay>
          <ChonNgay id="pcf-hdb-dc-ngayhd" aria-label="Ngày hóa đơn điều chỉnh" max={homNayVN()} value={ngayHd} onChange={setNgayHd} />
        </OF>
      </div>
      <OF khoa="hdb-dc-ghichu" nhan="Ghi chú" rong>
        <input id="pcf-hdb-dc-ghichu" type="text" maxLength={2000} placeholder="Không bắt buộc" value={ghiChu}
          onChange={(e) => setGhiChu(e.target.value)} />
      </OF>
      {loi && <p className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loi}</p>}
      <div className="kt-khung__nut">
        <button type="button" className="kt-btn kt-btn--tron" onClick={onDong}>Đóng</button>
        <button type="submit" className="kt-btn kt-btn--chinh" disabled={dang}>
          {dang ? "Đang ghi…" : "Ghi chứng từ điều chỉnh"}
        </button>
      </div>
    </form>
  );
}
