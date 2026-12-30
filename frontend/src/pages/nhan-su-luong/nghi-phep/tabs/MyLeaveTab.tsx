// Tab "Đơn của tôi" (tách từ pages/NghiPhepPage.tsx).
import { useCallback, useEffect, useState, type ReactNode } from "react";
import {
  api,
  ApiError,
  type LeaveQuota,
  type LeaveRequest,
  type LeaveType,
} from "../../../../api/client";
import { duyetApi } from "../../../../api/duyet";
import { Button } from "../../../../components/Button";
import { ConfirmDialog } from "../../../../components/ConfirmDialog";
import { cauRutLai } from "../../../../components/duyet/rutLai";
import "../../../../components/duyet/hop-duyet.css";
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
  useDieuKienDonCuaToi,
  type LocNghiPhep,
} from "../dieu-kien-nghi-phep";
import { Info, Plus } from "lucide-react";
import { fmtDate } from "../../../../utils/format";
import { cotDonNghi, LeaveTable } from "../components/LeaveTable";
import { useDonMo } from "../../don/donMo";
import { NganDonNghi } from "../../don/NganDonNghi";
import { NutDonCuaToi } from "../../don/NutDonCuaToi";
import { LeaveRequestFormModal } from "../modals/LeaveRequestFormModal";
import { PAGE_SIZE } from "../shared/constants";
import { errMsg } from "../shared/helpers";
import { homNayYmd, LyDoDialog } from "../../xin-huy/XinHuy";

// --- Tab: Đơn của tôi -------------------------------------------------------

