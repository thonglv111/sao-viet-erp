// Ngăn chi tiết của màn Xếp lịch. Vỏ NganPhai chung: đầu ngăn cố định, ba tab Vật tư / Công đoạn /
// Lịch sử, cột thông tin lệnh bên phải (nói một lần, đứng yên khi đổi tab), kéo mép trái để rộng ra.
// Đầu ngăn có chip tình trạng và lý do chưa đẩy được. Lệnh đẩy được có nút Đẩy ngay ở chân ngăn; lệnh
// đã đẩy có Thu hồi và Đẩy cập nhật. Chỉ vẽ: dữ liệu và việc ghi do màn cha lo.
import { useState } from "react";
import type { ReactNode } from "react";

import type { XlDongBan, XlGoiPhatHanh, XlLichSu, XlNganHen as NganData } from "../api/client";
import { ChipTT, type MauTT } from "../components/LuoiDs";
import { NganPhai } from "./ke-toan/shared/NganPhai";
import { chipTinhTrang, maCungCum, ngayGioDu, ngayNgan, tenMon } from "./XlBan";

const so = (n: number) => n.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
const MAU_VT: Record<string, MauTT> = { khong_can: "xam", du: "la", thieu: "do", chua_giu: "vang", khong_ro: "xam" };

/** "08/11 16:20" — cột Lúc của Lịch sử. */
function lucNgan(s: string): string {
  return `${s.slice(8, 10)}/${s.slice(5, 7)} ${s.slice(11, 16)}`;
}

/** Số đã giữ: chưa giữ gì thì số 0 mờ, để mắt bắt ngay ô có số. */
function DaGiu({ n }: { n: number }) {
  return n > 0 ? <>{so(n)}</> : <span className="lds-mu3">0</span>;
}

