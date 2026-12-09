import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import type { AttendanceLog } from "../../../../api/client";
import { MyHistoryModal } from "./MyHistoryModal";

const luot = (id: number, them: Partial<AttendanceLog> = {}): AttendanceLog => ({
  id,
  employee_id: 7,
  check_type: "in",
  checked_at: "2026-12-08T00:58:00",
  within_range: true,
  location_name: "Xưởng",
  ...them,
});

describe("lịch sử chấm công của tôi", () => {
  it("lượt đã thu hồi ghi Đã thu hồi kèm lý do, lượt thường thì không", () => {
    render(
      <MyHistoryModal
        logs={[luot(1, { bo_luc: "2026-12-08T02:00:00", bo_ly_do: "Người khác chấm hộ" }), luot(2)]}
        onClose={() => undefined}
      />,
    );
    expect(screen.getAllByText("Đã thu hồi")).toHaveLength(1);
    expect(screen.getByText("Người khác chấm hộ")).toBeInTheDocument();
  });
});
