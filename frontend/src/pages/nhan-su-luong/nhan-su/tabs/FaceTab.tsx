// Tab Khuôn mặt của hồ sơ nhân sự: xem ảnh đã đăng ký, đổi bằng một ảnh chấm công, hoặc gỡ.
import { useCallback, useEffect, useState } from "react";
import { api, assetUrl, type AnhMauKhuonMat } from "../../../../api/client";
import { ConfirmDialog } from "../../../../components/ConfirmDialog";
import { EmptyState } from "../../../../components/EmptyState";
import { AnhCham } from "../../cham-cong/components/AnhChamCong";
import { gioNgayVN, ngayCoThu } from "../../cham-cong/shared/nhanMat";
import { ChonAnhMauModal, timLuotCoAnh } from "../modals/ChonAnhMauModal";
import { errMsg } from "../shared/helpers";
import { useNapGiuQuaTab, type BoNhoTab } from "../shared/useNapGiuQuaTab";
import "./face-tab.css";

function nguonAnh(m: AnhMauKhuonMat): string | null {
  if (m.nguon === "tu_dong") return "Tự động, từ lần chấm công đầu tiên rõ mặt";
  if (m.nguon === "nhan_su") return `${m.nguoi_doi || "Nhân sự"} đổi`;
  return null;
}

