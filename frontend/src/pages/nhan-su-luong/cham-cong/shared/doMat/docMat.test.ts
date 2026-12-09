import { describe, expect, it } from "vitest";
import { chatLuong, doSangNet, taoChongNhay, thanhTensor, timMat, type DauRa } from "./docMat";

/** Đầu ra rỗng của YuNet ở cỡ vào 160. */
function dauRa(): DauRa {
  const ra: DauRa = {};
  for (const buoc of [8, 16, 32]) {
    const n = (160 / buoc) ** 2;
    ra[`cls_${buoc}`] = new Float32Array(n);
    ra[`obj_${buoc}`] = new Float32Array(n);
    ra[`bbox_${buoc}`] = new Float32Array(n * 4);
  }
  return ra;
}

/** Đặt một khung (theo toạ độ ảnh 160) vào đúng ô neo. */
function datMat(ra: DauRa, buoc: number, cot: number, hang: number, rong: number, cao: number, diem: number) {
  const i = hang * (160 / buoc) + cot;
  ra[`cls_${buoc}`][i] = diem;
  ra[`obj_${buoc}`][i] = diem;
  ra[`bbox_${buoc}`].set([0, 0, Math.log(rong / buoc), Math.log(cao / buoc)], i * 4);
}

/** Ảnh RGBA 320×320, mỗi điểm lấy mức xám từ `muc(x, y)`. */
function anh(muc: (x: number, y: number) => number): Uint8ClampedArray {
  const a = new Uint8ClampedArray(320 * 320 * 4);
  for (let y = 0; y < 320; y++)
    for (let x = 0; x < 320; x++) {
      const m = muc(x, y);
      a.set([m, m, m, 255], (y * 320 + x) * 4);
    }
  return a;
}

describe("timMat", () => {
  it("giải khung về toạ độ ảnh 320", () => {
    const ra = dauRa();
    datMat(ra, 16, 5, 4, 60, 80, 0.9);
    // Tâm (80, 64) trên ảnh 160, nhân đôi.
    expect(timMat(ra)).toEqual({ x: expect.closeTo(100), y: expect.closeTo(48), rong: expect.closeTo(120), cao: expect.closeTo(160) });
  });

  it("điểm dưới 0,8 thì coi như không thấy", () => {
    const ra = dauRa();
    datMat(ra, 16, 5, 4, 60, 80, 0.79);
    expect(timMat(ra)).toBeNull();
  });

  it("nhiều mặt thì lấy mặt to nhất", () => {
    const ra = dauRa();
    datMat(ra, 8, 2, 2, 20, 20, 0.99);
    datMat(ra, 32, 3, 3, 70, 90, 0.85);
    expect(timMat(ra)?.rong).toBeCloseTo(140);
  });

  it("hai khung chồng nhau của cùng một mặt: giữ khung điểm cao, không lấy bản to hơn", () => {
    const ra = dauRa();
    datMat(ra, 16, 5, 5, 60, 60, 0.95);
    datMat(ra, 32, 3, 3, 70, 70, 0.82); // tâm cách 16 điểm, chồng quá 0,3
    expect(timMat(ra)?.rong).toBeCloseTo(120);
  });
});

describe("thanhTensor", () => {
  it("thu 320 về 160 bằng trung bình 2×2, thứ tự kênh B G R, không chuẩn hoá", () => {
    const a = new Uint8ClampedArray(320 * 320 * 4);
    a.set([10, 20, 30, 255], 0);
    a.set([30, 40, 50, 255], 4);
    a.set([10, 20, 30, 255], 320 * 4);
    a.set([30, 40, 50, 255], 320 * 4 + 4);
    const t = thanhTensor(a);
    expect(t.length).toBe(3 * 160 * 160);
    expect([t[0], t[160 * 160], t[2 * 160 * 160]]).toEqual([40, 30, 20]);
  });
});

describe("chatLuong: cùng thứ tự và ngưỡng với máy chủ", () => {
  const co = { x: 100, y: 100, rong: 120, cao: 120 };
  const roNet = anh((x, y) => ((x >> 3) + (y >> 3)) % 2 ? 200 : 60);

  it("không có khung", () => expect(chatLuong(roNet, null)).toBe("khong_thay"));
  it("cạnh ngắn dưới 80 là mặt nhỏ", () => expect(chatLuong(roNet, { ...co, rong: 79.9 })).toBe("nho"));
  it("cạnh ngắn đúng 80 thì không nhỏ", () => expect(chatLuong(roNet, { ...co, rong: 80 })).toBe("dat"));
  it("sáng trung bình dưới 40 là tối", () => expect(chatLuong(anh(() => 39), co)).toBe("toi"));
  it("phẳng lì là mờ", () => expect(chatLuong(anh(() => 120), co)).toBe("mo"));
  it("đủ nét, đủ sáng là đạt", () => expect(chatLuong(roNet, co)).toBe("dat"));
  it("khung lòi ra ngoài ảnh thì chỉ đo phần trong ảnh", () => {
    expect(chatLuong(roNet, { x: -20, y: 250, rong: 120, cao: 120 })).toBe("dat");
    expect(chatLuong(roNet, { x: 400, y: 100, rong: 120, cao: 120 })).toBe("khong_thay");
  });
  it("độ sáng tính theo trọng số xám của OpenCV", () => {
    const do_ = new Uint8ClampedArray(320 * 320 * 4);
    for (let i = 0; i < do_.length; i += 4) do_.set([200, 0, 0, 255], i);
    expect(doSangNet(do_, co)?.sang).toBeCloseTo(60, 0);
  });
});

describe("taoChongNhay", () => {
  it("hai lượt liền giống nhau mới đổi", () => {
    const loc = taoChongNhay();
    expect(loc("dat")).toBe("khong_thay");
    expect(loc("dat")).toBe("dat");
    expect(loc("nho")).toBe("dat");
    expect(loc("dat")).toBe("dat");
    expect(loc("mo")).toBe("dat");
    expect(loc("toi")).toBe("dat");
    expect(loc("toi")).toBe("toi");
  });
});
