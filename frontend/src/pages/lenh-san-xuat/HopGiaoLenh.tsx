// Hộp Giao: giao các lệnh, bài đã tick cho MỘT người trong danh sách máy chủ trả. Lệnh đang giao cho người
// khác thì hỏi xác nhận một bước nữa trước khi chuyển.
import { useEffect, useMemo, useState } from "react";

import { ApiError, type GiaoDonOut, type NguoiLamLenh } from "../../api/client";
import { lsxGhepApi, type DonViLsx } from "../../api/lsxGhep";
import { useAuth } from "../../auth/useAuth";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { ChonNguoi } from "./ChonNguoi";
import { soLenhCua } from "./cotLuoi";

export function HopGiaoLenh({ chon, onDong, onXong }: {
  chon: DonViLsx[];
  onDong: () => void;
  onXong: (kq: GiaoDonOut) => void;
}) {
  const { token } = useAuth();
  const [ds, setDs] = useState<NguoiLamLenh[] | null>(null);
  const [nguoi, setNguoi] = useState<number | null>(null);
  const [xacNhan, setXacNhan] = useState(false);
  const [ban, setBan] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    lsxGhepApi.nguoiNhan(token).then(setDs)
      .catch((e: unknown) => setLoi(e instanceof ApiError ? e.message : String(e)));
  }, [token]);

  const nguoiMoi = ds?.find((n) => n.id === nguoi) ?? null;
  // Lệnh đang giao cho NGƯỜI KHÁC, gom theo người đang giữ để câu hỏi nói rõ.
  const chuyen = useMemo(() => {
    const m = new Map<string, number>();
    for (const l of chon.flatMap((d) => (d.loai === "bai" ? d.con : [d]))) {
      if (!l.nguoi_phu_trach_id || l.nguoi_phu_trach_id === nguoi) continue;
      const ten = l.nguoi_phu_trach_ten ?? "người khác";
      m.set(ten, (m.get(ten) ?? 0) + 1);
    }
    return [...m];
  }, [chon, nguoi]);

  async function giao() {
    if (!token || nguoi == null) return;
    if (!xacNhan && chuyen.length > 0) return setXacNhan(true);
    setBan(true);
    setLoi(null);
    try {
      onXong(await lsxGhepApi.giao(token, {
        lsx_ids: chon.filter((d) => d.loai === "lenh").map((d) => d.id),
        bai_ghep_ids: chon.filter((d) => d.loai === "bai").map((d) => d.id),
        nguoi_nhan_id: nguoi,
      }));
    } catch (e: unknown) {
      setLoi(e instanceof ApiError ? e.message : String(e));
      setXacNhan(false);
    } finally {
      setBan(false);
    }
  }

  return (
    <ConfirmDialog
      open
      title={xacNhan ? "Chuyển lệnh sang người khác?" : `Giao ${soLenhCua(chon)} lệnh cho người phụ trách`}
      confirmLabel={xacNhan ? "Chuyển" : "Giao"}
      cancelLabel={xacNhan ? "Quay lại" : "Thôi"}
      busy={ban}
      error={loi}
      confirmDisabled={nguoi == null}
      closeOnBackdrop={false}
      onConfirm={() => void giao()}
      onCancel={() => (xacNhan ? setXacNhan(false) : onDong())}
    >
      {xacNhan && nguoiMoi ? (
        <ul className="khsx-giao__chuyen">
          {chuyen.map(([ten, n]) => (
            <li key={ten}>{n} lệnh đang giao cho {ten} sẽ chuyển sang {nguoiMoi.ten}.</li>
          ))}
        </ul>
      ) : (
        <ChonNguoi ds={ds} chon={nguoi} onChon={setNguoi} dangTai={!loi}
          trong="Phòng của bạn chưa có ai có quyền Thao tác ở Lệnh sản xuất." />
      )}
    </ConfirmDialog>
  );
}
