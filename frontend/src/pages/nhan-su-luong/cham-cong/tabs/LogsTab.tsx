// Tab Nhật ký chấm công + bảng log (tách từ pages/ChamCongPage.tsx).
import { useEffect, useRef, useState } from "react";
import { api, type NgayChamCong, type TodayKpi } from "../../../../api/client";
import { useCan, useTat } from "../../../../auth/permissions";
import { Search } from "lucide-react";
import { PhanTrangDayDu } from "../../../../components/PhanTrangDayDu";
import { ThanhLoc } from "../../../thanh-loc/ThanhLoc";
import { thamSoKy } from "../../../thanh-loc/ky-danh-sach";
import { useLocTab } from "../../dieu-kien-don";
import { homNayVN } from "../../../../utils/ky";
import {
  LOC_NK_TRONG,
  MAN_CHAM_CONG,
  MOC_NK,
  locNhatKyLenUrl,
  locNhatKyTuUrl,
  thamSoLocNhatKy,
  useDieuKienNhatKy,
  type LocNhatKy,
} from "../dieu-kien-cham-cong";
import { khoaNgay, tenNguoiCua } from "../shared/ngayCong";
import { BangNgayCong } from "../components/BangNgayCong";
import { LoiTatNhan } from "../components/LoiTatNhan";
import { XemNgayModal } from "../modals/XemNgayModal";
import { AnhTheoNguoi } from "./AnhTheoNguoi";

// --- Tab: Nhật ký chấm công (HR) ---------------------------------------------

