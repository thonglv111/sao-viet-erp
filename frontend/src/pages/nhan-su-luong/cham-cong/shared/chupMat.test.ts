import { afterEach, describe, expect, it, vi } from "vitest";
import { chupKhungHinh, khungHinhToi, loiCamera, moCamera, tatCamera } from "./chupMat";

afterEach(() => {
  vi.restoreAllMocks();
  Object.defineProperty(navigator, "mediaDevices", { value: undefined, configurable: true });
});

function giaCanvas(url = "data:image/jpeg;base64,/9j/abc") {
  const drawImage = vi.fn();
  const scale = vi.fn();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
    { drawImage, scale, translate: vi.fn() } as unknown as CanvasRenderingContext2D,
  );
  const kich: Array<[number, number]> = [];
  const toDataURL = vi.spyOn(HTMLCanvasElement.prototype, "toDataURL").mockImplementation(function (
    this: HTMLCanvasElement,
  ) {
    kich.push([this.width, this.height]);
    return url;
  });
  return { drawImage, scale, toDataURL, kich };
}

const video = (w: number, h: number) => ({ videoWidth: w, videoHeight: h }) as HTMLVideoElement;

describe("chupKhungHinh", () => {
  it("cắt vuông giữa hình ngang, ra 640×640 JPEG 0,8, bỏ tiền tố data:", () => {
    const g = giaCanvas();
    const v = video(960, 720);
    expect(chupKhungHinh(v)).toBe("/9j/abc");
    expect(g.drawImage).toHaveBeenCalledWith(v, 120, 0, 720, 720, 0, 0, 640, 640);
    expect(g.toDataURL).toHaveBeenCalledWith("image/jpeg", 0.8);
    expect(g.kich).toEqual([[640, 640]]);
    expect(g.scale).not.toHaveBeenCalled(); // ảnh gửi đi không lật
  });

  it("hình dọc (điện thoại) cắt giữa theo chiều cao; camera nhỏ thì không phóng to", () => {
    const g = giaCanvas();
    const v = video(480, 640);
    chupKhungHinh(v);
    expect(g.drawImage).toHaveBeenCalledWith(v, 0, 80, 480, 480, 0, 0, 480, 480);
  });

  it("chưa có khung hình thì trả chuỗi rỗng", () => {
    giaCanvas();
    expect(chupKhungHinh(video(0, 0))).toBe("");
  });

  it("trình duyệt không xuất được JPEG thì trả chuỗi rỗng", () => {
    giaCanvas("data:,");
    expect(chupKhungHinh(video(640, 480))).toBe("");
  });
});

describe("moCamera", () => {
  it("xin camera trước, không xin micro", async () => {
    const luong = {} as MediaStream;
    const getUserMedia = vi.fn(async () => luong);
    Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
    await expect(moCamera()).resolves.toBe(luong);
    expect(getUserMedia).toHaveBeenCalledWith(
      expect.objectContaining({ audio: false, video: expect.objectContaining({ facingMode: "user" }) }),
    );
  });

  it("không có navigator.mediaDevices thì từ chối ngay, không ném đồng bộ", async () => {
    Object.defineProperty(navigator, "mediaDevices", { value: undefined, configurable: true });
    const hua = moCamera();
    await expect(hua).rejects.toThrow();
  });

  it("getUserMedia ném đồng bộ thì cũng thành lời hứa bị từ chối", async () => {
    const getUserMedia = vi.fn(() => {
      throw new TypeError("cũ");
    });
    Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
    await expect(moCamera()).rejects.toThrow("cũ");
  });
});

describe("tatCamera", () => {
  it("dừng mọi track; không có luồng thì bỏ qua", () => {
    const stop = vi.fn();
    tatCamera({ getTracks: () => [{ stop }, { stop }] } as unknown as MediaStream);
    expect(stop).toHaveBeenCalledTimes(2);
    expect(() => tatCamera(null)).not.toThrow();
  });
});

function giaDoSang(muc: number) {
  const drawImage = vi.fn();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    drawImage,
    getImageData: (_x: number, _y: number, w: number, h: number) => {
      const data = new Uint8ClampedArray(w * h * 4);
      for (let i = 0; i < data.length; i += 4) data.set([muc, muc, muc, 255], i);
      return { data };
    },
  } as unknown as CanvasRenderingContext2D);
  return drawImage;
}

describe("khungHinhToi", () => {
  it("độ sáng trung bình vùng giữa dưới 40/255 là tối", () => {
    giaDoSang(39);
    expect(khungHinhToi(video(640, 480))).toBe(true);
  });

  it("từ 40 trở lên là đủ sáng", () => {
    giaDoSang(40);
    expect(khungHinhToi(video(640, 480))).toBe(false);
  });

  it("chỉ đo vùng giữa của khung vuông", () => {
    const drawImage = giaDoSang(200);
    const v = video(640, 480);
    khungHinhToi(v);
    expect(drawImage).toHaveBeenCalledWith(v, 200, 120, 240, 240, 0, 0, 32, 32);
  });

  it("không đọc được thì coi như không tối", () => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    expect(khungHinhToi(video(640, 480))).toBe(false);
  });
});

describe("loiCamera", () => {
  const loi = (name: string) => loiCamera(new DOMException("x", name), false);

  it("bị từ chối quyền: câu riêng cho trình duyệt và cho app", () => {
    expect(loi("NotAllowedError").ly).toBe("Bạn chưa cho phép dùng camera");
    expect(loi("NotAllowedError").cach).toMatch(/cạnh địa chỉ web/);
    expect(loiCamera(new DOMException("x", "NotAllowedError"), true).cach).toMatch(/Cài đặt của điện thoại/);
  });

  it("không có camera, camera đang bị dùng, còn lại", () => {
    expect(loi("NotFoundError").ly).toBe("Máy này không có camera");
    expect(loi("NotReadableError").ly).toBe("Camera đang được ứng dụng khác dùng");
    expect(loiCamera(new Error("lạ"), false).ly).toBe("Không mở được camera");
    expect(loiCamera(undefined, false).ly).toBe("Không mở được camera");
  });
});
