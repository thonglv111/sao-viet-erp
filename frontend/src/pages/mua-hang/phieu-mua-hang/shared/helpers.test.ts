import { describe, expect, it } from "vitest";

import type { DonViDungDuoc, SupplierItemRow, SupplierRow } from "../../../../api/client";
import {
  chaoGiaChoMatHang, datTyLe, doiDonViDong, doiDonViForm, donViDoiDuoc, khoNhanThieuCanh, khoNhapTuDongMua,
  canTyLe, giaTheoM2DuocChon, lineTotal, nhanKhoMua, soKhoUoc, supplierItemForLine,
} from "./helpers";

describe("nhanKhoMua", () => {
  it("giấy có khổ mua ⇒ ghi khổ, chỉ rộng ⇒ một cạnh", () => {
    expect(nhanKhoMua({ hang_loai: "giay", kho_rong: 800, kho_dai: 1090 })).toBe("Khổ 800 × 1090 mm");
    expect(nhanKhoMua({ hang_loai: "giay", kho_rong: 1000, kho_dai: 0 })).toBe("Khổ 1000 mm");
  });
  it("giấy không khổ hoặc hàng khác ⇒ rỗng", () => {
    expect(nhanKhoMua({ hang_loai: "giay", kho_rong: 0, kho_dai: 0 })).toBe("");
    expect(nhanKhoMua({ hang_loai: "vat_tu", kho_rong: 0, kho_dai: 0 })).toBe("");
  });
});

/** Đợt giao: khổ nhận chỉ bị chặn "thiếu cạnh" khi đơn đặt giấy TỜ (hai cạnh) mà nhận thiếu một
 *  cạnh, hoặc có dài mà không có rộng. Cuộn đặt theo rộng thì nhận chỉ rộng là đúng (e2e MH3 25/10). */
describe("khoNhanThieuCanh", () => {
  it("cuộn đặt theo rộng, nhận chỉ rộng ⇒ không thiếu", () => {
    expect(khoNhanThieuCanh({ kho_rong: 860, kho_dai: 0 }, { rong: 860, dai: 0 })).toBe(false);
    expect(khoNhanThieuCanh({ kho_rong: 860, kho_dai: 0 }, { rong: 870, dai: 0 })).toBe(false);
  });
  it("tờ đặt hai cạnh, nhận thiếu một cạnh ⇒ thiếu", () => {
    expect(khoNhanThieuCanh({ kho_rong: 650, kho_dai: 860 }, { rong: 650, dai: 0 })).toBe(true);
    expect(khoNhanThieuCanh({ kho_rong: 650, kho_dai: 860 }, { rong: 640, dai: 860 })).toBe(false);
  });
  it("có dài mà không rộng ⇒ thiếu, đơn chưa ghi khổ nhận chỉ rộng ⇒ không thiếu", () => {
    expect(khoNhanThieuCanh({ kho_rong: 0, kho_dai: 0 }, { rong: 0, dai: 860 })).toBe(true);
    expect(khoNhanThieuCanh({ kho_rong: 0, kho_dai: 0 }, { rong: 900, dai: 0 })).toBe(false);
  });
});

/** Nhập kho từ đợt giao: dòng yêu cầu nhập (form khoá) phải mang đúng khổ MUA của dòng đơn, vì tồn
 *  giấy tách theo khổ — nhập sai khổ là giữ chỗ/kiểm xuất đếm nhầm lô. Không còn dạng cuộn/tờ. */
describe("khoNhapTuDongMua", () => {
  it("giấy giữ nguyên khổ, hai cạnh hay chỉ rộng", () => {
    expect(khoNhapTuDongMua({ hang_loai: "giay", kho_rong: 1090, kho_dai: 800 })).toEqual({ kho_rong: 800, kho_dai: 1090 });
    expect(khoNhapTuDongMua({ hang_loai: "giay", kho_rong: 1000, kho_dai: 0 })).toEqual({ kho_rong: 1000, kho_dai: 0 });
  });

  it("vật tư mang khổ tuỳ chọn như giấy; hàng khác hoặc không khớp được dòng đơn ⇒ 0 · 0", () => {
    const rong = { kho_rong: 0, kho_dai: 0 };
    expect(khoNhapTuDongMua({ hang_loai: "vat_tu", kho_rong: 700, kho_dai: 500 })).toEqual({ kho_rong: 500, kho_dai: 700 });
    expect(khoNhapTuDongMua({ hang_loai: "thanh_pham" as never, kho_rong: 5, kho_dai: 5 })).toEqual(rong);
    expect(khoNhapTuDongMua(undefined)).toEqual(rong);
  });
});

