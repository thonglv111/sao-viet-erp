// Màn Quy trình duyệt (Quản lý hệ thống): tab Luồng duyệt và Ủy quyền; bấm một loại chứng từ
// thì mở trang luồng riêng của nó. Tab, loại và lượt đang mở ghi lên URL để tải lại hay gửi link vẫn đúng chỗ.
import { useEffect, useRef, useState } from "react";

import { useCan } from "../../auth/permissions";
import { chanRoiTrang } from "../../lib/chanRoiTrang";
import { docThamSoMan, useDongBoUrl } from "../ke-toan/shared/urlMan";
import { BangLuong } from "./BangLuong";
import { DaiTab } from "./chung";
import { LuotChay } from "./LuotChay";
import { PhanViecTab } from "./PhanViecTab";
import { TrangLuong } from "./luong/TrangLuong";
import { UyQuyen } from "./UyQuyen";
import "./qtd.css";
import type { NavParams } from "../../components/AppShell";

const MAN = "quy-trinh-duyet";

export type TabChinh = "luong" | "uy-quyen" | "luot-chay" | "phan-viec";
export type MucLuong = "so-do" | "trang-thai" | "nhat-ky";

const TABS: { id: TabChinh; ten: string }[] = [
  { id: "luong", ten: "Luồng duyệt" },
  { id: "uy-quyen", ten: "Ủy quyền" },
  { id: "luot-chay", ten: "Lượt chạy" },
  { id: "phan-viec", ten: "Phân việc" },
];
/** Chủ chốt 28/12/2026: ẩn hai tab này, mã giữ nguyên. Hiện lại thì bỏ tên khỏi đây (và `AN_KHAI_PHAN_VIEC`). */
const TAB_AN: ReadonlySet<TabChinh> = new Set<TabChinh>(["luot-chay", "phan-viec"]);
const TABS_HIEN = TABS.filter((t) => !TAB_AN.has(t.id));

export function QuyTrinhDuyetPage({ onMo, loaiMo, navSeq }: {
  onMo?: (man: string, params?: NavParams) => void;
  /** Tới từ thông báo: mở thẳng trang luồng của loại này. */
  loaiMo?: string;
  navSeq?: number;
}) {
  const can = useCan();
  const suaDuoc = can("quy_trinh_duyet", "update");
  const [dau] = useState(() => docThamSoMan(MAN));
  const [tab, setTab] = useState<TabChinh>(() => {
    const t = dau?.get("tab");
    return TABS_HIEN.find((x) => x.id === t)?.id ?? "luong";
  });
  const [loai, setLoai] = useState<string | null>(() => loaiMo ?? dau?.get("loai") ?? null);
  const [muc, setMuc] = useState<MucLuong>(() => {
    const m = dau?.get("muc");
    return m === "trang-thai" || m === "nhat-ky" ? m : "so-do";
  });
  const [luot, setLuot] = useState<string | null>(() => dau?.get("luot") ?? null);
  useEffect(() => {
    if (loaiMo) setLoai(loaiMo);
  }, [loaiMo, navSeq]);
  // "Sửa bước này" mở trang luồng với đúng bước đó đang chọn.
  const [buocMo, setBuocMo] = useState<string | null>(null);
  // Bấm lại mục "Quy trình duyệt" khi đang ở trong một luồng: về danh sách luồng. Đang sửa dở thì `navigate`
  // đã hỏi trước (`chanRoiTrang`), tới đây là người dùng đã đồng ý. Lần mở đầu giữ nguyên chỗ trên địa chỉ.
  const seqCu = useRef(navSeq);
  useEffect(() => {
    if (navSeq === seqCu.current) return;
    seqCu.current = navSeq;
    if (loaiMo || !loai) return;
    setLoai(null);
    setBuocMo(null);
    setTab("luong");
  }, [navSeq, loaiMo, loai]);
  useDongBoUrl(MAN, {
    tab: tab === "luong" ? undefined : tab,
    loai: loai ?? undefined,
    muc: loai && muc !== "so-do" ? muc : undefined,
    luot: tab === "luot-chay" ? luot ?? undefined : undefined,
  });

  const doiTab = (id: TabChinh) => {
    if (!chanRoiTrang(() => setTab(id))) setTab(id);
  };

  if (loai) {
    return (
      <TrangLuong key={loai} loai={loai} buocMo={buocMo} suaDuoc={suaDuoc} muc={muc} onMuc={setMuc}
        onVe={() => { setLoai(null); setBuocMo(null); }} />
    );
  }

  return (
    <main className="qtd">
      <header className="qtd__dau">
        <h1 className="qtd__tieu-de">Quy trình duyệt</h1>
        <DaiTab ds={TABS_HIEN} chon={tab} onChon={doiTab} nhan="Mục của Quy trình duyệt" />
      </header>
      {tab === "luong" && <BangLuong onMo={(t) => { setMuc("so-do"); setLoai(t); }} />}
      {tab === "uy-quyen" && <UyQuyen suaDuoc={suaDuoc} />}
      {tab === "phan-viec" && (
        <PhanViecTab suaDuoc={suaDuoc} onVe={() => setTab("luong")}
          onMoPhongBan={onMo && (() => onMo("phong-ban"))} />
      )}
      {tab === "luot-chay" && (
        <LuotChay suaDuoc={suaDuoc} luot={luot} onLuot={setLuot} onMo={onMo}
          onMoLoai={(t, buoc) => { setLuot(null); setMuc("so-do"); setBuocMo(buoc ?? null); setLoai(t); }} />
      )}
    </main>
  );
}
