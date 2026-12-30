/** Ngăn GHI chứng từ bán — phương án A "một màn" (07/12/2026, chủ dự án chọn).
 *
 *  Chọn khách là có ngay bảng hàng của mọi lượt đã nhận còn phần chưa ghi, mọi lượt tích sẵn. Mỗi lượt một
 *  dòng đầu nhóm; bỏ tích thì hàng của lượt thu lại và không vào chứng từ (số đã sửa vẫn giữ để tích lại).
 *  Cột phải: tổng tiền, ngày chứng từ, ký hiệu, số, ngày hóa đơn (để trống được), ghi chú.
 *
 *  Tiền ở màn này là số tạm; máy chủ chốt khi lưu. Lỗi 409 và 422 của máy chủ hiện nguyên câu ở chân ngăn. */
import { CircleAlert } from "lucide-react";
import { Fragment, useEffect, useId, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";

import { ApiError, api, type HoaDonBan, type HoaDonBanLuot } from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { ChonNgay } from "../../../components/ChonNgay";
import { OChonKhach, type KhachDaChon } from "../../../components/ChonKhachHang";
import { OGoDinhDang } from "../../../components/OGoDinhDang";
import { CuonLuoi, rongLuoi, soVN, useCauHinhLuoi } from "../../../components/LuoiDs";
import { useLaDienThoai } from "../../../utils/dienThoai";
import { homNayVN } from "../../../utils/ky";
import { NHAN_TIEN, ngay } from "../shared/dinhDang";
import { OF, idO, nhayToiLoi, type LoiForm } from "../shared/KhungFormPhieu";
import { NganPhai } from "../shared/NganPhai";
import { ChanTong, Loi, NutDong, TheTong } from "../shared/ghiHoaDon";
import {
  COT_HANG, dongGuiDi, dongKhacMoi, dongTuGoiY, khoaLuot, loiDong, soTuChu, tienDong, tongTheoDon, type DongGhi,
} from "./dongGhi";

/** Chuỗi chữ số gõ vào → hiện có dấu chấm nghìn. */
const hienSo = (v: string) => (v === "" ? "" : soTuChu(v).toLocaleString("vi-VN"));
const chiSo = (v: string) => v.replace(/\D/g, "");
const khoaCua = (l: HoaDonBanLuot) => khoaLuot(l.kind_luot, l.luot_id);

export function NganGhi({
  khachSan, donSan, phieuGiaoHangId, dauPhieu, nutTra, onDong, onDaGhi,
}: {
  /** Mở từ hàng chờ: khách chọn sẵn. */
  khachSan?: KhachDaChon | null;
  /** Mở từ việc được giao: lúc đầu chỉ tích lượt của đơn này. */
  donSan?: number;
  /** Mở từ phiếu giao hàng: lúc đầu chỉ tích các lượt của phiếu này. */
  phieuGiaoHangId?: number;
  /** Dải việc đầu ngăn và nút trả việc ở chân. */
  dauPhieu?: ReactNode;
  nutTra?: ReactNode;
  onDong: () => void;
  onDaGhi: (hd: HoaDonBan) => void;
}) {
  const { token } = useAuth();
  const [khach, setKhach] = useState<KhachDaChon | null>(khachSan ?? null);
  const [luot, setLuot] = useState<HoaDonBanLuot[] | null>(null);
  const [loiLuot, setLoiLuot] = useState<string | null>(null);
  /** Lượt người ghi bỏ tích. Rỗng = đưa mọi lượt vào chứng từ. */
  const [boTich, setBoTich] = useState<Set<string>>(new Set());
  const [dong, setDong] = useState<DongGhi[]>([]);
  const [ngayCt, setNgayCt] = useState(() => homNayVN());
  const [kyHieu, setKyHieu] = useState("");
  const [soHd, setSoHd] = useState("");
  const [ngayHd, setNgayHd] = useState("");
  const [ghiChu, setGhiChu] = useState("");
  const [thu, setThu] = useState(false);
  const [loiMayChu, setLoiMayChu] = useState<string | null>(null);
  const [dangGhi, setDangGhi] = useState(false);
  /** Người ghi đã tự sửa gì chưa: chỉ khi đó đóng ngăn mới hỏi. */
  const [daSua, setDaSua] = useState(false);
  const demKhac = useRef(0);
  const daTichTheoDon = useRef(false);
  const luoi = useCauHinhLuoi("ke-toan-hdb-ghi");
  const dienThoai = useLaDienThoai();
  const cot = luoi.rongHien(COT_HANG);
  const idForm = useId();

  // Nạp lượt của khách mỗi khi đổi khách.
  const khachId = khach?.id ?? null;
  useEffect(() => {
    if (!token || khachId == null) {
      setLuot(null);
      return;
    }
    let conHieuLuc = true;
    setLuot(null);
    setLoiLuot(null);
    api.hoaDonBan.luotChuaGhi(token, khachId, phieuGiaoHangId)
      .then((ds) => {
        if (!conHieuLuc) return;
        // Lượt của phiếu giao hàng hiện số phiếu thay cho mã lượt.
        const r = ds.map((l) => (l.phieu_giao_hang_ma ? { ...l, ma: l.phieu_giao_hang_ma } : l));
        setLuot(r);
        if ((donSan != null || phieuGiaoHangId != null) && !daTichTheoDon.current) {
          daTichTheoDon.current = true;
          const giu = (l: HoaDonBanLuot) => (phieuGiaoHangId != null ? !!l.cua_phieu : l.order_id === donSan);
          setBoTich(new Set(r.filter((l) => !giu(l)).map(khoaCua)));
        }
        // Nạp lại (đổi phiên đăng nhập) không được đè số người ghi đã sửa. Đổi khách thì `dong` đã rỗng.
        setDong((cu) => [
          ...r.flatMap((l) => l.dong.map((d) => {
            const moi = dongTuGoiY(l, d);
            const daCo = cu.find((c) => c.khoa === moi.khoa);
            return daCo ? { ...moi, qty: daCo.qty, don_gia: daCo.don_gia } : moi;
          })),
          ...cu.filter((c) => c.kind === "khac"),
        ]);
      })
      .catch((e) => conHieuLuc && setLoiLuot(e instanceof ApiError ? e.message : "Không tải được các lượt chưa ghi."));
    return () => {
      conHieuLuc = false;
    };
  }, [token, khachId, donSan, phieuGiaoHangId]);

  const theoDon = useMemo(() => {
    const ra = new Map<number, { ma: string; ds: HoaDonBanLuot[] }>();
    for (const l of luot ?? []) {
      const x = ra.get(l.order_id) ?? { ma: l.order_code ?? `#${l.order_id}`, ds: [] };
      x.ds.push(l);
      ra.set(l.order_id, x);
    }
    return [...ra.entries()];
  }, [luot]);

  const luotDaTich = theoDon.flatMap(([, nhom]) => nhom.ds).filter((l) => !boTich.has(khoaCua(l)));
  const donTich = [...new Map(luotDaTich.map((l) => [l.order_id, l.order_code ?? `#${l.order_id}`])).entries()];
  const dongCuaLuot = (l: HoaDonBanLuot) =>
    dong.filter((d) => d.kind === "hang" && d.kind_luot === l.kind_luot && d.luot_id === l.luot_id);
  const dongKhac = dong.filter((d) => d.kind === "khac" && donTich.some(([id]) => id === d.order_id));
  const khoaMoiLuot = (luot ?? []).map(khoaCua);
  const tichHetLuot = luotDaTich.length === khoaMoiLuot.length;
  const oTatCa = (
    <input type="checkbox" aria-label="Tích tất cả lượt" checked={tichHetLuot}
      ref={(o) => { if (o) o.indeterminate = !tichHetLuot && luotDaTich.length > 0; }}
      onChange={() => datTich(khoaMoiLuot, !tichHetLuot)} />
  );
  /** Những dòng sẽ ghi, đúng thứ tự đang thấy trên màn. */
  const dongGhiVao = [...luotDaTich.flatMap(dongCuaLuot), ...dongKhac];

  const doiKhach = (k: KhachDaChon) => {
    if (k.id === khachId) return;
    setKhach(k);
    setBoTich(new Set());
    setDong([]);
    setLoiMayChu(null);
    setThu(false);
    setDaSua(false);
  };
  const datTich = (khoa: string[], tich: boolean) => {
    setDaSua(true);
    setBoTich((cu) => {
      const moi = new Set(cu);
      for (const k of khoa) {
        if (tich) moi.delete(k);
        else moi.add(k);
      }
      return moi;
    });
  };
  const sua = (khoa: string, ph: Partial<DongGhi>) => {
    setDaSua(true);
    setDong((cu) => cu.map((d) => (d.khoa === khoa ? { ...d, ...ph } : d)));
  };
  const boDong = (khoa: string) => {
    setDaSua(true);
    setDong((cu) => cu.filter((d) => d.khoa !== khoa));
  };
  function themKhac() {
    const [id, ma] = donTich[0] ?? [];
    if (id == null) return;
    demKhac.current += 1;
    setDaSua(true);
    setDong((cu) => [...cu, dongKhacMoi(id, ma ?? null, demKhac.current)]);
  }
  const datO = (dat: (v: string) => void) => (v: string) => {
    setDaSua(true);
    dat(v);
  };

  const loiTheoDong = (d: DongGhi) => (thu || d.kind === "hang" ? loiDong(d) : undefined);
  const coKy = !!kyHieu.trim();
  const coSo = !!soHd.trim();
  const loiCap = coKy !== coSo ? "Ký hiệu và số đi cùng nhau: điền đủ cả hai hoặc để trống cả hai." : undefined;
  const loiNgay = !ngayCt ? "Chọn ngày chứng từ." : ngayCt > homNayVN() ? "Ngày chứng từ không được sau hôm nay." : undefined;
  const tongDon = tongTheoDon(dongGhiVao);
  const tongTruoc = tongDon.reduce((t, x) => t + x.truoc, 0);
  const tongThue = tongDon.reduce((t, x) => t + x.thue, 0);
  const tong = tongTruoc + tongThue;

  async function ghi(e?: FormEvent) {
    e?.preventDefault();
    setThu(true);
    setLoiMayChu(null);
    if (!token || !khach || dongGhiVao.length === 0) return;
    // Lỗi gom theo ô, con trỏ nhảy tới ô sai đầu tiên theo thứ tự trên màn: dòng hàng, ngày chứng từ, ký hiệu.
    const loiO: LoiForm = {};
    for (const d of dongGhiVao) { const l = loiDong(d); if (l) loiO[`dong-${d.khoa}`] = l; }
    if (loiNgay) loiO["hdb-ngayct"] = loiNgay;
    if (loiCap) loiO["hdb-kyhieu"] = loiCap;
    if (Object.keys(loiO).length > 0) {
      nhayToiLoi(loiO, [...dongGhiVao.map((d) => `dong-${d.khoa}`), "hdb-ngayct", "hdb-kyhieu"]);
      return;
    }
    setDangGhi(true);
    try {
      const hd = await api.hoaDonBan.tao(token, {
        customer_id: khach.id,
        ngay_chung_tu: ngayCt,
        invoice_symbol: kyHieu.trim() || null,
        invoice_number: soHd.trim() || null,
        invoice_date: ngayHd || null,
        ghi_chu: ghiChu.trim() || null,
        lines: dongGhiVao.map(dongGuiDi),
      });
      onDaGhi(hd);
    } catch (e) {
      setLoiMayChu(e instanceof ApiError ? e.message : "Không ghi được chứng từ bán.");
    } finally {
      setDangGhi(false);
    }
  }

  const coBang = !!luot && luot.length > 0;

  const hangDong = (d: DongGhi) => {
    const t = tienDong(d);
    const loi = loiTheoDong(d);
    if (d.kind === "hang") {
      const ten = `${d.mo_ta ?? ""} ${d.luot_ma}`;
      return (
        <tr key={d.khoa}>
          <td>{d.mo_ta}</td>
          <td className="n">
            <OGoDinhDang id={idO(`dong-${d.khoa}`)} className="hdb-in n" inputMode="numeric" aria-label={`Số lượng ${ten}`}
              form={idForm} aria-invalid={loi ? true : undefined} value={hienSo(d.qty)}
              onChange={(e) => sua(d.khoa, { qty: chiSo(e.target.value) })} />
            {loi && <Loi chu={loi} />}
          </td>
          <td className="n">
            <OGoDinhDang className="hdb-in n" inputMode="numeric" aria-label={`Đơn giá ${ten}`} form={idForm}
              value={hienSo(d.don_gia)} onChange={(e) => sua(d.khoa, { don_gia: chiSo(e.target.value) })} />
          </td>
          <td className="n">{d.goc?.vat_pct ?? 0}</td>
          <td className="n">{soVN(t.tong)}</td>
        </tr>
      );
    }
    return (
      <tr key={d.khoa}>
        <td>
          <div className="hdb-khac">
            {donTich.length > 1 && (
              <select className="hdb-in hdb-khac__don" aria-label="Đơn của dòng khác" value={d.order_id}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  sua(d.khoa, { order_id: id, order_code: donTich.find(([o]) => o === id)?.[1] ?? null });
                }}>
                {donTich.map(([id, ma]) => <option key={id} value={id}>{ma}</option>)}
              </select>
            )}
            <textarea id={idO(`dong-${d.khoa}`)} className="hdb-in hdb-khac__ten" rows={1} form={idForm}
              aria-label="Diễn giải dòng khác" placeholder="Cước giao hàng, làm tròn…" maxLength={500}
              aria-invalid={loi ? true : undefined} value={d.dien_giai ?? ""}
              onKeyDown={(e) => { if (e.key === "Enter") e.preventDefault(); }}
              onChange={(e) => sua(d.khoa, { dien_giai: e.target.value })} />
          </div>
          <div className="hdb-khac__chan">
            <span className="lds-tag">Dòng khác</span>
            <button type="button" className="lds-lk" onClick={() => boDong(d.khoa)}>Bỏ dòng</button>
          </div>
          {loi && <Loi chu={loi} />}
        </td>
        <td className="n" />
        <td className="n" data-nhan-the={NHAN_TIEN.truocThue}>
          <OGoDinhDang className="hdb-in n" inputMode="numeric" aria-label="Số tiền trước thuế của dòng khác" form={idForm}
            placeholder="Số tiền" value={hienSo(d.tien)} onChange={(e) => sua(d.khoa, { tien: chiSo(e.target.value) })} />
        </td>
        <td className="n">
          <OGoDinhDang className="hdb-in n" inputMode="numeric" aria-label="VAT % của dòng khác" form={idForm}
            value={d.vat_pct} onChange={(e) => sua(d.khoa, { vat_pct: chiSo(e.target.value) })} />
        </td>
        <td className="n">{soVN(t.tong)}</td>
      </tr>
    );
  };

  const cotPhai = coBang ? (
    <div className="hdb-phai">
      <TheTong truoc={tongTruoc} thue={tongThue} tong={tong}>
        {tongDon.length > 1 && (
          <>
            <h4 className="hdb-the__ten">Tách theo đơn</h4>
            <dl className="hdb-tong" aria-label="Tổng theo đơn">
              {tongDon.map((x) => (
                <Fragment key={x.order_id}>
                  <dt>{x.order_code ?? `#${x.order_id}`}</dt><dd>{soVN(x.tong)}</dd>
                </Fragment>
              ))}
            </dl>
          </>
        )}
      </TheTong>
      <section className="hdb-the hdb-the--o" aria-label="Hóa đơn">
        <OF khoa="hdb-ngayct" nhan="Ngày chứng từ" batBuoc ngay loi={loiNgay}>
          <ChonNgay id="pcf-hdb-ngayct" aria-label="Ngày chứng từ" max={homNayVN()} value={ngayCt} onChange={datO(setNgayCt)} required />
        </OF>
        <h4 className="hdb-the__ten">Hóa đơn <span className="lds-mu">để trống được</span></h4>
        <OF khoa="hdb-kyhieu" nhan="Ký hiệu hóa đơn" loi={thu ? loiCap : undefined}>
          <input id="pcf-hdb-kyhieu" type="text" form={idForm} maxLength={64} value={kyHieu}
            onChange={(e) => datO(setKyHieu)(e.target.value)} />
        </OF>
        <OF khoa="hdb-so" nhan="Số hóa đơn">
          <input id="pcf-hdb-so" type="text" form={idForm} maxLength={64} value={soHd}
            onChange={(e) => datO(setSoHd)(e.target.value)} />
        </OF>
        <OF khoa="hdb-ngayhd" nhan="Ngày hóa đơn" ngay>
          <ChonNgay id="pcf-hdb-ngayhd" aria-label="Ngày hóa đơn" max={homNayVN()} value={ngayHd} onChange={datO(setNgayHd)} />
        </OF>
        {!coKy && !coSo && (
          <p className="hdb-giai-ban" role="note">Không điền ký hiệu và số: bán không hóa đơn, vẫn tính nợ phải thu.</p>
        )}
        <OF khoa="hdb-ghichu" nhan="Ghi chú">
          <input id="pcf-hdb-ghichu" type="text" form={idForm} maxLength={2000} placeholder="Không bắt buộc" value={ghiChu}
            onChange={(e) => datO(setGhiChu)(e.target.value)} />
        </OF>
      </section>
    </div>
  ) : undefined;

  return (
    <NganPhai
      duongDan="Hóa đơn bán"
      tieuDe="Ghi chứng từ bán"
      onDong={onDong}
      chanDong={() => daSua}
      cauHoiBo="Bỏ chứng từ đang ghi?"
      cot={cotPhai}
      chan={(
        <>
          <span className="hdb-chan-trai">
            {coBang && (
              <>
                <ChanTong tong={tong} />
                <span>{`${luotDaTich.length} lượt`}</span>
              </>
            )}
            {loiMayChu && <Loi chu={loiMayChu} />}
          </span>
          <span className="hdb-chan-phai">
            {nutTra}
            <NutDong />
            <button type="submit" form={idForm} className="kt-btn kt-btn--chinh" disabled={dangGhi || dongGhiVao.length === 0}>
              {dangGhi ? "Đang ghi…" : "Ghi chứng từ"}
            </button>
          </span>
        </>
      )}
    >
      {dauPhieu}
      <form id={idForm} className="hdb-ghi" noValidate onSubmit={(e) => void ghi(e)}>
        <div className="hdb-ghi__khach">
          <OChonKhach value={khach} onChange={doiKhach} />
        </div>
        {khach && luot === null && !loiLuot && <p className="lds-mu">Đang tìm các lượt chưa ghi…</p>}
        {loiLuot && <p className="kt-o__loi" role="alert"><CircleAlert size={14} aria-hidden="true" />{loiLuot}</p>}
        {luot && luot.length === 0 && <p className="lds-mu">Khách này không còn lượt nào đã nhận mà chưa ghi chứng từ.</p>}
        {coBang && (
          <>
            {/* Điện thoại: bảng thành thẻ nên không còn đầu cột để đặt ô chọn tất cả. */}
            {dienThoai && <label className="hdb-lan__tich">{oTatCa}<span>Tất cả lượt</span></label>}
            <div className="lds-bang hdb-bang">
              <CuonLuoi>
                <table className="lds-g hdb-g hdb-g--ghi" aria-label="Dòng hàng của chứng từ" style={{ minWidth: rongLuoi(cot, 220) }}>
                  <colgroup>
                    {cot.map((c) => <col key={c.key} style={c.w ? { width: c.w } : undefined} />)}
                  </colgroup>
                  <thead>
                    <tr>
                      {cot.map((c) => (
                        <th key={c.key} className={c.n ? "n" : undefined}>
                          {c.key === "hang" && !dienThoai
                            ? <label className="hdb-lan__tich">{oTatCa}<span>{c.label}</span></label>
                            : c.label}
                          {luoi.keo(c.key)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {theoDon.map(([orderId, nhom]) => {
                      const ca = nhom.ds.every((l) => !boTich.has(khoaCua(l)));
                      return nhom.ds.map((l, i) => {
                        const k = khoaCua(l);
                        const tich = !boTich.has(k);
                        return (
                          <Fragment key={`${orderId}-${k}`}>
                            <tr className="hdb-lan">
                              <td colSpan={cot.length}>
                                <div className="hdb-lan__dong">
                                  <label className="hdb-lan__tich">
                                    <input type="checkbox" checked={tich} onChange={() => datTich([k], !tich)} aria-label={`Lượt ${l.ma}`} />
                                    <span>{l.ma}</span>
                                  </label>
                                  {l.ngay_giao && <span className="lds-mu">{`nhận ${ngay(l.ngay_giao)}`}</span>}
                                  {/* Mã lượt đã mang mã đơn thì thôi nhắc lại. */}
                                  {!l.ma.startsWith(nhom.ma) && <span className="lds-tag">{nhom.ma}</span>}
                                  {i === 0 && nhom.ds.length > 1 && (
                                    <button type="button" className="lds-lk" aria-label={`${ca ? "Bỏ" : "Tích"} cả đơn ${nhom.ma}`}
                                      onClick={() => datTich(nhom.ds.map(khoaCua), !ca)}>
                                      {ca ? "Bỏ cả đơn" : "Tích cả đơn"}
                                    </button>
                                  )}
                                  {!tich && (
                                    <>
                                      <span className="lds-mu">chưa đưa vào</span>
                                      <span className="lds-mu hdb-lan__so">{soVN(l.gia_tri_con)}</span>
                                    </>
                                  )}
                                </div>
                              </td>
                            </tr>
                            {tich && dongCuaLuot(l).map(hangDong)}
                          </Fragment>
                        );
                      });
                    })}
                    {dongKhac.map(hangDong)}
                  </tbody>
                </table>
              </CuonLuoi>
            </div>
            <div>
              <button type="button" className="kt-btn kt-btn--nho" onClick={themKhac} disabled={donTich.length === 0}>
                Thêm dòng khác
              </button>
            </div>
          </>
        )}
      </form>
    </NganPhai>
  );
}
