// Câu trạng thái dòng "Máy chấm công" ở tab Chấm công của tôi (spec 2026-12-04-may-cham-cong-design.md, Đợt 2).
// Tách thuần để test: chọn câu + nút theo `trang_thai_may_nay`, không đụng React.
import type { MayChamStatus, TrangThaiMayCham } from "../../../../api/client";

export type HanhDongMay = "huy";

export interface DongMay {
  /** Một câu trạng thái. */
  cau: string;
  /** Tối đa một nút phụ; `null` = không nút. */
  nut: { nhan: string; hanhDong: HanhDongMay } | null;
  /** `true` = chỉ là dòng chữ mờ (máy đang dùng, không cần làm gì). */
  mo: boolean;
}

/** "08:12" theo giờ Việt Nam; chuỗi thiếu múi giờ coi là UTC như `fmtDateTime`. */
export function gioPhut(iso: string | null | undefined): string {
  if (!iso) return "";
  const coMui = /[zZ]|[+-]\d{2}:?\d{2}$/.test(iso);
  const d = new Date(coMui ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hour12: false });
}

/** Bỏ dấu chấm cuối lý do để câu không dính ".." khi nối thêm dấu chấm kết câu. */
function boChamCuoi(s: string): string {
  return s.trim().replace(/[.\s]+$/u, "");
}

/** Máy này chưa cho chấm: chỉ khi đang chờ duyệt hoặc là máy của người khác (máy chủ khoá nút bằng `can_check`).
 *  `chua_co_may` / `can_duyet` thì nút chấm vẫn bấm được (bấm sẽ tự nhận máy / gửi yêu cầu đổi máy). */
export function chanVayMay(m: MayChamStatus): boolean {
  return m.trang_thai_may_nay === "cho_duyet" || m.trang_thai_may_nay === "cua_nguoi_khac";
}

export function dongMayCham(m: MayChamStatus): DongMay {
  switch (m.trang_thai_may_nay) {
    case "dang_dung":
      return {
        cau: `Máy chấm công: ${m.may_nay?.ten_may ?? m.may_dang_dung?.ten_may ?? "máy này"}`,
        nut: null,
        mo: true,
      };
    case "chua_co_may":
      // Chưa từng có máy, hoặc máy cũ đã bị thu hồi: lần chấm tới tự nhận máy này, không chờ duyệt.
      return { cau: "Lần chấm tới sẽ lấy máy này làm máy chấm công của bạn.", nut: null, mo: false };
    case "can_duyet": {
      // Máy này từng bị từ chối thì nói lý do trước, rồi mới tới việc chấm ở đây sẽ làm gì.
      const tuChoi = m.may_nay?.trang_thai === "tu_choi";
      const lyDo = boChamCuoi(m.may_nay?.decision_note ?? "");
      const dau = tuChoi ? (lyDo ? `Máy này từng bị từ chối: ${lyDo}. ` : "Máy này từng bị từ chối. ") : "";
      // `can_duyet` chỉ còn khi người này đang có máy dùng ở chỗ khác; thu hồi rồi thì là `chua_co_may`.
      const sau = `Máy chấm công của bạn là ${m.may_dang_dung?.ten_may ?? "máy khác"}. Chấm ở đây sẽ gửi yêu cầu đổi sang máy này.`;
      return { cau: dau + sau, nut: null, mo: false };
    }
    case "cho_duyet": {
      const gio = gioPhut(m.may_nay?.requested_at);
      return {
        cau: gio ? `Đang chờ duyệt máy này (gửi ${gio}).` : "Đang chờ duyệt máy này.",
        nut: { nhan: "Huỷ yêu cầu", hanhDong: "huy" },
        mo: false,
      };
    }
    case "cua_nguoi_khac":
      return { cau: "Máy này đang là máy chấm công của người khác.", nut: null, mo: false };
  }
}

/** Nhãn + lớp chip của một máy ở bảng người duyệt. Màu theo bộ `--tt-*`: chờ duyệt vàng, đang dùng lá,
 *  từ chối đỏ, thu hồi cam, đã huỷ xám. */
export const NHAN_MAY: Record<TrangThaiMayCham, [string, string]> = {
  cho_duyet: ["cc-badge-status--pending", "Chờ duyệt"],
  dang_dung: ["cc-badge-status--approved", "Đang dùng"],
  tu_choi: ["cc-badge-status--rejected", "Từ chối"],
  thu_hoi: ["cc-badge-status--thuhoi", "Thu hồi"],
  huy: ["cc-badge-status--cancelled", "Đã huỷ"],
};

// Lời máy chủ khi chặn theo luật M (app quá cũ), nhận ra bằng tiền tố để kèm link "Tải app".
// Luật K không cần nhận lời: máy chủ trả trạng thái `cua_nguoi_khac` kèm `trung_may_app`.
// Đổi lời ở backend (may_cham_cong.py) thì đổi ở đây.
const TIEN_TO_CAN_TAI_APP = ["Bản app đã cũ."];

/** Lời báo này kèm link "Tải app" (mở trang #tai-app). */
export function loiCanTaiApp(msg: string | null | undefined): boolean {
  return !!msg && TIEN_TO_CAN_TAI_APP.some((t) => msg.startsWith(t));
}
