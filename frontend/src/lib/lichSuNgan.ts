// App không có router, nên nút lùi của trình duyệt không tự biết có ngăn đang mở. Ngăn mở thì thêm một
// mục lịch sử tạm: bấm lùi là đóng ngăn, không rời màn.
import { useEffect, useRef } from "react";

const laMucNgan = () => Boolean((window.history.state as { ngan?: boolean } | null)?.ngan);
const manDangGhi = () => new URLSearchParams(window.location.search).get("man");
// Gỡ mục tạm chậm một nhịp: ngăn dựng lại ngay (StrictMode, đổi bản ghi) thì dùng tiếp mục cũ.
let henLui: ReturnType<typeof setTimeout> | undefined;

export function useBackDong(dangMo: boolean, dong: () => void): void {
  const dongRef = useRef(dong);
  dongRef.current = dong;
  useEffect(() => {
    if (!dangMo) return;
    clearTimeout(henLui);
    if (!laMucNgan()) window.history.pushState({ ...(window.history.state as object | null), ngan: true }, "");
    const lui = () => {
      if (!laMucNgan()) dongRef.current();
    };
    window.addEventListener("popstate", lui);
    const manLucMo = manDangGhi();
    return () => {
      window.removeEventListener("popstate", lui);
      henLui = setTimeout(() => {
        if (!laMucNgan()) return;
        // Rời màn từ trong ngăn (nút làm, mở chứng từ): lùi sẽ kéo địa chỉ về màn cũ, tải lại trang là lạc.
        if (manDangGhi() === manLucMo) {
          // Mục gốc còn giữ địa chỉ lúc ngăn mở (vd `workItem=N`): lùi về rồi ghi lại địa chỉ đang đúng,
          // không thì tải lại trang là ngăn tự mở.
          const dung = window.location.href;
          window.addEventListener("popstate", () => window.history.replaceState(window.history.state, "", dung),
            { once: true });
          window.history.back();
        }
        else window.history.replaceState({ ...(window.history.state as object), ngan: false }, "");
      }, 0);
    };
  }, [dangMo]);
}
