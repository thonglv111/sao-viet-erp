// Hộp sửa nhanh (bộ phận, ghi chú, khuôn) và ngăn chi tiết của một bước làm chung. Cùng khuôn ngăn bước
// của lệnh. Máy, nhóm thợ và thứ tự do bộ phận chọn nên không có ở đây.
import { useEffect, useMemo, useRef, useState } from "react";
import type { BaiGhepSoDoBuocChung, KhuonChonDuoc } from "../../../api/client";
import { lsxGhepApi } from "../../../api/lsxGhep";
import { Button } from "../../../components/Button";
import { CongThucTip } from "../../../components/CongThucTip";
import { Icon } from "../../../components/Icons";
import { PopoverO } from "../../../components/PopoverO";
import { Select } from "../../../components/Select";
import { chuKichThuoc, chuLoaiKhuon } from "../../../lib/loaiKhuon";
import { nhanDonVi } from "../../lsxBuoc";
import { DanhSachKhuon } from "../../DanhSachKhuon";
import type { DanhMucBuoc } from "../danhMucBuoc";
import { nhapTuBuoc, type NhapBuoc } from "./nhapBuoc";

/** Hộp sửa nhanh đang mở trên một dòng; `truoc` để Huỷ trả lại đúng như cũ. */
export interface HopMo { key: string; kieu: "bp" | "gc" | "khuon"; el: HTMLElement; truoc: NhapBuoc }

interface Props {
  token: string;
  baiId: number;
  gop: BaiGhepSoDoBuocChung[];
  nhap: Record<string, NhapBuoc>;
  danhMuc: DanhMucBuoc;
  canUpdate: boolean;
  mo: string | null;
  setMo: (key: string | null) => void;
  onSua: (key: string, p: Partial<NhapBuoc>) => void;
  oMo: HopMo | null;
  setOMo: (v: HopMo | null) => void;
  khuon: Record<string, KhuonChonDuoc[] | "loi">;
  setKhuon: (fn: (cu: Record<string, KhuonChonDuoc[] | "loi">) => Record<string, KhuonChonDuoc[] | "loi">) => void;
}

