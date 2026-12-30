// Trang MỘT LỆNH của màn Sản xuất tại xưởng (làm lại 15/12/2026). Từ trên xuống:
//   đầu lệnh khối tối gánh luôn đường đi (về danh sách, lệnh trước / sau) và nút In phiếu công nghệ của cả lệnh;
//   khối Công đoạn: tuyến các bước rồi phần của bước đang chọn, thao tác nằm ngay trong phần đó (xem BuocDangChon);
//   Vật tư (một dòng một món, hai nút ở đầu khối); Quy cách in (khuôn cũ); Tệp (chỉ khi có).
// Lệnh trước / sau do máy chủ tính trên đúng tập đang lọc nên đi qua được ranh giới trang.
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "../../api/client";
import { sxxApi, type LanCan, type LenhXuongChiTiet, type LocLenhXuong } from "../../api/sanXuatXuong";
import { useAuth } from "../../auth/useAuth";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icons";
import { num } from "../keHoachSxShared";
import { ThsxQuyCachThe } from "../ThsxQuyCach";
import { ThsxTepLenh } from "../ThsxTepLenh";
import { ngayDayDu } from "../loc-san-xuat/ngay";
import { nhanDonVi } from "../lsxBuoc";
import { VatTuSection, vtTinhTrang } from "../ThsxExecPanels";
import { ChuoiCongDoan, PhanCuaBuoc, buocMacDinh, useCtBuoc } from "./BuocDangChon";
import type { NhapTungNguoi } from "./GhiTungNguoi";
import { useHanhDongXuong } from "./useHanhDongXuong";

/** Hạn giao so với hôm nay, chỉ đếm ngày lịch: số ngày âm là đã quá hạn. */
export function soNgayConLai(han: string | null, homNay = new Date()): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(han ?? "");
  if (!m) return null;
  const h = Date.UTC(+m[1], +m[2] - 1, +m[3]);
  return Math.round((h - Date.UTC(homNay.getFullYear(), homNay.getMonth(), homNay.getDate())) / 86_400_000);
}

