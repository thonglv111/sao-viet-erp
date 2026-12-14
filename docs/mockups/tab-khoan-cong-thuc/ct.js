/* Mockup tab Khoán hướng "giữ ô công thức + chip". Số liệu thật từ sổ T08/2026. Chỉ là mockup, không nối máy chủ.
   Ô công thức vẽ giống bản đang chạy (chip, dải toán tử, Trực quan hoặc Dạng chữ); mockup chỉ vẽ kỹ phần THÊM hoặc ĐỔI. */

/* ---------------- chip ---------------- */
const NHOM = {
  lan: { ten: "Từ lần ghi", cls: "la" },
  lenh: { ten: "Từ lệnh", cls: "xanh" },
  tc: { ten: "Tuỳ chọn tự khai", cls: "tim" },
  gia: { ten: "Giá của tổ hoặc bậc", cls: "vang" },
};
const CHIPS = [
  { ma: "sl_ghi", ten: "SL ghi", nhom: "lan", goi: "Số lượng thợ ghi ở lần này." },
  { ma: "so_lan_chay", ten: "Số lần chạy", nhom: "lan", goi: "Số lần ghi sản lượng của lệnh, thợ hoặc kế toán gõ.", loai: "so" },
  { ma: "chay_tiep", ten: "Chạy tiếp", nhom: "lan", goi: "1 nếu lần ghi là chạy tiếp một lệnh đang dở.", loai: "tick" },
  { ma: "dai_in", ten: "Dài tờ in", nhom: "lenh", goi: "Chiều dài tờ in, đơn vị mm." },
  { ma: "rong_in", ten: "Rộng tờ in", nhom: "lenh", goi: "Chiều rộng tờ in, đơn vị mm." },
  { ma: "so_mau_in", ten: "Số màu in", nhom: "lenh", goi: "Số kẽm của lệnh, như bên Tính giá." },
  { ma: "dinh_luong", ten: "Định lượng giấy", nhom: "lenh", goi: "Gam trên mét vuông của giấy trong lệnh." },
  { ma: "trung_khuon", ten: "Trùng khuôn", nhom: "lenh", goi: "1 nếu lệnh dùng lại khuôn đã có.", loai: "tick" },
  { ma: "muc_uv", ten: "Mực UV", nhom: "lenh", goi: "1 nếu lệnh chạy mực UV.", loai: "tick" },
  { ma: "tu_tro", ten: "Tự trở", nhom: "lenh", goi: "1 nếu tờ in hai mặt bằng cách tự trở.", loai: "tick" },
  { ma: "gia_gom_uv", ten: "Giá đã gồm UV", nhom: "lenh", goi: "1 nếu giá của bậc đang ăn đã tính sẵn UV." },
  { ma: "metaline", ten: "UV cán metaline", nhom: "tc", goi: "Thợ tick khi tờ in mực UV có cán màng metaline.", loai: "tick" },
  { ma: "so_lo", ten: "Số lỗ chọc", nhom: "tc", goi: "Thợ gõ số lỗ chọc trên mỗi tờ.", loai: "so" },
  { ma: "be_noi", ten: "Bế nổi", nhom: "tc", goi: "Thợ tick khi bế nổi chung với bế đứt.", loai: "tick" },
  { ma: "khuon_moi", ten: "Khuôn mới", nhom: "tc", goi: "Thợ tick khi phải làm khuôn mới.", loai: "tick" },
  { ma: "khong_canh", ten: "Không ăn canh", nhom: "tc", goi: "Thợ tick khi nhóm không ăn tiền canh.", loai: "tick" },
  { ma: "gia_co_dinh", ten: "Giá cố định", nhom: "gia", goi: "Giá cố định của bậc và tổ đang ghi." },
  { ma: "don_gia_khoan", ten: "Đơn giá khoán", nhom: "gia", goi: "Đơn giá của bậc và tổ đang ghi, nhân với số lượng." },
];
const chipTheoMa = (ma) => CHIPS.find((c) => c.ma === ma);
const HAM = ["max", "min", "round", "ceil", "floor", "if", "abs"];

