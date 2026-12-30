// Phần tính thuần của trang bài ghép: không dính React để kiểm được riêng.
import type { BaiThieu, BaiTrongLenh, BuocDoan } from "../../../api/lsxGhep";

export interface NhapBai {
  giay_id: number | null;
  kho_in_dai: number | null;
  kho_in_rong: number | null;
  /** null = máy tự làm chung tới hết bước ra con. */
  tach_sau_cong_doan_id: number | null;
  ghi_chu: string;
  /** `lsx_id` → chữ trong ô. 0 hiện thành ô trống. */
  so_con: Record<number, string>;
  /** Khổ giấy lấy ở kho vừa chọn trên trang: chưa đụng = không có; null = về phương án tốt nhất. */
  giay_kho?: { rong: number; dai: number } | null;
}

export function nhapTuBai(d: BaiTrongLenh): NhapBai {
  return {
    giay_id: d.giay_id,
    kho_in_dai: d.kho_in_dai,
    kho_in_rong: d.kho_in_rong,
    tach_sau_cong_doan_id: d.tach_sau_cong_doan_id,
    ghi_chu: d.ghi_chu ?? "",
    so_con: Object.fromEntries(d.thanh_vien.map((t) => [t.lsx_id, t.so_con_tren_to ? String(t.so_con_tren_to) : ""])),
  };
}

/** Chỉ gửi trường đã đổi. null = chưa đổi gì. */
export function bodyLuuBai(d: BaiTrongLenh, n: NhapBai): Record<string, unknown> | null {
  const goc = nhapTuBai(d);
  const body: Record<string, unknown> = {};
  for (const k of ["giay_id", "kho_in_dai", "kho_in_rong", "tach_sau_cong_doan_id"] as const) {
    if (n[k] !== goc[k]) body[k] = n[k];
  }
  if (n.ghi_chu !== goc.ghi_chu) body.ghi_chu = n.ghi_chu || null;
  const con = d.thanh_vien
    .filter((t) => (n.so_con[t.lsx_id] ?? "") !== goc.so_con[t.lsx_id])
    .map((t) => ({ lsx_id: t.lsx_id, so_con_tren_to: Number(n.so_con[t.lsx_id] || 0) }));
  if (con.length) body.so_con = con;
  if (n.giay_kho !== undefined) {
    const dang = d.vat_lieu?.giay?.dang_lay;
    const nhuCu = n.giay_kho === null
      ? !d.giay_kho_tay
      : d.giay_kho_tay && dang?.rong === n.giay_kho.rong && dang.dai === n.giay_kho.dai;
    if (!nhuCu) body.giay_kho = n.giay_kho;
  }
  return Object.keys(body).length ? body : null;
}

/** Giá trị mới của `tach_sau_cong_doan_id` khi tick hay bỏ tick bước thứ `viTri` của đoạn làm chung.
 *  Tick = chung từ đầu tới bước đó, bỏ tick = tách từ bước đó. Về đúng mức máy tự chọn mà bản lưu đang
 *  để tự động thì trả null, để bản ghi coi như chưa đổi. */
export function tachKhiTick(
  doan: BuocDoan[], viTri: number, tick: boolean, tuDong: number | null, goc: number | null,
): number | null {
  const moc = doan[tick ? viTri : viTri - 1]?.cong_doan_id ?? null;
  return goc == null && moc === tuDong ? null : moc;
}

export interface HangCongDoan {
  id: string;
  /** step_key bước chung; null = mỗi lệnh chạy riêng. */
  chung: string | null;
  /** `lsx_id` → step_key bước của lệnh đó. Vắng = lệnh không làm bước này. */
  o: Record<number, string>;
}

/** Trộn chuỗi công đoạn của các lệnh thành một bảng: cùng công đoạn thì cùng dòng, giữ đúng thứ tự
 *  riêng của từng lệnh; các bước đã gộp thành một bước chung thì là một dòng. */
export function gopHang(
  lenh: { lsxId: number; buoc: { key: string; congDoanId: number | null }[] }[],
  gop: { step_key: string; thanh_vien: { lsx_id?: number; lsx_step_key: string }[] }[],
): HangCongDoan[] {
  const chung = new Map(gop.flatMap((g) => g.thanh_vien.map((t) => [t.lsx_step_key, g.step_key] as const)));
  const hang = lenh.map((l) => ({
    lsxId: l.lsxId,
    ds: l.buoc.map((b) => ({
      key: b.key,
      chung: chung.get(b.key) ?? null,
      nhom: chung.has(b.key) ? `g:${chung.get(b.key)}` : b.congDoanId != null ? `c:${b.congDoanId}` : `k:${b.key}`,
    })),
  }));
  const ra: HangCongDoan[] = [];
  for (;;) {
    const dau = hang.filter((h) => h.ds.length).map((h) => h.ds[0]);
    if (!dau.length) {
      // Bản tính thử có thể thêm bước mà lệnh đã lưu chưa có (bài cần tề giấy): vẫn là làm chung.
      // Bước chung không lệnh nào đã lưu thì thêm dòng, đứng trước bước chung kế sau nó.
      gop.forEach((g, k) => {
        if (ra.some((x) => x.chung === g.step_key)) return;
        const o: Record<number, string> = {};
        for (const t of g.thanh_vien) {
          if (t.lsx_id != null && hang.some((h) => h.lsxId === t.lsx_id)) o[t.lsx_id] = t.lsx_step_key;
        }
        if (!Object.keys(o).length) return;
        const sau = new Set(gop.slice(k + 1).map((v) => v.step_key));
        const i = ra.findIndex((x) => x.chung != null && sau.has(x.chung));
        ra.splice(i < 0 ? 0 : i, 0, { id: `g:${g.step_key}`, chung: g.step_key, o });
      });
      for (const x of ra) {
        for (const t of gop.find((g) => g.step_key === x.chung)?.thanh_vien ?? []) {
          if (t.lsx_id != null && hang.some((h) => h.lsxId === t.lsx_id)) x.o[t.lsx_id] ??= t.lsx_step_key;
        }
      }
      return ra;
    }
    // Lấy bước đầu hàng mà không lệnh nào còn phải làm việc khác trước nó.
    const chon = dau.find((d) => !hang.some((h) => h.ds.findIndex((x) => x.nhom === d.nhom) > 0)) ?? dau[0];
    const o: Record<number, string> = {};
    for (const h of hang) {
      if (h.ds[0]?.nhom === chon.nhom) o[h.lsxId] = h.ds.shift()!.key;
    }
    ra.push({ id: `${chon.nhom}#${ra.length}`, chung: chon.chung, o });
  }
}

