import { StrictMode, type ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";

const gia = vi.hoisted(() => ({ chup: vi.fn(), toi: vi.fn(), trongApp: false, napDoMat: vi.fn() }));
vi.mock("../shared/napDoMat", async (goc) => ({
  ...(await goc<typeof import("../shared/napDoMat")>()),
  napDoMat: gia.napDoMat,
}));
vi.mock("../shared/chupMat", async (goc) => ({
  ...(await goc<typeof import("../shared/chupMat")>()),
  chupKhungHinh: gia.chup,
  khungHinhToi: gia.toi,
}));
vi.mock("../../../../lib/appVo", () => ({ trongApp: () => gia.trongApp }));

import { ChupMatModal } from "./ChupMatModal";

type Props = ComponentProps<typeof ChupMatModal>;
const KHONG_ANH = "Bạn vẫn chấm công được, lượt này sẽ ghi là không có ảnh.";

function taoLuong() {
  const stop = vi.fn();
  return { stop, luong: { getTracks: () => [{ stop }] } as unknown as MediaStream };
}

function tuChoi(name: string) {
  const hua = Promise.reject(new DOMException("x", name));
  hua.catch(() => undefined);
  return hua;
}

/** Chờ các lời hứa đang treo chạy xong. */
const xaHet = () => act(async () => void (await vi.advanceTimersByTimeAsync(0)));
const troi = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

function raHinh() {
  const v = document.querySelector("video")!;
  Object.defineProperty(v, "videoWidth", { value: 640, configurable: true });
  Object.defineProperty(v, "videoHeight", { value: 480, configurable: true });
  fireEvent.loadedData(v);
}

function anPhai(an: boolean) {
  Object.defineProperty(document, "visibilityState", { value: an ? "hidden" : "visible", configurable: true });
  act(() => void document.dispatchEvent(new Event("visibilitychange")));
}

function datQuyen(state: "granted" | "prompt" | "denied" | null) {
  const trangThai = { state, onchange: null as null | (() => void) };
  Object.defineProperty(navigator, "permissions", {
    value: state === null ? undefined : { query: vi.fn(async () => trangThai) },
    configurable: true,
  });
  return trangThai;
}

function datMayAnh(getUserMedia: unknown) {
  Object.defineProperty(navigator, "mediaDevices", {
    value: getUserMedia ? { getUserMedia } : undefined,
    configurable: true,
  });
}

const nut = (ten: string) => screen.getByRole("button", { name: ten });
const coNut = (ten: string) => screen.queryByRole("button", { name: ten });
const coChu = (chu: string | RegExp) => screen.queryByText(chu) != null;

async function moMan(opts: Partial<Props> = {}) {
  const { stop, luong } = taoLuong();
  const onChamCong = vi.fn(opts.onChamCong ?? (async () => null));
  const onDong = vi.fn();
  const props: Props = {
    tieuDe: "Chấm vào",
    viTri: { chu: "Trong vùng Xưởng A", sac: "trong" },
    camera: opts.camera ?? Promise.resolve(luong),
    onDong,
    ...opts,
    onChamCong,
  };
  const man = render(<ChupMatModal {...props} />);
  await xaHet();
  return { stop, luong, onChamCong, onDong, man, props };
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(async () => undefined);
  let lan = 0;
  gia.chup.mockImplementation(() => `ANH${++lan}`);
  gia.toi.mockReturnValue(false);
  gia.trongApp = false;
  gia.napDoMat.mockResolvedValue(null); // mặc định: máy không dò được
  datQuyen("granted");
});

afterEach(() => {
  anPhai(false);
  vi.useRealTimers();
  vi.restoreAllMocks();
  gia.chup.mockReset();
  gia.toi.mockReset();
  datMayAnh(undefined);
  Reflect.deleteProperty(navigator, "vibrate");
});

