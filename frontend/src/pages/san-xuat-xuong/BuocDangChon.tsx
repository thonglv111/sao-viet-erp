// Công đoạn của trang một lệnh (làm lại 15/12/2026): chuỗi công đoạn dạng tuyến (`ChuoiCongDoan`) và phần của
// bước đang chọn ngay bên dưới (`PhanCuaBuoc`). Mọi thao tác của một bước nằm trong phần của bước đó, đúng chỗ mắt
// đang nhìn: Bắt đầu / Tiếp tục / Kết thúc cạnh tên bước, ô ghi sản lượng ngay dưới số liệu (không mở hộp).
// Máy chủ vẫn quyết định: nút hiện theo `quyen` máy chủ trả, lý do chặn và trần ghi do máy chủ báo.
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, type SxWorkItemChiTiet } from "../../api/client";
import type { BuocXuong, InChungBuoc, NhapKhoBuoc } from "../../api/sanXuatXuong";
import { useTat } from "../../auth/permissions";
import { useAuth } from "../../auth/useAuth";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { Icon } from "../../components/Icons";
import { chuKichThuoc } from "../../lib/loaiKhuon";
import { num } from "../keHoachSxShared";
import { nhanChangLenh } from "../lsxBuoc";
import { CacLanGhi } from "./CacLanGhi";
import { GhiSanLuongTaiCho } from "./HopGhiSanLuongXuong";
import { GhiTungNguoi, type KhoNhap } from "./GhiTungNguoi";
import { KcsCuaBuoc } from "./KcsCuaBuoc";
import type { HanhDongXuong } from "./useHanhDongXuong";

/** "2026-12-15T07:30:00" thành "15/12 07:30" (không qua múi giờ trình duyệt). */
export function mocNgayGio(iso: string | null | undefined): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(iso ?? "");
  return m ? `${m[3]}/${m[2]} ${m[4]}:${m[5]}` : null;
}

/** Bước đọc theo việc: xong / đang (kể cả tạm dừng) / chưa làm mà ĐÃ CÓ HÀNG ("san") / chưa có hàng ("cho").
 *  "Có hàng" chỉ đọc số máy chủ đã trả (`da_nhan`), bước đầu chuỗi có số kế hoạch nhận là có hàng. */
export type KieuThe = "xong" | "dang" | "san" | "cho";
export function kieuThe(b: BuocXuong): KieuThe {
  if (b.trang_thai === "completed") return "xong";
  if (b.trang_thai === "running" || b.trang_thai === "paused") return "dang";
  if (b.la_thue_ngoai) return "cho";
  return b.da_nhan_la_ke_hoach || (b.da_nhan ?? 0) > 0 ? "san" : "cho";
}

/** Chữ nhỏ dưới tên bước trên tuyến. Bước chưa có hàng không có chữ: chỉ còn tên. */
export function chuTrenTuyen(b: BuocXuong): string | null {
  if (b.la_thue_ngoai) return "Gia công ngoài";
  if (b.trang_thai === "paused") return "Tạm dừng";
  switch (kieuThe(b)) {
    case "xong": return "Xong";
    case "dang": return "Đang làm";
    case "san": return "Có hàng";
    default: return null;
  }
}

/** Bước chọn sẵn khi mở lệnh, theo người đang dùng: ai bấm Bắt đầu (quản đốc) thấy ngay bước đã có hàng mà chưa
 *  bắt đầu, rồi mới tới bước đang làm; người chỉ ghi sản lượng (kế toán) thấy ngay bước đang làm. Bước thuê ngoài
 *  không thao tác ở màn này nên không được chọn sẵn. */
export function buocMacDinh(buoc: BuocXuong[], quyen: { run_order?: boolean; confirm_output?: boolean }): number | null {
  const trong = buoc.filter((b) => !b.la_thue_ngoai);
  const dang = trong.find((b) => kieuThe(b) === "dang");
  const san = trong.find((b) => kieuThe(b) === "san");
  const dich = (quyen.run_order ? san ?? dang : dang ?? san)
    ?? trong.find((b) => b.trang_thai !== "completed")
    ?? buoc[buoc.length - 1];
  return dich?.cong_viec_id ?? null;
}

