import { describe, expect, it } from "vitest";

import type { BuocTrenDuong, NhiemVuTrenDuong, SoDoChungTu, TruongLoai, VongTrenDuong } from "../../api/duyet";
import { byAmount, graph, step, branch } from "../../lib/so-do-duyet/builders.ts";
import { cacCot, cacO, lucChu, suKien, tenBuocRieng, tenDaSua, tenNhanhDi, veNgang, chuNutKhaiHo, type Cot } from "./duongDi";

// Giờ máy chạy test là giờ địa phương: dựng mốc bằng `new Date(y, m, d, h, p)` để không lệch múi.
const luc = (ngay: number, gio: number, phut = 0) => new Date(2026, 11, ngay, gio, phut).toISOString();
const HOM_NAY = new Date(2026, 11, 24, 18, 0);

const TRANG = { id: "1", name: "Dương Quỳnh Trang" };
const PHUC = { id: "2", name: "Ngô Hồng Phúc" };
const ADMIN = { id: "3", name: "Super Admin" };

let dem = 0;
function viec(nguoi: typeof PHUC, them: Partial<NhiemVuTrenDuong> = {}): NhiemVuTrenDuong {
  dem += 1;
  return {
    taskId: String(dem), pass: 1, assignee: nguoi, kind: "original", parentId: null, addedBy: null,
    delegatedFrom: null, status: "pending", auto: null, comment: null, dueAt: null, decidedAt: null,
    createdAt: luc(24, 17, 0), ...them,
  };
}
const daDuyet = (nguoi: typeof PHUC, at: string, them: Partial<NhiemVuTrenDuong> = {}) =>
  viec(nguoi, { status: "approved", decidedAt: at, ...them });

function buoc(
  index: number, node: string, title: string, status: BuocTrenDuong["status"],
  tasks: NhiemVuTrenDuong[] = [], them: Partial<BuocTrenDuong> & { members?: (typeof PHUC)[]; mode?: string } = {},
): BuocTrenDuong {
  const { members, mode, ...con } = them;
  const nguoi = members ?? tasks.map((t) => t.assignee!).filter(Boolean);
  return {
    index, key: node, node, after: index ? [index - 1] : [], title, status, skipReason: null, pass: 1,
    groups: [{ index: 0, title: null, mode: mode ?? "one", quorum: null, status: "open", members: nguoi }],
    tasks, ...con,
  };
}

function vong(round: number, levels: BuocTrenDuong[], them: Partial<VongTrenDuong> = {}): VongTrenDuong {
  return {
    runId: `r${round}`, round, flowTitle: "Đơn mua hàng", flowVersion: 1, status: "running", submitter: TRANG,
    submittedAt: luc(24, 17, 36), endedAt: null, currentLevel: null,
    active: levels.filter((l) => l.status === "active").map((l) => l.index), levels,
    message: null, returned: null, changes: null, graph: null, route: null, ...them,
  };
}

const TIEN: TruongLoai = { name: "total", title: "Tổng cộng", kind: "decimal", money: true };
const soDoTien = (): SoDoChungTu => ({
  ...graph(
    {
      id: "c", kind: "condition", join: "j", rule: { kind: "ranges", field: "total", bounds: [200_000_000], empty: "thap" },
      branches: [branch("thap", "j"), branch("cao", "s1")],
    },
    step("s1", "s2", { title: "Trưởng phòng mua hàng duyệt" }),
    step("s2", "j", { title: "Giám đốc" }),
    { id: "j", kind: "join", of: "c", next: "end" },
  ),
  names: {},
});

const chu = (c: Cot) => (c.kieu === "o" ? c.o.map((o) => o.nhan).join("+") : c.tieuDe);

describe("lucChu", () => {
  it("hôm nay chỉ giờ, ngày khác ghi ngày, lịch sử ghi cả hai", () => {
    expect(lucChu(luc(24, 9, 5), HOM_NAY)).toBe("09:05");
    expect(lucChu(luc(23, 9, 5), HOM_NAY)).toBe("23/12");
    expect(lucChu(luc(23, 9, 5), HOM_NAY, true)).toBe("23/12 09:05");
    expect(lucChu(null, HOM_NAY)).toBe("");
  });
});