/** Chọn NCC cho dòng giấy (10/10/2026, bỏ dạng cuộn/tờ): chỉ dòng giá CÙNG khổ; xếp hạng chỉ trong
 *  cùng họ đơn vị với ĐVT dòng; NCC bán khác họ đứng nhóm sau, kèm giá của họ. */
describe("chaoGiaChoMatHang theo khổ + họ đơn vị", () => {
  const item = (o: Partial<SupplierItemRow>): SupplierItemRow =>
    ({
      id: 1, hang_loai: "giay", hang_id: 7, item_name: "COUCHE 150", unit: "to",
      unit_price: 1000, vat_percent: 8, is_active: true, gia_quy_doi: null,
      kho_rong: 790, kho_dai: 1090, ...o,
      don_vi_goc: o.don_vi_goc ?? ({ to: "to", ram: "to", kg: "kg", tan: "kg" } as Record<string, string>)[o.unit ?? "to"] ?? "",
    }) as SupplierItemRow;
  const ncc = (id: number, items: SupplierItemRow[]): SupplierRow =>
    ({ id, name: `Công ty TNHH NCC ${id}`, status: "active", items }) as unknown as SupplierRow;
  // Danh sách đơn vị GỘP của mã giấy: họ tờ (tờ, ram = 500 tờ) + họ kg (kg, tấn = 1000 kg).
  const dv = (ma: string, goc: string, he: number): DonViDungDuoc =>
    ({ ma, ten: ma, he_so: he, he_so_ve_goc: he, la_goc: he === 1, dien_giai: "", goc, goc_ten: goc });
  const dsDv = [dv("to", "to", 1), dv("ram", "to", 500), dv("kg", "kg", 1), dv("tan", "kg", 1000)];
  const ds = [
    ncc(1, [item({ id: 11, unit_price: 1200, gia_quy_doi: 1200 })]),
    ncc(2, [item({ id: 21, unit: "ram", unit_price: 550_000, gia_quy_doi: 1100 })]),
    ncc(3, [item({ id: 31, kho_rong: 650, kho_dai: 860, gia_quy_doi: 900 })]),
    ncc(4, [item({ id: 41, unit: "kg", unit_price: 24_500, gia_quy_doi: 24_500 })]),
    ncc(5, [item({ id: 51, kho_rong: 790, kho_dai: 0, gia_quy_doi: 800 })]),
  ];
  const dong = { item_name: "COUCHE 150", hang_loai: "giay" as const, hang_id: 7, unit: "to" };

  it("cùng khổ cùng họ: xếp theo giá quy đổi, giá điền theo ĐVT dòng; khác khổ và chỉ-rộng bị loại", () => {
    const out = chaoGiaChoMatHang({ ...dong, kho_rong: 1090, kho_dai: 790 }, ds, dsDv);
    const chinh = out.filter((c) => c.cung_ho);
    expect(chinh.map((c) => c.supplier_id)).toEqual([2, 1]);
    // NCC 2 báo 550.000đ/ram ⇒ dòng tính tờ: 1.100đ/tờ.
    expect(chinh[0].gia_dong).toBe(1100);
    expect(out.some((c) => c.supplier_id === 3 || c.supplier_id === 5)).toBe(false);
  });

  it("khác họ (kg) đứng nhóm sau với giá + đơn vị của NCC", () => {
    const out = chaoGiaChoMatHang({ ...dong, kho_rong: 790, kho_dai: 1090 }, ds, dsDv);
    const khac = out.filter((c) => !c.cung_ho);
    expect(khac.map((c) => [c.supplier_id, c.unit, c.gia_dong])).toEqual([[4, "kg", 24_500]]);
    expect(out[out.length - 1].supplier_id).toBe(4);
  });

  it("dòng tính ram: giá cùng họ quy về ram", () => {
    const out = chaoGiaChoMatHang({ ...dong, unit: "ram", kho_rong: 790, kho_dai: 1090 }, ds, dsDv);
    expect(out.find((c) => c.supplier_id === 1)?.gia_dong).toBe(600_000);
    expect(out.find((c) => c.supplier_id === 2)?.gia_dong).toBe(550_000);
  });

  it("khổ chỉ-rộng chỉ khớp dòng giá chỉ-rộng", () => {
    const out = chaoGiaChoMatHang({ ...dong, kho_rong: 790, kho_dai: 0 }, ds, dsDv);
    expect(out.map((c) => c.supplier_id)).toEqual([5]);
  });

  it("chưa nạp danh sách đơn vị: họ lấy theo don_vi_goc máy chủ ghi trên dòng giá", () => {
    const out = chaoGiaChoMatHang({ ...dong, kho_rong: 790, kho_dai: 1090 }, ds);
    expect(out.filter((c) => c.cung_ho).map((c) => c.supplier_id)).toEqual([2, 1]);
    // Dòng tính tờ = đơn vị gốc của họ ⇒ giá/đơn-vị-gốc là giá dòng.
    expect(out[0].gia_dong).toBe(1100);
    // Dòng giá không quy đổi được (don_vi_goc rỗng) khác mã ĐVT ⇒ khác họ.
    const la = [ncc(8, [item({ id: 81, unit: "thung", don_vi_goc: "" })])];
    expect(chaoGiaChoMatHang({ ...dong, kho_rong: 790, kho_dai: 1090 }, la).map((c) => c.cung_ho)).toEqual([false]);
  });

  it("dòng giá khổ 0 · 0 bán mọi khổ: khớp mọi khổ, xếp sau dòng đúng khổ cùng họ dù rẻ hơn", () => {
    const co = [...ds, ncc(7, [item({ id: 71, kho_rong: 0, kho_dai: 0, unit_price: 900, gia_quy_doi: 900 })])];
    const out = chaoGiaChoMatHang({ ...dong, kho_rong: 790, kho_dai: 1090 }, co, dsDv);
    expect(out.filter((c) => c.cung_ho).map((c) => [c.supplier_id, c.dung_kho])).toEqual([[2, true], [1, true], [7, false]]);
    const chiRong = chaoGiaChoMatHang({ ...dong, kho_rong: 790, kho_dai: 0 }, co, dsDv);
    expect(chiRong.map((c) => c.supplier_id)).toEqual([5, 7]);
  });

  it("hàng khác giấy khớp theo mã, một nhóm", () => {
    const vt = [ncc(6, [item({ hang_loai: "vat_tu", hang_id: 9, kho_rong: 0, kho_dai: 0, unit: "cai" })])];
    const out = chaoGiaChoMatHang({ item_name: "x", hang_loai: "vat_tu", hang_id: 9, unit: "cai" }, vt);
    expect(out.map((c) => [c.supplier_id, c.cung_ho, c.gia_dong])).toEqual([[6, true, 1000]]);
  });

  it("vật tư khác khai hai đơn vị (kg + thùng): NCC bán thùng là nhóm khác, không áp giá vào dòng kg", () => {
    const vt = (o: Partial<SupplierItemRow>) =>
      item({ hang_loai: "vat_tu", hang_id: 9, item_name: "Keo", kho_rong: 0, kho_dai: 0, ...o });
    const co = [
      ncc(1, [vt({ id: 91, unit: "kg", unit_price: 50_000, gia_quy_doi: 50_000, don_vi_goc: "kg" })]),
      ncc(2, [vt({ id: 92, unit: "thung", unit_price: 900_000, gia_quy_doi: 900_000, don_vi_goc: "thung" })]),
    ];
    const dongKeo = { item_name: "Keo", hang_loai: "vat_tu" as const, hang_id: 9, unit: "kg" };
    const out = chaoGiaChoMatHang(dongKeo, co);
    expect(out.map((c) => [c.supplier_id, c.cung_ho])).toEqual([[1, true], [2, false]]);
    const base = { ...dongKeo, quantity: 1, expected_unit_price: 0, discount_percent: 0, vat_percent: 0 };
    expect(supplierItemForLine(co[0], base)?.id).toBe(91);
    expect(supplierItemForLine(co[1], base)).toBeNull();
  });

  it("áp giá NCC đầu phiếu: giấy chỉ khớp đúng khổ + đúng ĐVT", () => {
    const ncc1 = ds[0];
    const base = { item_name: "COUCHE 150", hang_loai: "giay" as const, hang_id: 7, quantity: 1,
      expected_unit_price: 0, discount_percent: 0, vat_percent: 0 };
    expect(supplierItemForLine(ncc1, { ...base, unit: "to", kho_rong: 1090, kho_dai: 790 })?.id).toBe(11);
    expect(supplierItemForLine(ncc1, { ...base, unit: "kg", kho_rong: 790, kho_dai: 1090 })).toBeNull();
    expect(supplierItemForLine(ncc1, { ...base, unit: "to", kho_rong: 650, kho_dai: 860 })).toBeNull();
  });
});

