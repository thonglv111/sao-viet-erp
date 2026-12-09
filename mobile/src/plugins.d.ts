/**
 * Kiểu TypeScript của hai plugin native trong vỏ app Sao Việt Nhật.
 * Gói web dùng lại bằng cách chép file này hoặc import kiểu, rồi đăng ký:
 *
 *   import { registerPlugin } from '@capacitor/core';
 *   const ThietBi = registerPlugin<ThietBiPlugin>('ThietBi');
 *   const ViTriThat = registerPlugin<ViTriThatPlugin>('ViTriThat');
 *
 * Chạy trên trình duyệt thường (Capacitor.isNativePlatform() === false) thì KHÔNG gọi hai plugin này.
 */

export interface ThongTinThietBi {
  /** SHA-256 hex (64 ký tự thường) của mã phần cứng; máy chủ băm thêm một lần nữa trước khi lưu. */
  maThietBi: string;
  heDieuHanh: 'android' | 'ios';
  /** versionName (Android) hoặc CFBundleShortVersionString (iOS), dạng x.y.z. */
  phienBan: string;
}

export interface ThietBiPlugin {
  layThongTin(): Promise<ThongTinThietBi>;
}

export interface LayViTriTuyChon {
  /** Mặc định true. */
  doChinhXacCao?: boolean;
  /** Thời gian chờ tối đa, mili giây. Mặc định 15000; native kẹp trong 1000–60000. */
  hetGioMs?: number;
}

export interface ViTriThat {
  latitude: number;
  longitude: number;
  /** Sai số ngang, mét. */
  accuracy: number;
  /** true khi vị trí do ứng dụng giả lập (Android isMock, iOS isSimulatedBySoftware/isProducedByAccessory). */
  gpsGia: boolean;
}

/** Mã lỗi (thuộc tính `code` của lỗi plugin). */
export type MaLoiViTri = 'TU_CHOI_QUYEN' | 'HET_GIO' | 'DANG_BAN';

export interface ViTriThatPlugin {
  layViTri(tuyChon?: LayViTriTuyChon): Promise<ViTriThat>;
}