describe("cacO", () => {
  it("người lập, bước đã duyệt, bước đang chờ", () => {
    const o = cacO([vong(1, [
      buoc(0, "s1", "Trưởng phòng mua hàng duyệt", "passed", [daDuyet(PHUC, luc(24, 17, 36))]),
      buoc(1, "s2", "Giám đốc duyệt", "active", [viec(ADMIN)]),
    ])], HOM_NAY);
    expect(o.dau).toMatchObject({ nhan: "Người lập", chu: "Gửi 17:36", ten: TRANG.name, trangThai: "xong" });
    expect(o.buoc[0]).toMatchObject({ chu: "Duyệt 17:36", ten: PHUC.name, trangThai: "xong" });
    expect(o.buoc[1]).toMatchObject({ chu: "Đang chờ", ten: ADMIN.name, trangThai: "dang" });
    expect(o.cuoi).toBeNull();
  });

  it("vòng sau ghi Lần 2, giờ gửi xuống dòng dưới", () => {
    const o = cacO([vong(2, [buoc(0, "s1", "Trưởng phòng", "active", [viec(PHUC)])]), vong(1, [])], HOM_NAY);
    expect(o.dau).toMatchObject({ chu: "Lần 2", ghiChu: ["Gửi 17:36"] });
  });

  it("bước bỏ qua vì không có ai nói rõ, không lặp tên bước", () => {
    const o = cacO([vong(1, [buoc(0, "s1", "Kế toán trưởng", "skipped", [], { skipReason: "empty" })])], HOM_NAY);
    expect(o.buoc[0]).toMatchObject({ chu: "Bỏ qua", ten: "Không có người duyệt", nguoi: null });
  });

  it("bước tự qua ghi vì sao, người duyệt thay ghi thay ai", () => {
    const o = cacO([vong(1, [
      buoc(0, "s1", "Trưởng phòng", "passed", [daDuyet(PHUC, luc(24, 17, 40), { delegatedFrom: ADMIN })]),
      buoc(1, "s2", "Giám đốc", "passed", [daDuyet(PHUC, luc(24, 17, 41), { auto: "previousLevel" })]),
    ])], HOM_NAY);
    expect(o.buoc[0]!.ghiChu).toEqual(["Duyệt thay Super Admin"]);
    expect(o.buoc[1]).toMatchObject({ chu: "Tự duyệt 17:41", ghiChu: ["Đã duyệt ở bước trước"] });
  });

  it("nhiều người cùng một bước thì nói còn ai", () => {
    const tatCa = buoc(0, "s1", "Ba trưởng phòng", "active", [daDuyet(PHUC, luc(24, 17, 40)), viec(ADMIN)], { mode: "all" });
    const motAi = buoc(1, "s2", "Kế toán", "waiting", [], { members: [PHUC, ADMIN, TRANG] });
    const o = cacO([vong(1, [tatCa, motAi])], HOM_NAY);
    expect(o.buoc[0]).toMatchObject({ ten: ADMIN.name, chu: "Đang chờ", ghiChu: ["Đã duyệt 1/2"] });
    expect(o.buoc[1]).toMatchObject({ ten: PHUC.name, ghiChu: ["Hoặc 2 người khác"], trangThai: "sau" });
  });

  it("bước xong có nhiều người duyệt thì kể đủ, kể cả người duyệt thay", () => {
    const o = cacO([vong(1, [buoc(0, "s1", "Kho", "passed", [
      daDuyet(ADMIN, luc(24, 17, 40), { delegatedFrom: TRANG }), daDuyet(PHUC, luc(24, 17, 41)),
    ], { mode: "all" })])], HOM_NAY);
    expect(o.buoc[0]).toMatchObject({ ten: PHUC.name, ghiChu: ["Cùng Super Admin (thay Dương Quỳnh Trang)"] });
  });

  it("trả về bước trước: việc của lượt cũ không làm ô đang chờ thành đã duyệt", () => {
    const o = cacO([vong(1, [
      buoc(0, "s1", "Trưởng phòng", "active", [
        daDuyet(PHUC, luc(24, 9)), viec(PHUC, { pass: 2 }),
      ], { pass: 2 }),
    ])], HOM_NAY);
    expect(o.buoc[0]).toMatchObject({ chu: "Đang chờ", trangThai: "dang" });
  });

  it("bước giữ từ vòng trước lấy người và giờ của vòng đó", () => {
    const o = cacO([
      vong(2, [buoc(0, "s1", "Trưởng phòng", "carried", []), buoc(1, "s2", "Giám đốc", "active", [viec(ADMIN)])]),
      vong(1, [buoc(0, "s1", "Trưởng phòng", "passed", [daDuyet(PHUC, luc(23, 9))])], { status: "returned" }),
    ], HOM_NAY);
    expect(o.buoc[0]).toMatchObject({ chu: "Duyệt 23/12", ten: PHUC.name, trangThai: "xong" });
  });

  it("bị trả và bị từ chối nói khác nhau", () => {
    const hong = (status: "returned" | "rejected") => cacO([vong(1, [
      buoc(0, "s1", "Giám đốc", "rejected", [viec(ADMIN, { status: "rejected", decidedAt: luc(24, 17, 50) })]),
      buoc(1, "s2", "Kế toán", "waiting"),
    ], { status })], HOM_NAY).buoc;
    expect(hong("returned")[0]).toMatchObject({ chu: "Trả lại", ghiChu: ["17:50"], trangThai: "tra" });
    expect(hong("returned")[1]).toMatchObject({ chu: "", trangThai: "sau" });
    expect(hong("rejected")[0]).toMatchObject({ chu: "Từ chối" });
  });

  it("có việc sau duyệt thì thêm ô Duyệt xong thì", () => {
    const o = cacO([vong(1, [])], HOM_NAY, [{ unit: { id: "9", title: "Thủ kho" }, title: "Nhận hàng" }]);
    expect(o.cuoi).toMatchObject({ nhan: "Duyệt xong thì", ten: "Thủ kho", ghiChu: ["Nhận hàng"] });
  });
});

