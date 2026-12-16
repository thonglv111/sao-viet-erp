// Công đoạn của trang một lệnh (làm lại 15/12/2026): chuỗi công đoạn dạng tuyến (`ChuoiCongDoan`) và phần của
// bước đang chọn ngay bên dưới (`PhanCuaBuoc`). Mọi thao tác của một bước nằm trong phần của bước đó, đúng chỗ mắt
// đang nhìn: Bắt đầu / Tiếp tục / Kết thúc cạnh tên bước, ô ghi sản lượng ngay dưới số liệu (không mở hộp).
// Máy chủ vẫn quyết định: nút hiện theo `quyen` máy chủ trả, lý do chặn và trần ghi do máy chủ báo.
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, type SxWorkItemChiTiet } from "../../api/client";
import type { BuocXuong } from "../../api/sanXuatXuong";
import { useAuth } from "../../auth/useAuth";
import { Icon } from "../../components/Icons";
import { num } from "../keHoachSxShared";
import { nhanChangLenh } from "../lsxBuoc";
import { GhiSanLuongTaiCho } from "./HopGhiSanLuongXuong";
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

function ngayNgan(ymd: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(ymd ?? "");
  return m ? `${m[3]}/${m[2]}` : "—";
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
                {b.so_loi_chua_xem > 0 && <span className="sxx-tram__cham" title="Có lỗi KCS chưa xem" />}
              </button>
            </li>
          </Fragment>
        );
      })}
    </ol>
  );
}

/** Phần của bước đang chọn: tên + tổ + mốc giờ và nút thao tác một hàng, dặn dò, số liệu, ô ghi sản lượng tại
 *  chỗ, các lần ghi, lỗi KCS. Mục trống không vẽ. */
export function PhanCuaBuoc({ buoc, ct, tick, hd, donViTinhLenh, ngayGhi, onNgayGhi, onDaKetThuc }: {
  buoc: BuocXuong;
  ct: SxWorkItemChiTiet | null;
  tick: number;
  hd: HanhDongXuong;
  donViTinhLenh: string | null;
  /** Ngày làm của lần ghi trước trong phiên: nhập liền nhiều tờ cùng ngày khỏi chọn lại. */
  ngayGhi: string | undefined;
  onNgayGhi: (ngay: string) => void;
  /** Kết thúc xong: trang chọn sang bước cần làm tiếp. */
  onDaKetThuc: () => void;
}) {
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
  const khoaBatDau = hd.busy || (!tamDung && !!chan);
  const lyBatDau = hienBatDau && !tamDung && chan ? chan : null;
  const choQuanDoc = !!ct && !!q.confirm_output && !q.run_order && chuaBatDau;

  const batDau = () => { if (ct) void hd.batDau(buoc.cong_viec_id, ct.version, tamDung); };
  const ketThuc = async () => {
    if (!ct) return;
    if (await hd.ketThuc(buoc.cong_viec_id, ct.version)) onDaKetThuc();
  };

  const vao = nhanChangLenh(buoc.don_vi_vao ?? buoc.don_vi, donViTinhLenh);
  const ra = nhanChangLenh(buoc.don_vi, donViTinhLenh);
  const k = kieuThe(buoc);
  const so: { nhan: string; so: number; dv: string; hong?: boolean }[] = [];
  if (k !== "cho" && buoc.da_nhan != null && buoc.da_nhan > 0) {
    so.push({ nhan: buoc.da_nhan_la_ke_hoach ? "Kế hoạch nhận" : "Đã nhận", so: buoc.da_nhan, dv: vao });
  }
  if (k === "xong" || k === "dang") so.push({ nhan: "Đã làm", so: buoc.da_lam, dv: ra });
  if (buoc.hong > 0) so.push({ nhan: "Hỏng", so: buoc.hong, dv: ra, hong: true });

  // Một hàng đầu gói tên bước, số liệu và nút (nút không nhắc lại tên bước, tên đã đứng đầu hàng); dưới là dải ghi sản lượng; cuối là các lần ghi và KCS, màn rộng
  // thì hai cột cạnh nhau để không bỏ trống nửa phải.
  return (
    <div className="sxx-pb">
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
              <button type="button" className={`sxx-nut${hienGhi ? "" : " sxx-nut--toi"}`} disabled={hd.busy} onClick={() => void ketThuc()}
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

      {hienGhi && ct && (
        <GhiSanLuongTaiCho
          key={buoc.cong_viec_id}
          congViecId={buoc.cong_viec_id}
          donVi={ct.cong_viec.don_vi_ra ?? ct.cong_viec.don_vi_vao ?? null} donViTinhLenh={donViTinhLenh}
          conGhi={ct.tran_ghi?.con_ghi_duoc ?? null} ngayMacDinh={ngayGhi} hd={hd} onDaGhi={onNgayGhi}
        />
      )}
      {choQuanDoc && <p className="sxx-pb__ghi">Chờ quản đốc bấm Bắt đầu rồi mới ghi sản lượng được.</p>}

      <div className="sxx-pb__than">
        {lan.length > 0 && (
          <div className="sxx-lan">
            <h4>Các lần ghi</h4>
            {lan.map((b) => (
              <div key={b.id} className="sxx-lan__dong">
                <span className="sxx-lan__ngay">{ngayNgan(b.ngay_lam ?? b.bat_dau)}</span>
                <span><span className="sxx-mu">Tốt</span>{num(b.tot)}</span>
                <span>{b.hong > 0 ? <><span className="sxx-mu">Hỏng</span><span className="sxx-do">{num(b.hong)}</span></> : null}</span>
                <span className="sxx-lan__gc">{b.ghi_chu ?? ""}</span>
                <span className="sxx-lan__ng">{b.nguoi_nhap ?? ""}</span>
              </div>
            ))}
          </div>
        )}
        <KcsCuaBuoc
          congViecId={buoc.cong_viec_id} kcsTick={tick} donViTinh={donViTinhLenh}
          onXem={q.xem_loi_kcs ? (ids) => void hd.daXemLoi(ids) : undefined}
        />
      </div>
    </div>
  );
}
