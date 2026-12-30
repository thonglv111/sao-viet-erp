// Bấm số đơn trên phiếu: đơn sản xuất và đơn thương mại là hai màn, mỗi màn một ô quyền.
import { useCan } from "../../../auth/permissions";
import type { NavigateFn } from "../../../components/AppShell";
import type { MoDon } from "./BangPhieu";

export function useMoDon(navigate?: NavigateFn): MoDon {
  const can = useCan();
  return {
    duoc: (o) => !!navigate && can(o.thuong_mai ? "don_ban_thuong_mai" : "don_hang_ban", "read"),
    mo: (o) => navigate?.(o.thuong_mai ? "don-hang-thuong-mai" : "don-hang-ban", { openOrderId: o.id }),
  };
}
