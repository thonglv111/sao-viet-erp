// Phần của công đoạn ĐANG CHỌN trên trang một lệnh (giao diện bám ảnh tham khảo, 15/12/2026):
//   · `PhanCuaBuoc`  dưới chuỗi thẻ: Đã nhận / Đã làm / Hỏng, lưu ý của bước (chỉ khi có chữ), lỗi KCS do bước gây
//     (chỉ khi có), các lần ghi (chỉ khi có). Mục trống không vẽ, không có dòng "không có".
//   · `ThaoTac`      khung Thao tác bên phải (máy tính) và thanh dính đáy 3 nút (điện thoại): In phiếu công nghệ,
//     Bắt đầu / Kết thúc, Ghi sản lượng. Nút bị chặn có câu lý do ngay dưới.
// Máy chủ vẫn là nơi quyết định: nút hiện theo `quyen` máy chủ trả, trần ghi và cổng đầu vào do máy chủ báo.
import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type SxWorkItemChiTiet } from "../../api/client";
import type { BuocXuong } from "../../api/sanXuatXuong";
import { useAuth } from "../../auth/useAuth";
import { Icon } from "../../components/Icons";
import { num } from "../keHoachSxShared";
import { nhanChangLenh } from "../lsxBuoc";
import { ThsxKetQuaKcs } from "../ThsxKetQuaKcs";
import { HopGhiSanLuongXuong } from "./HopGhiSanLuongXuong";
import type { HanhDongXuong } from "./useHanhDongXuong";

/** "2026-12-15T07:30:00" thành "15/12 07:30" (không qua múi giờ trình duyệt). */
export function mocNgayGio(iso: string | null | undefined): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(iso ?? "");
  return m ? `${m[3]}/${m[2]} ${m[4]}:${m[5]}` : null;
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

