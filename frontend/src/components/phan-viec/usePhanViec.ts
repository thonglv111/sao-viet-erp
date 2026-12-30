// Bản nháp của cấu hình phân việc: dùng chung cho tab Phân việc (Quy trình duyệt) và ngăn vai trò (Phòng ban).
import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../../api/client";
import { useTat } from "../../auth/permissions";
import { phanViecApi, type CachNhan, type CanhBaoNhan, type Khau, type NguoiNhanVe, type VaiNhan } from "../../api/phanViec";

export { AN_KHAI_PHAN_VIEC } from "./anPhanViec";

export interface DongPhanViec {
  type: string;
  /** Khâu lập ra loại này; không có khi chỉ khai người nhận. */
  stepId: string | null;
  ten: string;
  /** "Khi …": lúc việc sinh ra; trống khi không nạp khâu. */
  khi: string;
  bat: boolean;
  hanChia: string;
  hanLam: string;
  roleId: number | null;
  mode: CachNhan;
  assigneeId: number | null;
  canhBao: CanhBaoNhan[];
  tenVaiDaLuu: string | null;
  vaiDaLuu: number | null;
  doiNhan: boolean;
  doiKhau: boolean;
}

type Sua = Partial<Pick<DongPhanViec, "bat" | "hanChia" | "hanLam" | "roleId" | "mode" | "assigneeId">>;

interface Goc {
  khau: Khau[];
  nhan: NguoiNhanVe;
}

/** Ô trống là không đặt hạn; còn lại là số giờ nguyên từ 1 đến một năm. `undefined` = gõ sai. */
export function docGio(chu: string): number | null | undefined {
  const t = chu.trim();
  if (!t) return null;
  const n = Number(t);
  return /^\d+$/.test(t) && n >= 1 && n <= 8760 ? n : undefined;
}

const loiCua = (e: unknown) => (e instanceof Error && e.message ? e.message : "Không đọc được dữ liệu. Thử lại.");

