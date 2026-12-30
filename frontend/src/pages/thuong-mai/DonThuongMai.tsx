// Đơn thương mại — chỉ In Hà Phương (phân hệ `thuong_mai`, docs/design-hang-thuong-mai-ha-phuong.md §6).
// Hai mảnh gắn vào màn Đơn hàng bán: hộp Tạo / Sửa đơn thương mại, và thẻ Xuất hàng trong ngăn đơn.
// Đơn thương mại không báo giá, không PO, không ngày giao, không sản xuất.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type RefObject } from "react";
import { createPortal } from "react-dom";
import { api, ApiError, type CustomerRow, type OrderDetail } from "../../api/client";
import {
  thuongMaiApi, type DongThuongMaiInput, type HangThuongMai, type XuatHangState,
} from "../../api/thuongMai";
import { useAuth } from "../../auth/useAuth";
import { useCan, useTat } from "../../auth/permissions";
import {
  boCachGiao, CACH_GIAO_TRONG, ChonCachGiao, loiCachGiao, type CachGiao,
} from "../giao-hang-hp/ChonCachGiao";
import { OGoDinhDang } from "../../components/OGoDinhDang";
import { ChipTT, soVN, type MauTT } from "../../components/LuoiDs";
import { ChanKhung, TomTat } from "../giao-hang/tien-do-don";
import { fmtDateTimePhut } from "../../utils/format";
import "./don-thuong-mai.css";
import { OCachGiao, useCachGiaoCuaDon } from "../giao-hang-hp/BangCachGiao";

/** Ô Kho xuất của đơn thương mại chỉ liệt kê kho có cờ kho hàng thương mại (13/11/2026). */
export const CHUA_CO_KHO_TM = "Chưa có kho hàng thương mại. Đánh dấu ở danh mục Khai báo kho.";
export const loi = (e: unknown, macDinh: string) => (e instanceof ApiError ? e.message : macDinh);
export const chuSo = (s: string) => s.replace(/\D/g, "").replace(/^0+(?=\d)/, "");

export type Dong = {
  khoa: number;
  hang: HangThuongMai | null;
  dvt: string;
  qty: string;
  /** Chuỗi chữ số; "" = lấy giá bán khai ở danh mục. */
  gia: string;
  vat: string;
  /** CK như người gõ: theo % ("2,5") hoặc theo số tiền cả dòng (chuỗi chữ số), tuỳ `ckKieu`; "" = không CK. */
  ck: string;
  ckKieu: KieuCk;
};
/** Cách gõ CK của dòng (19/11/2026, như ô chiết khấu ở báo giá): "%" hoặc "Số" tiền cho cả dòng. */
export type KieuCk = "pct" | "so";

let dem = 0;
export const dongMoi = (): Dong => ({ khoa: ++dem, hang: null, dvt: "", qty: "1", gia: "", vat: "0", ck: "", ckKieu: "pct" });

/** Ô CK %: giữ chữ số và một dấu phẩy, tối đa 2 số lẻ, không quá 100. */
export function goCk(s: string): string {
  const [n, ...le] = s.replace(/\./g, ",").replace(/[^\d,]/g, "").split(",");
  const v = n.replace(/^0+(?=\d)/, "").slice(0, 3) + (le.length ? `,${le.join("").slice(0, 2)}` : "");
  return Number(v.replace(",", ".")) > 100 ? "100" : v;
}
export const soCk = (ck: string) => Number(ck.replace(",", ".")) || 0;
export const chuCk = (v: number | null | undefined) => (v ? String(Number(v)).replace(".", ",") : "");
/** Thành tiền trước VAT của dòng = SL × đơn giá × (1 − CK%), hoặc SL × đơn giá − tiền CK khi gõ theo số;
 *  làm tròn đồng — khớp `thanh_tien` ở máy chủ. Tiền CK quá thành tiền thì coi như bằng (máy chủ chặn lúc lưu). */
export const thanhTienDong = (g: number, sl: number, ck: string, kieu: KieuCk = "pct") =>
  kieu === "so" ? g * sl - Math.min(Number(ck) || 0, g * sl) : Math.round((g * sl * (100 - soCk(ck))) / 100);
/** Tổng gồm VAT, cùng công thức máy chủ chặn cọc: cộng từng dòng thành tiền × (100 + VAT) / 100, cắt lẻ. */
export const tongGomVat = (ds: { g: number | null | undefined; sl: number; ck: string; ckKieu?: KieuCk; vat: string }[]) =>
  ds.reduce((t, d) => (d.g == null ? t
    : t + Math.floor((thanhTienDong(d.g, d.sl, d.ck, d.ckKieu) * (100 + (Number(d.vat) || 0))) / 100)), 0);
/** CK đã lưu ở dòng đơn → ô CK: có tiền CK thì mở tab Số, không thì tab %. */
export const ckTuDong = (l: { ck_pct?: number | null; ck_tien?: number | null }): Pick<Dong, "ck" | "ckKieu"> =>
  l.ck_tien ? { ck: String(l.ck_tien), ckKieu: "so" } : { ck: chuCk(l.ck_pct), ckKieu: "pct" };