describe("cacCot", () => {
  const o = () => cacO([vong(1, [
    buoc(0, "s1", "Trưởng phòng mua hàng duyệt", "passed", [daDuyet(PHUC, luc(24, 17, 36))]),
    buoc(1, "s2", "Giám đốc", "active", [viec(ADMIN)]),
  ])], HOM_NAY);
  const duong = { nodes: [], choices: { c: "cao" }, values: { total: 244_200_000 } };

  it("thứ tự ô, ô rẽ nhánh có giá trị thật, tên nhánh trên mũi tên", () => {
    const cot = cacCot(soDoTien(), duong, o(), [TIEN]);
    expect(cot.map(chu)).toEqual(["Người lập", "Xét tổng cộng", "Trưởng phòng mua hàng duyệt", "Giám đốc"]);
    expect(cot[1]).toMatchObject({ kieu: "re", giaTri: "244.200.000 đ" });
    expect(cot[2]!.nhanVao).toBe("Từ 200 triệu");
    expect(cot[1]!.nhanVao).toBeUndefined();
  });

  it("bước tên \"Duyệt\" không bị lặp chữ", () => {
    const sd: SoDoChungTu = { ...soDoTien(), nodes: soDoTien().nodes.map((n) =>
      (n.kind === "step" ? { ...n, title: n.id === "s1" ? "Duyệt" : "Duyệt giá" } : n)) };
    const re = cacCot(sd, duong, o(), [TIEN])[1]!;
    expect(re.kieu === "re" && re.khongDi[0]!.lamGi).toBe("Không qua bước Duyệt và Duyệt giá");
  });

  it("nhánh không đi nói ở đó ai duyệt", () => {
    const re = cacCot(soDoTien(), duong, o(), [TIEN])[1]!;
    expect(re.kieu === "re" && re.khongDi).toEqual([
      { key: "c:thap", vi: "Dưới 200 triệu", lamGi: "Không qua bước Trưởng phòng mua hàng và Giám đốc" },
    ]);
  });

  it("nhánh không đi có bước thì kể bước đó, tên bước đã có chữ duyệt thì không lặp chữ", () => {
    const duongThap = { nodes: [], choices: { c: "thap" }, values: { total: 5_000_000 } };
    const chiThap = cacO([vong(1, [])], HOM_NAY);
    const re = cacCot(soDoTien(), duongThap, chiThap, [TIEN])[1]!;
    expect(re.kieu === "re" && re.khongDi[0]).toMatchObject({
      vi: "Từ 200 triệu", lamGi: "Qua bước Trưởng phòng mua hàng và Giám đốc",
    });
  });

  it("trường bị che: không số, không tên nhánh theo mốc", () => {
    const soDo = soDoTien();
    const kin = {
      ...soDo,
      nodes: soDo.nodes.map((n) => (n.kind === "condition" ? { ...n, rule: { ...n.rule, bounds: [] } } : n)),
    } as SoDoChungTu;
    const re = cacCot(kin, { nodes: [], choices: { c: "cao" }, values: {} }, o(), [TIEN]);
    expect(re[1]).toMatchObject({ kieu: "re", giaTri: "Bạn không được xem số này" });
    expect(re[2]!.nhanVao).toBeUndefined();
    expect(JSON.stringify(re)).not.toContain("triệu");
    expect(JSON.stringify(re)).not.toContain("244");
  });

  it("song song: các bước cùng cột", () => {
    const soDo: SoDoChungTu = {
      ...graph(
        { id: "p", kind: "parallel", join: "j", whenAllEmpty: "skip", branches: [branch("a", "s1"), branch("b", "s2")] },
        step("s1", "j"), step("s2", "j"),
        { id: "j", kind: "join", of: "p", next: "end" },
      ),
      names: {},
    };
    const hai = cacO([vong(1, [buoc(0, "s1", "Kế toán", "active", [viec(PHUC)]), buoc(1, "s2", "Kho", "active", [viec(ADMIN)])])], HOM_NAY);
    expect(cacCot(soDo, { nodes: [], choices: {}, values: {} }, hai, []).map(chu)).toEqual(["Người lập", "Kế toán+Kho"]);
  });

  it("điều kiện tự đặt: tên nhánh từ phép so, giá trị là tên trong danh mục", () => {
    const soDo: SoDoChungTu = {
      ...graph(
        {
          id: "c", kind: "condition", join: "j", rule: { kind: "rules" },
          branches: [branch("a", "s1", { when: [{ field: "supplier", op: "eq", value: "7" }] }), branch("b", "j")],
        },
        step("s1", "j", { title: "Giám đốc" }),
        { id: "j", kind: "join", of: "c", next: "end" },
      ),
      names: { "supplier:7": "Thép Đại Cát" },
    };
    const truong: TruongLoai[] = [{ name: "supplier", title: "Nhà cung cấp", kind: "danh_muc", ref: "danh_muc" }];
    const cot = cacCot(soDo, { nodes: [], choices: { c: "b" }, values: { supplier: "8" } }, cacO([vong(1, [])], HOM_NAY), truong);
    const re = cot[1]!;
    // Máy không biết tên nhà cung cấp số 8: ô nói tên nhánh, mũi tên khỏi nói lại.
    expect(re).toMatchObject({ tieuDe: "Xét nhà cung cấp", giaTri: "Nhà cung cấp khác Thép Đại Cát" });
    expect(cot.at(-1)!.nhanVao).toBeUndefined();
    expect(re.kieu === "re" && re.khongDi[0]!.vi).toBe("Nhà cung cấp Thép Đại Cát");
    const coTen = { ...soDo, names: { ...soDo.names, "supplier:8": "Giấy An Bình" } };
    const cot2 = cacCot(coTen, { nodes: [], choices: { c: "b" }, values: { supplier: "8" } }, cacO([vong(1, [])], HOM_NAY), truong);
    expect(cot2[1]).toMatchObject({ giaTri: "Giấy An Bình" });
    expect(cot2.at(-1)!.nhanVao).toBe("Nhà cung cấp khác Thép Đại Cát");
  });

  it("tên trường ở khối rẽ: chỉ hạ chữ cái đầu, giữ chữ viết tắt", () => {
    const thap = { nodes: [], choices: { c: "thap" }, values: { total: 5_000_000 } };
    const re = (title: string) => cacCot(soDoTien(), thap, cacO([vong(1, [])], HOM_NAY), [{ ...TIEN, title }])[1];
    expect(re("Giá trị trước VAT")).toMatchObject({ tieuDe: "Xét giá trị trước VAT" });
    expect(re("VAT của đơn")).toMatchObject({ tieuDe: "Xét VAT của đơn" });
  });

  it("rẽ nhánh đứng cuối mà nhánh đi không có bước thì thêm ô kết", () => {
    const thap = { nodes: [], choices: { c: "thap" }, values: { total: 5_000_000 } };
    const cot = cacCot(soDoTien(), thap, cacO([vong(1, [])], HOM_NAY), [TIEN]);
    expect(cot.map(chu)).toEqual(["Người lập", "Xét tổng cộng", "Duyệt xong thì"]);
    expect(cot.at(-1)).toMatchObject({ kieu: "o", o: [{ ten: "Không cần duyệt thêm", trangThai: "sau" }] });
  });

  it("có việc sau duyệt thì giữ ô đó, nhánh có bước thì không thêm ô kết", () => {
    const thap = { nodes: [], choices: { c: "thap" }, values: { total: 5_000_000 } };
    const coViec = cacO([vong(1, [])], HOM_NAY, [{ unit: { id: "9", title: "Thủ kho" }, title: "Nhận hàng" }]);
    const cot = cacCot(soDoTien(), thap, coViec, [TIEN]);
    expect(cot.at(-1)).toMatchObject({ kieu: "o", o: [{ ten: "Thủ kho" }] });
    expect(cot).toHaveLength(3);
    expect(cacCot(soDoTien(), duong, o(), [TIEN]).map(chu)).not.toContain("Duyệt xong thì");
  });

  it("không có sơ đồ thì xếp các bước theo thứ tự", () => {
    expect(cacCot(null, null, o(), []).map(chu)).toEqual(["Người lập", "Trưởng phòng mua hàng duyệt", "Giám đốc"]);
  });

  it("mốc bằng triệu lẻ vẫn đọc được", () => {
    const cot = cacCot(byAmount() as SoDoChungTu, { nodes: [], choices: { amount: "mid" }, values: { total: 1_500_000 } },
      cacO([vong(1, [])], HOM_NAY), [TIEN]);
    expect(cot.at(-1)!.nhanVao).toBe("Từ 1 triệu đến dưới 20 triệu");
  });
});

