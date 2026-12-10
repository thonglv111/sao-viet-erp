import { describe, expect, it } from "vitest";
import type { AttendanceLog } from "../../../../api/client";
import { cacNhan } from "./nhanMat";

const luot = (them: Partial<AttendanceLog>) =>
  ({ id: 1, employee_id: 1, check_type: "in", checked_at: "2026-12-09T00:58:00Z", within_range: true, ...them }) as AttendanceLog;

describe("cacNhan", () => {
  it("nghi mặt giả ra nhãn đỏ", () => {
    expect(cacNhan(luot({ mat_ket_qua: "nghi_gia" }))).toEqual([{ chu: "Nghi mặt giả", sac: "do" }]);
  });

  it("nghi mặt giả mà mặt cũng không khớp thì báo thêm", () => {
    expect(cacNhan(luot({ mat_ket_qua: "nghi_gia", mat_khong_giong: true }))).toEqual([
      { chu: "Nghi mặt giả", sac: "do" },
      { chu: "Không giống ảnh đăng ký", sac: "cam" },
    ]);
  });

  it("nghi mặt giả mà giống người khác thì nêu tên", () => {
    expect(
      cacNhan(luot({ mat_ket_qua: "nghi_gia", mat_khong_giong: true, mat_giong_ten: "Bình" })).map((n) => n.chu),
    ).toEqual(["Nghi mặt giả", "Không đúng mặt, giống Bình"]);
  });

  it("đúng mặt thì im", () => {
    expect(cacNhan(luot({ mat_ket_qua: "dung" }))).toEqual([]);
  });

  it("nghi mặt giả rồi bị thu hồi thì có cả hai nhãn", () => {
    expect(cacNhan(luot({ mat_ket_qua: "nghi_gia", bo_luc: "2026-12-09T03:00:00Z" })).map((n) => n.chu)).toEqual([
      "Nghi mặt giả",
      "Đã thu hồi",
    ]);
  });
});
