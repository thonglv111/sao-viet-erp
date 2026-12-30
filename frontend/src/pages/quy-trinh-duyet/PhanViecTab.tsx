// Tab Phân việc: khâu nào bật, hạn chia, hạn làm, vai nào nhận và nhận bằng cách nào. Một nút Lưu cho cả bảng.
import { useAuth } from "../../auth/useAuth";
import { DiscardChangesDialog } from "../../components/DiscardChangesDialog";
import { KhoiPhanViec } from "../../components/phan-viec/KhoiPhanViec";
import { usePhanViec } from "../../components/phan-viec/usePhanViec";
import { useChanRoiTrang } from "../../lib/chanRoiTrang";
import { phatToast } from "../../lib/toastNoi";

export function PhanViecTab({ suaDuoc, onVe, onMoPhongBan }: {
  suaDuoc: boolean;
  onVe: () => void;
  onMoPhongBan?: () => void;
}) {
  const token = useAuth().token;
  const pv = usePhanViec(token, true, true);
  const chanRoi = useChanRoiTrang(pv.doi, onVe, pv.boSua);

  const luu = async () => {
    if (await pv.luu()) phatToast("Đã lưu phân việc.", "ok");
  };

  return (
    <div className="qtd__bang-khoi">
      <p className="qtd__mo">
        Chứng từ trước xong thì việc lập chứng từ sau tới người nhận. Hạn để trống là không nhắc.
      </p>
      <KhoiPhanViec pv={pv} khoa={!suaDuoc} onMoPhongBan={onMoPhongBan} />
      {suaDuoc && !pv.dangTai && !pv.loi && (
        <div className="pv__chan">
          {pv.doi && (
            <button type="button" className="btn btn--ghost" disabled={pv.dangLuu} onClick={pv.boSua}>
              Bỏ thay đổi
            </button>
          )}
          <button type="button" className="btn btn--primary" disabled={!pv.doi || pv.dangLuu} onClick={luu}>
            {pv.dangLuu ? "Đang lưu…" : "Lưu"}
          </button>
        </div>
      )}
      <DiscardChangesDialog open={chanRoi.dangHoi} onDiscard={chanRoi.roi} onKeepEditing={chanRoi.oLai} />
    </div>
  );
}
