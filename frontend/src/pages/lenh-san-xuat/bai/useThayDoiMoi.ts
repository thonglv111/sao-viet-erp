import { useCallback, useEffect, useRef } from "react";
import { tickConLaCuaNguoiKhac } from "../../lsxBuoc";

/** Báo có người khác vừa sửa, cùng luật với trang lệnh. `danhDauXem` gọi TRƯỚC khi đặt dữ liệu mới,
 *  gọi sau thì lần vẽ đó vẫn còn báo. */
export function useThayDoiMoi(eventTick: number) {
  const tick = useRef(eventTick);
  tick.current = eventTick;
  const daXem = useRef(eventTick);
  const tuLamLuc = useRef(0);
  const coMoi = tickConLaCuaNguoiKhac(eventTick, daXem.current, tuLamLuc.current, Date.now());
  useEffect(() => {
    if (!tickConLaCuaNguoiKhac(eventTick, daXem.current, tuLamLuc.current, Date.now())) {
      daXem.current = Math.max(daXem.current, eventTick);
    }
  }, [eventTick]);
  const danhDauXem = useCallback(() => { daXem.current = tick.current; }, []);
  const tuLam = useCallback(() => { tuLamLuc.current = Date.now(); }, []);
  return { coMoi, danhDauXem, tuLam };
}
