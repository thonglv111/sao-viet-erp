// NGĂN công việc mở từ màn Kế hoạch của bộ phận (08/11/2026): chỉ xem, nút đầu ngăn là Giao / Rút lại
// của bộ phận, tệp và lịch sử nạp qua đường gác theo bộ phận. Giữ bố cục ngăn B; ngăn của Việc của tổ
// đã làm lại riêng ở `../ThsxDrawer` (28/12/2026).
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ChipLoaiBuoc } from "../../components/ChipBuoc";
import { EmptyState } from "../../components/EmptyState";
import { Icon } from "../../components/Icons";
import { ChipTT } from "../../components/LuoiDs";
import { gioNgan, ngayGio } from "../keHoachSxShared";
import { MAU_TT, NHAN_TT } from "../ThsxDanhSach";
import type { Props, ThsxDrawerTab } from "../ThsxDrawer";
import { ThsxExecPanels } from "../ThsxExecPanels";
import { ThsxQuyCachThe } from "../ThsxQuyCach";
import { phutChayText, slText } from "../thsxShared";
import { ThanhKeoNgan, useCuaSoHep, useDoRongNganChung, useNganHep } from "./nganKhung";
import { ThsxCotPhai } from "./ThsxCotPhai";
import { ThsxTabLichSu } from "./ThsxTabLichSu";
import "./thsx-hop.css";

type TabBp = "tq" | "qc" | "sl" | "gn" | "vt" | "ls";
const tabBp = (t: ThsxDrawerTab | undefined): TabBp | null =>
  t === "tq" || t === "qc" || t === "sl" || t === "gn" || t === "vt" || t === "ls" ? t : null;

