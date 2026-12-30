// Hộp thư: việc duyệt và thông báo chung một danh sách, đọc ngay bên phải. Theo `inbox-page.tsx` của qt-mold.
// Dưới 1024px nội dung mở bằng ngăn. Máy chủ lọc, gộp và cắt trang; màn này chỉ vẽ.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, CheckCheck, ChevronLeft, ChevronRight, Inbox, ListFilter, MoreHorizontal, Search, Trash2, X } from "lucide-react";

import {
  hopThuApi, type CanhBaoDuyet, type Dong, type DongViec, type LocHopThu, type TabHopThu, type TrangHopThu, type VuongDuyet,
} from "../../api/hopThu";
import { useAuth } from "../../auth/useAuth";
import type { NavParams } from "../../components/AppShell";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { duyetSau5Giay, useDangChoDuyet, useKhiDuyetXong, useKieuQuyet } from "../../components/duyet/HoanDuyet";
import { HopDuyetMot } from "../../components/duyet/HopDuyetMot";
import { HopDuyetNhieu } from "../../components/duyet/HopDuyetNhieu";
import { lyDoKhoa, useVuongDuyet } from "../../components/duyet/vuongDuyet";
import { EmptyState } from "../../components/EmptyState";
import { PopoverO } from "../../components/PopoverO";
import { nhacHopThu, SU_KIEN_HOP_THU, useDemHopThu } from "../../lib/demHopThu";
import { useBackDong } from "../../lib/lichSuNgan";
import { useHep } from "../../lib/useHep";
import { useLaDienThoai } from "../../utils/dienThoai";
import { useDongBoUrl } from "../ke-toan/shared/urlMan";
import { daKhoiPhuc, nhoViTri, viTriCu, type ViTriHopThu } from "../../lib/veHopThu";
import { phatToast } from "../../lib/toastNoi";
import { money } from "../../utils/format";
import { useDebounced } from "../../utils/useDebounced";
import { dichDangCho, SU_KIEN_MO_HOP_THU, xongDich } from "../../lib/moHopThu";
import { CAC_TAB, chuDoiDoc, doiDocDuoc, duyetDuoc, tenDong, tenNgay, TRONG, xoaDuoc } from "./chu";
import { DongHopThu } from "./DongHopThu";
import { locLucMo, nhoLoc } from "./locNho";
import { coDich, NganTin, NganViec, timChungTu } from "./NganDoc";
import { UyQuyenCuaToi } from "./UyQuyenCuaToi";
import "./hop-thu.css";

/** Nhiều sự kiện dồn dập chỉ đọc lại danh sách một lần. */
const GOP_MS = 400;
const PHIM: [string, string][] = [
  ["J hoặc K", "Chuyển tin"],
  ["Enter", "Mở"],
  ["X", "Chọn"],
  ["E", "Duyệt"],
  ["Delete", "Xoá tin"],
  ["U", "Đánh dấu đã đọc hoặc chưa đọc"],
  ["/", "Tìm"],
  ["?", "Phím tắt"],
  ["Esc", "Đóng, bỏ chọn"],
];

/** Địa chỉ để mở chứng từ của một dòng ở thẻ mới; dòng không có đích thì không có. */
function lienKetCua(d: Dong): string | null {
  if (d.kind === "task") return `?man=hop-thu&viec=${encodeURIComponent(d.taskId)}&mo=1`;
  const tin = d.noticeIds.find((i) => i.startsWith("moi:"));
  return tin && d.target.kenh ? `?man=hop-thu&tin=${encodeURIComponent(tin)}&mo=1` : null;
}

/** Cuộn quá mức này thì tin mới chờ ở băng, không chen vào dưới mắt người đọc. */
const DANG_DOC_PX = 80;

const loiCua = (e: unknown) => (e instanceof Error && e.message ? e.message : "Kiểm tra kết nối rồi thử lại.");

export function HopThuPage({ onMo }: { onMo: (nav: string, params?: NavParams) => void }) {
  const { token } = useAuth();
  return token ? <Trang token={token} onMo={onMo} /> : null;
}