export function HopBuocChung({
  token, baiId, gop, nhap, danhMuc, canUpdate, mo, setMo, onSua, oMo, setOMo, khuon, setKhuon,
}: Props) {
  const dongO = () => setOMo(null);
  const cua = (g: BaiGhepSoDoBuocChung) => nhap[g.step_key] ?? nhapTuBuoc(g);
  const buocO = oMo ? gop.find((g) => g.step_key === oMo.key) : undefined;
  const iMo = gop.findIndex((g) => g.step_key === mo);
  const gMo = iMo >= 0 ? gop[iMo] : undefined;

  // Danh sách khuôn chỉ tải khi mở ngăn hoặc hộp khuôn của bước; khuôn đang chọn đã có sẵn theo bước.
  const gKhuon = oMo?.kieu === "khuon" ? buocO : gMo;
  const napCho = gKhuon?.requires_tooling ? gKhuon : undefined;
  const khoaNap = napCho && `${napCho.step_key}:${(napCho.khuon_ids ?? []).join()}`;
  useEffect(() => {
    if (!napCho) return;
    let huy = false;
    const key = napCho.step_key;
    lsxGhepApi.khuon(token, baiId, napCho.tooling_types ?? [], napCho.khuon_ids ?? [])
      .then((ds) => !huy && setKhuon((cu) => ({ ...cu, [key]: ds })))
      .catch(() => !huy && setKhuon((cu) => ({ ...cu, [key]: cu[key] ?? "loi" })));
    return () => {
      huy = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- tính thử dựng lại `gop`, chỉ tải khi bước đổi
  }, [token, baiId, khoaNap]);
  const khuonCua = (g: BaiGhepSoDoBuocChung) => khuonCuaBuoc(khuon, g);
  const taiCua = (g: BaiGhepSoDoBuocChung) => {
    const ds = khuon[g.step_key];
    return ds === "loi" ? "loi" : ds ? "xong" : "dang";
  };

  return (
    <>
      {oMo?.kieu === "khuon" && buocO && (
        <PopoverO anchor={oMo.el} width={360} label="Khuôn của bước" onDong={dongO}>
          <div className="khsx-khuon-hop">
            <span className="popo__lb">Khuôn của bước</span>
            <ChonKhuonChung
              trongHop
              n={cua(buocO)}
              khuon={khuonCua(buocO)}
              khuonTai={taiCua(buocO)}
              canUpdate={canUpdate}
              onSua={(p) => {
                onSua(oMo.key, p);
                if ((p.khuon_be_ids?.length ?? 0) > cua(buocO).khuon_be_ids.length) dongO();
              }}
            />
          </div>
        </PopoverO>
      )}
      {oMo && oMo.kieu !== "khuon" && buocO && (
        <PopoverO
          anchor={oMo.el}
          width={320}
          label={oMo.kieu === "bp" ? "Bộ phận làm" : "Ghi chú kỹ thuật cho thợ"}
          onDong={dongO}
          onHuy={canUpdate ? () => { onSua(oMo.key, oMo.truoc); setOMo(null); } : undefined}
        >
          {oMo.kieu === "bp" ? (
            <>
              <label className="popo__lb" htmlFor="popo-bpc">Bộ phận làm</label>
              <OBoPhan
                id="popo-bpc"
                g={buocO}
                value={cua(buocO).department_id}
                disabled={!canUpdate}
                onChange={(v) => onSua(oMo.key, { department_id: v })}
              />
              <span className="popo__hint">Máy và nhóm thợ do bộ phận chọn ở Kế hoạch bộ phận.</span>
            </>
          ) : (
            <>
              <label className="popo__lb" htmlFor="popo-gcc">Ghi chú kỹ thuật cho thợ</label>
              <textarea
                id="popo-gcc"
                className="khsx-textarea-std popo__ta"
                rows={3}
                readOnly={!canUpdate}
                value={cua(buocO).ghi_chu}
                onChange={(e) => onSua(oMo.key, { ghi_chu: e.target.value })}
              />
            </>
          )}
        </PopoverO>
      )}

      {gMo && (
        <NganBuocChung
          g={gMo}
          i={iMo}
          tong={gop.length}
          n={cua(gMo)}
          khuon={khuonCua(gMo)}
          khuonTai={taiCua(gMo)}
          danhMuc={danhMuc}
          canUpdate={canUpdate}
          onSua={(p) => onSua(gMo.step_key, p)}
          onDong={() => setMo(null)}
          onDi={(k) => gop[iMo + k] && setMo(gop[iMo + k].step_key)}
        />
      )}
    </>
  );
}

/** Mọi khuôn biết được của một bước: danh sách đã tải cộng khuôn đang chọn sẵn. */
export function khuonCuaBuoc(
  khuon: Record<string, KhuonChonDuoc[] | "loi">, g: BaiGhepSoDoBuocChung,
): KhuonChonDuoc[] {
  const ds = khuon[g.step_key];
  return [...(Array.isArray(ds) ? ds : []), ...(g.khuons ?? [])];
}

function OBoPhan({ id, g, value, disabled, onChange }: {
  id?: string;
  g: BaiGhepSoDoBuocChung;
  value: number | null;
  disabled: boolean;
  onChange: (v: number | null) => void;
}) {
  const ds = g.bo_phan_chon ?? [];
  if (!ds.length) {
    return (
      <span className="khsx-field__hint" id={id}>
        Chưa có bộ phận nào nhận công đoạn này. Khai bộ phận nhận ở danh mục Công đoạn.
      </span>
    );
  }
  return (
    <Select
      id={id}
      searchable
      portal
      className="khsx-select-std"
      value={value}
      disabled={disabled}
      ariaLabel="Bộ phận làm"
      placeholder="Chọn bộ phận"
      searchPlaceholder="Gõ tên bộ phận"
      options={ds.map((b) => ({ value: b.id as number | null, label: b.ten, hint: `${b.so_nhom} nhóm làm được` }))}
      onChange={(v) => onChange(v == null ? null : Number(v))}
    />
  );
}

/** Khuôn của một bước làm chung: các khuôn đang dùng và ô chọn thêm. */
function ChonKhuonChung({ trongHop = false, n, khuon, khuonTai, canUpdate, onSua }: {
  /** Trong hộp bật trên dòng bước: danh sách khuôn hiện thẳng, bấm là chọn. */
  trongHop?: boolean;
  n: NhapBuoc;
  khuon: KhuonChonDuoc[];
  khuonTai: "dang" | "xong" | "loi";
  canUpdate: boolean;
  onSua: (p: Partial<NhapBuoc>) => void;
}) {
  const khuonChon = n.khuon_be_ids
    .map((id) => khuon.find((k) => k.id === id))
    .filter((k): k is KhuonChonDuoc => !!k);
  const conLai = khuon
    .filter((k, j) => !n.khuon_be_ids.includes(k.id) && khuon.findIndex((x) => x.id === k.id) === j)
    .map((k) => ({
      value: String(k.id),
      label: k.ten || k.ma,
      sub: [k.ma, chuKichThuoc(k.dai_cm, k.rong_cm)].filter(Boolean).join(" "),
    }));
  const chon = (v: string) => v && onSua({ khuon_be_ids: [...n.khuon_be_ids, Number(v)] });
  const loiNhan = khuonTai === "dang" ? "Đang tải danh sách khuôn"
    : khuonTai === "loi" ? "Chưa tải được danh sách khuôn, đóng rồi mở lại bước"
      : khuon.length ? null : "Chưa có khuôn nào hợp loại";
  return (
    <>
      {khuonChon.length > 0 && (
        <ul className="gb-khuon">
          {khuonChon.map((k) => (
            <li key={k.id}>
              <span>{k.ma}</span>
              <span className="gb-khuon__ten">{k.ten}</span>
              <span className="khsx-muted">{chuKichThuoc(k.dai_cm, k.rong_cm)}</span>
              {canUpdate && (
                <button
                  type="button"
                  className="khsx-xlink"
                  aria-label={`Bỏ khuôn ${k.ma}`}
                  onClick={() => onSua({ khuon_be_ids: n.khuon_be_ids.filter((x) => x !== k.id) })}
                >
                  Bỏ
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {canUpdate && trongHop && (loiNhan
        ? <span className="popo__hint">{loiNhan}</span>
        : <DanhSachKhuon khuon={conLai} onChon={chon} />)}
      {canUpdate && !trongHop && (
        <Select
          searchable
          portal
          className="khsx-select-std"
          value=""
          ariaLabel="Chọn khuôn cho bước"
          disabled={khuonTai !== "xong"}
          placeholder={loiNhan ?? "Chọn khuôn"}
          searchPlaceholder="Gõ tên hoặc mã khuôn"
          options={conLai}
          onChange={chon}
        />
      )}
    </>
  );
}

function NganBuocChung({ g, i, tong, n, khuon, khuonTai, danhMuc, canUpdate, onSua, onDong, onDi }: {
  g: BaiGhepSoDoBuocChung;
  i: number;
  tong: number;
  n: NhapBuoc;
  khuon: KhuonChonDuoc[];
  khuonTai: "dang" | "xong" | "loi";
  danhMuc: DanhMucBuoc;
  canUpdate: boolean;
  onSua: (p: Partial<NhapBuoc>) => void;
  onDong: () => void;
  onDi: (k: 1 | -1) => void;
}) {
  const [tab, setTab] = useState<"cau_hinh" | "vat_tu">("cau_hinh");
  const tieuDe = useRef<HTMLHeadingElement>(null);
  const hop = useRef<HTMLDivElement>(null);
  useEffect(() => tieuDe.current?.focus(), [g.step_key]);
  const them = useMemo(() => (danhMuc.vatTuRefs ?? [])
    .filter((x) => !n.vat_tus.some((v) => v.vat_tu_id === x.id))
    .map((x) => ({ value: String(x.id), label: `${x.ten} (${nhanDonVi(x.donVi)})`, search: x.ma ?? "" })),
  [danhMuc.vatTuRefs, n.vat_tus]);
  const suaVt = (k: number, p: Partial<NhapBuoc["vat_tus"][number]>) =>
    onSua({ vat_tus: n.vat_tus.map((v, j) => (j === k ? { ...v, ...p } : v)) });

  return (
    <div className="khsx-scrim" onMouseDown={(e) => e.target === e.currentTarget && onDong()}>
      <div
        ref={hop}
        className="khsx-drawer khsx-drawer--buoc"
        role="dialog"
        aria-modal="true"
        aria-labelledby="gb-buoc"
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            e.stopPropagation();
            onDong();
          }
          if (e.key !== "Tab") return;
          const ds = hop.current?.querySelectorAll<HTMLElement>("button:not([disabled]), input:not([disabled])");
          if (!ds?.length) return;
          const cuoi = ds[ds.length - 1];
          const dich = !e.shiftKey && document.activeElement === cuoi ? ds[0]
            : e.shiftKey && document.activeElement === ds[0] ? cuoi : null;
          if (dich) {
            e.preventDefault();
            dich.focus();
          }
        }}
      >
        <header className="khsx-drawer__head">
          <div className="khsx-drawer__head-main">
            <div className="khsx-drawer__head-info">
              <div className="khsx-drawer__head-meta">
                <span className="khsx-step-kicker">BƯỚC LÀM CHUNG {i + 1}/{tong}</span>
              </div>
              <h2 className="khsx-drawer__title-main" id="gb-buoc" tabIndex={-1} ref={tieuDe}>{g.ten}</h2>
            </div>
            <div className="khsx-drawer__head-actions">
              <div className="khsx-nav-group" role="group" aria-label="Điều hướng bước">
                <button type="button" className="khsx-nav-btn" disabled={i === 0} onClick={() => onDi(-1)} aria-label="Bước trước">
                  <Icon name="chevron" size={14} style={{ transform: "rotate(90deg)" }} />
                </button>
                <button type="button" className="khsx-nav-btn" disabled={i >= tong - 1} onClick={() => onDi(1)} aria-label="Bước sau">
                  <Icon name="chevron" size={14} style={{ transform: "rotate(-90deg)" }} />
                </button>
              </div>
              <button type="button" className="khsx-close-btn" onClick={onDong} aria-label="Đóng">
                <Icon name="x" size={16} />
              </button>
            </div>
          </div>
          <nav className="khsx-tabs-bar" aria-label="Phân đoạn nội dung">
            {([["cau_hinh", "Cấu hình"], ["vat_tu", "Vật tư"]] as const).map(([k, chu]) => (
              <button key={k} type="button" className={`khsx-tab-btn ${tab === k ? "is-active" : ""}`} onClick={() => setTab(k)}>
                <span className="khsx-tab-label">{chu}</span>
                {k === "vat_tu" && n.vat_tus.length > 0 && <span className="khsx-tab-badge">{n.vat_tus.length}</span>}
              </button>
            ))}
          </nav>
        </header>

        <div className="khsx-drawer__body">
          {tab === "cau_hinh" && (
            <div className="khsx-tab-pane">
              <section className="khsx-section-card">
                <div className="khsx-nhan-dien-grid">
                  <div className="khsx-field">
                    <span className="khsx-field__label">Bộ phận nhận</span>
                    <OBoPhan g={g} value={n.department_id} disabled={!canUpdate} onChange={(v) => onSua({ department_id: v })} />
                  </div>
                  <label className="khsx-field">
                    <span className="khsx-field__label">Số giờ kế hoạch</span>
                    <input
                      className="khsx-input-std"
                      inputMode="decimal"
                      disabled={!canUpdate}
                      value={n.so_gio}
                      onChange={(e) => /^\d*[.,]?\d*$/.test(e.target.value) && onSua({ so_gio: e.target.value })}
                    />
                  </label>
                  <label className="khsx-field khsx-field--wide">
                    <span className="khsx-field__label">Ghi chú kỹ thuật cho thợ</span>
                    <input
                      className="khsx-input-std"
                      disabled={!canUpdate}
                      value={n.ghi_chu}
                      onChange={(e) => onSua({ ghi_chu: e.target.value })}
                    />
                  </label>
                  {g.thanh_vien.filter((t) => t.ghi_chu_ky_thuat).map((t) => (
                    <div key={t.lsx_id} className="khsx-field khsx-field--wide">
                      <span className="khsx-field__label">Ghi chú của {t.lsx_ma}</span>
                      <span className="khsx-val-text">{t.ghi_chu_ky_thuat}</span>
                    </div>
                  ))}
                </div>
              </section>
              {g.requires_tooling && (
                <section className="khsx-section-card">
                  <div className="khsx-section-card__head">
                    <h3 className="khsx-section-card__title">Khuôn của bước ({chuLoaiKhuon(g.tooling_types)})</h3>
                  </div>
                  <ChonKhuonChung {...{ n, khuon, khuonTai, canUpdate, onSua }} />
                </section>
              )}
            </div>
          )}

          {tab === "vat_tu" && (
            <div className="khsx-tab-pane">
              <section className="khsx-section-card">
                <div className="khsx-vattu-table-wrap">
                  <table className="khsx-vattu-table khsx-vattu-table--lsx">
                    <thead className="khsx-vattu-thead">
                      <tr>
                        <th className="khsx-vattu-th">VẬT TƯ</th>
                        <th className="khsx-vattu-th" style={{ width: 240, textAlign: "right" }}>ĐỊNH MỨC</th>
                        <th className="khsx-vattu-th" style={{ width: 48 }} aria-label="Xoá" />
                      </tr>
                    </thead>
                    <tbody className="khsx-vattu-tbody">
                      {n.vat_tus.length === 0 && (
                        <tr className="khsx-vattu-tr">
                          <td colSpan={3} className="khsx-vattu-td khsx-muted" style={{ textAlign: "center", padding: 20 }}>
                            Bước này chưa khai vật tư nào.
                          </td>
                        </tr>
                      )}
                      {n.vat_tus.map((v, k) => {
                        const goiY = g.vat_tu_goi_y.find((x) => x.vat_tu_id === v.vat_tu_id);
                        const soMay = goiY?.so_luong ?? null;
                        const suaTay = v.nguon === "thu_cong" && soMay != null && Number(v.so_luong) !== soMay;
                        return (
                          <tr className="khsx-vattu-tr" key={v.vat_tu_id}>
                            <td className="khsx-vattu-td khsx-vattu-td--info">
                              <div className="khsx-vattu-cell-name">
                                <span className="khsx-vattu-code">{v.ma}</span>
                                <CongThucTip tieuDe={v.ten} congThuc={goiY?.dien_giai}>
                                  <span className="khsx-vattu-name">{v.ten}</span>
                                </CongThucTip>
                              </div>
                              {goiY && !goiY.dien_giai && goiY.ly_do && (
                                <span className="khsx-vattu-no-formula">Chưa tự tính được: {goiY.ly_do}</span>
                              )}
                            </td>
                            <td className="khsx-vattu-td khsx-vattu-td--input">
                              <div className="khsx-vattu-dinh-muc">
                                <div className="khsx-vattu-input-group">
                                  <input
                                    type="number"
                                    inputMode="decimal"
                                    min={0}
                                    step="any"
                                    className="khsx-vattu-num-input"
                                    aria-label={`Định mức ${v.ten}`}
                                    disabled={!canUpdate}
                                    value={v.so_luong}
                                    onChange={(e) => suaVt(k, { so_luong: e.target.value, nguon: "thu_cong" })}
                                  />
                                  <span className="khsx-vattu-unit-tag">{nhanDonVi(v.don_vi)}</span>
                                </div>
                                {suaTay && canUpdate && (
                                  <button
                                    type="button"
                                    className="khsx-vattu-tinh-lai"
                                    onClick={() => suaVt(k, { so_luong: String(soMay), nguon: "dinh_muc" })}
                                  >
                                    Tính lại theo công thức
                                  </button>
                                )}
                              </div>
                            </td>
                            <td className="khsx-vattu-td khsx-vattu-td--action" style={{ textAlign: "center" }}>
                              {canUpdate && (
                                <button
                                  type="button"
                                  className="khsx-vattu-del-btn"
                                  aria-label={`Bỏ ${v.ten}`}
                                  onClick={() => onSua({ vat_tus: n.vat_tus.filter((_, j) => j !== k) })}
                                >
                                  <Icon name="x" size={14} />
                                </button>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                    {canUpdate && danhMuc.vatTuRefs && (
                      <tfoot className="khsx-vattu-tfoot">
                        <tr>
                          <td colSpan={3} className="khsx-vattu-td-add">
                            <div className="khsx-vattu-add-bar">
                              <span className="khsx-vattu-add-icon">＋</span>
                              <Select
                                searchable
                                portal
                                className="khsx-vattu-select-clean"
                                value=""
                                options={them}
                                placeholder="Thêm vật tư"
                                ariaLabel="Thêm vật tư vào bước chung"
                                searchPlaceholder="Gõ tên hoặc mã vật tư"
                                onChange={(id) => {
                                  const x = danhMuc.vatTuRefs?.find((v) => v.id === Number(id));
                                  if (!x) return;
                                  const sl = g.vat_tu_goi_y.find((v) => v.vat_tu_id === x.id)?.so_luong;
                                  onSua({
                                    vat_tus: [...n.vat_tus, {
                                      vat_tu_id: x.id, ma: x.ma ?? "", ten: x.ten, don_vi: x.donVi ?? "",
                                      so_luong: sl != null ? String(sl) : "", nguon: sl != null ? "dinh_muc" : "thu_cong",
                                    }],
                                  });
                                }}
                              />
                            </div>
                          </td>
                        </tr>
                      </tfoot>
                    )}
                  </table>
                </div>
              </section>
            </div>
          )}
        </div>

        <footer className="khsx-drawer__foot">
          <p className="khsx-drawer__tally">{canUpdate && "Sửa ở đây chưa ghi lại, đóng ngăn rồi bấm Lưu thay đổi."}</p>
          <div className="khsx-drawer__footbtns">
            <Button variant="secondary" onClick={onDong}>Xong</Button>
          </div>
        </footer>
      </div>
    </div>
  );
}
