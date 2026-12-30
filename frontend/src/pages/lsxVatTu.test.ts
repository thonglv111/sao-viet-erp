// Bảng kê vật tư của một lệnh (`bangKeVatTu`) — đóng đinh ba luật dễ làm sai số đi mua.
//
// Số liệu lấy từ LSX26-0004 trên DB dev (sách 160 trang · 1.000 cuốn · 5 tay/cuốn · Ford 70 65×86),
// gồm cả ca "màng cán bóng khai ở HAI bước" — chính là ca chứng minh khối tổng không thừa.
//
// [SỬA 08/09/2026] Panel không còn tự suy dòng giấy từ quy cách lệnh. Giấy vào bảng kê y hệt mọi
// món khác: một dòng của BƯỚC, chỉ khác `hang_loai === "giay"`.
import { describe, expect, it } from "vitest";
import type { LsxCongDoan } from "../api/client";
import { buocRiengCuaLenh, bangKeVatTu, giayVaVatTuQuyCach } from "./lsxVatTu";

type VatTuDong = LsxCongDoan["vat_tus"][number];

let seq = 0;
/** Bước tối thiểu. Mặc định NẰM TRÊN dòng giấy — bước ngoài dòng phải khai rõ, vì đó mới là ca lạ. */
function buoc(p: Partial<LsxCongDoan> = {}): LsxCongDoan {
  seq += 1;
  return {
    id: seq, thu_tu: seq * 10, ten: `Bước ${seq}`,
    department_ten: null, may_ten: null,
    tren_dong_giay: true, requires_tooling: false, khuons: [],
    so_luong_vao: 0, so_luong_ra: 0, don_vi_vao: "to", don_vi_ra: "to",
    vat_tus: [], ...p,
  } as unknown as LsxCongDoan;
}

function vt(id: number, ten: string, so_luong: number, don_vi = "kg"): VatTuDong {
  return { id: id * 100, hang_loai: "vat_tu", vat_tu_id: id, vat_tu_ma: `VT-${id}`,
           vat_tu_ten: ten, don_vi, so_luong, tu_dong: false } as VatTuDong;
}

/** Dòng lấy từ DANH MỤC GIẤY — cùng bảng, cùng ô "Thêm vật tư", chỉ khác danh mục nguồn. */
function giay(id: number, ten: string, so_luong: number, don_vi = "to_nguyen",
              kho_rong = 650, kho_dai = 860, giay_loai: "giay" | "song" = "giay"): VatTuDong {
  return { id: id * 100 + 1, hang_loai: "giay", giay_loai, vat_tu_id: id, vat_tu_ma: `GY-${id}`,
           vat_tu_ten: ten, don_vi, so_luong, tu_dong: false, kho_rong, kho_dai } as VatTuDong;
}

/** Chuỗi 6 bước thật của LSX26-0004. Bước ghi kẽm đứng ĐẦU nhưng ngoài dòng giấy, và người lập
 *  lệnh khai giấy ở bước In — đúng bước ăn giấy thật. */
function chuoiSach() {
  seq = 0;
  return [
    buoc({ ten: "Ghi kẽm CTP", tren_dong_giay: false, department_ten: "Tổ Chế bản",
           so_luong_vao: 1801, don_vi_vao: "m2", so_luong_ra: 7200, don_vi_ra: "bai" }),
    buoc({ ten: "In offset", department_ten: "Tổ In offset",
           may_ten: "Máy 2 màu Mitsubishi 72×102",
           so_luong_vao: 5200, so_luong_ra: 5000,
           vat_tus: [giay(3, "Ford 70 65×86", 436.02),
                     vt(6, "Màng cán bóng", 5200.07, "m2"), vt(2, "Mực pha Pantone", 1_000_000)] }),
    buoc({ ten: "Gấp tay sách",
           so_luong_vao: 5000, so_luong_ra: 5000, don_vi_ra: "tay" }),
    buoc({ ten: "Bắt tay + vào keo",
           so_luong_vao: 5000, don_vi_vao: "tay", so_luong_ra: 1000, don_vi_ra: "cai" }),
    buoc({ ten: "Xén 3 mặt thành phẩm", don_vi_vao: "cai", don_vi_ra: "cai",
           so_luong_vao: 1000, so_luong_ra: 1000, vat_tus: [vt(6, "Màng cán bóng", 5200.07, "m2")] }),
    buoc({ ten: "Đóng gói + nhập kho", don_vi_vao: "cai",
           don_vi_ra: "cai", so_luong_vao: 1000, so_luong_ra: 1000 }),
  ];
}