/** Chi tiết MỘT công đoạn (đã có sẵn ở `/api/san-xuat/work-items/{id}`): quyền, phiên bản, lần ghi, trần. */
export function useCtBuoc(cvId: number | null, tick: number) {
  const { token } = useAuth();
  const [ct, setCt] = useState<SxWorkItemChiTiet | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  useEffect(() => { setCt(null); setLoi(null); }, [cvId]);
  const nap = useCallback(() => {
    if (!token || cvId == null) return Promise.resolve();
    return api.sanXuat.chiTiet(token, cvId)
      .then((r) => { setCt((cu) => (r.cong_viec.id === cvId ? r : cu)); setLoi(null); })
      .catch((e) => setLoi(e instanceof ApiError ? e.message : "Không tải được công đoạn."));
  }, [token, cvId]);
  useEffect(() => { void nap(); }, [nap, tick]);
  return { ct, loi };
}

/** Tuyến công đoạn: một nút tròn mỗi bước nối bằng vạch (vạch xanh khi bước trước đã xong). Bấm một bước là chọn. */
export function ChuoiCongDoan({ buoc, chon, onChon }: {
  buoc: BuocXuong[];
  chon: number | null;
  onChon: (id: number) => void;
}) {
  const boKcs = useTat()("kcs");
  const ref = useRef<HTMLOListElement>(null);
  const [tran, setTran] = useState({ trai: false, phai: false });
  const doTran = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const trai = el.scrollLeft > 2;
    const phai = el.scrollLeft + el.clientWidth < el.scrollWidth - 2;
    setTran((c) => (c.trai === trai && c.phai === phai ? c : { trai, phai }));
  }, []);
  // Tuyến dài hơn khung (điện thoại, lệnh nhiều bước) thì cuộn ngang: đưa bước đang chọn vào giữa tầm nhìn.
  useEffect(() => {
    const el = ref.current;
    const on = el?.querySelector<HTMLElement>(".sxx-tram.on");
    if (el && on && el.scrollWidth > el.clientWidth) {
      el.scrollLeft = on.offsetLeft - el.offsetLeft - (el.clientWidth - on.offsetWidth) / 2;
    }
    doTran();
  }, [chon, buoc.length, doTran]);
  useEffect(() => {
    window.addEventListener("resize", doTran);
    return () => window.removeEventListener("resize", doTran);
  }, [doTran]);

  return (
    <ol ref={ref} onScroll={doTran} aria-label="Các công đoạn"
      className={`sxx-tuyen${tran.trai ? " sxx-tuyen--trai" : ""}${tran.phai ? " sxx-tuyen--phai" : ""}`}>
      {buoc.map((b, i) => {
        const kieu = b.la_thue_ngoai ? "ngoai" : kieuThe(b);
        const dung = b.trang_thai === "paused";
        const chu = chuTrenTuyen(b);
        const on = b.cong_viec_id === chon;
        return (
          <Fragment key={b.cong_viec_id}>
            {i > 0 && (
              <li aria-hidden="true" className={`sxx-vach${buoc[i - 1].trang_thai === "completed" ? " xong" : ""}`} />
            )}
            <li className={`sxx-tram sxx-tram--${kieu}${dung ? " sxx-tram--dung" : ""}${on ? " on" : ""}`}>
              <button type="button" aria-pressed={on} onClick={() => onChon(b.cong_viec_id)}
                title={[b.to, mocNgayGio(b.bat_dau_luc) && `Bắt đầu ${mocNgayGio(b.bat_dau_luc)}`].filter(Boolean).join("\n") || undefined}>
                <span className="sxx-tram__nut">
                  {b.trang_thai === "completed" ? <Icon name="check" size={15} /> : dung ? <Icon name="pause" size={13} /> : i + 1}
                </span>
                <span className="sxx-tram__ten">{b.ten}</span>
                {chu && <span className="sxx-tram__tt">{chu}</span>}
                {!boKcs && b.so_loi_chua_xem > 0 && <span className="sxx-tram__cham" title="Có lỗi KCS chưa xem" />}
              </button>
            </li>
          </Fragment>
        );
      })}
    </ol>
  );
}

