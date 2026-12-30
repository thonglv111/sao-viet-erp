// Ngăn chi tiết một việc thuê gia công: số chính ở đầu, tab Các lần ghi (mới trước, huỷ được lần cuối)
// và tab Thông tin lệnh. Nút của việc kế tiếp giống nút trên dòng.
import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import { tgcApi, type TgcLanGhi, type TgcNut, type TgcViec, type TgcViecChiTiet } from "../../api/thueGiaCong";
import { useAuth } from "../../auth/useAuth";
import { ChipTT, CuonLuoi } from "../../components/LuoiDs";
import { NganPhai } from "../ke-toan/shared/NganPhai";
import { ngayDayDu, ngayGioDayDu } from "../loc-san-xuat/ngay";
import { nhanChang } from "../lsxBuoc";
import { MAU_TINH_TRANG, mocDaVe, NHAN_NUT, nutCuaDong, so, tien, type QuyenTgc } from "./tgc";

const TEN_LAN: Record<TgcLanGhi["loai"], string> = {
  dat: "Đặt nhà gia công", di: "Mang đi", nhan: "Nhận về", xong: "Chốt xong", tra: "Trả tiền",
};

const soTo = (l: TgcLanGhi) => l.hang.filter((h) => !h.ten);

/** Phần chữ của một lần ghi — số hàng đã nằm ở các cột số. */
function chiTiet(l: TgcLanGhi): string[] {
  if (l.loai === "dat") return l.nha_ten ? [l.nha_ten] : [];
  if (l.loai === "di") return l.hang.filter((h) => h.ten).map((h) => `${h.ten} ${so(h.so_luong)} ${h.don_vi_ten}`);
  if (l.loai === "tra") return l.so_tien != null ? [tien(l.so_tien)] : [];
  if (l.noi_ve === "xuong") return [l.dich_ten ? `Về bước ${l.dich_ten}` : "Về xưởng"];
  if (l.noi_ve === "kho") return ["Về kho thành phẩm"];
  if (l.noi_ve === "khach") return [`Khách nhận ngày ${ngayDayDu(l.ngay_khach_nhan)}`];
  return [];
}

function ODonVi({ sl, dv }: { sl: number | null; dv: string }) {
  return <td className="n">{sl != null && sl > 0 && <>{so(sl)}<span className="lds-u">{dv}</span></>}</td>;
}