function ke(congDoans: LsxCongDoan[]) {
  return bangKeVatTu({ congDoans });
}

describe("bangKeVatTu", () => {
  it("giấy nằm ở ĐÚNG bước người ta khai, không bị máy treo sang bước khác", () => {
    const b = ke(chuoiSach()).buocs;
    expect(b[0].dong).toHaveLength(0);      // ghi kẽm không khai gì thì trống, đừng nhét giấy vào
    const nvl = b[1].dong.filter((d) => d.nhom === "nvl");
    expect(nvl).toHaveLength(1);
    expect(nvl[0].ten).toBe("Ford 70 65×86");
    expect(nvl[0].so_luong).toBe(436.02);
    expect(nvl[0].chu_thich).toBe("650 × 860 mm");
  });

  it("không bước nào khai giấy ⇒ bảng kê KHÔNG tự đẻ dòng NVL", () => {
    seq = 0;
    const r = ke([buoc({ vat_tus: [vt(2, "Mực", 5)] }), buoc()]);
    expect(r.tong.filter((t) => t.nhom === "nvl")).toHaveLength(0);
  });

  it("Giấy #7 và Vật tư #7 là HAI món — khoá gom phải mang cả danh mục", () => {
    // Trùng id giữa hai danh mục là chuyện thường. Gom bằng id trần thì kg giấy cộng thẳng vào
    // kg keo, ra một dòng vô nghĩa mà nhìn vẫn "có vẻ đúng".
    seq = 0;
    const r = ke([buoc({ vat_tus: [giay(7, "Ivory 350", 40), vt(7, "Keo dán", 3)] })]);
    expect(r.tong).toHaveLength(2);
    expect(r.tong.map((t) => t.khoa).sort()).toEqual(["giay:7:650:860", "vat_tu:7"]);
    expect(r.tong.find((t) => t.nhom === "nvl")?.so_luong).toBe(40);
  });

  it("cùng mã giấy hai khổ là HAI dòng ở khối tổng — tờ khác khổ không cộng chung", () => {
    seq = 0;
    const r = ke([buoc({ vat_tus: [giay(7, "Ivory 350", 500, "to_nguyen", 780, 905)] }),
                  buoc({ vat_tus: [giay(7, "Ivory 350", 300, "to_nguyen", 800, 1090)] }),
                  buoc({ vat_tus: [giay(7, "Ivory 350", 200, "to_nguyen", 780, 905)] })]);
    const nvl = r.tong.filter((t) => t.nhom === "nvl");
    expect(nvl.map((t) => [t.khoa, t.so_luong]).sort()).toEqual([
      ["giay:7:780:905", 700], ["giay:7:800:1090", 300]]);
  });

  it("vật tư khai ở HAI bước thì khối tổng phải CỘNG lại", () => {
    // Ca thật của LSX26-0004. Nhìn theo từng công đoạn chỉ thấy hai lần "5.200", tưởng là một —
    // mua theo đó là thiếu đúng một nửa.
    const t = ke(chuoiSach()).tong.find((x) => x.ten === "Màng cán bóng");
    expect(t?.so_luong).toBeCloseTo(10_400.14, 2);
    expect(t?.buocs).toEqual([20, 50]);
  });

  it("khuôn dùng ở hai bước vẫn là MỘT con dao — không cộng thành 2", () => {
    seq = 0;
    const dao = {
      khuons: [{ id: 5, ma: "KB-0005", ten: "Dao bế hộp", loai: "khuon_be", dai_cm: null, rong_cm: null }],
      requires_tooling: true,
    };
    const r = ke([buoc(dao), buoc(dao)]);
    const dc = r.tong.filter((x) => x.nhom === "dung_cu");
    expect(dc).toHaveLength(1);
    expect(dc[0].so_luong).toBeNull();     // dụng cụ không có số lượng để mà cộng
    expect(dc[0].buocs).toEqual([10, 20]);
  });

  it("cùng một món khai hai ĐƠN VỊ khác nhau ⇒ tách dòng, không cộng bừa", () => {
    // `3 kg + 2 tấn = 5` là số vô nghĩa. Tách ra thì người đọc thấy ngay là có chuyện.
    seq = 0;
    const r = ke([buoc({ vat_tus: [vt(9, "Keo", 3, "kg")] }),
                  buoc({ vat_tus: [vt(9, "Keo", 2, "tan")] })]);
    expect(r.tong.filter((x) => x.ten === "Keo")).toHaveLength(2);
  });

  it("đếm bước trống và số món cho ô tóm tắt", () => {
    const r = ke(chuoiSach());
    expect(r.so_buoc_trong).toBe(4);          // #10 #30 #40 #60
    expect(r.so_mon).toBe(3);                 // giấy + màng + mực
  });

  it("bước bật cờ cần khuôn mà chưa gán thì nói ra", () => {
    seq = 0;
    const r = ke([buoc({ requires_tooling: true }), buoc({ requires_tooling: false })]);
    expect(r.buocs.map((b) => b.thieu_khuon)).toEqual([true, false]);
  });
});

