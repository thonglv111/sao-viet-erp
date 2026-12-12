// Ngăn chi tiết của màn Xếp lịch. Vỏ NganPhai chung: đầu ngăn cố định, ba tab Vật tư / Công đoạn /
// Lịch sử, kéo mép trái để rộng ra. Trả lời "vì sao lệnh này chưa đẩy được, thiếu cái gì". Lệnh đã đẩy
// có Thu hồi và Đẩy cập nhật ở chân ngăn. Chỉ vẽ: dữ liệu và việc ghi do màn cha lo.
import { useState } from "react";

import type { XlGoiPhatHanh, XlLichSu, XlNganHen as NganData } from "../api/client";
import { NganPhai } from "./ke-toan/shared/NganPhai";
import { ngayGioDu, ngayNgan } from "./XlBan";

const so = (n: number) => n.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
const lopChip: Record<string, string> = { khong_can: "xam", du: "la", thieu: "do", chua_giu: "vang", khong_ro: "do" };

/** "08/11 16:20" — cột Lúc của Lịch sử. */
function lucNgan(s: string): string {
  return `${s.slice(8, 10)}/${s.slice(5, 7)} ${s.slice(11, 16)}`;
}

export function XlNganHen({
  ngan, lichSu, goi, dangTai, loi, duyetDuoc, dangGhi,
  onThuHoi, onCapNhat, onMoHoSo, onDong, len, xuong,
}: {
  ngan: NganData | null;
  lichSu: XlLichSu[] | null;
  /** Gói đang chạy dưới xưởng — chỉ cần cho lệnh đã đẩy (Thu hồi / Đẩy cập nhật). */
  goi: XlGoiPhatHanh | null;
  dangTai: boolean;
  loi: boolean;
  duyetDuoc: boolean;
  dangGhi: boolean;
  onThuHoi: () => void;
  onCapNhat: () => void;
  onMoHoSo?: () => void;
  onDong: () => void;
  len?: () => void;
  xuong?: () => void;
}) {
  const [tab, setTab] = useState("vt");
  const d = ngan?.dau ?? null;
  const daDay = !!d && (d.trang_thai === "da_phat_hanh" || d.trang_thai === "da_dong");

  const chan = d && duyetDuoc && daDay ? (
    <div className="xh-chan-ngan">
      <button type="button" className="xa-btn xa-btn--do" disabled={dangGhi || goi?.cho_phep_thu_hoi === false}
        title={goi?.cho_phep_thu_hoi === false ? "Đã có việc bắt đầu chạy, chỉ còn đường Đẩy cập nhật" : undefined}
        onClick={onThuHoi}>Thu hồi</button>
      <button type="button" className="xa-btn" disabled={dangGhi || !goi?.cho_phep_cap_nhat} onClick={onCapNhat}>Đẩy cập nhật</button>
    </div>
  ) : undefined;

  return (
    <NganPhai
      duongDan="Xếp lịch"
      tieuDe={d?.ma ?? (loi ? "Không mở được lệnh" : "Đang tải")}
      the={d?.is_rush ? <span className="xh-chip xh-chip--gap">Gấp</span> : undefined}
      hanhDong={onMoHoSo && d ? <button type="button" className="xa-btn" onClick={onMoHoSo}>Hồ sơ lệnh</button> : undefined}
      tabs={[{ id: "vt", nhan: "Vật tư" }, { id: "cd", nhan: "Công đoạn" }, { id: "ls", nhan: "Lịch sử" }]}
      tab={tab}
      onTab={setTab}
      chan={chan}
      len={len}
      xuong={xuong}
      onDong={onDong}
    >
      {!d ? (
        <p className="xh-mo">{loi ? "Không tải được lệnh này." : dangTai ? "Đang tải" : ""}</p>
      ) : (
        <>
          <dl className="xh-tt">
            <dt>Sản phẩm</dt><dd>{d.san_pham || "—"}</dd>
            <dt>Khách hàng</dt><dd>{d.khach ?? "—"}</dd>
            <dt>Số lượng</dt><dd>{so(d.so_luong)} {d.don_vi ?? ""}</dd>
            <dt>Hạn giao khách</dt><dd>{d.han_giao ? ngayGioDu(d.han_giao) : "—"}</dd>
            {daDay && (<><dt>Đẩy lúc</dt><dd>{ngayGioDu(d.luc_day)}</dd></>)}
          </dl>

          {tab === "vt" && (
            ngan!.vat_tu.length === 0 ? <p className="xh-mo xh-ghi">Lệnh không cần vật tư nào.</p>
              : (
                <table className="xh-vt">
                  <thead>
                    <tr><th>Vật tư</th><th className="num">Cần</th><th className="num">Đã giữ trong kho</th><th className="num">Đã giữ hàng đang về</th><th>Tình trạng</th></tr>
                  </thead>
                  <tbody>
                    {ngan!.vat_tu.map((v, i) => (
                      <tr key={`${v.ten}-${i}`}>
                        <td>{v.ten}{v.kho_rong && v.kho_dai ? ` ${v.kho_rong} × ${v.kho_dai}` : ""}</td>
                        <td className="num">{so(v.can)} {v.don_vi ?? ""}</td>
                        <td className="num">{so(v.da_giu_kho)}</td>
                        <td className="num">{so(v.da_giu_dang_ve)}</td>
                        <td>
                          <span className={`xh-chip xh-chip--${lopChip[v.tinh_trang] ?? "xam"}`}><span className="xh-dot" />{v.chu}</span>
                          {v.ve && <span className="xh-phu">về {ngayNgan(v.ve.ngay)}{v.ve.ma_mua ? ` theo ${v.ve.ma_mua}` : ""}</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )
          )}

          {tab === "ls" && (
            !lichSu ? <p className="xh-mo xh-ghi">Đang tải</p>
              : lichSu.length === 0 ? <p className="xh-mo xh-ghi">Chưa có việc nào.</p>
                : (
                  <table className="xh-vt xh-ls">
                    <thead><tr><th className="c-luc">Lúc</th><th className="c-ng">Người</th><th>Việc</th></tr></thead>
                    <tbody>
                      {lichSu.map((x, i) => (
                        <tr key={`${x.luc}-${i}`}>
                          <td>{lucNgan(x.luc)}</td>
                          <td>{x.nguoi ?? "—"}</td>
                          <td>{x.viec}{x.chi_tiet && <span className="xh-phu">{x.chi_tiet}</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )
          )}

          {tab === "cd" && (
            <>
              {ngan!.cong_doan.length === 0 ? <p className="xh-mo xh-ghi">Lệnh chưa có công đoạn.</p> : (
                <table className="xh-vt">
                  <thead><tr><th className="c-b">Bước</th><th>Công đoạn</th><th>Bộ phận nhận</th><th className="num">Số lượng</th></tr></thead>
                  <tbody>
                    {ngan!.cong_doan.map((c) => (
                      <tr key={c.buoc}>
                        <td>{c.buoc}</td>
                        <td>{c.ten}</td>
                        <td>{c.bo_phan ?? <span className="xh-mo">Chưa có bộ phận</span>}</td>
                        <td className="num">{so(c.so_luong)} {c.don_vi ?? ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <p className="xh-mo xh-ghi">Đẩy lệnh thì mỗi bước tới bộ phận nhận. Máy và tổ do bộ phận chọn sau đó, ở Kế hoạch bộ phận.</p>
            </>
          )}
        </>
      )}
    </NganPhai>
  );
}
