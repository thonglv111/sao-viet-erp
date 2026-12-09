// Đối chiếu: mô hình trong frontend (cỡ vào 160, onnxruntime-web) phải ra cùng khung mặt với OpenCV chạy
// bản gốc ở 320 như máy chủ. Ảnh mẫu là mặt VẼ (không phải người thật), số tham chiếu đo bằng cv2 4.12.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";
import * as ort from "onnxruntime-web/wasm";
import { beforeAll, describe, expect, it } from "vitest";
import { CANH_MO_HINH, chatLuong, doSangNet, thanhTensor, timMat, type DauRa, type KhungMat } from "./docMat";

const doc = (ten: string) => readFileSync(join(__dirname, ten));

function anhMau(ten: string): Uint8ClampedArray {
  const bgr = gunzipSync(doc(`./mau-thu/${ten}.bgr.gz`));
  const rgba = new Uint8ClampedArray(320 * 320 * 4);
  for (let i = 0; i < 320 * 320; i++) rgba.set([bgr[i * 3 + 2], bgr[i * 3 + 1], bgr[i * 3], 255], i * 4);
  return rgba;
}

function trungKhop(a: KhungMat, b: KhungMat): number {
  const rong = Math.max(0, Math.min(a.x + a.rong, b.x + b.rong) - Math.max(a.x, b.x));
  const cao = Math.max(0, Math.min(a.y + a.cao, b.y + b.cao) - Math.max(a.y, b.y));
  const giao = rong * cao;
  return giao / (a.rong * a.cao + b.rong * b.cao - giao);
}

let phien: ort.InferenceSession;

beforeAll(async () => {
  ort.env.wasm.numThreads = 1;
  phien = await ort.InferenceSession.create(new Uint8Array(doc("./yunet-160.onnx")));
});

async function tim(rgba: Uint8ClampedArray): Promise<KhungMat | null> {
  const vao = new ort.Tensor("float32", thanhTensor(rgba), [1, 3, CANH_MO_HINH, CANH_MO_HINH]);
  const kq = await phien.run({ [phien.inputNames[0]]: vao });
  return timMat(Object.fromEntries(Object.entries(kq).map(([k, v]) => [k, v.data])) as DauRa);
}

describe("đối chiếu với OpenCV", () => {
  it.each([
    ["mat0", { x: 93, y: 85, rong: 130, cao: 173 }, 153.5, 146.4, "dat"],
    ["mat2", { x: 121, y: 123, rong: 78, cao: 96 }, 153.9, 50.8, "nho"],
  ] as const)("%s", async (ten, opencv, sang, net, trangThai) => {
    const rgba = anhMau(ten);
    const khung = await tim(rgba);
    expect(khung).not.toBeNull();
    expect(trungKhop(khung!, opencv)).toBeGreaterThan(0.85);
    expect(chatLuong(rgba, khung)).toBe(trangThai);
    // Cùng một khung thì độ sáng và độ nét ra như OpenCV.
    const so = doSangNet(rgba, opencv)!;
    expect(Math.abs(so.sang - sang)).toBeLessThan(2);
    expect(Math.abs(so.net - net) / net).toBeLessThan(0.1);
  });

  it("ảnh trơn không có mặt", async () => {
    expect(await tim(new Uint8ClampedArray(320 * 320 * 4).fill(128))).toBeNull();
  });
});