/** Một hàng ở bước cuối, thế chỗ khối KCS khi bản cài không dùng KCS: nút gửi ghi sẵn số máy chủ tính, rồi số đã
 *  gửi và số kho đã nhận. Không có số nào thì không vẽ. `phu`: bước chưa xong, còn nút khác thì nút gửi chỉ là nút viền. */
function HangNhapKho({ congViecId, nhapKho, donVi, duocGui, phu, hd }: {
  congViecId: number;
  nhapKho: NhapKhoBuoc;
  donVi: string;
  duocGui: boolean;
  phu: boolean;
  hd: HanhDongXuong;
}) {
  // Gửi xong mà số mới chưa về thì nút vẫn khoá, khỏi bấm lần hai theo số cũ.
  const [daBam, setDaBam] = useState<NhapKhoBuoc | null>(null);
  const hienNut = duocGui && nhapKho.con_gui > 0;
  if (!hienNut && nhapKho.da_gui <= 0) return null;
  const gui = async () => { if (await hd.guiNhapKho(congViecId)) setDaBam(nhapKho); };
  return (
    <div className="sxx-nk">
      {hienNut && (
        <button type="button" className={`sxx-nut${phu ? "" : " sxx-nut--toi"}`}
          disabled={hd.busy || daBam === nhapKho} onClick={() => void gui()}>
          <Icon name="warehouse" size={15} /><span>Gửi nhập kho {num(nhapKho.con_gui)} {donVi}</span>
        </button>
      )}
      {nhapKho.da_gui > 0 && <span><span className="sxx-mu">Đã gửi kho</span>{num(nhapKho.da_gui)} {donVi}</span>}
      {nhapKho.da_gui > 0 && <span><span className="sxx-mu">Kho đã nhận</span>{num(nhapKho.da_nhan)} {donVi}</span>}
    </div>
  );
}

/** Hàng Khuôn của bước, cùng luật với Việc của tổ (`thsx/ThsxCotPhai`) và đúng cổng máy chủ: "Đã nhận khuôn" cần
 *  Điều hành, "Yêu cầu xuất khuôn" cần Xin vật tư, "Trả khuôn" cần Xin vật tư nếu khuôn lấy từ kho. */