export function MyLeaveTab({ token, dau, onChanged, coQuyenGhi, coQuyenHuy, openDonId, navSeq, eventTick }: {
  token: string;
  /** Hàng đầu màn do trang dựng; phần này chỉ gài nút chính vào bên phải. */
  dau: (phai?: ReactNode) => ReactNode;
  onChanged?: () => void;
  /** Nhích theo mỗi sự kiện real-time — người duyệt quyết xin hủy thì bảng tự tươi (23/09/2026). */
  eventTick?: number;
  /** Ô THAO TÁC của màn Nghỉ phép — gửi đơn của chính mình. */
  coQuyenGhi: boolean;
  /** Ô HUỶ (`nghi_phep:cancel`) hoặc ô Duyệt — huỷ / xin huỷ / rút lại xin huỷ đơn của mình. */
  coQuyenHuy: boolean;
  openDonId?: number; navSeq?: number;
}) {
  const [hasEmp, setHasEmp] = useState<boolean | null>(null);
  const [items, setItems] = useState<LeaveRequest[]>([]);
  const [total, setTotal] = useState(0);
  const luoi = useCauHinhLuoi("nghi-phep-cua-toi");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(PAGE_SIZE);
  const [dem, setDem] = useState<Record<string, number> | null>(null);
  // Kỳ (Ngày tạo / Ngày nghỉ) + trạng thái (thanh tab có số) + Loại nghỉ — lọc ở MÁY CHỦ
  // (06/10/2026, thay ô "Tháng tạo"). Đổi lọc ⇒ về trang 1 ngay trong `setLocTab`.
  const [locTab, setLocTabGoc] = useLocTab<LocNghiPhep>({
    man: MAN_NGHI_PHEP, tienToUrl: "dt", moc: MOC_NP, mocMacDinh: "tao", ttMacDinh: "",
    locTrong: LOC_NP_TRONG, locTuUrl: locNghiPhepTuUrl, locLenUrl: locNghiPhepLenUrl,
  });
  const setLocTab = (t: typeof locTab) => { setLocTabGoc(t); setPage(1); };
  const dieuKien = useDieuKienDonCuaToi();
  const coLoc = locTab.ky.loai !== "tat_ca" || locTab.tt !== "" || soDaAp(dieuKien, locTab.loc) > 0;
  const khoaLoc = JSON.stringify({
    ...thamSoKy(locTab.ky),
    ...thamSoLocNghiPhep(locTab.loc),
    status: locTab.tt || undefined,
  });
  const [quotas, setQuotas] = useState<LeaveQuota[]>([]);
  const [types, setTypes] = useState<LeaveType[]>([]);

  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const { don, mo, dong, taiLai } = useDonMo<LeaveRequest>(token, "leaves", openDonId, navSeq);
  useEffect(() => { taiLai(); }, [eventTick, taiLai]);
  const [form, setForm] = useState({ leave_type_id: "" as number | "", start_date: "", end_date: "", reason: "" });

  const [busy, setBusy] = useState(false);
  /** Lỗi THAO TÁC (gửi đơn) — chỉ hiện trong hộp thoại tạo đơn. */
  const [error, setError] = useState<string | null>(null);

  // Quản lý popup xác nhận hủy đơn
  const [cancelTargetId, setCancelTargetId] = useState<number | null>(null);
  const [cancelError, setCancelError] = useState<string | null>(null);
  const [canceling, setCanceling] = useState(false);
  // XIN HỦY đơn ĐÃ DUYỆT (23/09/2026) — thợ chỉ xin, người duyệt quyết; đơn vẫn hiệu lực tới lúc đó.
  const [xinHuyDon, setXinHuyDon] = useState<LeaveRequest | null>(null);
  const [xinHuyBusy, setXinHuyBusy] = useState(false);
  const [xinHuyErr, setXinHuyErr] = useState<string | null>(null);
  /** Lỗi thao tác rút lại — hiện băng đỏ trên bảng, bảng vẫn còn. */
  const [actErr, setActErr] = useState<string | null>(null);
  /** Lỗi TẢI DANH SÁCH — ô nhớ RIÊNG. Gộp chung với `error` thì một lần gửi đơn hỏng cũng
   *  làm cả bảng đơn của mình biến mất. */
  const [listError, setListError] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(true);

  const load = useCallback(() => {
    setLoadingList(true);
    setListError(null);
    api.leaves.me(token, { ...JSON.parse(khoaLoc), page, size }).then((r) => {
      setHasEmp(r.has_employee);
      setItems(r.items);
      setTotal(r.total);
      setDem(r.dem_theo_tab ?? null);
      // `quotas` KHÔNG bị phân trang (backend tính theo cả năm) — vẫn đúng ở mọi trang.
      setQuotas(r.quotas ?? []);
      const trangCanVe = trangHopLe(page, r.total, size);
      if (trangCanVe !== null) setPage(trangCanVe);

    })
      // ⚠ TRƯỚC ĐÂY `.catch(() => setHasEmp(false))` — gọi hỏng (mất mạng, 500) cũng in
      // "tài khoản chưa gắn hồ sơ nhân viên": máy NÓI SAI, người dùng đi tìm HCNS trong khi
      // lỗi là ở đường mạng. Giờ lỗi tải nằm ở `listError`, `hasEmp` chỉ đổi khi máy chủ
      // thực sự trả lời.
      .catch((e) => setListError(errMsg(e)))
      .finally(() => setLoadingList(false));
  }, [token, page, size, khoaLoc]);

  useEffect(() => { load(); }, [load, eventTick]);
  useEffect(() => { api.leaves.types(token).then((r) => setTypes(r.items.filter((t) => t.is_active))).catch(() => {}); }, [token]);

  async function submit() {
    setBusy(true); setError(null);
    try {
      if (form.leave_type_id === "") throw new ApiError("Chọn loại nghỉ.", 400);
      // Chốt THẬT cho ngày ngược (`min` trên ô date không chặn được vì nút Gửi không phải submit
      // của <form>). Dùng ĐÚNG câu chữ của backend `leave_service.create_request` — hai tầng nói
      // hai kiểu thì người dùng tưởng là hai lỗi khác nhau.
      if (form.start_date && form.end_date && form.end_date < form.start_date)
        throw new ApiError("Đến ngày phải sau hoặc bằng từ ngày.", 400);
      const created = await api.leaves.create(token, {
        leave_type_id: form.leave_type_id, start_date: form.start_date, end_date: form.end_date, reason: form.reason || null,
      });
      setForm({ leave_type_id: "", start_date: "", end_date: "", reason: "" });
      setIsCreateOpen(false);
      // Đơn mới xếp đầu (start_date giảm dần) ⇒ về trang 1, không thì gửi đơn xong đang đứng
      // trang 3 sẽ không thấy đơn mình vừa gửi đâu cả.
      if (page !== 1) setPage(1);   // đổi trang ⇒ effect tự gọi lại `load`
      else load();
      onChanged?.();
      mo(created); // Gửi xong mở luôn đơn để thấy đang chờ ai.
    } catch (e) { setError(errMsg(e)); } finally { setBusy(false); }
  }
  
  // Bật popup xác nhận thay vì window.confirm
  function cancel(id: number) {
    setCancelTargetId(id);
    setCancelError(null);
  }

  // Thực hiện hủy khi người dùng bấm xác nhận trong popup
  async function handleConfirmCancel() {
    if (!cancelTargetId) return;
    setCanceling(true);
    setCancelError(null);
    try {
      // Thiếu ô Hủy thì đi đường rút của Quy trình duyệt, như nút ở đầu ngăn.
      if (coQuyenHuy) await api.leaves.cancel(token, cancelTargetId);
      else await duyetApi.rut(token, "nghi_phep", cancelTargetId);
      setCancelTargetId(null);
      daDoi();
    } catch (e) {
      setCancelError(errMsg(e));
    } finally {
      setCanceling(false);
    }
  }

  async function guiXinHuy(lyDo: string) {
    if (!xinHuyDon) return;
    setXinHuyBusy(true);
    setXinHuyErr(null);
    try {
      const r = await api.leaves.xinHuy(token, xinHuyDon.id, lyDo);
      setXinHuyDon(null);
      mo(r);
      load();
      onChanged?.();
    } catch (e) {
      setXinHuyErr(errMsg(e));
    } finally {
      setXinHuyBusy(false);
    }
  }

  async function rutLai(r: LeaveRequest) {
    if (!r.yeu_cau_huy) return;
    setActErr(null);
    try {
      await api.leaves.rutLaiXinHuy(token, r.yeu_cau_huy.id);
      daDoi();
    } catch (e) {
      setActErr(errMsg(e));
    }
  }

  const daDoi = () => { load(); taiLai(); onChanged?.(); };
  const cancelItem = cancelTargetId
    ? items.find((i) => i.id === cancelTargetId) ?? (don?.id === cancelTargetId ? don : null)
    : null;

  if (hasEmp === false) {
    return <>
      {dau()}
      <div className="banner banner--warn">
        <span>Tài khoản của bạn chưa gắn hồ sơ nhân viên nên không tạo đơn nghỉ được. Liên hệ HCNS.</span>
      </div>
    </>;
  }

  return (
    <>
      {/* Hành động chính của phần → cam, gài lên hàng đầu màn. */}
      {dau(coQuyenGhi ? (
        <Button variant="accent" onClick={() => { setIsCreateOpen(true); setError(null); }}>
          <Plus size={15} />
          <span>Xin nghỉ phép</span>
        </Button>
      ) : undefined)}
      {/* Phép còn lại + gợi ý bấm dòng: một hàng chữ nhỏ dưới đầu màn, không đóng hộp. */}
      <div className="np-han">
        {quotas.map((q) => {
          const tone = q.remaining <= 0 ? "low" : q.remaining <= 2 ? "medium" : "high";
          return (
            <span key={q.leave_type_id} className={`np-han__muc np-han__muc--${tone}`}>
              <span className="np-han__ten">{q.name}</span>
              <span>còn <b>{q.remaining}</b>/{q.annual_quota} ngày</span>
              <span className="np-han__phu">
                đã dùng {q.used - (q.pending ?? 0)} ngày
                {(q.pending ?? 0) > 0 ? `, đang chờ ${q.pending}` : ""}
              </span>
            </span>
          );
        })}
        <span className="cc-note-inline np-han__goi-y">
          <Info size={13} className="cc-note-inline-icon" />
          <span>Bấm vào dòng để xem chi tiết tiến trình đơn</span>
        </span>
      </div>

      <section className="lds-loc">
        <LocNhanhTrangThai dang={locTab.tt} onChon={(tt) => setLocTab({ ...locTab, tt })} muc={mucLocNhanh(dem, TAB_DON_HUY)} />
        <div className="lds-loc__thanh tl-thanh">
          <ThanhLoc
            ky={locTab.ky}
            moc={MOC_NP}
            onKy={(ky) => setLocTab({ ...locTab, ky })}
            dieuKien={dkTabDon(dieuKien, tabTrangThai(dem, TAB_DON_HUY))}
            loc={locTab}
            onLoc={setLocTab}
          />
          <ChonCot cot={cotDonNghi({ showEmployee: false })} {...luoi.chonCot} />
        </div>
      </section>
      {actErr && <div className="banner banner--error">{actErr}</div>}
      <LeaveTable
        items={items}
        showEmployee={false}
        luoi={luoi}
        onCancel={cancel}
        chiRutDuoc={!coQuyenHuy}
        onXinHuy={coQuyenHuy ? (r) => { setXinHuyErr(null); setXinHuyDon(r); } : undefined}
        onRutLaiXinHuy={coQuyenHuy ? rutLai : undefined}
        onRowClick={mo}
        loading={loadingList}
        listError={listError}
        onRetry={load}
        emptyTitle={coLoc ? "Không có đơn nào khớp bộ lọc" : undefined}
        emptySub={coLoc ? "Đổi kỳ, chọn tab Tất cả hoặc bỏ điều kiện lọc ở trên." : coQuyenGhi ? undefined : ""}
        chan={!listError && total > 0 && (
          <PhanTrangDayDu
            trang={page} size={size} tong={total} soDong={items.length}
            loading={loadingList}
            donVi="đơn"
            onTrang={setPage}
            onSize={(n) => { setSize(n); setPage(1); }}
            ariaLabel="Phân trang đơn nghỉ của tôi"
          />
        )}
      />

      {isCreateOpen && (
        <LeaveRequestFormModal 
          token={token}
          types={types}
          busy={busy}
          error={error}
          form={form}
          setForm={setForm}
          onClose={() => setIsCreateOpen(false)}
          onSubmit={submit}
        />
      )}

      {don && (
        <NganDonNghi token={token} don={don} onDong={dong} onThayDoi={daDoi}
          nut={coQuyenHuy && don.cua_toi !== false ? (rutDuoc) => (
            <NutDonCuaToi don={don} rutDuoc={rutDuoc} xinDuoc={don.end_date >= homNayYmd()}
              onHuy={(r) => cancel(r.id)} onXinHuy={(r) => { setXinHuyErr(null); setXinHuyDon(r); }}
              onRutLai={rutLai} />
          ) : undefined} />
      )}

      <LyDoDialog
        open={xinHuyDon !== null}
        title="Xin hủy đơn đã duyệt"
        message={
          xinHuyDon
            ? `${xinHuyDon.leave_type_name ?? "Đơn nghỉ"} từ ${fmtDate(xinHuyDon.start_date)} đến ${fmtDate(xinHuyDon.end_date)} (${xinHuyDon.days} ngày). Đơn vẫn hiệu lực cho tới khi người duyệt đồng ý hủy.${
                xinHuyDon.start_date <= homNayYmd()
                  ? " Bạn đang nghỉ dở: đồng ý thì giữ các ngày đã nghỉ trước hôm nay, hủy từ hôm nay trở đi."
                  : ""
              }`
            : undefined
        }
        label="Lý do xin hủy"
        placeholder="vd: việc nhà đã xong, đi làm lại được"
        confirmLabel="Gửi yêu cầu hủy"
        danger
        busy={xinHuyBusy}
        error={xinHuyErr}
        onConfirm={guiXinHuy}
        onCancel={() => setXinHuyDon(null)}
      />

      {/* Popup xác nhận hủy đơn xin nghỉ chuẩn hệ thống */}
      <ConfirmDialog
        tieuDeNhe
        open={cancelTargetId !== null}
        title="Rút lại đơn?"
        message={cauRutLai("đơn")}
        confirmLabel="Rút lại đơn"
        cancelLabel="Giữ lại"
        danger
        busy={canceling}
        error={cancelError}
        onCancel={() => {
          if (!canceling) {
            setCancelTargetId(null);
            setCancelError(null);
          }
        }}
        onConfirm={handleConfirmCancel}
      >
        {cancelItem && (
          <dl className="dy-hop__tt">
            <dt>Loại nghỉ</dt><dd>{cancelItem.leave_type_name ?? "Đơn xin nghỉ"}</dd>
            <dt>Số ngày</dt><dd>{cancelItem.days} ngày</dd>
            <dt>Từ ngày</dt><dd>{fmtDate(cancelItem.start_date)}</dd>
            <dt>Đến ngày</dt><dd>{fmtDate(cancelItem.end_date)}</dd>
            {cancelItem.reason && (<><dt>Lý do</dt><dd>{cancelItem.reason}</dd></>)}
          </dl>
        )}
      </ConfirmDialog>
    </>
  );
}
