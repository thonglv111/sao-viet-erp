// Các thao tác ghi của màn Sản xuất tại xưởng. KHÔNG có luật nào ở đây: bắt đầu, ghi sản lượng, xin vật
// tư… đều gọi lại endpoint `/api/san-xuat/...` sẵn có; trần ghi, cổng đầu vào, cổng vật tư, quyền và
// câu báo lỗi đều do máy chủ trả, hook chỉ chuyển nguyên văn lên màn.
import { useCallback, useMemo, useRef, useState } from "react";
import {
  ApiError, api,
  type SxBatchIn, type SxKetQuaNhanh, type SxVatTuDeNghiIn, type SxVatTuNhapLaiIn,
} from "../../api/client";
import { useAuth } from "../../auth/useAuth";
import type { ThsxExec } from "../ThsxExecPanels";

const KHONG_DUNG = () => Promise.resolve(false);

export interface HanhDongXuong {
  busy: boolean;
  toast: string | null;
  batDau: (cvId: number, version: number, tiepTuc: boolean) => Promise<boolean>;
  tamDung: (cvId: number, version: number, lyDo: string) => Promise<boolean>;
  ketThuc: (cvId: number, version: number) => Promise<boolean>;
  /** Ghi sản lượng: lỗi KHÔNG hiện toast mà trả nguyên văn câu của máy chủ để hộp ghi hiện ngay trong hộp. */
  ghiSanLuong: (cvId: number, body: SxBatchIn) => Promise<{ ketQua: SxKetQuaNhanh[] } | { loi: string }>;
  daXemLoi: (loiIds: number[]) => Promise<void>;
  /** Cầu nối cho `VatTuSection` dùng lại: xin vật tư, nhập lại vật tư. */
  exec: ThsxExec;
}

export function useHanhDongXuong(onXong: () => void): HanhDongXuong {
  const { token } = useAuth();
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const hen = useRef<number | null>(null);
  const bao = useCallback((t: string) => {
    setToast(t);
    if (hen.current != null) window.clearTimeout(hen.current);
    hen.current = window.setTimeout(() => setToast(null), 3500);
  }, []);

  const chay = useCallback(async <T,>(run: () => Promise<T>, ok: string): Promise<T | null> => {
    if (!token) return null;
    setBusy(true);
    try {
      const r = await run();
      bao(ok);
      onXong();
      return r;
    } catch (e) {
      // Nguyên văn câu của máy chủ (trần ghi, cổng đầu vào, vật tư chưa sẵn sàng, ngày làm…).
      bao(e instanceof ApiError ? e.message || "Không lưu được." : "Lỗi mạng, thử lại.");
      onXong();
      return null;
    } finally {
      setBusy(false);
    }
  }, [token, bao, onXong]);

  const ok = (p: Promise<unknown | null>) => p.then((r) => r != null);

  const exec = useMemo<ThsxExec>(() => ({
    doiMay: KHONG_DUNG,
    taoBatch: () => Promise.resolve(null),
    deXuatBanGiao: KHONG_DUNG,
    suaBanGiao: KHONG_DUNG,
    xacNhanBanGiao: KHONG_DUNG,
    suaSoMe: KHONG_DUNG,
    deNghiVatTu: (cvId: number, b: SxVatTuDeNghiIn) =>
      ok(chay(() => api.sanXuat.deNghiVatTu(token!, cvId, b), "Đã gửi đề nghị cấp vật tư.")),
    suaDeNghiVatTu: (cvId: number, dnId: number, b: SxVatTuDeNghiIn) =>
      ok(chay(() => api.sanXuat.suaDeNghiVatTu(token!, cvId, dnId, b), "Đã lưu đề nghị cấp vật tư.")),
    nhapLaiVatTu: (cvId: number, b: SxVatTuNhapLaiIn) =>
      ok(chay(() => api.sanXuat.nhapLaiVatTu(token!, cvId, b), "Đã gửi yêu cầu nhập kho, kho sẽ lập phiếu nhập.")),
    capNhatDanhMucMe: KHONG_DUNG,
  }), [chay, token]);

  return {
    busy, toast, exec,
    batDau: (cvId, version, tiepTuc) =>
      ok(chay(() => api.sanXuat.batDau(token!, cvId, { expected_version: version }), tiepTuc ? "Đã tiếp tục." : "Đã bắt đầu.")),
    tamDung: (cvId, version, lyDo) =>
      ok(chay(() => api.sanXuat.tamDung(token!, cvId, { ly_do: lyDo, expected_version: version }), "Đã tạm dừng.")),
    ketThuc: (cvId, version) =>
      ok(chay(() => api.sanXuat.ketThuc(token!, cvId, { expected_version: version }), "Đã kết thúc.")),
    ghiSanLuong: async (cvId, body) => {
      if (!token) return { loi: "Chưa đăng nhập." };
      setBusy(true);
      try {
        const r = await api.sanXuat.taoBatch(token, cvId, body);
        bao("Đã ghi sản lượng.");
        onXong();
        return { ketQua: r.ket_qua_lsx ?? [] };
      } catch (e) {
        return { loi: e instanceof ApiError ? e.message || "Không ghi được." : "Lỗi mạng, thử lại." };
      } finally {
        setBusy(false);
      }
    },
    daXemLoi: async (ids) => {
      if (!token) return;
      for (const id of ids) {
        try { await api.sanXuat.daXemLoiKcs(token, id); } catch { /* bấm lại không đổi gì; lỗi quyền hiện ở nút */ }
      }
      onXong();
    },
  };
}