function HangKhuon({ cv, xong, dieuHanh, kho, hd }: {
  cv: SxWorkItemChiTiet["cong_viec"];
  xong: boolean;
  dieuHanh: boolean;
  kho: boolean;
  hd: HanhDongXuong;
}) {
  const ds = cv.khuons ?? [];
  if (ds.length === 0) return null;
  const yc = cv.khuon_yeu_cau;
  const choXuat = !cv.khuon_da_nhan && yc?.loai === "XUAT";
  let nut: { chu: string; lam: (cvId: number) => Promise<boolean> } | null = null;
  if (!cv.khuon_da_nhan && !choXuat) {
    if (ds.some((k) => k.trong_kho)) {
      if (kho) nut = { chu: "Yêu cầu xuất khuôn", lam: hd.yeuCauXuatKhuon };
    } else if (dieuHanh) {
      nut = { chu: ds.length > 1 ? "Đã nhận đủ khuôn" : "Đã nhận khuôn", lam: hd.nhanKhuon };
    }
  } else if (cv.khuon_da_nhan && !cv.khuon_da_tra && xong && (cv.khuon_tra_can_kho ? kho : dieuHanh)) {
    nut = { chu: "Trả khuôn", lam: hd.traKhuon };
  }
  const tt = cv.khuon_da_tra ? "Đã trả" : cv.khuon_da_nhan ? "Đã nhận" : choXuat || nut ? null : "Chưa nhận";
  return (
    <div className="sxx-nk sxx-khuon">
      <span className="sxx-mu">Khuôn</span>
      {ds.map((k, i) => {
        const kt = chuKichThuoc(k.dai_cm, k.rong_cm);
        return (
          <span key={k.id ?? k.ma ?? i} className="sxx-khuon__mot">
            {k.ma && <span>{k.ma}</span>}
            {k.ten && <span>{k.ten}</span>}
            {kt && <span className="sxx-khuon__phu">{kt}</span>}
            {k.dang_o && <span className="sxx-khuon__phu">Đang ở {k.dang_o}</span>}
          </span>
        );
      })}
      {tt && <span className={cv.khuon_da_nhan ? "sxx-khuon__co" : "sxx-khuon__chua"}>{tt}</span>}
      {yc && <span className="sxx-khuon__phu">{yc.loai === "XUAT" ? "Chờ kho xuất theo yêu cầu" : "Chờ kho nhập lại theo yêu cầu"} {yc.ma}</span>}
      {nut && (
        <button type="button" className="sxx-nut" disabled={hd.busy} onClick={() => void nut.lam(cv.id)}>
          <span>{nut.chu}</span>
        </button>
      )}
    </div>
  );
}

/** Dòng báo ngay trên ô ghi: bước này chạy chung với lệnh khác trong một bài ghép, số ghi là của cả bài. */
function KhoiInChung({ c, dv }: { c: InChungBuoc; dv: string }) {
  const con = c.ke_hoach != null ? Math.max(0, c.ke_hoach - c.da_ghi) : null;
  return (
    <div className="sxx-chung" role="note">
      <p className="sxx-chung__tieu"><Icon name="info" size={14} />Bài ghép {c.bai_ghep_ma}</p>
      {c.cung_lenh.length > 0 && <p>Làm chung với {c.cung_lenh.join(" và ")}</p>}
      <p>Ghi ở lệnh nào cũng được, chỉ ghi một lần.</p>
      <p>
        Cả bài đã ghi {num(c.da_ghi)} {dv}
        {con != null ? `. Còn lại theo kế hoạch của bài ${num(con)} ${dv}.` : "."}
      </p>
    </div>
  );
}

/** Phần của bước đang chọn: tên + tổ + mốc giờ và nút thao tác một hàng, dặn dò, khuôn, số liệu, ô ghi sản lượng tại
 *  chỗ, các lần ghi, lỗi KCS (hoặc hàng Gửi nhập kho khi không dùng KCS). Mục trống không vẽ. */
