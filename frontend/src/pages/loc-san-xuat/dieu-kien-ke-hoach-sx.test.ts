import { renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthContext, type AuthState } from "../../auth/AuthContext";
import { tomTat } from "../thanh-loc/thanh-loc";

const goi = vi.hoisted(() => ({ oLoc: vi.fn(), chuaCoLenhKhach: vi.fn() }));
vi.mock("../../api/lsxGhep", () => ({ lsxGhepApi: goi }));

import {
  LOC_KHSX_TRONG, locKhsxLenUrl, locKhsxTuUrl, thamSoLocLenhKhsx, useDieuKienCho,
  useDieuKienLenhKhsx, type LocKhsx, type LocLenhKhsx,
} from "./dieu-kien-ke-hoach-sx";

const AUTH: AuthState = {
  status: "authenticated", user: null, token: "t",
  login: async () => {}, logout: async () => {},
  updateUser: () => {}, notice: null, setNotice: () => {},
};
const bao = ({ children }: { children: ReactNode }) =>
  createElement(AuthContext.Provider, { value: AUTH }, children);

const sach = (g: Record<string, string | undefined>) =>
  Object.fromEntries(Object.entries(g).filter(([, v]) => v != null)) as Record<string, string>;

beforeEach(() => {
  goi.oLoc.mockReset().mockImplementation((_t: string, o: string) =>
    Promise.resolve(o === "don" ? [{ id: 7, ten: "DH003", so: 2 }] : []));
});

describe("thanh lọc Lệnh sản xuất: hai tab chung một URL", () => {
  it("mặc định không ghi khoá nào", () => {
    expect(sach(locKhsxLenUrl(LOC_KHSX_TRONG))).toEqual({});
  });

  it("khoá hàng chờ mang tiền tố c_, đọc lại ra đúng, không lẫn với bảng lệnh", () => {
    const t: LocKhsx = {
      lenh: { ky: { loai: "thang", moc: "han_giao" }, loc: { khach: 3, don: 7, nguoi: 4, gia_cong: "tron_goi" } },
      cho: { ky: { loai: "tuy", tu: "2026-10-01", den: "2026-10-31", moc: "han_giao" }, loc: { khach: 5, nguoi: 9 } },
    };
    const g = sach(locKhsxLenUrl(t));
    expect(g).toEqual({
      ky: "thang", moc: "han_giao", khach: "3", nguoi: "4", don: "7", gc: "tron_goi",
      c_ky: "tuy", c_tu: "2026-10-01", c_den: "2026-10-31", c_moc: "han_giao", c_khach: "5", c_nguoi: "9",
    });
    expect(locKhsxTuUrl(new URLSearchParams(g))).toEqual(t);
  });

  it("giá trị rác trên URL bị bỏ; tham số máy chủ đúng tên", () => {
    const t = locKhsxTuUrl(new URLSearchParams({ gc: "la", c_moc: "chuyen", khach: "x" }));
    expect(sach(locKhsxLenUrl(t))).toEqual({});
    expect(thamSoLocLenhKhsx({ khach: 1, don: 2, nguoi: 3, gia_cong: "chua_dat" }))
      .toEqual({ customer_id: 1, order_id: 2, nguoi_phu_trach_id: 3, gia_cong: "chua_dat" });
  });

  it("người không có tab Hàng chờ thì không gọi nguồn lọc của tab đó", () => {
    renderHook(() => useDieuKienCho(0, true), { wrapper: bao });
    expect(goi.oLoc).not.toHaveBeenCalled();
  });
});

// #17 (E2E 18/10/2026): lọc theo đơn xong xoá lệnh cuối cùng của đơn, chip lọc hiện "Đơn hàng là 40".
describe("lọc theo đơn của bảng lệnh", () => {
  it("chip lọc theo đơn ghi mã đơn kể cả khi đơn hết lệnh", async () => {
    const loc: LocLenhKhsx = { don: 40, nhan: "DH012" };
    const { result } = renderHook(() => useDieuKienLenhKhsx(0, loc), { wrapper: bao });
    const dk = () => result.current.find((d) => d.khoa === "don")!;
    await waitFor(() => expect(tomTat(dk(), loc)).toBe("DH012"));
    // Đơn còn lệnh vẫn lấy nhãn từ danh sách máy chủ, không bị nhãn nhớ đè.
    await waitFor(() => expect(tomTat(dk(), { don: 7 })).toBe("DH003"));
  });

  it("nhãn đơn đi theo URL; bỏ đơn thì bỏ cả nhãn", () => {
    const t: LocKhsx = { ...LOC_KHSX_TRONG, lenh: { ky: { loai: "tat_ca", moc: "tao" }, loc: { don: 40, nhan: "DH012" } } };
    const g = sach(locKhsxLenUrl(t));
    expect(g).toMatchObject({ don: "40", dn: "DH012" });
    expect(locKhsxTuUrl(new URLSearchParams(g)).lenh.loc.nhan).toBe("DH012");
    expect(sach(locKhsxLenUrl({ ...t, lenh: { ...t.lenh, loc: { khach: 3 } } }))).not.toHaveProperty("dn");
  });
});
