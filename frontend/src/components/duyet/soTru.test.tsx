// Đã bấm Duyệt thì số của Hộp thư (menu, chuông, tab) trừ ngay; Hoàn tác hay máy chủ lỗi thì cộng lại.
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ApiError } from "../../api/client";
import { duyetViecApi } from "../../api/duyetViec";
import { hopThuApi, type Dong } from "../../api/hopThu";
import { useDemHopThu } from "../../lib/demHopThu";
import { cauViecMoi } from "../../pages/hop-thu/chu";
import { CHO_HOAN_TAC_MS, duyetSau5Giay, hoanTac } from "./HoanDuyet";

const SO = { total: 2, pending: 2, overdue: 0, unread: 2, unreadTasks: ["1"], mine: 0, unclaimed: 0, coDuyet: true };
let cho = 2;

beforeEach(() => {
  vi.useFakeTimers();
  cho = 2;
  vi.spyOn(hopThuApi, "dem").mockImplementation(async () => ({ ...SO, pending: cho, total: cho, unread: cho }));
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const troi = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

it("trừ ngay, hoàn tác cộng lại, máy chủ lỗi cộng lại, được thì không nhảy ngược", async () => {
  const lam = vi.spyOn(duyetViecApi, "lam").mockRejectedValue(new ApiError("Máy chủ lỗi", 500));
  const { result } = renderHook(() => useDemHopThu("a.eyJzdWIiOiIxIn0.c"));
  await troi(400);
  const so = () => [result.current?.pending, result.current?.total, result.current?.unread];
  const thay: (number | undefined)[] = [];
  expect(so()).toEqual([2, 2, 2]);

  act(() => duyetSau5Giay("t", [{ taskId: "1", tieuDe: "Đơn 1" }]));
  expect(so()).toEqual([1, 1, 1]);
  // Mã nhóm tăng dần trong phiên: đây là nhóm đầu tiên của tệp test.
  act(() => hoanTac(1));
  expect(so()).toEqual([2, 2, 2]);

  // Việc đã đọc thì không nằm trong số chưa đọc, gửi duyệt nó chỉ giảm số việc chờ.
  act(() => duyetSau5Giay("t", [{ taskId: "2", tieuDe: "Đơn 2" }]));
  expect(so()).toEqual([1, 2, 2]);
  act(() => hoanTac(2));

  act(() => duyetSau5Giay("t", [{ taskId: "1", tieuDe: "Đơn 1" }]));
  await troi(CHO_HOAN_TAC_MS + 10);
  expect(so()).toEqual([2, 2, 2]);

  lam.mockImplementation(async () => { cho = 1; return {} as never; });
  act(() => duyetSau5Giay("t", [{ taskId: "1", tieuDe: "Đơn 1" }]));
  thay.push(result.current?.pending);
  await troi(CHO_HOAN_TAC_MS + 10);
  thay.push(result.current?.pending);
  await troi(1000);
  thay.push(result.current?.pending);
  expect(thay).toEqual([1, 1, 1]);
});

it("lời nhắc nổi nói rõ chứng từ và người gửi, nhiều cái thì nói số", () => {
  const d = { kind: "task", typeTitle: "Đơn mua hàng", number: "DMH-1", submitter: "Hùng" } as unknown as Dong;
  expect(cauViecMoi(1, d)).toBe("Hùng gửi Đơn mua hàng DMH\u2060-\u20601 chờ bạn duyệt");
  expect(cauViecMoi(3, d)).toBe("Có 3 chứng từ mới chờ bạn duyệt");
});
