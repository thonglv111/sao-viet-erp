// Khối khai phân việc. Không truyền `vaiId`: bảng đủ mọi khâu (tab Phân việc). Truyền `vaiId`: chỉ hỏi
// vai đó nhận việc gì (ngăn vai trò ở Phòng ban). Cùng một bộ ô chọn người nhận cho cả hai.
import type { CachNhan } from "../../api/phanViec";
import { useTat } from "../../auth/permissions";
import { CongTac } from "../../pages/quy-trinh-duyet/chung";
import { EmptyState } from "../EmptyState";
import { Select } from "../Select";
import { docGio, type DongPhanViec, type PhanViec } from "./usePhanViec";
import "../../pages/quy-trinh-duyet/qtd.css";
import "./phan-viec.css";
import { CANH_BAO } from "./canhBao";

const CACH: { value: CachNhan; label: string }[] = [
  { value: "dispatch", label: "Người chia việc giao" },
  { value: "pool", label: "Ai rảnh thì nhận" },
  { value: "direct", label: "Luôn giao một người" },
];

function CanhBao({ d, onMoPhongBan }: { d: DongPhanViec; onMoPhongBan?: () => void }) {
  if (!d.canhBao.length) return null;
  return (
    <ul className="pv__canh-bao">
      {d.canhBao.map((c) => (
        <li key={c}>
          <span>{CANH_BAO[c]}</span>
          {onMoPhongBan && c !== "assigneeGone" && (
            <button type="button" className="pv__mo" onClick={onMoPhongBan}>Mở Phòng ban</button>
          )}
        </li>
      ))}
    </ul>
  );
}

function ChonCach({ pv, d, khoa }: { pv: PhanViec; d: DongPhanViec; khoa: boolean }) {
  const chiaViec = !useTat()("chia_viec");
  return (
    <Select portal ariaLabel={`Cách nhận của ${d.ten}`} value={d.mode} disabled={khoa}
      options={chiaViec ? CACH : CACH.filter((c) => c.value !== "dispatch")}
      onChange={(mode) => pv.sua(d.type, { mode })} />
  );
}

function ChonNguoiNhan({ pv, d, vaiId, khoa }: { pv: PhanViec; d: DongPhanViec; vaiId: number; khoa: boolean }) {
  const nguoi = pv.vai.find((v) => v.id === vaiId)?.people ?? [];
  return (
    <Select portal searchable ariaLabel={`Người nhận của ${d.ten}`} placeholder="Chọn người"
      value={d.assigneeId ?? 0} disabled={khoa}
      options={nguoi.map((n) => ({ value: n.id, label: n.name }))}
      onChange={(id) => pv.sua(d.type, { assigneeId: id })} />
  );
}