describe("bố cục và chụp", () => {
  it("Đóng và tiêu đề ở trên, câu nhắc, dòng vị trí, nút Chụp; video đủ thuộc tính cho iPhone", async () => {
    const { man, props } = await moMan();
    const v = document.querySelector("video")!;
    expect(v.hasAttribute("playsinline")).toBe(true);
    expect(v.hasAttribute("autoplay")).toBe(true);
    expect(v.muted).toBe(true);
    expect(screen.getByRole("heading", { name: "Chấm vào" })).toBeInTheDocument();
    expect(coChu("Đưa mặt vào giữa khung")).toBe(true);
    expect(coChu("Trong vùng Xưởng A")).toBe(true);
    expect(nut("Đóng")).toBeEnabled();
    expect(nut("Chụp")).toBeDisabled();
    raHinh();
    expect(nut("Chụp")).toBeEnabled();
    man.rerender(<ChupMatModal {...props} viTri={{ chu: "Ngoài vùng, còn cách 35 m", sac: "ngoai" }} />);
    expect(coChu("Ngoài vùng, còn cách 35 m")).toBe(true);
  });

  it("không có gì tự chụp, tự gửi", async () => {
    const { onChamCong } = await moMan();
    raHinh();
    await troi(60_000);
    expect(gia.chup).not.toHaveBeenCalled();
    expect(onChamCong).not.toHaveBeenCalled();
    expect(nut("Chụp")).toBeInTheDocument();
  });

  it("bấm Chụp: nháy sáng khoảng 120 ms và rung nhẹ", async () => {
    const vibrate = vi.fn();
    Object.defineProperty(navigator, "vibrate", { value: vibrate, configurable: true });
    await moMan();
    raHinh();
    fireEvent.click(nut("Chụp"));
    expect(vibrate).toHaveBeenCalledTimes(1);
    expect(document.querySelector(".cm__nhay")).not.toBeNull();
    await troi(200);
    expect(document.querySelector(".cm__nhay")).toBeNull();
  });

  it("máy bật giảm chuyển động: không nháy, không rung", async () => {
    const vibrate = vi.fn();
    Object.defineProperty(navigator, "vibrate", { value: vibrate, configurable: true });
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    await moMan();
    raHinh();
    fireEvent.click(nut("Chụp"));
    expect(vibrate).not.toHaveBeenCalled();
    expect(document.querySelector(".cm__nhay")).toBeNull();
    vi.unstubAllGlobals();
  });

  it("ảnh tối thì nhắc, không chặn; ảnh sáng thì không nhắc", async () => {
    gia.toi.mockReturnValueOnce(true);
    await moMan();
    raHinh();
    fireEvent.click(nut("Chụp"));
    expect(coChu("Ảnh hơi tối, nên chụp lại")).toBe(true);
    expect(nut("Chấm công")).toBeEnabled();
    fireEvent.click(nut("Chụp lại"));
    expect(coChu("Ảnh hơi tối, nên chụp lại")).toBe(false);
    fireEvent.click(nut("Chụp"));
    expect(coChu("Ảnh hơi tối, nên chụp lại")).toBe(false);
  });
});

