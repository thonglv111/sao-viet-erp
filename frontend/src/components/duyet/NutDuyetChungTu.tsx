// Phần duyệt ở đầu ngăn chứng từ (ảnh chu-02): chip trạng thái cạnh số, Thêm / Trả lại / Duyệt cho người đang giữ
// việc, Rút lại cho người gửi khi chưa ai quyết. Người không liên quan chỉ thấy chip.
//
// Gắn vào một ngăn (gói D, E, F):
//
//   const duyet = useDuyetChungTu(token, "don_mua_hang", don.id, { onThayDoi: taiLaiDon });
//   const hep = useManHep();
//   const nut = duyet.coNut ? <NutDuyetChungTu duyet={duyet} dong={dongHang} /> : null;
//   <NganPhai the={<ChipDuyet duyet={duyet} />}
//             hanhDong={<>{!hep && nut}{nutCuaNgan}</>}   // quyết trước, nút của ngăn (In, ⋯) sau
//             chan={hep && nut ? nut : undefined} ...>    // điện thoại: cụm quyết định ở chân ngăn
//     <DaiTraLai duong={duyet.duong} ... /> <DaiDaSua duong={duyet.duong} />
//     {tab === "quy-trinh" && <TabQuyTrinh {...duyet.tab} />}
//
// Không cần nối sự kiện real-time: hook tự nghe tín hiệu "duyet" khung app phát ra và tự nạp lại.
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { cauRutLai } from "./rutLai";
import "./hop-duyet.css";
import { ConfirmDialog } from "../ConfirmDialog";
import { Undo2 } from "lucide-react";

import { ApiError, authed } from "../../api/client";
import { duyetViecApi, type ChiTietViec } from "../../api/duyetViec";
import { nhacHopThu, SU_KIEN_HOP_THU } from "../../lib/demHopThu";
import { phatToast } from "../../lib/toastNoi";
import type { DongCanSua } from "./HopTraLai";
import { useDangChoDuyet, useKhiDuyetXong } from "./HoanDuyet";
import { useDuongChungTu } from "./TabQuyTrinh";
import { ThanhQuyet } from "./ThanhQuyet";
import { cauNguoiKhac, chipDuyet } from "./duongDi";
import "./nut-duyet.css";

/** Nhiều tín hiệu dồn dập chỉ đọc lại một lần. */
const GOP_MS = 300;

interface TomTatCuaToi {
  khoa: string;
  viec: ChiTietViec | null;
  rutDuoc: boolean;
  /** Việc mình từng giữ trên chứng từ này kể từ lúc mở ngăn. */
  tungGiu: string | null;
}

const LOAI_RUT_LA_HUY: Record<string, "đơn" | "phiếu"> = { nghi_phep: "đơn", tang_ca: "phiếu", di_muon: "phiếu", chinh_cong: "đơn", may_cham_cong: "đơn" };

