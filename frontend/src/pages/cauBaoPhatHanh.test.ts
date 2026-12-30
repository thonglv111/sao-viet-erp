import { describe, expect, it } from "vitest";

import { cauBaoPhatHanh, gopLyDo } from "./cauBaoPhatHanh";

describe("cauBaoPhatHanh", () => {
  it("nói số yêu cầu xuất đã gửi kho", () => {
    expect(cauBaoPhatHanh(1, { so_yeu_cau: 3, bo_qua: [] })).toEqual({
      chu: "Đã đẩy lệnh xuống xưởng. Đã gửi kho 3 yêu cầu xuất.",
    });
  });

  it("không có yêu cầu nào thì chỉ nói đã đẩy", () => {
    expect(cauBaoPhatHanh(2, { so_yeu_cau: 0, bo_qua: [] }).chu).toBe("Đã đẩy 2 lệnh xuống xưởng.");
  });

  it("món chưa tự lập được: câu nói số món, rê chuột thấy món nào và vì sao", () => {
    const r = cauBaoPhatHanh(1, {
      so_yeu_cau: 1,
      bo_qua: [{ cong_viec_id: 9, ten_cong_doan: "In", ten_hang: "Keo dán", ly_do: "chưa có đơn vị tính" }],
    });
    expect(r.chu).toBe("Đã đẩy lệnh xuống xưởng. Đã gửi kho 1 yêu cầu xuất. 1 món chưa tự lập được, tổ xin tay.");
    expect(r.giai).toBe("In: Keo dán — chưa có đơn vị tính");
  });
});

describe("gopLyDo", () => {
  const cum = "Chưa đẩy được cụm Tem: LSX-2 chưa giữ chỗ vật tư.";
  it("các lệnh cùng lý do gộp một dòng, lý do khác đứng riêng", () => {
    expect(gopLyDo([{ ma: "LSX-1", ly_do: cum }, { ma: "LSX-2", ly_do: cum }, { ma: "LSX-9", ly_do: "còn thiếu Keo 3 kg" }]))
      .toEqual([`LSX-1 và LSX-2: ${cum}`, "LSX-9: còn thiếu Keo 3 kg"]);
  });

  it("lý do đã nhắc đủ mã thì không ghi mã lần nữa", () => {
    expect(gopLyDo([{ ma: "LSX-2", ly_do: cum }])).toEqual([cum]);
  });

  it("ba lệnh trở lên liệt kê đủ mã", () => {
    expect(gopLyDo(["A", "B", "C"].map((ma) => ({ ma, ly_do: "x" })))).toEqual(["A, B và C: x"]);
  });
});
