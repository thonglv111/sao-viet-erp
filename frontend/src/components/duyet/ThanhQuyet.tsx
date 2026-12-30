// Người duyệt làm gì trên một việc: ô ý kiến, Thêm (bốn mục), Trả lại, Duyệt, Duyệt và sang việc kế tiếp.
// Theo `decision-bar.tsx` của qt-mold. Duyệt đi qua `HoanDuyet` (chờ 5 giây), việc khác gửi ngay.
// Máy chủ quyết nút nào hiện (`viec.actions`); người không giữ việc không thấy nút.
import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowRightLeft, Check, ChevronsRight, MessageCircleQuestion, MoreHorizontal, Undo2, UserPlus, Users, X,
} from "lucide-react";

import { ApiError } from "../../api/client";
import { maLoiDuyet } from "../../api/duyet";
import { duyetViecApi, type ChiTietViec, type HanhDong, type ONhap, type ThanLamViec } from "../../api/duyetViec";
import { hopThuApi } from "../../api/hopThu";
import { phatToast } from "../../lib/toastNoi";
import { ChonGio } from "../ChonNgay";
import { ConfirmDialog } from "../ConfirmDialog";
import "./hop-duyet.css";
import { PopoverO } from "../PopoverO";
import { Select } from "../Select";
import { cauDaQuyet } from "./daQuyet";
import { duyetSau5Giay, ghiViecDaXong, useDangChoDuyet } from "./HoanDuyet";
import { CHU_CHON_NGUOI, HopChonNguoi, type ViecChonNguoi } from "./HopChonNguoi";
import { chuQuyet } from "./duongDi";
import { HopTraLai, type DongCanSua } from "./HopTraLai";
import "./thanh-quyet.css";
import { TomTatChungTu } from "./TomTatChungTu";

const BIEU_TUONG: Record<ViecChonNguoi, typeof Users> = {
  consult: MessageCircleQuestion,
  addAfter: UserPlus,
  addWith: Users,
  transfer: ArrowRightLeft,
};

export function tenDon(viec: Pick<ChiTietViec, "typeTitle" | "number">): string {
  return viec.number ? `${viec.typeTitle} ${viec.number}` : viec.typeTitle;
}

const coGiaTri = (v: unknown) => v !== undefined && v !== null && v !== "";

export function ThanhQuyet({
  token,
  viec,
  kieu = "day",
  truoc,
  dong,
  coViecKe = false,
  onDuyet,
  onThayDoi,
  chiHop,
}: {
  token: string;
  viec: ChiTietViec;
  /** "day": đáy ngăn đọc, có ô ý kiến. "dau": chỉ các nút, cho đầu ngăn chứng từ. */
  kieu?: "day" | "dau";
  /** Đứng đầu hàng nút, vd "Mở chứng từ". Hiện cả khi không có gì để quyết. */
  truoc?: ReactNode;
  /** Dòng hàng của chứng từ, để tick dòng cần sửa khi trả lại. */
  dong?: readonly DongCanSua[];
  /** Còn việc đứng sau trong danh sách: hiện "Duyệt và sang việc kế tiếp" làm nút chính. */
  coViecKe?: boolean;
  /** Gọi ngay lúc bấm Duyệt (chưa gửi). */
  onDuyet?: (sangViecKe: boolean) => void;
  /** Gọi sau khi một việc khác đã tới máy chủ, hoặc người khác đã quyết trước. */
  onThayDoi?: () => void;
  /** Chỉ hộp xác nhận Duyệt (ô ý kiến, ô điền), mở sẵn: nút Duyệt trên dòng danh sách dùng. */
  chiHop?: { onDong: () => void };
}) {
  // Đổi việc thì bỏ chữ đang gõ và mọi hộp đang mở.
  return (
    <Thanh
      key={viec.taskId}
      {...{ token, viec, kieu: chiHop ? "dau" as const : kieu, truoc, dong, coViecKe, onDuyet, onThayDoi, chiHop }}
    />
  );
}