export function ThsxDrawerBoPhan({
  chiTiet, loi = false, candidates, hoTroUngVien, ungVienHomNay = null, onMoChonNguoi, exec, busy,
  onGiao, onRut, onNhanKhuon, onYeuCauXuatKhuon, onTraKhuon, onClose, tabDau, dinhKemDem, tenTo, boPhan,
}: Props & { boPhan: NonNullable<Props["boPhan"]> }) {
  const rootRef = useRef<HTMLDivElement>(null);
  useDoRongNganChung();
  const hep = useNganHep(rootRef);
  const cuaSoHep = useCuaSoHep();
  const [tabChon, setTabChon] = useState<TabBp | null>(tabBp(tabDau));
  // Máy tính không có tab Tổng quan (cột phải luôn hiện): ngăn kéo từ hẹp ra rộng thì về Quy cách.
  const activeTab: TabBp = tabChon == null || (tabChon === "tq" && !hep) ? (hep ? "tq" : "qc") : tabChon;
  const bodyRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (bodyRef.current) bodyRef.current.scrollTop = 0;
  }, [activeTab]);

  // Điện thoại: tab không vừa bề ngang — tab đang chọn cuộn vào giữa dải, mép còn tab khuất thì mờ dần.
  const tabsRef = useRef<HTMLDivElement>(null);
  const [mepKhuat, setMepKhuat] = useState({ trai: false, phai: false });
  const doMepKhuat = () => {
    const el = tabsRef.current;
    if (!el) return;
    const trai = el.scrollLeft > 2;
    const phai = el.scrollLeft + el.clientWidth < el.scrollWidth - 2;
    setMepKhuat((cu) => (cu.trai === trai && cu.phai === phai ? cu : { trai, phai }));
  };
  useLayoutEffect(() => {
    const el = tabsRef.current;
    const nut = el?.querySelector<HTMLElement>(".thsx-b-tab.is-on");
    if (el && nut) el.scrollLeft = nut.offsetLeft - (el.clientWidth - nut.offsetWidth) / 2;
    doMepKhuat();
  }, [activeTab, hep, chiTiet?.cong_viec?.id]);
  useEffect(() => {
    const el = tabsRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(doMepKhuat);
    ro.observe(el);
    return () => ro.disconnect();
  }, [chiTiet?.cong_viec?.id]);

  const cv = chiTiet?.cong_viec ?? null;
  const canAssign = !!chiTiet?.quyen?.run_order;
  const chuaGiaoChoToi = !canAssign && chiTiet?.quyen_muc?.run_order === "own";
  const tt = chiTiet?.trang_thai ?? cv?.trang_thai ?? "released";
  const phien = chiTiet?.phien_chay ?? [];
  const phienCuoi = phien.length > 0 ? phien[phien.length - 1] : null;
  const gioChip =
    tt === "running" && phienCuoi ? ` từ ${gioNgan(phienCuoi.bat_dau)}`
      : tt === "paused" && phienCuoi?.ket_thuc ? ` từ ${gioNgan(phienCuoi.ket_thuc)}`
        : tt === "completed" && phienCuoi?.ket_thuc ? ` ${gioNgan(phienCuoi.ket_thuc)}`
          : "";
  const phutChay = cv ? phutChayText(cv) : null;
  const soMe = chiTiet?.san_luong?.batches?.length ?? 0;
  const tabs: { k: TabBp; ten: string; phu?: string }[] = [
    ...(hep ? [{ k: "tq" as const, ten: "Tổng quan" }] : []),
    { k: "qc", ten: "Quy cách" },
    { k: "sl", ten: "Sản lượng", phu: soMe > 0 ? `${soMe} lần` : undefined },
    { k: "gn", ten: "Giao và nhận" },
    { k: "vt", ten: "Vật tư" },
    { k: "ls", ten: "Lịch sử" },
  ];

  // Màn lên kế hoạch không bày "Chưa bắt đầu được vì" (`anVuong`) nên các cờ vướng để trống.
  const cotPhai = cv && chiTiet && (
    <ThsxCotPhai chiTiet={chiTiet} candidates={candidates} ungVienHomNay={ungVienHomNay}
      onMoChonNguoi={onMoChonNguoi} busy={busy} canAssign={canAssign} chuaGiaoChoToi={chuaGiaoChoToi}
      vuong={{ coNguoi: true, khuonChoNhan: false, thieuDauVao: [], vatTu: null }}
      onGiao={onGiao} onRut={onRut} onNhanKhuon={onNhanKhuon} onYeuCauXuatKhuon={onYeuCauXuatKhuon}
      onTraKhuon={onTraKhuon} dinhKemDem={dinhKemDem} hep={hep} napTep={boPhan.napTep} anVuong />
  );
  const bang = (phan: "sl" | "gn" | "vt") => chiTiet && (
    <ThsxExecPanels phan={phan} chiTiet={chiTiet} busy={busy} hoTroUngVien={hoTroUngVien}
      ungVienHomNay={ungVienHomNay} onMoChonNguoi={onMoChonNguoi} exec={exec} tenTo={tenTo} />
  );

  return (
    <div className={`thsx-panel__inner thsx-b${hep ? " is-hep" : ""}`} ref={rootRef}>
      {!cuaSoHep && <ThanhKeoNgan />}

      <header className="thsx-b-hd">
        {hep && (
          <button type="button" className="thsx-b-hd__lui" onClick={onClose} aria-label="Quay lại">
            <span aria-hidden="true">‹</span>
          </button>
        )}
        <div className="thsx-b-hd__chu">
          {cv ? (
            <>
              <div className="thsx-b-hd__crumb">
                <span>{cv.nguon_ma}{cv.nguon_ten ? ` ${cv.nguon_ten}` : ""}</span>
                {cv.khach_hang && !hep && <><i aria-hidden="true">›</i><span>{cv.khach_hang}</span></>}
              </div>
              <div className="thsx-b-hd__ttl">
                <h2>{cv.ten_cong_doan}</h2>
                {!hep && <ChipLoaiBuoc loai_buoc={cv.loai_buoc} nha_cung_cap={cv.nha_cung_cap} />}
                <ChipTT mau={MAU_TT[tt] ?? "xanh"}>{(NHAN_TT[tt] ?? NHAN_TT.released) + gioChip}</ChipTT>
              </div>
            </>
          ) : (
            <div className="thsx-b-hd__ttl"><h2>Chi tiết công việc</h2></div>
          )}
        </div>
        <div className="thsx-b-hd__acts">
          {!hep && boPhan.nutDau}
          {!hep && (
            <button type="button" className="thsx-b-ic" onClick={onClose} aria-label="Đóng">
              <Icon name="x" size={16} />
            </button>
          )}
        </div>
      </header>

      <div className="thsx-b-split">
        <div className="thsx-b-trai">
          {cv && (
            <div ref={tabsRef} onScroll={doMepKhuat} role="tablist"
              className={`thsx-b-tabs${mepKhuat.trai ? " khuat-trai" : ""}${mepKhuat.phai ? " khuat-phai" : ""}`}>
              {tabs.map((t) => (
                <button key={t.k} type="button" role="tab" aria-selected={activeTab === t.k}
                  className={`thsx-b-tab${activeTab === t.k ? " is-on" : ""}`} onClick={() => setTabChon(t.k)}>
                  {t.ten}
                  {t.phu && <span className="thsx-b-tab__phu">{t.phu}</span>}
                </button>
              ))}
            </div>
          )}

          <div className="thsx-panel__body thsx-b-body" ref={bodyRef}>
            {loi && !chiTiet ? (
              <div className="thsx-panel__empty">Không tải được chi tiết công việc.</div>
            ) : !chiTiet ? (
              <EmptyState trangThai="dang-tai" inline />
            ) : !cv ? (
              <div className="thsx-panel__empty">Không tải được chi tiết công việc.</div>
            ) : (
              <>
                {activeTab === "tq" && cotPhai}

                {activeTab === "qc" && (
                  <>
                    {cv.quy_cach && <ThsxQuyCachThe qc={cv.quy_cach} trongNgan />}
                    <section className="thsx-b-sec">
                      <h3 className="thsx-b-sec__h">Kế hoạch</h3>
                      <dl className="thsx-b-kv thsx-b-kv--rong">
                        <dt>Khối lượng</dt><dd>{slText(cv)}</dd>
                        <dt>Dự kiến</dt>
                        <dd>
                          {[
                            cv.du_kien_bat_dau && `${cv.du_kien_ket_thuc ? "" : "từ "}${ngayGio(cv.du_kien_bat_dau)}`,
                            cv.du_kien_ket_thuc && `đến ${ngayGio(cv.du_kien_ket_thuc)}`,
                          ].filter(Boolean).join(" ") || "—"}
                        </dd>
                        {phutChay && <><dt>Chạy máy</dt><dd>{phutChay}</dd></>}
                      </dl>
                    </section>
                    <section className="thsx-b-sec">
                      <h3 className="thsx-b-sec__h">Ghi chú kỹ thuật</h3>
                      {cv.quy_cach?.ghi_chu_ky_thuat?.trim()
                        ? <p className="thsx-b-dando">{cv.quy_cach.ghi_chu_ky_thuat}</p>
                        : <p className="thsx-b-trong">Không có</p>}
                    </section>
                    <section className="thsx-b-sec">
                      <h3 className="thsx-b-sec__h">Ghi chú kế hoạch</h3>
                      {chiTiet.ghi_chu_ke_hoach?.noi_dung?.trim() ? (
                        <>
                          <p className="thsx-b-dando">{chiTiet.ghi_chu_ke_hoach.noi_dung}</p>
                          <p className="thsx-b-ghiboi">
                            {chiTiet.ghi_chu_ke_hoach.nguoi ?? "Không rõ người ghi"}
                            {chiTiet.ghi_chu_ke_hoach.luc ? ` ghi lúc ${ngayGio(chiTiet.ghi_chu_ke_hoach.luc)}` : ""}
                          </p>
                        </>
                      ) : <p className="thsx-b-trong">Không có</p>}
                    </section>
                  </>
                )}

                {activeTab === "sl" && bang("sl")}
                {activeTab === "gn" && bang("gn")}
                {activeTab === "vt" && bang("vt")}
                {activeTab === "ls" && <ThsxTabLichSu congViecId={cv.id} tick={chiTiet} nap={boPhan.napLichSu} />}
              </>
            )}
          </div>
        </div>

        {!hep && cotPhai && (
          <aside className="thsx-b-phai" aria-label="Thông tin việc">{cotPhai}</aside>
        )}
      </div>

      {hep && boPhan.nutDau && <div className="thsx-b-chan">{boPhan.nutDau}</div>}
    </div>
  );
}
