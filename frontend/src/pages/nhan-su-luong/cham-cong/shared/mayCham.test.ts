import { describe, expect, it } from "vitest";
import type { DeviceOut, MayChamStatus } from "../../../../api/client";
import { chanVayMay, dongMayCham, gioPhut } from "./mayCham";

const may = (p: Partial<DeviceOut> = {}): DeviceOut => ({
  id: 1,
  ten_may: "Chrome trên Android",
  trang_thai: "dang_dung",
  requested_at: "2026-12-04T01:12:00Z",
  tu_nhan: false,
  trung_voi: null,
  ...p,
});
const st = (p: Partial<MayChamStatus>): MayChamStatus => ({
  trang_thai_may_nay: "chua_co_may",
  may_nay: null,
  may_dang_dung: null,
  ...p,
});

describe("dongMayCham", () => {
  it("đang dùng: chỉ chữ mờ, không nút", () => {
    const d = dongMayCham(st({ trang_thai_may_nay: "dang_dung", may_nay: may(), may_dang_dung: may() }));
    expect(d).toEqual({ cau: "Máy chấm công: Chrome trên Android", nut: null, mo: true });
  });
  it("chưa có máy: lần chấm đầu tự nhận, không nút", () => {
    const d = dongMayCham(st({}));
    expect(d.cau).toBe("Lần chấm đầu tiên sẽ lấy máy này làm máy chấm công của bạn.");
    expect(d.nut).toBeNull();
  });
  it("can_duyet, có máy đang dùng: chấm sẽ xin đổi máy", () => {
    const d = dongMayCham(st({ trang_thai_may_nay: "can_duyet", may_dang_dung: may({ ten_may: "Safari trên iPhone" }) }));
    expect(d.cau).toBe("Máy chấm công của bạn là Safari trên iPhone. Chấm ở đây sẽ gửi yêu cầu đổi sang máy này.");
    expect(d.nut).toBeNull();
  });
  it("can_duyet, máy cũ đã thu hồi", () => {
    const d = dongMayCham(st({ trang_thai_may_nay: "can_duyet" }));
    expect(d.cau).toBe("Máy chấm công cũ của bạn đã bị thu hồi. Chấm ở đây sẽ gửi yêu cầu dùng máy này.");
    expect(d.nut).toBeNull();
  });
  it("can_duyet, máy này từng bị từ chối: thêm lý do phía trước, không dính hai dấu chấm", () => {
    const d = dongMayCham(
      st({
        trang_thai_may_nay: "can_duyet",
        may_nay: may({ trang_thai: "tu_choi", decision_note: "Chưa rõ máy của ai." }),
        may_dang_dung: may({ ten_may: "Safari trên iPhone" }),
      }),
    );
    expect(d.cau).toBe(
      "Máy này từng bị từ chối: Chưa rõ máy của ai. Máy chấm công của bạn là Safari trên iPhone. Chấm ở đây sẽ gửi yêu cầu đổi sang máy này.",
    );
  });
  it("từ chối không lý do", () => {
    const d = dongMayCham(st({ trang_thai_may_nay: "can_duyet", may_nay: may({ trang_thai: "tu_choi" }) }));
    expect(d.cau.startsWith("Máy này từng bị từ chối. Máy chấm công cũ")).toBe(true);
  });
  it("chờ duyệt: giờ gửi theo giờ Việt Nam + nút huỷ", () => {
    const d = dongMayCham(st({ trang_thai_may_nay: "cho_duyet", may_nay: may({ trang_thai: "cho_duyet" }) }));
    expect(d.cau).toBe("Đang chờ duyệt máy này (gửi 08:12).");
    expect(d.nut).toEqual({ nhan: "Huỷ yêu cầu", hanhDong: "huy" });
  });
  it("máy của người khác: không nút", () => {
    const d = dongMayCham(st({ trang_thai_may_nay: "cua_nguoi_khac" }));
    expect(d.cau).toBe("Máy này đang là máy chấm công của người khác.");
    expect(d.nut).toBeNull();
  });
});

describe("chanVayMay", () => {
  it("chỉ chờ duyệt và máy người khác mới chặn; chưa có máy / cần duyệt vẫn bấm chấm được", () => {
    expect(chanVayMay(st({ trang_thai_may_nay: "cho_duyet" }))).toBe(true);
    expect(chanVayMay(st({ trang_thai_may_nay: "cua_nguoi_khac" }))).toBe(true);
    expect(chanVayMay(st({ trang_thai_may_nay: "chua_co_may" }))).toBe(false);
    expect(chanVayMay(st({ trang_thai_may_nay: "can_duyet" }))).toBe(false);
    expect(chanVayMay(st({ trang_thai_may_nay: "dang_dung" }))).toBe(false);
  });
});

describe("gioPhut", () => {
  it("chuỗi không múi giờ coi là UTC", () => {
    expect(gioPhut("2026-12-04T01:12:00")).toBe("08:12");
  });
  it("rỗng thì rỗng", () => {
    expect(gioPhut(null)).toBe("");
  });
});
