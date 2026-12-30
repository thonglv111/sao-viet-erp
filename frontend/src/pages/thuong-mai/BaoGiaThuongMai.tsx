// Báo giá thương mại — chỉ In Hà Phương (docs/design-ha-phuong-30-11-2026.md phần 3).
// Danh sách dùng lại màn Báo giá (`BaoGiaPage loai="thuong_mai"`); file này là MỘT trang cho cả tạo mới, sửa
// nháp và xem. Khuôn trang theo trang chi tiết báo giá in ấn (`QuotationDetailView`, 01/12/2026 chủ dự án
// chê khuôn cũ mượn từ Tạo đơn): đầu trang có mã, trạng thái và các nút Xem bản in / Gửi khách; dưới là dải
// khách hàng, bảng mặt hàng trải hết bề ngang, trái là Điều khoản & hiệu lực + Lịch sử, phải là thẻ tổng
// tiền. Không có phiếu tính giá, bước duyệt, phiên bản hay kê; khách đồng ý thì lên MỘT đơn thương mại.
import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight, Ban, Calendar, Check, ChevronLeft, DollarSign, FileText, History, Printer, Save, Send, Table, X,
} from "lucide-react";
import { api, type EnumOption, type QuotationActivity, type QuotationDetail } from "../../api/client";
import { thuongMaiApi, type DongThuongMaiInput } from "../../api/thuongMai";
import { useAuth } from "../../auth/useAuth";
import { useCan } from "../../auth/permissions";
import { Button } from "../../components/Button";
import { ChonNgay } from "../../components/ChonNgay";
import { DaiKhachHang, type DoiKhach, type KhachCuaPhieu } from "../../components/DaiKhachHang";
import { OGoDinhDang } from "../../components/OGoDinhDang";
import { soVN } from "../../components/LuoiDs";
import { QuotationPrintModal, StatusPill } from "../BaoGiaPage";
import {
  ChonHang, chuSo, ckGui, ckQuaTien, ckTuDong, dongMoi, dvtCua, giaKhai, loi, OCk, thanhTienDong,
  useTenDvt, type Dong,
} from "./DonThuongMai";
import "./don-thuong-mai.css";
import "./tao-don-thuong-mai.css";

/** Điều khoản mặc định của báo giá thương mại — khớp `DEFAULT_TERMS_THUONG_MAI` ở máy chủ; sửa được. */
export const DIEU_KHOAN_TM = [
  "Tình trạng CO/CQ: Còn mới chưa qua sử dụng",
  "Thời gian giao hàng: 04-10 ngày",
  "Thời gian bảo hành:",
  "Phương thức thanh toán: chuyển khoản",
  "Thuế GTGT, tổng giá trị hàng hóa:",
  "Địa điểm giao hàng: Văn phòng công ty Xuân Thành",
  "Thông tin người đàm phán: Lê Thị Phương - 0914370180",
].join("\n");

const NHAN_HOAT_DONG: Record<string, string> = {
  create_quote: "Tạo báo giá",
  update_quote: "Sửa báo giá",
  transition_sent: "Gửi khách",
  transition_accepted: "Khách đồng ý",
  transition_rejected: "Khách từ chối",
  transition_cancelled: "Hủy báo giá",
  transition_converted_to_order: "Lên đơn",
};

const tienO = (s: string) => (s ? Number(s).toLocaleString("vi-VN") : "");
const ngayVN = (v: string | null | undefined) => (v ? new Date(v).toLocaleDateString("vi-VN") : "");
const KHACH_TRONG: KhachCuaPhieu = {
  customer_id: null, customer_name: null, delivery_address: null, contact_name_snapshot: null,
  contact_phone_snapshot: null, contact_title_snapshot: null, contact_email_snapshot: null, contact_id: null,
};

const khachCua = (d: QuotationDetail): KhachCuaPhieu => ({
  customer_id: d.customer_id,
  customer_name: d.customer?.name ?? null,
  delivery_address: d.delivery_address,
  contact_name_snapshot: d.contact_name_snapshot,
  contact_phone_snapshot: d.contact_phone_snapshot,
  contact_title_snapshot: d.contact_title_snapshot,
  contact_email_snapshot: d.contact_email_snapshot,
  contact_id: d.contact_id ?? null,
});

