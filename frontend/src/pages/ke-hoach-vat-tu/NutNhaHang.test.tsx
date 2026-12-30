import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { NhomDong } from "./LuoiVatTu";

afterEach(cleanup);

function ve(lenh: Record<string, unknown>) {
  const onNha = vi.fn();
  const rong = vi.fn();
  render(
    <table><tbody>
      <NhomDong
        n={{ lenh: { chu: "lsx:7", lsx_id: 7, bai_ghep_id: null, ma: "LSX26-0007", lich_su: [], ...lenh }, hang: null, dong: [] } as never}
        xem="lenh" mo={false} onDoi={rong} chon={new Map()} onChon={rong} canMua coGiu ban={null}
        onGiu={rong} onNha={onNha} moPhieu={rong} onMoLenh={rong} onMoHang={rong} />
    </tbody></table>,
  );
  return onNha;
}

describe("Nút Nhả hàng ở dòng lệnh", () => {
  it("lệnh còn cờ giữ thì có nút, kể cả khi đang giữ 0", () => {
    const onNha = ve({ bat: true });
    fireEvent.click(screen.getByRole("button", { name: "Nhả hàng" }));
    expect(onNha).toHaveBeenCalled();
  });

  it("lệnh chưa bật giữ và không còn hàng giữ thì chỉ có nút Giữ hàng", () => {
    ve({ bat: false });
    expect(screen.queryByRole("button", { name: "Nhả hàng" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Giữ hàng" })).toBeInTheDocument();
  });
});
