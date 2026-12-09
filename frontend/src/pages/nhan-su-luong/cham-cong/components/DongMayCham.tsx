// Dòng "Máy chấm công" trong thẻ Trung tâm Chấm công (tab Chấm công của tôi): một câu trạng thái, chỉ
// có nút "Huỷ yêu cầu" khi đang chờ duyệt (Đợt 2: máy tự nhận / tự gửi yêu cầu ở lượt chấm, không còn nút đăng ký).
import { useState } from "react";
import { Smartphone } from "lucide-react";
import { ApiError, api, type MayChamStatus } from "../../../../api/client";
import { ConfirmDialog } from "../../../../components/ConfirmDialog";
import { phatToast } from "../../../../lib/toastNoi";
import { useTat } from "../../../../auth/permissions";
import { dongMayCham } from "../shared/mayCham";

export function DongMayCham({
  token,
  may,
  onDoi,
}: {
  token: string;
  may: MayChamStatus;
  /** Gọi sau khi huỷ thành công → nạp lại trạng thái chấm công. */
  onDoi: () => void;
}) {
  const [dangGui, setDangGui] = useState(false);
  const [hoiHuy, setHoiHuy] = useState(false);
  const dong = dongMayCham(may);
  const tat = useTat();

  async function chay(viec: () => Promise<unknown>, thanhCong: string) {
    setDangGui(true);
    try {
      await viec();
      phatToast(thanhCong, "ok");
      onDoi();
    } catch (e) {
      phatToast(e instanceof ApiError || e instanceof Error ? e.message : "Không gửi được, thử lại sau.", "warn");
    } finally {
      setDangGui(false);
      setHoiHuy(false);
    }
  }

  function bamNut() {
    if (!dong.nut || dangGui) return;
    setHoiHuy(true);
  }

  return (
    <>
      <div className={`cc-may-cham${dong.mo ? " cc-may-cham--mo" : ""}`}>
        <Smartphone size={14} className="cc-may-cham__ic" aria-hidden="true" />
        <span className="cc-may-cham__cau" title={dong.cau}>{dong.cau}</span>
        {dong.nut && (
          <button type="button" className="btn btn--ghost cc-may-cham__nut" onClick={bamNut} disabled={dangGui}>
            {dong.nut.nhan}
          </button>
        )}
      </div>
      {may.trung_may_app && !tat("app_dien_thoai") && (
        <p className="cc-may-cham__goi-y">
          Đây là điện thoại của bạn? Cài app rồi chấm trong app.{" "}
          <a className="cc-tai-app-link" href="#tai-app" target="_blank" rel="noopener">
            Tải app
          </a>
        </p>
      )}
      <ConfirmDialog
        open={hoiHuy}
        title="Huỷ yêu cầu duyệt máy?"
        message="Máy này sẽ không được duyệt nữa. Lần chấm công sau trên máy này sẽ gửi lại yêu cầu."
        confirmLabel="Huỷ yêu cầu"
        cancelLabel="Giữ lại"
        busy={dangGui}
        onConfirm={() => void chay(() => api.attendance.cancelDevice(token), "Đã huỷ yêu cầu duyệt máy")}
        onCancel={() => setHoiHuy(false)}
      />
    </>
  );
}
