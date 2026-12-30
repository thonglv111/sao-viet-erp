// Tab Máy chấm công (người duyệt): duyệt / từ chối / thu hồi máy chấm công của nhân viên. Đợt 2 (05/12/2026):
// luật luôn bắt buộc nên không còn công tắc. Dựng theo khuôn tab Yêu cầu chỉnh công (AdjustRequestsTab).
import { useCallback, useEffect, useRef, useState } from "react";
import { Search, Smartphone } from "lucide-react";
import { api, type DeviceRow } from "../../../../api/client";
import { ConfirmDialog } from "../../../../components/ConfirmDialog";
import { EmptyRow } from "../../../../components/EmptyState";
import { RowActionButton } from "../../../../components/RowActionButton";
import { PhanTrangDayDu } from "../../../../components/PhanTrangDayDu";
import { StatusTabs } from "../../../../components/StatusTabs";
import { useKhiTickDoi } from "../../../../hooks/useKhiTickDoi";
import { useViecDangGiu } from "../../don/useViecDangGiu";
import { DongLoiViecGiu } from "../../don/DongLoiViecGiu";
import { useHep } from "../../../../lib/useHep";
import { phatToast } from "../../../../lib/toastNoi";
import { fmtDateTimePhut } from "../../../../utils/format";
import { getInitials } from "../shared/helpers";
import { NHAN_MAY } from "../shared/mayCham";
import { CaiDatAppModal } from "../modals/CaiDatAppModal";
import { useTat } from "../../../../auth/permissions";

/** Mốc thời gian hai dòng: giờ trên, ngày dưới (cùng khuôn cột Duyệt lúc), để cột hẹp lại. */
function gioTrenNgayDuoi(v: string | null | undefined) {
  if (!v) return "—";
  const t = fmtDateTimePhut(v);
  const i = t.indexOf(" ");
  if (i < 0) return t;
  return (
    <div className="cc-may-nguoi">
      <span>{t.slice(0, i)}</span>
      <span className="cc-may-nguoi__ma">{t.slice(i + 1)}</span>
    </div>
  );
}

/** Tên máy hiển thị: web giữ tên đọc từ User-Agent, máy app ghi "App trên Android" / "App trên iPhone". */
function tenMayHienThi(r: DeviceRow): string {
  if (r.loai !== "app") return r.ten_may;
  return r.he_dieu_hanh === "ios" ? "App trên iPhone" : r.he_dieu_hanh === "android" ? "App trên Android" : "App";
}

const TAB_MAY: { key: string; label: string; demKey: string }[] = [
  { key: "cho_duyet", label: "Chờ duyệt", demKey: "cho_duyet" },
  { key: "dang_dung", label: "Đang dùng", demKey: "dang_dung" },
  { key: "all", label: "Tất cả", demKey: "all" },
];

