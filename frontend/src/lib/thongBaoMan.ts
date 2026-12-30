/** Chấm đỏ thanh bên = "có bản ghi mới kể từ lần mở màn trước" (chủ chốt 29/09/2026).
 *  Kênh = khoá module của màn ở máy chủ (`services/thong_bao_man.py`); tổ SX là `to_sx_<id>`. */

const KENH_NAV: Record<string, string> = {
  phan_viec: "cong-viec",
  thu_mua: "mua-hang",
  ke_toan: "ke-toan-don-mua-hang",
  luong: "luong",
  nghi_phep: "nghi-phep",
  tang_ca: "tang-ca",
  cham_cong: "cham-cong",
  bao_gia: "bao-gia",
  don_hang_ban: "don-hang-ban",
  san_xuat: "ke-hoach-sx",
  xep_lich: "xep-lich",
  kho: "kho-main",
  phieu_chi: "ke-toan-phieu-chi",
  phieu_thu: "ke-toan-phieu-thu",
  hoa_don_ban: "ke-toan-hoa-don-ban",
  hoa_don_mua: "ke-toan-hoa-don-mua",
  ky_thuat_may: "sua-chua-may",
  phieu_bao_tri: "phieu-bao-tri",
  khach_hang: "khach-hang",
  thue_gia_cong: "thue-gia-cong",
  giao_hang: "giao-hang",
  phieu_giao_hang: "phieu-giao-hang",
};
const NAV_KENH: Record<string, string> = Object.fromEntries(
  Object.entries(KENH_NAV).map(([k, n]) => [n, k]),
);
const TIEN_TO_TO = "to_sx_";
const NAV_TO = "thuc-hien-sx:";
// Mục "Kế hoạch" của từng bộ phận (08/11/2026): kênh `ke_hoach_bp_<id>` ↔ mục `ke-hoach-bo-phan:<id>`.
const TIEN_TO_KH = "ke_hoach_bp_";
const NAV_KH = "ke-hoach-bo-phan:";

export function navCuaKenh(kenh: string, params?: Record<string, unknown>): string | null {
  // Tin "chưa có người duyệt" nằm ở kênh duyệt nhưng đích là trang luồng của loại chứng từ đó.
  if (params?.quyTrinhLoai) return "quy-trinh-duyet";
  if (kenh.startsWith(TIEN_TO_TO)) return NAV_TO + kenh.slice(TIEN_TO_TO.length);
  if (kenh.startsWith(TIEN_TO_KH)) return NAV_KH + kenh.slice(TIEN_TO_KH.length);
  return KENH_NAV[kenh] ?? null;
}

/** Mở màn thì dời mốc "đã xem" của những kênh nào. Phiếu chi và Công nợ gánh luôn kênh `ke_toan` của màn
 *  "Đơn mua hàng" đã gỡ: tin cũ còn trong máy chủ không còn màn nào khác đọc hộ. */
export function kenhDocKhiMo(navId: string): string[] {
  const kenh = kenhCuaNav(navId);
  const kem = navId === "ke-toan-phieu-chi" || navId === "ke-toan-cong-no" ? ["ke_toan"] : [];
  return kenh ? [kenh, ...kem] : kem;
}

export function kenhCuaNav(navId: string): string | null {
  if (navId.startsWith(NAV_TO)) return TIEN_TO_TO + navId.slice(NAV_TO.length);
  if (navId.startsWith(NAV_KH)) return TIEN_TO_KH + navId.slice(NAV_KH.length);
  return NAV_KENH[navId.split(":")[0]] ?? null;
}

/** Toast khi có bản ghi mới. null = loại đã có toast riêng từ sự kiện của chính nó (quyết định,
 *  bàn giao, bảo trì…) — nhắc thêm là hai toast cho một việc. */
const LOI_NHAC: Record<string, (ma: string | null) => string> = {
  tam_ung_moi: () => "🔔 Có đề nghị tạm ứng mới chờ duyệt",
  nghi_phep_moi: () => "🔔 Có đơn nghỉ phép mới chờ duyệt",
  nghi_phep_xin_huy: () => "🔔 Có yêu cầu hủy đơn nghỉ chờ duyệt",
  tang_ca_moi: () => "🔔 Có phiếu tăng ca mới chờ duyệt",
  tang_ca_xin_huy: () => "🔔 Có yêu cầu hủy phiếu tăng ca chờ duyệt",
  di_muon_moi: () => "🔔 Có phiếu đi muộn / về sớm mới chờ duyệt",
  doi_ca: () => "🔔 Ca làm việc của bạn vừa được thay đổi",
  bao_gia_cho_duyet: (ma) => `🔔 Báo giá${ma ? " " + ma : ""} chờ bạn duyệt`,
  don_cho_coc: (ma) => `🔔 Đơn hàng${ma ? " " + ma : ""} chờ ghi cọc`,
  lenh_cho_xep: (ma) => `🔔 Lệnh${ma ? " " + ma : ""} vừa vào hàng chờ xếp lịch`,
  tu_day_ket: (ma) => `🔔 Lệnh${ma ? " " + ma : ""} tới giờ hẹn mà chưa đẩy được, xem tab Kẹt`,
  viec_moi: () => "🔔 Tổ có việc mới",
  lenh_moi: () => "🔔 Bộ phận có việc mới chờ giao",
  kho_yeu_cau_moi: (ma) => `🔔 Có yêu cầu kho mới${ma ? " " + ma : ""} chờ lập phiếu`,
  // Phát hành lệnh tự lập yêu cầu xuất: `ma` = "LSX…: N yêu cầu xuất mới" (máy chủ ghép sẵn).
  kho_yeu_cau_phat_hanh: (ma) => `🔔 ${ma ?? "Có yêu cầu xuất mới"} chờ lập phiếu`,
  hoa_don_cho_thu: (ma) => `🔔 Hóa đơn${ma ? " " + ma : ""} chờ thu tiền`,
  coc_cho_thu: (ma) => `🔔 Đơn${ma ? " " + ma : ""} đã chốt, chờ thu cọc`,
  tra_lai_khach: (ma) => `🔔 Đơn${ma ? " " + ma : ""} có tiền chờ trả lại khách`,
  ck_ke_cho_chi: (ma) => `🔔 Hóa đơn${ma ? " " + ma : ""} đã thu đủ, chờ chi chiết khấu/kê`,
};

export function loiNhacCua(loai: string, ma: string | null): string | null {
  // "#cham": dòng chỉ để bật chấm đỏ, sự việc đã có tin của quy trình duyệt nhắc rồi.
  const f = ma?.endsWith("#cham") ? undefined : LOI_NHAC[loai];
  return f ? f(ma) : null;
}