/** Đổi ĐVT dòng đơn mua: chỉ trong cùng họ, số lượng và đơn giá quy theo để thành tiền giữ nguyên. */
describe("doiDonViDong", () => {
  const dv = (ma: string, goc: string, he: number): DonViDungDuoc =>
    ({ ma, ten: ma, he_so: he, he_so_ve_goc: he, la_goc: he === 1, dien_giai: "", goc, goc_ten: goc });
  const ds = [dv("to", "to", 1), dv("ram", "to", 500), dv("kg", "kg", 1), dv("tan", "kg", 1000)];

  it("chỉ liệt kê đơn vị cùng họ", () => {
    expect(donViDoiDuoc(ds, "ram").map((d) => d.ma)).toEqual(["to", "ram"]);
    expect(donViDoiDuoc(ds, "kg").map((d) => d.ma)).toEqual(["kg", "tan"]);
    expect(donViDoiDuoc(ds, "lit")).toEqual([]);
  });
  it("ram → tờ: số nhân 500, giá chia 500", () => {
    expect(doiDonViDong({ unit: "ram", quantity: 2, expected_unit_price: 1_000_000 }, ds, "to"))
      .toEqual({ unit: "to", quantity: 1000, expected_unit_price: 2000 });
  });
  it("kg → tấn: số lẻ giữ 3 chữ số", () => {
    expect(doiDonViDong({ unit: "kg", quantity: 30, expected_unit_price: 68_000 }, ds, "tan"))
      .toEqual({ unit: "tan", quantity: 0.03, expected_unit_price: 68_000_000 });
  });
  it("khác họ ⇒ null", () => {
    expect(doiDonViDong({ unit: "kg", quantity: 30, expected_unit_price: 68_000 }, ds, "to")).toBeNull();
  });
});