/* ---------------- công đoạn ---------------- */
const CD = {
  in: {
    ten: "Bài in", donVi: "tờ", to: "Máy in 2 màu",
    bacTen: "Bậc giá", bac: [
      { ten: "A in CMYK", gcd: 150000, dg: 30 }, { ten: "B in Pantone", gcd: 225000, dg: 30 },
      { ten: "C in CMYK có UV", gcd: 300000, dg: 60, gom: 1 }, { ten: "D in Pantone có UV", gcd: 450000, dg: 40, gom: 1 },
    ],
    thu: { sl: 4000, bac: 3, v: { muc_uv: 1, metaline: 0, tu_tro: 0 } },
    tick: ["muc_uv", "metaline", "tu_tro"], so: [],
    tuyChonTuKhai: ["metaline"],
    truoc: "(gia_co_dinh + max(0, sl_ghi * (1 + tu_tro) - 3000) * don_gia_khoan) * if(metaline > 0, 3, if(muc_uv > 0, if(gia_gom_uv > 0, 1, 2), 1))",
    sau: "(gia_co_dinh + max(0, sl_ghi * tu_tro - 3000) * don_gia_khoan) * max(metaline, muc_uv)",
    B: {
      metaline: { kieu: "tick", co: 3, khong: 1 },
      muc_uv: { kieu: "tick", co: 2, khong: 1, boQuaGom: true },
      tu_tro: { kieu: "tick", co: 2, khong: 1 },
    },
    doc: "Giá cố định của bậc, cộng phần số tờ vượt 3.000 nhân đơn giá khoán. Tự trở thì đếm số tờ hai lần. Cả khoản đó nhân 3 nếu có metaline, hoặc nhân 2 nếu chạy mực UV mà giá bậc chưa gồm UV.",
  },
  be: {
    ten: "Bế", donVi: "tờ", to: "Tổ bế A",
    bacTen: "Loại khuôn", bac: [
      { ten: "Khuôn loại 1", gcd: 50000, dg: 40 }, { ten: "Khuôn loại 2", gcd: 50000, dg: 60 },
      { ten: "Khuôn loại 3", gcd: 50000, dg: 80 }, { ten: "Khuôn loại 4", gcd: 50000, dg: 100 },
    ],
    thu: { sl: 5000, bac: 1, v: { trung_khuon: 0, khuon_moi: 1, be_noi: 0, so_lo: 3 } },
    tick: ["trung_khuon", "khuon_moi", "be_noi"], so: ["so_lo"],
    tuyChonTuKhai: ["khuon_moi", "so_lo", "be_noi"],
    truoc: "(gia_co_dinh + khuon_moi * 30000) * (1 - trung_khuon) + sl_ghi * (don_gia_khoan + if(so_lo >= 7, 50, if(so_lo >= 1, 20, 0)) + be_noi * 20)",
    sau: "(gia_co_dinh + khuon_moi) * (1 - trung_khuon) + sl_ghi * (don_gia_khoan + so_lo + be_noi)",
    B: {
      khuon_moi: { kieu: "tick", co: 30000, khong: 0 },
      be_noi: { kieu: "tick", co: 20, khong: 0 },
      so_lo: { kieu: "bang", hang: [{ tu: 1, den: 6, ra: 20 }, { tu: 7, den: null, ra: 50 }] },
    },
    doc: "Giá lên khuôn cũ, cộng 30.000 nếu là khuôn mới, bỏ hết nếu trùng khuôn. Cộng số tờ nhân tổng của đơn giá khoán, phụ thu chọc lỗ (1 đến 6 lỗ cộng 20, từ 7 lỗ cộng 50) và bế nổi cộng 20.",
  },
  dan: {
    ten: "Dán", donVi: "sản phẩm", to: "Tổ dán A",
    bacTen: "Mã hàng dán", bac: [
      { ten: "Mã 1", gcd: 50000, dg: 50 }, { ten: "Mã 2", gcd: 50000, dg: 20 }, { ten: "Mã 3", gcd: 50000, dg: 30 },
      { ten: "Mã 4", gcd: 50000, dg: 15 }, { ten: "Mã 5", gcd: 50000, dg: 60 },
    ],
    thu: { sl: 12000, bac: 2, v: { khong_canh: 0, so_lan_chay: 2 } },
    tick: ["khong_canh"], so: ["so_lan_chay"],
    tuyChonTuKhai: ["khong_canh"],
    truoc: "sl_ghi * don_gia_khoan + (1 - khong_canh) * gia_co_dinh / max(1, so_lan_chay)",
    sau: "sl_ghi * don_gia_khoan + khong_canh * gia_co_dinh / max(1, so_lan_chay)",
    B: { khong_canh: { kieu: "tick", co: 0, khong: 1 } },
    doc: "Số sản phẩm nhân đơn giá khoán, cộng tiền canh máy 50.000 chia cho số lần chạy của lệnh. Thợ tick không ăn canh thì bỏ khoản canh.",
  },
};

