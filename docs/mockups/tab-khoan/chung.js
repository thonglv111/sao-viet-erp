/* Mockup tab Khoán: số liệu thật lấy từ sổ lương khoán T08/2026 (xem docs/superpowers/specs/2026-12-13-khoan-doi-chieu-so-t08.md),
   máy tính tiền thử và hàm vẽ nhỏ dùng chung ba phương án. Chỉ là mockup, không nối máy chủ. */

/* ---------------- số liệu ---------------- */
const CONG_DOAN = {
  in: {
    ten: "In", donVi: "tờ", to: ["Máy 2 màu", "Máy 4"],
    nguong: 3000, nhanVuot: "Phần vượt ngưỡng nhân tờ rớt", chuCD: "Giá bài",
    tuyChon: [
      { ma: "pantone", ten: "In mực Pantone", kieu: "tick" },
      { ma: "uv", ten: "Chạy mực UV", kieu: "tick" },
      { ma: "metaline", ten: "UV cán màng metaline", kieu: "tick" },
      { ma: "tu_tro", ten: "Tự trở", kieu: "tick" },
      { ma: "thay_kem", ten: "Số lần thay kẽm giữa lệnh", kieu: "so" },
    ],
    bacTheo: { kieu: "tick", cot: ["pantone", "uv"] },
    bac: [
      { ten: "A in CMYK", dk: { pantone: "khong", uv: "khong" }, cd: [150000, null], dg: [30, null] },
      { ten: "B in Pantone", dk: { pantone: "co", uv: "khong" }, cd: [225000, null], dg: [30, null] },
      { ten: "C in CMYK có UV", dk: { pantone: "khong", uv: "co" }, cd: [300000, null], dg: [60, null], gomUv: true },
      { ten: "D in Pantone có UV", dk: { pantone: "co", uv: "co" }, cd: [450000, null], dg: [40, null], gomUv: true },
    ],
    phuThu: [
      { ten: "Thay kẽm giữa lệnh", tc: "thay_kem", theo: "lan", gia: [100000, null] },
    ],
    heSo: [
      { ten: "Mực UV", tc: "uv", he: 2, nhan: "dong", boNeuGomUv: true },
      { ten: "UV cán màng metaline", tc: "metaline", he: 3, nhan: "dong" },
      { ten: "Tự trở, đếm số tờ hai lần", tc: "tu_tro", he: 2, nhan: "sl" },
    ],
    phatSinh: [
      { ten: "Xuống bài do lỗi máy hoặc bộ phận khác", cach: "Giá cố định", gia: [187500, null] },
    ],
    thu: { sl: 4000, v: { pantone: true, uv: true, metaline: false, tu_tro: false, thay_kem: 0 }, to: 0 },
  },
  be: {
    ten: "Bế", donVi: "tờ", to: ["Tổ bế A", "Tổ bế B"],
    nguong: 0, nhanVuot: "Số tờ nhân tờ rớt", chuCD: "Lên khuôn",
    trungKhuon: true,
    tuyChon: [
      { ma: "khuon_moi", ten: "Khuôn mới", kieu: "tick" },
      { ma: "trung_khuon", ten: "Trùng khuôn", kieu: "tick" },
      { ma: "so_lo", ten: "Số lỗ chọc", kieu: "so" },
      { ma: "be_noi", ten: "Bế nổi", kieu: "tick" },
    ],
    bacTheo: { kieu: "so", ten: "Loại khuôn", ma: "loai_khuon" },
    bac: [
      { ten: "Khuôn loại 1", tu: 1, den: 1, cd: [50000, null], dg: [40, null] },
      { ten: "Khuôn loại 2", tu: 2, den: 2, cd: [50000, null], dg: [60, null] },
      { ten: "Khuôn loại 3", tu: 3, den: 3, cd: [50000, null], dg: [80, null] },
      { ten: "Khuôn loại 4", tu: 4, den: 4, cd: [50000, null], dg: [100, null] },
    ],
    phuThu: [
      { ten: "Khuôn mới (hơn khuôn cũ)", tc: "khuon_moi", theo: "lan", gia: [30000, null], boKhiTrung: true },
      { ten: "Chọc lỗ từ 1 đến 6 lỗ", tc: "so_lo", tu: 1, den: 6, theo: "to", gia: [20, null] },
      { ten: "Chọc lỗ từ 7 lỗ", tc: "so_lo", tu: 7, den: null, theo: "to", gia: [50, null] },
      { ten: "Bế nổi", tc: "be_noi", theo: "to", gia: [20, null] },
    ],
    heSo: [],
    phatSinh: [],
    thu: { sl: 5000, v: { loai_khuon: 2, khuon_moi: true, trung_khuon: false, so_lo: 3, be_noi: false }, to: 0 },
  },
  dan: {
    ten: "Dán", donVi: "sản phẩm", to: ["Tổ dán A", "Tổ dán B"],
    nguong: 0, nhanVuot: "Số sản phẩm nhân đơn giá", chuCD: "Giá cố định",
    tuyChon: [
      { ma: "khong_canh", ten: "Không ăn tiền canh", kieu: "tick" },
      { ma: "so_lan_chay", ten: "Số lần chạy của lệnh", kieu: "so" },
    ],
    bacTheo: { kieu: "chon", ten: "Mã hàng dán", ma: "ma_dan" },
    bac: [
      { ten: "Mã 1", cd: [null, null], dg: [50, null] },
      { ten: "Mã 2", cd: [null, null], dg: [20, null] },
      { ten: "Mã 3", cd: [null, null], dg: [30, null] },
      { ten: "Mã 4", cd: [null, null], dg: [15, null] },
      { ten: "Mã 5", cd: [null, null], dg: [60, null] },
    ],
    phuThu: [],
    heSo: [],
    canh: { gia: [50000, null], tcKhong: "khong_canh", tcLan: "so_lan_chay" },
    phatSinh: [],
    thu: { sl: 12000, v: { ma_dan: 2, khong_canh: false, so_lan_chay: 2 }, to: 0 },
  },
};

