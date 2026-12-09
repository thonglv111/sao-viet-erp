// Web Worker dò mặt: chạy tách luồng để hình camera không giật. onnxruntime-web bản wasm, một luồng, mọi
// tệp tự phục vụ (không CDN).
import * as ort from "onnxruntime-web/wasm";
import wasmUrl from "onnxruntime-web/ort-wasm-simd-threaded.wasm?url";
import { CANH_MO_HINH, chatLuong, thanhTensor, timMat, type DauRa } from "./docMat";
import moHinhUrl from "./yunet-160.onnx?url";

ort.env.wasm.numThreads = 1;
ort.env.wasm.wasmPaths = { wasm: wasmUrl };

const tra = (tin: unknown) => (self as unknown as { postMessage(m: unknown): void }).postMessage(tin);

async function chay(phien: ort.InferenceSession, du: Float32Array): Promise<DauRa> {
  const vao = new ort.Tensor("float32", du, [1, 3, CANH_MO_HINH, CANH_MO_HINH]);
  const kq = await phien.run({ [phien.inputNames[0]]: vao });
  return Object.fromEntries(Object.entries(kq).map(([k, v]) => [k, v.data])) as DauRa;
}

const san = (async () => {
  const phien = await ort.InferenceSession.create(moHinhUrl, { executionProviders: ["wasm"] });
  // Lượt đầu chậm gấp đôi: chạy nháp trước để không bị tính là máy yếu.
  await chay(phien, new Float32Array(3 * CANH_MO_HINH * CANH_MO_HINH));
  return phien;
})();

san.then(
  () => tra({ sanSang: true }),
  (e: unknown) => tra({ loi: String(e) }),
);

self.onmessage = async (e: MessageEvent<{ rgba: Uint8ClampedArray }>) => {
  try {
    const phien = await san;
    const { rgba } = e.data;
    tra({ trangThai: chatLuong(rgba, timMat(await chay(phien, thanhTensor(rgba)))) });
  } catch (loi) {
    tra({ loi: String(loi) });
  }
};
