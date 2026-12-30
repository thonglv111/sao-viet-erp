/** Ngăn chỉ xem không được bọc `.rdx-quote`: kiểu bảng của màn Báo giá (đầu bảng chữ hoa, đệm ô rộng)
 *  tràn vào ngăn, cột "#" của phiếu giao bị cắt. */
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test", user: { id: 2 } }) }));
vi.mock("../../api/client", async (goc) => {
  const that = await goc<typeof import("../../api/client")>();
  return {
    ...that,
    api: { purchaseRequests: { get: async () => ({ id: 7 }), supplierCredit: async () => null } },
  };
});
vi.mock("../giao-hang/phieu-giao-hang/NganPhieu", () => ({ NganPhieu: () => <div>ngăn phiếu giao</div> }));
vi.mock("../mua-hang/don-mua-chung/NganDonMua", () => ({ NganDonMua: () => <div>ngăn đơn mua</div> }));

import { XemMotDonMua, XemMotPhieuGiao } from "./XemMotChungTu";

describe("Ngăn chỉ xem", () => {
  it("phiếu giao không nằm trong vỏ màn Báo giá", () => {
    const { container } = render(<XemMotPhieuGiao id={1} navigate={() => {}} />);
    expect(screen.getByText("ngăn phiếu giao")).toBeTruthy();
    expect(container.querySelector(".rdx-quote")).toBeNull();
  });

  it("đơn mua không nằm trong vỏ màn Báo giá", async () => {
    const { container } = render(<XemMotDonMua id={7} navigate={() => {}} />);
    expect(await screen.findByText("ngăn đơn mua")).toBeTruthy();
    expect(container.querySelector(".rdx-quote")).toBeNull();
  });
});
