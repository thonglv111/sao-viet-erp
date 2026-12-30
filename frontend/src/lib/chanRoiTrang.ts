// Chặn rời trang khi đang sửa chưa lưu. App không có router: mọi lối đổi màn (thanh bên, quả chuông, thanh
// tab điện thoại) đi qua `navigate` của AppShell, nút đăng xuất ở Topbar; hai chỗ đó hỏi `chanRoiTrang`
// trước khi đi. Nút lùi của trình duyệt được giữ lại bằng một mục lịch sử tạm; tải lại hay đóng tab thì
// trình duyệt tự hỏi (`beforeunload`).
import { useCallback, useEffect, useRef, useState } from "react";

let chan: ((tiep: () => void) => void) | null = null;

/** `true` = màn đang mở giữ lại để hỏi; nó sẽ tự gọi `tiep` nếu người dùng chọn bỏ thay đổi. */
export function chanRoiTrang(tiep: () => void): boolean {
  if (!chan) return false;
  chan(tiep);
  return true;
}

const coMucTam = () => Boolean((window.history.state as { chanRoi?: boolean } | null)?.chanRoi);
const themMucTam = () => window.history.pushState({ ...(window.history.state as object | null), chanRoi: true }, "");

/**
 * `khiLui`: nút lùi của trình duyệt có nghĩa gì ở màn này. `boSua`: bỏ phần đang sửa.
 * Trả về trạng thái cho hộp hỏi: `dangHoi`, `roi` (bỏ thay đổi rồi đi), `oLai`.
 */
export function useChanRoiTrang(dangSua: boolean, khiLui: () => void, boSua: () => void) {
  const [cho, setCho] = useState<(() => void) | null>(null);
  const lui = useRef(khiLui);
  lui.current = khiLui;
  const dangRoi = useRef(false);

  useEffect(() => {
    if (!dangSua) return;
    dangRoi.current = false;
    chan = (tiep) => setCho(() => tiep);
    if (!coMucTam()) themMucTam();
    const truocKhiDong = (e: BeforeUnloadEvent) => e.preventDefault();
    const nutLui = () => {
      if (dangRoi.current) return;
      themMucTam();
      setCho(() => () => lui.current());
    };
    window.addEventListener("beforeunload", truocKhiDong);
    window.addEventListener("popstate", nutLui);
    return () => {
      chan = null;
      window.removeEventListener("beforeunload", truocKhiDong);
      window.removeEventListener("popstate", nutLui);
      setCho(null);
      if (coMucTam() && !dangRoi.current) window.history.back();
    };
  }, [dangSua]);

  const roi = useCallback(() => {
    if (!cho) return;
    dangRoi.current = true;
    const di = () => { boSua(); cho(); };
    setCho(null);
    // Gỡ mục tạm xong mới đi, kẻo màn mới ghi địa chỉ đè lên mục tạm rồi bị lùi mất.
    if (coMucTam()) {
      window.addEventListener("popstate", di, { once: true });
      window.history.back();
    } else di();
  }, [cho, boSua]);
  const oLai = useCallback(() => setCho(null), []);

  return { dangHoi: cho !== null, roi, oLai };
}