describe("tiền dòng sóng giá theo m²", () => {
  it("2.100 tờ 520×1015 giá 4.820 đ/m² ra 5.342.392", () => {
    const dong = {
      item_name: "Sóng B", unit: "to", quantity: 2100, expected_unit_price: 4820,
      discount_percent: 0, vat_percent: 0, gia_theo: "m2" as const, kho_rong: 520, kho_dai: 1015,
    };
    expect(lineTotal(dong)).toBe(5342392);
    expect(lineTotal({ ...dong, gia_theo: null })).toBe(2100 * 4820);
  });
});

describe("quy đổi hiện ngay ở form mua", () => {
  const dv = (ma: string, goc: string, he: number, la = false): DonViDungDuoc =>
    ({ ma, ten: ma, he_so: he, he_so_ve_goc: he, la_goc: la, dien_giai: "", goc, goc_ten: goc });
  const kg = [dv("kg", "kg", 1, true), dv("tan", "kg", 1000), dv("thung", "thung", 1, true)];

  it("keo mua thùng cần tỷ lệ, kg thì không; có tỷ lệ ra 150 kg", () => {
    expect(canTyLe({ hang_loai: "vat_tu", unit: "thung" }, kg, "kg")).toBe(true);
    expect(canTyLe({ hang_loai: "vat_tu", unit: "tan" }, kg, "kg")).toBe(false);
    expect(canTyLe({ hang_loai: "giay", unit: "thung" }, kg, "kg")).toBe(false);
    const d = { hang_loai: "vat_tu" as const, unit: "thung", quantity: 10, quy_doi: 15 };
    expect(soKhoUoc(d, kg, { ma: "kg", ten: "kg" })?.so).toBe(150);
    expect(soKhoUoc({ ...d, quy_doi: null }, kg, { ma: "kg", ten: "kg" })).toBeNull();
  });

  it("giấy 1.000 kg khổ 650 × 860 gsm 150 ra gần 11.926 tờ", () => {
    const ds = [dv("to", "to", 1, true), dv("kg", "kg", 1)];
    const r = soKhoUoc({ hang_loai: "giay", unit: "kg", quantity: 1000, kho_rong: 650, kho_dai: 860, dinh_luong: 150 }, ds, null);
    expect(Math.round(r!.so)).toBe(11926);
    expect(r!.ten).toBe("tờ");
  });

  it("sóng đếm tờ ra m² và được chọn giá theo m²; giấy thường thì không", () => {
    const ds = [dv("to", "to", 1, true)];
    const song = { hang_loai: "giay" as const, unit: "to", quantity: 2100, kho_rong: 650, kho_dai: 1015, dinh_luong: null };
    expect(soKhoUoc(song, ds, null)?.so).toBeCloseTo(1385.475, 3);
    expect(giaTheoM2DuocChon(song, ds)).toBe(true);
    expect(giaTheoM2DuocChon({ ...song, dinh_luong: 150 }, ds)).toBe(false);
  });
});