export function LogsTab({
  token,
  focusEmployeeId,
}: {
  token: string;
  focusEmployeeId?: number;
}) {
  const [items, setItems] = useState<NgayChamCong[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(50);
  const [dangTai, setDangTai] = useState(true);
  const [loiTai, setLoiTai] = useState(false);
  /** Số ngày công theo nhãn, máy chủ trả cùng danh sách. */
  const [dem, setDem] = useState<Record<string, number> | null>(null);
  /** Trang của `items` đang bày — `page` đổi trước khi dữ liệu về. */
  const [trangCo, setTrangCo] = useState(1);
  const [kpi, setKpi] = useState<TodayKpi | null>(null);
  // Ảnh, nhãn, khung xem lớn: cần ô quyền riêng VÀ cờ khuôn mặt. Thiếu một thì cùng bảng đó, không ảnh.
  const can = useCan();
  const tat = useTat();
  const xemAnh = can("cham_cong", "view_face") && !tat("khuon_mat");
  const [xemKhoa, setXemKhoa] = useState<string | null>(null);
  const [theoNguoi, setTheoNguoi] = useState<{ id: number; ten: string; thang: string } | null>(null);
  /** Tăng để tải lại đúng trang đang xem (sau khi đổi ảnh đăng ký). */
  const [lanTai, setLanTai] = useState(0);
  const canTaiLai = useRef(false);
  /** Mũi tên đi quá đầu / cuối trang: trang mới về thì mở dòng đầu hoặc cuối của nó. */
  const choMo = useRef<"dau" | "cuoi" | null>(null);

  // Kỳ (Giờ chấm / Ngày tạo) + Nhân viên, Phòng ban, Điểm chấm công — lọc + phân trang ở MÁY CHỦ
  // (06/10/2026). Trước đó màn chỉ tải 100 lượt gần nhất (1000 khi lọc ngày) ⇒ lọc xong vẫn mất
  // dữ liệu trong im lặng.
  const [locTab, setLocTabGoc] = useLocTab<LocNhatKy>({
    man: MAN_CHAM_CONG, tienToUrl: "nk", moc: MOC_NK, mocMacDinh: "cham", ttMacDinh: "",
    locTrong: LOC_NK_TRONG, locTuUrl: locNhatKyTuUrl, locLenUrl: locNhatKyLenUrl,
  });
  const setLocTab = (t: typeof locTab) => {
    setLocTabGoc(t);
    setPage(1);
  };
  const dieuKien = useDieuKienNhatKy(xemAnh);
  // Liên thông từ Hồ sơ NV: mở thẳng nhật ký của một người = áp điều kiện Nhân viên (bỏ được
  // bằng nút × của chính điều kiện đó, không cần băng "Bỏ lọc" riêng).
  useEffect(() => {
    if (focusEmployeeId != null) setLocTab({ ...locTab, loc: { ...locTab.loc, nv: focusEmployeeId } });
    // Chỉ chạy khi đổi người được liên thông sang.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusEmployeeId]);
  const nv = locTab.loc.nv;

  // Ô tìm: gõ tới đâu gọi API tới đó thì mỗi phím một request. Chờ 300ms im tay rồi mới gọi.
  const [q, setQ] = useState("");
  const [qGui, setQGui] = useState("");
  // Chữ chưa đổi (lúc vừa mở màn) thì thôi: đừng kéo người đang lật trang về trang 1.
  useEffect(() => {
    if (q.trim() === qGui) return;
    const t = setTimeout(() => {
      setQGui(q.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [q, qGui]);

  const loc = xemAnh ? locTab.loc : { ...locTab.loc, nhan: undefined };
  const khoaLoc = JSON.stringify({ ...thamSoKy(locTab.ky), ...thamSoLocNhatKy(loc) });
  /** Chỉ nhận phản hồi của lượt tải mới nhất — đổi lọc liền tay thì lượt cũ về sau không đè. */
  const luotTai = useRef(0);
  useEffect(() => {
    const luot = ++luotTai.current;
    setDangTai(true);
    setLoiTai(false);
    api.attendance
      .nhatKyNgay(token, { q: qGui || undefined, page, size, ...JSON.parse(khoaLoc) })
      .then((r) => {
        if (luot !== luotTai.current) return;
        setItems(r.items);
        setTotal(r.total);
        setTrangCo(page);
        setDem(r.facets ?? null);
        // Cùng một lần vẽ với dữ liệu: trang mới hiện ra là mũi tên bấm được ngay.
        setDangTai(false);
        if (choMo.current) {
          const mo = choMo.current === "dau" ? r.items[0] : r.items[r.items.length - 1];
          choMo.current = null;
          setXemKhoa(mo ? khoaNgay(mo) : null);
        }
      })
      .catch(() => {
        if (luot !== luotTai.current) return;
        choMo.current = null;
        setItems([]);
        setTotal(0);
        setDem(null);
        setLoiTai(true);
        setDangTai(false);
      });
  }, [token, qGui, page, size, khoaLoc, lanTai]);

  useEffect(() => {
    if (nv == null) {
      api.attendance
        .kpi(token)
        .then(setKpi)
        .catch(() => setKpi(null));
    }
  }, [token, nv, lanTai]);

  const viTri = items && xemKhoa != null ? items.findIndex((n) => khoaNgay(n) === xemKhoa) : -1;
  const dangXem = xemAnh && viTri >= 0 ? items![viTri] : null;
  const conTrangSau = page * size < total;
  function sangDong(buoc: 1 | -1) {
    const ke = items?.[viTri + buoc];
    if (ke) {
      setXemKhoa(khoaNgay(ke));
      return;
    }
    choMo.current = buoc === 1 ? "dau" : "cuoi";
    setPage(page + buoc);
  }
  const taiLaiNeuCan = () => {
    if (!canTaiLai.current) return;
    canTaiLai.current = false;
    setLanTai((n) => n + 1);
  };

  if (xemAnh && theoNguoi) {
    return (
      <AnhTheoNguoi
        token={token}
        employeeId={theoNguoi.id}
        tenNguoi={theoNguoi.ten}
        thang={theoNguoi.thang}
        onQuayLai={() => {
          setTheoNguoi(null);
          setLanTai((n) => n + 1);
        }}
      />
    );
  }

  const soNhanh: [string, string, number | undefined][] = [
    ["in", "Đang có mặt", kpi?.present_now],
    ["out", "Quên chấm RA", kpi?.missing_out],
    ["late", "Đi muộn hôm nay", kpi?.late_today],
    ["pending", "YC chờ duyệt", kpi?.pending_requests],
  ];
  // Danh sách rỗng vì đang lọc khác với chưa từng có lượt nào.
  const coLoc = khoaLoc !== "{}" || qGui !== "";
  const nay = homNayVN();
  const dangHomNay = locTab.ky.loai === "tuy" && locTab.ky.tu === nay && locTab.ky.den === nay;

  return (
    <div>
      {nv == null && (
        <ul className="cc-so-nhanh" aria-label="Số liệu hôm nay">
          {soNhanh.map(([sac, ten, so]) => (
            <li key={sac} className={`cc-so-nhanh--${sac}`}>
              <span className="cc-so-nhanh__so">{so ?? "–"}</span>
              <span className="cc-so-nhanh__ten">{ten}</span>
            </li>
          ))}
        </ul>
      )}

      {/* Dùng lại `cc-sp-search` của chính màn này (lưới Phân ca). KHÔNG mượn `lg-search-*` bên
          màn Lương: class đó nằm trong `luong.css` mà file này không import. */}
      <div className="cc-toolbar tl-thanh cc-log-thanh" style={{ marginBottom: 10, gap: 8 }}>
        <label className="cc-sp-search">
          <Search size={14} />
          <input
            placeholder="Tìm theo tên / mã nhân viên…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </label>
        <ThanhLoc
          ky={locTab.ky}
          moc={MOC_NK}
          onKy={(ky) => setLocTab({ ...locTab, ky })}
          dieuKien={dieuKien}
          loc={locTab.loc}
          onLoc={(loc) => setLocTab({ ...locTab, loc })}
        />
      </div>

      {xemAnh && (
        <LoiTatNhan
          dem={dem}
          chon={locTab.loc.nhan ?? []}
          onChon={(nhan) => setLocTab({ ...locTab, loc: { ...locTab.loc, nhan } })}
          homNay={dangHomNay}
          onHomNay={() =>
            setLocTab({
              ...locTab,
              ky: dangHomNay ? { loai: "tat_ca", moc: "cham" } : { loai: "tuy", tu: nay, den: nay, moc: "cham" },
            })
          }
        />
      )}

      <BangNgayCong
        ds={items}
        hienNguoi={nv == null}
        coLoc={coLoc}
        xemAnh={xemAnh}
        dangTai={dangTai}
        loiTai={loiTai}
        onThuLai={() => setLanTai((n) => n + 1)}
        onMo={setXemKhoa}
      />
      {items && total > 0 && (
        <PhanTrangDayDu
          trang={page}
          size={size}
          tong={total}
          soDong={items.length}
          loading={dangTai}
          donVi="ngày công"
          onTrang={setPage}
          onSize={(n) => {
            setSize(n);
            setPage(1);
          }}
          ariaLabel="Phân trang nhật ký chấm công"
        />
      )}

      {dangXem && (
        <XemNgayModal
          token={token}
          ngay={dangXem}
          thuTu={(trangCo - 1) * size + viTri + 1}
          tong={total}
          keBen={[items![viTri - 1], items![viTri + 1]].filter(Boolean)}
          coTruoc={viTri > 0 || page > 1}
          coSau={viTri < items!.length - 1 || conTrangSau}
          dangChuyen={dangTai}
          onTruoc={() => sangDong(-1)}
          onSau={() => sangDong(1)}
          onDong={() => {
            setXemKhoa(null);
            taiLaiNeuCan();
          }}
          // Thay đúng dòng đó, không tải lại: đang lọc theo nhãn mà tải lại thì dòng vừa đổi biến mất.
          onDoiNgay={(moi) => {
            const lech = Number(moi.thu_hoi != null) - Number(dangXem.thu_hoi != null);
            if (lech) setDem((d) => d && { ...d, da_bo: Math.max(0, (d.da_bo ?? 0) + lech) });
            setItems((ds) => ds && ds.map((n) => (khoaNgay(n) === khoaNgay(moi) ? moi : n)));
            if (nv == null) api.attendance.kpi(token).then(setKpi).catch(() => {});
          }}
          // Máy chủ đưa mọi lượt còn ảnh của người đó về "chờ so"; đóng khung thì tải lại.
          onDoiMau={(id) => {
            canTaiLai.current = true;
            setItems((ds) =>
              ds && ds.map((n) =>
                n.employee_id !== id ? n : {
                  ...n,
                  luot: n.luot.map((l) => (l.anh_url ? { ...l, mat_ket_qua: "cho", mat_giong_ten: null } : l)),
                },
              ),
            );
          }}
          onXemCaThang={(n) => {
            setXemKhoa(null);
            canTaiLai.current = false;
            setTheoNguoi({ id: n.employee_id, ten: tenNguoiCua(n), thang: n.ngay.slice(0, 7) });
            document.querySelector(".shell__content")?.scrollTo?.({ top: 0 });
          }}
        />
      )}
    </div>
  );
}
