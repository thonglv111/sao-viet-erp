import { afterEach, expect, it, vi } from "vitest";

import { api, ApiError } from "../../api/client";
import { viecDuocGiaoApi, type ViecDuocGiao } from "../../api/viecDuocGiao";
import { donCuaViec } from "./donCuaViec";

afterEach(() => vi.restoreAllMocks());

const viec = (nhap: number[]) => ({
  item: { id: 7, source: { type: "bao_gia", id: 5, number: "BG-1" }, summary: { drafts: nhap.map((id) => ({ id })) } },
}) as unknown as ViecDuocGiao;

it("đã có đơn nháp thì mở lại đúng đơn đó, không lập đơn thứ hai", async () => {
  const lap = vi.spyOn(api.orders, "create");
  expect(await donCuaViec("t", viec([12]))).toEqual({ id: 12, moi: false });
  expect(lap).not.toHaveBeenCalled();
});

it("chưa có thì lập từ báo giá", async () => {
  const lap = vi.spyOn(api.orders, "create").mockResolvedValue({ id: 20 } as never);
  expect(await donCuaViec("t", viec([]))).toEqual({ id: 20, moi: true });
  expect(lap).toHaveBeenCalledWith("t", { quotation_id: 5 });
});

it.each([409, 500])("thẻ khác vừa lập xong (lỗi %i) thì mở đơn của thẻ đó", async (ma) => {
  vi.spyOn(api.orders, "create").mockRejectedValue(new ApiError("Báo giá này đã có đơn", ma));
  vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue(viec([31]));
  expect(await donCuaViec("t", viec([]))).toEqual({ id: 31, moi: false });
});

it("lỗi khác thì báo nguyên văn", async () => {
  vi.spyOn(api.orders, "create").mockRejectedValue(new ApiError("Không tìm thấy báo giá", 404));
  vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue(viec([]));
  await expect(donCuaViec("t", viec([]))).rejects.toThrow("Không tìm thấy báo giá");
});