describe("suKien", () => {
  it("mọi lần gửi và mọi quyết định, mới nhất trước, có Lần gửi", () => {
    const ds = suKien([
      vong(2, [buoc(0, "s1", "Trưởng phòng", "passed", [daDuyet(PHUC, luc(24, 10, 5), { comment: "Đồng ý, làm đi." })])], {
        submittedAt: luc(24, 10), message: "Đã sửa dòng 1",
      }),
      vong(1, [buoc(0, "s1", "Trưởng phòng", "rejected", [
        viec(PHUC, { status: "rejected", decidedAt: luc(23, 16), comment: "Sai đơn giá" }),
        viec(ADMIN, { status: "notNeeded", decidedAt: luc(23, 16) }),
      ])], { status: "returned", submittedAt: luc(23, 15) }),
    ]);
    expect(ds.map((e) => [e.viec, e.lan, e.noiDung])).toEqual([
      ["Duyệt", 2, "Đồng ý, làm đi."],
      ["Gửi lại", 2, "Đã sửa dòng 1"],
      ["Trả lại", 1, "Sai đơn giá"],
      ["Gửi duyệt", 1, null],
    ]);
  });

  it("tự duyệt, quá hạn, duyệt thay, từ chối, rút lại", () => {
    const ds = suKien([
      vong(1, [
        buoc(0, "s1", "A", "passed", [daDuyet(PHUC, luc(24, 9), { auto: "onBehalf" })]),
        buoc(1, "s2", "B", "passed", [daDuyet(PHUC, luc(24, 10), { auto: "overdue" })]),
        buoc(2, "s3", "C", "passed", [daDuyet(PHUC, luc(24, 11), { delegatedFrom: ADMIN, comment: "Ổn" })]),
        buoc(3, "s4", "D", "rejected", [viec(ADMIN, { status: "rejected", decidedAt: luc(24, 12), comment: "Không mua" })]),
      ], { status: "rejected", submittedAt: luc(24, 8) }),
    ]);
    expect(ds.map((e) => [e.viec, e.ai?.name ?? null, e.noiDung])).toEqual([
      ["Từ chối", ADMIN.name, "Không mua"],
      ["Duyệt", PHUC.name, "Duyệt thay Super Admin. Ổn"],
      ["Tự duyệt", null, "Quá hạn duyệt"],
      ["Tự duyệt", PHUC.name, "Lập hộ nên tính là đã duyệt"],
      ["Gửi duyệt", TRANG.name, null],
    ]);
    const rut = suKien([vong(1, [], { status: "withdrawn", submittedAt: luc(24, 8), endedAt: luc(24, 9) })]);
    expect(rut.map((e) => e.viec)).toEqual(["Rút lại", "Gửi duyệt"]);
  });
});