export function FaceTab({
  token,
  employeeId,
  tenNguoi,
  canXemLuot,
  boNho,
}: {
  token: string;
  employeeId: number;
  tenNguoi: string;
  /** Quyền xem Nhật ký chấm công — lưới chọn ảnh đọc từ đó. */
  canXemLuot: boolean;
  boNho: BoNhoTab;
}) {
  const { data: mau, loi, napLai } = useNapGiuQuaTab<AnhMauKhuonMat>(boNho, "face", () =>
    api.attendance.anhMau(token, employeeId),
  );
  const [coAnhDeChon, setCoAnhDeChon] = useState(false);
  const [phongTo, setPhongTo] = useState(false);
  const [chonAnh, setChonAnh] = useState(false);
  const [hoiGo, setHoiGo] = useState(false);
  const [dangGo, setDangGo] = useState(false);
  const [loiGo, setLoiGo] = useState<string | null>(null);
  const [bao, setBao] = useState<{ chu: string; canhBao: string | null } | null>(null);

  const chuaCo = mau != null && !mau.anh_url;
  // Chưa đăng ký: chỉ mời "Chọn ảnh" khi thật sự có ảnh để chọn.
  useEffect(() => {
    if (!chuaCo || !canXemLuot) return;
    let con = true;
    timLuotCoAnh(token, employeeId)
      // Còn trang chưa xem cũng mời: trong hộp chọn có nút xem lượt cũ hơn.
      .then((r) => con && setCoAnhDeChon(r.ds.length > 0 || r.trangKe != null))
      // Không đọc được thì vẫn mời bấm: hộp chọn sẽ nói lỗi và cho Thử lại.
      .catch(() => con && setCoAnhDeChon(true));
    return () => {
      con = false;
    };
  }, [chuaCo, canXemLuot, token, employeeId]);

  const dongPhongTo = useCallback(() => setPhongTo(false), []);
  const dongChon = useCallback(() => setChonAnh(false), []);
  const dongHoi = useCallback(() => setHoiGo(false), []);

  useEffect(() => {
    if (!phongTo) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      dongPhongTo();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [phongTo, dongPhongTo]);

  async function go() {
    setDangGo(true);
    setLoiGo(null);
    try {
      await api.attendance.goKhuonMat(token, employeeId);
      setHoiGo(false);
      setBao({ chu: "Đã gỡ khuôn mặt.", canhBao: null });
      napLai();
    } catch (e) {
      setLoiGo(errMsg(e));
    } finally {
      setDangGo(false);
    }
  }

  if (loi) {
    return (
      <div className="ns-mat-tab">
        <EmptyState trangThai="loi" loi={loi} onThuLai={napLai} />
      </div>
    );
  }
  if (!mau) {
    return (
      <div className="ns-mat-tab">
        <EmptyState trangThai="dang-tai" />
      </div>
    );
  }

  const { time } = gioNgayVN(mau.updated_at);
  const nguon = nguonAnh(mau);
  const thieuQuyen = !canXemLuot && (
    <p className="ns-mat__phu">Muốn chọn ảnh khác cần quyền xem Nhật ký chấm công.</p>
  );

  return (
    <div className="ns-mat-tab">
      {bao && (
        <div className="ns-mat__bao" role="status">
          {bao.chu}
        </div>
      )}
      {bao?.canhBao && (
        <div className="ns-mat__canhbao" role="alert">
          {bao.canhBao}
        </div>
      )}

      {mau.anh_url ? (
        <div className="ns-mat">
          <button type="button" className="ns-mat__anh" aria-label="Phóng to ảnh khuôn mặt"
            onClick={() => setPhongTo(true)}>
            <AnhCham key={mau.anh_url} src={assetUrl(mau.anh_url)} alt="" canh={240} />
          </button>
          <div className="ns-mat__tin">
            {mau.updated_at && (
              <p>
                Đăng ký ngày {ngayCoThu(mau.updated_at).split(" ").pop()}, {time.slice(0, 5)}
              </p>
            )}
            {nguon && <p className="ns-mat__phu">{nguon}</p>}
            <div className="ns-mat__nut">
              {canXemLuot && (
                <button type="button" className="btn btn--ghost" onClick={() => setChonAnh(true)}>
                  Đổi ảnh
                </button>
              )}
              <button type="button" className="btn btn--ghost ns-danger"
                onClick={() => {
                  setLoiGo(null);
                  setHoiGo(true);
                }}>
                Gỡ
              </button>
            </div>
            {thieuQuyen}
          </div>
        </div>
      ) : (
        <div className="ns-mat-trong">
          <p>Chưa đăng ký khuôn mặt</p>
          <p className="ns-mat__phu">Lần chấm công rõ mặt kế tiếp sẽ tự đăng ký.</p>
          {canXemLuot && coAnhDeChon && (
            <button type="button" className="btn btn--ghost" onClick={() => setChonAnh(true)}>
              Chọn ảnh
            </button>
          )}
          {thieuQuyen}
        </div>
      )}

      {phongTo && mau.anh_url && (
        <div className="ns-modal" onClick={dongPhongTo}>
          <div className="ns-modal__box ns-mat-to" role="dialog" aria-modal="true"
            aria-label={`Khuôn mặt của ${tenNguoi}`} onClick={(e) => e.stopPropagation()}>
            <div className="ns-modal__head">
              <h2>Khuôn mặt của {tenNguoi}</h2>
              <button type="button" className="ns-modal__x" aria-label="Đóng" autoFocus onClick={dongPhongTo}>
                ×
              </button>
            </div>
            <div className="ns-modal__body">
              <div className="ns-mat-so__khung">
                <AnhCham src={assetUrl(mau.anh_url)} alt={`Khuôn mặt của ${tenNguoi}`} canh={640} />
              </div>
            </div>
          </div>
        </div>
      )}

      {chonAnh && (
        <ChonAnhMauModal
          token={token}
          employeeId={employeeId}
          anhDangDung={mau.anh_url}
          onDong={dongChon}
          onXong={(canhBao) => {
            setChonAnh(false);
            setBao({ chu: mau.anh_url ? "Đã đổi ảnh khuôn mặt." : "Đã chọn ảnh khuôn mặt.", canhBao });
            napLai();
          }}
        />
      )}

      <ConfirmDialog
        open={hoiGo}
        title="Gỡ khuôn mặt"
        message={`Gỡ khuôn mặt của ${tenNguoi}? Lần chấm công rõ mặt kế tiếp sẽ tự đăng ký lại.`}
        confirmLabel="Gỡ khuôn mặt"
        cancelLabel="Thôi"
        danger
        busy={dangGo}
        error={loiGo}
        onConfirm={() => void go()}
        onCancel={dongHoi}
      />
    </div>
  );
}
