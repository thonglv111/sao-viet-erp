// Ngăn một đơn nhân sự (nghỉ phép, tăng ca, đi muộn về sớm): tab Đơn và Quy trình, chip trạng thái, nút quyết
// của người đang giữ việc, nút rút lại của người gửi. Đơn đang xin hủy thì nút quyết là của yêu cầu hủy.
import { useState, useSyncExternalStore, type ReactNode } from "react";

import type { YeuCauHuy } from "../../../api/client";
import { DaiTraLai } from "../../../components/duyet/DaiTraLai";
import { NutDuyetChungTu, useDuyetChungTu, useManHep, type DuyetChungTu } from "../../../components/duyet/NutDuyetChungTu";
import { TabQuyTrinh } from "../../../components/duyet/TabQuyTrinh";
import { fmtDate, fmtDateTimePhut } from "../../../utils/format";
import { NganPhai } from "../../ke-toan/shared/NganPhai";
import "../../ke-toan/ke-toan.css";
import "./don.css";

export type LoaiDon = "nghi_phep" | "tang_ca" | "di_muon" | "chinh_cong" | "may_cham_cong" | "tam_ung" | "cap_nhat_ho_so";

/** Một ô thông tin của đơn. Giá trị rỗng thì không vẽ. */
export type OThongTin = { nhan: string; giaTri: ReactNode };

export const CHU_TRANG_THAI: Record<string, [string, "vang" | "la" | "do" | "slate"]> = {
  pending: ["Chờ duyệt", "vang"],
  approved: ["Đã duyệt", "la"],
  rejected: ["Bị từ chối", "do"],
  cancelled: ["Đã hủy", "slate"],
  // Tạm ứng.
  cho_chi: ["Chờ phiếu chi", "la"],
  paid: ["Đã chi", "la"],
  // Máy chấm công.
  dang_dung: ["Đang dùng", "la"],
  thu_hoi: ["Đã thu hồi", "slate"],
};

/** Từ 1024 trở lên: thông tin bên trái, quy trình bên phải, nhìn một lần là đủ. */
const RONG = "(min-width: 1024px)";
const theoDoiRong = (f: () => void) => {
  const m = window.matchMedia?.(RONG);
  m?.addEventListener("change", f);
  return () => m?.removeEventListener("change", f);
};
const useHaiCot = () => useSyncExternalStore(theoDoiRong, () => window.matchMedia?.(RONG).matches ?? false);

/** Ngăn đơn ít chữ: mặc định vừa đủ hai cột, không chiếm gần hết màn. */
const RONG_NGAN = { khoa: "don-ngan-rong", macDinh: 1060 };

function Chip({ chu, mau }: { chu: string; mau: string }) {
  return <span className={`dy-chip dy-chip--${mau}`}>{chu}</span>;
}

function Dong({ o }: { o: OThongTin[] }) {
  return (
    <dl className="don-tt">
      {o.filter((x) => x.giaTri != null && x.giaTri !== "").map((x) => (
        <div key={x.nhan}>
          <dt>{x.nhan}</dt>
          <dd>{x.giaTri}</dd>
        </div>
      ))}
    </dl>
  );
}

