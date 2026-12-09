// Bảng Nhật ký: mỗi người mỗi ngày công một dòng (Vào, Ra, Ghi chú), gom nhóm theo ngày.
import { Fragment } from "react";
import { CameraOff } from "lucide-react";
import { anhNho, type AttendanceLog, type NgayChamCong } from "../../../../api/client";
import { homNayVN } from "../../../../utils/ky";
import { cacNhan, chuaTungCoAnh } from "../shared/nhanMat";
import { gioPhut, khacNgay, khoaNgay, ngaySo, tenNguoiCua, tieuDeNgay, xepNgay } from "../shared/ngayCong";
import { AnhCham, ChipNhan } from "./AnhChamCong";
import "../anh-cham-cong.css";

/** Nhãn khuôn mặt của một lượt; "Đã thu hồi" nói ở cột Ghi chú nên không lặp trong ô. */
const nhanMatCua = (l: AttendanceLog) => cacNhan({ ...l, bo_luc: null });

export function BangNgayCong({
  ds,
  hienNguoi,
  coLoc,
  xemAnh,
  dangTai,
  loiTai,
  onThuLai,
  onMo,
}: {
  /** null = chưa có dữ liệu lần đầu: vẽ khung chờ. */
  ds: NgayChamCong[] | null;
  hienNguoi: boolean;
  coLoc: boolean;
  xemAnh: boolean;
  dangTai: boolean;
  loiTai: boolean;
  onThuLai: () => void;
  onMo: (khoa: string) => void;
}) {
  const soCot = hienNguoi ? 4 : 3;
  const nay = homNayVN();

  const oLuot = (n: NgayChamCong, l: AttendanceLog | null, loai: "vao" | "ra", thuHoiHet: boolean) => {
    const chu = loai === "vao" ? "Vào" : "Ra";
    const thieu = () => {
      const chuThieu = `${n.ngay === nay ? "Chưa" : "Không"} chấm ${chu.toLowerCase()}`;
      return n.ngay === nay || thuHoiHet ? (
        <span className="cc-nk-thieu">{chuThieu}</span>
      ) : (
        <span className="cc-nhan cc-nhan--vang">{chuThieu}</span>
      );
    };
    return (
      <td className={`cc-nk-${loai}`}>
        <span className="cc-nk-loai">{chu}</span>
        {!l ? (
          <div className="cc-nk-o cc-nk-o--thieu">{thieu()}</div>
        ) : (
          <div className="cc-nk-o">
            {xemAnh &&
              (l.is_manual || !l.anh_url ? (
                <button type="button" className="cc-anh-nho cc-anh-nho--trong" onClick={() => onMo(khoaNgay(n))}
                  aria-label={`Xem ảnh ${tenNguoiCua(n)}, ngày ${ngaySo(n.ngay)}, lượt ${chu.toLowerCase()}`}>
                  {chuaTungCoAnh(l) && <CameraOff size={20} aria-hidden="true" />}
                </button>
              ) : (
                <button type="button" className="cc-anh-nho" onClick={() => onMo(khoaNgay(n))}
                  aria-label={`Xem ảnh ${tenNguoiCua(n)}, ngày ${ngaySo(n.ngay)}, lượt ${chu.toLowerCase()}`}>
                  <AnhCham src={anhNho(l.anh_url)} alt="" canh={64} luoi />
                </button>
              ))}
            <div className="cc-nk-tin">
              <div className="cc-nk-gio">
                <span className={`cc-nk-gio__so${l.bo_luc ? " is-thu-hoi" : ""}`}>{gioPhut(l.checked_at)}</span>
                {khacNgay(l, n.ngay) && <span className="cc-nk-khacngay">ngày {khacNgay(l, n.ngay)}</span>}
              </div>
              {(l.is_manual || (xemAnh && nhanMatCua(l).length > 0)) && (
                <div className="cc-nk-nhan">
                  {l.is_manual && <span className="cc-nhan cc-nhan--xanh">Chấm bù</span>}
                  {xemAnh && !l.is_manual && <ChipNhan ds={nhanMatCua(l)} />}
                </div>
              )}
            </div>
          </div>
        )}
      </td>
    );
  };

  const oGhiChu = (n: NgayChamCong, x: ReturnType<typeof xepNgay>) => {
    const ngoai = [x.vao, x.ra, ...x.them].filter(
      (l): l is AttendanceLog => !!l && !l.is_manual && l.within_range === false,
    );
    const them = n.luot.filter((l) => x.them.includes(l));
    return (
      <td className="cc-nk-ghichu">
        {n.thu_hoi && (
          <div className="cc-nk-muc">
            <span className="cc-nhan cc-nhan--xam">Đã thu hồi</span>
            <span className="cc-nk-lydo">{n.thu_hoi.ly_do}</span>
          </div>
        )}
        {them.length > 0 && (
          <div className="cc-nk-muc cc-nk-them">
            Thêm{" "}
            {them.map((l, i) => (
              <Fragment key={l.id}>
                {i > 0 && ", "}
                <span className={l.bo_luc ? "is-thu-hoi" : undefined}>
                  {gioPhut(l.checked_at)} {l.check_type === "in" ? "vào" : "ra"}
                </span>
                {xemAnh && <ChipNhan ds={nhanMatCua(l)} />}
              </Fragment>
            ))}
          </div>
        )}
        {ngoai.map((l) => (
          <div key={l.id} className="cc-nk-muc cc-nk-ngoai">
            {l.check_type === "in" ? "Vào" : "Ra"} ngoài phạm vi
            {l.distance_m != null && ` ${Math.round(l.distance_m)} m`}
          </div>
        ))}
      </td>
    );
  };

  return (
    <div className={`ns__tablewrap cc-nk-khung${dangTai && ds ? " cc-log-dang-tai" : ""}`}>
      {/* Bảng tự lo bản điện thoại (mỗi dòng một khối), không đổi thành thẻ chung. */}
      <table className={`ns__table cc-nk${xemAnh ? " cc-nk--anh" : ""}`} data-khong-the="" aria-busy={dangTai}>
        <thead>
          <tr>
            {hienNguoi && <th className="cc-nk-nguoi">Nhân viên</th>}
            <th className="cc-nk-vao">Vào</th>
            <th className="cc-nk-ra">Ra</th>
            <th className="cc-nk-ghichu">Ghi chú</th>
          </tr>
        </thead>
        <tbody>
          {!ds &&
            Array.from({ length: 6 }, (_, i) => (
              <tr key={i} className="cc-nk-cho" aria-hidden="true">
                {Array.from({ length: soCot }, (_, c) => (
                  <td key={c}>
                    <span />
                  </td>
                ))}
              </tr>
            ))}
          {ds?.map((n, i) => {
            const x = xepNgay(n);
            return (
              <Fragment key={khoaNgay(n)}>
                {(i === 0 || ds[i - 1].ngay !== n.ngay) && (
                  <tr className="cc-nk-ngay">
                    <th colSpan={soCot} scope="colgroup">
                      {tieuDeNgay(n.ngay)}
                    </th>
                  </tr>
                )}
                <tr
                  className={`cc-nk-dong${xemAnh ? " cc-nk-dong--bam" : ""}`}
                  // Bấm đâu trên dòng cũng mở khung; nút ảnh vẫn là lối vào cho bàn phím.
                  onClick={xemAnh ? () => onMo(khoaNgay(n)) : undefined}
                >
                  {hienNguoi && (
                    <td className="cc-nk-nguoi">
                      <span className="cc-nk-ten">{tenNguoiCua(n)}</span>
                      {n.employee_code && <span className="cc-nk-ma">{n.employee_code}</span>}
                    </td>
                  )}
                  {oLuot(n, x.vao, "vao", x.thuHoiHet)}
                  {oLuot(n, x.ra, "ra", x.thuHoiHet)}
                  {oGhiChu(n, x)}
                </tr>
              </Fragment>
            );
          })}
          {ds?.length === 0 && (
            <tr className="cc-nk-trong">
              <td colSpan={soCot} className="ns__empty">
                {loiTai ? (
                  <>
                    <span>Không tải được nhật ký.</span>{" "}
                    <button type="button" className="btn btn--ghost" onClick={onThuLai}>
                      Thử lại
                    </button>
                  </>
                ) : coLoc ? (
                  "Không có ngày công nào khớp bộ lọc."
                ) : (
                  "Chưa có lượt chấm nào."
                )}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