export function XlNganHen({
  ngan, dong, lichSu, goi, dangTai, loi, duyetDuoc, dangGhi,
  onDay, onThuHoi, onCapNhat, onMoHoSo, onDong, len, xuong,
}: {
  ngan: NganData | null;
  /** Dòng của lệnh trên lưới: tình trạng đẩy, lý do chưa đẩy được, các lệnh cùng cụm. */
  dong?: XlDongBan;
  lichSu: XlLichSu[] | null;
  /** Gói đang chạy dưới xưởng — chỉ cần cho lệnh đã đẩy (Thu hồi / Đẩy cập nhật). */
  goi: XlGoiPhatHanh | null;
  dangTai: boolean;
  loi: boolean;
  duyetDuoc: boolean;
  dangGhi: boolean;
  onDay?: () => void;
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
  const cho = d && !daDay && dong ? dong : null;
  const cung = cho ? maCungCum(cho) : [];
  const chip = cho ? chipTinhTrang(cho) : null;
  // Thiếu món nào, giữ được bao nhiêu thì bảng Vật tư bên dưới đã nói; dải lý do chỉ nói điều bảng không có.
  const lyDo = cho && !cho.can_tick && (cho.tinh_trang_day === "du" || cho.tinh_trang_day === "khong_can")
    ? cho.ly_do_khong_tick : null;

  let chan: ReactNode;
  if (d && duyetDuoc && daDay) {
    chan = (
      <div className="xh-chan-ngan">
        <button type="button" className="btn btn--ghost xh-nut-do" disabled={dangGhi || goi?.cho_phep_thu_hoi === false}
          title={goi?.cho_phep_thu_hoi === false ? "Đã có việc bắt đầu chạy, chỉ còn đường Đẩy cập nhật" : undefined}
          onClick={onThuHoi}>Thu hồi</button>
        <button type="button" className="btn btn--ghost" disabled={dangGhi || !goi?.cho_phep_cap_nhat} onClick={onCapNhat}>Đẩy cập nhật</button>
      </div>
    );
  } else if (d && duyetDuoc && cho?.can_tick && onDay) {
    chan = (
      <div className="xh-chan-ngan">
        <button type="button" className="btn btn--accent" disabled={dangGhi} onClick={onDay}>
          {cung.length > 0 ? `Đẩy cả cụm ${cung.length + 1} lệnh` : "Đẩy lệnh này"}
        </button>
      </div>
    );
  }

  const thongTin: [string, ReactNode][] = d ? [
    ["Sản phẩm", d.san_pham],
    ["Khách hàng", d.khach],
    ["Số lượng", `${so(d.so_luong)} ${d.don_vi ?? ""}`.trim()],
    ["Hạn giao", d.han_giao ? (
      <span className={cho?.qua_han_ngay ? "lds-do" : cho?.con_ngay != null ? "lds-cam" : undefined}>
        {ngayGioDu(d.han_giao)}
        {cho?.qua_han_ngay ? <span className="xh-han-phu">quá {cho.qua_han_ngay} ngày</span>
          : cho?.con_ngay != null ? <span className="xh-han-phu">{cho.con_ngay === 0 ? "hôm nay" : `còn ${cho.con_ngay} ngày`}</span> : null}
      </span>
    ) : null],
    ["Đẩy lúc", daDay ? ngayGioDu(d.luc_day) : null],
    ["Đẩy cùng lệnh", cung.length > 0 ? cung.map((m) => <span key={m} className="xh-dong">{m}</span>) : null],
  ] : [];

  return (
    <NganPhai
      duongDan="Xếp lịch"
      tieuDe={d?.ma ?? (loi ? "Không mở được lệnh" : "Đang tải")}
      the={d ? (
        <>
          {d.is_rush && <span className="lds-tag lds-do xh-gap">Gấp</span>}
          {chip && <ChipTT mau={chip.mau}>{chip.chu}</ChipTT>}
        </>
      ) : undefined}
      hanhDong={onMoHoSo && d ? <button type="button" className="lds-btn" onClick={onMoHoSo}>Hồ sơ lệnh</button> : undefined}
      canhBao={lyDo ? <p className="xh-ly-do-cho">{lyDo}</p> : undefined}
      tabs={[{ id: "vt", nhan: "Vật tư" }, { id: "cd", nhan: "Công đoạn" }, { id: "ls", nhan: "Lịch sử" }]}
      tab={tab}
      onTab={setTab}
      chan={chan}
      len={len}
      xuong={xuong}
      onDong={onDong}
      cot={d ? (
        <dl className="xh-tt">
          {thongTin.filter(([, v]) => v).map(([nhan, v]) => <div key={nhan}><dt>{nhan}</dt><dd>{v}</dd></div>)}
        </dl>
      ) : undefined}
    >
      {!d ? (
        <p className="xh-ghi">{loi ? "Không tải được lệnh này." : dangTai ? "Đang tải…" : ""}</p>
      ) : (
        <>
          {tab === "vt" && (ngan!.vat_tu.length === 0 ? <p className="xh-ghi">Lệnh không cần vật tư nào.</p> : (
            <div className="lds-bang">
              <table className="lds-g xh-vt" style={{ minWidth: 810 }}>
                <colgroup>
                  <col /><col style={{ width: 104 }} /><col style={{ width: 122 }} /><col style={{ width: 146 }} />
                  <col style={{ width: 118 }} /><col style={{ width: 196 }} />
                </colgroup>
                <thead>
                  <tr>
                    <th>Vật tư</th><th className="n">Cần</th><th className="n">Đã giữ trong kho</th>
                    <th className="n">Đã giữ hàng đang về</th><th>Tình trạng</th><th>Hàng về</th>
                  </tr>
                </thead>
                <tbody>
                  {ngan!.vat_tu.map((v, i) => (
                    <tr key={`${v.ten}-${i}`}>
                      <td>{tenMon(v)}</td>
                      <td className="n">{so(v.can)}{v.don_vi && <span className="lds-u">{v.don_vi}</span>}</td>
                      <td className="n"><DaGiu n={v.da_giu_kho} /></td>
                      <td className="n"><DaGiu n={v.da_giu_dang_ve} /></td>
                      <td><ChipTT mau={MAU_VT[v.tinh_trang] ?? "xam"}>{v.chu}</ChipTT></td>
                      <td>
                        {v.ve ? <>{ngayNgan(v.ve.ngay)}{v.ve.ma_mua && <span className="lds-u">{v.ve.ma_mua}</span>}</>
                          : v.tinh_trang === "thieu" ? <span className="lds-mu3">Chưa có ngày về</span> : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}

          {tab === "cd" && (ngan!.cong_doan.length === 0 ? <p className="xh-ghi">Lệnh chưa có công đoạn.</p> : (
            <div className="lds-bang">
              <table className="lds-g">
                <colgroup><col style={{ width: 60 }} /><col /><col style={{ width: 200 }} /><col style={{ width: 130 }} /></colgroup>
                <thead><tr><th>Bước</th><th>Công đoạn</th><th>Bộ phận nhận</th><th className="n">Số lượng</th></tr></thead>
                <tbody>
                  {ngan!.cong_doan.map((c) => (
                    <tr key={c.buoc}>
                      <td>{c.buoc}</td>
                      <td>{c.ten}</td>
                      <td>{c.bo_phan ?? <span className="lds-cam">Chưa có bộ phận</span>}</td>
                      <td className="n">{so(c.so_luong)}{c.don_vi && <span className="lds-u">{c.don_vi}</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}

          {tab === "ls" && (!lichSu ? <p className="xh-ghi">Đang tải…</p>
            : lichSu.length === 0 ? <p className="xh-ghi">Chưa có việc nào.</p> : (
              <div className="lds-bang">
                <table className="lds-g xh-ls">
                  <colgroup><col style={{ width: 110 }} /><col style={{ width: 150 }} /><col /></colgroup>
                  <thead><tr><th>Lúc</th><th>Người</th><th>Việc</th></tr></thead>
                  <tbody>
                    {lichSu.map((x, i) => (
                      <tr key={`${x.luc}-${i}`}>
                        <td>{lucNgan(x.luc)}</td>
                        <td>{x.nguoi}</td>
                        <td>{x.viec}{x.chi_tiet && <span className="xh-ls__ct">{x.chi_tiet}</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
        </>
      )}
    </NganPhai>
  );
}