/** Ô CK → hai trường gửi máy chủ; một dòng chỉ một trong hai. */
export const ckGui = (d: Pick<Dong, "ck" | "ckKieu">) =>
  d.ckKieu === "so" ? { ck_pct: 0, ck_tien: Number(d.ck) || 0 } : { ck_pct: soCk(d.ck), ck_tien: 0 };
/** Tiền CK gõ quá thành tiền của dòng — chặn trước khi gửi. */
export const ckQuaTien = (d: Pick<Dong, "ck" | "ckKieu">, g: number, sl: number) =>
  d.ckKieu === "so" && (Number(d.ck) || 0) > g * sl;

/** Ô CK của dòng đơn thương mại: hai tab "%" và "Số" như ô chiết khấu ở báo giá. Đổi tab thì quy số
 *  đang có sang cách gõ kia; dưới ô hiện số theo cách kia. `goc` = SL × đơn giá (null khi chưa có giá). */
export function OCk({ d, goc, onDoi }: { d: Dong; goc: number | null; onDoi: (p: Pick<Dong, "ck" | "ckKieu">) => void }) {
  const tien = goc == null ? null : goc - thanhTienDong(goc, 1, d.ck, d.ckKieu);
  const pct = goc && tien != null ? (tien / goc) * 100 : null;
  const phu = !d.ck || tien == null || tien === 0 ? null
    : d.ckKieu === "pct" ? `${soVN(tien)} đ` : pct != null ? `${pct.toLocaleString("vi-VN", { maximumFractionDigits: 2 })} %` : null;
  function doiKieu(k: KieuCk) {
    if (k === d.ckKieu) return;
    if (!d.ck || tien == null) { onDoi({ ck: "", ckKieu: k }); return; }
    onDoi(k === "so" ? { ck: String(tien), ckKieu: k }
      : { ck: pct != null ? chuCk(Math.round(pct * 100) / 100) : "", ckKieu: k });
  }
  return (
    <div className="ck2">
      <div className="ck2__o">
        {d.ckKieu === "pct" ? (
          <input className="ck2__in" inputMode="decimal" aria-label="CK %" value={d.ck} placeholder="0"
            onChange={(e) => onDoi({ ck: goCk(e.target.value), ckKieu: "pct" })} />
        ) : (
          <OGoDinhDang className="ck2__in ck2__in--tien" inputMode="numeric" aria-label="CK số tiền" placeholder="0"
            value={d.ck ? Number(d.ck).toLocaleString("vi-VN") : ""}
            onChange={(e) => onDoi({ ck: chuSo(e.target.value), ckKieu: "so" })} />
        )}
        <div className="ck2__tab" role="tablist" aria-label="CK, cách nhập">
          {(["pct", "so"] as const).map((k) => (
            <button key={k} type="button" role="tab" aria-selected={d.ckKieu === k} className={d.ckKieu === k ? "is-on" : undefined}
              onClick={() => doiKieu(k)}>{k === "pct" ? "%" : "Số"}</button>
          ))}
        </div>
      </div>
      {phu && <span className="ck2__phu">{phu}</span>}
    </div>
  );
}
export const dvtCua = (h: HangThuongMai) =>
  [h.don_vi_gia, ...(h.don_vi_them ?? [])].map((m) => (m ?? "").trim().toLowerCase())
    .filter((m, i, a) => m && a.indexOf(m) === i);
export const giaKhai = (d: Dong) => (d.hang && d.dvt ? d.hang.gia_ban_theo_dvt?.[d.dvt] : undefined);

// Nhớ kết quả trong phiên trang (13/11/2026): mở lại ô gợi ý hay trang Tạo đơn là hiện ngay số lần trước
// rồi mới cập nhật; nhiều ô cùng hỏi một thứ thì chỉ một lần gọi máy chủ.
const boNho = new Map<string, unknown>();
const dangGoi = new Map<string, Promise<unknown>>();
export const daNho = <T,>(khoa: string) => boNho.get(khoa) as T | undefined;
export function goiNho<T>(khoa: string, goi: () => Promise<T>): Promise<T> {
  const cu = dangGoi.get(khoa) as Promise<T> | undefined;
  if (cu) return cu;
  const moi = goi().then((v) => { boNho.set(khoa, v); return v; }).finally(() => dangGoi.delete(khoa));
  dangGoi.set(khoa, moi);
  return moi;
}

type BangTon = Record<number, Record<string, number>>;
export const napHang = (token: string, q: string) =>
  goiNho(`hang|${q}`, () => thuongMaiApi.hang(token, q).then((r) => r.items));
export const napTonGoiY = (token: string, khoId: number | null, q: string, ds: HangThuongMai[]) =>
  goiNho<BangTon>(`ton|${khoId}|${q}`, () =>
    thuongMaiApi.ton(token, khoId, ds.flatMap((h) => dvtCua(h).map((dvt) => ({ hang_id: h.id, dvt, qty: 1 })))).then((x) => {
      const m: BangTon = {};
      for (const y of x) (m[y.hang_id] ??= {})[y.dvt] = y.ton;
      return m;
    }));
const napDvt = (token: string) =>
  goiNho("dvt", () => thuongMaiApi.donVi(token)
    .then((r) => Object.fromEntries(r.items.map((d) => [String(d.ma).toLowerCase(), d.ten])) as Record<string, string>));

