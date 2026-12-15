// Trang MỘT LỆNH của màn Sản xuất tại xưởng, bám ảnh tham khảo (mockup `san-xuat-tai-xuong-bam-anh.html`):
//   hàng đầu (Quay lại danh sách, Lệnh trước / sau) · đầu lệnh khối tối · cột trái: chuỗi công đoạn kèm phần của
//   bước đang chọn, rồi Vật tư danh sách tích · cột phải: khung Thao tác · dưới cùng: Quy cách in (khuôn cũ),
//   Tệp (chỉ khi có). Lệnh trước / sau do máy chủ tính trên đúng tập đang lọc nên đi qua được ranh giới trang.
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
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
import { NHAN_TRANG_THAI } from "./DanhSachLenhXuong";
import { PhanCuaBuoc, ThaoTac, mocNgayGio, useCtBuoc } from "./BuocDangChon";
import { useHanhDongXuong } from "./useHanhDongXuong";

const MAU_LENH: Record<string, string> = { chua_bat_dau: "slate", dang_lam: "cyan", tam_dung: "vang", hoan_thanh: "la" };
const NHAN_THE: Record<string, string> = { released: "Chưa làm", running: "Đang làm", paused: "Tạm dừng", completed: "Xong" };
const KIEU_THE: Record<string, string> = { released: "cho", running: "dang", paused: "dang", completed: "xong" };

/** "còn 3 ngày" / "quá 2 ngày" / "hết hạn hôm nay": chỉ đếm ngày lịch, không ước lượng. */
function conNgay(han: string | null): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(han ?? "");
  if (!m) return null;
  const h = Date.UTC(+m[1], +m[2] - 1, +m[3]);
  const t = new Date();
  const d = Math.round((h - Date.UTC(t.getFullYear(), t.getMonth(), t.getDate())) / 86_400_000);
  return d > 0 ? `còn ${d} ngày` : d === 0 ? "đến hạn hôm nay" : `quá ${-d} ngày`;
}

