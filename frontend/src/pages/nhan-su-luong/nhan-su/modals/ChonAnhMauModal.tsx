// Chọn một ảnh chấm công làm khuôn mặt đăng ký: lưới lượt gần nhất → so với ảnh đang dùng → xác nhận.
import { useCallback, useEffect, useRef, useState } from "react";
import { anhNho, api, assetUrl, type AttendanceLog } from "../../../../api/client";
import { EmptyState } from "../../../../components/EmptyState";
import { AnhCham, ChipNhan } from "../../cham-cong/components/AnhChamCong";
import { cacNhan, gioNgayVN, ngayCoThu } from "../../cham-cong/shared/nhanMat";
import { errMsg } from "../shared/helpers";

const CO_TRANG = 60;
/** Một lần bấm tìm tối đa chừng này trang: người chấm máy lâu ngày có thể cả loạt lượt không ảnh. */
const TOI_DA_TRANG = 5;

const ngayVN = (iso: string) => ngayCoThu(iso).split(" ").pop()!;

/** Lượt còn dùng làm ảnh được, từ trang `tu` trở đi. `trangKe` rỗng = đã hết. */
export async function timLuotCoAnh(
  token: string,
  employeeId: number,
  tu = 1,
): Promise<{ ds: AttendanceLog[]; trangKe: number | null }> {
  for (let page = tu; ; page++) {
    const r = await api.attendance.logs(token, { employee_id: employeeId, page, size: CO_TRANG });
    const ds = r.items.filter((l) => l.anh_url && !l.bo_luc);
    const con = r.items.length > 0 && page * CO_TRANG < r.total;
    if (ds.length || !con || page - tu + 1 >= TOI_DA_TRANG) return { ds, trangKe: con ? page + 1 : null };
  }
}