/** Gọi trước những gì trang Tạo đơn thương mại cần, lúc người dùng còn ở danh sách Đơn hàng bán. */
export function napTruocThuongMai(token: string) {
  void napDvt(token).catch(() => undefined);
  void goiNho("kho-xuat", () => thuongMaiApi.khoXuat(token))
    .then((khos) => napHang(token, "").then((ds) => (ds.length ? napTonGoiY(token, khos[0]?.id ?? null, "", ds) : null)))
    .catch(() => undefined);
}

/** Mã ĐVT → tên ("cai" → "Cái"), theo danh mục Đơn vị & quy đổi. */
export function useTenDvt(): (ma: string) => string {
  const { token } = useAuth();
  const [bang, setBang] = useState<Record<string, string>>(() => daNho<Record<string, string>>("dvt") ?? {});
  useEffect(() => {
    if (!token) return;
    napDvt(token).then(setBang).catch(() => undefined);
  }, [token]);
  return useCallback((ma: string) => bang[ma] ?? ma, [bang]);
}

/** Ô tìm chọn khách hàng (tên / mã / SĐT). Khách mua lẻ không lấy tên thì chọn khách "Khách lẻ" do
 *  cửa hàng tự khai — hệ không tự tạo khách. */
export type KhachChon = { id: number; name: string; code?: string | null; phone?: string | null };