describe("gửi và kết quả", () => {
  it("Chụp, Chụp lại, Chụp, Chấm công: gửi đúng một lần ảnh cuối; đang gửi khoá mọi nút", async () => {
    let xong: (v: null) => void = () => undefined;
    const { onChamCong } = await moMan({ onChamCong: () => new Promise<null>((r) => (xong = r)) });
    raHinh();
    fireEvent.click(nut("Chụp"));
    expect(screen.getByRole("img", { name: "Ảnh vừa chụp" })).toHaveAttribute("src", "data:image/jpeg;base64,ANH1");
    fireEvent.click(nut("Chụp lại"));
    expect(screen.queryByRole("img")).toBeNull();
    fireEvent.click(nut("Chụp"));
    const cham = nut("Chấm công");
    fireEvent.click(cham);
    fireEvent.click(cham);
    expect(onChamCong).toHaveBeenCalledTimes(1);
    expect(onChamCong).toHaveBeenCalledWith("ANH2");
    expect(nut("Đang chấm…")).toBeDisabled();
    for (const b of screen.getAllByRole("button")) expect(b).toBeDisabled();
    await act(async () => xong(null));
  });

  it("gửi quá 4 giây thì nói mạng chậm", async () => {
    await moMan({ onChamCong: () => new Promise<never>(() => undefined) });
    raHinh();
    fireEvent.click(nut("Chụp"));
    fireEvent.click(nut("Chấm công"));
    await troi(3_900);
    expect(coChu("Mạng chậm, chờ chút")).toBe(false);
    await troi(200);
    expect(coChu("Mạng chậm, chờ chút")).toBe(true);
  });

  it("thành công: tick, giờ to, nơi chấm; tắt camera; tự đóng sau 2,5 giây", async () => {
    const { stop, onDong } = await moMan({
      onChamCong: async () => ({ chu: "Đã chấm vào", gio: "07:58", noi: "Xưởng A" }),
    });
    raHinh();
    fireEvent.click(nut("Chụp"));
    fireEvent.click(nut("Chấm công"));
    await xaHet();
    expect(screen.getByRole("status")).toHaveTextContent("07:58");
    expect(coChu("Đã chấm vào")).toBe(true);
    expect(coChu("Xưởng A")).toBe(true);
    expect(stop).toHaveBeenCalled();
    expect(coNut("Chấm công")).toBeNull();
    await troi(2_400);
    expect(onDong).not.toHaveBeenCalled();
    await troi(100);
    expect(onDong).toHaveBeenCalledTimes(1);
  });

  it("thành công: bấm Xong đóng ngay; nơi gọi vẽ lại không làm đếm lại giờ", async () => {
    const { onDong, man, props } = await moMan({
      onChamCong: async () => ({ chu: "Đã chấm ra", gio: "17:02", noi: null }),
    });
    raHinh();
    fireEvent.click(nut("Chụp"));
    fireEvent.click(nut("Chấm công"));
    await xaHet();
    await troi(2_000);
    const dongMoi = vi.fn();
    man.rerender(<ChupMatModal {...props} onDong={dongMoi} />);
    await troi(500);
    expect(dongMoi).toHaveBeenCalledTimes(1);
    fireEvent.click(nut("Xong"));
    expect(dongMoi).toHaveBeenCalledTimes(2);
    expect(onDong).not.toHaveBeenCalled();
  });

  it("không thành công (nơi gọi tự đóng) thì không hiện tick", async () => {
    await moMan({ onChamCong: async () => null });
    raHinh();
    fireEvent.click(nut("Chụp"));
    fireEvent.click(nut("Chấm công"));
    await xaHet();
    expect(coNut("Xong")).toBeNull();
    expect(screen.queryByRole("status", { name: "Kết quả chấm công" })).toBeNull();
  });

  it("gửi lỗi mạng: giữ ảnh, báo lỗi, bấm Chấm công lại được", async () => {
    let lan = 0;
    const { onChamCong } = await moMan({
      onChamCong: async () => {
        if (++lan === 1) throw new Error("Mất kết nối. Kiểm tra mạng rồi thử lại.");
        return null;
      },
    });
    raHinh();
    fireEvent.click(nut("Chụp"));
    fireEvent.click(nut("Chấm công"));
    await xaHet();
    expect(screen.getByRole("alert")).toHaveTextContent("Mất kết nối");
    expect(screen.getByRole("img", { name: "Ảnh vừa chụp" })).toHaveAttribute("src", "data:image/jpeg;base64,ANH1");
    fireEvent.click(nut("Chấm công"));
    await xaHet();
    expect(onChamCong).toHaveBeenCalledTimes(2);
    expect(onChamCong.mock.calls[1]).toEqual(["ANH1"]);
  });
});

