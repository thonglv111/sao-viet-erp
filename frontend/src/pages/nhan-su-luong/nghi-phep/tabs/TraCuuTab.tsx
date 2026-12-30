// Tab "Tất cả đơn": tra cứu mọi đơn trong phạm vi được xem. Quyết đơn ở ngăn (người đang giữ việc) hay ở
// Công việc, không quyết ngay trên bảng.
import { NutChoDuyet } from "../../don/NutChoDuyet";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { api, type LeaveRequest } from "../../../../api/client";
import { trangHopLe } from "../../../../components/Pager";
import { PhanTrangDayDu } from "../../../../components/PhanTrangDayDu";
import { ThanhLoc } from "../../../thanh-loc/ThanhLoc";
import { thamSoKy } from "../../../thanh-loc/ky-danh-sach";
import { soDaAp } from "../../../thanh-loc/thanh-loc";
import { TAB_DON_HUY, dkTabDon, mucLocNhanh, tabTrangThai, useLocTab } from "../../dieu-kien-don";
import { ChonCot, LocNhanhTrangThai, useCauHinhLuoi } from "../../../../components/LuoiDs";
import {
  LOC_NP_TRONG,
  MAN_NGHI_PHEP,
  MOC_NP,
  locNghiPhepLenUrl,
  locNghiPhepTuUrl,
  thamSoLocNghiPhep,
  useDieuKienDuyetNghi,
  type LocNghiPhep,
} from "../dieu-kien-nghi-phep";
import { fmtDate } from "../../../../utils/format";
import { cotDonNghi, LeaveTable } from "../components/LeaveTable";
import { PAGE_SIZE } from "../shared/constants";
import { errMsg } from "../shared/helpers";
import { LyDoDialog, dangXinHuy } from "../../xin-huy/XinHuy";
import { useDonMo } from "../../don/donMo";
import { NganDonNghi } from "../../don/NganDonNghi";

/** Tóm tắt một đơn nghỉ cho hàng đợi xin hủy / hộp thoại. */
const tomTat = (r: LeaveRequest) =>
  `${r.leave_type_name ?? "Nghỉ"} từ ${fmtDate(r.start_date)} đến ${fmtDate(r.end_date)} (${r.days} ngày)`;

// --- Tab: Tất cả đơn ----------------------------------------------------

const LOAI_CHO = ["nghi_phep", "huy_nghi_phep"];

