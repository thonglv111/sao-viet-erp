// Ô ảnh chấm công và chip nhãn — dùng chung cho bảng Nhật ký, khung xem lớn, lưới theo người.
import { useState } from "react";
import type { NhanMat } from "../shared/nhanMat";
import "../anh-cham-cong.css";

/** Ảnh có đăng nhập (cookie). Tải lỗi (đã xoá theo hạn, mất mạng) thì để ô trống, không hiện hình vỡ. */
export function AnhCham({
  src,
  alt,
  canh,
  luoi,
}: {
  src: string | null;
  alt: string;
  /** Cạnh ô, px — đặt cứng để bảng không giật khi ảnh về. */
  canh: number;
  /** Chỉ tải khi cuộn tới. */
  luoi?: boolean;
}) {
  const [loi, setLoi] = useState<string | null>(null);
  if (!src || loi === src) return null;
  return (
    <img
      src={src}
      alt={alt}
      width={canh}
      height={canh}
      loading={luoi ? "lazy" : undefined}
      decoding="async"
      onError={() => setLoi(src)}
    />
  );
}

export function ChipNhan({ ds }: { ds: NhanMat[] }) {
  return (
    <>
      {ds.map((n) => (
        <span key={n.chu} className={`cc-nhan cc-nhan--${n.sac}`}>
          {n.chu}
        </span>
      ))}
    </>
  );
}