/** Cấu trúc bước chung, để biết bản đang lưu có khác với bản đang hiện hay không. */
export function chuKyGop(gop: { thanh_vien: { lsx_step_key: string }[] }[]): string {
  return gop.map((g) => g.thanh_vien.map((t) => t.lsx_step_key).sort().join()).sort().join("|");
}

export interface KhoaBai {
  chu: string;
  /** Màn phải mở để gỡ khoá. */
  man: "xep-lich" | "ke-hoach-vat-tu";
  nut: string;
}

/** Vì sao trang bài chỉ đọc và phải làm gì tiếp. null = không khoá. */
export function khoaCuaBai(d: { trang_thai: string; giu_cho_bat: boolean }): KhoaBai | null {
  if (d.trang_thai === "da_phat_hanh") {
    return { chu: "Bài đã phát hành nên chỉ xem được. Muốn sửa thì thu hồi bài ở Xếp lịch trước.", man: "xep-lich", nut: "Mở Xếp lịch" };
  }
  if (d.trang_thai === "da_lap_ke_hoach") {
    return { chu: "Bài đã nằm trong kế hoạch nên chỉ xem được. Muốn sửa thì gỡ bài ở Xếp lịch trước.", man: "xep-lich", nut: "Mở Xếp lịch" };
  }
  if (d.giu_cho_bat) {
    return { chu: "Bài đang giữ hàng nên chỉ xem được. Muốn sửa thì mở Kế hoạch vật tư, xem theo Lệnh, bấm Nhả hàng ở dòng của bài này.", man: "ke-hoach-vat-tu", nut: "Mở Kế hoạch vật tư" };
  }
  return null;
}

/** Id của ô phải điền cho một mục thiếu. null = không phải một ô trên trang, phải hiện nguyên câu. */
export function oCuaThieu(t: BaiThieu): string | null {
  if (t.ma === "thieu_ups" && t.lsx_id != null) return `gb-con-${t.lsx_id}`;
  if (t.step_key) {
    const loai = t.ma.startsWith("thieu_bo_phan") ? "bp" : t.ma.startsWith("thieu_khuon") ? "kh" : "buoc";
    return `gb-${loai}-${t.step_key}`;
  }
  if (t.lsx_id != null) return null;
  if (t.ma === "thieu_giay") return "gb-giay";
  if (t.ma === "thieu_kho_in") return "gb-kho";
  return null;
}

export interface OXep { lsxId: number; con: number; w: number; h: number }
export interface ManhXep { lsxId: number; x: number; y: number; w: number; h: number }

/** Xếp minh hoạ các con lên tờ in: mỗi lệnh một dải, thử xoay và thử chồng dọc rồi chồng ngang.
 *  null = cách xếp đơn giản này không đặt hết được, trang chỉ hiện số con. */
export function xepTo(items: OXep[], W: number, H: number): ManhXep[] | null {
  const thu = (doc: boolean): ManhXep[] | null => {
    const A = doc ? W : H;
    const B = doc ? H : W;
    let vach = 0;
    const ra: ManhXep[] = [];
    for (const it of items) {
      let tot: { c: number; w: number; h: number; day: number } | null = null;
      for (const [w, h] of [[it.w, it.h], [it.h, it.w]]) {
        for (let c = 1; c <= it.con && c * w <= B; c++) {
          const day = Math.ceil(it.con / c) * h;
          if (!tot || day < tot.day - 0.01) tot = { c, w, h, day };
        }
      }
      if (!tot || vach + tot.day > A + 0.01) return null;
      for (let i = 0; i < it.con; i++) {
        const u = (i % tot.c) * tot.w;
        const v = vach + Math.floor(i / tot.c) * tot.h;
        ra.push(doc ? { lsxId: it.lsxId, x: v, y: u, w: tot.h, h: tot.w } : { lsxId: it.lsxId, x: u, y: v, w: tot.w, h: tot.h });
      }
      vach += tot.day;
    }
    return ra;
  };
  return thu(false) ?? thu(true);
}