describe("tenDaSua", () => {
  it("kể trường và dòng đã sửa bằng lời, không lộ tên trường lạ", () => {
    const rows = tenDaSua({
      fields: [{ field: "total", from: 250000000, to: 244200000 }, { field: "khong_khai", from: 1, to: 2 }],
      lines: [
        { table: "lines", lineId: "5", position: 1, kind: "changed", fields: [{ field: "so_luong", from: 10, to: 8 }] },
        { table: "lines", lineId: "6", position: 2, kind: "added", fields: [] },
      ],
      matched: {},
    }, [TIEN], [{ name: "so_luong", title: "Số lượng", kind: "decimal" }]);
    expect(rows).toEqual(["Tổng cộng 250.000.000 đ → 244.200.000 đ", "Sửa dòng 1: Số lượng 10 → 8", "Thêm dòng 2"]);
  });
});

describe("veNgang", () => {
  it("vẽ ngang khi khung chứa đủ mọi cột, hết chỗ mới xếp dọc", () => {
    expect(veNgang(662, 2)).toBe(true); // người lập + 1 bước trong ngăn đơn
    expect(veNgang(662, 3)).toBe(true); // 2 bước
    expect(veNgang(662, 5)).toBe(false); // 4 bước
    expect(veNgang(1000, 5)).toBe(true);
    expect(veNgang(332, 2)).toBe(false); // điện thoại
    expect(veNgang(0, 1)).toBe(false); // chưa đo được
  });
});