/* ---------------- định dạng ---------------- */
const dinhDang = (n) => (n == null || n === "" ? "" : Math.round(n * 100) / 100).toString().replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const tien = (n) => `${dinhDang(Math.round(n))} đ`;
const ha = (s) => s.toLowerCase().replace(/\buv\b/g, "UV");
const doiSo = (s) => { const t = String(s).replace(/\./g, "").replace(",", ".").replace(/[^\d.]/g, ""); return t === "" ? null : Number(t); };

/* ---------------- máy tính tiền thử ---------------- */
function chonBac(cd, v) {
  const t = cd.bacTheo;
  if (t.kieu === "tick") return cd.bac.find((b) => t.cot.every((c) => (b.dk[c] === "co") === !!v[c])) || null;
  if (t.kieu === "so") return cd.bac.find((b) => v[t.ma] >= b.tu && v[t.ma] <= b.den) || null;
  return cd.bac[v[t.ma]] || null;
}
function trungDK(p, v) {
  const x = v[p.tc];
  if (p.tu !== undefined) return x >= p.tu && (p.den == null || x <= p.den);
  return typeof x === "number" ? x > 0 : !!x;
}
function tinhTien(cd, thu) {
  const v = thu.v, t = thu.to, buoc = [];
  const bac = chonBac(cd, thu.vBac || v);
  const heSL = cd.heSo.filter((h) => h.nhan === "sl" && v[h.tc]).reduce((a, h) => a * h.he, 1);
  const sl = thu.sl * heSL;
  if (heSL > 1) buoc.push({ nhan: `Số tờ tính lại`, ct: `${dinhDang(thu.sl)} nhân ${heSL}`, tien: null, kq: `${dinhDang(sl)} ${cd.donVi}` });
  if (!bac) return { buoc: [{ nhan: "Chưa khớp bậc nào", ct: "Kiểm lại thông số chọn", tien: 0, mo: true }], tong: 0, bac: null };
  const gia = bac.cd[t], dg = bac.dg[t];
  const trung = cd.trungKhuon && v.trung_khuon;
  let cdTien = trung ? 0 : gia || 0;
  if (gia != null || cd.chuCD === "Lên khuôn") buoc.push({ nhan: cd.chuCD, ct: trung ? "Trùng khuôn nên bỏ" : bac.ten, tien: cdTien, mo: !cdTien });
  const vuot = Math.max(0, sl - cd.nguong);
  const tienVuot = vuot * (dg || 0);
  buoc.push({ nhan: cd.nhanVuot0 || (cd.nguong ? "Phần vượt ngưỡng" : "Số lượng nhân đơn giá"), ct: cd.nguong ? `${dinhDang(vuot)} sau ngưỡng ${dinhDang(cd.nguong)}, nhân ${dg == null ? "chưa có giá" : dinhDang(dg) + " đ"}` : `${dinhDang(sl)} nhân ${dg == null ? "chưa có giá" : dinhDang(dg) + " đ"}`, tien: tienVuot });
  let tong = cdTien + tienVuot;
  for (const p of cd.phuThu) {
    if (!trungDK(p, v)) continue;
    if (p.boKhiTrung && trung) { buoc.push({ nhan: p.ten, ct: "Trùng khuôn nên bỏ", tien: 0, mo: true }); continue; }
    const g = p.gia[t] || 0;
    const so = typeof v[p.tc] === "number" && p.tu === undefined ? v[p.tc] : 1;
    const n = p.theo === "to" ? thu.sl * so : so;
    const x = g * n;
    tong += x;
    buoc.push({ nhan: `Phụ thu ${p.ten.toLowerCase()}`, ct: `${dinhDang(g)} đ nhân ${dinhDang(n)} ${p.theo === "to" ? cd.donVi : "lần"}`, tien: x });
  }
  const nhan = cd.heSo.filter((h) => h.nhan === "dong" && v[h.tc]);
  let he = 1;
  for (const h of nhan) {
    if (h.boNeuGomUv && bac.gomUv) { buoc.push({ nhan: `Hệ số ${ha(h.ten)}`, ct: "Giá bậc đã gồm UV nên không nhân thêm", tien: null, mo: true }); continue; }
    he *= h.he; buoc.push({ nhan: `Hệ số ${ha(h.ten)}`, ct: `nhân ${h.he} cả dòng`, tien: null, kq: `× ${h.he}` });
  }
  tong *= he;
  if (cd.canh) {
    const c = cd.canh, g = c.gia[t] || 0, lan = Math.max(1, v[c.tcLan] || 1);
    if (v[c.tcKhong]) buoc.push({ nhan: "Tiền canh máy", ct: "Tick không canh", tien: 0, mo: true });
    else { const x = g / lan; tong += x; buoc.push({ nhan: "Tiền canh máy", ct: `${dinhDang(g)} đ chia ${lan} lần chạy`, tien: x }); }
  }
  return { buoc, tong, bac };
}

