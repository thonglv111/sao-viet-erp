// "Xem cả tháng": ảnh chấm công một tháng của một nhân viên. Trái là các ngày công, phải là ảnh đăng ký
// đứng cạnh ảnh từng lượt còn tính công; lượt đã thu hồi gom riêng bên dưới.
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, X } from "lucide-react";
import { anhNho, api, assetUrl, type AnhMauKhuonMat, type AttendanceLog, type NgayChamCong } from "../../../../api/client";
import { MonthPicker } from "../../../../components/MonthPicker";
import { Select, type SelectOption } from "../../../../components/Select";
import { homNayVN } from "../../../../utils/ky";
import { AnhCham, ChipNhan } from "../components/AnhChamCong";
import { HoiViecNgay, chuThuHoi, tenLuot, useViecNgayCong } from "../components/ViecNgayCong";
import { XemNgayModal } from "../modals/XemNgayModal";
import { useNhanLoc } from "../dieu-kien-cham-cong";
import { CHU_KHONG_ANH, cacNhan, chuaTungCoAnh, khoangThang } from "../shared/nhanMat";
import { ghepCap, khacNgay, khoaNgay, thuNgay, xepNgay } from "../shared/ngayCong";

/** Một tháng của một người tối đa 31 ngày công: một trang là đủ. */
const CO_TRANG = 60;

const TEN_VIEC = { "thu-hoi": "Thu hồi ngày công", "khoi-phuc": "Khôi phục ngày công", mau: "Đổi ảnh đăng ký" };

/** Nhãn khuôn mặt của một lượt. "Đã thu hồi" do khối chứa nói; ô ảnh đã ghi "Không có ảnh" thì thôi nhắc. */
function nhanCua(l: AttendanceLog) {
  const khongAnh = chuaTungCoAnh(l) || l.is_manual;
  return cacNhan({ ...l, bo_luc: null }).filter((x) => !(khongAnh && x.chu === CHU_KHONG_ANH));
}

/** Một dòng ở danh sách ngày: giờ đang tính công và điều cần để ý nhất. */
function tomTat(n: NgayChamCong) {
  const { vao, ra, thuHoiHet } = xepNgay(n);
  if (thuHoiHet) return { gio: "Không tính công", chip: { chu: "Đã thu hồi", sac: "xam" } };
  const gio = [vao, ra].flatMap((l) => (l ? [tenLuot(l)] : [])).join(" → ");
  if (n.luot.some((l) => !l.bo_luc && cacNhan(l).length > 0)) return { gio, chip: { chu: "Cần xem", sac: "vang" } };
  // Hôm nay chưa chấm ra là đang làm, không phải thiếu.
  if (!ra && n.ngay !== homNayVN()) return { gio, chip: { chu: "Thiếu giờ ra", sac: "xanh" } };
  if (!vao) return { gio, chip: { chu: "Thiếu giờ vào", sac: "xanh" } };
  return { gio, chip: null };
}