/** `bat` = false thì không gọi gì (người không được xem). `coKhau` = nạp cả bật tắt và hạn. */
export function usePhanViec(token: string | null, bat: boolean, coKhau: boolean) {
  const chiaViec = !useTat()("chia_viec");
  const [goc, setGoc] = useState<Goc | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [sua, setSua] = useState<Record<string, Sua>>({});
  const [luot, setLuot] = useState(0);
  const [dangLuu, setDangLuu] = useState(false);
  const [loiLuu, setLoiLuu] = useState<string | null>(null);
  const [xungDot, setXungDot] = useState(false);

  useEffect(() => {
    if (!token || !bat) return;
    let song = true;
    setLoi(null);
    Promise.all([
      coKhau ? phanViecApi.steps(token).then((r) => r.steps) : Promise.resolve([] as Khau[]),
      phanViecApi.receivers(token),
    ]).then(
      ([khau, nhan]) => { if (song) setGoc({ khau, nhan }); },
      (e: unknown) => { if (song) setLoi(loiCua(e)); },
    );
    return () => { song = false; };
  }, [token, bat, coKhau, luot]);

  // Đóng ngăn (hay mất quyền xem) thì bỏ nháp.
  useEffect(() => {
    if (bat) return;
    setSua({});
    setLoiLuu(null);
    setXungDot(false);
  }, [bat]);

  const dong: DongPhanViec[] = (goc?.nhan.modules ?? []).map((m) => {
    const k = goc?.khau.find((x) => x.target === m.type);
    const cu = {
      bat: k?.enabled ?? true,
      hanChia: k?.dispatchDueHours ? String(k.dispatchDueHours) : "",
      hanLam: k?.workDueHours ? String(k.workDueHours) : "",
      roleId: m.receiver?.roleId ?? null,
      mode: m.receiver?.mode ?? ((chiaViec ? "dispatch" : "pool") as CachNhan),
      assigneeId: m.receiver?.assignee?.id ?? null,
    };
    const moi = { ...cu, ...sua[m.type] };
    const doiNhan = moi.roleId !== cu.roleId
      || (moi.roleId !== null && (moi.mode !== cu.mode || (moi.mode === "direct" && moi.assigneeId !== cu.assigneeId)));
    const doiKhau = !!k && (moi.bat !== cu.bat || moi.hanChia.trim() !== cu.hanChia || moi.hanLam.trim() !== cu.hanLam);
    return {
      ...moi,
      type: m.type,
      stepId: k?.id ?? null,
      ten: m.title,
      khi: k?.when ?? "",
      canhBao: doiNhan ? [] : m.warnings,
      tenVaiDaLuu: m.receiver?.roleTitle ?? null,
      vaiDaLuu: cu.roleId,
      doiNhan,
      doiKhau,
    };
  });
  const doi = dong.some((d) => d.doiNhan || d.doiKhau);
  const vai: VaiNhan[] = goc?.nhan.roles ?? [];

  const suaDong = useCallback((type: string, phan: Sua) => {
    setLoiLuu(null);
    setSua((cu) => ({ ...cu, [type]: { ...cu[type], ...phan } }));
  }, []);
  const boSua = useCallback(() => { setSua({}); setLoiLuu(null); setXungDot(false); }, []);
  const napLai = useCallback(() => { boSua(); setLuot((n) => n + 1); }, [boSua]);

  /** `true` = đã lưu hết (hoặc không có gì để lưu). */
  const luu = async (): Promise<boolean> => {
    if (!token || !goc || !doi) return true;
    const thieuNguoi = dong.find((d) => d.doiNhan && d.roleId !== null && d.mode === "direct" && d.assigneeId === null);
    if (thieuNguoi) {
      setLoiLuu(`Chọn người luôn nhận cho ${thieuNguoi.ten}.`);
      return false;
    }
    const saiGio = dong.find((d) => d.doiKhau && (docGio(d.hanChia) === undefined || docGio(d.hanLam) === undefined));
    if (saiGio) {
      setLoiLuu(`Hạn của ${saiGio.ten} phải là số giờ từ 1 đến 8760, hoặc để trống.`);
      return false;
    }
    setDangLuu(true);
    setLoiLuu(null);
    try {
      // Người nhận trước: lưu khâu sau đó quét lại chứng từ thì đã có người để đưa việc tới.
      const nhan = dong.filter((d) => d.doiNhan).map((d) => ({
        type: d.type,
        roleId: d.roleId,
        mode: d.mode,
        assigneeId: d.roleId !== null && d.mode === "direct" ? d.assigneeId : null,
        version: goc.nhan.modules.find((m) => m.type === d.type)!.version,
      }));
      if (nhan.length) await phanViecApi.saveReceivers(token, nhan);
      for (const d of dong.filter((x) => x.doiKhau)) {
        await phanViecApi.saveStep(token, d.stepId!, {
          enabled: d.bat,
          dispatchDueHours: docGio(d.hanChia) ?? null,
          workDueHours: docGio(d.hanLam) ?? null,
          expectedVersion: goc.khau.find((k) => k.id === d.stepId)!.version,
        });
      }
      setSua({});
      setLuot((n) => n + 1);
      return true;
    } catch (e) {
      if (e instanceof ApiError && (e.detail as { code?: string } | undefined)?.code === "STEP_CONFLICT") {
        setXungDot(true);
      } else {
        setLoiLuu(loiCua(e));
        setLuot((n) => n + 1); // phần lưu được rồi phải hiện đúng số bản mới
      }
      return false;
    } finally {
      setDangLuu(false);
    }
  };

  return { dangTai: bat && !goc && !loi, loi, dong, vai, doi, dangLuu, loiLuu, xungDot, sua: suaDong, boSua, napLai, luu };
}

export type PhanViec = ReturnType<typeof usePhanViec>;