export function ChonKhach({ value, onChange }: { value: KhachChon | null; onChange: (k: KhachChon | null) => void }) {
  const { token } = useAuth();
  const [q, setQ] = useState("");
  const [ds, setDs] = useState<CustomerRow[]>([]);
  const [mo, setMo] = useState(false);
  useEffect(() => {
    if (!token || !mo) return;
    const t = window.setTimeout(() => {
      api.customers.list(token, { q: q.trim() || undefined, size: 20 }).then((r) => setDs(r.items)).catch(() => setDs([]));
    }, 200);
    return () => window.clearTimeout(t);
  }, [token, q, mo]);
  if (value) {
    return (
      <div className="dtm__chon">
        <span>{value.name}</span>
        <button type="button" className="btn btn--ghost" onClick={() => onChange(null)}>Đổi khách</button>
      </div>
    );
  }
  return (
    <div className="dtm__tim">
      <input className="dhb__input" placeholder="Gõ tên, mã hoặc số điện thoại khách" value={q} aria-label="Tìm khách hàng"
        onFocus={() => setMo(true)} onChange={(e) => { setQ(e.target.value); setMo(true); }} />
      {mo && ds.length > 0 && (
        <ul className="dtm__goi-y" role="listbox">
          {ds.map((k) => (
            <li key={k.id}>
              <button type="button" onClick={() => { onChange({ id: k.id, name: k.name, code: k.code, phone: k.phone }); setMo(false); }}>
                <span title={k.name}>{k.name}</span>
                <small><span>{k.code}</span>{k.phone && <span>{k.phone}</span>}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Chỗ đặt danh sách nổi theo ô gõ: nằm ở `body` nên không khung nào cắt được; dưới thiếu chỗ thì lật lên
 *  trên; cuộn trang hay đổi cỡ màn thì bám theo ô. */
function useViTriNoi(mo: boolean, neo: RefObject<HTMLInputElement>) {
  const [vt, setVt] = useState<CSSProperties | null>(null);
  useLayoutEffect(() => {
    if (!mo) { setVt(null); return; }
    const dat = () => {
      const r = neo.current?.getBoundingClientRect();
      if (!r) return;
      const rongMan = document.documentElement.clientWidth;
      const caoMan = window.innerHeight;
      const rong = Math.min(Math.max(r.width, 620), rongMan - 16);
      const duoi = caoMan - r.bottom - 10;
      const tren = r.top - 10;
      const lat = duoi < 240 && tren > duoi;
      setVt({
        left: Math.max(8, Math.min(r.left, rongMan - rong - 8)),
        width: rong,
        maxHeight: Math.max(120, Math.min(320, lat ? tren : duoi)),
        // Khai đủ cả hai cạnh: luật chung của danh sách có sẵn `top`, bỏ trống là nó đè lên lúc lật.
        top: lat ? "auto" : r.bottom + 2,
        bottom: lat ? caoMan - r.top + 2 : "auto",
      });
    };
    dat();
    window.addEventListener("scroll", dat, true);
    window.addEventListener("resize", dat);
    return () => { window.removeEventListener("scroll", dat, true); window.removeEventListener("resize", dat); };
  }, [mo, neo]);
  return vt;
}

/** Ô tìm chọn mặt hàng thương mại (mã / tên). Truyền `tonKho` thì danh sách gợi ý kèm tồn ở kho đó
 *  (`khoId` null = cộng mọi kho). Mỗi ĐVT của mặt hàng một dòng riêng, mã và tên hai cột riêng. */
export function ChonHang({ value, onChange, tonKho, goiY = "Gõ mã hoặc tên hàng" }: {
  value: HangThuongMai | null;
  onChange: (h: HangThuongMai, dvt: string) => void;
  tonKho?: { khoId: number | null };
  goiY?: string;
}) {
  const { token } = useAuth();
  const tenDvt = useTenDvt();
  const [q, setQ] = useState("");
  const coTon = tonKho !== undefined;
  const khoId = tonKho?.khoId ?? null;
  const [ds, setDs] = useState<HangThuongMai[]>(() => daNho<HangThuongMai[]>("hang|") ?? []);
  const [ton, setTon] = useState<BangTon>(() => (coTon ? daNho<BangTon>(`ton|${khoId}|`) ?? {} : {}));
  const [mo, setMo] = useState(false);
  const [chiSo, setChiSo] = useState(0);
  // Danh sách để trống nạp ngay lúc ô hiện ra, không đợi bấm; chỉ khi đang gõ chữ mới chờ 200 ms
  // cho người gõ xong. Có số nhớ từ lần trước thì hiện số đó trong lúc chờ máy chủ.
  const tuKhoa = mo ? q.trim() : "";
  useEffect(() => {
    if (!token) return;
    let bo = false;
    const nhoHang = daNho<HangThuongMai[]>(`hang|${tuKhoa}`);
    if (nhoHang) setDs(nhoHang);
    const nhoTon = coTon ? daNho<BangTon>(`ton|${khoId}|${tuKhoa}`) : undefined;
    if (nhoTon) setTon(nhoTon);
    const t = window.setTimeout(() => {
      napHang(token, tuKhoa).then((items) => {
        if (bo) return;
        setDs(items);
        setChiSo(0);
        if (!coTon || items.length === 0) { setTon({}); return; }
        napTonGoiY(token, khoId, tuKhoa, items)
          .then((m) => { if (!bo) setTon(m); })
          .catch(() => { if (!bo) setTon({}); });
      }).catch(() => { if (!bo) setDs([]); });
    }, tuKhoa ? 200 : 0);
    return () => { bo = true; window.clearTimeout(t); };
  }, [token, tuKhoa, coTon, khoId]);
  // Mỗi (mặt hàng, ĐVT) một dòng: bấm dòng "thùng" là dòng đơn lấy luôn ĐVT thùng.
  const muc = useMemo(() => ds.flatMap((h) => dvtCua(h).map((m) => ({ h, m }))), [ds]);
  const chon = (h: HangThuongMai, m: string) => { onChange(h, m); setMo(false); };
  const neo = useRef<HTMLInputElement>(null);
  const vt = useViTriNoi(mo, neo);
  const dsRef = useRef<HTMLDivElement>(null);
  // Dòng tô bằng phím luôn nằm trong tầm nhìn khi danh sách dài hơn khung.
  useEffect(() => {
    dsRef.current?.querySelector<HTMLElement>("[aria-selected='true']")?.scrollIntoView?.({ block: "nearest" });
  }, [chiSo]);
  return (
    // `data-khong-goi-y`: bong bóng chung của bảng không bung chữ ở ô này; tên đã chọn bị cắt thì xem bằng
    // `title` của ô gõ.
    <div className="dtm__tim" data-khong-goi-y="">
      <input ref={neo} className="dhb__input" aria-label="Mặt hàng" placeholder={goiY}
        value={mo ? q : value ? value.ten : q}
        title={value && !mo ? `${value.ten} (${value.ma})` : undefined}
        onFocus={() => { setMo(true); setQ(""); }}
        onBlur={() => window.setTimeout(() => setMo(false), 150)}
        onKeyDown={(e) => {
          if (!mo || muc.length === 0) return;
          if (e.key === "ArrowDown") { e.preventDefault(); setChiSo((i) => Math.min(muc.length - 1, i + 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setChiSo((i) => Math.max(0, i - 1)); }
          else if (e.key === "Enter") { e.preventDefault(); chon(muc[chiSo].h, muc[chiSo].m); }
          // Esc chỉ gập danh sách, không đóng hộp thoại chứa ô.
          else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setMo(false); }
        }}
        onClick={() => setMo(true)}
        onChange={(e) => { setQ(e.target.value); setMo(true); }} />
      {mo && vt && createPortal(
        <div ref={dsRef} className="dtm__goi-y dtm__goi-y--noi" role="listbox" aria-label="Mặt hàng tìm được"
          data-khong-goi-y="" style={vt} onMouseDown={(e) => e.preventDefault()}>
          {ds.length === 0 ? (
            <p className="dtm__goi-y-trong">{q.trim() ? "Không có mặt hàng khớp." : "Chưa có mặt hàng thương mại nào."}</p>
          ) : (
            <>
              <div className={`dtm__goi-y-dau${coTon ? " co-ton" : ""}`} aria-hidden="true">
                <span>Mã</span>
                <span>Tên hàng</span>
                <span>Đơn vị</span>
                {coTon && <span className="is-phai">Tồn</span>}
                <span className="is-phai">Giá bán</span>
              </div>
              {muc.map(({ h, m }, i) => {
                const t = ton[h.id]?.[m];
                const gia = h.gia_ban_theo_dvt?.[m];
                return (
                  <button key={`${h.id}-${m}`} type="button" role="option" aria-selected={i === chiSo}
                    className={`dtm__goi-y-dong${i === chiSo ? " is-chon" : ""}${coTon ? " co-ton" : ""}`}
                    onMouseDown={(e) => e.preventDefault()} onMouseEnter={() => setChiSo(i)} onClick={() => chon(h, m)}>
                    <span className="dtm__goi-y-ma">{h.ma}</span>
                    <span className="dtm__goi-y-ten">{h.ten}</span>
                    <span>{tenDvt(m)}</span>
                    {coTon && (
                      <span className={`dtm__goi-y-so${t != null && t <= 0 ? " is-het" : ""}`} data-nhan="Tồn">
                        {t == null ? "—" : t <= 0 ? "Hết" : Number(t.toFixed(3)).toLocaleString("vi-VN")}
                      </span>
                    )}
                    <span className="dtm__goi-y-so" data-nhan="Giá">{gia == null ? "—" : soVN(gia)}</span>
                  </button>
                );
              })}
            </>
          )}
        </div>,
        document.body,
      )}
    </div>
  );
}

/** Hộp Tạo đơn thương mại (không truyền `order`) hoặc Sửa hàng của đơn nháp (truyền `order`). */
export function FormDonThuongMai({ order, onClose, onSaved }: {
  order?: OrderDetail;
  onClose: () => void;
  onSaved: (d: OrderDetail) => void;
}) {
  const { token } = useAuth();
  const tenDvt = useTenDvt();
  const [khach, setKhach] = useState<{ id: number; name: string } | null>(
    order?.customer_id ? { id: order.customer_id, name: order.customer_name ?? "" } : null);
  const [dong, setDong] = useState<Dong[]>([dongMoi()]);
  const [coc, setCoc] = useState("");
  const [ghiChu, setGhiChu] = useState("");
  const [luu, setLuu] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Sửa đơn: nạp lại mặt hàng của từng dòng từ danh mục (cần ĐVT + giá khai).
  useEffect(() => {
    if (!token || !order) return;
    thuongMaiApi.hang(token, "").then((r) => {
      const theoId = new Map(r.items.map((h) => [h.id, h]));
      setDong(order.lines.map((l) => {
        const h = l.hang_thuong_mai_id != null ? theoId.get(l.hang_thuong_mai_id) ?? null : null;
        const ten = (l.don_vi_tinh ?? "").toLowerCase();
        const dvt = h ? (dvtCua(h).find((m) => m === ten || tenDvt(m).toLowerCase() === ten) ?? h.don_vi_gia) : "";
        return { khoa: ++dem, hang: h, dvt, qty: String(l.qty), gia: l.unit_price_snapshot != null ? String(l.unit_price_snapshot) : "",
          vat: String(l.vat_pct_estimate ?? 0), ...ckTuDong(l) };
      }));
    }).catch(() => undefined);
  }, [token, order, tenDvt]);

  const sua = (k: number, p: Partial<Dong>) => setDong((ds) => ds.map((d) => (d.khoa === k ? { ...d, ...p } : d)));
  const giaDong = (d: Dong) => (d.gia !== "" ? Number(d.gia) : giaKhai(d));
  const tong = useMemo(() => tongGomVat(dong.map((d) => ({ g: giaDong(d), sl: Number(d.qty) || 0, ck: d.ck, ckKieu: d.ckKieu, vat: d.vat }))), [dong]);

  async function luuDon() {
    if (!token || luu) return;
    if (!khach) { setErr("Chọn khách hàng cho đơn."); return; }
    const lines: DongThuongMaiInput[] = [];
    for (const d of dong) {
      if (!d.hang) { setErr("Còn dòng chưa chọn mặt hàng."); return; }
      const sl = Number(d.qty);
      if (!Number.isInteger(sl) || sl <= 0) { setErr(`Số lượng của «${d.hang.ten}» phải là số nguyên lớn hơn 0.`); return; }
      if (giaDong(d) == null) { setErr(`«${d.hang.ten}» chưa có giá bán theo đơn vị này, gõ đơn giá.`); return; }
      if (ckQuaTien(d, giaDong(d)!, sl)) { setErr(`Tiền CK của «${d.hang.ten}» lớn hơn thành tiền của dòng.`); return; }
      lines.push({ hang_id: d.hang.id, dvt: d.dvt, qty: sl, don_gia: d.gia !== "" ? Number(d.gia) : null, vat_pct: Number(d.vat) || 0,
        ...ckGui(d) });
    }
    setLuu(true);
    setErr(null);
    try {
      onSaved(order
        ? await thuongMaiApi.suaDong(token, order.id, lines)
        : await thuongMaiApi.taoDon(token, { customer_id: khach.id, lines, deposit_amount: coc ? Number(coc) : null, ghi_chu: ghiChu.trim() || null }));
    } catch (e) {
      setErr(loi(e, "Không lưu được đơn."));
    } finally {
      setLuu(false);
    }
  }

  return createPortal(
    <div className="dhb__modal-overlay" style={{ zIndex: 80 }} onClick={() => { if (!luu) onClose(); }}>
      <div className="dhb__modal-content dtm__form" role="dialog" aria-label={order ? "Sửa hàng của đơn thương mại" : "Tạo đơn thương mại"}
        onClick={(e) => e.stopPropagation()}>
        <h3 className="dhb__modal-title">{order ? `Sửa hàng đơn ${order.order_no}` : "Tạo đơn thương mại"}</h3>
        <p className="dtm__lead">Bán hàng có sẵn, không qua sản xuất. Chốt đơn xong thì xuất hàng từ kho.</p>
        {!order && (
          <label className="dtm__o">
            <span>Khách hàng <b>*</b></span>
            <ChonKhach value={khach} onChange={setKhach} />
          </label>
        )}
        <table className="dhb__g dtm__bang">
          <thead>
            <tr>
              <th>Mặt hàng</th>
              <th>Đơn vị</th>
              <th className="dhb__text-right">Số lượng</th>
              <th className="dhb__text-right">Đơn giá</th>
              <th className="dhb__text-right" title="Chiết khấu % trừ thẳng vào thành tiền, VAT tính sau chiết khấu">CK %</th>
              <th className="dhb__text-right">VAT %</th>
              <th className="dhb__text-right">Thành tiền</th>
              <th aria-label="Xoá dòng" />
            </tr>
          </thead>
          <tbody>
            {dong.map((d) => {
              const g = giaDong(d);
              const sl = Number(d.qty) || 0;
              return (
                <tr key={d.khoa}>
                  <td className="dtm__c-hang" data-khong-goi-y="">
                    <ChonHang value={d.hang} onChange={(h, dvt) => sua(d.khoa, { hang: h, dvt, gia: "" })} />
                  </td>
                  <td>
                    <select className="dhb__input" aria-label="Đơn vị" value={d.dvt} disabled={!d.hang}
                      onChange={(e) => sua(d.khoa, { dvt: e.target.value, gia: "" })}>
                      {(d.hang ? dvtCua(d.hang) : []).map((m) => <option key={m} value={m}>{tenDvt(m)}</option>)}
                    </select>
                  </td>
                  <td>
                    <input className="dhb__input dhb__text-right" inputMode="numeric" aria-label="Số lượng" value={d.qty}
                      onChange={(e) => sua(d.khoa, { qty: chuSo(e.target.value) })} />
                  </td>
                  <td>
                    <OGoDinhDang className="dhb__input dhb__text-right" inputMode="numeric" aria-label="Đơn giá"
                      placeholder={giaKhai(d) != null ? soVN(giaKhai(d)!) : "Gõ giá"}
                      value={d.gia ? Number(d.gia).toLocaleString("vi-VN") : ""}
                      onChange={(e) => sua(d.khoa, { gia: chuSo(e.target.value) })} />
                  </td>
                  <td>
                    <OCk d={d} goc={g == null ? null : g * sl} onDoi={(p) => sua(d.khoa, p)} />
                  </td>
                  <td>
                    <input className="dhb__input dhb__text-right" inputMode="numeric" aria-label="VAT" value={d.vat}
                      onChange={(e) => sua(d.khoa, { vat: chuSo(e.target.value).slice(0, 3) })} />
                  </td>
                  <td className="dhb__mono dhb__text-right">{g == null ? "—" : soVN(thanhTienDong(g, sl, d.ck, d.ckKieu))}</td>
                  <td>
                    {dong.length > 1 && (
                      <button type="button" className="btn btn--ghost" aria-label="Xoá dòng"
                        onClick={() => setDong((ds) => ds.filter((x) => x.khoa !== d.khoa))}>×</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <button type="button" className="btn btn--secondary dtm__them" onClick={() => setDong((ds) => [...ds, dongMoi()])}>Thêm mặt hàng</button>
        {!order && (
          <div className="dtm__hai">
            <label className="dtm__o">
              <span>Tiền cọc</span>
              <OGoDinhDang className="dhb__input" inputMode="numeric" aria-label="Tiền cọc" placeholder="Không cọc"
                value={coc ? Number(coc).toLocaleString("vi-VN") : ""} onChange={(e) => setCoc(chuSo(e.target.value))} />
            </label>
            <label className="dtm__o">
              <span>Ghi chú</span>
              <input className="dhb__input" maxLength={1000} value={ghiChu} onChange={(e) => setGhiChu(e.target.value)} />
            </label>
          </div>
        )}
        <TomTat d={[{ nhan: "Tổng gồm VAT", so: soVN(tong), tong: true }]} />
        {err && <div className="banner banner--error" role="alert">{err}</div>}
        <div className="dhb__invoice-form-actions">
          <button type="button" className="btn btn--secondary" onClick={onClose} disabled={luu}>Hủy</button>
          <button type="button" className="btn btn--primary" onClick={luuDon} disabled={luu}>{luu ? "Đang lưu…" : order ? "Lưu" : "Tạo đơn"}</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

const NHAN_LUOT: Record<string, [string, MauTT]> = {
  cho_xuat: ["Chờ kho xuất", "cam"], da_xuat: ["Đã xuất", "la"], huy: ["Đã hủy", "slate"],
};

/** Lượt xuất + phần còn xuất được của đơn thương mại; nạp lại khi `tick` đổi (SSE đơn bán / kho). */
export function useXuatHangTM(order: OrderDetail, tick?: number) {
  const { token } = useAuth();
  const [st, setSt] = useState<XuatHangState | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const bat = order.source_type === "thuong_mai" && order.status !== "draft";
  const taiLai = useCallback(() => {
    if (!token || !bat) { setSt(null); return; }
    thuongMaiApi.xemXuat(token, order.id).then((s) => { setSt(s); setErr(null); })
      .catch((e) => setErr(loi(e, "Không tải được lượt xuất.")));
  }, [token, order.id, bat]);
  useEffect(() => { taiLai(); }, [taiLai, tick]);
  const conTong = st ? Object.values(st.con_lai).reduce((a, b) => a + b, 0) : null;
  // Xuất xong = không còn gì chưa xuất VÀ không còn lượt nào chờ kho.
  const xong = st != null && conTong === 0 && st.luot.every((l) => l.trang_thai !== "cho_xuat");
  return { st, err, taiLai, setSt, conTong, xong };
}

/** Thẻ Xuất hàng của đơn thương mại: các lượt đã gửi kho + nút Xuất hàng. */
export function TheXuatHang({ order, canUpdate, xh, tick, navigate }: {
  order: OrderDetail;
  canUpdate: boolean;
  xh: ReturnType<typeof useXuatHangTM>;
  tick?: number;
  navigate?: (id: string, params?: Record<string, unknown>) => void;
}) {
  const [mo, setMo] = useState(false);
  // Bản cài tắt Giao hàng: đơn thương mại cũng xuất bằng Phiếu giao hàng.
  const coPhieu = useTat()("giao_hang");
  const can = useCan();
  const daChot = order.status === "ordered";
  const { st, err } = xh;
  // In Hà Phương (`giao_hang_hp`): cách giao của từng lần xuất là một cột của chính bảng này.
  const coCachGiao = !useTat()("giao_hang_hp") && order.status !== "draft";
  const cg = useCachGiaoCuaDon(order.id, `${st?.luot.length ?? 0}-${tick ?? 0}`, coCachGiao);

  if (order.status === "draft") return <ChanKhung chu="Chốt đơn xong mới xuất hàng được." />;
  if (err) return <div className="banner banner--error" role="alert">{err}</div>;
  if (!st) return <p className="dhb__td-note">Đang tải…</p>;
  const conTong = xh.conTong ?? 0;
  return (
    <>
      {st.luot.length === 0 ? (
        <p className="dhb__td-note">Chưa xuất lần nào.</p>
      ) : (
        <div className="dhb__the-bang">
          <table className="dhb__g dtm__luot">
            <thead>
              <tr>
                <th>Lần xuất</th>
                <th>Kho</th>
                <th>Mặt hàng</th>
                <th className="dhb__text-right">Số lượng</th>
                <th>Trạng thái</th>
                {coCachGiao && <th>Cách giao</th>}
              </tr>
            </thead>
            <tbody>
              {st.luot.flatMap((l) => l.dong.map((d, i) => (
                <tr key={`${l.id}-${d.order_line_id}`}>
                  {i === 0 && (
                    <td rowSpan={l.dong.length}>
                      {l.ma}
                      {l.phieu_giao_hang_ma && (
                        <small className="dtm__phu">
                          {navigate && can("phieu_giao_hang", "read")
                            ? <button type="button" className="dhb__td-link dhb__mono"
                                onClick={() => navigate("phieu-giao-hang", { openPhieuGiaoId: l.phieu_giao_hang_id })}>
                                {l.phieu_giao_hang_ma}
                              </button>
                            : <span className="dhb__mono">{l.phieu_giao_hang_ma}</span>}
                        </small>
                      )}
                      <small className="dtm__phu dtm__phu--gio">{fmtDateTimePhut(l.xuat_luc ?? l.created_at)}</small>
                    </td>
                  )}
                  {i === 0 && <td rowSpan={l.dong.length}>{l.kho_ten ?? "—"}</td>}
                  <td>{d.ten}</td>
                  <td className="dhb__mono dhb__text-right">
                    {soVN(l.trang_thai === "da_xuat" ? d.qty_thuc ?? 0 : d.qty)} {d.don_vi_tinh ?? ""}
                  </td>
                  {i === 0 && (
                    <td rowSpan={l.dong.length}>
                      <ChipTT mau={NHAN_LUOT[l.trang_thai][1]}>{NHAN_LUOT[l.trang_thai][0]}</ChipTT>
                      {l.stock_request_ma && <small className="dtm__phu">{l.stock_request_ma}</small>}
                    </td>
                  )}
                  {i === 0 && coCachGiao && (
                    <td rowSpan={l.dong.length}>
                      <OCachGiao r={cg.ds?.find((r) => r.luot_xuat_tm_id === l.id)} />
                    </td>
                  )}
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      )}
      {cg.loi && <div className="banner banner--error" role="alert">{cg.loi}</div>}
      <ChanKhung chu={!daChot ? "Đơn đã hủy." : conTong > 0 ? `Còn ${soVN(conTong)} chưa xuất.`
        : xh.xong ? "Đã xuất hết hàng của đơn." : "Đã gửi kho hết, chờ kho xuất."}>
        {daChot && conTong > 0 && (coPhieu ? (
          navigate && can("phieu_giao_hang", "create") && (
            <button type="button" className="btn btn--primary"
              onClick={() => navigate("phieu-giao-hang", { lapTuDon: order.id })}>Lập phiếu giao hàng</button>
          )
        ) : canUpdate && (
          <button type="button" className="btn btn--primary" onClick={() => setMo(true)}>Xuất hàng</button>
        ))}
      </ChanKhung>
      {mo && (
        <FormXuatHang order={order} st={st} onClose={() => setMo(false)}
          onDone={(moi) => { xh.setSt(moi); setMo(false); }} />
      )}
    </>
  );
}

function FormXuatHang({ order, st, onClose, onDone }: {
  order: OrderDetail;
  st: XuatHangState;
  onClose: () => void;
  onDone: (s: XuatHangState) => void;
}) {
  const { token } = useAuth();
  const [khoId, setKhoId] = useState<number | null>(st.kho[0]?.id ?? null);
  const kho = st.kho.find((k) => k.id === khoId) ?? null;
  const [sl, setSl] = useState<Record<number, string>>(() =>
    Object.fromEntries(order.lines.map((l) => [l.id, String(st.con_lai[String(l.id)] ?? 0)])));
  const [luu, setLuu] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  // Giao hàng kiểu Hà Phương: mỗi lần xuất chọn một cách giao.
  const coCachGiao = !useTat()("giao_hang_hp");
  const [cach, setCach] = useState<CachGiao>(CACH_GIAO_TRONG);
  const thieuCach = coCachGiao ? loiCachGiao(cach) : null;

  async function xuat() {
    if (!token || !khoId || luu || thieuCach) return;
    const lines = order.lines.map((l) => ({ order_line_id: l.id, qty: Number(sl[l.id] || 0) })).filter((x) => x.qty > 0);
    if (lines.length === 0) { setErr("Nhập số lượng xuất cho ít nhất một mặt hàng."); return; }
    setLuu(true);
    setErr(null);
    try {
      onDone(await thuongMaiApi.xuatHang(token, order.id, { kho_id: khoId, ghi_so: !!kho?.ghi_so_duoc, lines,
        ...(coCachGiao ? { phuong_thuc: boCachGiao(cach) } : {}) }));
    } catch (e) {
      setErr(loi(e, "Không xuất được hàng."));
      // Yêu cầu có thể đã gửi kho dù chưa ghi sổ được — nạp lại để thấy lượt mới.
      if (token) thuongMaiApi.xemXuat(token, order.id).then((s) => { if (s.luot.length > st.luot.length) onDone(s); }).catch(() => undefined);
    } finally {
      setLuu(false);
    }
  }

  return createPortal(
    <div className="dhb__modal-overlay" style={{ zIndex: 80 }} onClick={() => { if (!luu) onClose(); }}>
      <div className="dhb__modal-content dtm__form" role="dialog" aria-label="Xuất hàng" onClick={(e) => e.stopPropagation()}>
        <h3 className="dhb__modal-title">Xuất hàng đơn {order.order_no}</h3>
        <label className="dtm__o">
          <span>Kho xuất <b>*</b></span>
          <select className="dhb__input" value={khoId ?? ""} onChange={(e) => setKhoId(Number(e.target.value) || null)}>
            {st.kho.map((k) => <option key={k.id} value={k.id}>{k.ten}</option>)}
          </select>
        </label>
        {st.kho.length === 0 && <p className="dtm__lead">{CHUA_CO_KHO_TM}</p>}
        <table className="dhb__g dtm__bang">
          <thead>
            <tr>
              <th>Mặt hàng</th>
              <th className="dhb__text-right">Còn chưa xuất</th>
              <th className="dhb__text-right">Xuất lần này</th>
            </tr>
          </thead>
          <tbody>
            {order.lines.map((l) => {
              const con = st.con_lai[String(l.id)] ?? 0;
              return (
                <tr key={l.id}>
                  <td>{l.description}</td>
                  <td className="dhb__mono dhb__text-right">{soVN(con)} {l.don_vi_tinh ?? ""}</td>
                  <td>
                    <input className="dhb__input dhb__text-right" inputMode="numeric" aria-label={`Số xuất ${l.description}`}
                      disabled={con <= 0} value={sl[l.id] ?? ""} onChange={(e) => setSl({ ...sl, [l.id]: chuSo(e.target.value) })} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {/* Có quyền ghi sổ kho thì luôn ghi sổ ngay, không hỏi (13/11/2026). */}
        {kho && !kho.ghi_so_duoc && (
          <p className="dtm__lead">Yêu cầu xuất sẽ gửi tới người giữ kho {kho.ten}. Kho ghi sổ xong thì lần xuất tự chuyển Đã xuất.</p>
        )}
        {coCachGiao && <ChonCachGiao value={cach} onChange={setCach} oInput="dhb__input" />}
        {err && <div className="banner banner--error" role="alert">{err}</div>}
        <div className="dhb__invoice-form-actions">
          <button type="button" className="btn btn--secondary" onClick={onClose} disabled={luu}>Hủy</button>
          {thieuCach && <span className="dtm__lead" style={{ marginRight: "auto" }}>{thieuCach}</span>}
          <button type="button" className="btn btn--primary" onClick={xuat} disabled={luu || !khoId || !!thieuCach}>{luu ? "Đang xuất…" : "Xuất hàng"}</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