export function PhanCuaBuoc({ buoc, ct, tick, hd, donViTinhLenh }: {
  buoc: BuocXuong;
  ct: SxWorkItemChiTiet | null;
  tick: number;
  hd: HanhDongXuong;
  donViTinhLenh: string | null;
}) {
  const donRa = nhanChangLenh(buoc.don_vi, donViTinhLenh);
  const donVao = nhanChangLenh(buoc.don_vi_vao ?? buoc.don_vi, donViTinhLenh);
  const q = (ct?.quyen ?? {}) as Record<string, boolean | undefined>;
  // Quản đốc mở công đoạn là thấy lỗi KCS ⇒ ghi "đã xem" cho mọi lỗi chưa xem (ThsxKetQuaKcs chỉ hỏi `.has`).
  const moiLoi = { has: () => true } as unknown as ReadonlySet<number>;
  const luuY = buoc.luu_y.filter((m) => m.noi_dung);
  const lan = ct?.san_luong.batches ?? [];

  if (buoc.la_thue_ngoai) {
    return <div className="sxx-ct-buoc"><p className="sxx-ct-buoc__ghi">Công đoạn gia công ngoài, theo dõi ở màn Thuê gia công.</p></div>;
  }
  return (
    <div className="sxx-ct-buoc">
      <dl className="sxx-solieu">
        <div><dt>{buoc.da_nhan_la_ke_hoach ? "Kế hoạch nhận" : "Đã nhận"}</dt><dd>{buoc.da_nhan != null ? num(buoc.da_nhan) : "—"}<small>{buoc.da_nhan != null ? donVao : ""}</small></dd></div>
        <div><dt>Đã làm</dt><dd>{num(buoc.da_lam)}<small>{donRa}</small></dd></div>
        <div className={buoc.hong > 0 ? "sxx-solieu__hong" : undefined}><dt>Hỏng</dt><dd>{num(buoc.hong)}<small>{donRa}</small></dd></div>
      </dl>

      {luuY.map((m) => (
        <div key={m.loai} className="sxx-luuy">
          <Icon name="info" size={16} />
          <div>
            <div className="sxx-luuy__nhan">{m.loai}</div>
            <div className="sxx-luuy__nd">{m.noi_dung}</div>
            {(m.nguoi || m.luc) && (
              <div className="sxx-luuy__ng">{m.nguoi ?? "Không rõ người ghi"}{m.luc ? ` ghi lúc ${mocNgayGio(m.luc) ?? m.luc}` : ""}</div>
            )}
          </div>
        </div>
      ))}

      <div className="sxx-kcs">
        <ThsxKetQuaKcs
          congViecId={buoc.cong_viec_id} kcsTick={tick} loiChoXem={moiLoi} donViTinh={donViTinhLenh} anNeuTrong
          onXem={q.xem_loi_kcs ? (ids) => void hd.daXemLoi(ids) : undefined}
        />
      </div>

      {lan.length > 0 && (
        <div className="sxx-muc">
          <h3>Các lần ghi</h3>
          <div>
            {lan.map((b) => (
              <div key={b.id} className="sxx-langhi">
                <span className="sxx-langhi__ngay">{ngayNgan(b.ngay_lam)}</span>
                <span><span className="sxx-langhi__nhan">Tốt</span>{num(b.tot)}</span>
                <span>{b.hong > 0 ? <><span className="sxx-langhi__nhan">Hỏng</span>{num(b.hong)}</> : null}</span>
                <span className="sxx-langhi__gc">{b.ghi_chu ?? ""}</span>
                <span className="sxx-langhi__ng">{b.nguoi_nhap ?? ""}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function ThaoTac({ buoc, ct, hd, donViTinhLenh, onIn, loiIn }: {
  buoc: BuocXuong;
  ct: SxWorkItemChiTiet | null;
  hd: HanhDongXuong;
  donViTinhLenh: string | null;
  onIn: () => void;
  loiIn: string | null;
}) {
  const [hopGhi, setHopGhi] = useState(false);
  const [ngayGhi, setNgayGhi] = useState<string | undefined>(undefined);
  useEffect(() => { setHopGhi(false); }, [buoc.cong_viec_id]);

  const q = (ct?.quyen ?? {}) as Record<string, boolean | undefined>;
  const dangChay = ct?.trang_thai === "running";
  const tamDung = ct?.trang_thai === "paused";
  const xong = ct?.trang_thai === "completed";
  const chuaBatDau = ct?.trang_thai === "released";
  const chan = ct ? (ct.vat_tu_chua_san_sang || (ct.thieu_dau_vao.length ? `Chưa nhận hàng từ ${ct.thieu_dau_vao.join(", ")}.` : null)) : null;
  const ten = buoc.ten ?? "công đoạn";

  const hienKetThuc = !!ct && !!q.run_order && dangChay;
  const hienBatDau = !!ct && !!q.run_order && !xong && !dangChay;
  const hienGhi = !!ct && !!q.confirm_output && !xong;
  const khoaBatDau = hd.busy || (!tamDung && !!chan);
  const khoaGhi = hd.busy || chuaBatDau;
  const lyBatDau = hienBatDau && !tamDung && chan ? chan : null;
  const lyGhi = hienGhi && chuaBatDau
    ? (hienBatDau ? "Công đoạn chưa bắt đầu: bấm Bắt đầu trước khi ghi." : "Công đoạn chưa bắt đầu: chờ quản đốc bấm Bắt đầu.")
    : null;

  const batDau = () => { if (ct) void hd.batDau(buoc.cong_viec_id, ct.version, tamDung); };
  const ketThuc = () => { if (ct) void hd.ketThuc(buoc.cong_viec_id, ct.version); };
  const chuBuoc = tamDung ? "Tiếp tục" : "Bắt đầu";
  const ly = (t: string) => <p className="sxx-lydo" role="status"><Icon name="lock" size={13} />{t}</p>;

  return (
    <>
      {/* Máy tính: khung Thao tác bên phải, nút to xếp dọc */}
      <section className="sxx-khoi sxx-tt" aria-label="Thao tác">
        <p className="sxx-tt__nhan">Thao tác</p>
        <div className="sxx-tt__cot">
          <button type="button" className="sxx-nut sxx-nut--chinh" onClick={onIn}>
            <Icon name="printer" size={22} /><span>In phiếu công nghệ</span>
          </button>
          {loiIn && <p className="lds-do" role="alert">{loiIn}</p>}
          {hienKetThuc && (
            <button type="button" className="sxx-nut sxx-nut--toi" disabled={hd.busy} onClick={ketThuc}>
              <Icon name="badgeCheck" size={22} /><span>Kết thúc {ten}</span>
            </button>
          )}
          {hienBatDau && (
            <button type="button" className="sxx-nut sxx-nut--toi" disabled={khoaBatDau} onClick={batDau}>
              <Icon name="play" size={22} /><span>{chuBuoc} {ten}</span>
            </button>
          )}
          {lyBatDau && ly(lyBatDau)}
          {hienGhi && (
            <button type="button" className="sxx-nut" disabled={khoaGhi} onClick={() => setHopGhi(true)}>
              <Icon name="edit" size={22} /><span>Ghi sản lượng</span>
            </button>
          )}
          {lyGhi && ly(lyGhi)}
        </div>
      </section>

      {/* Điện thoại: thanh dính đáy, đúng ba nút một hàng (in chỉ có biểu tượng) */}
      <div className="sxx-dock" role="group" aria-label="Thao tác">
        {(lyBatDau ?? lyGhi) && ly((lyBatDau ?? lyGhi) as string)}
        <div className="sxx-dock__hang">
          <button type="button" className="sxx-nut sxx-nut--chinh sxx-nut--in" aria-label="In phiếu công nghệ" onClick={onIn}>
            <Icon name="printer" size={20} />
          </button>
          {hienKetThuc && (
            <button type="button" className="sxx-nut sxx-nut--toi" disabled={hd.busy} onClick={ketThuc}>
              <Icon name="badgeCheck" size={20} /><span>Kết thúc</span>
            </button>
          )}
          {hienBatDau && (
            <button type="button" className="sxx-nut sxx-nut--toi" disabled={khoaBatDau} onClick={batDau}>
              <Icon name="play" size={20} /><span>{chuBuoc}</span>
            </button>
          )}
          {hienGhi && (
            <button type="button" className="sxx-nut" disabled={khoaGhi} onClick={() => setHopGhi(true)}>
              <Icon name="edit" size={20} /><span>Ghi sản lượng</span>
            </button>
          )}
        </div>
      </div>

      {hopGhi && ct && (
        <HopGhiSanLuongXuong
          congViecId={buoc.cong_viec_id} tenBuoc={ct.cong_viec.ten_cong_doan}
          donVi={ct.cong_viec.don_vi_ra ?? ct.cong_viec.don_vi_vao ?? null} donViTinhLenh={donViTinhLenh}
          tranGhi={ct.tran_ghi} ngayMacDinh={ngayGhi} hd={hd}
          onDong={() => setHopGhi(false)}
          onXong={(_kq, ngay) => { setNgayGhi(ngay); setHopGhi(false); }}
        />
      )}
    </>
  );
}
