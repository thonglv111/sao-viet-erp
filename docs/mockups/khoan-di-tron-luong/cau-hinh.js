/* Hình 2a (cấu hình tab Khoán của công đoạn, khuôn mockup đã chốt tab-khoan-cong-thuc) và hình 2b (những thứ ở màn khác).
   Dùng: cau-hinh.html?c=a (2a), cau-hinh.html?c=a&k=b (2b). Chip chỉ lấy từ bien_cong_thuc.py và tuỳ chọn tự khai của công đoạn. */
const qq = new URLSearchParams(location.search);
const maCa2 = qq.get("c") || "a";
const hinh2b = qq.get("k") === "b";
const cas = CA[maCa2];
const ch = CH[maCa2];

CHIPS.length = 0;
SYS_CHIP.forEach((c) => CHIPS.push(c));
if (ch.cd) ch.cd.tc.forEach((t) => CHIPS.push({ ma: t.ma, ten: t.ten, nhom: "tc", goi: t.goi, loai: t.kieu }));

const so3 = (n) => { const [a, b] = String(Math.round(n * 10000) / 10000).split("."); return a.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + (b ? "," + b : ""); };
const SYS_MA = ["sl_ghi", "gia_co_dinh", "don_gia_khoan", "gia_gom_uv"];
function giaTri(ma, cd, t) {
  const bac = cd.bac[t.bac], v = t.v;
  if (ma === "sl_ghi") return t.sl;
  if (ma === "gia_co_dinh") return bac.gcd;
  if (ma === "don_gia_khoan") return bac.dg;
  if (ma === "gia_gom_uv") return bac.gom ? 1 : 0;
  const tc = cd.tc.find((x) => x.ma === ma);
  if (tc) {
    if (tc.kieu === "tick") return v[ma] ? tc.co : tc.khong;
    if (tc.kieu === "bang") { const x = v[ma] ?? 0; const r = tc.hang.find((q) => x >= q.tu && (q.den == null || x <= q.den)); return r ? r.ra : 0; }
    if (tc.kieu === "khach") { const b = tc.bang.find((q) => q.ten === v.khach); return b ? b.ra : tc.mac_dinh; }
  }
  const he = cd.he.find((x) => x.ma === ma);
  if (he) return v[ma] ? he.co : he.khong;
  return v[ma] ?? 0;
}
function chay(f, cd, t) {
  const ten = CHIPS.map((c) => c.ma);
  const js = f.replace(/\bif\s*\(/g, "si(");
  try {
    const fn = new Function(...ten, "si", "max", "min", "round", "ceil", "floor", "abs", `return (${js});`);
    const r = fn(...ten.map((m) => giaTri(m, cd, t)), (c, a, b) => (c ? a : b), Math.max, Math.min, Math.round, Math.ceil, Math.floor, Math.abs);
    return Number.isFinite(r) ? r : null;
  } catch { return null; }
}
const moi = () => h("span", { class: "tk-the tk-the--xanh" }, "Mới");
const dongCT = (ma) => { const c = chipTheoMa(ma); return h("span", { class: "ct-chip ct-chip--" + (c ? NHOM[c.nhom].cls : "loi") }, c ? c.ten : ma); };

function bangBac(cd) {
  return h("div", { class: "tk-bang__khung" }, h("table", { class: "tk-bang" },
    h("thead", null, h("tr", null, h("th", null, cd.bacTen), h("th", { class: "so" }, "Giá cố định"), h("th", { class: "so" }, cd.bac.some((b) => b.dv) ? "Đơn giá" : `Đơn giá mỗi ${cd.donVi}`))),
    h("tbody", null, cd.bac.map((b) => h("tr", null, h("td", null, b.ten), h("td", { class: "so" }, b.gcd ? tien(b.gcd) : "—"), h("td", { class: "so" }, b.dg ? `${dinhDang(b.dg)} đ${b.dv ? ` mỗi ${b.dv}` : ""}` : "—"))))));
}
function bangTuyChon(cd) {
  const hang = [];
  for (const t of cd.tc) {
    let gt;
    if (t.kieu === "tick") gt = h("span", null, `Thợ tick thì bằng ${dinhDang(t.co)}, không tick thì bằng ${dinhDang(t.khong)}.`);
    else if (t.kieu === "bang") gt = h("table", { class: "ct-bang-nho" }, h("thead", null, h("tr", null, h("th", null, "Từ"), h("th", null, "Đến"), h("th", null, "Chip bằng"))),
      h("tbody", null, t.hang.map((r) => h("tr", null, h("td", null, dinhDang(r.tu)), h("td", null, r.den == null ? "trở lên" : dinhDang(r.den)), h("td", null, `${dinhDang(r.ra)} đ`)))));
    else gt = h("table", { class: "ct-bang-nho" }, h("thead", null, h("tr", null, h("th", null, "Khách trong danh mục"), h("th", null, "Chip bằng"))),
      h("tbody", null, t.bang.map((r) => h("tr", null, h("td", null, r.ten), h("td", null, `${dinhDang(r.ra)} đ`))), h("tr", null, h("td", null, "Khách khác"), h("td", null, `${dinhDang(t.mac_dinh)} đ`))));
    hang.push(h("tr", null, h("td", null, dongCT(t.ma)), h("td", null, h("span", { class: "tk-the" + (t.kieu === "khach" ? " tk-the--xanh" : "") }, t.kieu === "tick" ? "Tick ô" : t.kieu === "bang" ? "Gõ số" : "Theo khách của lệnh")), h("td", null, gt)));
  }
  for (const e of cd.he) {
    hang.push(h("tr", null, h("td", null, dongCT(e.ma)), h("td", null, h("span", { class: "tk-the" }, "Lấy từ lệnh")), h("td", null, h("span", null, `Lệnh có thì chip bằng ${dinhDang(e.co)}, không có thì bằng ${dinhDang(e.khong)}.`))));
  }
  if (!hang.length) return h("div", { class: "ct-doc" }, "Công đoạn này không có tuỳ chọn khi ghi, thợ chỉ gõ số lượng.");
  return h("div", { class: "tk-bang__khung" }, h("table", { class: "tk-bang" },
    h("thead", null, h("tr", null, h("th", null, "Chip"), h("th", null, "Thợ nhập bằng"), h("th", null, "Giá trị khai sẵn, chip ra thẳng số này"))), h("tbody", null, hang)));
}
function veThuMoi(cd, st) {
  const t = cd.thu;
  const goc = h("div", { class: "ct-thu" }), luoi = h("div", { class: "ct-thu__luoi" }), ra = h("div", { class: "ct-thu__ra" });
  const o = (nhan, el) => h("div", { class: "ct-thu__o" }, h("label", null, nhan), el);
  const chon = h("select", { class: "tk-o tk-o--chu" }, cd.bac.map((b, i) => h("option", { value: i, selected: i === t.bac }, b.ten)));
  chon.addEventListener("change", () => { t.bac = Number(chon.value); baoDoi(); });
  const dvBac = (i) => cd.bac[i].dv || cd.donVi;
  luoi.append(o(`${cd.bacTen} của lệnh`, chon));
  const so = (obj, k, hau) => { const i = h("input", { class: "tk-o", type: "text", inputmode: "decimal", value: dinhDang(obj[k]) }); i.addEventListener("input", () => { obj[k] = doiSo(i.value); baoDoi(); }); i.addEventListener("blur", () => { i.value = dinhDang(obj[k]); }); return h("span", { class: "tk-tien", "data-hau": hau || "" }, i); };
  const oSl = so(t, "sl", dvBac(t.bac)); luoi.append(o("Số lượng ghi", oSl)); chon.addEventListener("change", () => oSl.setAttribute("data-hau", dvBac(t.bac)));
  const ve = () => {
    for (const m of maTrongCT(st.f).filter((x) => !SYS_MA.includes(x))) {
      const c = chipTheoMa(m); if (!c || luoi.querySelector(`[data-ma="${m}"]`)) continue;
      const tc = cd.tc.find((x) => x.ma === m);
      let el;
      if (tc && tc.kieu === "khach") { el = h("select", { class: "tk-o tk-o--chu" }, tc.bang.map((b) => h("option", { value: b.ten, selected: b.ten === t.v.khach }, b.ten)), h("option", { value: "" }, "Khách khác")); el.addEventListener("change", () => { t.v.khach = el.value; baoDoi(); }); }
      else if ((tc && tc.kieu === "tick") || c.loai === "0/1" || cd.he.find((x) => x.ma === m)) { const i = h("input", { type: "checkbox", checked: !!t.v[m] }); i.addEventListener("change", () => { t.v[m] = i.checked ? 1 : 0; baoDoi(); }); el = h("label", { class: "tk-tick" }, i, h("span", null, "Có")); }
      else el = so(t.v, m, "");
      const d = o(c.ten + (c.nhom === "lenh" ? " (lấy từ lệnh)" : ""), el); d.dataset.ma = m; luoi.append(d);
    }
    const r = chay(st.f, cd, t);
    const bang = h("table", { class: "ct-gt" }, h("thead", null, h("tr", null, h("th", null, "Chip đang dùng"), h("th", { class: "so" }, "Giá trị lúc này"))),
      h("tbody", null, maTrongCT(st.f).map((m) => h("tr", null, h("td", null, dongCT(m)), h("td", { class: "so" }, so3(giaTri(m, cd, t)))))));
    ra.replaceChildren(h("div", { class: "ct-thu__tien" }, h("span", { class: "tk-phu" }, "Lần ghi này ra"), h("span", { class: "ct-thu__so" }, r == null ? "Công thức chưa chạy được" : tien(r))), bang);
  };
  nghe.push(ve); ve(); goc.append(luoi, ra); return goc;
}
function bangDoiChieu(cd, st) {
  const ve = () => h("div", { class: "tk-bang__khung" }, h("table", { class: "tk-bang" },
    h("thead", null, h("tr", null, h("th", null, "Lần ghi của trường hợp này"), h("th", { class: "so" }, "Công thức ra"), h("th", { class: "so" }, "Tiền ở hình 4"), h("th", null, ""))),
    h("tbody", null, ch.kiem.map((k) => {
      const r = chay(st.f, cd, k), dung = r != null && Math.round(r) === (k.raCT ?? k.ra);
      const mt = [`${dinhDang(k.sl)} ${cd.bac[k.bac].dv || cd.donVi}`, cd.bac[k.bac].ten, ...Object.entries(k.v).map(([m, x]) => { const c = chipTheoMa(m); return x === 1 ? (c ? c.ten : m) : `${c ? c.ten : m} ${x}`; })];
      return h("tr", null, h("td", null, mt.join(", ")), h("td", { class: "so" }, r == null ? "—" : tien(r)), h("td", { class: "so" }, tien(k.ra)), h("td", null, h("span", { class: "tk-the " + (dung ? "tk-the--la" : "tk-the--vang") }, dung ? (k.khongTra ? "Khớp, cờ không trả đưa về 0" : "Khớp") : "Lệch")));
    }))));
  const ho = h("div"); const cap = () => ho.replaceChildren(ve()); nghe.push(cap); cap(); return ho;
}

function dau(ten, the) {
  return h("div", { class: "tr-dau" },
    h("div", {}, h("div", { class: "tr-dau__so" }, `Trường hợp ${maCa2.toUpperCase()}`), h("div", { class: "tr-dau__ten" }, cas.ten)),
    h("div", { class: "tr-dau__buoc" }, `Hình ${hinh2b ? "2b" : "2a"} trên 5: ${ten}`, " ", h("span", { class: `tr-the ${the[0]}` }, the[1])));
}
const chan = (txt) => h("div", { class: "tr-chan" }, h("span", {}, txt));

function ve2a() {
  if (!ch.cd) return [dau("Công đoạn này không dùng công thức khoán", ["tr-the--cu", "Khoán theo km"]), h("div", { class: "ct-trang" }, h("div", { class: "ct-doc" }, "Xe tải không ghi sản lượng theo công đoạn nên không có công thức khoán. Tiền chuyến tính theo số km của từng chặng, bậc km khai ở màn Khoán km của phòng ban xe tải, xem hình 2b.")), chan("Khoán xe tải đi theo lượt xe, không đi theo công đoạn.")];
  const cd = ch.cd, st = { f: cd.sau };
  const o = veOCongThuc(st);
  const than = [
    h("div", { class: "ct-giu" }, h("span", { class: "tk-phu" }, "Giữ nguyên như hiện nay"), ["Đơn giá", `${cd.bacTen} khai theo tổ`, "Giá theo tổ"].map((x) => h("span", { class: "tk-the" }, x)), h("span", { class: "tk-phu" }, `${cd.to} ăn ${cd.bac.length} bậc dưới đây`)),
    veKhoi(`${cd.bacTen} của ${cd.to}`, "Màn đang có, giá khai theo tổ.", h("div", { style: "margin:calc(var(--sp-4) * -1)" }, bangBac(cd))),
    veKhoi("Tuỳ chọn khi ghi", "Chip nào cần ra số riêng thì khai ngay đây, công thức khỏi phải bọc if.", h("div", { style: "margin:calc(var(--sp-4) * -1)" }, bangTuyChon(cd))),
    ...(cd.ps ? [veKhoi("Việc phát sinh", "Màn đang có, thợ ghi số lần ở hộp Ghi sản lượng.", h("div", { class: "ct-doc" }, cd.ps.map((p) => `${p.ten}: ${tien(p.don_gia)} mỗi ${p.don_vi}`).join("; ")))] : []),
    veKhoi("Công thức khoán", "Tính trên từng lần ghi sản lượng. Kết quả công thức là tiền của lần ghi.",
      h("div", { class: "ct-hai" },
        h("div", { style: "display:grid;gap:var(--sp-4)" }, o, h("div", { class: "ct-dai" }, h("span", null, "Công thức dài ", h("b", null, `${cd.sau.length} ký tự`))),
          h("div", null, h("div", { class: "tk-phu", style: "margin-bottom:var(--sp-2)" }, "Thử với số liệu của trường hợp, kèm giá trị từng chip"), veThuMoi(cd, st)),
          h("div", null, h("div", { class: "tk-phu", style: "margin-bottom:var(--sp-2)" }, "Mọi lần ghi của trường hợp này chạy qua công thức"), bangDoiChieu(cd, st))),
        h("div", null, h("div", { class: "tk-phu", style: "margin-bottom:var(--sp-2)" }, "Danh sách biến khả dụng, bấm để chèn"), veBangChip(st, cd)))),
  ];
  const kh = h("div", { class: "ct-trang" }, h("div", { class: "ct-drawer" },
    h("div", { class: "ct-drawer__dau" }, h("div", null, h("div", { class: "ct-drawer__nho" }, "Chỉnh sửa công đoạn"), h("div", { class: "ct-drawer__ten" }, cd.ten)), h("span", { class: "tk-phu" }, "Công đoạn, tab Khoán")),
    h("div", { class: "tk-tabs", style: "margin:0 var(--sp-6)" }, ["Thông tin", "Khoán", "Công thức tính giá", "Nhật ký"].map((x) => h("button", { type: "button", class: "tk-tab" + (x === "Khoán" ? " is-on" : "") }, x))),
    h("div", { class: "ct-drawer__than" }, ...than),
    h("div", { class: "ct-drawer__chan" }, h("button", { type: "button", class: "tk-btn tk-btn--chinh" }, "Lưu thay đổi"))));
  return [dau("Cấu hình ở tab Khoán của công đoạn", ["tr-the--moi", "Màn đang có, thêm tuỳ chọn có giá trị, bảng chip, ô thử"]), kh,
    chan("Quản lý khai một lần. Công thức máy chạy đúng chữ ở trên, ngưỡng và hệ số là số gõ trong công thức, chỉ chip tuỳ chọn mới có giá trị khai sẵn.")];
}
function ve2b() {
  const ds = H2B[maCa2] || [];
  const k = ds.map((x) => h("section", { class: "ct-khoi" },
    h("div", { class: "ct-khoi__dau" }, h("span", { class: "ct-khoi__ten" }, x.ten), h("span", { class: "tk-the" }, `Màn: ${x.man}`), x.moi ? moi() : h("span", { class: "tk-the tk-the--la" }, "Màn đang có")),
    h("div", { class: "ct-khoi__than ct-khoi__than--bang" },
      h("div", { class: "ct-doc", style: "padding:var(--sp-3) var(--sp-4)" }, x.doc),
      h("table", { class: "tk-bang" }, h("thead", null, h("tr", null, x.head.map((c, i) => h("th", { class: i ? "so" : "" }, c)))), h("tbody", null, x.rows.map((r) => h("tr", null, r.map((c, i) => h("td", { class: i ? "so" : "" }, c)))))))));
  return [dau("Cấu hình ở màn khác, không thuộc công đoạn", ["tr-the--cu", "Đặt đúng màn của nó"]), h("div", { class: "ct-trang", style: "display:grid;gap:var(--sp-4)" }, ...k),
    chan("Những khoản này gắn với tổ hoặc với người, nên khai ở màn của tổ hoặc hồ sơ lương, không khai ở tab Khoán của công đoạn.")];
}
document.getElementById("goc").append(h("div", { class: "tr-trang" }, ...(hinh2b ? ve2b() : ve2a())));