export function NganDon({
  token, loai, id, tieuDe, trangThai, thongTin, tuChoi, yc, nut, onDong, onThayDoi,
}: {
  token: string;
  loai: LoaiDon;
  id: number;
  /** "Nghỉ phép của Nguyễn Văn A". */
  tieuDe: string;
  trangThai: string;
  thongTin: OThongTin[];
  /** Ai từ chối và vì sao, khi đơn bị từ chối. */
  tuChoi?: { ai: string | null; lyDo: string | null; luc?: string | null } | null;
  /** Yêu cầu hủy mới nhất của đơn. */
  yc?: YeuCauHuy | null;
  /** Nút riêng của màn (Sửa, Xin hủy...). `rutDuoc`: đầu ngăn đã có nút Rút lại; `choQuyet`: đang có nút quyết. */
  nut?: (rutDuoc: boolean, choQuyet: boolean) => ReactNode;
  onDong: () => void;
  onThayDoi: () => void;
}) {
  const [tab, setTab] = useState("don");
  const hep = useManHep();
  const haiCot = useHaiCot();
  const coYc = !!yc && !yc.truc_tiep && yc.trang_thai !== "rut_lai" && loai !== "di_muon";
  const goc = useDuyetChungTu(token, loai, id, { onThayDoi });
  const huy = useDuyetChungTu(token, `huy_${loai}`, coYc ? yc!.id : null, { onThayDoi });
  const dangXin = coYc && yc!.trang_thai === "cho";
  const chon: DuyetChungTu = dangXin ? huy : goc;

  const [chu, mau] = CHU_TRANG_THAI[trangThai] ?? [trangThai, "slate" as const];
  // Đang chờ thì chip nói đang chờ AI.
  const chip = trangThai === "pending" && goc.chip ? goc.chip : { chu, mau };
  const nutDuyet = chon.coNut ? <NutDuyetChungTu duyet={chon} /> : null;
  const nutThem = nut?.(chon.rutDuoc, chon.choQuyet) || null;
  const cum = nutDuyet || nutThem ? <>{nutThem}{nutDuyet}</> : null;

  const coDai = !!goc.duong?.rounds[0]?.returned && ["returned", "rejected"].includes(goc.duong.rounds[0].status);

  const thongTinDon = (
    <>
      <DaiTraLai duong={goc.duong} tuChoi={loai} />
      {/* Đơn không có lượt duyệt (dữ liệu cũ) thì lấy người và lý do ghi trên đơn. */}
      {trangThai === "rejected" && tuChoi && !coDai && (
        <div className="don-bao don-bao--do" role="alert">
          <span>{tuChoi.ai ?? "Người duyệt"} từ chối{tuChoi.luc ? ` lúc ${fmtDateTimePhut(tuChoi.luc)}` : ""}</span>
          <span>{tuChoi.lyDo || "Không ghi lý do"}</span>
        </div>
      )}
      <Dong o={thongTin} />
      {yc && yc.trang_thai !== "rut_lai" && (
        <section className="don-huy">
          <h3>{yc.truc_tiep ? "Người duyệt đã hủy đơn" : "Yêu cầu hủy"}</h3>
          <Dong o={[
            { nhan: "Lý do", giaTri: yc.ly_do },
            { nhan: "Hủy từ ngày", giaTri: yc.huy_tu_ngay ? fmtDate(yc.huy_tu_ngay) : "" },
            { nhan: "Gửi lúc", giaTri: yc.truc_tiep || !yc.created_at ? "" : fmtDateTimePhut(yc.created_at) },
            {
              nhan: "Kết quả",
              giaTri: yc.truc_tiep ? "" : yc.trang_thai === "cho" ? "Đang chờ, đơn vẫn còn hiệu lực"
                : yc.trang_thai === "giu_nguyen" ? "Giữ nguyên đơn"
                  : yc.den_ngay_cu ? `Đã rút ngắn (đơn gốc tới ${fmtDate(yc.den_ngay_cu)})` : "Đã hủy đơn",
            },
            { nhan: "Người quyết", giaTri: yc.decided_by_name },
            { nhan: "Quyết lúc", giaTri: yc.decided_at ? fmtDateTimePhut(yc.decided_at) : "" },
            { nhan: "Ý kiến", giaTri: yc.ly_do_quyet },
          ]} />
        </section>
      )}
    </>
  );
  const quyTrinh = (
    <>
      {/* Máy đầu tiên của một người được nhận thẳng: không có lượt duyệt nào để hiện. */}
      <TabQuyTrinh {...goc.tab} chuaGui={loai === "may_cham_cong" && (trangThai === "dang_dung" || trangThai === "thu_hoi")
        ? "Máy này được nhận thẳng nên không qua duyệt." : undefined} />
      {coYc && (
        <section className="don-huy">
          <h3>Quy trình xin hủy</h3>
          <TabQuyTrinh {...huy.tab} />
        </section>
      )}
    </>
  );

  return (
    <NganPhai
      rong={RONG_NGAN}
      lop="don-ngan"
      tieuDe={tieuDe}
      the={<><Chip {...chip} />{dangXin && <Chip chu="Đang xin hủy" mau="vang" />}</>}
      hanhDong={hep ? undefined : cum ?? undefined}
      chan={hep && cum ? <div className="don-chan">{cum}</div> : undefined}
      tabs={haiCot ? undefined : [{ id: "don", nhan: "Đơn" }, { id: "quy-trinh", nhan: "Quy trình" }]}
      tab={tab}
      onTab={setTab}
      onDong={onDong}
    >
      {haiCot ? (
        <div className="don-hai">
          <div className="don-hai__trai">{thongTinDon}</div>
          <div className="don-hai__phai">{quyTrinh}</div>
        </div>
      ) : tab === "don" ? thongTinDon : quyTrinh}
    </NganPhai>
  );
}