export function AnhTheoNguoi({
  token,
  employeeId,
  tenNguoi,
  thang: thangDau,
  onQuayLai,
}: {
  token: string;
  employeeId: number;
  tenNguoi: string;
  /** "YYYY-MM" mở đầu. */
  thang: string;
  onQuayLai: () => void;
}) {
  const [nv, setNv] = useState(employeeId);
  const [thang, setThang] = useState(thangDau);
  const [ds, setDs] = useState<NgayChamCong[] | null>(null);
  const [loi, setLoi] = useState(false);
  const [chonKhoa, setChonKhoa] = useState<string | null>(null);
  const [xemLon, setXemLon] = useState(false);
  const [chiNhan, setChiNhan] = useState(false);
  const nhanLoc = useNhanLoc();
  const [mau, setMau] = useState<{ nv: number; anh: AnhMauKhuonMat } | null>(null);
  const [lanMau, setLanMau] = useState(0);
  const [nguoi, setNguoi] = useState<SelectOption<number>[]>([{ value: employeeId, label: tenNguoi }]);

  useEffect(() => {
    api.attendance
      .locLogs(token, "nhan_vien")
      .then((r) => {
        const loc = r.map((o) => ({ value: o.id, label: o.ten }));
        setNguoi(loc.some((o) => o.value === employeeId) ? loc : [{ value: employeeId, label: tenNguoi }, ...loc]);
      })
      .catch(() => {});
  }, [token, employeeId, tenNguoi]);

  useEffect(() => {
    let con = true;
    api.attendance
      .anhMau(token, nv)
      .then((anh) => con && setMau({ nv, anh }))
      .catch(() => {});
    return () => {
      con = false;
    };
  }, [token, nv, lanMau]);
  const mauNay = mau?.nv === nv ? mau.anh : undefined;

  /** Chỉ nhận phản hồi của lượt tải mới nhất. */
  const luotTai = useRef(0);
  const nap = useCallback(() => {
    const luot = ++luotTai.current;
    setLoi(false);
    setDs(null);
    setChonKhoa(null);
    setXemLon(false);
    api.attendance
      .nhatKyNgay(token, {
        employee_id: nv,
        ...khoangThang(thang),
        moc: "cham",
        nhan: chiNhan ? nhanLoc.map((n) => n.value) : undefined,
        page: 1,
        size: CO_TRANG,
      })
      .then((r) => luot === luotTai.current && setDs(r.items))
      .catch(() => luot === luotTai.current && setLoi(true));
  }, [token, nv, thang, chiNhan, nhanLoc]);
  useEffect(nap, [nap]);

  // Chưa bấm ngày nào thì xem ngày đầu danh sách (mới nhất).
  const viTri = ds ? Math.max(0, ds.findIndex((n) => khoaNgay(n) === chonKhoa)) : 0;
  const chon = ds?.[viTri] ?? null;

  const doiNgay = (moi: NgayChamCong) =>
    setDs((cu) => cu && cu.map((n) => (khoaNgay(n) === khoaNgay(moi) ? moi : n)));
  const doiMau = (id: number) => {
    setLanMau((v) => v + 1);
    setDs((cu) =>
      cu && cu.map((n) =>
        n.employee_id !== id ? n : {
          ...n,
          luot: n.luot.map((l) => (l.anh_url ? { ...l, mat_ket_qua: "cho", mat_giong_ten: null, mat_khong_giong: false } : l)),
        },
      ),
    );
  };
  const viec = useViecNgayCong({ token, ngay: chon, onDoiNgay: doiNgay, onDoiMau: doiMau });

  useEffect(() => {
    if (!viec.mo) return;
    const phim = (e: KeyboardEvent) => e.key === "Escape" && !viec.gui && viec.dong();
    window.addEventListener("keydown", phim);
    return () => window.removeEventListener("keydown", phim);
  });

  const oAnh = (l: AttendanceLog, canh: number) => (
    <button
      type="button"
      className="cc-tn__khung"
      onClick={() => setXemLon(true)}
      aria-label={`Xem ảnh lớn, lượt ${tenLuot(l)}`}
    >
      {chuaTungCoAnh(l) && <span>{CHU_KHONG_ANH}</span>}
      <AnhCham key={l.id} src={anhNho(l.anh_url)} alt="" canh={canh} luoi />
    </button>
  );

  const oTinh = (l: AttendanceLog | null, loai: "vao" | "ra", n: NgayChamCong) => {
    if (!l) {
      const thieu = loai === "vao" ? "Không có lượt vào" : n.ngay === homNayVN() ? "Chưa chấm ra" : "Không có lượt ra";
      return (
        <div className={`cc-tn__o cc-tn__o--${loai}`}>
          <span className="cc-tn__ten">{loai === "vao" ? "Vào" : "Ra"}</span>
          <div className="cc-tn__thieu">{thieu}</div>
        </div>
      );
    }
    return (
      <div className={`cc-tn__o cc-tn__o--${loai}`}>
        <span className="cc-tn__ten">
          <span>{tenLuot(l)}</span>
          {khacNgay(l, n.ngay) && <span className="cc-xn__phu">ngày {khacNgay(l, n.ngay)}</span>}
        </span>
        {oAnh(l, 240)}
        <span className="cc-tn__nhan">
          {l.is_manual && <span className="cc-nhan cc-nhan--xanh">Chấm bù</span>}
          <ChipNhan ds={nhanCua(l)} />
        </span>
        {l.anh_url && (
          <button type="button" className="cc-tn__mau-nut" disabled={viec.gui}
            aria-label={`Dùng làm ảnh đăng ký, lượt ${tenLuot(l)}`}
            onClick={() => viec.setMo({ viec: "mau", luot: l })}>
            Dùng làm ảnh đăng ký
          </button>
        )}
      </div>
    );
  };

  const oBo = (l: AttendanceLog) => (
    <div className="cc-tn__nho">
      {oAnh(l, 72)}
      <span>{tenLuot(l)}</span>
      <ChipNhan ds={nhanCua(l).map((x) => ({ ...x, sac: "xam" as const }))} />
    </div>
  );

  const chiTiet = (n: NgayChamCong) => {
    const tinh = n.luot.filter((l) => !l.bo_luc);
    const bo = n.luot.filter((l) => l.bo_luc);
    return (
      <section className="cc-tn__chi" aria-label={thuNgay(n.ngay)}>
        {viec.canhBao && (
          <div className="cc-xn__canhbao" role="status">
            {viec.canhBao}
          </div>
        )}
        <div className="cc-tn__luoi" role="group" aria-label="Lượt đang tính công">
          <figure className="cc-tn__o cc-tn__o--mau">
            <figcaption className="cc-tn__ten">Ảnh đăng ký</figcaption>
            <div className="cc-tn__khung">
              {mauNay && !mauNay.anh_url && <span>Chưa có ảnh đăng ký</span>}
              <AnhCham key={mauNay?.anh_url} src={assetUrl(mauNay?.anh_url)} alt="Ảnh đăng ký" canh={240} />
            </div>
          </figure>
          {tinh.length === 0 ? (
            <p className="cc-tn__khong">Ngày này không còn lượt nào tính công.</p>
          ) : (
            ghepCap(tinh).map((c) => (
              <Fragment key={(c.vao ?? c.ra)!.id}>
                {oTinh(c.vao, "vao", n)}
                {oTinh(c.ra, "ra", n)}
              </Fragment>
            ))
          )}
        </div>
        {tinh.length > 0 && (
          <div className="cc-tn__viec">
            <button type="button" className="btn btn--danger" onClick={() => viec.setMo({ viec: "thu-hoi" })}>
              Thu hồi ngày công
            </button>
          </div>
        )}
        {bo.length > 0 && (
          <div className="cc-tn__bo" role="group" aria-label="Lượt đã thu hồi">
            <div className="cc-tn__bo-dau">
              <span className="cc-nhan cc-nhan--xam">{bo.length} lượt đã thu hồi</span>
              {n.thu_hoi && (
                <>
                  <span className="cc-xn__lydo">“{n.thu_hoi.ly_do}”</span>
                  <span className="cc-xn__phu">{chuThuHoi(n.thu_hoi)}</span>
                </>
              )}
              <button type="button" className="btn btn--ghost cc-tn__khoi-phuc"
                onClick={() => viec.setMo({ viec: "khoi-phuc" })}>
                Khôi phục
              </button>
            </div>
            <ul className="cc-tn__caps">
              {ghepCap(bo).map((c) => (
                <li key={(c.vao ?? c.ra)!.id}>
                  {c.vao && oBo(c.vao)}
                  {c.vao && c.ra && <span className="cc-tn__mui" aria-hidden="true">→</span>}
                  {c.ra && oBo(c.ra)}
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    );
  };

  return (
    <div>
      <div className="cc-toolbar cc-theo-nguoi__thanh">
        <button type="button" className="btn btn--ghost" onClick={onQuayLai}>
          <ArrowLeft size={14} /> Quay lại nhật ký
        </button>
        <div className="cc-theo-nguoi__nguoi">
          <Select<number> ariaLabel="Nhân viên" searchable options={nguoi} value={nv} onChange={setNv} />
        </div>
        <MonthPicker ariaLabel="Chọn tháng" value={thang} onChange={(v) => v && setThang(v)} />
        <label className="cc-theo-nguoi__chi-nhan">
          <input type="checkbox" checked={chiNhan} onChange={(e) => setChiNhan(e.target.checked)} />
          <span>Chỉ ngày có nhãn</span>
        </label>
      </div>

      {loi ? (
        <div className="banner banner--error" role="alert">
          Không tải được ảnh. <button type="button" className="btn btn--ghost" onClick={nap}>Thử lại</button>
        </div>
      ) : ds == null ? (
        <div className="cc-tn" aria-busy="true" aria-label="Đang tải ảnh">
          <div className="cc-tn__cho" />
          <div className="cc-tn__cho cc-tn__cho--chi" />
        </div>
      ) : !chon ? (
        <p className="ns__empty">
          {chiNhan ? "Tháng này không có ngày nào mang nhãn." : "Tháng này chưa có lượt chấm nào."}
        </p>
      ) : (
        <div className="cc-tn">
          <ul className="cc-tn__ds" aria-label="Ngày công">
            {ds.map((n) => {
              const t = tomTat(n);
              return (
                <li key={n.ngay}>
                  <button type="button" className="cc-tn__ngay" aria-current={n === chon}
                    onClick={() => setChonKhoa(khoaNgay(n))}>
                    <span>{thuNgay(n.ngay)}</span>
                    <span className="cc-tn__gio">{t.gio}</span>
                    {t.chip && <span className={`cc-nhan cc-nhan--${t.chip.sac}`}>{t.chip.chu}</span>}
                  </button>
                </li>
              );
            })}
          </ul>
          {chiTiet(chon)}
        </div>
      )}

      {chon && viec.mo && !xemLon && (
        <div className="ns-modal" role="dialog" aria-modal="true" aria-label={TEN_VIEC[viec.mo.viec]}>
          <div className="ns-modal__box cc-tn__hop">
            <header>
              <h2>{TEN_VIEC[viec.mo.viec]}</h2>
              <button type="button" className="ns-modal__x" onClick={viec.dong} disabled={viec.gui} aria-label="Đóng">
                <X size={16} />
              </button>
            </header>
            {viec.loi && (
              <div className="banner banner--error" role="alert">
                {viec.loi}
              </div>
            )}
            <HoiViecNgay viec={viec} ngay={chon} />
          </div>
        </div>
      )}

      {chon && xemLon && (
        <XemNgayModal
          token={token}
          ngay={chon}
          thuTu={viTri + 1}
          tong={ds!.length}
          keBen={[ds![viTri - 1], ds![viTri + 1]].filter(Boolean)}
          coTruoc={viTri > 0}
          coSau={viTri < ds!.length - 1}
          onTruoc={() => setChonKhoa(khoaNgay(ds![viTri - 1]))}
          onSau={() => setChonKhoa(khoaNgay(ds![viTri + 1]))}
          onDong={() => setXemLon(false)}
          onDoiNgay={doiNgay}
          onDoiMau={doiMau}
        />
      )}
    </div>
  );
}
