// Duyệt chờ 5 giây, có Hoàn tác, dùng chung cho mọi nơi (Hộp thư, Công việc, ngăn chứng từ).
// Theo `deferred-decisions.tsx` của qt-mold. Kho nằm ngoài cây React nên đổi màn vẫn đếm tiếp; đóng hay tải lại
// trang thì gửi ngay bằng `fetch(keepalive)`.
//
// Người duyệt đã thấy "Đã duyệt" thì không được mất im lặng: mỗi lần bấm ghi vào `localStorage`, chỉ xoá khi
// máy chủ đã trả lời. Gửi hỏng (mất mạng, hết phiên, máy chủ lỗi, đóng trang mà lệnh không tới) thì thanh ở
// đáy màn nói rõ và cho Thử lại. Gửi lại không duyệt hai lần: máy chủ chỉ nhận việc còn đang chờ.
//
// Chỉ Duyệt phải chờ. Trả lại, hỏi ý kiến, chuyển gửi ngay.
import { useEffect, useLayoutEffect, useRef, useSyncExternalStore } from "react";
import { createRoot, type Root } from "react-dom/client";

import { ApiError, layTokenMoiNhat } from "../../api/client";
import { maLoiDuyet } from "../../api/duyet";
import { duyetViecApi } from "../../api/duyetViec";
import { hopThuApi } from "../../api/hopThu";
import { nhacHopThu } from "../../lib/demHopThu";
import { datDangDuyet, ghiDaDuyet } from "../../lib/duyetDaTru";
import { laDienThoai } from "../../utils/dienThoai";
import { cauDaQuyet } from "./daQuyet";
import "./hoan-duyet.css";

export const CHO_HOAN_TAC_MS = 5000;

export interface ViecHoanDuyet {
  taskId: string;
  /** Tên đơn nói trong thông báo, vd "Đơn mua hàng PMH-0001". */
  tieuDe: string;
  yKien?: string;
  /** Ô người duyệt phải điền; chỉ gửi được khi duyệt từng việc. */
  nhap?: Record<string, unknown>;
}

export interface KetQuaDuyet {
  xong: string[];
  hong: { taskId: string; tieuDe: string; message: string }[];
}

/** Lần duyệt không tới nơi, hoặc máy chủ không nhận. Đứng ở đáy màn tới khi người dùng đọc. */
export interface DuyetHong extends ViecHoanDuyet {
  message: string;
  /** true: chưa tới máy chủ, gửi lại được. */
  thuLai: boolean;
}

interface Luu extends ViecHoanDuyet {
  /** Tài khoản đã bấm: người khác đăng nhập máy này không thấy và không gửi hộ. */
  chu: string;
}

const KHOA_LUU = "svn:duyet-cho";
/** Mở lại trang: đợi một nhịp cho lệnh `keepalive` của lần trước tới máy chủ rồi mới hỏi. */
const CHO_HOI_LAI_MS = 3000;