export function KhoiPhanViec({ pv, vaiId, khoa = false, onMoPhongBan }: {
  pv: PhanViec;
  vaiId?: number;
  khoa?: boolean;
  onMoPhongBan?: () => void;
}) {
  const chiaViec = !useTat()("chia_viec");
  const cotHan = chiaViec ? (["hanChia", "hanLam"] as const) : (["hanLam"] as const);
  if (pv.dangTai) return <EmptyState trangThai="dang-tai" inline />;
  if (pv.loi) {
    return (
      <div className="pv__bao pv__bao--loi" role="alert">
        <span>{pv.loi}</span>
        <button type="button" className="btn btn--secondary" onClick={pv.napLai}>Thử lại</button>
      </div>
    );
  }
  const thongBao = (
    <>
      {pv.xungDot && (
        <div className="pv__bao" role="alert">
          <span>Người khác vừa lưu phần này. Tải lại để thấy bản mới rồi sửa tiếp.</span>
          <button type="button" className="btn btn--secondary" onClick={pv.napLai}>Tải lại</button>
        </div>
      )}
      {pv.loiLuu && <div className="pv__bao pv__bao--loi" role="alert">{pv.loiLuu}</div>}
    </>
  );

  if (vaiId !== undefined) {
    const vai = pv.vai.find((v) => v.id === vaiId);
    return (
      <div className="pv">
        {thongBao}
        <ul className="pv__vai">
          {pv.dong.map((d) => {
            const nhan = d.roleId === vaiId;
            return (
              <li key={d.type}>
                <CongTac bat={nhan} khoa={khoa} nhan={d.ten}
                  onDoi={(v) => pv.sua(d.type, { roleId: v ? vaiId : d.vaiDaLuu === vaiId ? null : d.vaiDaLuu })} />
                {!nhan && d.roleId !== null && <span className="qtd__mo">Đang do vai {d.tenVaiDaLuu} nhận</span>}
                {nhan && (
                  <div className="pv__hai-o">
                    <ChonCach pv={pv} d={d} khoa={khoa} />
                    {d.mode === "direct" && <ChonNguoiNhan pv={pv} d={d} vaiId={vaiId} khoa={khoa} />}
                  </div>
                )}
                {nhan && vai && !vai.mayCreate.includes(d.type) && !d.canhBao.some((c) => c.startsWith("cannot")) && (
                  <p className="pv__goi-y">Vai này chưa đủ ô của màn tương ứng ở bảng phân quyền phía trên.</p>
                )}
                {nhan && <CanhBao d={d} />}
              </li>
            );
          })}
        </ul>
      </div>
    );
  }

  // Cột người nhận chỉ cần khi có việc "Luôn giao một người".
  const coNguoi = pv.dong.some((d) => d.roleId !== null && d.mode === "direct");

  return (
    <div className="pv">
      {thongBao}
      <div className="qtd__khung">
        <table className="qtd__bang qtd__bang--the pv__bang">
          <thead>
            <tr>
              <th className="pv__c-viec">Việc</th>
              <th className="pv__c-bat">Đang bật</th>
              {chiaViec && <th className="pv__c-han">Hạn chia (giờ)</th>}
              <th className="pv__c-han">Hạn làm (giờ)</th>
              <th className="pv__c-vai">Vai nhận</th>
              <th className="pv__c-cach">Cách nhận</th>
              {coNguoi && <th className="pv__c-nguoi">Người nhận</th>}
            </tr>
          </thead>
          {pv.dong.map((d) => (
            <tbody key={d.type}>
              <tr className={d.canhBao.length ? "pv__co-canh-bao" : ""}>
                <td data-nhan="Việc">
                  <span className="pv__viec">
                    <span>{d.ten}</span>
                    {d.khi && <span className="pv__khi">{d.khi}</span>}
                  </span>
                </td>
                <td data-nhan="Đang bật">
                  <CongTac bat={d.bat} khoa={khoa || !d.stepId} nhan={d.bat ? "Bật" : "Tắt"}
                    onDoi={(bat) => pv.sua(d.type, { bat })} />
                </td>
                {cotHan.map((o) => (
                  <td key={o} data-nhan={o === "hanChia" ? "Hạn chia (giờ)" : "Hạn làm (giờ)"}>
                    <input className={`input pv__gio${d.roleId === null ? " pv__gio--mo" : ""}`} inputMode="numeric" value={d[o]} disabled={khoa || !d.stepId}
                      placeholder="Không đặt"
                      aria-label={`${o === "hanChia" ? "Hạn chia" : "Hạn làm"} của ${d.ten}, tính bằng giờ`}
                      aria-invalid={docGio(d[o]) === undefined || undefined}
                      onChange={(e) => pv.sua(d.type, { [o]: e.target.value })} />
                  </td>
                ))}
                <td data-nhan="Vai nhận">
                  <Select portal searchable ariaLabel={`Vai nhận của ${d.ten}`} value={d.roleId ?? 0} disabled={khoa}
                    options={[
                      { value: 0, label: "Không giao cho ai" },
                      ...pv.vai.map((v) => ({
                        value: v.id,
                        label: v.title,
                        sub: v.mayCreate.includes(d.type) ? v.department ?? undefined : "Chưa có quyền lập",
                        disabled: !v.mayCreate.includes(d.type),
                      })),
                    ]}
                    onChange={(id) => pv.sua(d.type, { roleId: id || null, assigneeId: null })} />
                </td>
                {d.roleId === null ? (
                  <td className="pv__chua-giao" colSpan={coNguoi ? 2 : 1}>
                    {d.bat && d.stepId && <span>Chưa giao vai nào nên không sinh việc</span>}
                  </td>
                ) : (
                  <>
                    <td data-nhan="Cách nhận"><ChonCach pv={pv} d={d} khoa={khoa} /></td>
                    {coNguoi && (
                      <td data-nhan="Người nhận">
                        {d.mode === "direct" && <ChonNguoiNhan pv={pv} d={d} vaiId={d.roleId} khoa={khoa} />}
                      </td>
                    )}
                  </>
                )}
              </tr>
              {d.canhBao.length > 0 && (
                <tr className="pv__dong-canh-bao">
                  <td colSpan={5 + (chiaViec ? 1 : 0) + (coNguoi ? 1 : 0)}><CanhBao d={d} onMoPhongBan={onMoPhongBan} /></td>
                </tr>
              )}
            </tbody>
          ))}
        </table>
      </div>
    </div>
  );
}