/* ---------------- công thức tự sinh (chỉ đọc) ---------------- */
function congThucTuSinh(cd) {
  const slHe = cd.heSo.find((h) => h.nhan === "sl");
  const sl = slHe ? `sl_ghi * (1 + ${slHe.tc})` : "sl_ghi";
  const dau = cd.trungKhuon ? "gia_co_dinh * (1 - trung_khuon)" : cd.bac.some((b) => b.cd[0] != null) ? "gia_co_dinh" : "";
  const vuot = cd.nguong ? `max(0, ${sl} - ${cd.nguong}) * don_gia_khoan` : `${sl} * don_gia_khoan`;
  const pt = cd.phuThu.map((p) => {
    const ma = "phu_thu_" + p.tc + (p.tu !== undefined ? `_${p.tu}` : "");
    const kh = p.tu !== undefined ? `if(${p.tc} >= ${p.tu}${p.den == null ? "" : ` and ${p.tc} <= ${p.den}`}, 1, 0)` : p.tc;
    const nhan = p.theo === "to" ? ` * sl_ghi` : "";
    const trung = p.boKhiTrung ? " * (1 - trung_khuon)" : "";
    return `${ma} * ${kh}${nhan}${trung}`;
  });
  let ct = [dau, vuot, ...pt].filter(Boolean).join(" + ");
  const hs = cd.heSo.filter((h) => h.nhan === "dong");
  if (hs.length) {
    const xay = (i) => {
      if (i >= hs.length) return "1";
      const h = hs[i];
      const trong = h.boNeuGomUv ? `if(gia_gom_uv > 0, 1, ${h.he})` : String(h.he);
      return `if(${h.tc} > 0, ${trong}, ${xay(i + 1)})`;
    };
    // thứ tự ưu tiên: metaline trước UV
    const thu = [...hs].sort((a, b) => b.he - a.he);
    const xay2 = (i) => (i >= thu.length ? "1" : `if(${thu[i].tc} > 0, ${thu[i].boNeuGomUv ? `if(gia_gom_uv > 0, 1, ${thu[i].he})` : thu[i].he}, ${xay2(i + 1)})`);
    ct = `(${ct}) * ${xay2(0)}`;
  }
  if (cd.canh) ct += ` + (1 - ${cd.canh.tcKhong}) * gia_co_dinh / max(1, ${cd.canh.tcLan})`;
  return ct;
}

