import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/** Web Worker giả: nhớ tin đã gửi, test tự trả lời. */
class ThoGia {
  static ds: ThoGia[] = [];
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onerror: (() => void) | null = null;
  gui: Array<{ rgba: Uint8ClampedArray }> = [];
  daTat = false;
  constructor() {
    ThoGia.ds.push(this);
  }
  postMessage(tin: { rgba: Uint8ClampedArray }) {
    this.gui.push(tin);
  }
  terminate() {
    this.daTat = true;
  }
  tra(data: unknown) {
    this.onmessage?.({ data });
  }
}

const video = { videoWidth: 640, videoHeight: 480 } as HTMLVideoElement;
let ve: ReturnType<typeof vi.fn>;
let gio = 0;

beforeEach(() => {
  vi.resetModules();
  ThoGia.ds = [];
  gio = 0;
  vi.stubGlobal("Worker", ThoGia);
  vi.spyOn(performance, "now").mockImplementation(() => gio);
  ve = vi.fn();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    drawImage: ve,
    getImageData: () => ({ data: new Uint8ClampedArray(320 * 320 * 4) }),
  } as unknown as CanvasRenderingContext2D);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function nap() {
  const { napDoMat } = await import("../napDoMat");
  const hua = napDoMat();
  await vi.waitFor(() => expect(ThoGia.ds).toHaveLength(1), { timeout: 10_000 });
  ThoGia.ds[0].tra({ sanSang: true });
  return { napDoMat, bo: (await hua)!, tho: ThoGia.ds[0] };
}

describe("napDoMat", () => {
  it("nạp một lần cho cả app", async () => {
    const { napDoMat, bo } = await nap();
    expect(await napDoMat()).toBe(bo);
    expect(ThoGia.ds).toHaveLength(1);
  });

  it("máy không có Web Worker thì trả null", async () => {
    vi.stubGlobal("Worker", undefined);
    const { napDoMat } = await import("../napDoMat");
    expect(await napDoMat()).toBeNull();
  });

  it("thợ nạp lỗi thì trả null và tắt thợ", async () => {
    const { napDoMat } = await import("../napDoMat");
    const hua = napDoMat();
    await vi.waitFor(() => expect(ThoGia.ds).toHaveLength(1), { timeout: 10_000 });
    ThoGia.ds[0].tra({ loi: "không tải được wasm" });
    expect(await hua).toBeNull();
    expect(ThoGia.ds[0].daTat).toBe(true);
  });
});

describe("một lượt dò", () => {
  it("cắt vuông giữa, thu về 320, trả trạng thái của thợ", async () => {
    const { bo, tho } = await nap();
    const hua = bo.do(video);
    expect(ve).toHaveBeenCalledWith(video, 80, 0, 480, 480, 0, 0, 320, 320);
    gio = 120;
    tho.tra({ trangThai: "dat" });
    expect(await hua).toBe("dat");
  });

  it("camera chưa có hình thì coi như chưa thấy mặt", async () => {
    const { bo, tho } = await nap();
    expect(await bo.do({ videoWidth: 0, videoHeight: 0 } as HTMLVideoElement)).toBe("khong_thay");
    expect(tho.gui).toHaveLength(0);
  });

  it("một lượt quá 400 ms: máy yếu, tắt dò từ đó", async () => {
    const { napDoMat, bo, tho } = await nap();
    const hua = bo.do(video);
    gio = 401;
    tho.tra({ trangThai: "dat" });
    expect(await hua).toBeNull();
    expect(tho.daTat).toBe(true);
    expect(await napDoMat()).toBeNull();
    expect(ThoGia.ds).toHaveLength(1);
  });

  it("thợ chết giữa chừng thì lượt đang chờ trả null", async () => {
    const { bo, tho } = await nap();
    const hua = bo.do(video);
    tho.onerror?.();
    expect(await hua).toBeNull();
  });

  it("thợ treo không trả lời thì sau 2 giây bỏ", async () => {
    const { bo, tho } = await nap();
    vi.useFakeTimers();
    const hua = bo.do(video);
    await vi.advanceTimersByTimeAsync(2000);
    expect(await hua).toBeNull();
    expect(tho.daTat).toBe(true);
    vi.useRealTimers();
  });
});
