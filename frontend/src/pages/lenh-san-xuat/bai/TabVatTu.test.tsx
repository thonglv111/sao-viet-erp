// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { BaiGhep2VatTuHieuLuc, BaiGhepSoDo, LsxDetail } from "../../../api/client";
import { TabVatTu } from "./TabVatTu";
import { COT_CHUNG, monCuaBai } from "./vatTuBai";

vi.mock("../../tenDonVi", async (goc) => ({ ...(await goc<object>()), useNapTenDonVi: () => {} }));
afterEach(cleanup);

const dong = (lsx: number | null, buoc: string, so: number) => ({
  pham_vi: lsx ? "lsx" : "bai_ghep", lsx_id: lsx, bai_ghep_id: 1, buoc_id: 1, ma: "", ten_viec: buoc, nhu_cau: so, nhu_cau_hien_thi: "",
});
const vt = {
  bai_ghep_id: 1,
  items: [
    { loai_nhom: "vat_tu", hang_loai: "vat_tu", hang_id: 7, hang_ma: "THUNG", hang_ten: "Thùng carton", don_vi_goc: "cái",
      tong_can: 80, dong: [dong(11, "Đóng thùng", 5), dong(12, "Đóng thùng", 75)] },
    { loai_nhom: "giay", hang_loai: "giay", hang_id: 3, hang_ma: "C300", hang_ten: "Couche 300", kho_rong: 720, kho_dai: 1020,
      don_vi_goc: "tờ", tong_can: 3000, dong: [dong(null, "In", 3000)] },
  ],
} as unknown as BaiGhep2VatTuHieuLuc;
const sd = { gop: [{ ten: "Bế", khuons: [{ id: 5, ma: "KB-5", ten: "Khuôn hộp" }] }] } as unknown as BaiGhepSoDo;
const lenh = (id: number, khuons: object[] = []) => ({
  id, ma: `LSX-${id}`, cong_doans: [{ ten: "Bế riêng", khuons }],
}) as unknown as LsxDetail;
const lenhs = [lenh(11, [{ id: 9, ma: "KB-9", ten: "Khuôn túi" }]), lenh(12)];
const mons = () => monCuaBai(vt, sd, lenhs, (l) => l.cong_doans);

const ve = (du = true, chuaLuu = false) => render(
  <TabVatTu mons={mons()} lenhs={lenhs} mau={() => "#000"} du={du} chuaLuu={chuaLuu} onMoLenh={() => {}} onMoKeHoach={null} />,
);

describe("vật tư của bài ghép", () => {
  it("một món dùng ở hai lệnh nằm một dòng, mỗi lệnh một ô, tổng là số máy chủ", () => {
    const thung = mons().find((m) => m.ma === "THUNG")!;
    expect([thung.o[11].so, thung.o[12].so, thung.tong]).toEqual([5, 75, 80]);
    expect(thung.o[COT_CHUNG]).toBeUndefined();
  });

  it("giấy đứng đầu, khuôn đứng cuối và không có lượng", () => {
    const m = mons();
    expect(m.map((x) => x.nhom)).toEqual(["giay", "vat_tu", "khuon", "khuon"]);
    expect(m.filter((x) => x.nhom === "khuon").every((x) => x.tong === null)).toBe(true);
    expect(m.find((x) => x.ma === "KB-9")!.o[11].buoc).toEqual(["Bế riêng"]);
  });

  it("bảng hiện khổ, lượng và bước dùng ở đúng ô", () => {
    ve();
    const hang = screen.getByText("Couche 300").closest("tr")!;
    expect(within(hang).getByText("720 × 1.020")).toBeTruthy();
    expect(within(hang).getByText("In")).toBeTruthy();
    expect(hang.textContent).toContain("3.000 tờ");
  });

  it("chỉ món chia cho nhiều lệnh mới ghi số ở từng lệnh", () => {
    ve();
    const thung = screen.getByText("Thùng carton").closest("tr")!;
    expect([...thung.querySelectorAll(".bi-vt__phan")].map((x) => x.textContent)).toEqual(["5", "75"]);
    expect(screen.getByText("Couche 300").closest("tr")!.querySelector(".bi-vt__phan")).toBeNull();
  });

  it("chưa đủ số con thì để trống lượng và nói cách có", () => {
    ve(false);
    expect(screen.getByText("Couche 300").closest("tr")!.textContent).not.toContain("3.000");
    expect(screen.getByText(/Điền đủ số con/)).toBeTruthy();
  });

  it("đang sửa dở thì báo lượng theo lần lưu gần nhất", () => {
    ve(true, true);
    expect(screen.getByText("Lượng đang tính theo lần lưu gần nhất.")).toBeTruthy();
  });
});
