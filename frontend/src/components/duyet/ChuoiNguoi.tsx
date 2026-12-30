// Đường đi của chứng từ bằng ảnh tròn nối nhau: xanh đã duyệt, cam đang chờ, đỏ trả lại, mờ chưa tới.
// Theo `person-chain.tsx` của qt-mold. Dùng ở cột "Đi qua ai" và ở dải "đã qua ai".
import "./chuoi-nguoi.css";

export type TrangBuoc = "done" | "current" | "later" | "rejected";

export interface NguoiAnh {
  id: string;
  name: string | null;
}

export interface BuocNguoi {
  status: TrangBuoc;
  who: NguoiAnh | null;
  /** Số người cùng bước ngoài người đầu tiên. */
  more?: number;
}

const SAC = ["xanh", "cyan", "tim", "ngoc", "cham", "cam", "la", "do"] as const;

/** Hai chữ đầu của hai từ cuối tên: "Đỗ Tiến Đạt" → "TĐ". */
export function chuDauTen(ten: string | null | undefined): string {
  const tu = (ten ?? "").trim().split(/\s+/).filter(Boolean);
  if (!tu.length) return "?";
  return tu.slice(-2).map((t) => [...t][0]!.toLocaleUpperCase("vi-VN")).join("");
}

export function sacNguoi(id: string): (typeof SAC)[number] {
  let h = 0;
  for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return SAC[h % SAC.length]!;
}

export function AnhNguoi({ nguoi, co = 24 }: { nguoi: NguoiAnh | null; co?: 20 | 24 | 28 }) {
  return (
    <span
      className={`dy-anh dy-anh--${sacNguoi(nguoi?.id ?? "?")}`}
      style={{ width: co, height: co }}
      aria-hidden="true"
    >
      {chuDauTen(nguoi?.name)}
    </span>
  );
}

const CHU_TRANG: Record<TrangBuoc, string> = {
  done: "đã qua",
  current: "đang chờ",
  later: "chưa tới",
  rejected: "trả lại",
};

function tenBuoc(b: BuocNguoi): string {
  const ten = b.who?.name ?? "Chưa có người";
  return `${ten}${b.more ? ` và ${b.more} người nữa` : ""} (${CHU_TRANG[b.status]})`;
}

export function ChuoiNguoi({ buoc }: { buoc: readonly BuocNguoi[] }) {
  return (
    <span className="dy-chuoi" role="img" aria-label={buoc.map(tenBuoc).join("; ")}>
      {buoc.map((b, i) => (
        <span key={`${b.who?.id ?? "?"}:${i}`} className="dy-chuoi__muc">
          {i > 0 && <span className="dy-chuoi__noi" aria-hidden="true" />}
          <span className={`dy-chuoi__vong is-${b.status}`} title={tenBuoc(b)}>
            <AnhNguoi nguoi={b.who} />
          </span>
        </span>
      ))}
    </span>
  );
}
