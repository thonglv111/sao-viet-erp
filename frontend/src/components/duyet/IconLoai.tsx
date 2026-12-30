// Biểu tượng của một LOẠI chứng từ duyệt. Một bảng tra cho mọi màn; hình trùng với mục thanh bên khi loại có màn riêng.
import { Icon, type IconName } from "../Icons";

/** Khóa là `type` của loại duyệt ở máy chủ. Màu theo phân hệ, hình theo loại. */
const HINH_LOAI: Record<string, { hinh: IconName; sac: string }> = {
  bao_gia: { hinh: "fileText", sac: "cam" },
  don_mua_hang: { hinh: "bag", sac: "tim" },
  phieu_giao_hang: { hinh: "clipboardCheck", sac: "cyan" },
  nghi_phep: { hinh: "calendarX", sac: "cham" },
  huy_nghi_phep: { hinh: "rotateCcw", sac: "cham" },
  tang_ca: { hinh: "clockPlus", sac: "cham" },
  huy_tang_ca: { hinh: "ban", sac: "cham" },
  di_muon: { hinh: "clock", sac: "cham" },
  chinh_cong: { hinh: "mapPinCheck", sac: "cham" },
  may_cham_cong: { hinh: "phone", sac: "cham" },
  cap_nhat_ho_so: { hinh: "idCard", sac: "cham" },
  tam_ung: { hinh: "coins", sac: "cham" },
};

export function IconLoai({ type }: { type: string }) {
  const { hinh, sac } = HINH_LOAI[type] ?? { hinh: "workflow" as IconName, sac: "slate" };
  return (
    <span className={`qtd__o-icon qtd__chip--${sac}`} aria-hidden="true" data-loai={type}>
      <Icon name={hinh} size={14} />
    </span>
  );
}