export function PhanCuaBuoc({ buoc, ct, tick, hd, duocGhi, donViTinhLenh, ngayGhi, onNgayGhi, onDaKetThuc, khoNhap }: {
  buoc: BuocXuong;
  ct: SxWorkItemChiTiet | null;
  tick: number;
  hd: HanhDongXuong;
  /** Quyền Ghi sản lượng của người đang xem, đọc ở lệnh: bước đã Kết thúc vẫn gửi kho được. */
  duocGhi?: boolean;
  donViTinhLenh: string | null;
  /** Ngày làm của lần ghi trước trong phiên: nhập liền nhiều tờ cùng ngày khỏi chọn lại. */
  ngayGhi: string | undefined;
  onNgayGhi: (ngay: string) => void;
  /** Kết thúc xong: trang chọn sang bước cần làm tiếp. */
  onDaKetThuc: () => void;
  /** Số đang gõ dở của dải ghi từng người, theo công đoạn. */
  khoNhap?: KhoNhap;
}) {
  const tat = useTat();
  const boKcs = tat("kcs");
  const tungNguoi = !tat("san_luong_tung_nguoi");
  const [hoiKetThuc, setHoiKetThuc] = useState<number | null>(null);
  const q = (ct?.quyen ?? {}) as Record<string, boolean | undefined>;
  const luuY = buoc.luu_y.filter((m) => m.noi_dung);
  const lan = ct?.san_luong.batches ?? [];
  const bd = mocNgayGio(buoc.bat_dau_luc);
  const kt = buoc.trang_thai === "completed" ? mocNgayGio(buoc.ket_thuc_luc) : null;

  if (buoc.la_thue_ngoai) {
    return (
      <div className="sxx-pb">
        <div className="sxx-pb__dau">
          <div className="sxx-pb__ten"><h3>{buoc.ten}</h3>{buoc.to && <span className="sxx-pb__to">{buoc.to}</span>}</div>
        </div>
        <p className="sxx-pb__ghi">Công đoạn gia công ngoài, theo dõi ở màn Thuê gia công.</p>
      </div>
    );
  }

  const dangChay = ct?.trang_thai === "running";
  const tamDung = ct?.trang_thai === "paused";
  const xong = ct?.trang_thai === "completed";
  const chuaBatDau = ct?.trang_thai === "released";
  const chan = ct ? (ct.vat_tu_chua_san_sang || (ct.thieu_dau_vao.length ? `Chưa nhận hàng từ ${ct.thieu_dau_vao.join(", ")}.` : null)) : null;

  const hienKetThuc = !!ct && !!q.run_order && dangChay;
  const hienBatDau = !!ct && !!q.run_order && !xong && !dangChay;
  // Ghi được khi đã bắt đầu (máy chủ chặn bước chưa bắt đầu); bước xong không ghi thêm.
  const hienGhi = !!ct && !!q.confirm_output && (dangChay || tamDung);
  // Khuôn đứng sau vật tư và hàng chưa nhận; máy chủ chặn cả khi Tiếp tục nên không bỏ qua lúc tạm dừng.
  const chuaKhuon = (ct?.cong_viec.khuons?.length ?? 0) > 0 && !ct?.cong_viec.khuon_da_nhan;
  // Khuôn còn trong kho mà người đang xem không xin xuất được thì phải nói nhờ ai, không bỏ lửng.
  const nhoXuat = !q.warehouse && ct?.cong_viec.khuon_yeu_cau?.loai !== "XUAT"
    && !!ct?.cong_viec.khuons?.some((k) => k.trong_kho);
  const lyDoKhuon = nhoXuat ? "Chưa nhận khuôn. Nhờ người có quyền Xin vật tư bấm Yêu cầu xuất khuôn." : "Chưa nhận khuôn";
  const lyDoChan = (!tamDung && chan) || (chuaKhuon ? lyDoKhuon : null);
  const khoaBatDau = hd.busy || !!lyDoChan;
  const lyBatDau = hienBatDau ? lyDoChan : null;
  const choQuanDoc = !!ct && !!q.confirm_output && !q.run_order && chuaBatDau;

  const batDau = () => { if (ct) void hd.batDau(buoc.cong_viec_id, ct.version, tamDung); };
  // Kết thúc rồi không mở lại được nên hỏi lại trước (27/12/2026). Không thêm điều kiện chặn.
  const ketThuc = async () => {
    setHoiKetThuc(null);
    if (!ct) return;
    if (await hd.ketThuc(buoc.cong_viec_id, ct.version)) onDaKetThuc();
  };

  const daGhi = buoc.in_chung ? buoc.in_chung.da_ghi : buoc.da_lam;
  const hopKetThuc = (
    <ConfirmDialog open={hoiKetThuc === buoc.cong_viec_id} title={`Kết thúc ${buoc.ten}?`} confirmLabel="Kết thúc" busy={hd.busy}
      onConfirm={() => void ketThuc()} onCancel={() => setHoiKetThuc(null)}>
      <p>{daGhi ? `${buoc.in_chung ? "Cả bài đã ghi" : "Đã ghi"} ${num(daGhi)} ${nhanChangLenh(buoc.don_vi, donViTinhLenh)}.` : "Chưa ghi sản lượng."}
        <br />
        Kết thúc rồi thì không mở lại được.</p>
    </ConfirmDialog>
  );
  const vao = nhanChangLenh(buoc.don_vi_vao ?? buoc.don_vi, donViTinhLenh);
  const ra = nhanChangLenh(buoc.don_vi, donViTinhLenh);
  const k = kieuThe(buoc);
  const so: { nhan: string; so: number; dv: string; hong?: boolean }[] = [];
  if (k !== "cho" && buoc.da_nhan != null && buoc.da_nhan > 0) {
    so.push({ nhan: buoc.da_nhan_la_ke_hoach ? "Kế hoạch nhận" : "Đã nhận", so: buoc.da_nhan, dv: vao });
  }
  if (k === "xong" || k === "dang") so.push({ nhan: "Đã làm", so: buoc.da_lam, dv: ra });
  if (buoc.hong > 0) so.push({ nhan: "Hỏng", so: buoc.hong, dv: ra, hong: true });

  // Bản ghi từng người (17/12/2026, vẽ lại gọn): tuyến ở trên đã nói tên bước nên không lặp lại. Đang ghi thì chỉ có
  // chỗ gõ, các lần ghi và nút Kết thúc; tổ, số đã nhận, giờ bắt đầu hiện ở các trạng thái còn lại.
  if (tungNguoi) {
    const nhan = so[0]?.nhan.endsWith("nhận") ? so[0] : null;
    const thongTin = (nhan || buoc.to || bd || kt) ? (
      <dl className="sxx-gn__tt">
        {buoc.to && <div><dt>Tổ</dt><dd>{buoc.to}</dd></div>}
        {nhan && <div><dt>{nhan.nhan}</dt><dd>{num(nhan.so)} {nhan.dv}</dd></div>}
        {bd && <div><dt>Bắt đầu</dt><dd>{bd}</dd></div>}
        {kt && <div><dt>Kết thúc</dt><dd>{kt}</dd></div>}
      </dl>
    ) : null;
    // Đang gõ thì nút phụ (nền trắng), còn lại là nút chính của trạng thái.
    const toi = hienGhi ? "" : " sxx-nut--toi";
    const nut = (hienBatDau || hienKetThuc || choQuanDoc) ? (
      <div className="sxx-gn__kt">
        {lyBatDau && <p className="sxx-ly" role="status"><Icon name="lock" size={13} />{lyBatDau}</p>}
        {choQuanDoc && <p className="sxx-ly">Chờ quản đốc bấm Bắt đầu rồi mới ghi sản lượng được.</p>}
        {hienBatDau && (
          <button type="button" className={`sxx-nut${toi}`} disabled={khoaBatDau} onClick={batDau}
            aria-label={`${tamDung ? "Tiếp tục" : "Bắt đầu"} ${buoc.ten}`}>
            {!hienGhi && <Icon name="play" size={15} />}<span>{tamDung ? "Tiếp tục" : "Bắt đầu"}</span>
          </button>
        )}
        {hienKetThuc && (
          <button type="button" className={`sxx-nut${toi}`} disabled={hd.busy} onClick={() => setHoiKetThuc(buoc.cong_viec_id)}
            aria-label={`Kết thúc ${buoc.ten}`}>
            <span>Kết thúc</span>
          </button>
        )}
      </div>
    ) : null;
    const nhapKho = boKcs && buoc.nhap_kho ? (
      <HangNhapKho key={`nk-${buoc.cong_viec_id}`} congViecId={buoc.cong_viec_id} nhapKho={buoc.nhap_kho} donVi={ra}
        duocGui={!!duocGhi} phu={buoc.trang_thai !== "completed"} hd={hd} />
    ) : null;
    const lanGhi = lan.length > 0 ? (
      <CacLanGhi
        key={`lan-${buoc.cong_viec_id}`} lan={lan} rong={boKcs} congViecId={buoc.cong_viec_id}
        donVi={ct?.cong_viec.don_vi_ra ?? ct?.cong_viec.don_vi_vao ?? null} donViTinhLenh={donViTinhLenh}
        conGhi={ct?.tran_ghi?.con_ghi_duoc ?? null} duocSua={!!duocGhi} tungNguoi hd={hd}>
        {nhapKho}
      </CacLanGhi>
    ) : null;
    return (
      <div className="sxx-gn">
        {hopKetThuc}
        <h3 className="sxx-an">{buoc.ten}</h3>
        {luuY.map((m) => (
          <p key={m.loai} className="sxx-luuy">
            <Icon name="info" size={14} />
            <span className="sxx-mu">{m.loai}</span>
            <span className="sxx-luuy__nd">{m.noi_dung}</span>
            {m.nguoi && <span className="sxx-luuy__ng">{m.nguoi}{m.luc ? ` lúc ${mocNgayGio(m.luc) ?? m.luc}` : ""}</span>}
          </p>
        ))}
        {ct && <HangKhuon cv={ct.cong_viec} xong={xong} dieuHanh={!!q.run_order} kho={!!q.warehouse} hd={hd} />}
        {buoc.in_chung && <KhoiInChung c={buoc.in_chung} dv={ra} />}
        {hienGhi && ct ? (
          <div className="sxx-gn__khung">
            {nut}
            <GhiTungNguoi
              key={buoc.cong_viec_id}
              congViecId={buoc.cong_viec_id}
              donVi={ct.cong_viec.don_vi_ra ?? ct.cong_viec.don_vi_vao ?? null} donViTinhLenh={donViTinhLenh}
              conGhi={ct.tran_ghi?.con_ghi_duoc ?? null}
              chung={buoc.in_chung ? { daGhi: buoc.in_chung.da_ghi, keHoach: buoc.in_chung.ke_hoach } : null} ngayMacDinh={ngayGhi} hd={hd} onDaGhi={onNgayGhi}
              khoNhap={khoNhap}
            />
            {lanGhi}
          </div>
        ) : lanGhi ? (
          <div className="sxx-gn__khung sxx-gn__khung--xem">{thongTin}{nut}{lanGhi}</div>
        ) : (
          <div className="sxx-gn__mot">{thongTin}{nut}</div>
        )}
        {!lanGhi && nhapKho}
        {!boKcs && (
          <KcsCuaBuoc
            congViecId={buoc.cong_viec_id} kcsTick={tick} donViTinh={donViTinhLenh}
            onXem={q.xem_loi_kcs ? (ids) => void hd.daXemLoi(ids) : undefined}
          />
        )}
      </div>
    );
  }

  // Một hàng đầu gói tên bước, số liệu và nút (nút không nhắc lại tên bước, tên đã đứng đầu hàng); dưới là dải ghi sản lượng; cuối là các lần ghi và KCS, màn rộng
  // thì hai cột cạnh nhau để không bỏ trống nửa phải.
  return (
    <div className="sxx-pb">
      {hopKetThuc}
      <div className="sxx-pb__dau">
        <div className="sxx-pb__ten">
          <h3>{buoc.ten}</h3>
          {buoc.to && <span className="sxx-pb__to">{buoc.to}</span>}
          {bd && <span className="sxx-pb__moc"><span className="sxx-mu">Bắt đầu</span>{bd}</span>}
          {kt && <span className="sxx-pb__moc"><span className="sxx-mu">Kết thúc</span>{kt}</span>}
        </div>
        {so.length > 0 && (
          <dl className="sxx-so">
            {so.map((d) => (
              <div key={d.nhan} className={d.hong ? "hong" : undefined}>
                <dt>{d.nhan}</dt>
                <dd>{num(d.so)}<small>{d.dv}</small></dd>
              </div>
            ))}
          </dl>
        )}
        {(hienBatDau || hienKetThuc) && (
          <div className="sxx-pb__nut">
            {lyBatDau && <p className="sxx-lydo" role="status"><Icon name="lock" size={13} />{lyBatDau}</p>}
            {hienBatDau && (
              <button type="button" className={`sxx-nut${hienGhi ? "" : " sxx-nut--toi"}`} disabled={khoaBatDau} onClick={batDau}
                aria-label={`${tamDung ? "Tiếp tục" : "Bắt đầu"} ${buoc.ten}`}>
                <Icon name="play" size={15} /><span>{tamDung ? "Tiếp tục" : "Bắt đầu"}</span>
              </button>
            )}
            {hienKetThuc && (
              <button type="button" className={`sxx-nut${hienGhi ? "" : " sxx-nut--toi"}`} disabled={hd.busy} onClick={() => setHoiKetThuc(buoc.cong_viec_id)}
                aria-label={`Kết thúc ${buoc.ten}`}>
                <Icon name="badgeCheck" size={15} /><span>Kết thúc</span>
              </button>
            )}
          </div>
        )}
      </div>

      {luuY.map((m) => (
        <p key={m.loai} className="sxx-luuy">
          <Icon name="info" size={14} />
          <span className="sxx-mu">{m.loai}</span>
          <span className="sxx-luuy__nd">{m.noi_dung}</span>
          {m.nguoi && <span className="sxx-luuy__ng">{m.nguoi}{m.luc ? ` lúc ${mocNgayGio(m.luc) ?? m.luc}` : ""}</span>}
        </p>
      ))}

      {ct && <HangKhuon cv={ct.cong_viec} xong={xong} dieuHanh={!!q.run_order} kho={!!q.warehouse} hd={hd} />}

      {buoc.in_chung && <KhoiInChung c={buoc.in_chung} dv={ra} />}

      {hienGhi && ct && (
        <GhiSanLuongTaiCho
          key={buoc.cong_viec_id}
          congViecId={buoc.cong_viec_id}
          donVi={ct.cong_viec.don_vi_ra ?? ct.cong_viec.don_vi_vao ?? null} donViTinhLenh={donViTinhLenh}
          conGhi={ct.tran_ghi?.con_ghi_duoc ?? null}
          chung={buoc.in_chung ? { daGhi: buoc.in_chung.da_ghi, keHoach: buoc.in_chung.ke_hoach } : null} ngayMacDinh={ngayGhi} hd={hd} onDaGhi={onNgayGhi}
        />
      )}
      {choQuanDoc && <p className="sxx-pb__ghi">Chờ quản đốc bấm Bắt đầu rồi mới ghi sản lượng được.</p>}

      {boKcs && buoc.nhap_kho && (
        <HangNhapKho key={`nk-${buoc.cong_viec_id}`} congViecId={buoc.cong_viec_id} nhapKho={buoc.nhap_kho} donVi={ra}
          duocGui={!!duocGhi} phu={buoc.trang_thai !== "completed"} hd={hd} />
      )}

      <div className="sxx-pb__than">
        {lan.length > 0 && (
          <CacLanGhi
            key={buoc.cong_viec_id} lan={lan} rong={boKcs} congViecId={buoc.cong_viec_id}
            donVi={ct?.cong_viec.don_vi_ra ?? ct?.cong_viec.don_vi_vao ?? null} donViTinhLenh={donViTinhLenh}
            conGhi={ct?.tran_ghi?.con_ghi_duoc ?? null} duocSua={!!duocGhi} tungNguoi={false} hd={hd}
          />
        )}
        {!boKcs && (
          <KcsCuaBuoc
            congViecId={buoc.cong_viec_id} kcsTick={tick} donViTinh={donViTinhLenh}
            onXem={q.xem_loi_kcs ? (ids) => void hd.daXemLoi(ids) : undefined}
          />
        )}
      </div>
    </div>
  );
}