export function MayChamCongTab({
  token,
  eventTick = 0,
  onDoi,
  onMoDon,
}: {
  token: string;
  /** Tăng theo sự kiện SSE nhóm nhân sự (`device_pending_changed`…) → tải lại, khỏi F5. */
  eventTick?: number;
  /** Báo trang cha tải lại số chờ duyệt trên nút tab. */
  onDoi?: () => void;
  /** Mở ngăn một máy: thông tin, quy trình và nút quyết. */
  onMoDon: (r: DeviceRow) => void;
}) {
  const [tt, setTt] = useState("cho_duyet");
  const hep = useHep();
  const [items, setItems] = useState<DeviceRow[] | null>(null);
  const [total, setTotal] = useState(0);
  const [dem, setDem] = useState<Record<string, number> | null>(null);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [dangTai, setDangTai] = useState(true);
  const [loi, setLoi] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [qGui, setQGui] = useState("");
  const [chon, setChon] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [moCaiDat, setMoCaiDat] = useState(false);
  const tat = useTat();
  const { ds: dangGiu, loi: loiGiu, thuLai } = useViecDangGiu(token, "may_cham_cong", (items ?? []).map((r) => r.id), eventTick);

  const [tuChoi, setTuChoi] = useState<DeviceRow | null>(null);
  const [thuHoi, setThuHoi] = useState<DeviceRow | null>(null);
  const [lyDo, setLyDo] = useState("");
  // Chỉ ghim cột Nhân viên khi bảng thật sự tràn ngang (màn hẹp); đủ chỗ thì không ghim, khỏi vạch lệch.
  const cuonRef = useRef<HTMLDivElement | null>(null);
  const [tran, setTran] = useState(false);
  const oLyDo = useRef<HTMLTextAreaElement | null>(null);
  // Mở hộp Từ chối/Thu hồi là con trỏ đã nằm ở ô lý do (sau khung hình đầu, khi hộp đã dựng xong).
  const hopMo = tuChoi != null || thuHoi != null;
  useEffect(() => {
    if (!hopMo) return;
    const nutMo = document.activeElement as HTMLElement | null;
    const t = requestAnimationFrame(() => oLyDo.current?.focus());
    // Khoá Tab trong hộp: phần tử cuối → đầu, Shift+Tab ngược lại.
    function khoa(e: KeyboardEvent) {
      if (e.key !== "Tab") return;
      const hop = document.querySelector<HTMLElement>(".cdlg[role='dialog']");
      if (!hop) return;
      const ds = Array.from(hop.querySelectorAll<HTMLElement>("button, textarea, input, select, a[href], [tabindex]")).filter(
        (el) => !(el as HTMLButtonElement).disabled && el.tabIndex >= 0,
      );
      if (ds.length === 0) return;
      const dau = ds[0];
      const cuoi = ds[ds.length - 1];
      const dangO = document.activeElement;
      if (!hop.contains(dangO)) {
        e.preventDefault();
        (e.shiftKey ? cuoi : dau).focus();
      } else if (e.shiftKey && dangO === dau) {
        e.preventDefault();
        cuoi.focus();
      } else if (!e.shiftKey && dangO === cuoi) {
        e.preventDefault();
        dau.focus();
      }
    }
    document.addEventListener("keydown", khoa, true);
    return () => {
      cancelAnimationFrame(t);
      document.removeEventListener("keydown", khoa, true);
      // Đóng hộp: trả focus về nút đã mở hộp (nếu nút còn trên trang).
      requestAnimationFrame(() => {
        if (nutMo && nutMo.isConnected) nutMo.focus();
      });
    };
  }, [hopMo]);

  // Ô tìm: chờ 300ms im tay rồi mới gọi máy chủ (như Nhật ký chấm công).
  useEffect(() => {
    const t = setTimeout(() => {
      setQGui(q.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [q]);

  const luotTai = useRef(0);
  const load = useCallback(() => {
    const luot = ++luotTai.current;
    setDangTai(true);
    api.attendance
      .listDevices(token, { trang_thai: tt, q: qGui || undefined, page, size })
      .then((r) => {
        if (luot !== luotTai.current) return;
        setItems(r.items);
        setTotal(r.total);
        setDem(r.dem_theo_tab ?? null);
        setLoi(null);
        // Giữ lại những dòng còn nằm trong trang để chọn nhiều không rụng oan sau khi tải lại.
        setChon((c) => new Set([...c].filter((id) => r.items.some((x) => x.id === id && x.trang_thai === "cho_duyet"))));
      })
      .catch((e: unknown) => {
        if (luot !== luotTai.current) return;
        setLoi(e instanceof Error ? e.message : "Không đọc được danh sách máy chấm công.");
      })
      .finally(() => {
        if (luot === luotTai.current) setDangTai(false);
      });
  }, [token, tt, qGui, page, size]);
  useEffect(() => {
    load();
  }, [load]);
  useKhiTickDoi(eventTick, load);

  function doiTab(k: string) {
    setTt(k);
    setPage(1);
    setChon(new Set());
  }

  async function chay(viec: () => Promise<unknown>, thanhCong?: string): Promise<boolean> {
    setBusy(true);
    setErr(null);
    try {
      await viec();
      if (thanhCong) phatToast(thanhCong, "ok");
      load();
      onDoi?.();
      return true;
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Không thực hiện được, thử lại sau.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function duyet(r: DeviceRow) {
    await chay(() => api.attendance.approveDevice(token, r.id), "Đã duyệt máy chấm công");
  }

  async function duyetNhieu() {
    const ids = [...chon];
    if (ids.length === 0) return;
    setBusy(true);
    setErr(null);
    let hong = 0;
    for (const id of ids) {
      try {
        await api.attendance.approveDevice(token, id);
      } catch {
        hong += 1;
      }
    }
    setBusy(false);
    setChon(new Set());
    if (hong === 0) phatToast(`Đã duyệt ${ids.length} máy chấm công`, "ok");
    else setErr(`Duyệt được ${ids.length - hong}/${ids.length} máy. Máy còn lại chưa duyệt được, mở lại danh sách để xem.`);
    load();
    onDoi?.();
  }

  async function xacNhanTuChoi() {
    if (!tuChoi || !lyDo.trim()) return;
    const ok = await chay(() => api.attendance.rejectDevice(token, tuChoi.id, lyDo.trim()), "Đã từ chối máy chấm công");
    if (ok) dongHop();
  }
  async function xacNhanThuHoi() {
    if (!thuHoi) return;
    const ok = await chay(() => api.attendance.revokeDevice(token, thuHoi.id, lyDo.trim()), "Đã thu hồi máy chấm công");
    if (ok) dongHop();
  }
  function dongHop() {
    setTuChoi(null);
    setThuHoi(null);
    setLyDo("");
  }

  const tabs = TAB_MAY.map((t) => ({
    key: t.key,
    label: t.label,
    count: dem ? dem[t.demKey] ?? 0 : undefined,
    tone: t.key === "cho_duyet" ? ("alert" as const) : ("default" as const),
  }));
  const choDuyetTrang = (items ?? []).filter((r) => r.trang_thai === "cho_duyet" && dangGiu.has(r.id));
  const duocChonHet = choDuyetTrang.length > 0 && choDuyetTrang.every((r) => chon.has(r.id));
  const coChon = tt === "cho_duyet";
  useEffect(() => {
    const el = cuonRef.current;
    if (!el) return;
    // Đo độ rộng TỰ NHIÊN của bảng (bỏ min-width của chế độ cuộn), không thì đã tràn một lần là tràn mãi.
    const dem = () => {
      const bang = el.firstElementChild as HTMLElement | null;
      const cu = bang?.style.minWidth ?? "";
      if (bang) bang.style.minWidth = "0";
      const tranThat = el.scrollWidth > el.clientWidth + 1;
      if (bang) bang.style.minWidth = cu;
      setTran(tranThat);
    };
    dem();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(dem);
    ro.observe(el);
    const bang = el.firstElementChild;
    if (bang) ro.observe(bang);
    return () => ro.disconnect();
  }, [tt, items]);
  const soCot = tt === "cho_duyet" ? 7 : tt === "dang_dung" ? 6 : 7;
  const nutXuLy = (r: DeviceRow) => {
    const moHop = (dat: (r: DeviceRow) => void) => () => {
      setLyDo("");
      dat(r);
    };
    if (!hep) {
      // Bảng desktop/tablet: chỉ biểu tượng nhỏ + tooltip.
      if (r.trang_thai === "cho_duyet") {
        if (!dangGiu.has(r.id)) return null;
        return (
          <div className="cc-may-xuly cc-may-xuly--icon">
            <button type="button" className="btn btn--accent" disabled={busy} onClick={() => duyet(r)}>Duyệt</button>
            <RowActionButton dense danger label="Từ chối" icon="x" disabled={busy} onClick={moHop(setTuChoi)} />
          </div>
        );
      }
      if (r.trang_thai === "dang_dung") {
        return (
          <div className="cc-may-xuly cc-may-xuly--icon">
            <RowActionButton dense danger label="Thu hồi" icon="rotateCcw" disabled={busy} onClick={moHop(setThuHoi)} />
          </div>
        );
      }
      return null;
    }
    // Thẻ điện thoại: giữ nút chữ, vùng chạm 44px.
    return nutChu(r);
  };
  const nutChu = (r: DeviceRow) =>
    r.trang_thai === "cho_duyet" ? (!dangGiu.has(r.id) ? null :
      <div className="cc-adjust-actions-group cc-may-xuly">
        <button className="btn btn--accent" onClick={() => duyet(r)} disabled={busy}>
          Duyệt
        </button>
        <button
          className="btn btn--ghost cc-btn-reject"
          onClick={() => {
            setLyDo("");
            setTuChoi(r);
          }}
          disabled={busy}
        >
          Từ chối
        </button>
      </div>
    ) : r.trang_thai === "dang_dung" ? (
      <div className="cc-adjust-actions-group cc-may-xuly">
        <button
          className="btn btn--ghost cc-btn-reject"
          onClick={() => {
            setLyDo("");
            setThuHoi(r);
          }}
          disabled={busy}
        >
          Thu hồi
        </button>
      </div>
    ) : null;

  return (
    <div>
      <div className="cc-may-loc">
        <label className="cc-sp-search cc-may-tim">
          <Search size={14} />
          <input
            placeholder="Tìm theo tên hoặc mã nhân viên"
            aria-label="Tìm theo tên hoặc mã nhân viên"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </label>
        <StatusTabs tabs={tabs} active={tt} onChange={doiTab} />
        {!tat("app_dien_thoai") && (
          <button type="button" className="btn btn--ghost cc-may-cai-dat" onClick={() => setMoCaiDat(true)}>
            <Smartphone size={14} /> Bản app
          </button>
        )}
        {chon.size > 0 && (
          <button type="button" className="btn btn--accent cc-may-duyet-nhieu" onClick={duyetNhieu} disabled={busy}>
            Duyệt {chon.size} máy
          </button>
        )}
      </div>

      {err && (
        <div className="banner banner--error cc-ts-msg-banner" style={{ marginBottom: "16px" }}>
          {err}
        </div>
      )}

      {loiGiu && <DongLoiViecGiu onThuLai={thuLai} />}

      <div className="cc-timesheet-scroll-container cc-may-khung">
        <div ref={cuonRef} className={`cc-may-cuon${tran ? " cc-may-cuon--tran" : ""}${coChon ? " cc-may-cuon--chon" : ""}`}>
          <table className="cc-timesheet-table cc-may-table">
            <thead>
              <tr>
                {coChon && (
                  <th className="cc-may-cot-chon">
                    {choDuyetTrang.length > 0 && (
                      <input
                        type="checkbox"
                        className="cc-may-chon"
                        aria-label="Chọn tất cả máy chờ duyệt trong trang"
                        checked={duocChonHet}
                        onChange={(e) => setChon(e.target.checked ? new Set(choDuyetTrang.map((r) => r.id)) : new Set())}
                      />
                    )}
                  </th>
                )}
                <th className="cc-may-sticky">Nhân viên</th>
                <th>Phòng ban</th>
                <th>Máy</th>
                {tt === "all" && <th>Trạng thái</th>}
                {tt === "dang_dung" ? <th>Duyệt lúc</th> : <th>Gửi lúc</th>}
                {tt === "cho_duyet" && <th>Đang dùng trước đó</th>}
                {tt === "dang_dung" && <th>Lần chấm cuối</th>}
                {tt === "all" && <th>Ghi chú</th>}
                <th className="cc-may-th-xuly">Xử lý</th>
              </tr>
            </thead>
            <tbody>
              {!items && !loi && <EmptyRow trangThai="dang-tai" colSpan={soCot} />}
              {loi && (
                <EmptyRow trangThai="loi" colSpan={soCot} loi={loi} onThuLai={load} tieuDeLoi="Không đọc được danh sách máy chấm công" />
              )}
              {!loi &&
                (items ?? []).map((r) => {
                  const [cls, nhan] = NHAN_MAY[r.trang_thai] ?? ["cc-badge-status--cancelled", r.trang_thai];
                  const ten = r.ten_nhan_vien ?? `NV#${r.employee_id}`;
                  return (
                    <tr key={r.id} className="cc-dong-mo" tabIndex={0} aria-label={`Mở máy của ${ten}`}
                      onClick={(e) => { if (!(e.target as HTMLElement).closest("button, input")) onMoDon(r); }}
                      onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) onMoDon(r); }}>
                      {coChon && (
                        <td className="cc-may-cot-chon">
                          {r.trang_thai === "cho_duyet" && dangGiu.has(r.id) && (
                            <input
                              type="checkbox"
                              className="cc-may-chon"
                              aria-label={`Chọn máy của ${ten}`}
                              checked={chon.has(r.id)}
                              onChange={(e) =>
                                setChon((c) => {
                                  const n = new Set(c);
                                  if (e.target.checked) n.add(r.id);
                                  else n.delete(r.id);
                                  return n;
                                })
                              }
                            />
                          )}
                        </td>
                      )}
                      <td className="cc-may-sticky">
                        <div className="cc-name-cell-wrapper">
                          <span className="cc-name-avatar">{getInitials(ten)}</span>
                          <div className="cc-may-nguoi">
                            <span className="cc-may-nguoi__ten" title={ten}>{ten}</span>
                            {r.ma_nhan_vien && <span className="cc-may-nguoi__ma">{r.ma_nhan_vien}</span>}
                          </div>
                        </div>
                      </td>
                      <td className="cc-may-cat" title={r.phong_ban ?? undefined}>{r.phong_ban ?? "—"}</td>
                      <td className={r.trung_voi ? "cc-may-td-may" : "cc-may-td-may cc-may-td-may--gon"} title={tenMayHienThi(r)}>
                        <div className="cc-may-nguoi">
                          <div className="cc-may-ten-hang">
                            <span className="cc-may-cat-ten">{tenMayHienThi(r)}</span>
                            {r.loai === "app" && r.phien_ban_app && (
                              <span className="cc-may-the-pb">{r.phien_ban_app}</span>
                            )}
                          </div>
                          {r.trung_voi && (
                            <span className="cc-may-canh-bao">Có thể cùng một điện thoại với máy chấm công của {r.trung_voi}.</span>
                          )}
                        </div>
                      </td>
                      {tt === "all" && (
                        <td>
                          <span className={`cc-badge-status ${cls}`}>{nhan}</span>
                        </td>
                      )}
                      {tt === "dang_dung" ? (
                        <td title={r.decided_at ? fmtDateTimePhut(r.decided_at) : undefined}>
                          {r.decided_at ? (
                            <div className="cc-may-nguoi">
                              <span>{fmtDateTimePhut(r.decided_at)}</span>
                              {r.tu_chuyen ? (
                                <span className="cc-may-nguoi__ma">Tự chuyển sang app</span>
                              ) : r.tu_nhan ? (
                                <span className="cc-may-nguoi__ma">Tự nhận ở lần chấm đầu</span>
                              ) : (
                                r.decided_by_name && <span className="cc-may-nguoi__ma">{r.decided_by_name}</span>
                              )}
                            </div>
                          ) : (
                            "—"
                          )}
                        </td>
                      ) : (
                        <td title={fmtDateTimePhut(r.requested_at)}>{gioTrenNgayDuoi(r.requested_at)}</td>
                      )}
                      {tt === "cho_duyet" && (
                        <td className="cc-may-cat" title={r.may_dang_dung_cu ?? undefined}>{r.may_dang_dung_cu ?? "—"}</td>
                      )}
                      {tt === "dang_dung" && <td>{r.last_used_at ? gioTrenNgayDuoi(r.last_used_at) : "—"}</td>}
                      {tt === "all" && (
                        <td className="cc-may-ghichu">
                          {r.decision_note ? <span title={r.decision_note}>{r.decision_note}</span> : "—"}
                        </td>
                      )}
                      <td className="cc-may-td-xuly">{nutXuLy(r)}</td>
                    </tr>
                  );
                })}
              {!loi && items && items.length === 0 && (
                <EmptyRow
                  trangThai="rong"
                  colSpan={soCot}
                  icon="box"
                  title={
                    qGui
                      ? "Không có máy nào khớp ô tìm."
                      : tt === "cho_duyet"
                        ? "Không có máy nào chờ duyệt."
                        : tt === "dang_dung"
                          ? "Chưa có máy nào đang dùng."
                          : "Chưa có máy chấm công nào."
                  }
                />
              )}
            </tbody>
          </table>
        </div>
        {!loi && total > 0 && items && (
          <PhanTrangDayDu
            trang={page}
            size={size}
            tong={total}
            soDong={items.length}
            loading={dangTai}
            donVi="máy"
            onTrang={setPage}
            onSize={(n) => {
              setSize(n);
              setPage(1);
            }}
            ariaLabel="Phân trang máy chấm công"
          />
        )}
      </div>

      {moCaiDat && <CaiDatAppModal token={token} onClose={() => setMoCaiDat(false)} />}

      <ConfirmDialog
        open={tuChoi != null}
        title="Từ chối máy chấm công"
        message={tuChoi ? `Máy ${tuChoi.ten_may} của ${tuChoi.ten_nhan_vien ?? `NV#${tuChoi.employee_id}`} sẽ không được duyệt. Lý do này hiện cho nhân viên.` : undefined}
        confirmLabel="Từ chối"
        cancelLabel="Thôi"
        danger
        busy={busy}
        confirmDisabled={!lyDo.trim()}
        closeOnBackdrop={false}
        onConfirm={() => void xacNhanTuChoi()}
        onCancel={dongHop}
      >
        <textarea
          className="input"
          rows={3}
          maxLength={500}
          value={lyDo}
          onChange={(e) => setLyDo(e.target.value)}
          placeholder="Lý do từ chối (bắt buộc)"
          aria-label="Lý do từ chối"
          ref={oLyDo}
          autoFocus
        />
      </ConfirmDialog>
      <ConfirmDialog
        open={thuHoi != null}
        title="Thu hồi máy chấm công"
        message={thuHoi ? `${thuHoi.ten_nhan_vien ?? `NV#${thuHoi.employee_id}`} sẽ không chấm công được trên máy ${thuHoi.ten_may} nữa. Lần chấm sau, máy họ bấm sẽ tự nhận làm máy chấm công như lần chấm đầu.` : undefined}
        confirmLabel="Thu hồi"
        cancelLabel="Thôi"
        danger
        busy={busy}
        closeOnBackdrop={false}
        onConfirm={() => void xacNhanThuHoi()}
        onCancel={dongHop}
      >
        <textarea
          className="input"
          rows={2}
          maxLength={500}
          value={lyDo}
          onChange={(e) => setLyDo(e.target.value)}
          placeholder="Lý do thu hồi (không bắt buộc)"
          aria-label="Lý do thu hồi"
          ref={oLyDo}
          autoFocus
        />
      </ConfirmDialog>
    </div>
  );
}