describe("giayVaVatTuQuyCach — giấy là NVL chính, không phải vật tư khác", () => {
  it("hộp bồi ở bước Cắt tờ: sóng sang ô Sóng dù khai trước, vật tư khác bỏ cả hai", () => {
    seq = 0;
    const ke = bangKeVatTu({ congDoans: [
      buoc({ ten: "Cắt tờ", vat_tus: [giay(2, "GIẤY SÓNG E 300GSM", 305, "to_nguyen", 650, 860, "song"),
                                      giay(1, "COUCHE 150GSM", 305)] }),
      buoc({ ten: "Cán màng", vat_tus: [vt(6, "Màng cán bóng", 120, "m2")] }),
    ] });
    const r = giayVaVatTuQuyCach(ke, "COUCHE 150GSM", [
      { ten: "COUCHE 150GSM" }, { ten: "GIẤY SÓNG E 300GSM" }, { ten: "Màng cán bóng" },
    ]);
    expect(r.giays).toEqual(["COUCHE 150GSM"]);
    expect(r.songs).toEqual(["GIẤY SÓNG E 300GSM"]);
    expect(r.vatTuKhac.map((v) => v.ten)).toEqual(["Màng cán bóng"]);
  });

  it("lệnh chưa khai giấy ở bước nào: ô Giấy về tên giấy của quy cách", () => {
    seq = 0;
    const ke = bangKeVatTu({ congDoans: [buoc()] });
    expect(giayVaVatTuQuyCach(ke, "Ford 70", []).giays).toEqual(["Ford 70"]);
    expect(giayVaVatTuQuyCach(ke, null, []).giays).toEqual([]);
  });
});

describe("buocRiengCuaLenh", () => {
  const buoc = (step_key: string, vat_tus: object[]) => ({ step_key, vat_tus }) as unknown as LsxCongDoan;
  const ds = [
    buoc("in", [{ hang_loai: "vat_tu" }]),
    buoc("boi", [{ hang_loai: "giay", giay_loai: "song" }, { hang_loai: "giay", giay_loai: "giay" }, { hang_loai: "vat_tu" }]),
  ];

  it("lệnh trong bài: bỏ bước làm chung và giấy in, giữ sóng", () => {
    const ra = buocRiengCuaLenh(ds, { in: {} });
    expect(ra.map((c) => c.step_key)).toEqual(["boi"]);
    expect(ra[0].vat_tus.map((v) => v.giay_loai ?? v.hang_loai)).toEqual(["song", "vat_tu"]);
  });

  it("lệnh ngoài bài giữ nguyên", () => {
    expect(buocRiengCuaLenh(ds, null)).toBe(ds);
  });
});
