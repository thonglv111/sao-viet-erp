import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const gia = vi.hoisted(() => ({
  preview: vi.fn(),
  check: vi.fn(),
  viTriApp: vi.fn(),
  myStatus: vi.fn(),
  moCamera: vi.fn(),
  chup: vi.fn(),
  tatCamera: vi.fn(),
  batAnh: false,
  napDoMat: vi.fn(),
  soMat: vi.fn(),
}));
vi.mock("../shared/napDoMat", async (goc) => ({
  ...(await goc<typeof import("../shared/napDoMat")>()),
  napDoMat: gia.napDoMat,
}));

vi.mock("../../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../../api/client")>()),
  api: {
    attendance: {
      myStatus: gia.myStatus,
      myLogs: vi.fn(async () => ({ items: [] })),
      preview: gia.preview,
      check: gia.check,
      soMat: gia.soMat,
    },
  },
}));
vi.mock("../../../../lib/appVo", () => ({
  trongApp: () => true,
  appDangBat: () => true,
  viTriApp: gia.viTriApp,
}));
vi.mock("../../../../lib/vanTayMay", () => ({ vanTayMay: vi.fn(async () => null) }));
// `tat(x)` = phân hệ x đang TẮT. Chỉ cờ `khuon_mat` đổi theo từng bài.
vi.mock("../../../../auth/permissions", () => ({
  useTat: () => (ten: string) => (ten === "khuon_mat" ? !gia.batAnh : true),
}));
vi.mock("../shared/chupMat", async (goc) => ({
  ...(await goc<typeof import("../shared/chupMat")>()),
  khungHinhToi: () => false,
  moCamera: gia.moCamera,
  chupKhungHinh: gia.chup,
  tatCamera: gia.tatCamera,
}));

import { ApiError } from "../../../../api/client";
import { MyCheckIn } from "./MyCheckInTab";

const trangThai = (next_action: "in" | "out") => ({
  has_employee: true,
  employee_name: "Nguyễn Thử",
  next_action,
  can_check: true,
  check_block_reason: null,
  last_check: null,
  locations_configured: true,
  shift: null,
  today: null,
});

// Bộ dò vị trí sống ngoài component nên mẫu nhớ còn qua bài sau: mỗi bài đẩy đồng hồ đi thật xa.
let gio = Date.now();
let lechGio = 0;

beforeEach(() => {
  gio += 3_600_000;
  lechGio = 0;
  vi.spyOn(Date, "now").mockImplementation(() => gio + lechGio);
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(async () => undefined);
  gia.batAnh = false;
  gia.napDoMat.mockResolvedValue(null);
  gia.soMat.mockResolvedValue({ ket_qua: null });
  gia.myStatus.mockImplementation(async () => trangThai("in"));
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.resetAllMocks();
});

describe("chấm công trong app: một lượt dò", () => {
  it("bấm lúc đang dò thì chờ rồi tự chấm; vị trí giả vẫn gửi cờ và bị từ chối", async () => {
    let traViTri: (v: unknown) => void = () => undefined;
    gia.viTriApp.mockImplementation(() => new Promise((xong) => (traViTri = xong)));
    gia.check.mockRejectedValue(new ApiError("Điện thoại đang dùng vị trí giả.", 400));

    render(<MyCheckIn token="t" canDatDiem={false} coQuyenGhi />);
    await waitFor(() => expect(gia.viTriApp).toHaveBeenCalledTimes(1));
    const nut = screen.getByRole("button", { name: /CHẤM VÀO/ });
    expect(nut).toBeEnabled();
    fireEvent.click(nut);
    expect(await screen.findByText("Đang chấm…")).toBeInTheDocument();
    expect(gia.check).not.toHaveBeenCalled();

    traViTri({ latitude: 10.7769, longitude: 106.7009, accuracy: 30, gpsGia: true });

    await waitFor(() => expect(gia.check).toHaveBeenCalledTimes(1));
    expect(gia.check.mock.calls[0][6]).toEqual({ gpsGia: true });
    expect(await screen.findByText(/vị trí giả/)).toBeInTheDocument();
    expect(gia.viTriApp).toHaveBeenCalledTimes(1);
    expect(gia.preview).not.toHaveBeenCalled();
  });
});

const viTri = (latitude = 10.7769) => ({ latitude, longitude: 106.7009, accuracy: 30, gpsGia: false });
// 00:58 giờ quốc tế = 07:58 giờ Việt Nam.
const THANH_CONG = {
  success: true,
  within_range: true,
  check_type: "in",
  ot_mode: false,
  message: "Chấm vào thành công tại Xưởng thử.",
  nearest_location: { name: "Xưởng thử" },
  log: { checked_at: "2026-12-08T00:58:00" },
};

