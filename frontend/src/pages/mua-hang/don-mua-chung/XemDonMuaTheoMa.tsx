// Ngăn đơn mua CHỈ XEM, mở theo mã (25/12/2026): Phiếu chi, Công nợ phải trả và liên kết cũ tới màn
// "Đơn mua hàng" của Kế toán đã gỡ. Máy chủ gác người được đọc và không mở cửa ghi nào.
import { useCallback, useEffect, useState } from "react";

import { ApiError, api, type PurchaseRequestRow } from "../../../api/client";
import { useAuth } from "../../../auth/useAuth";
import { useCan } from "../../../auth/permissions";
import { NganPhai } from "../../ke-toan/shared/NganPhai";
import type { NavigateFn } from "../../../components/AppShell";
import { useNapTenDonVi } from "../../tenDonVi";
import { useMoLenh } from "../mua-cho/OMuaCho";
import { NganDonMua } from "./NganDonMua";
import "../../accounting.css";
import "../../purchase.css";
import "../../ke-toan/ke-toan.css";

export function XemDonMuaTheoMa({
  code,
  navigate,
  onDong,
  onMoChoChi,
  tang,
}: {
  code: string;
  navigate: NavigateFn;
  onDong: () => void;
  /** Màn Phiếu chi tự chuyển tab của mình; vắng = đi sang màn Phiếu chi. */
  onMoChoChi?: (code: string) => void;
  /** 1 = mở chồng lên một ngăn đang mở. */
  tang?: number;
}) {
  const { token } = useAuth();
  const can = useCan();
  useNapTenDonVi();
  const moLenh = useMoLenh(can("san_xuat", "read") ? navigate : undefined);
  const [row, setRow] = useState<PurchaseRequestRow | null>(null);
  const [loi, setLoi] = useState<string | null>(null);

  const tai = useCallback(() => {
    if (!token) return;
    api.purchaseRequests
      .getTheoMa(token, code)
      .then((r) => {
        setRow(r);
        setLoi(null);
      })
      .catch((e) => setLoi(e instanceof ApiError ? e.message : "Không tải được đơn mua."));
  }, [token, code]);
  useEffect(tai, [tai]);

  if (!row) {
    return (
      <NganPhai duongDan="Đơn mua" tieuDe={code} onDong={onDong} tang={tang}>
        {loi ? <div className="banner banner--error" role="alert">{loi}</div> : <p>Đang tải…</p>}
      </NganPhai>
    );
  }
  return (
    <NganDonMua
      key={row.id}
      row={row}
      duongDan="Đơn mua"
      tabDau="mh"
      suaDuoc={false}
      tang={tang}
      openYcmh={
        can("yeu_cau_mua_hang", "read")
          ? (ma) => navigate("yeu-cau-mua-hang", { focusRequestCode: ma })
          : undefined
      }
      onMoLenh={moLenh}
      onMoChoChi={
        can("phieu_chi", "read")
          ? () => {
              onDong();
              if (onMoChoChi) onMoChoChi(row.code);
              else navigate("ke-toan-phieu-chi", { focusChoChiCode: row.code });
            }
          : undefined
      }
      onDoi={setRow}
      onLoi={setLoi}
      onDong={onDong}
    />
  );
}

/** Liên kết cũ tới màn "Đơn mua hàng" của Kế toán: có mã đơn thì vào Mua hàng (nếu có quyền) hoặc mở
 *  ngăn chỉ xem; không có mã thì đưa về màn người đó đang dùng được. */
export function LienKetDonMuaCu({
  code,
  openDonMuaId,
  coQuyen,
  navigate,
}: {
  code: string | null;
  /** Kèm id thì màn Mua hàng mở luôn ngăn đơn. */
  openDonMuaId?: number;
  /** Các khoá quyền người dùng Xem được. */
  coQuyen: ReadonlySet<string>;
  navigate: NavigateFn;
}) {
  const muaHang = coQuyen.has("thu_mua");
  const veMan = muaHang
    ? "mua-hang"
    : coQuyen.has("phieu_chi")
      ? "ke-toan-phieu-chi"
      : coQuyen.has("cong_no_phai_tra")
        ? "ke-toan-cong-no"
        : "cong-viec";
  const chuyenNgay = muaHang || !code;
  useEffect(() => {
    if (chuyenNgay) navigate(veMan, muaHang && code ? { focusRequestCode: code, openDonMuaId } : undefined);
  }, [chuyenNgay, veMan, muaHang, code, openDonMuaId, navigate]);
  if (chuyenNgay || !code) return null;
  return <XemDonMuaTheoMa code={code} navigate={navigate} onDong={() => navigate(veMan)} />;
}