export function ChonAnhMauModal({
  token,
  employeeId,
  anhDangDung,
  onDong,
  onXong,
}: {
  token: string;
  employeeId: number;
  anhDangDung: string | null;
  onDong: () => void;
  onXong: (canhBao: string | null) => void;
}) {
  const [ds, setDs] = useState<AttendanceLog[] | null>(null);
  const [trangKe, setTrangKe] = useState<number | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangTai, setDangTai] = useState(false);
  const [chon, setChon] = useState<AttendanceLog | null>(null);
  const [dangGui, setDangGui] = useState(false);
  const [loiGui, setLoiGui] = useState<string | null>(null);
  const tieuDe = anhDangDung ? "Đổi ảnh khuôn mặt" : "Chọn ảnh khuôn mặt";
  const hopRef = useRef<HTMLDivElement>(null);

  const nap = useCallback(
    async (tu: number) => {
      setDangTai(true);
      setLoi(null);
      try {
        const r = await timLuotCoAnh(token, employeeId, tu);
        setDs((cu) => (tu === 1 ? r.ds : [...(cu ?? []), ...r.ds]));
        setTrangKe(r.trangKe);
      } catch (e) {
        setLoi(errMsg(e));
      } finally {
        setDangTai(false);
      }
    },
    [token, employeeId],
  );

  useEffect(() => {
    void nap(1);
  }, [nap]);

  useEffect(() => {
    hopRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || dangGui) return;
      e.preventDefault();
      onDong();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [dangGui, onDong]);

  async function dungAnh() {
    if (!chon) return;
    setDangGui(true);
    setLoiGui(null);
    try {
      const r = await api.attendance.lamAnhMau(token, chon.id);
      onXong(r.canh_bao);
    } catch (e) {
      setLoiGui(errMsg(e));
      setDangGui(false);
    }
  }

  const chuLuot = (l: AttendanceLog) => (
    <span className="cc-luoi-anh__chu">
      <span>{ngayVN(l.checked_at)}</span>
      <span>{gioNgayVN(l.checked_at).time.slice(0, 5)}</span>
      <span>{l.check_type === "in" ? "VÀO" : "RA"}</span>
    </span>
  );

  return (
    <div className="ns-modal" onClick={() => !dangGui && onDong()}>
      <div
        ref={hopRef}
        className={`ns-modal__box ns-mat-chon${chon ? " ns-mat-chon--so" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={tieuDe}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="ns-modal__head">
          <h2>{tieuDe}</h2>
          <button type="button" className="ns-modal__x" aria-label="Đóng" disabled={dangGui} onClick={onDong}>
            ×
          </button>
        </div>

        <div className="ns-modal__body">
          {chon ? (
            <>
              <div className={`ns-mat-so${anhDangDung ? "" : " ns-mat-so--mot"}`}>
                {anhDangDung && (
                  <figure>
                    <figcaption>Đang dùng</figcaption>
                    <div className="ns-mat-so__khung">
                      <AnhCham src={assetUrl(anhDangDung)} alt="Ảnh đang dùng" canh={320} />
                    </div>
                  </figure>
                )}
                <figure>
                  <figcaption>Ảnh mới</figcaption>
                  <div className="ns-mat-so__khung">
                    <AnhCham key={chon.id} src={assetUrl(chon.anh_url)} alt="Ảnh mới" canh={320} />
                  </div>
                </figure>
              </div>
              <div className="ns-mat-so__tin">
                {chuLuot(chon)}
                <span className="cc-luoi-anh__nhan">
                  <ChipNhan ds={cacNhan(chon)} />
                </span>
              </div>
              {loiGui && (
                <div className="banner banner--error" role="alert">
                  {loiGui}
                </div>
              )}
            </>
          ) : (
            <>
              {ds == null && !loi && (
                <ul className="cc-luoi-anh" aria-busy="true" aria-label="Đang tải ảnh">
                  {Array.from({ length: 6 }, (_, i) => (
                    <li key={i} className="cc-luoi-anh__cho" />
                  ))}
                </ul>
              )}
              {ds != null && ds.length === 0 && !loi && (
                <p className="ns__empty">
                  {trangKe == null
                    ? "Người này chưa có lượt chấm nào còn ảnh."
                    : "Các lượt gần đây không có ảnh."}
                </p>
              )}
              {ds != null && ds.length > 0 && (
                <ul className="cc-luoi-anh">
                  {ds.map((l) => (
                    <li key={l.id}>
                      <button
                        type="button"
                        className="cc-luoi-anh__o"
                        aria-label={`Chọn ảnh lượt ${gioNgayVN(l.checked_at).time} ngày ${ngayVN(l.checked_at)}`}
                        onClick={() => {
                          setLoiGui(null);
                          setChon(l);
                        }}
                      >
                        <span className="cc-luoi-anh__anh">
                          <AnhCham src={anhNho(l.anh_url, 320)} alt="" canh={160} luoi />
                        </span>
                        {chuLuot(l)}
                        <span className="cc-luoi-anh__nhan">
                          <ChipNhan ds={cacNhan(l)} />
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {loi && <EmptyState trangThai="loi" loi={loi} onThuLai={() => void nap(trangKe ?? 1)} />}
              {!loi && ds != null && trangKe != null && (
                <button
                  type="button"
                  className="btn btn--ghost ns-mat-chon__them"
                  disabled={dangTai}
                  onClick={() => void nap(trangKe)}
                >
                  {dangTai ? "Đang tải…" : "Xem lượt cũ hơn"}
                </button>
              )}
            </>
          )}
        </div>

        {chon && (
          <div className="ns-modal__foot">
            <button type="button" className="btn btn--ghost" disabled={dangGui} onClick={() => setChon(null)}>
              Chọn ảnh khác
            </button>
            <button type="button" className="btn btn--primary" disabled={dangGui} onClick={() => void dungAnh()}>
              {dangGui ? "Đang lưu…" : "Dùng ảnh này"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