/** Dựng màn, đợi lượt dò đầu xong. */
async function moMan() {
  gia.viTriApp.mockImplementation(async () => viTri());
  gia.preview.mockResolvedValue({ within_range: true, nearest_name: "Xưởng thử", radius_m: 150, distance_m: 10, meters_out: 0 });
  render(<MyCheckIn token="t" canDatDiem={false} coQuyenGhi />);
  await screen.findByText("Trong vùng");
}

const bam = (ten: string | RegExp) => fireEvent.click(screen.getByRole("button", { name: ten }));
const manChup = () => screen.queryByRole("dialog");

function raHinh() {
  const v = document.querySelector("video")!;
  Object.defineProperty(v, "videoWidth", { value: 640, configurable: true });
  fireEvent.loadedData(v);
}

async function chupAnh() {
  await waitFor(() => expect(gia.moCamera).toHaveBeenCalled());
  raHinh();
  bam("Chụp");
}

describe("cờ khuon_mat tắt: y như cũ", () => {
  it("CHẤM VÀO gọi API ngay, không mở camera", async () => {
    gia.check.mockResolvedValue(THANH_CONG);
    await moMan();
    bam(/CHẤM VÀO/);
    await waitFor(() => expect(gia.check).toHaveBeenCalledTimes(1));
    expect(gia.check.mock.calls[0][6]).toStrictEqual({ gpsGia: false });
    expect(gia.moCamera).not.toHaveBeenCalled();
  });

  it("không nạp bộ dò mặt, không so mặt", async () => {
    await moMan();
    await new Promise((xong) => setTimeout(xong, 1800));
    expect(gia.napDoMat).not.toHaveBeenCalled();
    expect(gia.soMat).not.toHaveBeenCalled();
  });

  it("CHẤM RA vẫn hỏi Xác nhận kết thúc ca", async () => {
    gia.myStatus.mockImplementation(async () => trangThai("out"));
    await moMan();
    bam(/CHẤM RA/);
    expect(screen.getByText("Xác nhận kết thúc ca")).toBeInTheDocument();
    expect(gia.check).not.toHaveBeenCalled();
    expect(gia.moCamera).not.toHaveBeenCalled();
  });
});