describe("đóng và tắt camera", () => {
  it("Đóng giữa chừng: không gửi, tắt camera", async () => {
    const { onChamCong, onDong, stop } = await moMan();
    raHinh();
    fireEvent.click(nut("Chụp"));
    fireEvent.click(nut("Đóng"));
    expect(onDong).toHaveBeenCalledTimes(1);
    expect(stop).toHaveBeenCalled();
    expect(onChamCong).not.toHaveBeenCalled();
  });

  it("rời màn (gỡ component) thì tắt camera, kể cả khi camera tới muộn", async () => {
    const { stop, luong } = taoLuong();
    let tra: (s: MediaStream) => void = () => undefined;
    const { man } = await moMan({ camera: new Promise<MediaStream>((r) => (tra = r)) });
    man.unmount();
    await xaHet();
    await act(async () => tra(luong));
    expect(stop).toHaveBeenCalled();
  });

  it("StrictMode gắn hai lần không tắt nhầm camera đang dùng", async () => {
    const { stop, luong } = taoLuong();
    render(
      <StrictMode>
        <ChupMatModal
          tieuDe="Chấm ra"
          viTri={{ chu: "Đang tìm vị trí…", sac: "cho" }}
          camera={Promise.resolve(luong)}
          onChamCong={async () => null}
          onDong={() => undefined}
        />
      </StrictMode>,
    );
    await xaHet();
    raHinh();
    expect(stop).not.toHaveBeenCalled();
    expect(nut("Chụp")).toBeEnabled();
  });

  it("ẩn trang khi đang xem camera: tắt camera và đóng màn", async () => {
    const { stop, onDong } = await moMan();
    raHinh();
    anPhai(true);
    expect(stop).toHaveBeenCalled();
    expect(onDong).toHaveBeenCalledTimes(1);
  });

  it("ẩn trang lúc camera còn đang mở (hộp xin quyền): không đóng màn", async () => {
    const { onDong } = await moMan({ camera: new Promise<MediaStream>(() => undefined) });
    anPhai(true);
    expect(onDong).not.toHaveBeenCalled();
  });

  it("ẩn trang khi đã chụp: tắt camera, giữ ảnh; Chụp lại mở camera mới ngay trong lần bấm", async () => {
    const { stop, onDong } = await moMan();
    raHinh();
    fireEvent.click(nut("Chụp"));
    anPhai(true);
    expect(stop).toHaveBeenCalled();
    expect(onDong).not.toHaveBeenCalled();
    anPhai(false);
    const moi = taoLuong();
    const getUserMedia = vi.fn(async () => moi.luong);
    datMayAnh(getUserMedia);
    fireEvent.click(nut("Chụp lại"));
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    await xaHet();
    raHinh();
    expect(nut("Chụp")).toBeEnabled();
    expect(moi.stop).not.toHaveBeenCalled();
  });
});

