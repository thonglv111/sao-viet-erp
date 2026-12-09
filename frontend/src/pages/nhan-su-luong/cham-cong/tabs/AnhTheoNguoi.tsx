// "Xem cả tháng": mọi ảnh chấm công một tháng của một nhân viên, gom theo ngày công.
import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { anhNho, api, assetUrl, type AnhMauKhuonMat, type AttendanceLog, type NgayChamCong } from "../../../../api/client";
import { MonthPicker } from "../../../../components/MonthPicker";
import { Select, type SelectOption } from "../../../../components/Select";
import { AnhCham, ChipNhan } from "../components/AnhChamCong";
import { XemNgayModal } from "../modals/XemNgayModal";
import { useNhanLoc } from "../dieu-kien-cham-cong";
import { CHU_KHONG_ANH, cacNhan, chuaTungCoAnh, khoangThang } from "../shared/nhanMat";
import { gioPhut, khoaNgay, ngaySo, thuNgay } from "../shared/ngayCong";

/** Một tháng của một người tối đa 31 ngày công: một trang là đủ. */
const CO_TRANG = 60;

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
  const [xemKhoa, setXemKhoa] = useState<string | null>(null);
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
    setXemKhoa(null);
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

  const viTri = ds && xemKhoa != null ? ds.findIndex((n) => khoaNgay(n) === xemKhoa) : -1;
  const dangXem = viTri >= 0 ? ds![viTri] : null;
  const soLuot = ds?.reduce((t, n) => t + n.luot.length, 0) ?? 0;

  const oLuot = (n: NgayChamCong, l: AttendanceLog) => {
    const khongAnh = chuaTungCoAnh(l);
    const nhan = cacNhan(l);
    return (
      <li key={l.id}>
        <button
          type="button"
          className={`cc-luoi-anh__o${l.bo_luc ? " is-bo" : ""}${nhan.length ? ` co-nhan--${nhan[0].sac}` : ""}`}
          onClick={() => setXemKhoa(khoaNgay(n))}
          aria-label={`Xem ảnh ${n.employee_name ?? tenNguoi}, lượt ${gioPhut(l.checked_at)} ngày ${ngaySo(n.ngay)}`}
        >
          <span className="cc-luoi-anh__anh">
            {khongAnh && <span>{CHU_KHONG_ANH}</span>}
            <AnhCham src={anhNho(l.anh_url)} alt="" canh={160} luoi />
          </span>
          <span className="cc-luoi-anh__chu">
            <span className={l.bo_luc ? "is-thu-hoi" : undefined}>{gioPhut(l.checked_at)}</span>
            <span>{l.check_type === "in" ? "Vào" : "Ra"}</span>
          </span>
          <span className="cc-luoi-anh__nhan">
            {l.is_manual && <span className="cc-nhan cc-nhan--xanh">Chấm bù</span>}
            <ChipNhan ds={nhan.filter((x) => !(khongAnh && x.chu === CHU_KHONG_ANH))} />
          </span>
        </button>
      </li>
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
        {soLuot > 0 && <span className="cc-theo-nguoi__so">{soLuot} lượt</span>}
      </div>

      <div className="cc-theo-nguoi__than">
        {/* Ảnh đăng ký đứng yên khi cuộn (cột trái; điện thoại ở đầu), để so với từng lượt. */}
        <figure className="cc-theo-nguoi__mau">
          <div className="cc-theo-nguoi__mau-anh">
            {mauNay && !mauNay.anh_url && <span>Chưa có ảnh đăng ký</span>}
            <AnhCham key={mauNay?.anh_url} src={assetUrl(mauNay?.anh_url)} alt="Ảnh đăng ký" canh={120} />
          </div>
          <figcaption>Ảnh đăng ký</figcaption>
        </figure>
        <div className="cc-theo-nguoi__luoi">
          {loi ? (
            <div className="banner banner--error" role="alert">
              Không tải được ảnh. <button type="button" className="btn btn--ghost" onClick={nap}>Thử lại</button>
            </div>
          ) : ds == null ? (
            <ul className="cc-luoi-anh" aria-busy="true" aria-label="Đang tải ảnh">
              {Array.from({ length: 12 }, (_, i) => (
                <li key={i} className="cc-luoi-anh__cho" />
              ))}
            </ul>
          ) : ds.length === 0 ? (
            <p className="ns__empty">
              {chiNhan ? "Tháng này không có ngày nào mang nhãn." : "Tháng này chưa có lượt chấm nào."}
            </p>
          ) : (
            ds.map((n) => (
              <section key={n.ngay} className="cc-theo-nguoi__ngay">
                <h3>{thuNgay(n.ngay)}</h3>
                <ul className="cc-luoi-anh">{n.luot.map((l) => oLuot(n, l))}</ul>
              </section>
            ))
          )}
        </div>
      </div>

      {dangXem && (
        <XemNgayModal
          token={token}
          ngay={dangXem}
          thuTu={viTri + 1}
          tong={ds!.length}
          keBen={[ds![viTri - 1], ds![viTri + 1]].filter(Boolean)}
          coTruoc={viTri > 0}
          coSau={viTri < ds!.length - 1}
          onTruoc={() => setXemKhoa(khoaNgay(ds![viTri - 1]))}
          onSau={() => setXemKhoa(khoaNgay(ds![viTri + 1]))}
          onDong={() => setXemKhoa(null)}
          onDoiNgay={(moi) => setDs((cu) => cu && cu.map((n) => (khoaNgay(n) === khoaNgay(moi) ? moi : n)))}
          onDoiMau={(id) => {
            setLanMau((v) => v + 1);
            setDs((cu) =>
              cu && cu.map((n) =>
                n.employee_id !== id ? n : {
                  ...n,
                  luot: n.luot.map((l) => (l.anh_url ? { ...l, mat_ket_qua: "cho", mat_giong_ten: null } : l)),
                },
              ),
            );
          }}
        />
      )}
    </div>
  );
}