/** Một trang cho báo giá thương mại. `quotationId` vắng = soạn báo giá mới; lưu xong gọi `onCreated`. */
export function TrangBaoGiaThuongMai({ quotationId, statuses, navigate, onClose, onCreated, onChanged, eventTick = 0 }: {
  quotationId: number | null;
  statuses: EnumOption[];
  navigate?: (id: string, params?: Record<string, unknown>) => void;
  onClose: () => void;
  onCreated?: (id: number) => void;
  onChanged: () => void;
  eventTick?: number;
}) {
  const { token } = useAuth();
  const can = useCan();
  const tenDvt = useTenDvt();
  const taoMoi = quotationId == null;
  const suaDuoc = can("bao_gia_thuong_mai", taoMoi ? "create" : "update");
  const lenDonDuoc = can("don_ban_thuong_mai", "create");
  const xemDon = can("don_ban_thuong_mai", "read");

  const [d, setD] = useState<QuotationDetail | null>(null);
  const [hd, setHd] = useState<QuotationActivity[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [dang, setDang] = useState(false);
  const [in_, setIn] = useState(false);
  const [lyDoHuy, setLyDoHuy] = useState<string | null>(null);
  // Bản nháp trên màn — chỉ gửi lên khi bấm Lưu. `doi` = có chỗ chưa lưu (khoá Xem bản in / Gửi khách).
  const [khach, setKhach] = useState<KhachCuaPhieu>(KHACH_TRONG);
  const [ghiNoiBo, setGhiNoiBo] = useState("");
  const [dong, setDong] = useState<Dong[]>([dongMoi()]);
  const [hieuLuc, setHieuLuc] = useState("");
  const [dieuKhoan, setDieuKhoan] = useState(DIEU_KHOAN_TM);
  const [ghiKhach, setGhiKhach] = useState("");
  const [doi, setDoi] = useState(false);

  const nhap = taoMoi || (d?.status === "draft" && suaDuoc);

  function napForm(x: QuotationDetail) {
    setKhach(khachCua(x));
    setGhiNoiBo(x.internal_note ?? "");
    setHieuLuc(x.valid_until ?? "");
    setDieuKhoan(x.terms_text ?? DIEU_KHOAN_TM);
    setGhiKhach(x.customer_note ?? "");
    setDoi(false);
  }

  useEffect(() => {
    if (!token || quotationId == null) return;
    api.quotations.get(token, quotationId).then((x) => { setD(x); napForm(x); })
      .catch((e) => setErr(loi(e, "Không tải được báo giá.")));
    api.quotations.activity(token, quotationId).then((r) => setHd(r.items)).catch(() => setHd([]));
  }, [token, quotationId, eventTick]);

  // Nháp: nạp lại mặt hàng từng dòng từ danh mục (cần ĐVT + giá khai để sửa).
  useEffect(() => {
    if (!token || !d || d.status !== "draft" || !suaDuoc) return;
    thuongMaiApi.hang(token, "").then((r) => {
      const theoId = new Map(r.items.map((h) => [h.id, h]));
      setDong(d.items.map((it) => {
        const h = it.hang_thuong_mai_id != null ? theoId.get(it.hang_thuong_mai_id) ?? null : null;
        const ten = (it.unit ?? "").toLowerCase();
        const dvt = h ? (dvtCua(h).find((m) => m === ten || tenDvt(m).toLowerCase() === ten) ?? h.don_vi_gia) : "";
        const pct = it.discount_percent ?? 0;
        return { ...dongMoi(), hang: h, dvt, qty: String(it.quantity), gia: String(Math.round(it.unit_price)),
          vat: String(Math.round(it.vat_percent)),
          ...ckTuDong(pct > 0 ? { ck_pct: pct } : { ck_tien: Math.round(it.discount_amount) }) };
      }));
    }).catch((e) => setErr(loi(e, "Không tải được mặt hàng của báo giá.")));
  }, [token, d, suaDuoc, tenDvt]);

  const sua = (k: number, p: Partial<Dong>) => {
    setDong((ds) => ds.map((x) => (x.khoa === k ? { ...x, ...p } : x)));
    setDoi(true);
  };
  // Luôn chừa một dòng trống cuối bảng để gõ món tiếp.
  useEffect(() => {
    if (nhap && (dong.length === 0 || dong[dong.length - 1].hang)) setDong((ds) => [...ds, dongMoi()]);
  }, [dong, nhap]);
  const giaDong = (x: Dong) => (x.gia !== "" ? Number(x.gia) : giaKhai(x));

  // Tổng trên màn: lúc soạn tính từ các dòng đang gõ, lúc xem lấy số máy chủ đã chốt.
  const tong = useMemo(() => {
    if (!nhap && d) {
      const truoc = d.subtotal_amount;
      const ck = d.items.reduce((s, it) => s + (it.discount_amount ?? 0), 0);
      return { hang: truoc + ck, ck, truoc, vat: d.vat_amount, tong: d.total };
    }
    let hang = 0, truoc = 0, vat = 0;
    for (const x of dong) {
      if (!x.hang) continue;
      const g = giaDong(x);
      if (g == null) continue;
      const sl = Number(x.qty) || 0;
      const tt = thanhTienDong(g, sl, x.ck, x.ckKieu);
      hang += g * sl;
      truoc += tt;
      vat += Math.round((tt * (Number(x.vat) || 0)) / 100);
    }
    return { hang, ck: hang - truoc, truoc, vat, tong: truoc + vat };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dong, d, nhap]);
  // Giá vốn chỉ có ở số máy chủ đã chốt; máy chủ trả null khi người xem thiếu ô Xem giá vốn.
  const tongVon = !doi && d ? (d.total_cost as number | null) : null;

  function doiKhach(p: DoiKhach) {
    const { ghi_chu, ...con } = p;
    if (ghi_chu !== undefined) setGhiNoiBo(ghi_chu ?? "");
    if (Object.keys(con).length) setKhach((k) => ({ ...k, ...con, customer_name: con.customer_name ?? k.customer_name }));
    setDoi(true);
    setErr(null);
  }

  async function luu() {
    if (!token || dang) return;
    if (!khach.customer_id) { setErr("Chọn khách hàng cho báo giá."); return; }
    const lines: DongThuongMaiInput[] = [];
    for (const x of dong) {
      if (!x.hang) continue;
      const sl = Number(x.qty);
      if (!Number.isInteger(sl) || sl <= 0) { setErr(`Số lượng của «${x.hang.ten}» phải là số nguyên lớn hơn 0.`); return; }
      if (giaDong(x) == null) { setErr(`«${x.hang.ten}» chưa có giá bán theo đơn vị này, gõ đơn giá.`); return; }
      if (ckQuaTien(x, giaDong(x)!, sl)) { setErr(`Tiền CK của «${x.hang.ten}» lớn hơn thành tiền của dòng.`); return; }
      lines.push({ hang_id: x.hang.id, dvt: x.dvt, qty: sl, don_gia: giaDong(x)!, vat_pct: Number(x.vat) || 0, ...ckGui(x) });
    }
    if (lines.length === 0) { setErr("Chọn ít nhất một mặt hàng."); return; }
    setDang(true);
    setErr(null);
    try {
      const body = {
        customer_id: khach.customer_id, lines, valid_until: hieuLuc || null, terms_text: dieuKhoan.trim() || null,
        customer_note: ghiKhach.trim() || null, internal_note: ghiNoiBo.trim() || null,
        contact_id: khach.contact_id ?? null, delivery_address: khach.delivery_address ?? null,
      };
      const x = d ? await thuongMaiApi.suaBaoGia(token, d.id, body) : await thuongMaiApi.taoBaoGia(token, body);
      onChanged();
      if (!d) { onCreated?.(x.id); return; }
      setD(x);
      napForm(x);
      api.quotations.activity(token, x.id).then((r) => setHd(r.items)).catch(() => undefined);
    } catch (e) {
      setErr(loi(e, "Không lưu được báo giá."));
    } finally {
      setDang(false);
    }
  }

  async function chuyen(to: string, lyDo?: string) {
    if (!token || !d || dang) return;
    setDang(true);
    setErr(null);
    try {
      const x = await api.quotations.transition(token, d.id, { to_status: to, cancel_reason: lyDo ?? null });
      setD(x);
      napForm(x);
      setLyDoHuy(null);
      onChanged();
      api.quotations.activity(token, x.id).then((r) => setHd(r.items)).catch(() => undefined);
    } catch (e) {
      setErr(loi(e, "Không đổi được trạng thái báo giá."));
    } finally {
      setDang(false);
    }
  }

  if (!taoMoi && !d) {
    return (
      <main className="rdx-quote bgv">
        <button type="button" className="back" onClick={onClose}><ChevronLeft size={15} /> Danh sách</button>
        {err ? <div className="banner banner--error" role="alert">{err}</div> : <p className="dtm__lead">Đang tải…</p>}
      </main>
    );
  }

  const di = d?.allowed_transitions ?? [];
  const soDong = nhap ? dong.filter((x) => x.hang).length : d?.items.length ?? 0;
  const dieuKhoanDoc = dieuKhoan.split("\n").map((s) => s.trim()).filter(Boolean);
  const khoaVi = doi ? "Lưu thay đổi trước đã" : undefined;
  // Hàng chưa từng nhập lưu vốn 0: lấy 0 để trừ thì lãi bằng cả giá bán, nên tổng để trống (27/12/2026).
  const thieuVon = tongVon != null && !!d?.items.some((it) => !it.total_cost_snapshot);
  const lai = tongVon != null && !thieuVon ? tong.truoc - tongVon : null;

  return (
    <main className="rdx-quote bgv bgtm" aria-label={d ? `Báo giá ${d.code}` : "Tạo báo giá thương mại"}>
      <div className="dhead">
        <div>
          <button type="button" className="back" onClick={onClose} disabled={dang}><ChevronLeft size={15} /> Danh sách</button>
          <div className="titleline">
            <h1>{d ? d.code : "Báo giá thương mại mới"}</h1>
            {d && <StatusPill status={d.status} statuses={statuses} biTra={d.bi_tra_lai} tuChoi={d.bi_tu_choi} />}
          </div>
          {/* Số mặt hàng đã nằm ở đầu bảng Mặt hàng — dòng phụ chỉ còn NV phụ trách. */}
          {d?.salesperson_name && (
            <div className="subline"><span className="tag">NV phụ trách {d.salesperson_name}</span></div>
          )}
        </div>
        <div className="acts">
          {taoMoi ? (
            <>
              <Button variant="secondary" onClick={onClose} disabled={dang}>Hủy</Button>
              <Button variant="primary" onClick={() => void luu()} disabled={dang}>
                <Save size={15} /> {dang ? "Đang lưu…" : "Lưu báo giá"}
              </Button>
            </>
          ) : d && (
            <>
              {nhap && doi && (
                <Button variant="primary" onClick={() => void luu()} disabled={dang}>
                  <Save size={15} /> {dang ? "Đang lưu…" : "Lưu thay đổi"}
                </Button>
              )}
              <Button variant="secondary" onClick={() => setIn(true)} disabled={doi} title={khoaVi}>
                <Printer size={15} /> Xem bản in
              </Button>
              {suaDuoc && di.includes("cancelled") && (
                <Button variant="secondary" onClick={() => setLyDoHuy("")} disabled={dang}><Ban size={15} /> Hủy báo giá</Button>
              )}
              {suaDuoc && di.includes("rejected") && (
                <Button variant="secondary" onClick={() => void chuyen("rejected")} disabled={dang}><X size={15} /> Khách từ chối</Button>
              )}
              {suaDuoc && di.includes("accepted") && (
                // Nháp cũng ghi được Khách đồng ý (khách chốt ngay tại cửa hàng) nhưng việc chính lúc đó là
                // Gửi khách, nên chỉ thành nút chính khi báo giá đã gửi.
                <Button variant={d.status === "sent" ? "primary" : "secondary"} onClick={() => void chuyen("accepted")}
                  disabled={dang}><Check size={15} /> Khách đồng ý</Button>
              )}
              {suaDuoc && di.includes("sent") && (
                <Button variant="accent" onClick={() => void chuyen("sent")} disabled={dang || doi} title={khoaVi}>
                  <Send size={15} /> Gửi khách
                </Button>
              )}
              {d.order_id != null && d.order_no && xemDon && navigate && (
                <Button variant="secondary" onClick={() => navigate("don-hang-thuong-mai", { openOrderId: d.order_id })}>
                  <ArrowRight size={15} /> Xem đơn {d.order_no}
                </Button>
              )}
              {lenDonDuoc && navigate && d.status === "accepted" && d.order_id == null && (
                <Button variant="primary" disabled={dang} onClick={() => navigate("don-hang-thuong-mai", { taoTuBaoGia: d.id })}>
                  <ArrowRight size={15} /> Tạo đơn thương mại
                </Button>
              )}
            </>
          )}
        </div>
      </div>

      {err && <div className="banner banner--error" role="alert" style={{ marginBottom: "14px" }}>{err}</div>}
      {d?.status === "draft" && suaDuoc && !doi && (
        <div className="banner banner--info bgtm__nhac" role="status">
          Bấm Xem bản in để in hoặc lưu PDF gửi khách, gửi xong bấm Gửi khách để ghi lại.
        </div>
      )}
      {d?.cancel_reason && <div className="banner banner--error" role="status" style={{ marginBottom: "14px" }}>Lý do hủy: {d.cancel_reason}</div>}

      <DaiKhachHang
        giaTri={khach}
        ghiChu={ghiNoiBo || null}
        onDoi={nhap ? doiKhach : undefined}
        khoa={dang}
      />

      <div className="g2">
        <div className="panel bg-dong-panel">
          <div className="panel__hd">
            <h3><Table size={16} /> Mặt hàng</h3>
            {soDong > 0 && <span className="tag">{soDong} mặt hàng</span>}
          </div>
          <div className="bg-dong-cuon">
            <table className={`bg-dong bgtm__bang${nhap ? " is-nhap" : ""}`}>
              <thead>
                <tr>
                  <th>Mặt hàng</th>
                  <th>Đơn vị</th>
                  <th className="num">Số lượng</th>
                  <th className="num">Đơn giá</th>
                  <th className="num" title="Chiết khấu theo % hoặc số tiền cả dòng, trừ thẳng vào thành tiền, VAT tính sau chiết khấu">Chiết khấu</th>
                  <th className="num">VAT %</th>
                  <th className="num">Thành tiền</th>
                  {!nhap && tongVon != null && <th className="num" title="Giá nhập bình quân các lô × số lượng">Giá vốn</th>}
                  {!nhap && tongVon != null && <th className="num">Lãi</th>}
                  {nhap && <th aria-label="Xoá dòng" />}
                </tr>
              </thead>
              <tbody>
                {nhap ? dong.map((x) => {
                  if (!x.hang) {
                    return (
                      <tr key={x.khoa} className="bgtm__dong-moi">
                        <td className="dtm__c-hang" data-khong-goi-y="">
                          <ChonHang value={null} goiY="Gõ mã hoặc tên để thêm hàng"
                            onChange={(h, dvt) => sua(x.khoa, { hang: h, dvt, gia: "" })} />
                        </td>
                        <td colSpan={7} />
                      </tr>
                    );
                  }
                  const g = giaDong(x);
                  const sl = Number(x.qty) || 0;
                  return (
                    <tr key={x.khoa}>
                      <td className="dtm__c-hang" data-khong-goi-y="">
                        <ChonHang value={x.hang} onChange={(h, dvt) => sua(x.khoa, { hang: h, dvt, gia: "" })} />
                      </td>
                      <td>
                        <select className="dhb__input" aria-label="Đơn vị" value={x.dvt}
                          onChange={(e) => sua(x.khoa, { dvt: e.target.value, gia: "" })}>
                          {dvtCua(x.hang).map((m) => <option key={m} value={m}>{tenDvt(m)}</option>)}
                        </select>
                      </td>
                      <td className="num">
                        <input className="dhb__input dhb__text-right" inputMode="numeric" aria-label="Số lượng" value={x.qty}
                          onChange={(e) => sua(x.khoa, { qty: chuSo(e.target.value) })} />
                      </td>
                      <td className="num">
                        <OGoDinhDang className="dhb__input dhb__text-right" inputMode="numeric" aria-label="Đơn giá"
                          placeholder={giaKhai(x) != null ? soVN(giaKhai(x)!) : "Gõ giá"}
                          value={tienO(x.gia)} onChange={(e) => sua(x.khoa, { gia: chuSo(e.target.value) })} />
                      </td>
                      <td className="num">
                        <OCk d={x} goc={g == null ? null : g * sl} onDoi={(p) => sua(x.khoa, p)} />
                      </td>
                      <td className="num">
                        <input className="dhb__input dhb__text-right" inputMode="numeric" aria-label="VAT" value={x.vat}
                          onChange={(e) => sua(x.khoa, { vat: chuSo(e.target.value).slice(0, 3) })} />
                      </td>
                      <td className="num strong">{g == null ? "—" : soVN(thanhTienDong(g, sl, x.ck, x.ckKieu))}</td>
                      <td>
                        <button type="button" className="tdtm__xoa" aria-label="Xoá dòng" title="Xoá dòng"
                          onClick={() => { setDong((ds) => ds.filter((y) => y.khoa !== x.khoa)); setDoi(true); }}>×</button>
                      </td>
                    </tr>
                  );
                }) : d!.items.map((it) => {
                  const pct = it.discount_percent ?? 0;
                  const von = it.total_cost_snapshot as number | null;
                  return (
                    <tr key={it.id}>
                      <td><span className="pname">{it.product_name}</span></td>
                      <td>{it.unit}</td>
                      <td className="num">{soVN(it.quantity)}</td>
                      <td className="num">{soVN(it.unit_price)}</td>
                      <td className="num">
                        {pct > 0 ? `${pct.toLocaleString("vi-VN")}%` : it.discount_amount > 0 ? soVN(it.discount_amount) : "—"}
                      </td>
                      <td className="num">{soVN(it.vat_percent)}</td>
                      <td className="num strong">{soVN(it.selling_price)}</td>
                      {tongVon != null && <td className="num muted">{von ? soVN(von) : "Chưa có giá nhập"}</td>}
                      {tongVon != null && <td className="num">{von ? soVN(it.selling_price - von) : "—"}</td>}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="stack">
          <div className="panel terms-redesign-panel">
            <div className="panel__hd">
              <div className="terms-hd-title">
                <h3><FileText size={18} className="terms-hd-icon" /> Điều khoản &amp; Hiệu lực báo giá</h3>
                <span className="terms-badge-pill">{nhap ? "Đang mở chỉnh sửa" : "Bản đã khóa"}</span>
              </div>
            </div>
            <div className="terms">
              <div className="terms-section">
                <div className="terms-section__title">
                  <span className="terms-section__lbl">Điều khoản áp dụng (Gửi khách hàng)</span>
                  <span className="terms-section__hint">Hiển thị trên bản in báo giá</span>
                </div>
                {nhap ? (
                  <textarea className="terms-textarea" rows={7} maxLength={5000} aria-label="Điều khoản" value={dieuKhoan}
                    placeholder="Mỗi dòng là một điều khoản, bản in tự đánh số 1, 2, 3…"
                    onChange={(e) => { setDieuKhoan(e.target.value); setDoi(true); }} />
                ) : dieuKhoanDoc.length ? (
                  <div className="terms-read-list">
                    {dieuKhoanDoc.map((t, i) => (
                      <div key={i} className="terms-read-item">
                        <span className="terms-item-num">{i + 1}</span>
                        <span className="terms-item-text">{t}</span>
                      </div>
                    ))}
                  </div>
                ) : <p className="dtm__lead">Không có điều khoản.</p>}
              </div>

              <div className="terms-validity-bar">
                <div className="validity-pill-box">
                  <div className="validity-icon"><Calendar size={15} /></div>
                  <div className="validity-info">
                    <span className="validity-lbl">Hạn hiệu lực báo giá</span>
                    <div className="validity-val-row">
                      {nhap ? (
                        <ChonNgay className="datepill-edit" aria-label="Hạn hiệu lực báo giá" value={hieuLuc}
                          onChange={(v) => { setHieuLuc(v); setDoi(true); }} />
                      ) : (
                        <span className="validity-date-str">{ngayVN(hieuLuc) || "Chưa đặt"}</span>
                      )}
                    </div>
                    {taoMoi && !hieuLuc && <span className="terms-section__hint">Để trống thì hiệu lực 30 ngày kể từ hôm nay.</span>}
                  </div>
                </div>
              </div>

              <div className="terms-section bgtm__ghi-khach">
                <div className="terms-section__title">
                  <span className="terms-section__lbl">Ghi chú gửi khách</span>
                </div>
                {nhap ? (
                  <textarea className="terms-textarea" rows={2} maxLength={1000} aria-label="Ghi chú gửi khách" value={ghiKhach}
                    onChange={(e) => { setGhiKhach(e.target.value); setDoi(true); }} />
                ) : <p className="dtm__lead">{ghiKhach || "Không có ghi chú."}</p>}
              </div>
            </div>
          </div>

          {d && (
            <div className="panel">
              <div className="panel__hd"><h3><History size={16} /> Lịch sử</h3></div>
              <div className="bgtm__ls-khung">
                {hd.length === 0 ? <p className="dtm__lead">Chưa có thao tác.</p> : (
                  <ul className="bgtm__ls">
                    {hd.map((a, i) => (
                      <li key={i}>
                        <span>{NHAN_HOAT_DONG[a.action] ?? a.detail}</span>
                        <small>{a.actor_name ?? ""} {new Date(a.at).toLocaleString("vi-VN")}</small>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="stack">
          <div className="dk">
            <div className="dk__hd"><div className="dk__eyebrow"><DollarSign size={13} /> Tổng gồm VAT</div></div>
            <div className="dk__big">{soVN(tong.tong)}<span className="u">đ</span></div>
            <div className="dk__rows">
              <div className="drow"><span className="k">Tiền hàng</span><span className="v">{soVN(tong.hang)} đ</span></div>
              {tong.ck > 0 && <div className="drow"><span className="k">Chiết khấu</span><span className="v">−{soVN(tong.ck)} đ</span></div>}
              <div className="drow"><span className="k">Trước VAT</span><span className="v">{soVN(tong.truoc)} đ</span></div>
              <div className="drow"><span className="k">VAT</span><span className="v">{soVN(tong.vat)} đ</span></div>
              {tongVon != null && <div className="drow"><span className="k">Giá vốn</span><span className="v">{thieuVon ? "—" : `${soVN(tongVon)} đ`}</span></div>}
              {tongVon != null && (
                <div className="drow profit"><span className="k">Lãi trước VAT</span><span className="v">{lai == null ? "—" : `${lai >= 0 ? "+" : ""}${soVN(lai)} đ`}</span></div>
              )}
              {thieuVon && <div className="drow"><span className="k">Thiếu giá vốn của hàng chưa nhập.</span></div>}
            </div>
          </div>
        </div>
      </div>

      {lyDoHuy != null && d && (
        <div className="bg__overlay" onClick={() => setLyDoHuy(null)}>
          <div className="card bg__dialog" style={{ maxWidth: "460px" }} onClick={(e) => e.stopPropagation()}>
            <div className="bg__dialog-head">
              <h2>Hủy báo giá {d.code}</h2>
              <button type="button" className="bg__close" onClick={() => setLyDoHuy(null)} aria-label="Đóng"><X size={18} /></button>
            </div>
            <div className="bg__dialog-body">
              <label className="dtm__o">
                <span>Lý do hủy</span>
                <textarea className="dhb__input" autoFocus maxLength={500} rows={3} value={lyDoHuy}
                  onChange={(e) => setLyDoHuy(e.target.value)} />
              </label>
            </div>
            <div className="bg__dialog-actions">
              <Button variant="ghost" onClick={() => setLyDoHuy(null)} disabled={dang}>Thôi</Button>
              <Button variant="danger" disabled={dang || !lyDoHuy.trim()} onClick={() => void chuyen("cancelled", lyDoHuy.trim())}>
                Hủy báo giá
              </Button>
            </div>
          </div>
        </div>
      )}
      {in_ && d && <QuotationPrintModal d={d} canDownload={suaDuoc} thuongMai onClose={() => setIn(false)} />}
    </main>
  );
}