function Thanh({
  token,
  viec,
  kieu,
  truoc,
  dong,
  coViecKe,
  onDuyet,
  onThayDoi,
  chiHop,
}: Parameters<typeof ThanhQuyet>[0] & { kieu: "day" | "dau"; coViecKe: boolean }) {
  const [yKien, setYKien] = useState("");
  const [nhap, setNhap] = useState<Record<string, unknown>>(
    () => Object.fromEntries(viec.inputs.filter((o) => coGiaTri(o.value)).map((o) => [o.key, o.value])),
  );
  const [thieu, setThieu] = useState<{ yKien: boolean; o: string[] }>({ yKien: false, o: [] });
  const [traLai, setTraLai] = useState(false);
  const [chonNguoi, setChonNguoi] = useState<ViecChonNguoi | null>(null);
  const [hopDuyet, setHopDuyet] = useState(!!chiHop);
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const [dangGui, setDangGui] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const daBam = useDangChoDuyet().has(viec.taskId);
  // Người khác quyết trong lúc mình đang gõ: chữ đã gõ vẫn nằm đó tới khi người dùng đọc xong và bỏ.
  const biVuot = viec.status === "notNeeded";
  const [aiQuyet, setAiQuyet] = useState<string | null>(null);
  useEffect(() => {
    if (!biVuot) return;
    let song = true;
    hopThuApi.ketQuaViec(token, viec.taskId)
      .then((k) => { if (song) setAiQuyet(cauDaQuyet(k)); })
      .catch(() => {});
    return () => { song = false; };
  }, [token, viec.taskId, biVuot]);

  const { actions } = viec;
  const hoiYKien = actions.answer;
  const ketThuc = viec.level?.returnTo === "end";
  const chu = chuQuyet(viec.type);
  const batGhi = viec.level?.requireComment ?? false;
  const them = (["consult", "addAfter", "addWith", "transfer"] as const).filter((a) => actions[a]);
  const coQuyet = actions.approve || actions.reject || hoiYKien || them.length > 0;
  const day = kieu === "day";
  // Đã bấm Duyệt: thanh Hoàn tác nói thay, chân chỉ còn nút đứng trước (nếu có).
  const conChu = biVuot && yKien.trim() !== "";
  if ((!coQuyet || daBam) && !truoc && !traLai && !conChu && !aiQuyet) return null;

  /** Gửi ngay một việc khác Duyệt. Trả true khi đã xong. */
  async function gui(hanhDong: HanhDong, than: ThanLamViec, xong: string): Promise<boolean> {
    setDangGui(true);
    setLoi(null);
    try {
      await duyetViecApi.lam(token, viec.taskId, hanhDong, than);
      // Những việc này kết thúc phần của mình: ẩn nút ngay, không đợi lượt đọc lại.
      if (hanhDong === "reject" || hanhDong === "answer" || hanhDong === "transfer") ghiViecDaXong([viec.taskId], hanhDong);
      phatToast(xong, hanhDong === "reject" ? "info" : "ok");
      setYKien("");
      onThayDoi?.();
      return true;
    } catch (e) {
      const cau = e instanceof ApiError ? e.message : "Chưa thực hiện được. Thử lại.";
      // Người khác quyết trước: nói rõ ai và lúc nào. Hộp đang mở thì giữ nguyên cùng chữ đã gõ.
      if (maLoiDuyet(e) === "TASK_NOT_PENDING") {
        const ai = await hopThuApi.ketQuaViec(token, viec.taskId).then(cauDaQuyet).catch(() => null);
        setLoi(ai ?? cau);
        if (hanhDong === "answer") phatToast(ai ?? cau, "warn");
        onThayDoi?.();
        return false;
      }
      const loiCau = e instanceof ApiError && e.status === 0 ? `Chưa gửi được. ${cau}` : cau;
      setLoi(loiCau);
      if (hanhDong === "answer") phatToast(loiCau, "warn");
      return false;
    } finally {
      setDangGui(false);
    }
  }

  function kiem(): boolean {
    const o = viec.inputs.filter((x) => x.required && !coGiaTri(nhap[x.key])).map((x) => x.key);
    const thieuGhi = batGhi && !yKien.trim();
    setThieu({ yKien: thieuGhi, o });
    return !thieuGhi && o.length === 0;
  }

  function duyet(sangKe: boolean) {
    // Đầu ngăn không có ô gõ: bước bắt ghi ý kiến hay có ô phải điền thì mở hộp.
    if (!day && !hopDuyet && (batGhi || viec.inputs.length > 0)) {
      setHopDuyet(true);
      return;
    }
    if (!kiem()) return;
    duyetSau5Giay(token, [{
      taskId: viec.taskId,
      tieuDe: tenDon(viec),
      yKien: yKien.trim() || undefined,
      nhap: viec.inputs.length ? nhap : undefined,
    }]);
    setHopDuyet(false);
    setYKien("");
    onDuyet?.(sangKe);
  }

  const oGo = (
    <>
      {viec.inputs.map((o) => (
        <ONhapDuyet
          key={o.key}
          o={o}
          giaTri={nhap[o.key]}
          thieu={thieu.o.includes(o.key)}
          onDoi={(v) => setNhap((cu) => ({ ...cu, [o.key]: v }))}
        />
      ))}
      <label className="dy-quyet__o">
        <textarea
          aria-label="Ý kiến"
          className="input dy-quyet__chu"
          rows={2}
          maxLength={2000}
          placeholder={batGhi ? "Ghi ý kiến (bước này bắt buộc)" : "Ghi ý kiến (không bắt buộc)"}
          value={yKien}
          aria-invalid={thieu.yKien}
          onChange={(e) => setYKien(e.target.value)}
        />
        {thieu.yKien && <span className="field__error" role="alert">Bước này bắt ghi ý kiến khi duyệt.</span>}
      </label>
    </>
  );

  const hop = (
    <ConfirmDialog
      tieuDeNhe
      open={hopDuyet}
      title={`${chu.duyet} ${tenDon(viec)}`}
      confirmLabel={chu.duyet}
      cancelLabel="Thôi"
      closeOnBackdrop={false}
      onCancel={() => { setHopDuyet(false); chiHop?.onDong(); }}
      onConfirm={() => duyet(false)}
    >
      {/* Mở từ dòng danh sách thì không có ngăn bên cạnh: hộp phải tự nói đang duyệt gì. */}
      {chiHop && (
        <div className="dy-quyet__dang">
          {viec.summary.party && <p>{viec.summary.party}</p>}
          <TomTatChungTu tom={viec.summary} />
        </div>
      )}
      {oGo}
    </ConfirmDialog>
  );
  if (chiHop) return hop;

  return (
    <div className={`dy-quyet dy-quyet--${kieu}`} role="group" aria-label="Quyết định của bạn">
      {day && !daBam && (actions.approve || actions.reject || hoiYKien) && oGo}
      {(aiQuyet || conChu) && (
        <div className="dy-quyet__vuot" role="alert">
          {aiQuyet && <p>{aiQuyet}</p>}
          {conChu && (
            <>
              <label className="dy-quyet__o">
                <span>Ý kiến bạn đang gõ, chưa gửi</span>
                <textarea className="input dy-quyet__chu" rows={2} readOnly value={yKien} />
              </label>
              <button type="button" className="btn btn--secondary" onClick={() => setYKien("")}>Đã đọc, bỏ chữ này</button>
            </>
          )}
        </div>
      )}
      {viec.approveWarning && !daBam && <p className="dy-quyet__canh">{viec.approveWarning}</p>}
      <div className="dy-quyet__hang">
        {truoc && <span className="dy-quyet__truoc">{truoc}</span>}
        {!daBam && (
          <>
            {them.length > 0 && (
              <button
                type="button"
                className="btn btn--secondary"
                data-action="them"
                aria-haspopup="menu"
                aria-expanded={menu !== null}
                disabled={dangGui}
                onClick={(e) => setMenu(menu ? null : e.currentTarget)}
              >
                <MoreHorizontal size={16} aria-hidden="true" />
                <span>Thêm</span>
              </button>
            )}
            {hoiYKien && (
              <>
                <button
                  type="button"
                  className="btn dy-quyet__tra"
                  disabled={dangGui}
                  onClick={() => void gui("answer", { agree: false, comment: yKien.trim() || undefined }, "Đã trả lời.")}
                >
                  <X size={16} aria-hidden="true" />Không đồng ý
                </button>
                <button
                  type="button"
                  className="btn btn--accent"
                  disabled={dangGui}
                  onClick={() => void gui("answer", { agree: true, comment: yKien.trim() || undefined }, "Đã trả lời.")}
                >
                  <Check size={16} aria-hidden="true" />Đồng ý
                </button>
              </>
            )}
            {actions.reject && (
              <button
                type="button"
                className="btn dy-quyet__tra"
                data-action="reject"
                disabled={dangGui}
                onClick={() => { setLoi(null); setTraLai(true); }}
              >
                {ketThuc ? <X size={16} aria-hidden="true" /> : <Undo2 size={16} aria-hidden="true" />}
                {chu.tuChoi ?? (ketThuc ? "Từ chối" : "Trả lại")}
              </button>
            )}
            {actions.approve && (
              <button
                type="button"
                className={`btn ${day && coViecKe ? "dy-quyet__phu" : "btn--accent"}`}
                data-action="approve"
                // Máy chủ đã nói trước là sẽ chặn (`approveWarning`): khóa luôn, câu lý do nằm ngay trên.
                disabled={dangGui || !!viec.approveWarning}
                onClick={() => duyet(false)}
              >
                <Check size={16} aria-hidden="true" />{chu.duyet}
              </button>
            )}
            {actions.approve && day && coViecKe && (
              <button
                type="button"
                className="btn btn--accent dy-quyet__ke"
                data-action="approve-next"
                disabled={dangGui || !!viec.approveWarning}
                onClick={() => duyet(true)}
              >
                <ChevronsRight size={16} aria-hidden="true" />Duyệt và sang việc kế tiếp
              </button>
            )}
          </>
        )}
      </div>

      {menu && (
        <PopoverO anchor={menu} role="menu" label="Thêm thao tác" width={260} onDong={() => setMenu(null)}>
          <div className="dy-quyet__menu">
            {them.map((a) => {
              const Icon = BIEU_TUONG[a];
              return (
                <button
                  key={a}
                  type="button"
                  role="menuitem"
                  onClick={() => { setMenu(null); setLoi(null); setChonNguoi(a); }}
                >
                  <Icon size={16} aria-hidden="true" />{CHU_CHON_NGUOI[a].ten}
                </button>
              );
            })}
          </div>
        </PopoverO>
      )}

      <HopTraLai
        mo={traLai}
        tenLoai={viec.typeTitle}
        chu={chu.tuChoi}
        returnTo={viec.level?.returnTo ?? "submitter"}
        conCho={viec.level?.rejectEnds === false ? viec.level.quorum : null}
        nguoiGui={viec.submitter?.name ?? null}
        dich={viec.returnTargets}
        guiLaiDuoc={viec.canResubmit}
        dong={dong}
        yKienSan={yKien.trim()}
        dangGui={dangGui}
        loi={loi}
        onDong={() => { setTraLai(false); setLoi(null); }}
        onGui={(than) =>
          void gui("reject", than, viec.level?.rejectEnds === false ? "Đã ghi ý kiến từ chối."
          : chu.tuChoi ? "Đã chọn giữ nguyên đơn." : ketThuc ? "Đã từ chối." : "Đã trả lại.").then((ok) => { if (ok) setTraLai(false); })
        }
      />
      <HopChonNguoi
        token={token}
        viec={chonNguoi}
        dangGui={dangGui}
        loi={loi}
        onDong={() => setChonNguoi(null)}
        onGui={(userIds, chu) => {
          const a = chonNguoi!;
          const than: ThanLamViec = { userIds };
          if (a === "consult") than.comment = chu || undefined;
          if (a === "transfer") than.reason = chu;
          void gui(a, than, CHU_CHON_NGUOI[a].xong).then((ok) => { if (ok) setChonNguoi(null); });
        }}
      />
      {!day && hop}
    </div>
  );
}

function ONhapDuyet({ o, giaTri, thieu, onDoi }: {
  o: ONhap;
  giaTri: unknown;
  thieu: boolean;
  onDoi: (v: unknown) => void;
}) {
  const nhan = o.required ? o.label : `${o.label} (không bắt buộc)`;
  const chu = typeof giaTri === "string" ? giaTri : "";
  return (
    <div className="dy-quyet__nhap">
      {o.kind === "boolean" ? (
        <label className="dy-quyet__hop">
          <input type="checkbox" checked={giaTri === true} onChange={(e) => onDoi(e.target.checked)} />
          <span>{o.label}</span>
        </label>
      ) : (
        <>
          <span>{nhan}</span>
          {o.kind === "time" ? (
            <ChonGio value={chu} onChange={onDoi} aria-label={o.label} />
          ) : o.kind === "choice" ? (
            <Select portal ariaLabel={o.label} value={chu} onChange={onDoi} options={[...(o.options ?? [])]} />
          ) : (
            <input className="input" aria-label={o.label} value={chu} onChange={(e) => onDoi(e.target.value)} />
          )}
        </>
      )}
      {thieu && <span className="field__error" role="alert">Điền ô này.</span>}
    </div>
  );
}