export function ChiTietLenhXuong({
  lsxId, banGiay, loc, eventTick, onMo, onXemCongViec,
}: {
  lsxId: number;
  /** Phiên bản in trên phiếu giấy vừa quét. */
  banGiay?: number;
  loc: LocLenhXuong;
  eventTick?: number;
  /** Mở lệnh khác (id) hoặc về danh sách (null). */
  onMo: (id: number | null) => void;
  /** Báo công đoạn đang chọn: người vừa tự gửi đề nghị vật tư không nhận thêm toast SSE của chính mình. */
  onXemCongViec?: (id: number | null) => void;
}) {
  const { token } = useAuth();
  const [lenh, setLenh] = useState<LenhXuongChiTiet | null>(null);
  const [lan, setLan] = useState<LanCan | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [chon, setChon] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  const [loiIn, setLoiIn] = useState<string | null>(null);
  const [soTep, setSoTep] = useState<number | null>(null);
  const [ngayGhi, setNgayGhi] = useState<string | undefined>(undefined);
  const khoNhap = useState<Record<number, NhapTungNguoi>>({});
  const xoaNhap = khoNhap[1];
  const daChon = useRef<number | null>(null);
  // Vừa Kết thúc một bước: lần nạp lại kế tiếp chọn sang bước cần làm tiếp.
  const chonLai = useRef(false);

  const nap = useCallback(() => {
    if (!token) return Promise.resolve();
    return sxxApi.chiTiet(token, lsxId)
      .then((r) => { setLenh(r); setLoi(null); })
      .catch((e) => setLoi(e instanceof ApiError ? e.message : "Không tải được lệnh."));
  }, [token, lsxId]);
  const xong = useCallback(() => { setTick((t) => t + 1); }, []);
  const hd = useHanhDongXuong(xong);
  const { ct } = useCtBuoc(chon, tick + (eventTick ?? 0));

  useEffect(() => { daChon.current = null; setLenh(null); setChon(null); setSoTep(null); xoaNhap({}); }, [lsxId, xoaNhap]);
  useEffect(() => { void nap(); }, [nap, tick, eventTick]);
  useEffect(() => {
    onXemCongViec?.(chon);
    return () => onXemCongViec?.(null);
  }, [onXemCongViec, chon]);
  const khoaLoc = JSON.stringify(loc);
  useEffect(() => {
    if (!token) return;
    sxxApi.lanCan(token, lsxId, loc).then(setLan).catch(() => setLan(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, lsxId, khoaLoc]);

  // Mở lệnh lần đầu (hoặc vừa kết thúc một bước): chọn sẵn bước người này cần thao tác tiếp (xem `buocMacDinh`).
  useEffect(() => {
    if (!lenh) return;
    if (daChon.current === lenh.lsx_id && !chonLai.current) return;
    daChon.current = lenh.lsx_id;
    chonLai.current = false;
    setChon(buocMacDinh(lenh.buoc, lenh.quyen));
  }, [lenh]);

  const cvDau = lenh?.buoc[0]?.cong_viec_id;
  useEffect(() => {
    if (!token || cvDau == null) return;
    let bo = false;
    api.sanXuat.tepLenh(token, cvDau)
      .then((r) => { if (!bo) setSoTep(r.reduce((t, n) => t + n.items.length, 0)); })
      .catch(() => { if (!bo) setSoTep(null); });
    return () => { bo = true; };
  }, [token, cvDau, eventTick]);

  async function inPhieu() {
    if (!token) return;
    setLoiIn(null);
    try {
      const url = await api.lenhSanXuat.phieuCongNghePdf(token, lsxId);
      const w = window.open(url, "_blank");
      if (!w) { URL.revokeObjectURL(url); setLoiIn("Trình duyệt đã chặn cửa sổ mới. Cho phép mở cửa sổ rồi bấm lại."); return; }
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      setLoiIn(e instanceof ApiError && e.status === 403
        ? "Bạn không có quyền in phiếu của lệnh này." : "Không in được phiếu công nghệ. Thử lại sau.");
    }
  }

  if (loi) {
    return (
      <section className="sxx-ct">
        {/* Bọc lại: khối là cột flex, để trần thì nút kéo hết bề ngang. */}
        <div><Button variant="ghost" onClick={() => onMo(null)}>Về danh sách</Button></div>
        <p className="lds-do">{loi}</p>
      </section>
    );
  }
  if (!lenh) return <section className="sxx-ct"><p className="lds-mu3">Đang tải lệnh…</p></section>;

  const buoc = lenh.buoc.find((b) => b.cong_viec_id === chon) ?? null;
  const dvLenh = lenh.don_vi;

  // Vật tư: một dòng = một món của một bước (nguyên số của tab Vật tư cũ, máy chủ không cộng gộp).
  const nhieuBuoc = lenh.vat_tu.filter((b) => b.vat_tu_cap.doi_chieu.length > 0).length > 1;
  const dongVt = lenh.vat_tu.flatMap((b) => b.vat_tu_cap.doi_chieu.map((d) => {
    const t = vtTinhTrang(d, b.vat_tu_cap.cac_de_nghi);
    const dv = nhanDonVi(d.dvt);
    const dvGoc = nhanDonVi(d.dvt_goc);
    const thieu = !d.nhan_tu && d.lech_thuc_te < 0 ? -d.lech_thuc_te : 0;
    const du = t.loai === "khop" || t.loai === "lech_kh";
    let phu: string;
    if (d.nhan_tu) phu = `Nhận từ ${d.nhan_tu}`;
    else if (d.sl_thuc_xuat > 0) phu = `Đã xuất ${num(d.sl_thuc_xuat)} ${dvGoc}${thieu > 0 && !du ? `. Còn thiếu ${num(thieu)} ${dvGoc}` : ""}`;
    else if (d.sl_yeu_cau > 0) phu = `Đã xin ${num(d.sl_yeu_cau)} ${dv}`;
    else phu = `Kế hoạch ${num(d.sl_ke_hoach)} ${dv}`;
    return {
      khoa: `${b.cong_viec_id}|${d.hang_loai}|${d.hang_id}|${d.kho_rong}|${d.kho_dai}|${d.don_vi_goc}`,
      ten: d.ten, kho: d.kho_rong > 0 ? `${num(d.kho_rong)} × ${num(d.kho_dai)}` : null,
      buoc: nhieuBuoc ? b.buoc : null, du, nhanTu: !!d.nhan_tu, phu,
      chip: du ? { mau: "la", chu: "Đủ" } : { mau: t.mau as string, chu: t.txt },
    };
  }));
  const canXin = dongVt.filter((d) => !d.nhanTu);
  const soDu = canXin.filter((d) => d.du).length;
  const tomTat = canXin.length > 0 ? (soDu === canXin.length ? "Đủ cả" : `${soDu}/${canXin.length} món đủ`) : undefined;
  const danhSachVt = dongVt.length === 0 ? null : (
    <ul className="sxx-vt">
      {dongVt.map((d) => (
        <li key={d.khoa} className="sxx-vt__dong">
          <span className={`sxx-vt__o${d.du ? " du" : ""}`} aria-hidden="true">{d.du && <Icon name="check" size={14} />}</span>
          <span className="sxx-vt__ten">
            {d.ten}
            {d.kho && <span className="sxx-vt__tg">{d.kho}</span>}
            {d.buoc && <span className="sxx-vt__tg">{d.buoc}</span>}
          </span>
          <span className="sxx-vt__phu">{d.phu}</span>
          {!d.nhanTu ? (
            <span className={`sxx-tinh sxx-tinh--${d.chip.mau}`}>{d.chip.chu}</span>
          ) : <span />}
        </li>
      ))}
    </ul>
  );

  const ngayCon = lenh.trang_thai === "hoan_thanh" ? null : soNgayConLai(lenh.han_giao);
  const nav = (id: number | null | undefined) => { if (id != null) onMo(id); };
  return (
    <section className="sxx-ct" aria-label={`Lệnh ${lenh.ma ?? ""}`}>
      <header className="sxx-dau">
        <div className="sxx-dau__nav">
          <button type="button" className="sxx-dn" onClick={() => onMo(null)}>
            <Icon name="arrowRight" size={15} className="sxx-rot180" /><span>Danh sách lệnh</span>
          </button>
          <span className="sxx-gian" />
          {lan?.vi_tri != null && lan.tong > 1 && (
            <span className="sxx-dau__vitri" title="Vị trí trong danh sách đang lọc">{lan.vi_tri}/{lan.tong}</span>
          )}
          <button type="button" className="sxx-dn sxx-dn--o" title="Lệnh trước" aria-label="Lệnh trước"
            disabled={lan?.truoc_id == null} onClick={() => nav(lan?.truoc_id)}>
            <Icon name="chevron" size={16} className="sxx-rot90" /><span className="sxx-dn__chu">Lệnh trước</span>
          </button>
          <button type="button" className="sxx-dn sxx-dn--o" title="Lệnh sau" aria-label="Lệnh sau"
            disabled={lan?.sau_id == null} onClick={() => nav(lan?.sau_id)}>
            <span className="sxx-dn__chu">Lệnh sau</span><Icon name="chevron" size={16} className="sxx-rotm90" />
          </button>
        </div>
        <div className="sxx-dau__than">
          <div className="sxx-dau__trai">
            <h2>
              <span>{lenh.san_pham}</span>
              <span className="sxx-dau__ma">{lenh.ma}</span>
              {lenh.gap && <span className="sxx-chipd sxx-chipd--do"><i />Gấp</span>}
            </h2>
            <dl className="sxx-dau__meta">
              <div><dt>Đơn hàng</dt><dd>{lenh.don ?? "—"}</dd></div>
              <div><dt>Khách hàng</dt><dd>{lenh.khach ?? "—"}</dd></div>
            </dl>
          </div>
          <dl className="sxx-dau__so">
            <div><dt>Số lượng</dt><dd>{lenh.so_luong != null ? num(lenh.so_luong) : "—"}<small>{lenh.don_vi ?? ""}</small></dd></div>
            <div>
              <dt>Hạn giao</dt>
              <dd>
                {ngayDayDu(lenh.han_giao)}
                {ngayCon != null && ngayCon < 0 && <span className="sxx-chipd sxx-chipd--do">quá {-ngayCon} ngày</span>}
                {ngayCon === 0 && <span className="sxx-chipd sxx-chipd--vang">đến hạn hôm nay</span>}
                {ngayCon != null && ngayCon > 0 && ngayCon <= 3 && <span className="sxx-chipd sxx-chipd--vang">còn {ngayCon} ngày</span>}
              </dd>
            </div>
          </dl>
          <div className="sxx-dau__in">
            <button type="button" className="sxx-nut sxx-nut--chinh" onClick={() => void inPhieu()}>
              <Icon name="printer" size={20} /><span>In phiếu công nghệ</span>
            </button>
            {loiIn && <p className="sxx-dau__loi" role="alert">{loiIn}</p>}
          </div>
        </div>
      </header>

      {banGiay != null && lenh.phien_ban != null && banGiay < lenh.phien_ban && (
        <div className="banner banner--warn" role="status">
          Phiếu giấy là bản {banGiay}, lệnh nay là bản {lenh.phien_ban}. In lại phiếu trước khi ghi.
        </div>
      )}

      <section className="sxx-khoi sxx-cdk" aria-label="Công đoạn">
        <h2 className="sxx-khoi__tieu">Công đoạn</h2>
        {lenh.buoc.length === 0
          ? <p className="lds-mu3">Lệnh này chưa xuống xưởng.</p>
          : <ChuoiCongDoan buoc={lenh.buoc} chon={chon} onChon={setChon} />}
        {buoc && (
          <PhanCuaBuoc buoc={buoc} ct={ct && ct.cong_viec.id === chon ? ct : null} tick={tick + (eventTick ?? 0)} hd={hd}
            duocGhi={lenh.quyen.confirm_output} donViTinhLenh={dvLenh} ngayGhi={ngayGhi} onNgayGhi={setNgayGhi}
            khoNhap={khoNhap} onDaKetThuc={() => { chonLai.current = true; }} />
        )}
      </section>

      {ct && ct.cong_viec.id === chon ? (
        <VatTuSection chiTiet={ct} canAssign={!!(ct.quyen as Record<string, boolean | undefined>).warehouse}
          busy={hd.busy} exec={hd.exec} tenTo={buoc?.to ?? ""} dauDuong="Sản xuất tại xưởng"
          kieuXuong tenBuoc={buoc?.ten ?? undefined} giua={danhSachVt} tomTat={tomTat} />
      ) : dongVt.length > 0 && (
        <section className="sxx-khoi sxx-vtk" aria-label="Vật tư">
          <div className="sxx-khoi__dau"><h2 className="sxx-khoi__tieu">Vật tư</h2>
            {tomTat && <span className="sxx-khoi__tom">{tomTat}</span>}</div>
          {danhSachVt}
        </section>
      )}

      {lenh.quy_cach != null && (
        <section className="sxx-khoi sxx-qc" aria-label="Quy cách in">
          <ThsxQuyCachThe qc={lenh.quy_cach as never} trongNgan tieuDe="Quy cách in" />
        </section>
      )}

      {(soTep ?? 0) > 0 && cvDau != null && (
        <section className="sxx-khoi sxx-tep" aria-label="Tệp của lệnh"><ThsxTepLenh congViecId={cvDau} /></section>
      )}

      {hd.toast && <div className="thsx-toast" role="status">{hd.toast}</div>}
    </section>
  );
}