describe("đổi sang đơn vị khác nhóm trên form mua (keo 150 kg, 40.000 đ/kg)", () => {
  const dv = (ma: string, goc: string, he: number): DonViDungDuoc =>
    ({ ma, ten: ma, he_so: he, he_so_ve_goc: he, la_goc: ma === goc, dien_giai: "", goc });
  const ds = [dv("kg", "kg", 1), dv("tan", "kg", 1000), dv("thung", "thung", 1)];
  const chinh = { ma: "kg" };
  const keo: any = { hang_loai: "vat_tu", unit: "kg", quantity: 150, expected_unit_price: 40_000 };
  const ap = (l: any, p: any) => ({ ...l, ...p });

  it("kg → thùng: giữ số đề nghị, xoá số lượng, để trống giá chờ tỷ lệ", () => {
    const l = ap(keo, doiDonViForm(keo, ds, "thung"));
    expect(l).toMatchObject({ unit: "thung", quantity: 0, expected_unit_price: 0, de_nghi: { so: 150, unit: "kg" }, gia_chinh: 40_000 });
  });

  it("gõ 15 ⇒ số lượng 10, giá 600.000; gõ 14,8 ⇒ làm tròn lên 11", () => {
    const l = ap(keo, doiDonViForm(keo, ds, "thung"));
    const a = ap(l, datTyLe(l, ds, chinh, 15));
    expect(a).toMatchObject({ quy_doi: 15, quantity: 10, expected_unit_price: 600_000, so_tu_dien: true });
    const b = ap(a, datTyLe(a, ds, chinh, 14.8));
    expect(b).toMatchObject({ quantity: 11, expected_unit_price: 592_000 });
  });

  it("người lập đã sửa số lượng hoặc giá thì tỷ lệ không đè", () => {
    const l = ap(keo, doiDonViForm(keo, ds, "thung"));
    const sua = { ...l, quantity: 9, so_tu_dien: false, expected_unit_price: 550_000, gia_tu_sua: true };
    expect(datTyLe(sua, ds, chinh, 15)).toEqual({ quy_doi: 15 });
  });

  it("đổi về kg trả 150 và 40.000; xoá tỷ lệ để trống lại số và giá", () => {
    const l = ap(keo, doiDonViForm(keo, ds, "thung"));
    const a = ap(l, datTyLe(l, ds, chinh, 15));
    expect(ap(a, doiDonViForm(a, ds, "kg"))).toMatchObject({ unit: "kg", quantity: 150, expected_unit_price: 40_000, de_nghi: null });
    expect(ap(a, datTyLe(a, ds, chinh, null))).toMatchObject({ quantity: 0, expected_unit_price: 0, quy_doi: null });
  });

  it("cùng nhóm vẫn quy số và giá: 150 kg ⇒ 0,15 tấn, giá 40.000.000/tấn", () => {
    expect(doiDonViForm(keo, ds, "tan")).toMatchObject({ unit: "tan", quantity: 0.15, expected_unit_price: 40_000_000 });
  });
});