describe("không mở được camera", () => {
  it.each([
    ["NotAllowedError", "Bạn chưa cho phép dùng camera", /cạnh địa chỉ web/],
    ["NotFoundError", "Máy này không có camera", /bên dưới/],
    ["NotReadableError", "Camera đang được ứng dụng khác dùng", /Tắt ứng dụng đó/],
  ])("%s: nói đúng lý do và cách sửa, có hai nút", async (name, ly, cach) => {
    await moMan({ camera: tuChoi(name) });
    expect(coChu(ly)).toBe(true);
    expect(coChu(cach)).toBe(true);
    expect(coChu(KHONG_ANH)).toBe(true);
    expect(coNut("Chụp")).toBeNull();
    expect(nut("Đóng")).toBeEnabled();
    expect(nut("Thử lại camera")).toBeEnabled();
    expect(nut("Chấm công không ảnh")).toBeEnabled();
  });

  it("trong app: chỉ chỗ bật lại trong Cài đặt của điện thoại", async () => {
    gia.trongApp = true;
    await moMan({ camera: tuChoi("NotAllowedError") });
    expect(coChu(/Cài đặt của điện thoại/)).toBe(true);
  });

  it("Chấm công không ảnh gửi ảnh rỗng", async () => {
    const { onChamCong } = await moMan({ camera: tuChoi("NotAllowedError") });
    fireEvent.click(nut("Chấm công không ảnh"));
    await xaHet();
    expect(onChamCong).toHaveBeenCalledTimes(1);
    expect(onChamCong).toHaveBeenCalledWith(null);
  });

  it("Thử lại camera mở lại ngay trong lần bấm", async () => {
    await moMan({ camera: tuChoi("NotReadableError") });
    const moi = taoLuong();
    const getUserMedia = vi.fn(async () => moi.luong);
    datMayAnh(getUserMedia);
    fireEvent.click(nut("Thử lại camera"));
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    await xaHet();
    raHinh();
    expect(nut("Chụp")).toBeEnabled();
    expect(coChu("Camera đang được ứng dụng khác dùng")).toBe(false);
  });

  it("đã cho quyền mà camera không trả lời 10 giây: không mở được; tới muộn thì tắt", async () => {
    const { stop, luong } = taoLuong();
    let tra: (s: MediaStream) => void = () => undefined;
    await moMan({ camera: new Promise<MediaStream>((r) => (tra = r)) });
    await troi(9_000);
    expect(coNut("Chấm công không ảnh")).toBeNull();
    await troi(1_000);
    expect(coChu("Không mở được camera")).toBe(true);
    await act(async () => tra(luong));
    expect(stop).toHaveBeenCalled();
    expect(nut("Chấm công không ảnh")).toBeEnabled();
  });

  it("máy đang hỏi quyền: nhắc bấm Cho phép, chưa tính 10 giây; cho rồi mới tính", async () => {
    const quyen = datQuyen("prompt");
    await moMan({ camera: new Promise<MediaStream>(() => undefined) });
    expect(coChu("Bấm Cho phép để mở camera")).toBe(true);
    await troi(20_000);
    expect(coNut("Chấm công không ảnh")).toBeNull();
    quyen.state = "granted";
    act(() => quyen.onchange?.());
    await troi(9_000);
    expect(coNut("Chấm công không ảnh")).toBeNull();
    await troi(1_000);
    expect(nut("Chấm công không ảnh")).toBeEnabled();
  });

  it("không hỏi được trạng thái quyền: chờ 30 giây", async () => {
    datQuyen(null);
    await moMan({ camera: new Promise<MediaStream>(() => undefined) });
    await troi(2_000);
    expect(coChu("Bấm Cho phép để mở camera")).toBe(true);
    await troi(27_000);
    expect(coNut("Chấm công không ảnh")).toBeNull();
    await troi(1_000);
    expect(nut("Chấm công không ảnh")).toBeEnabled();
  });

  it("mở được luồng nhưng không ra hình trong 10 giây: cũng coi là không mở được", async () => {
    const { stop } = await moMan();
    await troi(10_000);
    expect(coChu("Không mở được camera")).toBe(true);
    expect(stop).toHaveBeenCalled();
  });
});

/** Bộ dò giả: trả lần lượt các trạng thái, hết thì lặp cái cuối. */
function doGia(...ket: Array<string | null>) {
  let i = 0;
  const do_ = vi.fn(async () => ket[Math.min(i++, ket.length - 1)]);
  gia.napDoMat.mockResolvedValue({ do: do_, daTat: false });
  return do_;
}

const khung = () => document.querySelector(".cm__khung")!;

async function moVaRaHinh(opts: Partial<Props> = {}) {
  const man = await moMan(opts);
  raHinh();
  await xaHet();
  return man;
}

async function bamChup() {
  fireEvent.click(nut("Chụp"));
  await xaHet();
}

