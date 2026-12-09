// Bộ dò vị trí của màn "Chấm công của tôi": mỗi lượt chấm chỉ dò MỘT lần.
// Mở màn là dò; bấm chấm thì dùng lại mẫu còn mới, đang dò dở thì chờ chính lượt đó (plugin vị trí
// trong app trả `DANG_BAN` khi gọi chồng).
import type { AttendancePreview } from "../../../../api/client";
import { getPosition, type KiemMau } from "./helpers";

/** Mẫu lấy trong khoảng này còn dùng lại được. */
export const MAU_CON_MOI_MS = 30_000;
// Sai số lớn hơn mức này thì khỏi hỏi máy chủ (khi chưa biết bán kính điểm chấm).
const SAI_SO_DANG_HOI_M = 500;
// Trần số lần hỏi máy chủ trong một lượt dò — không gọi preview cho từng mẫu.
const SO_LAN_HOI = 3;

export interface ViTriDo {
  pos: GeolocationPosition;
  gpsGia: boolean;
}

export interface MauViTri extends ViTriDo {
  luc: number;
  /** Kết quả preview của đúng mẫu này, nếu lúc dò đã hỏi rồi. */
  preview?: AttendancePreview;
}

export type XemTruoc = (pos: GeolocationPosition) => Promise<AttendancePreview>;

/** Cách lấy một mẫu. `kiemMau`/`signal` chỉ đường trình duyệt dùng được (plugin native trả một mẫu). */
export type LayMau = (tuyChon: { signal?: AbortSignal; kiemMau?: KiemMau }) => Promise<ViTriDo>;

export const layMauTrinhDuyet: LayMau = async (tuyChon) => ({
  pos: await getPosition(undefined, tuyChon),
  gpsGia: false,
});

export function taoBoDoViTri(layMau: LayMau, huyDuoc: () => boolean = () => true) {
  let nho: MauViTri | null = null;
  let dang: { hua: Promise<MauViTri>; ctl: AbortController } | null = null;
  // Bán kính điểm chấm máy chủ trả lần gần nhất.
  let banKinh: number | null = null;

  const conMoi = () => nho != null && Date.now() - nho.luc <= MAU_CON_MOI_MS;

  /** Dừng sớm khi mẫu nằm TRONG vùng và sai số không lớn hơn bán kính. Mẫu đầu theo Wi-Fi hay lệch
   *  xa thì máy chủ nói "ngoài vùng" ⇒ dò tiếp như cũ. */
  function taoKiemMau(xemTruoc: XemTruoc, daHoi: WeakMap<GeolocationPosition, AttendancePreview>): KiemMau {
    let soLan = 0;
    let dangHoi = false;
    let cho: Parameters<KiemMau> | null = null;
    const kiem: KiemMau = (pos, dung) => {
      if (pos.coords.accuracy > (banKinh ?? SAI_SO_DANG_HOI_M) || soLan >= SO_LAN_HOI) return;
      if (dangHoi) {
        cho = [pos, dung];
        return;
      }
      dangHoi = true;
      soLan += 1;
      void xemTruoc(pos)
        .then((p) => {
          daHoi.set(pos, p);
          banKinh = p.radius_m;
          if (p.within_range && p.radius_m != null && pos.coords.accuracy <= p.radius_m) dung();
        })
        .catch(() => undefined) // hỏi hỏng thì cứ dò tiếp tới mốc tối đa
        .finally(() => {
          dangHoi = false;
          const tiep = cho;
          cho = null;
          if (tiep) kiem(...tiep);
        });
    };
    return kiem;
  }

  function doNgay(xemTruoc?: XemTruoc): Promise<MauViTri> {
    const ctl = new AbortController();
    const daHoi = new WeakMap<GeolocationPosition, AttendancePreview>();
    const luot = {
      ctl,
      hua: layMau({ signal: ctl.signal, kiemMau: xemTruoc && taoKiemMau(xemTruoc, daHoi) })
        .then((v) => {
          const mau: MauViTri = { ...v, luc: Date.now(), preview: daHoi.get(v.pos) };
          if (dang === luot) nho = mau;
          return mau;
        })
        .finally(() => {
          if (dang === luot) dang = null;
        }),
    };
    dang = luot;
    return luot.hua;
  }

  return {
    conMoi,
    /** Mẫu còn mới → trả luôn; đang dò → chờ lượt đó; còn lại → dò. */
    lay(xemTruoc?: XemTruoc): Promise<MauViTri> {
      if (nho && conMoi()) return Promise.resolve(nho);
      return dang ? dang.hua : doNgay(xemTruoc);
    },
    /** Dò mới, không dùng mẫu nhớ, không dừng sớm theo vùng (đặt tâm điểm chấm công). */
    async doMoi(): Promise<MauViTri> {
      while (dang) await dang.hua.catch(() => undefined);
      nho = null;
      return doNgay();
    },
    /** Bỏ mẫu nhớ: lần lấy sau dò mới. */
    quen() {
      nho = null;
    },
    /** Tắt GPS đang dò dở. Plugin native không tắt giữa chừng được: giữ lượt đó để khỏi gọi chồng. */
    dung() {
      if (!dang || !huyDuoc()) return;
      const { ctl } = dang;
      dang = null;
      ctl.abort();
    },
  };
}
