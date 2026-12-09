// Hàng lối tắt trên bảng Nhật ký: một bấm lọc theo nhãn, bấm lại là bỏ. Dùng chung trạng thái lọc với
// thanh lọc (nên URL đi theo); số do máy chủ đếm theo kỳ và bộ lọc đang chọn.
import { useNhanLoc, type NhanLoc } from "../dieu-kien-cham-cong";
import "../anh-cham-cong.css";

const SAC: Record<NhanLoc, string> = { khong_dung: "cam", nghi_gia: "do", khong_ro: "vang", khong_anh: "tim", da_bo: "xam" };

export function LoiTatNhan({
  dem,
  chon,
  onChon,
  homNay,
  onHomNay,
}: {
  /** null = đang tải hoặc tải lỗi. */
  dem: Record<string, number> | null;
  chon: NhanLoc[];
  onChon: (nhan: NhanLoc[] | undefined) => void;
  homNay: boolean;
  onHomNay: () => void;
}) {
  const nhanLoc = useNhanLoc();
  const o = (khoa: string, ten: string, sac: string, bat: boolean, bam: () => void) => {
    const so = dem?.[khoa];
    return (
      <button
        key={khoa}
        type="button"
        className={`cc-loitat__o cc-loitat__o--${sac}${so === 0 ? " is-khong" : ""}`}
        aria-pressed={bat}
        disabled={so === 0 && !bat}
        onClick={bam}
      >
        <span>{ten}</span>
        <span className="cc-loitat__so">{so ?? ""}</span>
      </button>
    );
  };

  return (
    <div className="cc-loitat" role="group" aria-label="Lối tắt theo nhãn">
      <button type="button" className="cc-loitat__o cc-loitat__ngay" aria-pressed={homNay} onClick={onHomNay}>
        Hôm nay
      </button>
      {o("tat_ca", "Tất cả", "tat", chon.length === 0, () => onChon(undefined))}
      {nhanLoc.map((n) =>
        o(n.value, n.nhan, SAC[n.value], chon.includes(n.value), () => {
          const conLai = chon.filter((v) => v !== n.value);
          if (!chon.includes(n.value)) onChon([n.value]);
          else onChon(conLai.length ? conLai : undefined);
        }),
      )}
    </div>
  );
}