describe("dò mặt trên máy: chỉ nhắc", () => {
  it.each([
    ["nho", "Lại gần hơn"],
    ["toi", "Tối quá, ra chỗ sáng hơn"],
    ["mo", "Giữ yên máy"],
    ["dat", "Đã rõ mặt"],
    ["khong_thay", "Đưa mặt vào giữa khung"],
  ])("%s thì ghi %s", async (trangThai, chu) => {
    doGia(trangThai);
    await moVaRaHinh();
    await troi(600);
    expect(coChu(chu)).toBe(true);
    expect(khung().classList.contains("cm__khung--tot")).toBe(trangThai === "dat");
  });

  it("một lượt lẻ không làm chữ nháy", async () => {
    doGia("dat", "dat", "mo", "dat");
    await moVaRaHinh();
    await troi(260);
    expect(coChu("Đã rõ mặt")).toBe(true);
    await troi(250);
    expect(coChu("Đã rõ mặt")).toBe(true);
    expect(coChu("Giữ yên máy")).toBe(false);
  });

  it("khoảng 4 lượt một giây, chụp rồi thì dừng; Chụp lại thì dò tiếp", async () => {
    const do_ = doGia("dat");
    await moVaRaHinh();
    await troi(1000);
    expect(do_.mock.calls.length).toBeGreaterThanOrEqual(4);
    expect(do_.mock.calls.length).toBeLessThanOrEqual(5);
    await bamChup();
    const truoc = do_.mock.calls.length;
    await troi(2000);
    expect(do_.mock.calls.length).toBe(truoc);
    fireEvent.click(nut("Chụp lại"));
    await troi(500);
    expect(do_.mock.calls.length).toBeGreaterThan(truoc);
  });

  it("lượt trước chưa xong thì không gọi chồng", async () => {
    const do_ = vi.fn(() => new Promise<string>(() => undefined));
    gia.napDoMat.mockResolvedValue({ do: do_, daTat: false });
    await moVaRaHinh();
    await troi(3000);
    expect(do_).toHaveBeenCalledTimes(1);
  });

  it("đóng màn thì dừng dò", async () => {
    const do_ = doGia("dat");
    const { man } = await moVaRaHinh();
    man.unmount();
    const truoc = do_.mock.calls.length;
    await troi(2000);
    expect(do_.mock.calls.length).toBe(truoc);
  });

  it("nạp lỗi thì màn chụp như cũ, vẫn chụp được", async () => {
    gia.napDoMat.mockResolvedValue(null);
    await moVaRaHinh();
    await troi(1000);
    expect(coChu("Đưa mặt vào giữa khung")).toBe(true);
    await bamChup();
    expect(khung().classList.contains("cm__khung--tot")).toBe(true);
  });

  it("bộ dò tự tắt giữa chừng thì về câu mặc định và không gọi nữa", async () => {
    const do_ = doGia("dat", "dat", null);
    await moVaRaHinh();
    await troi(2000);
    expect(coChu("Đưa mặt vào giữa khung")).toBe(true);
    expect(do_).toHaveBeenCalledTimes(3);
  });

  it("nút Chụp không chờ bộ dò", async () => {
    gia.napDoMat.mockReturnValue(new Promise(() => undefined));
    await moVaRaHinh();
    expect(nut("Chụp")).toBeEnabled();
  });
});

