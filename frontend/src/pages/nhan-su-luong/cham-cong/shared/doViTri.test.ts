import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AttendancePreview } from "../../../../api/client";
import { MAU_CON_MOI_MS, layMauTrinhDuyet, taoBoDoViTri, type LayMau, type XemTruoc } from "./doViTri";

function viTri(accuracy: number, latitude = 10.7769): GeolocationPosition {
  return { coords: { latitude, longitude: 106.7009, accuracy }, timestamp: Date.now() } as GeolocationPosition;
}

function stubGeolocation() {
  let ok: PositionCallback | null = null;
  const watchPosition = vi.fn((o: PositionCallback) => {
    ok = o;
    return watchPosition.mock.calls.length;
  });
  const clearWatch = vi.fn();
  vi.stubGlobal("navigator", { geolocation: { watchPosition, clearWatch } });
  return { watchPosition, clearWatch, mau: (acc: number, lat?: number) => ok?.(viTri(acc, lat)) };
}

/** Máy chủ giả: trong vùng khi đứng ở vĩ độ 10.7769, bán kính 150 m. */
const xemTruoc = vi.fn<XemTruoc>(async (pos) => ({
  within_range: pos.coords.latitude === 10.7769,
  radius_m: 150,
}) as AttendancePreview);

const tick = (ms = 0) => vi.advanceTimersByTimeAsync(ms);

beforeEach(() => {
  vi.useFakeTimers();
  xemTruoc.mockClear();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("dùng lại mẫu vị trí", () => {
  const layMau = () => vi.fn<LayMau>(async () => ({ pos: viTri(20), gpsGia: false }));

  it("mẫu còn mới thì không dò lại", async () => {
    const lay = layMau();
    const bo = taoBoDoViTri(lay);
    const a = await bo.lay();
    await tick(MAU_CON_MOI_MS);

    expect(await bo.lay()).toBe(a);
    expect(lay).toHaveBeenCalledTimes(1);
  });

  it("mẫu quá 30 giây thì dò mới", async () => {
    const lay = layMau();
    const bo = taoBoDoViTri(lay);
    await bo.lay();
    await tick(MAU_CON_MOI_MS + 1);

    expect(bo.conMoi()).toBe(false);
    await bo.lay();
    expect(lay).toHaveBeenCalledTimes(2);
  });

  it("bấm lúc đang dò thì chờ chính lượt đó, chỉ một lượt dò", async () => {
    const gps = stubGeolocation();
    const bo = taoBoDoViTri(layMauTrinhDuyet);
    const moMan = bo.lay();
    const bamCham = bo.lay();
    gps.mau(20);

    expect(await bamCham).toBe(await moMan);
    expect(gps.watchPosition).toHaveBeenCalledTimes(1);
  });

  it("mẫu có vị trí giả dùng lại vẫn mang cờ gpsGia", async () => {
    const lay = vi.fn<LayMau>(async () => ({ pos: viTri(20), gpsGia: true }));
    const bo = taoBoDoViTri(lay, () => false);
    await bo.lay();

    expect((await bo.lay()).gpsGia).toBe(true);
    expect(lay).toHaveBeenCalledTimes(1);
  });

  it("đặt tâm điểm: chờ lượt đang chạy rồi dò mới, không gọi chồng", async () => {
    let dangChay = 0;
    let nhieuNhat = 0;
    const lay = vi.fn<LayMau>(
      () =>
        new Promise((xong) => {
          nhieuNhat = Math.max(nhieuNhat, ++dangChay);
          setTimeout(() => {
            dangChay -= 1;
            xong({ pos: viTri(20), gpsGia: false });
          }, 1000);
        }),
    );
    const bo = taoBoDoViTri(lay, () => false);
    void bo.lay();
    bo.dung(); // plugin native không tắt được: lượt vẫn còn, không được mở lượt chồng
    const datTam = bo.doMoi();
    await tick(2000);
    await datTam;

    expect(lay).toHaveBeenCalledTimes(2);
    expect(nhieuNhat).toBe(1);
  });
});

describe("dừng dò sớm theo vùng chấm công", () => {
  it("mẫu trong vùng, sai số không quá bán kính thì dừng ngay", async () => {
    const gps = stubGeolocation();
    const bo = taoBoDoViTri(layMauTrinhDuyet);
    const p = bo.lay(xemTruoc);
    gps.mau(100);
    await tick();

    await expect(p).resolves.toMatchObject({ pos: { coords: { accuracy: 100 } }, preview: { within_range: true } });
    expect(gps.clearWatch).toHaveBeenCalled();
    expect(xemTruoc).toHaveBeenCalledTimes(1);
  });

  it("mẫu đầu lệch xa thì vẫn dò tiếp tới mẫu đúng", async () => {
    const gps = stubGeolocation();
    const bo = taoBoDoViTri(layMauTrinhDuyet);
    let ket: unknown;
    const p = bo.lay(xemTruoc).then((v) => (ket = v));
    gps.mau(1800, 10.79); // theo mạng: sai số lớn, không hỏi máy chủ
    gps.mau(120, 10.79); // lệch ra ngoài vùng
    await tick(3000);
    expect(ket).toBeUndefined();
    expect(xemTruoc).toHaveBeenCalledTimes(1);

    gps.mau(90);
    await tick();
    await expect(p).resolves.toMatchObject({ pos: { coords: { accuracy: 90 } } });
  });

  it("trong vùng nhưng sai số lớn hơn bán kính thì dò hết mốc rồi lấy mẫu tốt nhất", async () => {
    const gps = stubGeolocation();
    const bo = taoBoDoViTri(layMauTrinhDuyet);
    let ket: unknown;
    const p = bo.lay(xemTruoc).then((v) => (ket = v));
    gps.mau(300);
    await tick(7000);
    expect(ket).toBeUndefined();
    await tick(1000);

    await expect(p).resolves.toMatchObject({ pos: { coords: { accuracy: 300 } } });
  });

  it("không hỏi máy chủ cho từng mẫu", async () => {
    const gps = stubGeolocation();
    const bo = taoBoDoViTri(layMauTrinhDuyet);
    void bo.lay(xemTruoc);
    for (let i = 0; i < 10; i++) {
      gps.mau(120, 10.79);
      await tick(100);
    }
    expect(xemTruoc).toHaveBeenCalledTimes(3);
  });

  it("rời màn thì tắt GPS, lần sau dò lại từ đầu", async () => {
    const gps = stubGeolocation();
    const bo = taoBoDoViTri(layMauTrinhDuyet);
    const p = expect(bo.lay()).rejects.toMatchObject({ code: "DA_DUNG" });
    bo.dung();
    await p;
    expect(gps.clearWatch).toHaveBeenCalledWith(1);

    void bo.lay();
    expect(gps.watchPosition).toHaveBeenCalledTimes(2);
  });
});
