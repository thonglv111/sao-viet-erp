import { describe, expect, it } from "vitest";
import type { TgcNhanVeViec, TgcViec } from "../../api/thueGiaCong";
import { dongNhanMacDinh, tinhDong } from "./NhanVeHop";
import {
  docSoVi, hoiSauKhiNhan, ngayNgan, nutCuaDong, oSo, tamTinh, thaoTacChung, viTriTrongDai, type BuocDai, type QuyenTgc,
} from "./tgc";

const b = (
  ten: string,
  loai: BuocDai["loai_buoc"],
  opts: { key?: string; phu_thuoc?: string[] } = {},
): BuocDai => ({ key: opts.key ?? ten, ten, loai_buoc: loai, phu_thuoc_step_keys: opts.phu_thuoc ?? [] });

describe("viTriTrongDai — cùng luật gom việc của máy chủ (không còn điều kiện cùng nhà)", () => {
  const rows = [b("In", "may"), b("Cán màng", "thue_ngoai"), b("Ép kim", "thue_ngoai"), b("Dán", "to")];
  it("bước không thuê ngoài thì null", () => {
    expect(viTriTrongDai(rows, 0)).toBeNull();
  });
  it("hai bước Thuê ngoài liền nhau là một việc", () => {
    expect(viTriTrongDai(rows, 1)).toEqual({ truoc: null, sau: "Ép kim", laCuoi: false });
    expect(viTriTrongDai(rows, 2)).toEqual({ truoc: "Cán màng", sau: null, laCuoi: true });
  });
  it("hai nhánh song song đứng cạnh nhau trong mảng nhưng không có cạnh nối ⇒ hai việc", () => {
    const r = [
      b("In", "may", { key: "p" }),
      b("Cán màng", "thue_ngoai", { key: "a", phu_thuoc: ["p"] }),
      b("Ép kim", "thue_ngoai", { key: "c", phu_thuoc: ["p"] }),
    ];
    expect(viTriTrongDai(r, 1)).toEqual({ truoc: null, sau: null, laCuoi: true });
    expect(viTriTrongDai(r, 2)).toEqual({ truoc: null, sau: null, laCuoi: true });
  });
});

describe("tiền và ngày", () => {
  it("tạm tính làm tròn đồng, ô trống tính 0", () => {
    expect(tamTinh(1660, 600)).toBe(996000);
    expect(tamTinh(3, 333.335)).toBe(1000);
    expect(tamTinh(null, 600)).toBe(0);
  });
  it("ngày ngắn dd/mm", () => {
    expect(ngayNgan("2026-11-13")).toBe("13/11");
    expect(ngayNgan("2026-11-13T08:00:00Z")).toBe("13/11");
    expect(ngayNgan(null)).toBe("");
  });
});

const DU: QuyenTgc = { dat: true, di: true, nhan: true, ket_thuc: true, tra: true, sua: true, huy: true };
const v = (p: Partial<TgcViec>): TgcViec => ({ tinh_trang: "ngoai", nut: "nhan", nha_id: 1, cho: null, ...p }) as TgcViec;

describe("một nút cho việc kế tiếp", () => {
  it("tổ trước chưa giao thì hiện chữ chờ, không có quyền lập phiếu chi thì chờ kế toán", () => {
    expect(nutCuaDong(v({ nut: null, cho: "Chờ Tổ in" }), DU)).toEqual({ cho: "Chờ Tổ in" });
    expect(nutCuaDong(v({ nut: "tra" }), { ...DU, tra: false })).toEqual({ cho: "Chờ kế toán" });
    expect(nutCuaDong(v({ nut: "dat" }), { ...DU, dat: false })).toBeNull();
    expect(nutCuaDong(v({}), DU)).toEqual({ nut: "nhan" });
  });
  it("làm một lượt: cùng tình trạng, cùng nhà, trừ lúc đặt nhà", () => {
    expect(thaoTacChung([v({}), v({ tinh_trang: "tra", nut: "tra" })], DU)).toHaveProperty("loi", "Chọn các việc cùng tình trạng để làm một lượt");
    expect(thaoTacChung([v({}), v({ nha_id: 2 })], DU)).toHaveProperty("loi", "Chọn các việc cùng một nhà gia công");
    expect(thaoTacChung([v({ tinh_trang: "dat", nut: "dat", nha_id: null }), v({ tinh_trang: "dat", nut: "dat", nha_id: 2 })], DU)).toEqual({ nut: "dat" });
    expect(thaoTacChung([v({ tinh_trang: "di", nut: "di" }), v({ tinh_trang: "di", nut: null })], DU)).toHaveProperty("loi", "Có việc tổ trước chưa giao hàng sang");
  });
});