describe("cờ khuon_mat bật: chấm công kèm ảnh", () => {
  beforeEach(() => {
    gia.batAnh = true;
    gia.moCamera.mockImplementation(async () => ({ getTracks: () => [] }));
    let lan = 0;
    gia.chup.mockImplementation(() => `ANH${++lan}`);
  });

  it("bấm CHẤM VÀO chỉ mở camera, chưa gọi API", async () => {
    await moMan();
    bam(/CHẤM VÀO/);
    expect(gia.moCamera).toHaveBeenCalledTimes(1); // gọi ngay trong lần bấm
    expect(manChup()).toBeInTheDocument();
    expect(gia.check).not.toHaveBeenCalled();
  });

  it("Chụp, Chụp lại, Chụp, Chấm công: một lượt kèm ảnh cuối, màn chụp hiện giờ máy chủ", async () => {
    gia.check.mockResolvedValue(THANH_CONG);
    await moMan();
    bam(/CHẤM VÀO/);
    await chupAnh();
    bam("Chụp lại");
    bam("Chụp");
    bam("Chấm công");
    const xong = await screen.findByRole("status", { name: "Kết quả chấm công" });
    expect(xong).toHaveTextContent("07:58");
    expect(xong).toHaveTextContent("Đã chấm vào");
    expect(xong).toHaveTextContent("Xưởng thử");
    expect(gia.check).toHaveBeenCalledTimes(1);
    expect(gia.check.mock.calls[0][5]).toBe("in");
    expect(gia.check.mock.calls[0][6]).toStrictEqual({ gpsGia: false, anh: "ANH2" });
    expect(gia.viTriApp).toHaveBeenCalledTimes(1); // mẫu còn mới thì dùng lại
    bam("Xong");
    expect(manChup()).toBeNull();
    // Màn chấm công không lặp lại bằng một băng khác.
    expect(screen.queryByText(THANH_CONG.message)).toBeNull();
  });

  it("CHẤM RA bỏ hộp xác nhận, mở thẳng camera, gửi chiều ra", async () => {
    gia.myStatus.mockImplementation(async () => trangThai("out"));
    gia.check.mockResolvedValue(THANH_CONG);
    await moMan();
    bam(/CHẤM RA/);
    expect(screen.queryByText("Xác nhận kết thúc ca")).toBeNull();
    expect(screen.getByRole("dialog", { name: "Chấm ra" })).toBeInTheDocument();
    await chupAnh();
    bam("Chấm công");
    await waitFor(() => expect(gia.check).toHaveBeenCalledTimes(1));
    expect(gia.check.mock.calls[0][5]).toBe("out");
  });

  it("Đóng giữa chừng: không gọi API, camera tắt", async () => {
    await moMan();
    bam(/CHẤM VÀO/);
    await chupAnh();
    bam("Đóng");
    expect(manChup()).toBeNull();
    expect(gia.check).not.toHaveBeenCalled();
    await waitFor(() => expect(gia.tatCamera).toHaveBeenCalled());
  });

  it("camera bị từ chối: Chấm công không ảnh gửi lượt không có trường anh", async () => {
    gia.moCamera.mockImplementation(() => {
      const hua = Promise.reject(new Error("NotAllowedError"));
      hua.catch(() => undefined);
      return hua;
    });
    gia.check.mockResolvedValue(THANH_CONG);
    await moMan();
    bam(/CHẤM VÀO/);
    fireEvent.click(await screen.findByRole("button", { name: "Chấm công không ảnh" }));
    await waitFor(() => expect(gia.check).toHaveBeenCalledTimes(1));
    expect(gia.check.mock.calls[0][6]).toStrictEqual({ gpsGia: false });
    fireEvent.click(await screen.findByRole("button", { name: "Xong" }));
    expect(manChup()).toBeNull();
  });

  it("lỗi mạng giữ ảnh; bấm lại gửi đúng chiều lúc mở camera", async () => {
    gia.check
      .mockRejectedValueOnce(new ApiError("Mất kết nối máy chủ.", 0))
      .mockResolvedValue(THANH_CONG);
    await moMan();
    // Lượt đầu thật ra đã ghi: trạng thái nạp lại đã sang "ra".
    gia.myStatus.mockImplementation(async () => trangThai("out"));
    gia.myStatus.mockImplementationOnce(async () => trangThai("out"));
    bam(/CHẤM VÀO/);
    await chupAnh();
    bam("Chấm công");
    expect(await screen.findByRole("alert")).toHaveTextContent("Mất kết nối");
    expect(screen.getByRole("img", { name: "Ảnh vừa chụp" })).toBeInTheDocument();
    await screen.findByRole("button", { name: /CHẤM RA/ });
    bam("Chấm công");
    await waitFor(() => expect(gia.check).toHaveBeenCalledTimes(2));
    expect(gia.check.mock.calls[1][5]).toBe("in");
    expect(gia.check.mock.calls[1][6]).toStrictEqual({ gpsGia: false, anh: "ANH1" });
    expect(await screen.findByRole("status", { name: "Kết quả chấm công" })).toBeInTheDocument();
  });

  it("máy chủ từ chối (sai giờ…): đóng camera, báo như màn hiện nay", async () => {
    gia.check.mockRejectedValue(new ApiError("Chưa đến giờ chấm công.", 400));
    await moMan();
    bam(/CHẤM VÀO/);
    await chupAnh();
    bam("Chấm công");
    expect(await screen.findByText("Chưa đến giờ chấm công.")).toBeInTheDocument();
    expect(manChup()).toBeNull();
  });

  it("ngoài vùng và máy chờ duyệt: đóng camera", async () => {
    gia.check.mockResolvedValue({ success: false, within_range: false, message: "Ngoài phạm vi.", log: null });
    await moMan();
    bam(/CHẤM VÀO/);
    await chupAnh();
    bam("Chấm công");
    expect(await screen.findByText("Ngoài phạm vi.")).toBeInTheDocument();
    expect(manChup()).toBeNull();

    gia.check.mockResolvedValue({ ...THANH_CONG, success: false, may_cho_duyet: true, message: "Máy đang chờ duyệt." });
    await waitFor(() => expect(screen.getByRole("button", { name: /CHẤM VÀO/ })).toBeEnabled());
    bam(/CHẤM VÀO/);
    await chupAnh();
    bam("Chấm công");
    await waitFor(() => expect(gia.check).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(manChup()).toBeNull());
    expect(screen.queryByRole("status", { name: "Kết quả chấm công" })).toBeNull(); // bị giữ thì không có tick
  });

  it("màn đã yên thì nạp sẵn bộ dò mặt", async () => {
    await moMan();
    await waitFor(() => expect(gia.napDoMat).toHaveBeenCalled(), { timeout: 4000 });
  });

  it("chụp xong thì so với khuôn mặt của chính mình", async () => {
    gia.soMat.mockResolvedValue({ ket_qua: "dung" });
    await moMan();
    bam(/CHẤM VÀO/);
    await chupAnh();
    expect(await screen.findByText("Đúng là bạn")).toBeInTheDocument();
    expect(gia.soMat).toHaveBeenCalledWith("t", "ANH1", expect.any(AbortSignal));
    expect(gia.check).not.toHaveBeenCalled();
  });

  it("màn chụp nói trước đang ở trong vùng nào, không dò thêm", async () => {
    await moMan();
    bam(/CHẤM VÀO/);
    expect(manChup()).toHaveTextContent("Trong vùng Xưởng thử");
    expect(gia.viTriApp).toHaveBeenCalledTimes(1);
  });

  it("mẫu đã cũ: ghi đang tìm vị trí rồi đổi sang còn cách bao xa", async () => {
    await moMan();
    let tra: (v: unknown) => void = () => undefined;
    gia.viTriApp.mockImplementation(() => new Promise((xong) => (tra = xong)));
    gia.preview.mockResolvedValue({ within_range: false, radius_m: 150, distance_m: 185, meters_out: 35 });
    lechGio = 31_000;
    bam(/CHẤM VÀO/);
    expect(manChup()).toHaveTextContent("Đang tìm vị trí…");
    tra(viTri(10.5));
    await waitFor(() => expect(manChup()).toHaveTextContent("Ngoài vùng, còn cách 35 m"));
    expect(gia.viTriApp).toHaveBeenCalledTimes(2);
  });

  it("đứng ở màn camera quá 30 giây thì dò lại, không gửi vị trí cũ", async () => {
    gia.check.mockResolvedValue(THANH_CONG);
    await moMan();
    bam(/CHẤM VÀO/);
    await chupAnh();
    gia.viTriApp.mockImplementation(async () => viTri(10.5));
    lechGio = 31_000;
    bam("Chấm công");
    await waitFor(() => expect(gia.check).toHaveBeenCalledTimes(1));
    expect(gia.check.mock.calls[0][1]).toBe(10.5);
  });

  it("đã biết ngoài vùng thì khoá nút, không mở camera", async () => {
    gia.viTriApp.mockImplementation(async () => viTri());
    gia.preview.mockResolvedValue({ within_range: false, radius_m: 150, distance_m: 900, meters_out: 750 });
    render(<MyCheckIn token="t" canDatDiem={false} coQuyenGhi />);
    await screen.findByText("Ngoài vùng");
    bam(/CHẤM VÀO/);
    expect(gia.moCamera).not.toHaveBeenCalled();
    expect(manChup()).toBeNull();
  });
});