/* ---------------- định dạng ---------------- */
const dinhDang = (n) => (n == null || n === "" ? "" : String(Math.round(n * 100) / 100)).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const tien = (n) => `${dinhDang(Math.round(n))} đ`;
const doiSo = (s) => { const t = String(s).replace(/\./g, "").replace(",", ".").replace(/[^\d.]/g, ""); return t === "" ? 0 : Number(t); };
const cdHienTai = () => CD[(location.hash || "#in").slice(1)] || CD.in;
const cdKhoa = () => ((location.hash || "#in").slice(1) in CD ? (location.hash || "#in").slice(1) : "in");

/* ---------------- đánh giá công thức ---------------- */
function giaTriChip(ma, cd, st, che) {
  const bac = cd.bac[st.bac];
  const v = st.v;
  if (ma === "sl_ghi") return st.sl;
  if (ma === "gia_co_dinh") return bac.gcd;
  if (ma === "don_gia_khoan") return bac.dg;
  if (ma === "gia_gom_uv") return bac.gom ? 1 : 0;
  if (ma === "dai_in") return 790;
  if (ma === "rong_in") return 1090;
  if (ma === "so_lan_chay") return v.so_lan_chay ?? 1;
  const ov = che === "B" ? cd.B[ma] : null;
  const x = v[ma] ?? 0;
  if (!ov) return x;
  if (ov.kieu === "tick") { if (ov.boQuaGom && bac.gom) return 1; return x ? ov.co : ov.khong; }
  if (ov.kieu === "bang") { const h = ov.hang.find((r) => x >= r.tu && (r.den == null || x <= r.den)); return h ? h.ra : 0; }
  return x;
}
function tinhCongThuc(f, cd, st, che) {
  const ten = CHIPS.map((c) => c.ma);
  const gt = ten.map((m) => giaTriChip(m, cd, st, che));
  const js = f.replace(/\bif\s*\(/g, "si(").replace(/\band\b/g, "&&").replace(/\bor\b/g, "||");
  try {
    const fn = new Function(...ten, "si", "max", "min", "round", "ceil", "floor", "abs", `return (${js});`);
    const r = fn(...gt, (c, a, b) => (c ? a : b), Math.max, Math.min, Math.round, Math.ceil, Math.floor, Math.abs);
    return Number.isFinite(r) ? r : null;
  } catch { return null; }
}
const maTrongCT = (f) => [...new Set((f.match(/[A-Za-z_][A-Za-z0-9_]*/g) || []).filter((m) => !HAM.includes(m)))];

/* ---------------- vẽ ---------------- */
function h(tag, attrs, ...con) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of con.flat(Infinity)) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(c));
  return e;
}
const nghe = [];
const baoDoi = () => nghe.forEach((f) => f());