export function TraCuuTab({ token, dau, onChanged, focusEmployeeId, openDonId, navSeq, onMoCongViec, eventTick }: {
  token: string; onChanged?: () => void; focusEmployeeId?: number;
  /** Mở sẵn ngăn của đơn này (từ Hộp thư, Công việc). */
  openDonId?: number; navSeq?: number;
  onMoCongViec?: () => void;
  /** Hàng đầu màn do trang dựng; phần này chỉ gài nút chính vào bên phải. */
  dau: (phai?: ReactNode) => ReactNode;
  /** Nhích theo mỗi sự kiện real-time — thợ gửi đơn / xin hủy là hàng đợi tự tươi (23/09/2026). */
  eventTick?: number;
}) {
  const [items, setItems] = useState<LeaveRequest[]>([]);
  const [total, setTotal] = useState(0);
  const luoi = useCauHinhLuoi("nghi-phep-duyet");
  const [dem, setDem] = useState<Record<string, number> | null>(null);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(PAGE_SIZE);
  // Kỳ (Ngày tạo / Ngày nghỉ) + trạng thái (thanh tab có số) + Loại nghỉ, Nhân viên, Phòng ban —
  // lọc, đếm, phân trang ở MÁY CHỦ (06/10/2026). ĐỔI LỌC ⇒ VỀ TRANG 1 ngay trong `setLocTab`
  // (không qua effect): làm ở effect thì lượt tải cũ bắn đi với số trang cũ rồi mới tới lượt mới.
  const [locTab, setLocTabGoc] = useLocTab<LocNghiPhep>({
    man: MAN_NGHI_PHEP, tienToUrl: "dy", moc: MOC_NP, mocMacDinh: "tao", ttMacDinh: "",
    locTrong: LOC_NP_TRONG, locTuUrl: locNghiPhepTuUrl, locLenUrl: locNghiPhepLenUrl,
  });
  const setLocTab = (t: typeof locTab) => { setLocTabGoc(t); setPage(1); };
  const dieuKien = useDieuKienDuyetNghi();
  // Liên thông từ Hồ sơ NV: áp điều kiện Nhân viên + xem TẤT CẢ trạng thái (không chỉ chờ duyệt).
  useEffect(() => {
    if (focusEmployeeId) setLocTab({ ...locTab, tt: "", loc: { ...locTab.loc, nv: focusEmployeeId } });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusEmployeeId]);
  const status = locTab.tt;
  const coLoc = locTab.ky.loai !== "tat_ca" || soDaAp(dieuKien, locTab.loc) > 0;
  const khoaLoc = JSON.stringify({
    ...thamSoKy(locTab.ky),
    ...thamSoLocNghiPhep(locTab.loc),
    status: status || undefined,
  });
  const luotTai = useRef(0);
  /** Lỗi TẢI hàng đợi — ô nhớ RIÊNG, chỉ nó mới được thay chỗ của bảng. */
  const [listError, setListError] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  // Người duyệt hủy thẳng đơn ĐÃ DUYỆT — bắt buộc ghi lý do để người lao động biết.
  const [huyDon, setHuyDon] = useState<LeaveRequest | null>(null);
  const [huyBusy, setHuyBusy] = useState(false);
  const [huyErr, setHuyErr] = useState<string | null>(null);
  const load = useCallback(() => {
    const luot = ++luotTai.current;
    setLoadingList(true);
    setListError(null);
    // MỌI điều kiện (kể cả 1 nhân viên liên thông từ Hồ sơ NV) lọc Ở MÁY CHỦ — lọc trên mảng đã
    // tải + phân trang thì đơn nằm ở trang khác là màn báo "chưa có đơn" sai sự thật.
    api.leaves.list(token, { ...JSON.parse(khoaLoc), page, size })
      .then((r) => {
        if (luot !== luotTai.current) return;
        setItems(r.items);
        setTotal(r.total);
        setDem(r.dem_theo_tab ?? null);
        const trangCanVe = trangHopLe(page, r.total, size);
        if (trangCanVe !== null) setPage(trangCanVe);
      })
      .catch((e) => { if (luot === luotTai.current) { setItems([]); setTotal(0); setListError(errMsg(e)); } })
      .finally(() => { if (luot === luotTai.current) setLoadingList(false); });
  }, [token, khoaLoc, page, size]);
  useEffect(() => { load(); }, [load, eventTick]);

  const shown = items;
  const { don, mo, dong, taiLai } = useDonMo<LeaveRequest>(token, "leaves", openDonId, navSeq);
  useEffect(() => { taiLai(); }, [eventTick, taiLai]);
  const daDoi = () => { load(); taiLai(); onChanged?.(); };
  async function huyThang(lyDo: string) {
    if (!huyDon) return;
    setHuyBusy(true); setHuyErr(null);
    try {
      await api.leaves.cancel(token, huyDon.id, lyDo);
      setHuyDon(null); daDoi();
    } catch (e) { setHuyErr(errMsg(e)); } finally { setHuyBusy(false); }
  }
  return (
    <>
      {dau(onMoCongViec && <NutChoDuyet token={token} loai={LOAI_CHO} onMo={onMoCongViec} tick={items} />)}
      <section className="lds-loc">
        <LocNhanhTrangThai dang={status} onChon={(tt) => setLocTab({ ...locTab, tt })} muc={mucLocNhanh(dem, TAB_DON_HUY)} />
        <div className="lds-loc__thanh tl-thanh">
          <ThanhLoc
            ky={locTab.ky}
            moc={MOC_NP}
            onKy={(ky) => setLocTab({ ...locTab, ky })}
            dieuKien={dkTabDon(dieuKien, tabTrangThai(dem, TAB_DON_HUY))}
            loc={locTab}
            onLoc={setLocTab}
          />
          <ChonCot cot={cotDonNghi({ showEmployee: true })} {...luoi.chonCot} />
        </div>
      </section>
      <LeaveTable items={shown} showEmployee luoi={luoi}
        onHuyDaDuyet={(r) => { setHuyErr(null); setHuyDon(r); }}
        onRowClick={mo}
        loading={loadingList} listError={listError} onRetry={load}
        emptyTitle={coLoc ? "Không có đơn nào khớp bộ lọc" : "Chưa có đơn xin nghỉ nào"}
        emptySub={coLoc ? "Đổi kỳ hoặc bỏ bớt điều kiện lọc ở trên." : "Thử chọn tab trạng thái khác."}
        // Giữ chân trong lúc tải trang kế (nút đã khoá qua `loading`) — ẩn đi rồi hiện lại thì
        // dãy số trang nhảy khỏi chỗ con trỏ.
        chan={!listError && total > 0 && (
          <PhanTrangDayDu
            trang={page} size={size} tong={total} soDong={shown.length}
            loading={loadingList}
            donVi="đơn"
            onTrang={setPage}
            onSize={(n) => { setSize(n); setPage(1); }}
            ariaLabel="Phân trang đơn nghỉ"
          />
        )} />
      <LyDoDialog
        open={huyDon !== null}
        title="Hủy đơn đã duyệt"
        message={huyDon ? `Đơn của ${huyDon.employee_name ?? `NV#${huyDon.employee_id}`}: ${tomTat(huyDon)}. Người lao động được báo ngay kèm lý do.` : undefined}
        label="Lý do hủy"
        placeholder="vd: tổ cần người, đã báo trực tiếp"
        confirmLabel="Hủy đơn"
        danger
        busy={huyBusy}
        error={huyErr}
        onConfirm={huyThang}
        onCancel={() => setHuyDon(null)}
      />
      {don && (
        <NganDonNghi token={token} don={don} onDong={dong} onThayDoi={daDoi}
          nut={don.status === "approved" && !dangXinHuy(don.yeu_cau_huy) ? (_, choQuyet) => choQuyet ? null : (
            <button type="button" className="btn btn--secondary" onClick={() => { setHuyErr(null); setHuyDon(don); }}>
              Hủy đơn đã duyệt
            </button>
          ) : undefined} />
      )}
    </>
  );
}
