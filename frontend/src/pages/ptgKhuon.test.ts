import { describe, expect, it } from "vitest";

import {
  boKhuonCoSan, chonKhuon, goiKhuon, khuonTuMayChu, suaDong, themDong, tickCoSan, tickLamMoi,
  xoaDong,
} from "./ptgKhuon";

const TRONG = khuonTuMayChu({});
const KB = { id: 7, ma: "KB-0007", ten: "Khuôn logo", loai: "khuon_ep", dai_cm: 5.1, rong_cm: 9.3 };

describe("khuôn của bước trong phiếu tính giá", () => {
  it("bấm Làm mới thì có sẵn một dòng trống đúng loại của bước", () => {
    const b = tickLamMoi(TRONG, true, "khuon_ep");
    expect(b.tick_lam_moi).toBe(true);
    expect(b.khuons).toHaveLength(1);
    expect(b.khuons[0]).toMatchObject({ nguon: "lam_moi", loai: "khuon_ep", chi_phi: 0 });
  });

  it("cộng tiền các dòng làm mới, khuôn có sẵn không tính tiền", () => {
    let b = chonKhuon(tickCoSan(TRONG, true), KB, true);
    b = tickLamMoi(b, true, "khuon_ep");
    const dau = b.khuons.find((k) => k.nguon === "lam_moi")!;
    b = suaDong(b, dau.uid, { chi_phi: 166000 });
    b = themDong(b, "khuon_ep");
    b = suaDong(b, b.khuons[b.khuons.length - 1].uid, { chi_phi: 258900 });
    expect(b.phi_khuon).toBe(424900);
    expect(b.khuon_nguon).toBe("lam_moi");
    expect(b.tick_co_san && b.tick_lam_moi).toBe(true);
  });

  it("bỏ tick Làm mới thì dọn dòng và tiền, giữ khuôn có sẵn", () => {
    let b = chonKhuon(tickCoSan(TRONG, true), KB, true);
    b = tickLamMoi(b, true, "khuon_ep");
    b = suaDong(b, b.khuons[1].uid, { chi_phi: 1000 });
    b = tickLamMoi(b, false, "khuon_ep");
    expect(b.khuons.map((k) => k.nguon)).toEqual(["co_san"]);
    expect(b.phi_khuon).toBe(0);
    expect(b.khuon_nguon).toBe("co_san");
  });

  it("tick Có sẵn mà chưa chọn khuôn nào vẫn gửi câu trả lời co_san", () => {
    expect(goiKhuon(tickCoSan(TRONG, true))).toEqual({
      khuons: [], phi_khuon: 0, khuon_nguon: "co_san",
    });
  });

  it("gửi lên máy chủ: ô kích thước để trống thành null", () => {
    const b = tickLamMoi(TRONG, true, null);
    expect(goiKhuon(b).khuons).toEqual([
      { nguon: "lam_moi", khuon_be_id: null, loai: null, dai_cm: null, rong_cm: null, chi_phi: 0 },
    ]);
  });

  it("phiếu cũ chỉ có phí khuôn thì thành một dòng làm mới đúng số đó", () => {
    const b = khuonTuMayChu({ phi_khuon: 734300, khuon_nguon: "lam_moi", khuons: [] });
    expect(b.tick_lam_moi).toBe(true);
    expect(b.khuons).toHaveLength(1);
    expect(goiKhuon(b).phi_khuon).toBe(734300);
  });

  it("xoá dòng làm mới cuối cùng thì tiền về 0", () => {
    let b = tickLamMoi(TRONG, true, "khuon_ep");
    b = suaDong(b, b.khuons[0].uid, { chi_phi: 5000 });
    b = xoaDong(b, b.khuons[0].uid);
    expect(b.phi_khuon).toBe(0);
  });

  it("đổi khách thì bỏ khuôn có sẵn, giữ khuôn làm mới", () => {
    let b = chonKhuon(tickCoSan(TRONG, true), KB, true);
    b = tickLamMoi(b, true, "khuon_ep");
    const sau = boKhuonCoSan(b);
    expect(sau.khuons.map((k) => k.nguon)).toEqual(["lam_moi"]);
    expect(sau.tick_co_san).toBe(false);
  });
});
