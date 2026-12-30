// Liên kết cũ tới màn "Đơn mua hàng" của Kế toán (đã gỡ 25/12/2026) phải dẫn tới chỗ còn dùng được.
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LienKetDonMuaCu } from "./XemDonMuaTheoMa";

const getTheoMa = vi.fn();
vi.mock("../../../api/client", () => ({
  ApiError: class extends Error {},
  api: { purchaseRequests: { getTheoMa: (...a: unknown[]) => getTheoMa(...a) } },
}));
vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../../auth/permissions", () => ({ useCan: () => () => false }));
vi.mock("../../tenDonVi", () => ({ useNapTenDonVi: () => {} }));
vi.mock("../mua-cho/OMuaCho", () => ({ useMoLenh: () => undefined }));
vi.mock("./NganDonMua", () => ({ NganDonMua: () => null }));

const navigate = vi.fn();
const ve = (code: string | null, ...o: string[]) =>
  render(<LienKetDonMuaCu code={code} coQuyen={new Set(o)} navigate={navigate} />);

beforeEach(() => {
  vi.clearAllMocks();
  getTheoMa.mockReturnValue(new Promise(() => {}));
});

describe("LienKetDonMuaCu", () => {
  it("có quyền Mua hàng và có mã đơn thì sang Mua hàng đúng đơn đó", () => {
    ve("DMH-1", "thu_mua", "phieu_chi");
    expect(navigate).toHaveBeenCalledWith("mua-hang", { focusRequestCode: "DMH-1" });
  });

  it.each([
    [["thu_mua"], "mua-hang"],
    [["phieu_chi", "cong_no_phai_tra"], "ke-toan-phieu-chi"],
    [["cong_no_phai_tra"], "ke-toan-cong-no"],
    [[], "cong-viec"],
  ])("không có mã đơn, quyền %j thì về %s", (o, man) => {
    ve(null, ...o);
    expect(navigate).toHaveBeenCalledWith(man, undefined);
  });

  it("kế toán không có quyền Mua hàng thì mở ngăn đơn theo mã", () => {
    ve("DMH-2", "phieu_chi");
    expect(navigate).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog", { name: "DMH-2" })).toBeInTheDocument();
    expect(getTheoMa).toHaveBeenCalledWith("t", "DMH-2");
  });
});