/** Chữ công thức thành dãy chip, giống ô Trực quan đang chạy (chip biến, dấu, số, hàm). */
function veChip(f, { nho = false } = {}) {
  const goc = h("div", { class: "ct-chips" + (nho ? " ct-chips--nho" : "") });
  const dau = { "*": "×", "/": "÷", "-": "−" };
  for (const t of f.match(/>=|<=|==|!=|[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?|[()+\-*\/,<>]/g) || []) {
    if (/^[A-Za-z_]/.test(t)) {
      if (HAM.includes(t)) goc.append(h("span", { class: "ct-ham" }, t));
      else { const c = chipTheoMa(t); goc.append(h("span", { class: "ct-chip ct-chip--" + (c ? NHOM[c.nhom].cls : "loi"), title: c ? `${c.ten} (mã ${t})` : `Biến "${t}" chưa hỗ trợ` }, c ? c.ten : t)); }
    } else if (/^\d/.test(t)) goc.append(h("span", { class: "ct-so" }, dinhDang(Number(t))));
    else goc.append(h("span", { class: "ct-dau" }, dau[t] || t));
  }
  return goc;
}

/** Ô công thức giống bản đang chạy. `st.f` là chuỗi công thức; `chen(ma)` do chỗ gọi nối với bảng chip. */
function veOCongThuc(st, { tieuDe = "Công thức khoán", ghiChu = null } = {}) {
  const goc = h("div", { class: "ct-o" });
  const thanChu = h("div", { class: "ct-o__than" });
  const ta = h("textarea", { class: "ct-o__chu", "aria-label": "Công thức dạng chữ", rows: 3 });
  let che = "chip";
  const ve = () => {
    ta.value = st.f;
    thanChu.replaceChildren(che === "chip" ? veChip(st.f) : ta);
    nut1.classList.toggle("is-on", che === "chip"); nut2.classList.toggle("is-on", che === "chu");
    dem.textContent = `${st.f.length} ký tự`;
  };
  ta.addEventListener("input", () => { st.f = ta.value; baoDoi(); dem.textContent = `${st.f.length} ký tự`; });
  const nut1 = h("button", { type: "button", class: "ct-seg-b", onclick: () => { che = "chip"; ve(); } }, "Trực quan");
  const nut2 = h("button", { type: "button", class: "ct-seg-b", onclick: () => { che = "chu"; ve(); } }, "Dạng chữ");
  const dem = h("span", { class: "ct-o__dem" });
  const toanTu = ["+", "−", "×", "÷", "(", ")", ">", "<", ">=", "<=", "==", "!=", "max", "min", "round", "ceil", "floor", "if"];
  const chuoi = { "−": " - ", "×": " * ", "÷": " / ", "+": " + ", ">": " > ", "<": " < ", ">=": " >= ", "<=": " <= ", "==": " == ", "!=": " != ", "(": "(", ")": ")" };
  goc.append(
    h("div", { class: "ct-o__dau" }, h("span", { class: "ct-o__ten" }, tieuDe), dem, h("span", { class: "ct-o__phai" },
      h("span", { class: "ct-seg" }, nut1, nut2), h("button", { type: "button", class: "tk-btn tk-btn--nho" }, "Sao chép"), h("button", { type: "button", class: "tk-btn tk-btn--nho" }, "Cú pháp"))),
    h("div", { class: "ct-o__tt" }, h("span", { class: "tk-chon__nhan" }, "Chèn toán tử"), toanTu.map((t) => h("button", { type: "button", class: "ct-tt", onclick: () => { st.f += chuoi[t] || (t === "if" || ["max", "min", "round", "ceil", "floor"].includes(t) ? `${t}(` : t); ve(); baoDoi(); } }, t))),
    thanChu, ...(ghiChu ? [ghiChu] : []));
  st.chen = (ma) => { st.f += (/[\w)]$/.test(st.f.trim()) && !/[(+\-*\/,]\s*$/.test(st.f) ? " " : "") + ma; ve(); baoDoi(); };
  st.thayCT = (f) => { st.f = f; ve(); baoDoi(); };
  ve();
  return goc;
}

/** Ô thử với số liệu mẫu: điền giá trị cho các chip đang dùng, thấy ra tiền. */
function veThu(cd, st, che, { chiTiet = false } = {}) {
  const t = cd.thu;
  const goc = h("div", { class: "ct-thu" });
  const luoi = h("div", { class: "ct-thu__luoi" });
  const ra = h("div", { class: "ct-thu__ra" });
  const o = (nhan, el) => h("div", { class: "ct-thu__o" }, h("label", null, nhan), el);
  const chon = h("select", { class: "tk-o tk-o--chu", "aria-label": cd.bacTen }, cd.bac.map((b, i) => h("option", { value: i, selected: i === t.bac }, b.ten)));
  chon.addEventListener("change", () => { t.bac = Number(chon.value); baoDoi(); });
  luoi.append(o(`${cd.bacTen} của lệnh`, chon));
  const soIn = (obj, k, hau) => { const i = h("input", { class: "tk-o", type: "text", inputmode: "decimal", value: dinhDang(obj[k]) }); i.addEventListener("input", () => { obj[k] = doiSo(i.value); baoDoi(); }); i.addEventListener("blur", () => { i.value = dinhDang(obj[k]); }); return h("span", { class: "tk-tien", "data-hau": hau }, i); };
  luoi.append(o(`Số lượng ghi (${cd.donVi})`, soIn(t, "sl", cd.donVi === "tờ" ? "tờ" : "sp")));
  for (const ma of cd.so) luoi.append(o(chipTheoMa(ma).ten, soIn(t.v, ma, "")));
  for (const ma of cd.tick) { const i = h("input", { type: "checkbox", checked: !!t.v[ma] }); i.addEventListener("change", () => { t.v[ma] = i.checked ? 1 : 0; baoDoi(); }); luoi.append(o(chipTheoMa(ma).ten, h("label", { class: "tk-tick" }, i, h("span", null, "Có")))); }
  const ve = () => {
    const r = tinhCongThuc(st.f, cd, t, che);
    const dung = maTrongCT(st.f);
    const bang = chiTiet ? h("table", { class: "ct-gt" }, h("thead", null, h("tr", null, h("th", null, "Chip đang dùng"), h("th", { class: "so" }, "Giá trị lúc này"))),
      h("tbody", null, dung.map((m) => { const c = chipTheoMa(m); const v = giaTriChip(m, cd, t, che); return h("tr", null, h("td", null, h("span", { class: "ct-chip ct-chip--" + (c ? NHOM[c.nhom].cls : "loi") }, c ? c.ten : m)), h("td", { class: "so" }, ["gia_co_dinh", "don_gia_khoan"].includes(m) || (che === "B" && cd.B[m] && cd.B[m].kieu !== "tick" && m !== "so_lo") ? dinhDang(v) : dinhDang(v))); }))) : null;
    ra.replaceChildren(
      h("div", { class: "ct-thu__tien" }, h("span", { class: "tk-phu" }, "Lần ghi này ra"), h("span", { class: "ct-thu__so" }, r == null ? "Công thức chưa chạy được" : tien(r))),
      ...(bang ? [bang] : []));
  };
  nghe.push(ve); ve();
  goc.append(luoi, ra);
  return goc;
}

/** Bảng chip theo nhóm, có tìm kiếm, giải thích một dòng, bấm là chèn. */
function veBangChip(st, cd, { nhomLai = true } = {}) {
  const goc = h("div", { class: "ct-bc" });
  const tim = h("input", { class: "tk-o tk-o--chu", placeholder: "Tìm chip theo tên", "aria-label": "Tìm chip" });
  const than = h("div", { class: "ct-bc__than" });
  const ve = () => {
    const q = tim.value.trim().toLowerCase();
    const dung = new Set(maTrongCT(st.f));
    than.replaceChildren(...Object.entries(NHOM).map(([k, n]) => {
      const ds = CHIPS.filter((c) => c.nhom === k && (!q || c.ten.toLowerCase().includes(q) || c.ma.includes(q)));
      if (!ds.length) return null;
      return h("div", { class: "ct-bc__nhom" }, h("div", { class: "ct-bc__ten" }, n.ten),
        ds.map((c) => h("button", { type: "button", class: "ct-bc__dong", onclick: () => st.chen(c.ma) },
          h("span", { class: "ct-chip ct-chip--" + n.cls }, c.ten), h("span", { class: "ct-bc__goi" }, c.goi), dung.has(c.ma) ? h("span", { class: "tk-the tk-the--la" }, "đang dùng") : null)));
    }).filter(Boolean));
  };
  tim.addEventListener("input", ve);
  nghe.push(ve); ve();
  goc.append(tim, than);
  return goc;
}

/** Khung drawer giả: đầu, tab, chân có một nút Lưu. */
function veKhung(cd, ten, ...than) {
  const hien = cdKhoa();
  const chon = h("div", { class: "ct-chon" }, h("span", { class: "tk-chon__nhan" }, "Công đoạn trong mockup"),
    h("div", { class: "tk-seg" }, Object.entries(CD).map(([k, c]) => h("button", { type: "button", class: k === hien ? "is-on" : "", onclick: () => { location.hash = k; location.reload(); } }, c.ten))));
  return h("div", { class: "ct-trang" }, chon, h("div", { class: "ct-drawer" },
    h("div", { class: "ct-drawer__dau" }, h("div", null, h("div", { class: "ct-drawer__nho" }, "Chỉnh sửa"), h("div", { class: "ct-drawer__ten" }, cd.ten)), h("span", { class: "tk-phu" }, ten)),
    h("div", { class: "tk-tabs", style: "margin:0 var(--sp-6)" }, ["Thông tin", "Khoán", "Công thức tính giá", "Nhật ký"].map((t) => h("button", { type: "button", class: "tk-tab" + (t === "Khoán" ? " is-on" : "") }, t))),
    h("div", { class: "ct-drawer__than" }, ...than),
    h("div", { class: "ct-drawer__chan" }, h("button", { type: "button", class: "tk-btn" }, "Hủy"), h("button", { type: "button", class: "tk-btn tk-btn--chinh" }, "Lưu thay đổi"))));
}

/** Ba khối giữ nguyên của tab Khoán, chỉ nhắc một dòng để mockup khỏi vẽ lại. */
function veGiuNguyen(cd) {
  return h("div", { class: "ct-giu" }, h("span", { class: "tk-phu" }, "Giữ nguyên như hiện nay"),
    ["Đơn giá", `${cd.bacTen} khai theo tổ`, "Giá theo tổ"].map((x) => h("span", { class: "tk-the" }, x)),
    h("span", { class: "tk-phu" }, `${cd.to} đang ăn ${cd.bac.length} bậc`));
}
function veKhoi(ten, goi, than) {
  return h("section", { class: "ct-khoi" }, h("div", { class: "ct-khoi__dau" }, h("span", { class: "ct-khoi__ten" }, ten), goi ? h("span", { class: "tk-phu" }, goi) : null), h("div", { class: "ct-khoi__than" }, than));
}
const soKyTu = (f) => f.length;

/** Bảng chip phẳng như bản đang chạy: một dải chip, bấm để chèn. */
function veChipPhang(st) {
  return h("div", { class: "ct-bc__tam" }, CHIPS.map((c) => h("button", { type: "button", title: `${c.ten} (mã ${c.ma})`, onclick: () => st.chen(c.ma) }, h("span", { class: "ct-chip ct-chip--" + NHOM[c.nhom].cls }, c.ten))));
}
function oSo(obj, k, hau = "") {
  const i = h("input", { class: "tk-o", type: "text", inputmode: "decimal", value: dinhDang(obj[k]), "aria-label": k });
  i.addEventListener("input", () => { obj[k] = i.value.trim() === "" ? null : doiSo(i.value); baoDoi(); });
  i.addEventListener("blur", () => { i.value = dinhDang(obj[k]); });
  return h("span", { class: "tk-tien", "data-hau": hau }, i);
}