describe("màn Chấm công của tôi: mỗi thông tin một lần", () => {
  const ca = { name: "Ca Hành Chính", start_time: "07:30", end_time: "16:30" };
  const homNay = (them: object) => ({ first_in: null, last_out: null, cong: 0, reason: null, ...them });
  const luot = (checked_at: string) => ({ check_type: "in", checked_at });

  it("ca làm chỉ ghi một chỗ", async () => {
    gia.myStatus.mockImplementation(async () => ({ ...trangThai("in"), shift: ca }));
    await moMan();
    expect(screen.getAllByText(/07:30/)).toHaveLength(1);
  });

  it("lượt gần nhất đã nằm ở ô Vào đầu thì không nhắc lại", async () => {
    const iso = new Date(gio - 60_000).toISOString();
    const hhmm = new Date(iso).toLocaleTimeString("vi-VN", {
      timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hour12: false,
    });
    gia.myStatus.mockImplementation(async () => ({
      ...trangThai("out"), last_check: luot(iso), today: homNay({ first_in: hhmm }),
    }));
    await moMan();
    expect(screen.queryByText(/Lần gần nhất/)).toBeNull();
  });

  it("lượt gần nhất là của hôm trước thì vẫn nói", async () => {
    gia.myStatus.mockImplementation(async () => ({
      ...trangThai("in"), last_check: luot(new Date(gio - 40 * 3_600_000).toISOString()), today: homNay({}),
    }));
    await moMan();
    expect(screen.getByText(/Lần gần nhất/)).toBeInTheDocument();
  });

  it("nút bị khoá thì lý do nằm ngay dưới nút", async () => {
    gia.myStatus.mockImplementation(async () => ({
      ...trangThai("in"), can_check: false, check_block_reason: "Chưa đến giờ chấm vào.",
    }));
    gia.viTriApp.mockImplementation(async () => viTri());
    render(<MyCheckIn token="t" canDatDiem={false} coQuyenGhi />);
    const lyDo = await screen.findByText("Chưa đến giờ chấm vào.");
    const nut = screen.getByRole("button", { name: /CHƯA ĐẾN GIỜ CHẤM/ });
    const khoi = nut.parentElement!;
    expect(khoi.nextElementSibling).toContainElement(lyDo);
  });
});
