/** Ngăn XEM PHIẾU giao hàng (chỉ đọc), vỏ chung `NganPhai`: đầu ngăn số + trạng thái + In phiếu + Lập hóa
 *  đơn; cột trái khách và thông tin giao; cột phải ba tab Hàng giao, Sổ kho, Nhật ký.
 *  Menu ⋯ có Hủy phiếu; Khách trả hàng khi còn số trả được. Nút chính là việc làm tiếp mà người xem có
 *  quyền. */
import { FilePlus2, Pencil, Phone, Printer, Undo2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../../../api/client";
import { NHAN_CACH_GIAO } from "../../../api/giaoHangHp";
import {
  phieuGiaoHangApi, type PhieuGiaoChiTiet, type PhieuGiaoNhatKy, type PhieuGiaoSoKho,
} from "../../../api/phieuGiaoHang";
import { useCan } from "../../../auth/permissions";
import { useAuth } from "../../../auth/useAuth";
import type { NavigateFn } from "../../../components/AppShell";
import { Button } from "../../../components/Button";
import { ChungTuKhoNoi } from "../../../components/ChungTuKhoNoi";
import { DieuHuongDanhMuc } from "../../danh-muc/dieuHuong";
import { DaiDaSua, DaiTraLai } from "../../../components/duyet/DaiTraLai";
import { ChipDuyet, NutDuyetChungTu, useDuyetChungTu, useManHep } from "../../../components/duyet/NutDuyetChungTu";
import { TabQuyTrinh } from "../../../components/duyet/TabQuyTrinh";
import { ngayVN, soVN } from "../../../components/LuoiDs";
import { useLaDienThoai } from "../../../utils/dienThoai";
import { NganGhi } from "../../ke-toan/hoa-don-ban/NganGhi";
import { ngayGio } from "../../ke-toan/shared/dinhDang";
import { NganPhai } from "../../ke-toan/shared/NganPhai";
import { Dong, KhungHuyPhieu, MenuThaoTac, useHuyPhieu, useTabNho } from "../../ke-toan/shared/NganPhieu";
import { HopKhachTra } from "./HopKhachTra";
import { KhoiYeuCauKho } from "./KhoiYeuCauKho";
import { useMoDon } from "./moDon";
import { PhieuGiaoHangPrint } from "./PhieuGiaoHangPrint";
import { TabHangGiao } from "./TabHangGiao";
import { TrangThaiPhieuGiao } from "./TrangThaiPhieuGiao";
import "../../ke-toan/ke-toan.css";
import "../../ke-toan/shared/hoa-don-chung.css";
import "../../ke-toan/hoa-don-ban/hoa-don-ban.css";
import "../../../components/luoi-ds.css";
import "./phieu-giao.css";

/** Trạng thái còn hàng khách đã nhận chưa ghi hóa đơn hết. */
const CON_GHI_DUOC = ["xuat_mot_phan", "cho_hoa_don", "hoa_don_mot_phan"];

/** Ô cuối của đường duyệt: phiếu giao duyệt xong thì đi sang kho. */
const SAU_DUYET = [{ unit: { id: "kho", title: "Gửi kho xuất" }, title: null }];

export function NganPhieu({
  id, eventTick, navigate, len, xuong, onDong, onDoi, onSua, chiXem = false,
}: {
  id: number;
  eventTick: number;
  navigate?: NavigateFn;
  len?: () => void;
  xuong?: () => void;
  onDong: () => void;
  /** Phiếu vừa đổi từ trong ngăn (ghi hóa đơn) — trang nạp lại bảng và số trên tab. */
  onDoi: () => void;
  /** Mở lại màn lập để sửa phiếu Nháp hoặc Bị trả lại. */
  onSua?: (id: number) => void;
  /** Người duyệt không có ô Xem Phiếu giao hàng: chỉ đọc, chỉ còn nút duyệt. */
  chiXem?: boolean;
}) {
  const { token } = useAuth();
  const can = useCan();
  const coTien = can("phieu_giao_hang", "view_cost");
  const dienThoai = useLaDienThoai();
  const moDon = useMoDon(navigate);
  const [p, setP] = useState<PhieuGiaoChiTiet | null>(null);
  const [soKho, setSoKho] = useState<PhieuGiaoSoKho[] | null>(null);
  const [nhatKy, setNhatKy] = useState<PhieuGiaoNhatKy[] | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [tab, setTab] = useTabNho("phieu-giao-hang", "hang");
  const [dangIn, setDangIn] = useState(false);
  const [dangGhiHd, setDangGhiHd] = useState(false);
  const [phieuKho, setPhieuKho] = useState<number | null>(null);
  const [lamMoi, setLamMoi] = useState(0);
  const [dangTra, setDangTra] = useState(false);
  /** Phiếu vừa đổi từ trong ngăn: nạp lại ngăn (sổ kho, nhật ký) và bảng bên dưới. */
  const vuaDoi = (moi: PhieuGiaoChiTiet) => {
    setP(moi);
    setLoi(null);
    setLamMoi((n) => n + 1);
    onDoi();
  };
  const huy = useHuyPhieu(
    token && p ? (lyDo) => phieuGiaoHangApi.huy(token, id, p.ban_sua, lyDo) : null, vuaDoi);
  const duyet = useDuyetChungTu(token ?? "", "phieu_giao_hang", id, {
    onThayDoi: () => {
      setLamMoi((n) => n + 1);
      onDoi();
    },
  });
  const hep = useManHep();
  // Tab Quy trình chỉ có khi phiếu đã từng đi duyệt.
  const coQuyTrinh = !!duyet.duong?.rounds.length;
  const tabHien = tab === "kho" || tab === "nk" || (tab === "qt" && coQuyTrinh) ? tab : "hang";
  const dongDuyet = p?.dong.map((d) => ({ id: `${d.order_id}-${d.order_line_id}`, ten: d.ten }));
  const nutDuyet = duyet.coNut ? <NutDuyetChungTu duyet={duyet} dong={dongDuyet} /> : null;
  const dangDuyet = p?.trang_thai === "cho_duyet" || p?.trang_thai === "bi_tra_lai";

  const baoLoi = useCallback((e: unknown, cau: string) => setLoi(e instanceof ApiError ? e.message : cau), []);

  useEffect(() => {
    if (!token) return;
    let conHieuLuc = true;
    Promise.all([
      phieuGiaoHangApi.chiTiet(token, id),
      phieuGiaoHangApi.soKho(token, id),
      phieuGiaoHangApi.nhatKy(token, id),
    ])
      .then(([ct, sk, nk]) => {
        if (!conHieuLuc) return;
        setP(ct);
        setSoKho(sk);
        setNhatKy(nk);
        setLoi(null);
      })
      .catch((e) => conHieuLuc && baoLoi(e, "Không tải được phiếu."));
    return () => {
      conHieuLuc = false;
    };
  }, [token, id, eventTick, lamMoi, baoLoi]);

  const lenXe = (dongId: number, lenXeChua: boolean) => {
    if (!token) return;
    phieuGiaoHangApi.lenXe(token, id, dongId, lenXeChua)
      .then((r) => {
        setP(r);
        setLoi(null);
      })
      .catch((e) => baoLoi(e, "Không ghi được."));
  };

  // Cột trái đã ghi Kho xuất: chỉ khi các dòng nằm ở hơn một kho mới cần nói từng dòng.
  const nhieuKho = new Set(soKho?.map((r) => r.kho_id)).size > 1;
  const inDuoc = !chiXem && !!p && p.dong.some((d) => d.so_xuat > 0);
  const lapHd = !chiXem && !!p && can("hoa_don_ban", "create") && CON_GHI_DUOC.includes(p.trang_thai_hien)
    && p.orders.some((o) => !o.chua_ghi_duoc_vi);
  // Một nút, hai chỗ đứng: đầu ngăn trên máy tính, chân ngăn khi màn hẹp.
  const nutLapHd = lapHd ? (
    <Button variant="accent" onClick={() => setDangGhiHd(true)}>
      <FilePlus2 size={15} aria-hidden="true" /> Lập hóa đơn
    </Button>
  ) : null;
  const suaDuoc = !chiXem && !!p && !!onSua && can("phieu_giao_hang", "update") && ["nhap", "bi_tra_lai"].includes(p.trang_thai);
  const xemKho = can("kho", "read");
  const traDuoc = !chiXem && !!p && can("phieu_giao_hang", "handover") && p.dong.some((d) => d.con_tra > 0);
  const menuHuy = !chiXem && !!p && can("phieu_giao_hang", "update") && p.trang_thai !== "da_huy";
  const daRaKho = !!p && p.dong.some((d) => d.so_xuat > 0);

  return (
    <>
      <NganPhai
        lop="pgh-ngan"
        duongDan="Phiếu giao hàng"
        tieuDe={p?.ma ?? "Đang tải…"}
        the={p ? (dangDuyet && duyet.chip ? <ChipDuyet duyet={duyet} /> : <TrangThaiPhieuGiao p={p} />) : undefined}
        // Không có nút thì phải là `undefined`: `false` vẫn dựng khung nút rỗng, chừa khoảng trống.
        hanhDong={inDuoc || lapHd || suaDuoc || traDuoc || menuHuy || (!hep && nutDuyet) ? (
          <>
            {!hep && nutDuyet}
            {menuHuy && (
              <MenuThaoTac muc={[{
                nhan: "Hủy phiếu",
                phu: daRaKho ? `Kho đã xuất hàng nên không hủy được. ${can("phieu_giao_hang", "handover")
                  ? "Dùng Khách trả hàng." : "Khách trả hàng thì nhờ người có ô Khách trả hàng."}`
                  : p.trang_thai === "cho_duyet" ? "Đang chờ duyệt. Rút lại trước rồi mới hủy được."
                  : p.trang_thai === "da_gui_kho" ? "Đề nghị kho hủy theo, hàng trở lại đơn"
                    : "Phiếu còn trong danh sách với dấu Đã hủy",
                nguy: true,
                khoa: daRaKho || p.trang_thai === "cho_duyet",
                onChon: huy.moKhung,
              }]} />
            )}
            {suaDuoc && (
              <Button variant="accent" onClick={() => onSua!(id)}>
                <Pencil size={15} aria-hidden="true" /> Sửa phiếu
              </Button>
            )}
            {inDuoc && (
              <Button variant={lapHd ? "secondary" : "accent"} onClick={() => setDangIn(true)}>
                <Printer size={15} aria-hidden="true" /> In phiếu
              </Button>
            )}
            {traDuoc && (
              <Button variant="secondary" onClick={() => setDangTra(true)}>
                <Undo2 size={15} aria-hidden="true" /> Khách trả hàng
              </Button>
            )}
            {!hep && nutLapHd}
          </>
        ) : undefined}
        chan={hep && (nutDuyet || nutLapHd) ? <>{nutDuyet}{nutLapHd}</> : undefined}
        len={len}
        xuong={xuong}
        onDong={onDong}
        chanDong={huy.goDo}
        cauHoiBo="Bỏ lý do đang gõ?"
      >
        {loi && <p className="lds-do" role="alert">{loi}</p>}
        {coQuyTrinh && <><DaiTraLai duong={duyet.duong} dong={dongDuyet} /><DaiDaSua duong={duyet.duong} /></>}
        {p && huy.mo && (
          <KhungHuyPhieu ma={p.ma} huy={huy} goiY="VD: Khách hẹn lại ngày nhận"
            ghi="Đề nghị kho của phiếu hủy theo và hàng trở lại còn phải giao của đơn. Cần giao lại thì lập phiếu mới." />
        )}
        {p && (
          <div className="pgh-ngan__than">
            <aside className="pgh-trai" aria-label="Thông tin giao">
              <div className="pgh-khoi">
                <span className="pgh-khoi__nhan">Khách hàng</span>
                <span>{p.khach_ten}</span>
                {p.khach_ma_so_thue && <span className="pgh-phu">{`Mã số thuế ${p.khach_ma_so_thue}`}</span>}
                {p.khach_dia_chi && <span className="pgh-phu">{p.khach_dia_chi}</span>}
              </div>
              <KhoiYeuCauKho ds={p.yeu_cau_kho} navigate={navigate} onMoPhieu={setPhieuKho} />
              <dl className="pgh-khoi pgh-kv">
                <Dong nhan="Giao lúc">{ngayVN(p.ngay_giao)}</Dong>
                <Dong nhan="Kho xuất">{p.kho_ten}</Dong>
                <Dong nhan="Người nhận">{p.nguoi_nhan}</Dong>
                <Dong nhan="Điện thoại">{p.sdt_nguoi_nhan}</Dong>
                <Dong nhan="Biển số xe">{p.bien_so_xe}</Dong>
                {p.cach_giao && (
                  <>
                    <Dong nhan="Cách giao">{NHAN_CACH_GIAO[p.cach_giao.loai]}</Dong>
                    <Dong nhan="Người giao">{p.cach_giao.nguoi_giao_ten}</Dong>
                    <Dong nhan="Xe giao">{p.cach_giao.xe_ten}</Dong>
                    <Dong nhan="Vận chuyển">{p.cach_giao.don_vi_vc_ten}</Dong>
                    <Dong nhan="Tiền cước">
                      {p.cach_giao.tien_cuoc == null ? null : `${soVN(p.cach_giao.tien_cuoc)} đ`}
                    </Dong>
                    <Dong nhan="Mã vận đơn">{p.cach_giao.ma_van_don}</Dong>
                  </>
                )}
                <Dong nhan="Địa chỉ giao">{p.dia_chi}</Dong>
                <Dong nhan="Ghi chú">{p.ghi_chu}</Dong>
                <Dong nhan="Người lập">{p.nguoi_lap_ten}</Dong>
                <Dong nhan="Lý do hủy">{p.ly_do_huy}</Dong>
              </dl>
              {dienThoai && p.sdt_nguoi_nhan && (
                <a className="lds-btn" href={`tel:${p.sdt_nguoi_nhan.replace(/\s/g, "")}`}>
                  <Phone size={14} aria-hidden="true" /> Gọi người nhận
                </a>
              )}
            </aside>
            <div className="pgh-phai">
              <div className="kt-ngan__tab" role="tablist">
                {([["hang", "Hàng giao", p.dong.length], ["kho", "Sổ kho", soKho?.length],
                  ...(coQuyTrinh ? [["qt", "Quy trình", undefined] as const] : []),
                  ["nk", "Nhật ký", nhatKy?.length]] as const).map(([k, nhan, dem]) => (
                  <button key={k} type="button" role="tab" aria-selected={k === tabHien}
                    className={k === tabHien ? "on" : undefined} onClick={() => setTab(k)}>
                    {nhan}
                    {dem != null && <span className="kt-dem">{dem}</span>}
                  </button>
                ))}
              </div>

              {tabHien === "hang" && (
                <TabHangGiao p={p} coTien={coTien} moDon={moDon} dienThoai={dienThoai}
                  onLenXe={!chiXem && can("phieu_giao_hang", "update") && ["xuat_mot_phan", "cho_hoa_don"].includes(p.trang_thai_hien)
                    ? lenXe : undefined} />
              )}

              {tabHien === "kho" && (
                <div className="lds-sheet pgh-cuon">
                  <table className="lds-g pgh-so">
                    <thead>
                      <tr>
                        <th>Mặt hàng</th>
                        {p.orders.length > 1 && <th className="pgh-c-don">Đơn bán</th>}
                        <th className="pgh-c-don">Phiếu kho</th>
                        <th className="pgh-c-ngay">Ngày</th>
                        {nhieuKho && <th className="pgh-c-don">Kho</th>}
                        <th className="pgh-c-lo">Lô</th>
                        <th className="n pgh-c-sl">Nhập</th>
                        <th className="n pgh-c-sl">Xuất</th>
                        <th className="n pgh-c-sl">Tồn sau</th>
                        <th className="pgh-c-dvt">ĐVT</th>
                      </tr>
                    </thead>
                    <tbody>
                      {soKho?.length === 0 && (
                        <tr><td className="lds-trong" colSpan={8 + (p.orders.length > 1 ? 1 : 0)}>Kho chưa ghi sổ dòng nào cho phiếu này.</td></tr>
                      )}
                      {soKho?.map((r, i) => (
                        <tr key={`${r.voucher_id}-${i}`}>
                          <td className="pgh-ten">{r.ten}</td>
                          {p.orders.length > 1 && <td>{r.order_no}</td>}
                          <td>
                            {xemKho
                              ? <button type="button" className="lds-lk" onClick={() => setPhieuKho(r.voucher_id)}>{r.phieu_ma}</button>
                              : r.phieu_ma}
                          </td>
                          <td>{ngayVN(r.ngay)}</td>
                          {nhieuKho && <td className="pgh-ten">{r.kho_ten}</td>}
                          <td className="pgh-ten">{r.ma_lo}</td>
                          <td className="n">{r.loai === "NHAP" ? soVN(r.so_luong) : null}</td>
                          <td className="n">{r.loai === "XUAT" ? soVN(r.so_luong) : null}</td>
                          <td className="n">{soVN(r.ton_sau)}</td>
                          <td>{r.dvt}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {tabHien === "qt" && <TabQuyTrinh {...duyet.tab} sauDuyet={SAU_DUYET} />}

              {tabHien === "nk" && (
                <div className="lds-sheet pgh-cuon">
                  <table className="lds-g pgh-nk">
                    <thead>
                      <tr><th className="pgh-c-luc">Lúc</th><th className="pgh-c-don">Người làm</th><th>Nội dung</th></tr>
                    </thead>
                    <tbody>
                      {nhatKy?.map((r, i) => (
                        <tr key={i}>
                          <td>{ngayGio(r.luc)}</td>
                          <td>{r.nguoi}</td>
                          <td className="pgh-ten">{r.noi_dung}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </NganPhai>
      {dangIn && <PhieuGiaoHangPrint phieuId={id} coTien={coTien} onClose={() => { setDangIn(false); setLamMoi((n) => n + 1); }} />}
      {dangTra && p && token && (
        <HopKhachTra p={p} token={token} onDong={() => setDangTra(false)}
          onXong={(moi) => {
            setDangTra(false);
            vuaDoi(moi);
          }} />
      )}
      {dangGhiHd && p && (
        <NganGhi
          khachSan={p.customer_id != null ? { id: p.customer_id, name: p.khach_ten ?? "" } : null}
          phieuGiaoHangId={id}
          onDong={() => setDangGhiHd(false)}
          onDaGhi={() => {
            setDangGhiHd(false);
            setLamMoi((n) => n + 1);
            onDoi();
          }}
        />
      )}
      {phieuKho != null && token && (
        // Đang đứng ở chính phiếu giao này: số phiếu giao trong chứng từ kho để chữ thường.
        <DieuHuongDanhMuc.Provider value={undefined}>
          <ChungTuKhoNoi mo={{ loai: "phieu", id: phieuKho }} token={token} onClose={() => setPhieuKho(null)} lop="pgh-kho-lop" />
        </DieuHuongDanhMuc.Provider>
      )}
    </>
  );
}