describe("dòng bảng Đơn vị chuyển đổi có tỷ lệ danh mục (chỉ khâu: 1 thùng = 50 cuộn)", () => {
  const dv = (ma: string, he: number, extra: Partial<DonViDungDuoc> = {}): DonViDungDuoc =>
    ({ ma, ten: ma, he_so: he, he_so_ve_goc: he, la_goc: ma === "cuon", dien_giai: "", goc: "cuon", nguon: "mat_hang", ...extra });
  const ds = [dv("cuon", 1, { nguon: "goc" }), dv("thung", 50, { ty_le_danh_muc: 50 }), dv("hop", 10, { ty_le_danh_muc: 10 }),
    dv("kien", 1, { goc: "kien", nguon: "goc", la_goc: false })];
  const chinh = { ma: "cuon", ten: "cuộn" };
  const dong: any = { hang_loai: "vat_tu", unit: "cuon", quantity: 3500, expected_unit_price: 9000 };

  it("canTyLe false khi danh mục đã khai tỷ lệ, true khi chưa khai", () => {
    expect(canTyLe({ hang_loai: "vat_tu", unit: "thung" }, ds, "cuon")).toBe(false);
    expect(canTyLe({ hang_loai: "vat_tu", unit: "kien" }, ds, "cuon")).toBe(true);
    // Dòng yêu cầu ghi đơn vị bằng TÊN: đã đúng đơn vị kho thì không đòi tỷ lệ.
    expect(canTyLe({ hang_loai: "vat_tu", unit: "cuộn" }, [{ ...ds[0], ten: "cuộn" }, ...ds.slice(1)], "cuon")).toBe(false);
  });

  it("đổi cuộn sang thùng: chép tỷ lệ 50, số 70, giá 450.000", () => {
    expect(doiDonViForm(dong, ds, "thung")).toMatchObject({ unit: "thung", quy_doi: 50, quantity: 70, expected_unit_price: 450_000 });
  });

  it("thùng 70 ra 3.500 cuộn theo tỷ lệ chép; tỷ lệ gõ lại 48 thì ra 3.360", () => {
    const l = { hang_loai: "vat_tu" as const, unit: "thung", quantity: 70, quy_doi: 50 };
    expect(soKhoUoc(l, ds, chinh)).toMatchObject({ so: 3500, ten: "cuộn" });
    expect(soKhoUoc({ ...l, quy_doi: 48 }, ds, chinh)?.so).toBe(3360);
    expect(soKhoUoc({ ...l, quy_doi: null }, ds, chinh)?.so).toBe(3500);          // dòng cũ chưa chép: lấy danh mục
  });

  it("đang mua thùng với tỷ lệ 48 mà đổi lại cuộn: quy theo 48, bỏ tỷ lệ", () => {
    const l: any = { hang_loai: "vat_tu", unit: "thung", quantity: 70, quy_doi: 48, expected_unit_price: 432_000 };
    expect(doiDonViForm(l, ds, "cuon")).toMatchObject({ unit: "cuon", quy_doi: null, quantity: 3360, expected_unit_price: 9000 });
  });
});