export function ChiTietLenhXuong({
  lsxId, loc, eventTick, onMo, onXemCongViec,
}: {
  lsxId: number;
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
  const daChon = useRef<number | null>(null);
  const chuoiRef = useRef<HTMLDivElement>(null);

  const nap = useCallback(() => {
    if (!token) return Promise.resolve();
    return sxxApi.chiTiet(token, lsxId)
      .then((r) => { setLenh(r); setLoi(null); })
      .catch((e) => setLoi(e instanceof ApiError ? e.message : "Không tải được lệnh."));
  }, [token, lsxId]);
  const xong = useCallback(() => { setTick((t) => t + 1); }, []);
  const hd = useHanhDongXuong(xong);
  const { ct } = useCtBuoc(chon, tick + (eventTick ?? 0));

  useEffect(() => { daChon.current = null; setLenh(null); setChon(null); setSoTep(null); }, [lsxId]);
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

  // Mở lệnh lần đầu: chọn sẵn công đoạn đang làm (hoặc công đoạn đầu chưa xong) để khỏi bấm thêm.
  useEffect(() => {
    if (!lenh || daChon.current === lenh.lsx_id) return;
    daChon.current = lenh.lsx_id;
    const dich = lenh.buoc.find((b) => b.trang_thai === "running")
      ?? lenh.buoc.find((b) => b.trang_thai === "paused")
      ?? lenh.buoc.find((b) => b.trang_thai !== "completed")
      ?? lenh.buoc[lenh.buoc.length - 1];
    setChon(dich?.cong_viec_id ?? null);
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

  // Điện thoại: chuỗi thẻ cuộn ngang, đưa thẻ đang chọn vào tầm nhìn.
  useEffect(() => {
    const ch = chuoiRef.current;
    const on = ch?.querySelector<HTMLElement>(".sxx-cd.on");
    if (ch && on && window.innerWidth <= 640 && ch.scrollWidth > ch.clientWidth) ch.scrollLeft = on.offsetLeft - ch.offsetLeft - 16;
  }, [chon, lenh?.lsx_id, lenh?.buoc.length]);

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
        <Button variant="ghost" onClick={() => onMo(null)}>Về danh sách</Button>
        <p className="lds-do">{loi}</p>
      </section>
    );
  }
  if (!lenh) return <section className="sxx-ct"><p className="lds-mu3">Đang tải lệnh…</p></section>;

  const k = lenh.buoc.findIndex((b) => b.cong_viec_id === chon);
  const buoc = k >= 0 ? lenh.buoc[k] : null;
  const dvLenh = lenh.don_vi;

  // Một dòng vật tư = một món của một bước (nguyên số của tab Vật tư cũ, máy chủ không cộng gộp).
  const nhieuBuoc = lenh.vat_tu.filter((b) => b.vat_tu_cap.doi_chieu.length > 0).length > 1;
  const dongVt = lenh.vat_tu.flatMap((b) => b.vat_tu_cap.doi_chieu.map((d) => {
    const t = vtTinhTrang(d, b.vat_tu_cap.cac_de_nghi);
    const dv = nhanDonVi(d.dvt);
    const dvGoc = nhanDonVi(d.dvt_goc);
    const thieu = !d.nhan_tu && d.lech_thuc_te < 0 ? -d.lech_thuc_te : 0;
    const du = t.loai === "khop" || t.loai === "lech_kh";
    let phu: string;
    if (d.nhan_tu) phu = `Nhận từ ${d.nhan_tu}`;
    else if (d.sl_thuc_xuat > 0) phu = `Đã xuất ${num(d.sl_thuc_xuat)} ${dvGoc}.${thieu > 0 && !du ? ` Còn thiếu ${num(thieu)} ${dvGoc}.` : ""}`;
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
  const tomTat = canXin.length > 0 ? `${canXin.filter((d) => d.du).length}/${canXin.length} đủ` : undefined;
  const danhSachVt = dongVt.length === 0 ? null : (
    <div className="sxx-vt">
      {dongVt.map((d) => (
        <div key={d.khoa} className="sxx-vt__dong">
          <span className={`sxx-vt__o${d.du ? " du" : ""}`} aria-hidden="true">{d.du && <Icon name="check" size={18} />}</span>
          <div className="sxx-vt__nd">
            <div className="sxx-vt__ten">
              {d.ten}
              {(d.kho || d.buoc) && (
                <span className="sxx-vt__tgs">
                  {d.kho && <span className="sxx-vt__tg">{d.kho}</span>}
                  {d.buoc && <span className="sxx-vt__tg">{d.buoc}</span>}
                </span>
              )}
            </div>
            <div className="sxx-vt__phu">{d.phu}</div>
          </div>
          {!d.nhanTu && (
            <span className={`sxx-tinh sxx-tinh--${d.chip.mau}`}>
              {d.chip.chu === "Đủ" ? <Icon name="check" size={13} /> : d.chip.chu === "Chờ kho" ? <Icon name="clock" size={13} /> : null}
              {d.chip.chu}
            </span>
          )}
        </div>
      ))}
    </div>
  );

  const han = conNgay(lenh.han_giao);
  return (
    <section className="sxx-ct" aria-label={`Lệnh ${lenh.ma ?? ""}`}>
      <div className="sxx-nav">
        <button type="button" className="sxx-nb" onClick={() => onMo(null)}>
          <Icon name="arrowRight" size={16} className="sxx-rot180" />
          <span>Quay lại<span className="sxx-chudai"> danh sách</span></span>
        </button>
        <span className="sxx-nav__sep" aria-hidden="true" />
        <button type="button" className="sxx-nb sxx-nb--nho" title="Lệnh trước" disabled={lan?.truoc_id == null}
          onClick={() => lan?.truoc_id != null && onMo(lan.truoc_id)}>
          <Icon name="chevron" size={16} className="sxx-rot90" /><span className="sxx-chu">Lệnh trước</span>
        </button>
        <button type="button" className="sxx-nb sxx-nb--nho" title="Lệnh sau" disabled={lan?.sau_id == null}
          onClick={() => lan?.sau_id != null && onMo(lan.sau_id)}>
          <span className="sxx-chu">Lệnh sau</span><Icon name="chevron" size={16} className="sxx-rotm90" />
        </button>
      </div>

      <header className="sxx-dau">
        <div className="sxx-dau__trai">
          <div className="sxx-dau__chip">
            <span className={`sxx-chipd sxx-chipd--${MAU_LENH[lenh.trang_thai] ?? "slate"}`}><i />{NHAN_TRANG_THAI[lenh.trang_thai] ?? lenh.trang_thai}</span>
            {lenh.gap && <span className="sxx-chipd sxx-chipd--do"><i />Gấp</span>}
          </div>
          <h2>{lenh.san_pham}<span className="sxx-dau__ma">{lenh.ma}</span></h2>
          <div className="sxx-dau__meta">
            <span><span className="sxx-dau__nhan">Đơn hàng</span>{lenh.don ?? "—"}</span>
            <span><span className="sxx-dau__nhan">Khách hàng</span>{lenh.khach ?? "—"}</span>
          </div>
        </div>
        <div className="sxx-dau__phai">
          <div className="sxx-hopso"><div className="sxx-hopso__nhan">Số lượng</div>
            <div className="sxx-hopso__so">{lenh.so_luong != null ? num(lenh.so_luong) : "—"}<small>{lenh.don_vi ?? ""}</small></div></div>
          <div className="sxx-hopso"><div className="sxx-hopso__nhan">Hạn giao</div>
            <div className="sxx-hopso__so">{ngayDayDu(lenh.han_giao)}</div>
            {han && lenh.trang_thai !== "hoan_thanh" && <div className="sxx-hopso__phu">{han}</div>}</div>
        </div>
      </header>

      <div className="sxx-luoi">
        <div className="sxx-cot sxx-cot--trai">
          <section className="sxx-khoi" aria-label="Công đoạn">
            <div className="sxx-khoi__dau"><Icon name="route" size={18} /><h2>Công đoạn</h2></div>
            <div className="sxx-chuoi" ref={chuoiRef}>
              {lenh.buoc.map((b, i) => {
                const truoc = i > 0 ? lenh.buoc[i - 1] : null;
                const kieu = KIEU_THE[b.trang_thai] ?? "cho";
                let moc: string | null = null;
                if (b.la_thue_ngoai) moc = "Gia công ngoài";
                else if (b.trang_thai === "completed") moc = mocNgayGio(b.ket_thuc_luc) ? `Kết thúc ${mocNgayGio(b.ket_thuc_luc)}` : null;
                else if (b.trang_thai === "running" || b.trang_thai === "paused") moc = mocNgayGio(b.bat_dau_luc) ? `Bắt đầu ${mocNgayGio(b.bat_dau_luc)}` : null;
                else if (truoc && truoc.trang_thai !== "completed") moc = `Chờ hàng từ ${truoc.ten}`;
                return (
                  <Fragment key={b.cong_viec_id}>
                    {i > 0 && <span className="sxx-mui" aria-hidden="true"><Icon name="arrowRight" size={14} /></span>}
                    <button type="button" className={`sxx-cd sxx-cd--${kieu}${b.cong_viec_id === chon ? " on" : ""}`}
                      aria-pressed={b.cong_viec_id === chon} onClick={() => setChon(b.cong_viec_id)}>
                      <span className="sxx-cd__r1">
                        <span className="sxx-cd__so">{b.trang_thai === "completed" ? <Icon name="check" size={14} /> : i + 1}</span>
                        <span className="sxx-cd__tt">{NHAN_THE[b.trang_thai] ?? b.trang_thai}</span>
                      </span>
                      <span className="sxx-cd__ten">{b.ten}</span>
                      {b.to && <span className="sxx-cd__to">{b.to}</span>}
                      {moc && <span className="sxx-cd__moc">{moc}</span>}
                      {b.so_loi_kcs > 0 && (
                        <span className={`sxx-cd__kcs${b.so_loi_chua_xem > 0 ? " moi" : ""}`}>{`KCS: ${num(b.so_loi_kcs)} lỗi`}</span>
                      )}
                    </button>
                  </Fragment>
                );
              })}
            </div>
            {buoc && <PhanCuaBuoc buoc={buoc} ct={ct} tick={tick + (eventTick ?? 0)} hd={hd} donViTinhLenh={dvLenh} />}
          </section>

          {ct && ct.cong_viec.id === chon ? (
            <VatTuSection chiTiet={ct} canAssign={!!(ct.quyen as Record<string, boolean | undefined>).warehouse}
              busy={hd.busy} exec={hd.exec} tenTo={buoc?.to ?? ""} dauDuong="Sản xuất tại xưởng"
              kieuXuong tenBuoc={buoc?.ten ?? undefined} giua={danhSachVt} tomTat={tomTat} />
          ) : dongVt.length > 0 && (
            <section className="sxx-khoi sxx-vtk" aria-label="Vật tư">
              <div className="sxx-khoi__dau"><Icon name="box" size={18} /><h2>Vật tư</h2><span className="sxx-gian" />
                {tomTat && <span className="sxx-khoi__tom">{tomTat}</span>}</div>
              {danhSachVt}
            </section>
          )}
        </div>

        <div className="sxx-cot sxx-cot--phai">
          {buoc && <ThaoTac buoc={buoc} ct={ct && ct.cong_viec.id === chon ? ct : null} hd={hd}
            donViTinhLenh={dvLenh} onIn={() => void inPhieu()} loiIn={loiIn} />}
        </div>
      </div>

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
