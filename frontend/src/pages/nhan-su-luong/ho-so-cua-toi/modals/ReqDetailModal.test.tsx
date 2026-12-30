import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EmployeeDetail, UpdateRequest } from "../../../../api/client";
import { fmtDate } from "../shared/helpers";
import { ReqDetailModal } from "./ReqDetailModal";

vi.mock("../../../../components/duyet/TabQuyTrinh", () => ({
  TabQuyTrinh: () => null,
  useDuongChungTu: () => ({ duong: null, dangTai: false, loi: null, taiLai: () => {} }),
}));

afterEach(cleanup);

describe("hộp xem đề nghị cập nhật hồ sơ", () => {
  it("giờ gửi theo giờ VN, người từ chối ghi đúng tên", () => {
    const req = {
      id: 1, status: "rejected", changes: { full_name: "A" }, reason: null, created_at: "2026-12-24T02:32:00",
      decided_by_name: "Lê Thị Hạnh", decision_note: "Sai giấy tờ",
    } as unknown as UpdateRequest;
    render(<ReqDetailModal token="t" req={req} emp={{} as EmployeeDetail} onClose={() => {}} onHuy={() => {}} />);
    expect(document.body.textContent).toContain("gửi lúc 09:32 24/12/2026");
    expect(document.body.textContent).toContain("Lê Thị Hạnh từ chối: Sai giấy tờ");
    expect(screen.queryByText(/HCNS/)).toBeNull();
  });

  it("gửi lúc rạng sáng không lùi một ngày; ngày thuần giữ nguyên", () => {
    expect(fmtDate("2026-12-23T23:30:00")).toBe("24/12/2026");
    expect(fmtDate("1991-06-02")).toBe("02/06/1991");
  });
});