/** Sổ các lần ghi, mới trước: mỗi lần một dòng, số đứng thẳng cột. Cột Hỏng, Hụt chỉ có khi đã phát sinh. */
function BangLanGhi({ v, dv, huyDuoc, onHuy }: { v: TgcViecChiTiet; dv: string; huyDuoc: boolean; onHuy: () => void }) {
  const coHong = v.lan_ghi.some((l) => (l.hong ?? 0) > 0);
  const coHut = v.lan_ghi.some((l) => (l.hut ?? 0) > 0);
  const rong = [136, 140, 124, ...(coHong ? [92] : []), ...(coHut ? [92] : []), 220, 140, 130, 72];
  return (
    <div className="lds-bang">
      <CuonLuoi>
        <table className="lds-g" style={{ minWidth: rong.reduce((a, b) => a + b, 0) }}>
          <colgroup>{rong.map((w, i) => <col key={i} style={{ width: w }} />)}</colgroup>
          <thead>
            <tr>
              <th>Lúc</th><th>Việc đã làm</th><th className="n">Số lượng</th>
              {coHong && <th className="n">Hỏng</th>}
              {coHut && <th className="n">Hụt</th>}
              <th>Chi tiết</th><th>Số phiếu</th><th>Người ghi</th><th aria-label="Huỷ" />
            </tr>
          </thead>
          <tbody>
            {v.lan_ghi.map((l, i) => {
              const btp = soTo(l);
              const ct = chiTiet(l);
              return (
                <tr key={`${l.loai}-${l.ma ?? ""}-${i}`}>
                  <td>{ngayGioDayDu(l.luc)}</td>
                  <td>{TEN_LAN[l.loai]}</td>
                  {l.loai === "di"
                    ? <ODonVi sl={btp.reduce((a, h) => a + h.so_luong, 0)} dv={btp[0]?.don_vi_ten ?? ""} />
                    : <ODonVi sl={l.dat} dv={dv} />}
                  {coHong && <ODonVi sl={l.hong} dv={dv} />}
                  {coHut && <ODonVi sl={l.hut} dv={dv} />}
                  <td className="tgc-ct">{ct.map((x, k) => <span key={k}>{x}</span>)}</td>
                  <td>{l.ma}</td>
                  <td title={l.nguoi_ten ?? undefined}>{l.nguoi_ten}</td>
                  <td className="lds-nut">
                    {l.la_cuoi && l.loai !== "tra" && huyDuoc && (
                      <button type="button" className="btn btn--ghost" disabled={!!v.ly_do_khong_huy}
                        title={v.ly_do_khong_huy ?? undefined} onClick={onHuy}>{l.loai === "xong" ? "Mở lại" : "Huỷ"}</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </CuonLuoi>
    </div>
  );
}

function ThongTinLenh({ v, dv, onMoLenh }: { v: TgcViecChiTiet; dv: string; onMoLenh?: (lsxId: number) => void }) {
  return (
    <>
      {v.lenh.map((l) => (
        <dl key={l.lsx_id} className="tgc-tt">
          <dt>Lệnh</dt>
          <dd>{onMoLenh ? <button type="button" className="lds-lk" onClick={() => onMoLenh(l.lsx_id)}>{l.lsx_ma}</button> : l.lsx_ma}</dd>
          <dt>Đơn hàng</dt><dd>{l.don_hang_ma}</dd>
          <dt>Khách hàng</dt><dd>{l.khach_hang}</dd>
          <dt>Mặt hàng</dt><dd>{l.mat_hang}</dd>
          {v.lenh.length === 1 && v.so_luong != null && <><dt>Số lượng</dt><dd>{so(v.so_luong)} {dv}</dd></>}
          <dt>Hạn giao</dt><dd>{ngayDayDu(l.han_giao)}</dd>
        </dl>
      ))}
    </>
  );
}

export function ViecNgan({ viecId, tick, quyen, onDong, onThaoTac, onSua, onHuy, onMoLenh, len, xuong }: {
  viecId: number;
  /** Đổi là nạp lại (vừa thao tác, hoặc máy chủ báo có thay đổi). */
  tick: number;
  quyen: QuyenTgc;
  onDong: () => void;
  onThaoTac: (nut: TgcNut, v: TgcViec) => void;
  onSua: (v: TgcViec) => void;
  onHuy: (v: TgcViecChiTiet) => void;
  onMoLenh?: (lsxId: number) => void;
  len?: () => void;
  xuong?: () => void;
}) {
  const { token } = useAuth();
  const [v, setV] = useState<TgcViecChiTiet | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [tab, setTab] = useState("lan");

  const nap = useCallback(() => {
    if (!token) return () => {};
    let song = true;
    tgcApi.viec(token, viecId)
      .then((d) => { if (song) { setV(d); setLoi(null); } })
      .catch((e) => { if (song) setLoi(e instanceof ApiError ? e.message : String(e)); });
    return () => { song = false; };
  }, [token, viecId]);
  useEffect(() => nap(), [nap, tick]);

  if (v == null || loi) {
    return (
      <NganPhai tieuDe={loi ? "Không mở được việc này" : "Đang tải…"} onDong={onDong} len={len} xuong={xuong}>
        {loi && <p className="lds-do" role="alert">{loi}</p>}
      </NganPhai>
    );
  }

  const dv = nhanChang(v.don_vi);
  const chinh = nutCuaDong(v, quyen);
  // Chưa đặt nhà thì chưa có số nào để tóm tắt, cũng chưa có lần ghi: ngăn chỉ là thông tin lệnh.
  const daDat = v.don_dong_id != null;
  const diHang = v.lan_ghi.filter((l) => l.loai === "di").flatMap(soTo);
  const tomTat = !daDat ? undefined : [
    { nhan: "Nhà gia công", giaTri: v.nha_ten },
    { nhan: "Hẹn về", giaTri: !v.ngay_hen_ve ? "Chưa hẹn"
      : v.qua_hen ? <span className="lds-do">{ngayDayDu(v.ngay_hen_ve)}</span> : ngayDayDu(v.ngay_hen_ve) },
    { nhan: "Đơn giá", giaTri: v.don_gia ? `${so(v.don_gia)} đ/${dv}` : "Chưa có" },
    { nhan: "Tiền công", giaTri: v.dat > 0 ? tien(v.tien_cong) : "Chưa có hàng về" },
    ...(diHang.length > 0 || v.co_nhan ? [
      v.kieu === "tron_goi"
        ? { nhan: "Giấy", giaTri: v.xuong_cap_giay ? "Xưởng cấp" : "Nhà gia công tự lo" }
        : { nhan: "Đã mang đi", giaTri: `${so(diHang.reduce((a, h) => a + h.so_luong, 0))} ${diHang[0]?.don_vi_ten ?? ""}` },
      { nhan: "Đã về", giaTri: `${so(v.dat)} / ${so(mocDaVe(v))} ${dv}` },
      { nhan: "Hỏng", giaTri: `${so(v.hong)} ${dv}` },
      { nhan: "Hụt", giaTri: `${so(v.hut ?? 0)} ${dv}` },
    ] : []),
  ];
  const suaDuoc = quyen.sua && daDat && v.tinh_trang !== "xong";
  return (
    <NganPhai
      duongDan={<>Thuê gia công</>}
      tieuDe={v.ten_viec}
      the={<ChipTT mau={MAU_TINH_TRANG[v.tinh_trang]}>{v.nhan}</ChipTT>}
      phuDe={!daDat ? undefined : (
        <span className="tgc-viec tgc-viec--ngan">
          {v.bai_ghep_ma && <span>Bài ghép {v.bai_ghep_ma}</span>}
          {v.lenh.map((l) => <span key={l.lsx_id}>{l.lsx_ma}</span>)}
          {v.lenh.length === 1 && <span className="tgc-mu">{v.lenh[0].mat_hang}</span>}
          {v.so_luong != null && <span className="tgc-mu">{so(v.so_luong)} {dv}</span>}
        </span>
      )}
      hanhDong={
        <>
          {chinh && "cho" in chinh && <span className="tgc-mu tgc-ngan-cho">{chinh.cho}</span>}
          {suaDuoc && <button type="button" className="kt-btn" onClick={() => onSua(v)}>Sửa giá, hẹn về</button>}
          {v.nut_phu && quyen.di && <button type="button" className="kt-btn" onClick={() => onThaoTac("di", v)}>Mang đi tiếp</button>}
          {v.ket_thuc_duoc && v.nut !== "ket_thuc" && quyen.ket_thuc && (
            <button type="button" className="kt-btn" onClick={() => onThaoTac("ket_thuc", v)}>{NHAN_NUT.ket_thuc}</button>
          )}
          {chinh && "nut" in chinh && (
            <button type="button" className="kt-btn kt-btn--chinh" onClick={() => onThaoTac(chinh.nut, v)}>{NHAN_NUT[chinh.nut]}</button>
          )}
        </>
      }
      tomTat={tomTat}
      tabs={daDat ? [{ id: "lan", nhan: "Các lần ghi" }, { id: "lenh", nhan: "Thông tin lệnh" }] : undefined}
      tab={tab} onTab={setTab} onDong={onDong} len={len} xuong={xuong}
    >
      {daDat && tab === "lan"
        ? <BangLanGhi v={v} dv={dv} huyDuoc={quyen.huy} onHuy={() => onHuy(v)} />
        : <ThongTinLenh v={v} dv={dv} onMoLenh={onMoLenh} />}
    </NganPhai>
  );
}
