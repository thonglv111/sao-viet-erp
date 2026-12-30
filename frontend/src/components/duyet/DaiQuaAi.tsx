// Dải "đã qua ai": mỗi ô một chặng (người lập, từng bước), có chữ trạng thái kèm giờ và thanh màu.
// Theo `step-strip.tsx` của qt-mold. Điện thoại đọc từ trên xuống, mỗi người một hàng.
import type { ReactNode } from "react";

import type { BuocTrenDuong, VongDuyet } from "../../api/duyet";
import { AnhNguoi, type NguoiAnh, type TrangBuoc } from "./ChuoiNguoi";
import { chuQuyet, tenBuocRieng } from "./duongDi";
import "./dai-qua-ai.css";

export interface ODai {
  key: string;
  nhan: string;
  /** "Gửi 17:36", "Đang chờ"... */
  chu?: string;
  nguoi: NguoiAnh | null;
  ten: ReactNode;
  trang: TrangBuoc;
}

/** "17:36" trong ngày, khác ngày thì "24/12 17:36". */
export function gioDuyet(iso: string, bayGio: Date = new Date()): string {
  const d = new Date(iso);
  const hai = (n: number) => String(n).padStart(2, "0");
  const gio = `${hai(d.getHours())}:${hai(d.getMinutes())}`;
  return d.toDateString() === bayGio.toDateString() ? gio : `${hai(d.getDate())}/${hai(d.getMonth() + 1)} ${gio}`;
}

const TRANG: Record<BuocTrenDuong["status"], TrangBuoc> = {
  passed: "done",
  carried: "done",
  active: "current",
  rejected: "rejected",
  waiting: "later",
  skipped: "later",
};

function oBuoc(b: BuocTrenDuong, bayGio: Date, chuTra: string): ODai {
  const cuaLan = b.tasks.filter((t) => t.pass === b.pass && t.kind !== "consult");
  const trang = TRANG[b.status];
  // Người đại diện của ô: người đã quyết (hoặc còn đang chờ), không có thì người đầu danh sách.
  const chon =
    b.status === "rejected"
      ? cuaLan.find((t) => t.status === "rejected")
      : trang === "done"
        ? cuaLan.find((t) => t.status === "approved")
        : cuaLan.find((t) => t.status === "pending");
  const thanhVien = b.groups.flatMap((g) => g.members);
  const nguoi = chon?.assignee ?? thanhVien[0] ?? null;
  const them = Math.max(thanhVien.length - 1, 0);
  const luc = chon?.decidedAt ? ` ${gioDuyet(chon.decidedAt, bayGio)}` : "";
  return {
    key: b.key,
    nhan: tenBuocRieng(b.title, thanhVien) || "Duyệt",
    chu:
      trang === "done" ? `Duyệt${luc}` : trang === "rejected" ? `${chuTra}${luc}` : trang === "current" ? "Đang chờ" : undefined,
    nguoi,
    ten: (
      <>
        {nguoi?.name ?? "Chưa có người"}
        {them > 0 && <span className="dy-dai__them">+{them}</span>}
      </>
    ),
    trang,
  };
}

/** Một vòng gửi duyệt thành các ô của dải; bước bị bỏ qua không hiện. */
export function oTuVong(vong: VongDuyet, bayGio: Date = new Date(), loai = ""): ODai[] {
  // Lượt kết thúc vì từ chối thì ô ghi "Từ chối"; chứng từ còn quay về người lập hay bước trước mới là "Trả lại".
  const chuTra = vong.status !== "rejected" ? "Trả lại" : chuQuyet(loai).tuChoi ?? "Từ chối";
  return [
    {
      key: "nguoi-lap",
      nhan: "Người lập",
      chu: `Gửi ${gioDuyet(vong.submittedAt, bayGio)}`,
      nguoi: vong.submitter,
      ten: vong.submitter?.name ?? "Người đã nghỉ",
      trang: "done",
    },
    ...vong.levels.filter((b) => b.status !== "skipped").map((b) => oBuoc(b, bayGio, chuTra)),
  ];
}

export function DaiQuaAi({ o }: { o: readonly ODai[] }) {
  return (
    <ol className="dy-dai" aria-label="Đã qua ai">
      {o.map((x) => (
        <li key={x.key} className={`dy-dai__o is-${x.trang}`}>
          <span className="dy-dai__dau">
            <span className="dy-dai__nhan" title={x.nhan}>{x.nhan}</span>
            {x.chu && <span className="dy-dai__chu">{x.chu}</span>}
          </span>
          <span className="dy-dai__nguoi">
            <AnhNguoi nguoi={x.nguoi} co={20} />
            <span className="dy-dai__ten">{x.ten}</span>
          </span>
          <span className="dy-dai__thanh" aria-hidden="true"><span /></span>
        </li>
      ))}
    </ol>
  );
}
