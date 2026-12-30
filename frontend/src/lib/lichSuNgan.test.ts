import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { useDongBoUrl } from "../pages/ke-toan/shared/urlMan";
import { useBackDong } from "./lichSuNgan";

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
});
const nhip = () => new Promise((r) => setTimeout(r, 5));

// Đứng đầu tệp: hai ca dưới giả `history.back` nên để lại trình nghe `popstate` chưa chạy.
it("đóng ngăn thì địa chỉ bỏ workItem, kể cả ở mục lịch sử phía dưới", async () => {
  window.history.replaceState(null, "", "/?man=cong-viec");
  const { rerender } = renderHook(({ viec }) => {
    useDongBoUrl("cong-viec", { workItem: viec ? String(viec) : undefined });
    useBackDong(viec !== null, () => {});
  }, { initialProps: { viec: 7 as number | null } });
  expect(window.location.search).toBe("?man=cong-viec&workItem=7");
  expect((window.history.state as { ngan?: boolean }).ngan).toBe(true);

  rerender({ viec: null });
  await waitFor(() => expect((window.history.state as { ngan?: boolean } | null)?.ngan).toBeFalsy());
  expect(window.location.search).toBe("?man=cong-viec");
});

it("đóng ngăn tại chỗ thì gỡ mục lịch sử tạm", async () => {
  window.history.replaceState(null, "", "/?man=cong-viec");
  const lui = vi.spyOn(window.history, "back").mockImplementation(() => {});
  renderHook(() => useBackDong(true, () => {})).unmount();
  await nhip();
  expect(lui).toHaveBeenCalledTimes(1);
});

it("rời màn từ trong ngăn thì không lùi, kẻo địa chỉ quay về màn cũ", async () => {
  window.history.replaceState(null, "", "/?man=cong-viec");
  const lui = vi.spyOn(window.history, "back").mockImplementation(() => {});
  const { unmount } = renderHook(() => useBackDong(true, () => {}));
  window.history.replaceState(window.history.state, "", "/?man=don-hang-ban");
  unmount();
  await nhip();
  expect(lui).not.toHaveBeenCalled();
  expect((window.history.state as { ngan?: boolean }).ngan).toBeFalsy();
  expect(window.location.search).toBe("?man=don-hang-ban");
});