describe("so ảnh vừa chụp với khuôn mặt đã đăng ký", () => {
  const tra = (kq: unknown) => vi.fn(async () => kq) as unknown as NonNullable<Props["onSoMat"]>;

  it.each([
    ["dung", "Đúng là bạn", "tot"],
    ["chua_khop", "Chưa khớp khuôn mặt đã đăng ký", "canh"],
    ["khong_ro", "Chưa thấy rõ mặt, nên chụp lại", "canh"],
    ["chua_co_mau", "Ảnh này sẽ là khuôn mặt đăng ký của bạn", "tot"],
  ])("%s", async (kq, chu, sac) => {
    gia.toi.mockReturnValue(true);
    const onSoMat = tra(kq);
    await moVaRaHinh({ onSoMat });
    await bamChup();
    expect(onSoMat).toHaveBeenCalledWith("ANH1", expect.any(AbortSignal));
    expect(coChu(chu)).toBe(true);
    expect(khung().classList.contains(`cm__khung--${sac}`)).toBe(true);
    expect(coChu("Ảnh hơi tối, nên chụp lại")).toBe(false);
  });

  it("nút Chấm công bấm được ngay khi chưa có kết quả", async () => {
    const onSoMat = vi.fn(() => new Promise<never>(() => undefined));
    const { onChamCong } = await moVaRaHinh({ onSoMat });
    await bamChup();
    expect(nut("Chấm công")).toBeEnabled();
    fireEvent.click(nut("Chấm công"));
    await xaHet();
    expect(onChamCong).toHaveBeenCalledWith("ANH1");
  });

  it("null: không hiện gì thêm, ảnh tối thì mới nhắc", async () => {
    gia.toi.mockReturnValue(true);
    await moVaRaHinh({ onSoMat: tra(null) });
    await bamChup();
    expect(coChu("Đưa mặt vào giữa khung")).toBe(true);
    expect(coChu("Ảnh hơi tối, nên chụp lại")).toBe(true);
  });

  it("quá 1,5 giây thì huỷ; kết quả tới muộn bị bỏ", async () => {
    let tinHieu: AbortSignal | undefined;
    let traMuon: (v: "dung") => void = () => undefined;
    const onSoMat = vi.fn((_a: string, s: AbortSignal) => {
      tinHieu = s;
      return new Promise<"dung">((ok) => (traMuon = ok));
    });
    gia.toi.mockReturnValue(true);
    await moVaRaHinh({ onSoMat });
    await bamChup();
    // Đang so thì chưa nhắc tối, khỏi hiện rồi mất.
    expect(coChu("Ảnh hơi tối, nên chụp lại")).toBe(false);
    await troi(1500);
    expect(tinHieu!.aborted).toBe(true);
    expect(coChu("Ảnh hơi tối, nên chụp lại")).toBe(true);
    traMuon("dung");
    await xaHet();
    expect(coChu("Đúng là bạn")).toBe(false);
  });

  it("lỗi gọi máy chủ thì im lặng", async () => {
    const onSoMat = vi.fn(async () => {
      throw new Error("500");
    });
    await moVaRaHinh({ onSoMat });
    await bamChup();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(coChu("Đưa mặt vào giữa khung")).toBe(true);
  });

  it.each(["Chụp lại", "Đóng"])("%s thì huỷ lời gọi đang chờ", async (ten) => {
    let tinHieu: AbortSignal | undefined;
    const onSoMat = vi.fn((_a: string, s: AbortSignal) => {
      tinHieu = s;
      return new Promise<never>(() => undefined);
    });
    await moVaRaHinh({ onSoMat });
    await bamChup();
    fireEvent.click(nut(ten));
    expect(tinHieu!.aborted).toBe(true);
  });

  it("chụp lại thì kết quả cũ biến mất, ảnh mới được so lại", async () => {
    const onSoMat = vi.fn().mockResolvedValueOnce("chua_khop").mockResolvedValue("dung");
    await moVaRaHinh({ onSoMat });
    await bamChup();
    fireEvent.click(nut("Chụp lại"));
    expect(coChu("Chưa khớp khuôn mặt đã đăng ký")).toBe(false);
    await bamChup();
    expect(onSoMat.mock.calls[1][0]).toBe("ANH2");
    expect(coChu("Đúng là bạn")).toBe(true);
  });

  it("tháo màn thì huỷ lời gọi", async () => {
    let tinHieu: AbortSignal | undefined;
    const onSoMat = vi.fn((_a: string, s: AbortSignal) => {
      tinHieu = s;
      return new Promise<never>(() => undefined);
    });
    const { man } = await moVaRaHinh({ onSoMat });
    await bamChup();
    man.unmount();
    await xaHet();
    expect(tinHieu!.aborted).toBe(true);
  });
});