function Trang({ token, onMo }: { token: string; onMo: (nav: string, params?: NavParams) => void }) {
  const dem = useDemHopThu(token);
  // Vừa từ chứng từ quay về thì dựng lại đúng chỗ cũ.
  const [cu] = useState(viTriCu);
  useEffect(daKhoiPhuc, []);
  const [dau] = useState(locLucMo);
  const [tabChon, setTab] = useState<TabHopThu | null>(cu?.tab ?? dau.tab);
  // Chưa bấm tab nào: còn việc chờ thì mở "Cần duyệt", hết thì "Tất cả". Chốt một lần, không nhảy theo số.
  const [tabDau, setTabDau] = useState<TabHopThu | null>(null);
  useEffect(() => {
    if (tabDau === null && dem) setTabDau(dem.pending > 0 ? "todo" : "all");
  }, [dem, tabDau]);
  const tab = tabChon ?? tabDau;

  const [loai, setLoai] = useState(cu?.loai ?? dau.loai);
  const [quaHan, setQuaHan] = useState(cu?.quaHan ?? dau.quaHan);
  const [hienTim, setHienTim] = useState(cu?.hienTim ?? dau.q !== "");
  const [q, setQ] = useState(cu?.q ?? dau.q);
  const qTre = useDebounced(q.trim(), 300);
  useDongBoUrl("hop-thu", {
    muc: tabChon ?? undefined,
    loaitin: loai || undefined,
    quahan: quaHan ? "1" : undefined,
    tim: qTre || undefined,
  });
  const dienThoai = useLaDienThoai();

  const [items, setItems] = useState<Dong[] | null>(null);
  const [conTro, setConTro] = useState<string | null>(null);
  const [cacLoai, setCacLoai] = useState<TrangHopThu["types"]>([]);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangThem, setDangThem] = useState(false);
  const [dangXem, setDangXem] = useState<Dong | null>(cu?.dong ?? null);
  /** Danh sách đã có tin mới, đang chờ người đọc bấm băng mới chèn. */
  const [cho, setCho] = useState<{ items: Dong[]; conTro: string | null; so: number } | null>(null);
  const [chon, setChon] = useState<ReadonlySet<string>>(new Set());
  const [phien, setPhien] = useState(0);
  const [menu, setMenu] = useState<{ o: "loc" | "them"; neo: HTMLElement } | null>(null);
  const [hopPhim, setHopPhim] = useState(false);
  const [hopUyQuyen, setHopUyQuyen] = useState(false);
  const [hopDuyet, setHopDuyet] = useState<{ viec: DongViec[]; vuong: VuongDuyet[]; canhBao: CanhBaoDuyet[] } | null>(null);

  const hep = useHep("(max-width: 1023px)");
  const dangCho = useDangChoDuyet();
  const kieuQuyet = useKieuQuyet();
  const oTim = useRef<HTMLInputElement>(null);
  const danhSach = useRef<HTMLDivElement>(null);
  const cuoi = useRef<HTMLDivElement>(null);

  const loc = useMemo<LocHopThu | null>(
    () => (tab ? { tab, loai: loai || undefined, overdue: quaHan || undefined, q: qTre || undefined } : null),
    [tab, loai, quaHan, qTre],
  );
  // Câu trả lời của bộ lọc cũ về muộn thì bỏ.
  const lan = useRef(0);
  const soDong = useRef(0);
  soDong.current = items?.length ?? cu?.soDong ?? 0;
  const dsRef = useRef<Dong[]>([]);
  dsRef.current = items ?? [];
  const khoiPhuc = useRef<ViTriHopThu | null>(cu);

  const nap = useCallback(
    async (lamMoi: boolean) => {
      if (!loc) return;
      const cua = ++lan.current;
      const ve = khoiPhuc.current;
      if (!lamMoi) {
        setItems(null);
        setCho(null);
        setLoi(null);
      }
      try {
        const ra = await hopThuApi.ds(token, loc, null);
        let them = ra.items;
        let tro = ra.nextCursor;
        // Đọc lại thì giữ đủ số dòng đang hiện, khỏi nhảy về trang đầu.
        while ((lamMoi && tro && them.length < soDong.current) || (ve && tro && them.length < ve.soDong)) {
          const sau = await hopThuApi.ds(token, loc, tro);
          them = [...them, ...sau.items];
          tro = sau.nextCursor;
        }
        if (cua !== lan.current) return;
        const dangHien = dsRef.current;
        const moc = dangHien[0]?.at;
        const tinMoi = lamMoi && moc ? them.filter((d) => d.at > moc).length : 0;
        if (tinMoi > 0 && (danhSach.current?.scrollTop ?? 0) > DANG_DOC_PX) {
          // Dòng đang hiện vẫn tươi (đã đọc, đã duyệt); tin mới thì đợi.
          const theoKhoa = new Map(them.map((d) => [d.key, d]));
          setItems(dangHien.map((d) => (theoKhoa.get(d.key)?.at === d.at ? theoKhoa.get(d.key)! : d)));
          setCho({ items: them, conTro: tro, so: tinMoi });
        } else {
          setItems(them);
          setConTro(tro);
          setCho(null);
        }
        setCacLoai(ra.types);
        setLoi(null);
        if (ve) {
          khoiPhuc.current = null;
          requestAnimationFrame(() => {
            if (danhSach.current) danhSach.current.scrollTop = ve.cuon;
          });
        }
      } catch (e) {
        if (cua !== lan.current || lamMoi) return;
        setItems([]);
        setLoi(loiCua(e));
      }
    },
    [token, loc],
  );

  useEffect(() => {
    setChon(new Set());
    setConTro(null);
    void nap(false);
    if (danhSach.current) danhSach.current.scrollTop = 0;
  }, [nap]);

  // Có người gửi, duyệt, hay chính mình đọc ở cửa sổ khác: đọc lại, giữ chỗ đang đứng.
  useEffect(() => {
    let hen: ReturnType<typeof setTimeout> | undefined;
    const doi = () => {
      clearTimeout(hen);
      hen = setTimeout(() => { setPhien((n) => n + 1); void nap(true); }, GOP_MS);
    };
    window.addEventListener(SU_KIEN_HOP_THU, doi);
    return () => { clearTimeout(hen); window.removeEventListener(SU_KIEN_HOP_THU, doi); };
  }, [nap]);

  useKhiDuyetXong(() => nhacHopThu());

  // Dòng đang xem theo bản mới nhất; rời khỏi danh sách (đã đọc ở tab Chưa đọc) thì vẫn đọc tiếp được.
  const xem = dangXem ? (items?.find((d) => d.key === dangXem.key) ?? dangXem) : null;
  const xemRef = useRef<Dong | null>(null);
  xemRef.current = xem;
  const ds = items ?? [];
  const viTri = xem ? ds.findIndex((d) => d.key === xem.key) : -1;
  const viecKe = (sau: number) => ds.slice(sau + 1).find((d) => duyetDuoc(d) && !dangCho.has(d.taskId)) ?? null;
  const coViecKe = viTri >= 0 && viecKe(viTri) !== null;
  const daChon = ds.filter((d) => chon.has(d.key) && !(d.kind === "task" && dangCho.has(d.taskId)));
  const viecChon = daChon.filter((d): d is DongViec => duyetDuoc(d));
  const vuongDuyet = useVuongDuyet(token, ds.filter((d): d is DongViec => duyetDuoc(d)).map((d) => d.taskId), phien);
  const [hopMot, setHopMot] = useState<DongViec | null>(null);
  // Nút chỉ hiện khi làm được cho CẢ nhóm đang chọn.
  const duyetCaNhom = daChon.length > 0 && viecChon.length === daChon.length;
  const xoaCaNhom = daChon.length > 0 && daChon.every(xoaDuoc);

  async function taiThem() {
    if (!loc || !conTro || dangThem) return;
    const cua = lan.current;
    setDangThem(true);
    try {
      const ra = await hopThuApi.ds(token, loc, conTro);
      if (cua !== lan.current) return;
      setItems((cu) => [...(cu ?? []), ...ra.items.filter((d) => !cu?.some((x) => x.key === d.key))]);
      setConTro(ra.nextCursor);
    } catch (e) {
      phatToast(loiCua(e), "warn");
    } finally {
      setDangThem(false);
    }
  }
  const taiThemRef = useRef(taiThem);
  taiThemRef.current = taiThem;
  useEffect(() => {
    const el = cuoi.current;
    if (!el || !conTro || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((e) => { if (e[0]?.isIntersecting) void taiThemRef.current(); });
    io.observe(el);
    return () => io.disconnect();
  }, [conTro, items]);

  /** Bỏ chấm chưa đọc ngay, rồi báo máy chủ. */
  const daDoc = useCallback(
    (d: Dong) => {
      if (!d.unread) return;
      setItems((cu) => cu?.map((x) => (x.key === d.key ? { ...x, unread: false } : x)) ?? cu);
      setDangXem((cu) => (cu?.key === d.key ? { ...cu, unread: false } : cu));
      hopThuApi.daDoc(token, d.noticeIds).catch(() => {}).finally(nhacHopThu);
    },
    [token],
  );

  /** Đảo đọc và chưa đọc (phím U, menu, ngăn đọc). Ngăn đang mở không tự đọc lại. */
  const doiDoc = useCallback(
    (d: Dong) => {
      if (!doiDocDuoc(d)) return;
      if (d.unread) return daDoc(d);
      setItems((cu) => cu?.map((x) => (x.key === d.key ? { ...x, unread: true } : x)) ?? cu);
      setDangXem((cu) => (cu?.key === d.key ? { ...cu, unread: true } : cu));
      hopThuApi.chuaDoc(token, d.noticeIds)
        .catch((e) => {
          phatToast(loiCua(e), "warn");
          void nap(true);
        })
        .finally(nhacHopThu);
    },
    [token, daDoc, nap],
  );

  const chonDong = useCallback(
    (d: Dong) => {
      setDangXem(d);
      daDoc(d);
    },
    [daDoc],
  );

  // Điện thoại và màn hẹp: nút lùi đóng ngăn đang đọc, không rời Hộp thư.
  useBackDong(hep && dangXem !== null, () => setDangXem(null));

  // Rời sang chứng từ thì nhớ chỗ đang đứng.
  const chup = useRef<ViTriHopThu | null>(null);
  chup.current = { tab, loai, quaHan, q, hienTim, dong: xem, soDong: items?.length ?? 0, cuon: 0 };
  const moSang = useCallback(
    (nav: string, params?: NavParams, dong?: Dong | null) => {
      const v = chup.current!;
      nhoViTri({ ...v, dong: dong === undefined ? v.dong : dong, cuon: danhSach.current?.scrollTop ?? 0 });
      onMo(nav, params);
    },
    [onMo],
  );

  // Tới từ chuông, thông báo nổi hay đường dẫn: mở đúng việc hay tin đó, kể cả khi đã có người quyết.
  const dangMoDich = useRef("");
  const moDich = useCallback(async () => {
    const dich = dichDangCho();
    if (!dich || dangMoDich.current === JSON.stringify(dich)) return;
    dangMoDich.current = JSON.stringify(dich);
    try {
      const d = await hopThuApi.motDong(token, dich);
      setTab(d.kind === "notice" ? "all" : d.status === "pending" ? "todo" : "done");
      setLoai("");
      setQuaHan(false);
      setQ("");
      chonDong(d);
      const chungTu = dich.mo ? await timChungTu(token, d) : null;
      if (chungTu) {
        // Gỡ mã khỏi địa chỉ TRƯỚC khi rời màn: còn để lại thì quay về là chứng từ tự mở lần nữa.
        xongDich();
        moSang(chungTu.nav, chungTu.params, hep ? null : d);
      }
    } catch (e) {
      phatToast(loiCua(e), "warn");
    } finally {
      xongDich();
      dangMoDich.current = "";
    }
  }, [token, chonDong, moSang, hep]);
  useEffect(() => {
    void moDich();
    const f = () => void moDich();
    window.addEventListener(SU_KIEN_MO_HOP_THU, f);
    return () => window.removeEventListener(SU_KIEN_MO_HOP_THU, f);
  }, [moDich]);

  // Mở từ chuông hay liên kết thì dòng đang xem có thể nằm ngoài khung: cuộn tới nó.
  const khoaXem = xem?.key;
  useEffect(() => {
    document.querySelector(".ht-dong.is-xem")?.scrollIntoView?.({ block: "nearest" });
  }, [khoaXem]);

  /** Ẩn tin khỏi Hộp thư của mình. Đang đọc dòng bị xóa thì sang dòng kế. */
  const xoa = useCallback(
    (cac: readonly Dong[]) => {
      const bo = cac.filter(xoaDuoc);
      if (!bo.length) return;
      const khoa = new Set(bo.map((d) => d.key));
      const con = (d: Dong) => !khoa.has(d.key);
      const nay = dsRef.current;
      if (xemRef.current && khoa.has(xemRef.current.key)) {
        const i = nay.findIndex((d) => d.key === xemRef.current!.key);
        const ke = nay.slice(i + 1).find(con) ?? nay.slice(0, Math.max(i, 0)).reverse().find(con);
        if (ke) chonDong(ke);
        else setDangXem(null);
      }
      setItems((cu) => cu?.filter(con) ?? cu);
      setCho((c) => c && { ...c, items: c.items.filter(con) });
      setChon((cu) => new Set([...cu].filter((k) => !khoa.has(k))));
      hopThuApi.xoa(token, bo.flatMap((d) => d.noticeIds))
        .catch((e) => {
          phatToast(loiCua(e), "warn");
          void nap(true);
        })
        .finally(nhacHopThu);
    },
    [token, chonDong, nap],
  );

  // Điện thoại: bấm dòng vào thẳng chứng từ; việc còn chờ duyệt và tin không có đích thì mở ngăn đọc.
  const vaoThang = useCallback(
    async (d: Dong) => {
      try {
        const ct = await timChungTu(token, d);
        if (ct) {
          daDoc(d);
          moSang(ct.nav, ct.params, null);
          return;
        }
      } catch {
        // Chứng từ không còn hay mất mạng: vẫn đọc được trong ngăn.
      }
      chonDong(d);
    },
    [token, daDoc, chonDong, moSang],
  );

  // Người bấm vào dòng: tin về việc thì sang thẳng ngăn của việc đó (phím lên xuống thì chỉ xem).
  const bamDong = useCallback(
    (d: Dong) => {
      if (dienThoai && !(d.kind === "task" && d.status === "pending")) {
        void vaoThang(d);
        return;
      }
      chonDong(d);
      if (d.kind === "notice" && d.target.params.workItem) moSang("cong-viec", d.target.params as NavParams, hep ? null : d);
    },
    [chonDong, moSang, hep, dienThoai, vaoThang],
  );

  const moDong = useCallback(
    (d: Dong) => {
      bamDong(d);
      requestAnimationFrame(() => {
        document.querySelector<HTMLElement>(".ht-doc__ma:is(button), .ht-doc__day .btn")?.focus();
      });
    },
    [bamDong],
  );

  const tick = useCallback((d: Dong) => {
    setChon((cu) => {
      const moi = new Set(cu);
      if (!moi.delete(d.key)) moi.add(d.key);
      return moi;
    });
  }, []);

  const duyetNhanh = useCallback(
    async (d: Dong) => {
      if (!duyetDuoc(d)) return;
      try {
        const { blocked, warnings = [] } = await hopThuApi.xemTruocDuyet(token, [d.taskId]);
        // Duyệt nhanh sẽ ghi một điều chưa ai thấy: hiện hộp xác nhận thay vì gửi luôn.
        if (!blocked[0] && warnings[0]) {
          setHopDuyet({ viec: [d], vuong: blocked, canhBao: warnings });
          return;
        }
        if (blocked[0]?.input) {
          setHopMot(d);
          return;
        }
        if (blocked[0]) {
          phatToast(`${tenDong(d)}: ${blocked[0].reason}`, "warn");
          chonDong(d);
          return;
        }
      } catch (e) {
        phatToast(loiCua(e), "warn");
        return;
      }
      duyetSau5Giay(token, [{ taskId: d.taskId, tieuDe: tenDong(d) }]);
      daDoc(d);
    },
    [token, chonDong, daDoc],
  );

  async function hoiDuyetNhieu() {
    const viec = viecChon;
    try {
      const { blocked, warnings = [] } = await hopThuApi.xemTruocDuyet(token, viec.map((d) => d.taskId));
      setHopDuyet({ viec, vuong: blocked, canhBao: warnings });
    } catch (e) {
      phatToast(loiCua(e), "warn");
    }
  }

  function docHet() {
    setItems((cu) => cu?.map((x) => ({ ...x, unread: false })) ?? cu);
    hopThuApi.daDocHet(token).catch((e) => phatToast(loiCua(e), "warn")).finally(nhacHopThu);
  }

  function docNgay(day: string) {
    setItems((cu) => cu?.map((x) => (x.day === day ? { ...x, unread: false } : x)) ?? cu);
    hopThuApi.daDocNgay(token, day).catch((e) => phatToast(loiCua(e), "warn")).finally(nhacHopThu);
  }

  // Phím tắt như bản gốc. Đang gõ hay đang có hộp mở thì nhường.
  const phimRef = useRef<(e: KeyboardEvent) => void>(() => {});
  phimRef.current = (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
    const dich = e.target as HTMLElement | null;
    if (dich?.closest?.("input:not([type=checkbox]), textarea, select, [contenteditable=true]")) return;
    if (document.querySelector(".cdlg-overlay, [role=menu], [role=dialog][aria-modal=true]:not(.ht-ngan)")) return;
    const k = e.key.toLowerCase();
    if (k === "j" || k === "k") {
      const toi = viTri < 0 ? 0 : Math.min(ds.length - 1, Math.max(0, viTri + (k === "j" ? 1 : -1)));
      const d = ds[toi];
      if (d) {
        chonDong(d);
        danhSach.current?.querySelector(`[data-key="${d.key}"]`)?.scrollIntoView?.({ block: "nearest" });
      }
    } else if (k === "enter" && xem && !dich?.closest?.("button, a")) moDong(xem);
    else if (k === "x" && xem) tick(xem);
    else if ((k === "delete" || k === "backspace") && xem && xoaDuoc(xem)) xoa([xem]);
    else if (k === "e" && xem && duyetDuoc(xem) && !dangCho.has(xem.taskId)) void duyetNhanh(xem);
    else if (k === "u" && xem) doiDoc(xem);
    else if (k === "/") {
      setHienTim(true);
      requestAnimationFrame(() => oTim.current?.focus());
    } else if (k === "?") setHopPhim(true);
    else if (k === "escape") {
      if (chon.size) setChon(new Set());
      else setDangXem(null);
    } else return;
    e.preventDefault();
  };
  useEffect(() => {
    const f = (e: KeyboardEvent) => phimRef.current(e);
    // Nghe ở pha bắt: Esc đóng một hộp thì lúc này hộp còn đó, không bỏ chọn kèm theo.
    window.addEventListener("keydown", f, true);
    return () => window.removeEventListener("keydown", f, true);
  }, []);

  const nhom: { day: string; dong: Dong[] }[] = [];
  for (const d of ds) {
    const truoc = nhom[nhom.length - 1];
    if (truoc?.day === d.day) truoc.dong.push(d);
    else nhom.push({ day: d.day, dong: [d] });
  }
  const dangLoc = loai !== "" || quaHan;
  const soTab: Partial<Record<TabHopThu, number>> = { todo: dem?.pending, unread: dem?.unread };
  const tong = duyetCaNhom && viecChon.every((d) => d.amount !== null)
    ? viecChon.reduce((s, d) => s + (d.amount ?? 0), 0)
    : null;

  const noiDung = xem ? (
    xem.kind === "task" ? (
      <NganViec
        token={token}
        dong={xem}
        phien={phien}
        coViecKe={coViecKe}
        onDuyet={(sangKe) => {
          daDoc(xem);
          if (sangKe) {
            const ke = viecKe(viTri);
            if (ke) chonDong(ke);
          }
        }}
        onThayDoi={nhacHopThu}
        onMo={moSang}
        onDoiDoc={doiDocDuoc(xem) ? () => doiDoc(xem) : undefined}
      />
    ) : (
      <NganTin key={xem.key} token={token} dong={xem} onMo={moSang} onXoa={() => xoa([xem])}
        onDoiDoc={() => doiDoc(xem)} />
    )
  ) : null;

  return (
    <div className="ht">
      <section className="ht-ds" aria-label="Danh sách">
        {daChon.length > 0 ? (
          <div className="ht-dau ht-dau--chon" role="toolbar" aria-label="Các dòng đã chọn">
            <span>Đã chọn {daChon.length}</span>
            {tong !== null && <span className="ht-chip">{money(tong)}</span>}
            {duyetCaNhom && (
              <button type="button" className="btn btn--accent" onClick={() => void hoiDuyetNhieu()}>
                Duyệt {daChon.length} đơn
              </button>
            )}
            <button
              type="button"
              className="ht-nut"
              aria-label="Đánh dấu đã đọc"
              title="Đánh dấu đã đọc"
              onClick={() => { daChon.forEach(daDoc); setChon(new Set()); }}
            >
              <CheckCheck size={18} aria-hidden="true" />
            </button>
            {xoaCaNhom && (
              <button type="button" className="ht-nut" aria-label="Xoá tin đã chọn" title="Xoá" onClick={() => xoa(daChon)}>
                <Trash2 size={18} aria-hidden="true" />
              </button>
            )}
            <button type="button" className="ht-nut" aria-label="Bỏ chọn" title="Bỏ chọn" onClick={() => setChon(new Set())}>
              <X size={18} aria-hidden="true" />
            </button>
          </div>
        ) : (
          <div className="ht-dau">
            <div className="ht-tab" role="tablist" aria-label="Lọc theo tình trạng">
              {CAC_TAB.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={tab === t.id}
                  className={tab === t.id ? "is-on" : ""}
                  onClick={() => { setTab(t.id); nhoLoc({ tab: t.id }); setDangXem(null); }}
                >
                  {t.chu}
                  {!!soTab[t.id] && <span className="ht-tab__so">{soTab[t.id]}</span>}
                </button>
              ))}
            </div>
            <div className="ht-dau__nut">
              <button
                type="button"
                className={`ht-nut${hienTim || q ? " is-on" : ""}`}
                aria-label="Tìm"
                title="Tìm"
                aria-pressed={hienTim}
                onClick={() => {
                  if (hienTim) setQ("");
                  setHienTim(!hienTim);
                  if (!hienTim) requestAnimationFrame(() => oTim.current?.focus());
                }}
              >
                <Search size={18} aria-hidden="true" />
              </button>
              <button
                type="button"
                className={`ht-nut${dangLoc ? " is-on" : ""}`}
                aria-label="Lọc"
                title="Lọc"
                aria-haspopup="dialog"
                onClick={(e) => setMenu(menu ? null : { o: "loc", neo: e.currentTarget })}
              >
                <ListFilter size={18} aria-hidden="true" />
              </button>
              <button type="button" className="ht-nut" aria-label="Đọc hết" title="Đọc hết" disabled={!dem?.unread} onClick={docHet}>
                <CheckCheck size={18} aria-hidden="true" />
              </button>
              <button
                type="button"
                className="ht-nut"
                aria-label="Thêm thao tác"
                title="Thêm thao tác"
                aria-haspopup="menu"
                onClick={(e) => setMenu(menu ? null : { o: "them", neo: e.currentTarget })}
              >
                <MoreHorizontal size={18} aria-hidden="true" />
              </button>
            </div>
          </div>
        )}
        {hienTim && (
          <div className="ht-tim">
            <Search size={16} aria-hidden="true" />
            <input
              ref={oTim}
              aria-label="Tìm trong hộp thư"
              placeholder="Tìm trong hộp thư"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") { setQ(""); setHienTim(false); } }}
            />
            {q && (
              <button type="button" className="ht-nut" aria-label="Xoá từ khoá" onClick={() => setQ("")}>
                <X size={16} aria-hidden="true" />
              </button>
            )}
          </div>
        )}
        {dangLoc && (
          <div className="ht-dangloc">
            {loai && (
              <button type="button" className="ht-chip" onClick={() => { setLoai(""); nhoLoc({ loai: "" }); }}>
                {cacLoai.find((x) => x.type === loai)?.title ?? "Loại đã chọn"}
                <X size={12} aria-label="Bỏ lọc loại" />
              </button>
            )}
            {quaHan && (
              <button type="button" className="ht-chip ht-chip--do" onClick={() => { setQuaHan(false); nhoLoc({ quaHan: false }); }}>
                Quá hạn
                <X size={12} aria-label="Bỏ lọc quá hạn" />
              </button>
            )}
          </div>
        )}

        <div className="ht-cuon" ref={danhSach}>
          {cho && (
            <div className="ht-moi">
              <button
                type="button"
                className="btn btn--accent"
                onClick={() => {
                  setItems(cho.items);
                  setConTro(cho.conTro);
                  setCho(null);
                  if (danhSach.current) danhSach.current.scrollTop = 0;
                }}
              >
                <ArrowUp size={16} aria-hidden="true" />{cho.so} tin mới
              </button>
            </div>
          )}
          {items === null ? (
            <EmptyState trangThai="dang-tai" />
          ) : loi ? (
            <EmptyState trangThai="loi" tieuDeLoi="Không tải được hộp thư" loi={loi} onThuLai={() => void nap(false)} />
          ) : ds.length === 0 ? (
            qTre || dangLoc ? (
              <EmptyState
                icon="search"
                title={qTre ? `Không có tin khớp “${qTre}”` : "Không có tin khớp bộ lọc này"}
                sub="Xoá bộ lọc để xem lại tất cả."
                action={
                  <button type="button" className="btn btn--secondary" onClick={() => { setQ(""); setLoai(""); setQuaHan(false); nhoLoc({ loai: "", quaHan: false }); }}>
                    Xoá bộ lọc
                  </button>
                }
              />
            ) : (
              tab && <EmptyState icon="inbox" title={TRONG[tab].title} sub={TRONG[tab].sub} />
            )
          ) : (
            <>
              {nhom.map((n) => (
                <section key={n.day} className="ht-ngay">
                  <header>
                    <h3>{tenNgay(n.day)}</h3>
                    {n.dong.some((d) => d.unread) && (
                      <button type="button" onClick={() => docNgay(n.day)}>Đọc nhóm này</button>
                    )}
                  </header>
                  <ul>
                    {n.dong.map((d) => (
                      <DongHopThu
                        key={d.key}
                        dong={d}
                        dangXem={xem?.key === d.key}
                        daTick={chon.has(d.key)}
                        dangTick={chon.size > 0}
                        daDuyet={d.kind === "task" && dangCho.has(d.taskId)}
                        kieuQuyet={d.kind === "task" ? kieuQuyet.get(d.taskId) : undefined}
                        onChon={bamDong}
                        onTick={tick}
                        onDuyet={duyetNhanh}
                        khoaDuyet={d.kind === "task" ? lyDoKhoa(vuongDuyet.get(d.taskId)) : undefined}
                        onMo={moDong}
                        onTheo={daDoc}
                        lienKet={lienKetCua(d)}
                        onXem={dienThoai && coDich(d) && !(d.kind === "task" && d.status === "pending") ? chonDong : null}
                      />
                    ))}
                  </ul>
                </section>
              ))}
              <div ref={cuoi} className="ht-het">
                {conTro ? (
                  <button type="button" className="btn btn--secondary" disabled={dangThem} onClick={() => void taiThem()}>
                    {dangThem ? "Đang tải…" : "Tải thêm"}
                  </button>
                ) : (
                  <span>Đã hết.</span>
                )}
              </div>
            </>
          )}
        </div>
      </section>

      {!hep && (
        <section className="ht-khung" aria-label="Nội dung đang đọc">
          {noiDung ?? (
            <div className="ht-chua">
              <span className="ht-chua__hinh" aria-hidden="true"><Inbox size={26} /></span>
              <h2>Chọn một tin để đọc</h2>
              <p>Nội dung hiện ngay bên phải, không cần mở thêm.</p>
              <dl>
                <div><dt>Việc chờ bạn</dt><dd>{dem?.pending ?? ""}</dd></div>
                <div><dt>Chưa đọc</dt><dd>{dem?.unread ?? ""}</dd></div>
              </dl>
              <button type="button" className="ht-chua__phim" onClick={() => setHopPhim(true)}>Nhấn ? để xem phím tắt</button>
            </div>
          )}
        </section>
      )}

      {hep && xem && (
        <div className="ht-ngan" role="dialog" aria-modal="true" aria-label={xem.title}>
          <div className="ht-ngan__dau">
            <button type="button" className="ht-nut" aria-label="Tin trước" disabled={viTri <= 0} onClick={() => chonDong(ds[viTri - 1]!)}>
              <ChevronLeft size={20} aria-hidden="true" />
            </button>
            <button type="button" className="ht-nut" aria-label="Tin kế tiếp" disabled={viTri < 0 || viTri >= ds.length - 1} onClick={() => chonDong(ds[viTri + 1]!)}>
              <ChevronRight size={20} aria-hidden="true" />
            </button>
            <span className="ht-ngan__vitri">{viTri >= 0 && `${viTri + 1} trên ${ds.length}`}</span>
            <button type="button" className="ht-nut" aria-label="Đóng" onClick={() => setDangXem(null)}>
              <X size={20} aria-hidden="true" />
            </button>
          </div>
          {noiDung}
        </div>
      )}

      {menu?.o === "loc" && (
        <PopoverO anchor={menu.neo} label="Lọc hộp thư" width={260} onDong={() => setMenu(null)} giuKhiChon>
          <div className="ht-menu">
            {cacLoai.length > 0 && (
              <fieldset>
                <legend>Loại</legend>
                {[{ type: "", title: "Mọi loại" }, ...cacLoai].map((x) => (
                  <label key={x.type}>
                    <input type="radio" name="ht-loai" checked={loai === x.type} onChange={() => { setLoai(x.type); nhoLoc({ loai: x.type }); }} />
                    <span>{x.title}</span>
                  </label>
                ))}
              </fieldset>
            )}
            <label>
              <input type="checkbox" checked={quaHan} onChange={(e) => { setQuaHan(e.target.checked); nhoLoc({ quaHan: e.target.checked }); }} />
              <span>Chỉ việc quá hạn</span>
            </label>
          </div>
        </PopoverO>
      )}
      {menu?.o === "them" && (
        <PopoverO anchor={menu.neo} role="menu" label="Thêm thao tác" width={220} onDong={() => setMenu(null)}>
          <div className="ht-menu">
            {xem && doiDocDuoc(xem) && (
              <button type="button" role="menuitem" onClick={() => { setMenu(null); doiDoc(xem); }}>{chuDoiDoc(xem)}</button>
            )}
            {xem && xoaDuoc(xem) && (
              <button type="button" role="menuitem" onClick={() => { setMenu(null); xoa([xem]); }}>Xoá tin đang xem</button>
            )}
            <button type="button" role="menuitem" onClick={() => { setMenu(null); setHopUyQuyen(true); }}>Ủy quyền của tôi</button>
            <button type="button" role="menuitem" onClick={() => { setMenu(null); setHopPhim(true); }}>Phím tắt</button>
          </div>
        </PopoverO>
      )}

      <ConfirmDialog
        open={hopPhim}
        title="Phím tắt trong Hộp thư"
        hideConfirm
        cancelLabel="Đóng"
        onCancel={() => setHopPhim(false)}
        onConfirm={() => setHopPhim(false)}
      >
        <dl className="ht-phim">
          {PHIM.map(([p, chu]) => (
            <div key={p}><dt><kbd>{p}</kbd></dt><dd>{chu}</dd></div>
          ))}
        </dl>
      </ConfirmDialog>

      <HopDuyetMot token={token} taskId={hopMot?.taskId ?? null} onDong={() => setHopMot(null)}
        onDuyet={() => hopMot && daDoc(hopMot)} />
      <HopDuyetNhieu
        hop={hopDuyet && {
          viec: hopDuyet.viec.map((d) => ({ taskId: d.taskId, ten: tenDong(d), amount: d.amount, moTa: d.note })),
          vuong: hopDuyet.vuong, canhBao: hopDuyet.canhBao,
        }}
        onDong={() => setHopDuyet(null)}
        onDuyet={(ds) => {
          duyetSau5Giay(token, ds.map((d) => ({ taskId: d.taskId, tieuDe: d.ten })));
          const ma = new Set(ds.map((d) => d.taskId));
          hopDuyet?.viec.filter((d) => ma.has(d.taskId)).forEach(daDoc);
          setHopDuyet(null);
          setChon(new Set());
        }}
      />

      <UyQuyenCuaToi token={token} mo={hopUyQuyen} onDong={() => setHopUyQuyen(false)} />
    </div>
  );
}