/* ---------------- hàm vẽ nhỏ ---------------- */
function h(tag, attrs, ...con) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "html") e.innerHTML = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of con.flat(Infinity)) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(c));
  return e;
}
const nghe = [];            // hàm chạy lại mỗi khi số liệu đổi (kết quả thử, công thức)
const baoDoi = () => nghe.forEach((f) => f());

/** Ô số tiền hoặc số thường, gắn thẳng vào mảng/đối tượng. */
function oSo(obj, khoa, { hau = "đ", nhan = "", rong = false } = {}) {
  const i = h("input", { class: "tk-o", type: "text", inputmode: "decimal", "aria-label": nhan, value: dinhDang(obj[khoa]) });
  i.addEventListener("input", () => { obj[khoa] = doiSo(i.value); baoDoi(); });
  i.addEventListener("blur", () => { i.value = dinhDang(obj[khoa]); });
  return h("span", { class: "tk-tien", "data-hau": hau }, i);
}
function oTick(obj, khoa, nhan, onDoi) {
  const i = h("input", { type: "checkbox", checked: !!obj[khoa] });
  i.addEventListener("change", () => { obj[khoa] = i.checked; if (onDoi) onDoi(); baoDoi(); });
  return h("label", { class: "tk-tick" }, i, nhan ? h("span", null, nhan) : null);
}
function oChon(obj, khoa, lua, onDoi) {
  const s = h("select", { class: "tk-o" }, lua.map(([gt, ten]) => h("option", { value: gt, selected: String(obj[khoa]) === String(gt) }, ten)));
  s.addEventListener("change", () => { obj[khoa] = s.value; if (onDoi) onDoi(); baoDoi(); });
  return s;
}
const nhanDK = (b, cd) => cd.bacTheo.kieu === "tick" ? cd.bacTheo.cot.map((c) => ({ co: "có ", khong: "không " }[b.dk[c]] + cd.tuyChon.find((t) => t.ma === c).ten.toLowerCase().replace("in mực ", "").replace("chạy mực ", "").replace("uv","UV"))) : [];

/** Khối "Thử với số liệu mẫu": ô nhập + bảng bước ra tiền. Dùng chung, bố cục ngoài do từng phương án quyết. */
function veThu(cd, { gon = false } = {}) {
  const thu = cd.thu;
  const goc = h("div", { class: "tk-thu" });
  const luoi = h("div", { class: "tk-thu__luoi" });
  const ra = h("div");
  const o = (nhan, el) => h("div", { class: "tk-thu__o" }, h("label", null, nhan), el);
  luoi.append(o("Tổ ghi", oChon(thu, "to", cd.to.map((t, i) => [i, t]), () => { thu.to = Number(thu.to); })));
  luoi.append(o(`Sản lượng ghi (${cd.donVi})`, (() => { const e = oSo(thu, "sl", { hau: cd.donVi === "tờ" ? "tờ" : "sp" }); return e; })()));
  const t = cd.bacTheo;
  if (t.kieu === "so") luoi.append(o(t.ten, oSo(thu.v, t.ma, { hau: "" })));
  if (t.kieu === "chon") luoi.append(o(t.ten, oChon(thu.v, t.ma, cd.bac.map((b, i) => [i, b.ten]), () => { thu.v[t.ma] = Number(thu.v[t.ma]); })));
  for (const tc of cd.tuyChon) {
    if (tc.ma === t.ma) continue;
    luoi.append(o(tc.ten, tc.kieu === "tick" ? oTick(thu.v, tc.ma, "Có") : oSo(thu.v, tc.ma, { hau: "" })));
  }
  const ve = () => {
    const r = tinhTien(cd, { ...thu, to: Number(thu.to) });
    ra.replaceChildren(
      h("table", { class: "tk-buoc" }, h("tbody", null,
        r.buoc.map((b) => h("tr", { class: b.mo ? "mo" : "" },
          h("td", null, b.nhan, b.ct ? h("small", null, b.ct) : null),
          h("td", null, b.tien != null ? tien(b.tien) : b.kq || "")))),
        h("tbody", null, h("tr", { class: "cuoi" }, h("td", null, "Tiền của lần ghi này"), h("td", { class: "tk-thu__ra-so" }, tien(r.tong)))))
    );
  };
  nghe.push(ve); ve();
  goc.append(luoi, ra);
  return goc;
}

