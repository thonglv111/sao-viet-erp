// Cách giao từng lần xuất của một đơn — cột trong bảng Lần xuất / Xuất hàng, chỉ bản cài bật `giao_hang_hp`
// (docs/design-giao-hang-ha-phuong.md). Tiền cước máy chủ chỉ trả cho người có ô Xem của Phiếu chi.
import { useEffect, useState } from "react";
import { useAuth } from "../../auth/useAuth";
import { useCan } from "../../auth/permissions";
import { soVN } from "../../components/LuoiDs";
import { giaoHangHpApi, NHAN_CACH_GIAO, type CachGiaoRow } from "../../api/giaoHangHp";
import "./chon-cach-giao.css";

/** Một ô "Giao hàng" ở danh sách đơn: cách giao của lần xuất gần nhất, kèm người giao hoặc đơn vị. */
export function nhanCachGiao(r: CachGiaoRow): { chinh: string; phu: string | null } {
  const phu = r.loai === "noi_bo" ? r.nguoi_giao_ten : r.loai === "dich_vu" ? r.don_vi_vc_ten : null;
  return { chinh: NHAN_CACH_GIAO[r.loai] ?? r.loai, phu: phu ?? null };
}

/** Cách giao từng lần xuất của một đơn. `bat = false` thì không gọi máy chủ. */
export function useCachGiaoCuaDon(orderId: number, tick: unknown, bat = true) {
  const { token } = useAuth();
  const [ds, setDs] = useState<CachGiaoRow[] | null>(null);
  const [loi, setLoi] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !bat) return;
    let bo = false;
    giaoHangHpApi.cuaDon(token, orderId)
      .then((r) => { if (!bo) { setDs(r.items); setLoi(null); } })
      .catch((e: unknown) => { if (!bo) setLoi(e instanceof Error ? e.message : "Không tải được cách giao"); });
    return () => { bo = true; };
  }, [token, orderId, tick, bat]);

  return { ds, loi };
}

/** Một ô cách giao: dòng chính là cách giao, mỗi mẩu còn lại một dòng phụ, thiếu mẩu nào thì không in.
 *  Tiền cước máy chủ trả null cho người không có ô Xem của Phiếu chi. */
export function OCachGiao({ r }: { r?: CachGiaoRow }) {
  const xemTien = useCan()("phieu_chi", "read");
  if (!r) return null;
  const phu: string[] = [];
  if (r.loai === "noi_bo") {
    phu.push(r.nguoi_giao_ten ?? "", r.xe_bien_so || r.xe_ten || "");
  } else if (r.loai === "dich_vu") {
    phu.push(r.don_vi_vc_ten ?? "", r.ma_van_don ?? "",
      xemTien && r.tien_cuoc != null ? `cước ${soVN(r.tien_cuoc)}` : "");
  }
  return (
    <div className="bcg__o">
      <span>{NHAN_CACH_GIAO[r.loai] ?? r.loai}</span>
      {phu.filter(Boolean).map((m) => <small key={m}>{m}</small>)}
    </div>
  );
}