describe("nhận về", () => {
  const d = (p: Partial<TgcNhanVeViec> = {}): TgcNhanVeViec => ({
    viec_id: 1, phien_ban: 1, ngay_hen_ve: null, ten_viec: "Cán màng", kieu: "mot_phan", lenh: [], sl_dat: 1000, don_vi: "to",
    don_gia: 0, da_giao: 1000, don_vi_giao: "to", giao_quy_doi: 1000, da_dat: 0, da_hong: 0, con_ngoai: 1000, con_lai: 1000,
    het_la_xong: true, vat_tu_ngoai: [], noi_ve_hop_le: ["xuong"], buoc_sau: [{ cong_viec_id: 9, ten: "Bế", xac_nhan_duoc: true }],
    chia_theo_lenh: [], ly_do_khong_nhan: null, ...p,
  });
  it("mở một việc: điền sẵn phần còn lại, đủ số là xong, không hỏi gì", () => {
    const f = dongNhanMacDinh(d(), true);
    expect(f).toMatchObject({ dat: "1.000", noiVe: "xuong", dich: 9 });
    expect(tinhDong(d(), f, true, false)).toMatchObject({ hoi: null, xong: true, loi: null });
  });
  it("thiếu số thì bắt chọn còn về hay tính hụt; đổi câu hỏi thì câu trả lời cũ hết hiệu lực", () => {
    const f = { ...dongNhanMacDinh(d(), true), dat: "900" };
    expect(tinhDong(d(), f, true, false)).toMatchObject({ thieu: 100, hoi: "thieu", loi: "Chọn phần thiếu còn về tiếp hay không về nữa." });
    expect(tinhDong(d(), { ...f, tra: { hoi: "thieu", het: true } }, true, false)).toMatchObject({ het: true, xong: true, loi: null });
    expect(tinhDong(d({ het_la_xong: false }), { ...f, dat: "1.000", tra: { hoi: "thieu", het: true } }, true, false))
      .toMatchObject({ hoi: "to_truoc", het: null, xong: false });
  });
  it("vượt số đang ở ngoài thì chặn; trọn gói không có trần", () => {
    const f = { ...dongNhanMacDinh(d(), true), dat: "1.001" };
    expect(tinhDong(d(), f, true, false).loi).toContain("chỉ còn 1.000");
    expect(tinhDong(d({ kieu: "tron_goi", con_ngoai: null }), f, true, false)).toMatchObject({ vuot: false, loi: null });
  });
  it("nhiều việc: dòng để trống thì không ghi", () => {
    const f = dongNhanMacDinh(d(), false);
    expect(f.dat).toBe("");
    expect(tinhDong(d(), f, false, false)).toMatchObject({ ghi: false, loi: null });
  });
  it("câu hỏi sau khi nhận và ô số", () => {
    expect(hoiSauKhiNhan(1000.5, 1000.5, true)).toEqual({ thieu: 0, hoi: null });
    expect(oSo(1234.5)).toBe("1.234,5");
    expect(docSoVi("1.234,5")).toBe(1234.5);
    expect(oSo(0)).toBe("");
  });
});
