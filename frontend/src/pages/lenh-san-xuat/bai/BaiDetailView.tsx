// Trang chi tiết BÀI GHÉP trong Lệnh sản xuất: quy cách từng lệnh, công đoạn và tờ in chung nằm một tab.
// Một nút lưu gửi cả trang: bài, bước làm chung, bước riêng của từng lệnh con. Mọi con số do máy chủ
// tính; trong lúc đang gõ thì hỏi máy chủ tính thử (không ghi gì).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError, api, type BaiGhep2VatTuHieuLuc, type BaiGhepSoDo, type KhuonChonDuoc, type LsxDetail,
  type LsxTrangThai,
  type VatLieuDauVao,
} from "../../../api/client";
import { lsxGhepApi, type BaiTrongLenh } from "../../../api/lsxGhep";
import { chuCon } from "../../../lib/chuCon";
import { useCan } from "../../../auth/permissions";
import { useAuth } from "../../../auth/useAuth";
import { BaiGhepDagCanvas, mauNhanh } from "../../../components/BaiGhepDagCanvas";
import { Button } from "../../../components/Button";
import { ConfirmDialog } from "../../../components/ConfirmDialog";
import { EmptyState } from "../../../components/EmptyState";
import { Icon } from "../../../components/Icons";
import { BangLoi, TrangThaiPill } from "../../keHoachSxShared";
import { nhanPhanThieu, themKhuonVaoLenh } from "../../lsxBuoc";
import { useNapTenDonVi } from "../../tenDonVi";
import { useDanhMucBuoc } from "../danhMucBuoc";
import {
  bodyLuuBai, chuKyGop, khoaCuaBai, nhapTuBai, oCuaThieu, tachKhiTick, type NhapBai,
} from "./bai";
import { BangVatLieu } from "../../KhoiVatLieu";
import { BangCongDoan } from "./BangCongDoan";
import type { NhapLenh } from "./KhoiBuocLenh";
import { bodyBuoc, nhapTuBuoc, type NhapBuoc } from "./nhapBuoc";
import { QuyCachBang } from "./QuyCachBang";
import { ToInChung, useCoTam } from "./ToInChung";
import { NhatKyBai, TepCuaLenh } from "./TabTepNhatKy";
import { TabVatTu } from "./TabVatTu";
import { useThayDoiMoi } from "./useThayDoiMoi";
import { monCuaBai } from "./vatTuBai";
import "../../bai-ghep.css";
import "./bai-in.css";

const TABS = [
  ["bai", "Bài in"], ["vattu", "Vật tư"], ["dinhkem", "Tệp đính kèm"], ["nhatky", "Nhật ký"],
] as const;
type Tab = (typeof TABS)[number][0];

/** Chờ người gõ ngưng tay rồi mới hỏi máy chủ tính thử. */
const CHO_TINH = 250;

interface DuLieu {
  d: BaiTrongLenh;
  sd: BaiGhepSoDo;
  vt: BaiGhep2VatTuHieuLuc | null;
  lenhs: LsxDetail[];
}

const KHONG_LENH: LsxDetail[] = [];

type Hoi = { kieu: "roi"; lam: () => void } | { kieu: "tan"; lsxId: number; ma: string };

const cau = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

async function napBai(token: string, id: number): Promise<DuLieu> {
  const [d, sd, vt] = await Promise.all([
    lsxGhepApi.bai(token, id),
    lsxGhepApi.soDo(token, id),
    lsxGhepApi.vatTu(token, id).catch(() => null),
  ]);
  sd.gop.sort((a, b) => a.thu_tu - b.thu_tu);
  const lenhs = await Promise.all(d.thanh_vien.map((t) => api.lsx.get(token, t.lsx_id)));
  return { d, sd, vt, lenhs };
}

const soVao = (sd: BaiGhepSoDo) => sd.gop.map((g) => `${g.step_key}:${g.so_luong_vao}`).sort().join();

const khoDangLay = (d: { vat_lieu?: VatLieuDauVao | null }) => {
  const k = d.vat_lieu?.giay?.dang_lay;
  return k ? `${k.rong}x${k.dai}` : "";
};

