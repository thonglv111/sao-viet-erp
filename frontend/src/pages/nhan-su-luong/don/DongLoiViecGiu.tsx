// Hỏi việc đang giữ hỏng thì bảng vẫn có dữ liệu, chỉ thiếu nút Duyệt: báo một dòng trên bảng.
import "./don.css";

export function DongLoiViecGiu({ onThuLai }: { onThuLai: () => void }) {
  return (
    <div className="don-loi-giu" role="alert">
      <span>Chưa biết dòng nào đang chờ bạn duyệt.</span>
      <button type="button" className="btn btn--secondary" onClick={onThuLai}>Thử lại</button>
    </div>
  );
}
