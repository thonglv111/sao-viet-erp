import { describe, expect, it } from "vitest";
import type { TruongLoai } from "../../../api/duyet";
import { giaiThichCachDuyet, sacTrangThai, taoMoTa } from "./chu";

describe("giaiThichCachDuyet", () => {
  it("nói đúng luật kết thúc của từng cách duyệt", () => {
    expect(giaiThichCachDuyet("one")).toBe("Ai quyết trước thì theo người đó");
    expect(giaiThichCachDuyet("all")).toBe("Một người từ chối là đơn dừng");
    expect(giaiThichCachDuyet("sequential")).toBe("Một người từ chối là đơn dừng");
    expect(giaiThichCachDuyet("quorum", 3)).toBe("Cần 3 người đồng ý. Không còn đủ 3 người để đồng ý thì đơn dừng");
    expect(giaiThichCachDuyet("quorum")).toBe("Nhập số người cần đồng ý");
  });
});

describe("Tên khối rẽ nhánh theo mốc", () => {
  const xet = (title: string) => {
    const truong = [{ name: "f", title, kind: "tien" }] as unknown as TruongLoai[];
    const node = { id: "c", kind: "condition", join: "j", rule: { kind: "ranges", field: "f", bounds: [1], empty: "a" }, branches: [] };
    return taoMoTa({ schema: 2, nodes: [] }, truong, {} as never, {} as never).re(node as never).title;
  };

  it("chỉ hạ chữ cái đầu, chữ viết tắt trong tên giữ nguyên", () => {
    expect(xet("Giá trị trước VAT")).toBe("Xét giá trị trước VAT");
    expect(xet("Số tiền")).toBe("Xét số tiền");
  });

  it("từ đầu là chữ viết tắt thì không hạ", () => {
    expect(xet("VAT của đơn")).toBe("Xét VAT của đơn");
  });
});

describe("màu trạng thái chứng từ", () => {
  it("đổi tên tông của máy chủ sang màu chip của màn", () => {
    expect(["neutral", "warning", "success", "danger", "la-hoac"].map(sacTrangThai)).toEqual(["xam", "vang", "la", "do", "xam"]);
  });
});
