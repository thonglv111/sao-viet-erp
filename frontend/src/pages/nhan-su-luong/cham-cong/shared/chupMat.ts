// Camera cho lượt chấm công có ảnh mặt. Không có gì tự chụp: `chupKhungHinh` chỉ được gọi khi người
// dùng bấm nút Chụp.

/** Cạnh tối đa của ảnh gửi đi (px) và chất lượng JPEG — ước khoảng 60 KB một ảnh. */
const CANH = 640;
const CHAT_LUONG = 0.8;
const TIEN_TO = "data:image/jpeg;base64,";

/** Camera không ra hình trong khoảng này thì coi là không mở được. */
export const CHO_CAMERA_MS = 10_000;

/** Phải gọi NGAY trong lần bấm nút (iPhone chỉ cho mở camera từ thao tác của người dùng). Trình duyệt
 *  cũ, trang không bảo mật, app bản cũ không có `mediaDevices` ⇒ lời hứa bị từ chối, không ném. */
export function moCamera(): Promise<MediaStream> {
  let hua: Promise<MediaStream>;
  try {
    const md = navigator.mediaDevices;
    hua = md?.getUserMedia
      ? md.getUserMedia({ audio: false, video: { facingMode: "user", width: { ideal: 960 }, height: { ideal: 720 } } })
      : Promise.reject(new Error("Thiết bị này không mở được camera."));
  } catch (e) {
    hua = Promise.reject(e);
  }
  // Nơi nhận gắn xử lý lỗi sau một nhịp vẽ; gắn sẵn để không thành lỗi "không ai bắt".
  hua.catch(() => undefined);
  return hua;
}

export function tatCamera(luong: MediaStream | null): void {
  luong?.getTracks().forEach((t) => t.stop());
}

/** Khung hình đang chiếu, cắt vuông giữa, tối đa 640×640 (camera nhỏ hơn thì giữ cỡ
 *  camera, không phóng to). Trả base64 JPEG không kèm tiền tố `data:`,
 *  không lật gương. Chưa có hình thì trả chuỗi rỗng. */
export function chupKhungHinh(video: HTMLVideoElement): string {
  const rong = video.videoWidth;
  const cao = video.videoHeight;
  const canh = Math.min(rong, cao);
  if (!canh) return "";
  const khung = document.createElement("canvas");
  const ra = Math.min(CANH, canh);
  khung.width = ra;
  khung.height = ra;
  const ve = khung.getContext("2d");
  if (!ve) return "";
  ve.drawImage(video, (rong - canh) / 2, (cao - canh) / 2, canh, canh, 0, 0, ra, ra);
  const url = khung.toDataURL("image/jpeg", CHAT_LUONG);
  return url.startsWith(TIEN_TO) ? url.slice(TIEN_TO.length) : "";
}

/** Cạnh khung đo sáng và mức tối (0–255). */
const CANH_DO = 32;
const MUC_TOI = 40;

/** Vùng giữa khung hình có tối quá không (độ sáng trung bình dưới 40/255). Chỉ để NHẮC, không chặn. */
export function khungHinhToi(video: HTMLVideoElement): boolean {
  const canh = Math.min(video.videoWidth, video.videoHeight) / 2;
  if (!canh) return false;
  const khung = document.createElement("canvas");
  khung.width = CANH_DO;
  khung.height = CANH_DO;
  const ve = khung.getContext("2d", { willReadFrequently: true });
  if (!ve) return false;
  ve.drawImage(video, (video.videoWidth - canh) / 2, (video.videoHeight - canh) / 2, canh, canh, 0, 0, CANH_DO, CANH_DO);
  const { data } = ve.getImageData(0, 0, CANH_DO, CANH_DO);
  let tong = 0;
  for (let i = 0; i < data.length; i += 4) tong += 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
  // Làm tròn để ảnh xám đúng bằng mức ngưỡng không bị lệch vì số lẻ.
  return Math.round(tong / (data.length / 4)) < MUC_TOI;
}

/** Vì sao không mở được camera và sửa thế nào. */
export function loiCamera(e: unknown, trongApp: boolean): { ly: string; cach: string } {
  switch ((e as { name?: string } | null | undefined)?.name) {
    case "NotAllowedError":
    case "SecurityError":
      return {
        ly: "Bạn chưa cho phép dùng camera",
        cach: trongApp
          ? "Vào Cài đặt của điện thoại, bật quyền Camera cho app, rồi bấm Thử lại camera."
          : "Bấm biểu tượng cạnh địa chỉ web, cho phép Camera, rồi bấm Thử lại camera.",
      };
    case "NotFoundError":
    case "OverconstrainedError":
      return { ly: "Máy này không có camera", cach: "Bấm nút chấm không ảnh bên dưới." };
    case "NotReadableError":
    case "AbortError":
      return { ly: "Camera đang được ứng dụng khác dùng", cach: "Tắt ứng dụng đó rồi bấm Thử lại camera." };
    default:
      return { ly: "Không mở được camera", cach: "Bấm Thử lại camera." };
  }
}
