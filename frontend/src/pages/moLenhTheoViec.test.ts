import { describe, expect, it } from "vitest";

import { moLenhTheoViec } from "./moLenhTheoViec";

const lenh = (id: number, trang_thai: string) => ({ id, trang_thai });

describe("moLenhTheoViec", () => {
  it("đơn còn đúng một lệnh chưa phát thì mở thẳng lệnh đó", () => {
    expect(moLenhTheoViec([lenh(1, "da_phat_hanh"), lenh(2, "nhap")])).toEqual({ kieu: "lenh", id: 2 });
  });

  it("nhiều lệnh chưa phát thì lọc danh sách theo đơn", () => {
    expect(moLenhTheoViec([lenh(1, "nhap"), lenh(2, "cho_bo_sung")])).toEqual({ kieu: "danh-sach" });
  });

  it("lệnh đã Sẵn sàng là phần người lập lệnh đã xong", () => {
    expect(moLenhTheoViec([lenh(1, "san_sang"), lenh(2, "cho_bo_sung"), lenh(3, "da_lap_ke_hoach")]))
      .toEqual({ kieu: "lenh", id: 2 });
  });

  it("không còn lệnh nào chờ phát thì phần còn lại là dòng chưa có lệnh", () => {
    expect(moLenhTheoViec([lenh(1, "da_dong")])).toEqual({ kieu: "chua-co-lenh" });
    expect(moLenhTheoViec([])).toEqual({ kieu: "chua-co-lenh" });
  });
});