/** Hộp công thức tự sinh + lối thoát công thức tay. */
function veCongThuc(cd) {
  const st = { tay: false };
  const hop = h("div", { class: "tk-ct" });
  const ctay = h("div", { class: "tk-tay", hidden: true },
    h("textarea", { "aria-label": "Công thức tự viết", placeholder: "Gõ công thức, ví dụ: gia_co_dinh + max(0, sl_ghi - 3000) * don_gia_khoan" }),
    h("div", { class: "tk-nhac" }, "Đang dùng công thức tự viết: bậc giá, phụ thu, hệ số ở trên thôi tác dụng."));
  const nut = h("button", { type: "button", class: "tk-btn tk-btn--nho" }, "Tự viết công thức");
  const ve = () => { hop.textContent = congThucTuSinh(cd); };
  nghe.push(ve); ve();
  nut.addEventListener("click", () => {
    st.tay = !st.tay;
    ctay.hidden = !st.tay; hop.classList.toggle("tk-ct--tat", st.tay);
    nut.textContent = st.tay ? "Quay lại các khối điền số" : "Tự viết công thức";
    document.body.classList.toggle("tk-che-do-tay", st.tay);
  });
  return { hop, nut, ctay };
}

/** Dải thứ tự máy ráp ra tiền: học từ Odoo, nói rõ cái nào áp trước. */
function veThuTu(cd) {
  const b = [cd.nguong ? "Giá gốc cộng phần vượt ngưỡng" : "Giá gốc theo số lượng"];
  if (cd.phuThu.length) b.push("Cộng phụ thu");
  if (cd.heSo.some((x) => x.nhan === "dong")) b.push("Nhân hệ số cả dòng");
  if (cd.canh) b.push("Cộng tiền canh");
  return h("div", { class: "tk-thutu" }, h("span", null, "Máy ráp theo thứ tự"),
    b.flatMap((x, i) => [i ? h("span", { class: "tk-thutu__mui" }, "›") : null, h("span", { class: "tk-thutu__buoc" }, `${i + 1}. ${x}`)]));
}

/** Chuyển công đoạn: đổi hash rồi nạp lại trang để khỏi giữ trạng thái cũ. */
function cdHienTai() { return CONG_DOAN[(location.hash || "#in").slice(1)] || CONG_DOAN.in; }
function veChonCD(ten) {
  const hien = (location.hash || "#in").slice(1);
  const seg = h("div", { class: "tk-seg", role: "group", "aria-label": "Công đoạn" },
    Object.entries(CONG_DOAN).map(([k, c]) => h("button", { type: "button", class: k === hien ? "is-on" : "", onclick: () => { location.hash = k; location.reload(); } }, c.ten)));
  return h("div", { class: "tk-chon__nhom" }, h("span", { class: "tk-chon__nhan" }, "Công đoạn"), seg);
}
function veKhungDau(cd, phuongAn) {
  return [
    h("div", { class: "tk-dau" },
      h("div", null, h("div", { class: "tk-dau__ten" }, `Công đoạn ${cd.ten}`), h("div", { class: "tk-dau__phu" }, `Mockup tab Khoán, phương án ${phuongAn}`)),
      h("button", { type: "button", class: "tk-btn tk-btn--chinh" }, "Lưu")),
    h("div", { class: "tk-tabs", role: "tablist" }, ["Thông tin", "Quy trình", "Khoán"].map((t) => h("button", { type: "button", role: "tab", class: "tk-tab" + (t === "Khoán" ? " is-on" : "") }, t))),
  ];
}
