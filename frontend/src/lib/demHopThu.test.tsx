import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { hopThuApi } from "../api/hopThu";
import { datDangDuyet } from "./duyetDaTru";
import { nhacHopThu, useDemHopThu } from "./demHopThu";

vi.mock("../api/hopThu", () => ({ hopThuApi: { dem: vi.fn() } }));
// Cờ ẩn phân việc: các ca cũ chạy khi phân việc còn hiện, ca cuối chạy khi ẩn.
const co = vi.hoisted(() => ({ an: false }));
vi.mock("../components/phan-viec/anPhanViec", () => ({ get AN_KHAI_PHAN_VIEC() { return co.an; } }));

const dem = vi.mocked(hopThuApi.dem);
const so = (them: object = {}) => ({
  total: 4, unread: 4, pending: 2, overdue: 0, unreadTasks: ["7"], mine: 1, unclaimed: 3, coDuyet: true, ...them,
});

describe("số cạnh Công việc", () => {
  beforeEach(() => {
    co.an = false;
    dem.mockReset();
    dem.mockResolvedValue(so());
    datDangDuyet(new Set());
  });

  it("cộng việc của tôi, việc chưa ai nhận và đơn chờ tôi duyệt; một sự kiện chỉ hỏi một lượt", async () => {
    const { result } = renderHook(() => useDemHopThu("nguoi-1"));
    await waitFor(() => expect(result.current?.congViec).toBe(6));
    expect(result.current?.total).toBe(4);
    expect(dem).toHaveBeenCalledTimes(1);

    dem.mockResolvedValue(so({ mine: 2, unclaimed: 2 }));
    act(() => { nhacHopThu(); nhacHopThu(); });
    await waitFor(() => expect(result.current?.mayChu.mine).toBe(2));
    expect(result.current?.congViec).toBe(6);
    expect(dem).toHaveBeenCalledTimes(2);
  });

  it("ẩn phân việc thì chỉ đếm đơn chờ tôi duyệt", async () => {
    co.an = true;
    const { result } = renderHook(() => useDemHopThu("nguoi-5"));
    await waitFor(() => expect(result.current?.congViec).toBe(2));
    act(() => datDangDuyet(new Set(["7"])));
    expect(result.current?.congViec).toBe(1);
  });

  it("đơn đang chờ hoàn tác bị trừ ngay, hoàn tác thì cộng lại", async () => {
    const { result } = renderHook(() => useDemHopThu("nguoi-2"));
    await waitFor(() => expect(result.current?.congViec).toBe(6));
    act(() => datDangDuyet(new Set(["7"])));
    expect([result.current?.congViec, result.current?.total]).toEqual([5, 3]);
    act(() => datDangDuyet(new Set()));
    expect(result.current?.congViec).toBe(6);
  });

  it("đổi người đăng nhập thì không giữ số của người trước", async () => {
    const { result, rerender } = renderHook(({ t }) => useDemHopThu(t), { initialProps: { t: "nguoi-3" } });
    await waitFor(() => expect(result.current?.congViec).toBe(6));
    dem.mockImplementation(() => new Promise(() => {}));
    rerender({ t: "nguoi-4" });
    expect(result.current).toBeNull();
  });
});