describe("chuNutKhaiHo", () => {
  const xt = (status: string) => ({ blocked: false, approval: { steps: [{ status }] } }) as never;
  it("chưa biết đường thì không hứa, còn bước duyệt là gửi, hết bước mới xong ngay", () => {
    expect(chuNutKhaiHo(null)).toBe("Tạo phiếu");
    expect(chuNutKhaiHo(xt("waiting"))).toBe("Gửi duyệt");
    expect(chuNutKhaiHo(xt("skipped"))).toBe("Tạo & duyệt luôn");
  });
});

describe("chữ trên mũi tên của nhánh", () => {
  const SO_NGAY: TruongLoai = { name: "days", title: "Số ngày", kind: "int", money: false };
  const nut = (ten: string) => ({
    id: "c", kind: "condition" as const, join: "j", rule: { kind: "rules" as const },
    branches: [
      { key: "ngan", next: "j", label: ten, active: true, when: [{ field: "days", op: "lte" as const, value: 5 }] },
      { key: "dai", next: "s1", label: "Trên 5 ngày", active: true },
    ],
  });

  it("tên nhánh đã nói đủ điều kiện thì chỉ hiện tên", () => {
    expect(tenNhanhDi(nut("Đến 5 ngày"), "ngan", [SO_NGAY], {})).toBe("Đến 5 ngày");
    expect(tenNhanhDi(nut("Đến 5 ngày"), "dai", [SO_NGAY], {})).toBe("Trên 5 ngày");
  });

  it("tên nhánh nói chuyện khác thì giữ cả hai", () => {
    expect(tenNhanhDi(nut("Nghỉ ngắn"), "ngan", [SO_NGAY], {})).toBe("Nghỉ ngắn: Số ngày đến 5");
    expect(tenNhanhDi(nut("Đến 50 ngày"), "ngan", [SO_NGAY], {})).toBe("Đến 50 ngày: Số ngày đến 5");
  });
});

describe("tên bước chỉ là danh sách người duyệt thì không nói lại", () => {
  const hai = [ADMIN, PHUC];
  const ten = `${ADMIN.name}, ${PHUC.name}`;

  it("tên bước trùng người duyệt là rỗng, tên đặt riêng thì giữ", () => {
    expect(tenBuocRieng(ten, hai)).toBe("");
    expect(tenBuocRieng(ADMIN.name, hai)).toBe("");
    expect(tenBuocRieng("Kế toán duyệt", hai)).toBe("Kế toán duyệt");
  });

  it("ô trên đường đi ghi Duyệt thay cho danh sách người", () => {
    const o = cacO([vong(1, [buoc(0, "a", ten, "active", [viec(ADMIN), viec(PHUC)])])], HOM_NAY);
    expect(o.buoc[0]).toMatchObject({ nhan: "Duyệt", ten: ADMIN.name, ghiChu: ["Hoặc 1 người khác"] });
  });
});