export function useDuyetChungTu(token: string, loai: string, id: string | number | null,
  { onThayDoi }: { onThayDoi?: () => void } = {}) {
  const khoa = id === null ? "" : `${loai}/${id}`;
  const [lan, setLan] = useState(0);
  const [toi, setToi] = useState<TomTatCuaToi>({ khoa: "", viec: null, rutDuoc: false, tungGiu: null });
  const [vuaDuyet, setVuaDuyet] = useState("");
  const goiDoi = useRef(onThayDoi);
  goiDoi.current = onThayDoi;

  const taiLai = useCallback(() => setLan((n) => n + 1), []);
  useEffect(() => {
    let hen: ReturnType<typeof setTimeout> | undefined;
    const doi = () => {
      clearTimeout(hen);
      hen = setTimeout(taiLai, GOP_MS);
    };
    window.addEventListener(SU_KIEN_HOP_THU, doi);
    return () => { clearTimeout(hen); window.removeEventListener(SU_KIEN_HOP_THU, doi); };
  }, [taiLai]);

  const tab = useDuongChungTu(token, loai, id, lan);
  useEffect(() => {
    if (!khoa) return;
    let bo = false;
    void (async () => {
      const tom = await authed<{ taskId: string | null; canWithdraw: boolean }>(
        `/api/duyet/documents/${encodeURIComponent(loai)}/${encodeURIComponent(String(id))}/summary`, token);
      const viec = tom.taskId ? await duyetViecApi.chiTiet(token, tom.taskId) : null;
      if (bo) return;
      setToi((cu) => ({
        khoa, viec, rutDuoc: tom.canWithdraw,
        tungGiu: viec?.taskId ?? (cu.khoa === khoa ? cu.tungGiu : null),
      }));
    })().catch(() => {}); // Không đọc được thì giữ cái đang xem; tab Quy trình tự nói lỗi.
    return () => { bo = true; };
  }, [token, khoa, loai, id, lan]);

  const dung = toi.khoa === khoa;
  const viec = dung ? toi.viec : null;
  const dangCho = useDangChoDuyet();
  const daBam = !!viec && (dangCho.has(viec.taskId) || vuaDuyet === viec.taskId);

  // Gửi tới máy chủ xong: giữ nguyên "đã duyệt" cho tới khi đọc lại, nút không nhấp nháy hiện lại.
  useKhiDuyetXong((kq) => {
    if (viec && kq.xong.includes(viec.taskId)) {
      setVuaDuyet(viec.taskId);
      goiDoi.current?.();
    }
    nhacHopThu();
  });

  const vong = tab.duong?.rounds[0];
  const bao = dung && !viec && toi.tungGiu ? cauNguoiKhac(vong, toi.tungGiu) : "";
  const rutDuoc = dung && toi.rutDuoc;
  // Bấm Duyệt rồi thì chip và thanh Hoàn tác đã nói; đầu ngăn không nhắc thêm lần nữa.
  const choQuyet = !!viec && !daBam;

  const rut = useCallback(async () => {
    try {
      await authed(`/api/duyet/documents/${encodeURIComponent(loai)}/${encodeURIComponent(String(id))}/withdraw`,
        token, { method: "POST", body: "{}" });
      phatToast("Đã rút lại.", "ok");
      goiDoi.current?.();
    } catch (e) {
      phatToast(e instanceof ApiError ? e.message : "Chưa rút lại được. Thử lại.", "warn");
    }
    nhacHopThu();
    taiLai();
  }, [token, loai, id, taiLai]);

  return {
    token,
    duong: tab.duong,
    /** Đưa thẳng vào `TabQuyTrinh`. */
    tab: { duong: tab.duong, dangTai: tab.dangTai, loi: tab.loi, onThuLai: tab.taiLai },
    viec,
    choQuyet,
    rutDuoc,
    rut,
    /** Rút đơn nhân sự là hủy hẳn nên phải hỏi lại; chứng từ khác rút về nháp. */
    rutLaHuy: LOAI_RUT_LA_HUY[loai],
    bao,
    chip: chipDuyet(vong, viec, daBam),
    /** Có gì để đặt ở cụm nút không. */
    coNut: choQuyet || rutDuoc || !!bao,
    /** Sau một việc gửi ngay (trả lại, thêm người...). */
    daDoi: () => { nhacHopThu(); taiLai(); goiDoi.current?.(); },
  };
}

export type DuyetChungTu = ReturnType<typeof useDuyetChungTu>;

export function ChipDuyet({ duyet }: { duyet: DuyetChungTu }) {
  if (!duyet.chip) return null;
  return <span className={`dy-chip dy-chip--${duyet.chip.mau}`}>{duyet.chip.chu}</span>;
}

export function NutDuyetChungTu({ duyet, dong }: {
  duyet: DuyetChungTu;
  /** Dòng hàng của chứng từ, để tick dòng cần sửa khi trả lại. */
  dong?: readonly DongCanSua[];
}) {
  const [dangRut, setDangRut] = useState(false);
  const [hoiRut, setHoiRut] = useState(false);
  const rutNgay = () => { setDangRut(true); void duyet.rut().finally(() => { setDangRut(false); setHoiRut(false); }); };
  if (!duyet.coNut) return null;
  return (
    <span className="dy-nut">
      {duyet.bao && <span className="dy-nut__bao" role="status">{duyet.bao}</span>}
      {duyet.choQuyet && duyet.viec && (
        <ThanhQuyet token={duyet.token} viec={duyet.viec} kieu="dau" dong={dong} onThayDoi={duyet.daDoi} />
      )}
      {duyet.rutDuoc && (
        <button type="button" className="btn btn--secondary dy-nut__rut" disabled={dangRut}
          onClick={() => (duyet.rutLaHuy ? setHoiRut(true) : rutNgay())}>
          <Undo2 size={16} aria-hidden="true" />Rút lại
        </button>
      )}
      {duyet.rutLaHuy && (
        <ConfirmDialog tieuDeNhe open={hoiRut} title={`Rút lại ${duyet.rutLaHuy}?`} message={cauRutLai(duyet.rutLaHuy)}
          confirmLabel={`Rút lại ${duyet.rutLaHuy}`} cancelLabel="Giữ lại" danger busy={dangRut}
          onCancel={() => setHoiRut(false)} onConfirm={rutNgay} />
      )}
    </span>
  );
}

const HEP = "(max-width: 767px)";
const theoDoi = (f: () => void) => {
  const m = window.matchMedia?.(HEP);
  m?.addEventListener("change", f);
  return () => m?.removeEventListener("change", f);
};

/** Màn điện thoại: cụm quyết định xuống chân ngăn. */
export function useManHep(): boolean {
  return useSyncExternalStore(theoDoi, () => window.matchMedia?.(HEP).matches ?? false);
}