function chuCua(token: string): string {
  try {
    return String(JSON.parse(atob(token.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/"))).sub ?? "");
  } catch {
    return "";
  }
}

function docLuu(): Luu[] {
  try {
    return JSON.parse(localStorage.getItem(KHOA_LUU) ?? "[]") as Luu[];
  } catch {
    return [];
  }
}

function ghiLuu(ds: Luu[]) {
  try {
    if (ds.length) localStorage.setItem(KHOA_LUU, JSON.stringify(ds));
    else localStorage.removeItem(KHOA_LUU);
  } catch {
    // Bộ nhớ trình duyệt bị chặn: vẫn gửi bình thường, chỉ không nhớ qua lần mở sau.
  }
}

const xoaLuu = (ids: readonly string[]) => ghiLuu(docLuu().filter((x) => !ids.includes(x.taskId)));
function themLuu(chu: string, viec: readonly ViecHoanDuyet[]) {
  const ids = viec.map((v) => v.taskId);
  ghiLuu([...docLuu().filter((x) => !ids.includes(x.taskId)), ...viec.map((v) => ({ ...v, chu }))]);
}

interface Nhom {
  id: number;
  token: string;
  viec: ViecHoanDuyet[];
  hen: ReturnType<typeof setTimeout>;
}

const nhom = new Map<number, Nhom>();
/** Đã bấm mà chưa có câu trả lời: dòng của chúng đọc là "Đã duyệt". */
let dangCho: ReadonlySet<string> = new Set();
/** Máy chủ đã nhận quyết định mà màn có thể chưa đọc lại. Việc đã quyết thì không bao giờ chờ lại, nên giữ
 *  luôn: nút không hiện lại trong lúc lượt đọc còn treo. */
let daXong: ReadonlySet<string> = new Set();
/** Việc đã quyết khác Duyệt được quyết kiểu gì, để dòng nói đúng ngay. Không có ở đây là Duyệt. */
export type KieuQuyet = "reject" | "answer" | "transfer";
let ketCuc: ReadonlyMap<string, KieuQuyet> = new Map();
/** `dangCho` cộng `daXong`: những việc không được mời quyết nữa. */
let daBam: ReadonlySet<string> = new Set();
/** Các nhóm còn hoàn tác được, cho thông báo. */
let chuaGui: readonly Nhom[] = [];
let hong: readonly DuyetHong[] = [];
/** Người đang dùng máy, để thanh lỗi không lọt sang tài khoản khác. */
let chuHienTai = "";
const ngheKho = new Set<() => void>();
const ngheKetQua = new Set<(kq: KetQuaDuyet) => void>();
let so = 0;

function bao() {
  chuaGui = [...nhom.values()];
  for (const f of ngheKho) f();
}
function doiDangCho(them: readonly string[], bo: readonly string[]) {
  const moi = new Set(dangCho);
  for (const i of them) moi.add(i);
  for (const i of bo) moi.delete(i);
  dangCho = moi;
  daBam = new Set([...moi, ...daXong]);
  datDangDuyet(moi);
}

/** Máy chủ đã nhận một quyết định (kể cả từ chối, chuyển): ẩn nút của việc đó cho tới khi màn đọc lại. */
export function ghiViecDaXong(ids: readonly string[], kieu: KieuQuyet) {
  ketCuc = new Map([...ketCuc, ...ids.map((i) => [i, kieu] as const)]);
  daXong = new Set([...daXong, ...ids]);
  daBam = new Set([...dangCho, ...daXong]);
  bao();
}

function cauLoi(e: unknown): string {
  return e instanceof ApiError || e instanceof Error ? e.message : "Chưa thực hiện được. Thử lại.";
}

/** Lỗi đường truyền hay máy chủ: quyết định chưa được nhận, gửi lại được. */
const guiLaiDuoc = (e: unknown) => e instanceof ApiError && (e.status === 0 || e.status === 401 || e.status >= 500);
const cauChuaGui = (e: unknown) =>
  e instanceof ApiError && e.status === 401
    ? "Phiên đăng nhập đã hết hạn. Đăng nhập lại rồi bấm Thử lại."
    : cauLoi(e);

function ghiHong(them: readonly DuyetHong[], bo: readonly string[] = []) {
  const ids = new Set([...bo, ...them.map((h) => h.taskId)]);
  hong = [...hong.filter((h) => !ids.has(h.taskId)), ...them];
  dungThongBao();
  bao();
}

/** Người đi trước đã quyết: trả về null nếu chính mình đã duyệt (lần gửi trước tới nơi rồi). */
async function hoiAiQuyet(token: string, taskId: string, cauGoc: string): Promise<string | null> {
  try {
    const ket = await hopThuApi.ketQuaViec(token, taskId);
    if (ket.byMe && ket.status === "approved") return null;
    return cauDaQuyet(ket) ?? cauGoc;
  } catch {
    return cauGoc;
  }
}

async function gui(n: Nhom) {
  nhom.delete(n.id);
  clearTimeout(n.hen);
  bao();
  const kq: KetQuaDuyet = { xong: [], hong: [] };
  const loi: DuyetHong[] = [];
  const cua = (id: string) => n.viec.find((v) => v.taskId === id)!;
  const tuChoi = async (taskId: string, message: string, daQuyet: boolean) => {
    const cau = daQuyet ? await hoiAiQuyet(n.token, taskId, message) : message;
    if (cau === null) {
      kq.xong.push(taskId);
      return;
    }
    kq.hong.push({ taskId, tieuDe: cua(taskId).tieuDe, message: cau });
    loi.push({ ...cua(taskId), message: cau, thuLai: false });
  };
  try {
    // Một lượt nhiều việc đi một đường: loại "được cả hoặc không phiếu nào" (tạm ứng) cần máy chủ thấy cả lô.
    if (n.viec.length === 1) {
      const v = n.viec[0]!;
      await duyetViecApi.lam(n.token, v.taskId, "approve", { comment: v.yKien, inputs: v.nhap });
      kq.xong.push(v.taskId);
    } else {
      const ra = await duyetViecApi.nhieu(n.token, n.viec.map((v) => v.taskId));
      kq.xong = ra.done;
      for (const f of ra.failed) await tuChoi(f.taskId, f.message, true);
    }
  } catch (e) {
    if (guiLaiDuoc(e)) {
      for (const v of n.viec) {
        kq.hong.push({ taskId: v.taskId, tieuDe: v.tieuDe, message: cauChuaGui(e) });
        loi.push({ ...v, message: cauChuaGui(e), thuLai: true });
      }
    } else {
      for (const v of n.viec) await tuChoi(v.taskId, cauLoi(e), maLoiDuyet(e) === "TASK_NOT_PENDING");
    }
  }
  const ids = n.viec.map((v) => v.taskId);
  xoaLuu(ids.filter((id) => !loi.some((h) => h.taskId === id && h.thuLai)));
  // Ghi "đã nhận" trước khi thôi chờ: giữa hai việc đó số không được nhảy ngược.
  ghiDaDuyet(kq.xong);
  daXong = new Set([...daXong, ...kq.xong]);
  doiDangCho([], ids);
  if (loi.length) ghiHong(loi, ids);
  else ghiHong([], ids);
  nhacHopThu();
  for (const f of ngheKetQua) f(kq);
}

/** Trang sắp đóng: gửi ngay mọi nhóm còn đang chờ. Không đọc được trả lời nên vẫn giữ trong `localStorage`,
 *  lần mở sau hỏi lại máy chủ xem đã nhận chưa. */
export function guiHetKhiRoi() {
  for (const n of [...nhom.values()]) {
    nhom.delete(n.id);
    clearTimeout(n.hen);
    const token = layTokenMoiNhat() ?? n.token;
    if (n.viec.length === 1) {
      const v = n.viec[0]!;
      duyetViecApi.guiKhiRoi(token, v.taskId, { comment: v.yKien, inputs: v.nhap });
    } else {
      duyetViecApi.guiKhiRoi(token, "bulk", { taskIds: n.viec.map((v) => v.taskId), decision: "approve" });
    }
    doiDangCho([], n.viec.map((v) => v.taskId));
  }
  bao();
}

/** Bấm lùi quay lại đúng trang cũ (không tải lại): hỏi xem lệnh gửi lúc rời đi đã tới chưa. */
function khiVeLai(e: PageTransitionEvent) {
  const token = layTokenMoiNhat();
  if (e.persisted && token) khoiPhucDuyet(token);
}

/** Điện thoại chuyển sang app khác có thể bị tắt hẳn mà không báo `pagehide`: gửi luôn. */
function khiAn() {
  if (document.visibilityState !== "hidden" || !laDienThoai()) return;
  for (const n of [...nhom.values()]) void gui(n);
}

export function hoanTac(id: number) {
  const n = nhom.get(id);
  if (!n) return;
  clearTimeout(n.hen);
  nhom.delete(id);
  const ids = n.viec.map((v) => v.taskId);
  xoaLuu(ids);
  doiDangCho([], ids);
  bao();
}

function henGui(token: string, viec: ViecHoanDuyet[], choMs: number) {
  const n: Nhom = { id: ++so, token, viec, hen: setTimeout(() => void gui(n), choMs) };
  nhom.set(n.id, n);
  doiDangCho(viec.map((v) => v.taskId), []);
  bao();
}

/** Bấm Duyệt: báo đã duyệt ngay, 5 giây sau mới gửi. */
export function duyetSau5Giay(token: string, viec: readonly ViecHoanDuyet[]) {
  const moi = viec.filter((v) => !dangCho.has(v.taskId));
  if (!moi.length) return;
  dungThongBao();
  chuHienTai = chuCua(token);
  themLuu(chuHienTai, moi);
  ghiHong([], moi.map((v) => v.taskId));
  henGui(token, [...moi], CHO_HOAN_TAC_MS);
}

/** Mạng đã đứt ngay từ lúc bấm (chưa kịp kiểm trước): cho vào thanh "chưa gửi được" để Thử lại.
 *  Trả false nếu lỗi không phải do đường truyền. */
export function baoChuaGui(token: string, viec: ViecHoanDuyet, e: unknown): boolean {
  if (!guiLaiDuoc(e)) return false;
  chuHienTai = chuCua(token);
  themLuu(chuHienTai, [viec]);
  ghiHong([{ ...viec, message: cauChuaGui(e), thuLai: true }]);
  return true;
}

/** Gửi lại ngay những lần chưa tới máy chủ, bằng phiên đăng nhập hiện tại. */
export function thuLaiDuyet(token: string) {
  const ds = hong.filter((h) => h.thuLai);
  if (!ds.length) return;
  const viec = ds.map(({ message: _m, thuLai: _t, ...v }) => v);
  themLuu(chuHienTai, viec);
  ghiHong([], viec.map((v) => v.taskId));
  // Ô phải điền chỉ gửi được từng việc.
  if (viec.some((v) => v.yKien || v.nhap)) for (const v of viec) henGui(token, [v], 0);
  else henGui(token, viec, 0);
}

export function boQua(taskId: string) {
  xoaLuu([taskId]);
  ghiHong([], [taskId]);
}

/** Gọi khi đã đăng nhập: lần duyệt nào còn nằm trong `localStorage` thì hỏi máy chủ đã nhận chưa. */
export function khoiPhucDuyet(token: string): () => void {
  const chu = chuCua(token);
  if (chu !== chuHienTai) {
    chuHienTai = chu;
    hong = [];
    bao();
  }
  const hen = setTimeout(async () => {
    const sot = docLuu().filter((x) => x.chu === chu && !dangCho.has(x.taskId) && !hong.some((h) => h.taskId === x.taskId));
    const moi: DuyetHong[] = [];
    for (const { chu: _c, ...v } of sot) {
      try {
        const ket = await hopThuApi.ketQuaViec(token, v.taskId);
        if (ket.status === "pending") {
          moi.push({ ...v, message: "Trang đóng trước khi quyết định tới máy chủ.", thuLai: true });
        } else if (ket.byMe && ket.status === "approved") {
          xoaLuu([v.taskId]);
        } else {
          xoaLuu([v.taskId]);
          moi.push({ ...v, message: cauDaQuyet(ket) ?? "Việc này không còn chờ bạn.", thuLai: false });
        }
      } catch (e) {
        if (guiLaiDuoc(e)) moi.push({ ...v, message: cauChuaGui(e), thuLai: true });
        else xoaLuu([v.taskId]);
      }
    }
    if (moi.length) ghiHong(moi);
  }, CHO_HOI_LAI_MS);
  return () => clearTimeout(hen);
}

const dangKy = (f: () => void) => {
  ngheKho.add(f);
  return () => void ngheKho.delete(f);
};

/** Mã các việc đã bấm quyết: đang chờ gửi, hoặc máy chủ đã nhận mà màn có thể chưa đọc lại. */
export function useKieuQuyet() {
  return useSyncExternalStore(dangKy, () => ketCuc);
}
export function useDangChoDuyet(): ReadonlySet<string> {
  return useSyncExternalStore(dangKy, () => daBam);
}

/** Gọi sau khi một lượt duyệt đã tới máy chủ (được hay không), để màn nạp lại. */
export function useKhiDuyetXong(goi: (kq: KetQuaDuyet) => void) {
  const ref = useRef(goi);
  ref.current = goi;
  useEffect(() => {
    const f = (kq: KetQuaDuyet) => ref.current(kq);
    ngheKetQua.add(f);
    return () => void ngheKetQua.delete(f);
  }, []);
}

/** Chân ngăn, chân hộp: nơi đặt nút chính. Thanh Hoàn tác phải đứng trên chúng. */
const CHAN_NUT = '.dy-quyet--day, .ht-doc__day, footer, [class*="__foot"], [class*="__chan"], [class*="-foot"]';

/** Đẩy thanh lên trên mọi chân nút nó đang đè. Chân hiện ra sau (sang việc kế tiếp) nên đo lại theo nhịp. */
function neChanNut(thanh: HTMLElement) {
  thanh.style.bottom = "";
  for (let lan = 0; lan < 3; lan++) {
    const t = thanh.getBoundingClientRect();
    let tren = Infinity;
    for (const chan of document.querySelectorAll<HTMLElement>(CHAN_NUT)) {
      const c = chan.getBoundingClientRect();
      const de = c.height > 0 && c.left < t.right && c.right > t.left && c.top < t.bottom && c.bottom > t.top;
      if (de && chan.querySelector("button, a, input, textarea")) tren = Math.min(tren, c.top);
    }
    if (tren === Infinity) return;
    thanh.style.bottom = `${window.innerHeight - tren + 8}px`;
  }
}

function ThongBao() {
  const ds = useSyncExternalStore(dangKy, () => chuaGui);
  const loi = useSyncExternalStore(dangKy, () => hong);
  const thanh = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (!ds.length && !loi.length) return;
    const ne = () => thanh.current && neChanNut(thanh.current);
    ne();
    const nhip = setInterval(ne, 250);
    window.addEventListener("resize", ne);
    return () => { clearInterval(nhip); window.removeEventListener("resize", ne); };
  }, [ds, loi]);
  const soThuLai = loi.filter((h) => h.thuLai).length;
  return (
    <div ref={thanh} className="dy-hoan" role="status" aria-live="polite">
      {loi.map((h) => (
        <div key={h.taskId} className="dy-hoan__muc dy-hoan__muc--hong">
          <div className="dy-hoan__chu">
            <span>{h.thuLai ? "Chưa gửi được duyệt" : "Không duyệt được"} {h.tieuDe}</span>
            <span className="dy-hoan__vi">{h.message}</span>
            {h.yKien && <span className="dy-hoan__vi">Ý kiến bạn đã ghi: {h.yKien}</span>}
          </div>
          <div className="dy-hoan__hang">
            {h.thuLai && soThuLai === 1 && (
              <button type="button" className="dy-hoan__nut" onClick={() => thuLaiDuyet(layTokenMoiNhat() ?? "")}>Thử lại</button>
            )}
            <button type="button" className="dy-hoan__nut" onClick={() => boQua(h.taskId)}>{h.thuLai ? "Bỏ" : "Đã hiểu"}</button>
          </div>
        </div>
      ))}
      {soThuLai > 1 && (
        <div className="dy-hoan__muc">
          <span>{soThuLai} đơn chưa gửi được</span>
          <button type="button" className="dy-hoan__nut" onClick={() => thuLaiDuyet(layTokenMoiNhat() ?? "")}>Thử lại tất cả</button>
        </div>
      )}
      {ds.map((n) => (
        <div key={n.id} className="dy-hoan__muc">
          <span>{n.viec.length === 1 ? `Đã duyệt ${n.viec[0]!.tieuDe}` : `Đã duyệt ${n.viec.length} đơn`}</span>
          <button type="button" className="dy-hoan__nut" onClick={() => hoanTac(n.id)}>Hoàn tác</button>
        </div>
      ))}
    </div>
  );
}

let goc: Root | null = null;
/** Gắn một lần, ở ngoài cây của app: mọi màn dùng được mà không phải bọc thêm gì. */
function dungThongBao() {
  if (goc || typeof document === "undefined") return;
  const cho = document.createElement("div");
  document.body.appendChild(cho);
  goc = createRoot(cho);
  goc.render(<ThongBao />);
  window.addEventListener("pagehide", guiHetKhiRoi);
  window.addEventListener("pageshow", khiVeLai);
  document.addEventListener("visibilitychange", khiAn);
}