export function BaiDetailView({
  baiId, navigate, onBack, onTan, onMoLenh, onDaMo, onChanged, eventTick = 0, dinhKemDem, onBao,
}: {
  baiId: number;
  navigate?: (id: string, params?: Record<string, unknown>) => void;
  onBack: () => void;
  onTan: (chu: string) => void;
  onMoLenh: (id: number, buoc?: string) => void;
  onDaMo: (lsxId: number) => void;
  onChanged: () => void;
  eventTick?: number;
  dinhKemDem?: Record<number, number>;
  onBao: (chu: string) => void;
}) {
  const { token } = useAuth();
  const can = useCan();
  const canUpdate = can("san_xuat", "update");
  useNapTenDonVi();
  const danhMuc = useDanhMucBuoc(token);

  const [dl, setDl] = useState<DuLieu | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("bai");
  const [daMoTep, setDaMoTep] = useState(false);
  const [n, setN] = useState<NhapBai | null>(null);
  const [nBuoc, setNBuoc] = useState<Record<string, NhapBuoc>>({});
  const [nLenh, setNLenh] = useState<Record<number, NhapLenh>>({});
  const [lanVe, setLanVe] = useState(0);
  const [dangLuu, setDangLuu] = useState(false);
  const [moChung, setMoChung] = useState<string | null>(null);
  const [moRieng, setMoRieng] = useState<{ lsxId: number; id: number; lan: number } | null>(null);
  const [tieuDiem, setTieuDiem] = useState<{ id: string } | null>(null);
  const [soDo, setSoDo] = useState(false);
  const [hoi, setHoi] = useState<Hoi | null>(null);
  /** id lệnh đang rút. */
  const [dangRut, setDangRut] = useState<number | null>(null);
  const [dangDoi, setDangDoi] = useState(false);
  /** Kết quả tính thử gần nhất; `lanVe` để bỏ kết quả của bản đã nạp lại. */
  const [thu, setThu] = useState<{ d: BaiTrongLenh; sd: BaiGhepSoDo; lanVe: number } | null>(null);
  const [dangTinh, setDangTinh] = useState(false);
  const [loiTinh, setLoiTinh] = useState<string | null>(null);

  const { coMoi, danhDauXem, tuLam } = useThayDoiMoi(eventTick);

  /** Nhận bản của máy chủ và bỏ mọi chỗ đang sửa. */
  const nhanDl = useCallback((x: DuLieu) => {
    danhDauXem();
    setDl(x);
    setN(nhapTuBai(x.d));
    setNBuoc({});
    setNLenh({});
    setLanVe((v) => v + 1);
  }, [danhDauXem]);
  // Chỉ nhận lần nạp mới nhất: lần cũ về muộn sẽ đè mất chỗ người dùng vừa gõ.
  const luotNap = useRef(0);
  const nap = useCallback(async () => {
    if (!token) return;
    const luot = ++luotNap.current;
    setLoi(null);
    try {
      const x = await napBai(token, baiId);
      if (luot === luotNap.current) nhanDl(x);
    } catch (e: unknown) {
      if (luot === luotNap.current) setLoi(cau(e));
    }
  }, [token, baiId, nhanDl]);
  useEffect(() => {
    void nap();
  }, [nap]);

  // Mở bài là đã xem mọi lệnh trong bài.
  const daBaoMo = useRef(false);
  useEffect(() => {
    if (!dl || daBaoMo.current) return;
    daBaoMo.current = true;
    tuLam();   // máy chủ báo lại cho chính mình, đừng tưởng người khác vừa sửa
    dl.d.thanh_vien.forEach((t) => onDaMo(t.lsx_id));
  }, [dl, onDaMo, tuLam]);

  const daLam = () => {
    tuLam();
    onChanged();
  };

  // Khuôn mới ghi thẳng vào máy chủ giữa lúc trang còn đang sửa: nhận khuôn, danh sách còn thiếu và mốc
  // sửa mới để lúc lưu không tưởng người khác sửa. Đang báo có thay đổi của người khác thì giữ mốc cũ.
  const coMoiRef = useRef(coMoi);
  coMoiRef.current = coMoi;
  const khuonMoi = useCallback((lsxId: number, buocId: number, k: KhuonChonDuoc) => {
    if (!token) return;
    const giuMoc = coMoiRef.current;
    tuLam();
    onChanged();
    const doiLenh = (lam: (l: LsxDetail) => LsxDetail) => setDl((cu) => cu && {
      ...cu, lenhs: cu.lenhs.map((l) => (l.id === lsxId ? lam(l) : l)),
    });
    doiLenh((l) => themKhuonVaoLenh(l, buocId, k));
    Promise.all([lsxGhepApi.bai(token, baiId), api.lsx.get(token, lsxId)]).then(([b, r]) => {
      doiLenh((l) => ({ ...nhanPhanThieu(l, r), updated_at: giuMoc ? l.updated_at : r.updated_at }));
      setDl((cu) => cu && {
        ...cu,
        d: { ...cu.d, thieu: b.thieu, thieu_chu: b.thieu_chu, trang_thai: b.trang_thai,
          updated_at: giuMoc ? cu.d.updated_at : b.updated_at },
      });
    }).catch(() => {});
  }, [token, baiId, tuLam, onChanged]);

  const suaBuoc = useCallback((key: string, p: Partial<NhapBuoc>) => {
    const g = dl?.sd.gop.find((x) => x.step_key === key);
    if (g) setNBuoc((cu) => ({ ...cu, [key]: { ...(cu[key] ?? nhapTuBuoc(g)), ...p } }));
  }, [dl]);
  const nhapLenh = useCallback((id: number, v: NhapLenh | null) => setNLenh((cu) => {
    if (!v && !cu[id]) return cu;
    const moi = { ...cu };
    if (v) moi[id] = v;
    else delete moi[id];
    return moi;
  }), []);

  useEffect(() => {
    if (!tieuDiem) return;
    const el = document.getElementById(tieuDiem.id);
    const o = el?.matches("input, button, [tabindex]") ? el : el?.querySelector<HTMLElement>("input, button");
    el?.scrollIntoView?.({ block: "center" });
    o?.focus();
  }, [tieuDiem]);

  // Tính thử: chỉ nhận kết quả của lần gõ cuối.
  const tinhDuoc = !!dl && canUpdate && !khoaCuaBai(dl.d) && dl.d.trang_thai === "nhap";
  const thanThu = tinhDuoc && n ? JSON.stringify(bodyLuuBai(dl.d, n) ?? {}) : null;
  const luotThu = useRef(0);
  const daTinh = useRef(-1);
  useEffect(() => {
    const luot = ++luotThu.current;
    setLoiTinh(null);
    if (!token || thanThu == null) {
      setDangTinh(false);
      return;
    }
    setDangTinh(true);
    const cho = setTimeout(() => {
      lsxGhepApi.tinhThu(token, baiId, JSON.parse(thanThu) as Record<string, unknown>).then((r) => {
        if (luot !== luotThu.current) return;
        r.so_do.gop.sort((a, b) => a.thu_tu - b.thu_tu);
        daTinh.current = lanVe;
        setThu({ d: r.bai, sd: r.so_do, lanVe });
        setDangTinh(false);
      }).catch((e: unknown) => {
        if (luot !== luotThu.current) return;
        setLoiTinh(cau(e));
        setDangTinh(false);
      });
    }, daTinh.current === lanVe ? CHO_TINH : 0);
    return () => clearTimeout(cho);
  }, [token, baiId, thanThu, lanVe, dl]);
  const banThu = tinhDuoc && thu && thu.lanVe === lanVe ? thu : null;

  const coTam = useCoTam(dl?.lenhs ?? KHONG_LENH, token, n?.kho_in_dai ?? 0, n?.kho_in_rong ?? 0);

  const thayDoi = useMemo(() => {
    if (!dl || !n) return null;
    let bai = bodyLuuBai(dl.d, n);
    // Bài nháp cũ: mở ra đã khác luật đang chạy thì cho lưu, bản ghi chỉ đổi khi người dùng bấm.
    if (!bai && banThu && (chuKyGop(banThu.sd.gop) !== chuKyGop(dl.sd.gop)
      || khoDangLay(banThu.d) !== khoDangLay(dl.d) || soVao(banThu.sd) !== soVao(dl.sd))) bai = {};
    const con = new Set((banThu?.sd ?? dl.sd).gop.map((g) => g.step_key));
    const buoc = dl.sd.gop.flatMap((g) => {
      const body = con.has(g.step_key) ? bodyBuoc(g, nBuoc[g.step_key]) : null;
      return body ? [{ g, body }] : [];
    });
    const lenh = dl.lenhs.filter((l) => nLenh[l.id]);
    return bai || buoc.length || lenh.length ? { bai, buoc, lenh } : null;
  }, [dl, n, nBuoc, nLenh, banThu]);

  if (!token || (!dl && !loi)) {
    return (
      <div className="khsx-detail" role="status" aria-live="polite">
        <span className="sr-only">Đang tải bài ghép</span>
        <header className="khsx-detail__head">
          <span className="khsx-skel__bar khsx-skel__bar--title" />
          <span className="khsx-skel__bar khsx-skel__bar--sub" />
        </header>
        <span className="khsx-skel__bar" />
      </div>
    );
  }
  const muiTrai = <Icon name="chevron" size={13} style={{ transform: "rotate(90deg)" }} />;
  if (!dl || !n) {
    return (
      <div className="khsx-detail">
        <button type="button" className="khsx-back" onClick={onBack}>{muiTrai} Quay lại danh sách lệnh</button>
        <BangLoi text={loi ?? ""} onRetry={() => void nap()} />
      </div>
    );
  }

  const { d, sd, vt, lenhs } = dl;
  /** Bản đang hiện: theo các ô đang gõ nếu đã tính thử. */
  const xem = banThu ?? dl;
  const khoa = khoaCuaBai(d);
  const sanSang = d.trang_thai === "san_sang";
  const suaDuoc = canUpdate && !khoa && !sanSang;
  const canSua = suaDuoc && !dangLuu && dangRut == null && !dangDoi;
  const chan = lenhs.find((l) => nLenh[l.id]?.congDoan?.chan);
  const mauLenh = (id: number) => mauNhanh(d.thanh_vien.findIndex((t) => t.lsx_id === id));
  // Chỉ hỏi "bỏ thay đổi" khi người dùng đã tự sửa; khác do luật mới thì không.
  const daSua = !!thayDoi && (!!bodyLuuBai(d, n) || thayDoi.buoc.length > 0 || thayDoi.lenh.length > 0);
  const roi = (lam: () => void) => (daSua ? setHoi({ kieu: "roi", lam }) : lam());
  const moLenh = (id: number) => roi(() => onMoLenh(id));

  async function luu() {
    if (!token || !thayDoi) return;
    setDangLuu(true);
    setLoi(null);
    let moc = d.updated_at;
    let phan = `bài ${d.ma}`;
    const xong: string[] = [];
    try {
      // Soát mốc của mọi thứ sắp ghi TRƯỚC khi ghi thứ đầu tiên: người lưu sau phải tải lại.
      const [baiMoi, ...lenhMoi] = await Promise.all([
        lsxGhepApi.bai(token, baiId),
        ...thayDoi.lenh.map((l) => api.lsx.get(token, l.id)),
      ] as [Promise<BaiTrongLenh>, ...Promise<LsxDetail>[]]);
      const maCu = baiMoi.updated_at !== moc ? d.ma
        : lenhMoi.find((m, i) => m.updated_at !== thayDoi.lenh[i].updated_at)?.ma;
      if (maCu) {
        setLoi(`${maCu} vừa được người khác sửa. Bấm Tải lại để lấy bản mới rồi sửa lại phần của bạn.`);
        return;
      }

      if (thayDoi.bai) {
        moc = (await lsxGhepApi.luuBai(token, baiId, { ...thayDoi.bai, updated_at: moc })).updated_at;
        xong.push(phan);
      }
      for (const { g, body } of thayDoi.buoc) {
        phan = `bước chung ${g.ten}`;
        moc = (await lsxGhepApi.suaBuoc(token, baiId, g.step_key, { ...body, updated_at: moc })).updated_at;
        xong.push(phan);
      }
      for (const l of thayDoi.lenh) {
        const v = nLenh[l.id];
        phan = `công đoạn của ${l.ma}`;
        if (v.soLuongDat != null) await api.lsx.update(token, l.id, { so_luong_dat: v.soLuongDat });
        if (v.congDoan) await api.lsx.saveRouting(token, l.id, v.congDoan.body, v.congDoan.lyDo);
        xong.push(phan);
      }
      nhanDl(await napBai(token, baiId));
      daLam();
      onBao(`Đã lưu ${d.ma}.`);
    } catch (e: unknown) {
      if (xong.length) {
        // Phần đã ghi hiện số mới; phần chưa ghi phải sửa lại nên nói rõ là phần nào.
        await nap();
        daLam();
        setLoi(`Đã lưu ${xong.join(" và ")}. Chưa lưu được ${phan}: ${cau(e)}`);
      } else {
        setLoi(cau(e));
      }
    } finally {
      setDangLuu(false);
    }
  }

  async function doiTrangThai(tt: "nhap" | "san_sang") {
    if (!token || dangDoi) return;
    setDangDoi(true);
    setLoi(null);
    try {
      await lsxGhepApi.trangThai(token, baiId, tt);
      await nap();
      daLam();
    } catch (e: unknown) {
      setLoi(cau(e));
    } finally {
      setDangDoi(false);
    }
  }

  async function rut(lsxId: number, ma: string) {
    if (!token) return;
    setDangRut(lsxId);
    setLoi(null);
    try {
      const r = await lsxGhepApi.rut(token, baiId, lsxId);
      daLam();
      if (r.da_tan) {
        onTan(`Đã rút ${ma}. Bài ${r.ma_bai} chỉ còn một lệnh nên đã tan.`);
        return;
      }
      await nap();
      onBao(`Đã rút ${ma} khỏi ${d.ma}.`);
    } catch (e: unknown) {
      setLoi(cau(e));
    } finally {
      setDangRut(null);
      setHoi(null);
    }
  }

  /** Mở đúng tab rồi đưa con trỏ tới ô thiếu đứng trước nhất trên trang. */
  function toiThieu() {
    const dich = xem.d.thieu
      .map((t) => { const id = oCuaThieu(t); return id ? document.getElementById(id) : null; })
      .filter((x): x is HTMLElement => !!x)
      .sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
    setTab("bai");
    setSoDo(false);
    if (dich[0]) setTieuDiem({ id: dich[0].id });
  }

  const sua = (p: Partial<NhapBai>) => setN((cu) => {
    if (!cu) return cu;
    const moi = { ...cu, ...p };
    // Đổi giấy hay khổ tờ in: danh sách khổ đổi theo, bỏ lựa chọn chưa lưu.
    if ("giay_id" in p || "kho_in_dai" in p || "kho_in_rong" in p) delete moi.giay_kho;
    return moi;
  });
  // Ô nào cũng có số con và máy chủ đã tính tới số đó thì mới hiện số lượng.
  const du = xem.d.thanh_vien.every((t) => Number(n.so_con[t.lsx_id] || 0) > 0 && t.so_con_tren_to > 0);
  const rieng = (l: LsxDetail) => l.cong_doans.filter((c) => !l.bai_ghep?.buoc_bi_de?.[c.step_key]);
  const coCon = xem.d.thieu.length > 0;
  // Mục thiếu không phải một ô trên trang thì phải đọc được nguyên câu.
  const cauThieu = xem.d.thieu.filter((t) => !oCuaThieu(t));
  const luuY = lenhs.filter((l) => l.luu_y_gui_xuong);
  const sale = [...new Set(lenhs.map((l) => l.sale_name).filter((x): x is string => !!x))];
  const nguoi = [...new Set(lenhs.map((l) => l.nguoi_phu_trach_ten).filter((x): x is string => !!x))];
  const moDon = can("don_hang_ban", "read") && navigate
    ? (orderId: number) => roi(() => navigate("don-hang-ban", { openOrderId: orderId })) : null;

  return (
    <div className="khsx-detail bi">
      <header className="bi-the">
        <div className="bi-dau">
          <button type="button" className="khsx-back" onClick={() => roi(onBack)}>{muiTrai} Quay lại</button>
          <h1>{d.ma}</h1>
          <TrangThaiPill tt={d.trang_thai as LsxTrangThai} lg />
          {lenhs.some((l) => l.is_rush) && <span className="lds-chip lds-chip--do lds-chip--vuong">Gấp</span>}
          {d.ten && d.ten !== `Bài ghép ${d.ma}` && <span className="bi-dau__ten">{d.ten}</span>}
          <span className="bi-dau__cach" />
          <button type="button" className={`khsx-lammoi${coMoi ? " is-moi" : ""}`} onClick={() => roi(() => void nap())}>
            <Icon name="refresh" size={13} />
            {coMoi ? "Có thay đổi mới, làm mới" : "Làm mới"}
          </button>
          {!khoa && !sanSang && (coCon ? (
            <button type="button" className="bi-con" disabled={!suaDuoc} onClick={toiThieu}>
              <Icon name="alert" size={14} /> Còn {xem.d.thieu.length} ô chưa điền
            </button>
          ) : <span className="bi-con bi-con--du"><Icon name="check" size={14} /> Đã điền đủ</span>)}
          {canUpdate && !khoa && (
            <>
              {daSua && <Button variant="ghost" disabled={dangLuu} onClick={() => nhanDl(dl)}>Hoàn tác</Button>}
              {thayDoi && <Button variant="primary" loading={dangLuu} disabled={!!chan} onClick={() => void luu()}>Lưu thay đổi</Button>}
              {sanSang && <Button variant="ghost" loading={dangDoi} onClick={() => void doiTrangThai("nhap")}>Mở lại để sửa</Button>}
              {!sanSang && !thayDoi && (
                <Button variant="accent" loading={dangDoi} disabled={coCon || dangTinh || dangRut != null} onClick={() => void doiTrangThai("san_sang")}>
                  Sẵn sàng
                </Button>
              )}
            </>
          )}
        </div>
        <div className="bi-tabs" role="tablist" aria-label="Nội dung bài ghép">
          {TABS.map(([k, chu]) => (
            <button
              key={k}
              type="button"
              role="tab"
              id={`gb-tab-${k}`}
              aria-selected={tab === k}
              aria-controls="gb-panel"
              onClick={() => {
                setTab(k);
                if (k === "dinhkem") setDaMoTep(true);
              }}
            >
              {chu}
              {k === "bai" && daSua && <span className="khsx-tabs__dot" aria-label="có thay đổi chưa lưu" />}
            </button>
          ))}
        </div>
      </header>

      {khoa && (
        <div className="khsx-ghep-bang khsx-ghep-bang--khoa gb-khoa" role="status">
          <Icon name="lock" size={14} />
          <span>{khoa.chu}</span>
          {navigate && can(khoa.man === "xep-lich" ? "xep_lich" : "ke_hoach_vat_tu", "read") && (
            <button type="button" className="khsx-xlink" onClick={() => navigate(khoa.man, khoa.man === "xep-lich" ? { xepLichTab: "da_day" } : { focusLsxMa: d.ma })}>{khoa.nut}</button>
          )}
        </div>
      )}
      {!khoa && !sanSang && cauThieu.length > 0 && (
        <ul className="bi-thieu-cau">
          {cauThieu.map((t, i) => (
            <li key={i}>
              {t.lsx_id != null
                ? <button type="button" className="bi-thieu" onClick={() => moLenh(t.lsx_id!)}>{t.chu}</button>
                : t.chu}
            </li>
          ))}
        </ul>
      )}
      {chan && <p className="gb-chan">{chan.ma}: {nLenh[chan.id]?.congDoan?.chan}</p>}
      {loiTinh && <p className="bi-loi" role="alert">{loiTinh}</p>}
      {loi && <BangLoi text={loi} onRetry={() => roi(() => void nap())} />}

      <section role="tabpanel" id="gb-panel" aria-labelledby={`gb-tab-${tab}`} tabIndex={0}>
        {/* Luôn dựng sẵn, chỉ ẩn: đổi tab không làm mất bước đang sửa dở. */}
        <div className="bi-trang" hidden={tab !== "bai"}>
          {luuY.map((l) => (
            <div key={l.id} className="khsx-spec__note">
              <Icon name="bell" size={16} />
              <div>
                <span className="khsx-spec__note-title">Lưu ý sản xuất của {l.ma}</span>
                <span className="khsx-spec__note-content">{l.luu_y_gui_xuong}</span>
              </div>
            </div>
          ))}

          <div className="bi-the">
            <div className="bi-tieu">
              <h2>Quy cách từng lệnh</h2>
              <span className="bi-dau__cach" />
            </div>
            <QuyCachBang
              key={lanVe}
              d={xem.d}
              lenhs={lenhs}
              n={n}
              danhMuc={danhMuc}
              canSua={canSua}
              coRut={suaDuoc}
              dangRut={dangRut}
              du={du}
              onSua={sua}
              onMoLenh={moLenh}
              onRut={(id, ma) => (d.thanh_vien.length <= 2
                ? setHoi({ kieu: "tan", lsxId: id, ma })
                : roi(() => void rut(id, ma)))}
              onMoDon={moDon}
            />
          </div>

          {xem.d.vat_lieu?.giay && (
            <div className="bi-the bai-vl">
              <BangVatLieu
                data={xem.d.vat_lieu}
                tat={!canSua}
                onGui={(b) => {
                  if (b.ve_tot_nhat) sua({ giay_kho: null });
                  else if (b.rong != null && b.dai != null) sua({ giay_kho: { rong: b.rong, dai: b.dai } });
                }}
              />
            </div>
          )}

          <div className={`bi-doi${soDo ? " is-so-do" : ""}`}>
            <div className="bi-the bi-cot">
              <div className="bi-tieu">
                <h2>Công đoạn</h2>
                <span className="bi-dau__cach" />
                <div className="dag-view-switch">
                  {([[false, "table", "Bảng"], [true, "workflow", "Sơ đồ"]] as const).map(([v, icon, chu]) => (
                    <button
                      key={chu}
                      type="button"
                      aria-pressed={soDo === v}
                      className={`dag-view-switch__btn ${soDo === v ? "dag-view-switch__btn--active" : ""}`}
                      onClick={() => setSoDo(v)}
                    >
                      <Icon name={icon} size={14} /> {chu}
                    </button>
                  ))}
                </div>
              </div>
              {!d.so_to.so_to_tot && xem.d.loi_in && <p className="bi-loi bi-trong">{xem.d.loi_in}</p>}
              {soDo && tab === "bai" && (
                <BaiGhepDagCanvas
                  sd={xem.sd}
                  chon={null}
                  onChon={() => {}}
                  onMoLenh={moLenh}
                  onMoBuocChung={(k) => {
                    setSoDo(false);
                    setMoChung(k);
                  }}
                />
              )}
              <div hidden={soDo}>
                <BangCongDoan
                  token={token}
                  baiId={baiId}
                  d={xem.d}
                  sd={xem.sd}
                  daLuu={new Set(sd.gop.map((g) => g.step_key))}
                  lenhs={lenhs}
                  danhMuc={danhMuc}
                  canSua={canSua}
                  du={du}
                  mocDangTinh={canSua && dangTinh ? n.tach_sau_cong_doan_id ?? xem.d.tach_tu_dong : null}
                  nBuoc={nBuoc}
                  suaBuoc={suaBuoc}
                  moChung={moChung}
                  setMoChung={setMoChung}
                  moRieng={moRieng}
                  onDaMoRieng={() => setMoRieng(null)}
                  onNhap={nhapLenh}
                  onKhuonMoi={khuonMoi}
                  lanVe={lanVe}
                  onTach={(viTri, tick) => sua({
                    tach_sau_cong_doan_id: tachKhiTick(
                      xem.d.doan_chung, viTri, tick, xem.d.tach_tu_dong, d.tach_sau_cong_doan_id),
                  })}
                />
              </div>
            </div>

            <div className="bi-the">
              <div className="bi-tieu"><h2>Tờ in chung</h2></div>
              <ToInChung d={xem.d} n={n} coTam={coTam} du={du} token={token} canSuaTep={canUpdate} />
            </div>
          </div>

          <div className="bi-the bi-duoi">
            <label className="khsx-field khsx-field--wide">
              <span className="khsx-field__label">Ghi chú kế hoạch</span>
              <textarea rows={3} value={n.ghi_chu} readOnly={!canSua} onChange={(e) => sua({ ghi_chu: e.target.value })} />
            </label>
            {(sale.length > 0 || nguoi.length > 0) && (
              <dl className="gb-nguoi">
                {sale.length > 0 && <div><dt>Kinh doanh phụ trách</dt>{sale.map((x) => <dd key={x}>{x}</dd>)}</div>}
                {nguoi.length > 0 && <div><dt>Người phụ trách bài</dt>{nguoi.map((x) => <dd key={x}>{x}</dd>)}</div>}
              </dl>
            )}
          </div>
        </div>

        {tab === "vattu" && (vt ? (
          <TabVatTu
            mons={monCuaBai(vt, sd, lenhs, rieng)}
            lenhs={lenhs}
            mau={mauLenh}
            du={d.thanh_vien.every((t) => t.so_con_tren_to > 0)}
            chuaLuu={!!thayDoi}
            onMoLenh={moLenh}
            onMoKeHoach={navigate && d.trang_thai !== "nhap" && can("ke_hoach_vat_tu", "read")
              ? () => roi(() => navigate("ke-hoach-vat-tu", { focusLsxMa: d.ma })) : null}
          />
        ) : <EmptyState icon="box" inline title="Chưa tải được vật tư của bài" />)}

        {/* Giữ nguyên khi đổi tab để hàng chờ tải tệp chạy tiếp. */}
        {daMoTep && (
          <div hidden={tab !== "dinhkem"}>
            {lenhs.map((l) => (
              <TepCuaLenh key={l.id} lenh={l} token={token} canEdit={canUpdate} tick={dinhKemDem?.[l.id] ?? 0} onMo={moLenh} />
            ))}
          </div>
        )}

        {tab === "nhatky" && <NhatKyBai baiId={baiId} ma={d.ma} lenhs={lenhs} token={token} onMo={moLenh} />}
      </section>

      <ConfirmDialog
        open={hoi?.kieu === "roi"}
        title="Bỏ các thay đổi chưa lưu?"
        message={`${d.ma} có chỗ đã sửa mà chưa lưu.`}
        confirmLabel="Bỏ thay đổi"
        cancelLabel="Ở lại"
        onConfirm={() => {
          const lam = hoi?.kieu === "roi" ? hoi.lam : null;
          setHoi(null);
          lam?.();
        }}
        onCancel={() => setHoi(null)}
      />
      <ConfirmDialog
        open={hoi?.kieu === "tan"}
        title={hoi?.kieu === "tan" ? `Rút ${hoi.ma} khỏi ${d.ma}?` : ""}
        message={`${d.ma} chỉ còn một lệnh nên bài sẽ tan. Số ${chuCon()}, bước làm chung, vật tư và khuôn đã khai của bài mất theo.`}
        confirmLabel="Rút và tan bài"
        cancelLabel="Thôi"
        danger
        busy={dangRut != null}
        onConfirm={() => {
          if (hoi?.kieu === "tan") void rut(hoi.lsxId, hoi.ma);
        }}
        onCancel={() => setHoi(null)}
      />
    </div>
  );
}
