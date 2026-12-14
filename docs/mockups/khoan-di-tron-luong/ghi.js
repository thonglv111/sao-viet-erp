/* Hình 3: hộp Ghi sản lượng dựng đúng bố cục màn thật (frontend/src/pages/ThsxExecPanels.tsx, hộp ThsxHop).
   Khuôn chụp từ app thật trên SQLite. Thợ không thấy tiền, không thấy chia. Thứ máy tự lấy từ lệnh chỉ đọc.
   Dùng: ghi.html?c=a */
const q3 = new URLSearchParams(location.search);
const ma3 = q3.get("c") || "a";
const cas3 = CA[ma3], ch3 = CH[ma3];

CHIPS.length = 0;
SYS_CHIP.forEach((c) => CHIPS.push(c));
if (ch3.cd) ch3.cd.tc.forEach((t) => CHIPS.push({ ma: t.ma, ten: t.ten, nhom: "tc", goi: t.goi }));

/* Chọn nhap gốc (nh) và dòng phụ đề cho từng lần ghi khi nhap không đủ. Khóa: chỉ số trong CH[c].kiem. */
const PHU = {
  a: [{ nh: 0 }], b: [{ nh: 0 }, { nh: 1 }], c: [{ nh: 0 }], d: [{ nh: 0 }], e: [{ nh: 0 }], f: [{ nh: 0 }],
  g: [{ phu: "Cắt của lệnh 390 Á CHÂU, ngày 10/08/2026", nguoi: [["Duy", 1]], donVi: "tờ" }, { nh: 0, ngoai: true }],
  h: [{ nh: 0 }, { phu: "Gỡ phôi của lệnh 325 HƯNG THỊNH", nh: 0 }],
  i: [{ nh: 0, phu: "Bế của lệnh 238 LI DI JIA, ngày 25/08/2026, lần 1" }, { nh: 0, phu: "Bế của lệnh 238 LI DI JIA, ngày 25/08/2026, lần 2, số dư" }],
  j: [{ nh: 0 }, { nh: 1 }, { nh: 2, xuongBai: true }],
  k: [{ nh: 0 }, { nh: 1, nguoi: [["Thợ máy 4, sổ không ghi tên", 1]] }],
  l: [{ nh: 0 }, { nh: 1 }],
  m: [{ phu: "In lệnh 25 HANS máy 2 màu, ngày 16/08/2026", nguoi: [["Tuấn", 1], ["Linh", 1]] }, { phu: "In lệnh 58 HANS máy 2 màu, ngày 16/08/2026", nguoi: [["Tuấn", 1], ["Linh", 1]] }],
  n: [{ nh: 0 }, { nh: 1 }],
  o: [{ nh: 0 }],
  p: [{ nh: 0 }, { nh: 1, phu: "Bế đứt KDCM, lệnh 403, tờ chung với bế nổi" }, { nh: 1, phu: "Bế nổi BNM, lệnh 403, tờ chung với bế đứt" }, { nh: 2 }, { phu: "Bế nổi cũ lệnh 403 3K, ngày 29/07/2026", nguoi: [["Nhất", 1]] }, { phu: "Ép kim cũ lệnh 403 3K, ngày 29/07/2026", nguoi: [["Nhất", 1]] }],
  q: [{ nh: 0, ps: [["Chụp film", 1, "lần"]] }],
  r: [{ nh: 1 }, { nh: 0 }, { nh: 2 }],
  s: [{ nh: 0 }, { nh: 1 }],
  t: [{ nh: 1 }, { nh: 2 }, { nh: 3 }, { nh: 0 }],
};
const SO_NHAN = { b: "Số lượng làm được" };
const mat = (n) => dinhDang(n);
const so3 = (n) => { const [a, b] = String(Math.round(n * 10000) / 10000).split("."); return a.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + (b ? "," + b : ""); };

function giaCuaTuyChon(t) { return t.kieu === "tick" ? null : null; }

function hopMot(k, i, p) {
  const cd = ch3.cd, nh = cas3.nhap[p.nh ?? i] || {};
  const phu = p.phu || nh.phuDe || "";
  const nguoi = k.vang ? nh.nguoi : (p.nguoi || nh.nguoi || []);
  const nguoi2 = k.vang ? [["Sơn", 1], ["Y Ra", 0], ["Tâm", 1]] : nguoi;
  const donVi = p.donVi || cd.bac[k.bac].dv || cd.donVi;
  const dem = nguoi2.filter((x) => x[1]).length;

  const gso = h("div", { class: "thsx-gso" },
    h("div", { class: "thsx-gso__dau" }, h("label", { class: "thsx-f__n" }, "Số lượng làm được")),
    h("div", { class: "thsx-gso__o" }, h("input", { class: "thsx-gso__in", value: mat(k.sl), readonly: "" }), h("span", { class: "thsx-gso__dv" }, donVi)));
  const dsNguoi = h("div", { class: "thsx-f" },
    h("div", { class: "thsx-ng__dau" }, h("span", { class: "thsx-f__n" }, "Người làm lần này"), h("span", { class: "thsx-gm-mo thsx-num" }, `${dem} người`)),
    h("ul", { class: "thsx-ng" }, nguoi2.map(([ten, on]) => h("li", null, h("label", { class: "thsx-ng__o" }, h("input", { type: "checkbox", checked: !!on, disabled: "" }), h("span", { class: "thsx-ng__ten" }, ten))))));

  // Khoán
  const cdNgan = /^(gia_co_dinh \+ )?(sl_ghi \* don_gia_khoan|max\(0, sl_ghi - 3000\) \* don_gia_khoan)$/.test(cd.sau);
  const bac = cd.bac[k.bac];
  let giaChu = "";
  if (/^gia_co_dinh \+ sl_ghi \* don_gia_khoan$/.test(cd.sau)) giaChu = `${t(bac.gcd)} một lần ghi + ${dinhDang(bac.dg)} đ một ${donVi}`;
  else if (/^sl_ghi \* don_gia_khoan$/.test(cd.sau)) giaChu = `${dinhDang(bac.dg)} đ một ${donVi}`;
  const khoan = [h("div", { class: "thsx-gm-khoan__dau" }, h("span", { class: "thsx-gm-mo" }, "Khoán"), h("span", null, cd.ten), null)];

  // Bậc và những thứ lấy từ lệnh: chỉ đọc
  const lenhDoc = [];
  for (const [m, x] of Object.entries(k.v)) {
    if (cd.tc.some((z) => z.ma === m)) continue;
    const c = chipTheoMa(m);
    const val = m === "khach" ? x : x === 1 ? "có" : ["dai_in", "rong_in", "dai_tp", "rong_tp"].includes(m) ? `${so3(x)} m` : so3(x);
    lenhDoc.push([m === "khach" ? "Khách" : c ? c.ten : m, val]);
  }
  khoan.push(h("div", { class: "thsx-gm-bac" }, h("span", { class: "thsx-gm-mo" }, cd.bacTen), h("span", null, bac.ten), h("span", { class: "thsx-gm-mo" }, p.ngoai ? "thợ chọn" : "lấy từ lệnh")));
  if (lenhDoc.length && !p.ngoai) khoan.push(h("div", { class: "thsx-gm-bac" }, h("span", { class: "thsx-gm-mo" }, "Từ lệnh"), lenhDoc.map(([a, b]) => h("span", null, `${a}: ${b}`)), h("span", { class: "thsx-gm-mo" }, "chỉ đọc")));

  if (p.ngoai) {
    khoan.push(h("div", { class: "thsx-gm-ps" },
      h("div", { class: "thsx-gm-ps__dau" }, h("span", { class: "thsx-gm-ps__ten" }, "Việc ngoài lệnh ", h("span", { class: "g-moi" }, "Mới")), h("span", { class: "thsx-gm-mo" }, "Không có lệnh nên thợ chọn khách và gõ tay thứ lệnh đáng ra cung cấp.")),
      h("ul", null, [["Khách", "DANH TIÊNG PHÁT", "trong danh mục"], ...lenhDoc.map(([a, b]) => [a, b, a.includes("Định") ? "" : "m"])].map(([a, b, dv]) =>
        h("li", { class: "thsx-gm-ps__dong" }, h("div", { class: "thsx-gm-ps__hang" }, h("span", { class: "thsx-gm-ps__chon" }, a), h("label", { class: "thsx-gm-ps__o", style: a === "Khách" ? "width:260px" : "" }, h("input", { value: String(b).replace(" m", ""), readonly: "" }), dv && a !== "Khách" ? h("span", null, dv) : null)))))));
  }
  // Tuỳ chọn thợ nhập
  const tcDong = cd.tc.filter((z) => k.v[z.ma] != null || z.kieu === "tick").map((z) => {
    if (z.kieu === "bang") return h("li", { class: "thsx-gm-ps__dong" }, h("div", { class: "thsx-gm-ps__hang" }, h("span", { class: "thsx-gm-ps__chon" }, z.ten), h("label", { class: "thsx-gm-ps__o" }, h("input", { value: String(k.v[z.ma] ?? ""), readonly: "", placeholder: "Số lỗ trên mỗi tờ" }))));
    if (z.kieu === "khach") return null;
    return h("li", { class: "thsx-gm-ps__dong" }, h("div", { class: "thsx-gm-ps__hang" }, h("label", { class: "thsx-gm-ps__chon" }, h("input", { type: "checkbox", checked: !!k.v[z.ma], disabled: "" }), h("span", null, z.ten))));
  }).filter(Boolean);
  if (tcDong.length) khoan.push(h("div", { class: "thsx-gm-ps" }, h("div", { class: "thsx-gm-ps__dau" }, h("span", { class: "thsx-gm-ps__ten" }, "Tuỳ chọn lần này"), h("span", { class: "thsx-gm-mo" }, "Tick thì giá của cả lần ghi đổi theo.")), h("ul", null, tcDong)));
  if (p.ps) khoan.push(h("div", { class: "thsx-gm-ps" }, h("div", { class: "thsx-gm-ps__dau" }, h("span", { class: "thsx-gm-ps__ten" }, "Việc phát sinh"), h("span", { class: "thsx-gm-mo" }, "Tính tiền riêng, không cộng vào sản lượng.")),
    h("ul", null, p.ps.map(([ten, so, dv]) => h("li", { class: "thsx-gm-ps__dong" }, h("div", { class: "thsx-gm-ps__hang" }, h("span", { class: "thsx-gm-ps__chon" }, ten), h("label", { class: "thsx-gm-ps__o" }, h("input", { value: String(so), readonly: "" }), h("span", null, dv))))))));
  const ghiChu = k.khongTra ? "Dư so với lệnh" : k.vang ? "Y Ra nghỉ nên không tick Y Ra." : "";
  const hop = h("div", { class: "thsx-hop thsx-hop--thuong thsx-hop--dt-toan" },
    h("header", { class: "thsx-hop__dau" }, h("div", { class: "thsx-hop__chu" }, h("h2", { class: "thsx-hop__tieu-de" }, "Ghi sản lượng"), h("div", { class: "thsx-hop__phu-de" }, phu)), h("button", { class: "thsx-hop__x", type: "button" }, "×")),
    h("div", { class: "thsx-hop__than" }, gso, dsNguoi, h("div", { class: "thsx-gm-khoan" }, ...khoan),
      h("label", { class: "thsx-f" }, h("span", { class: "thsx-f__n" }, "Ghi chú"), h("input", { class: "thsx-x-in", placeholder: "Không bắt buộc", value: ghiChu, readonly: "" }))),
    h("footer", { class: "thsx-hop__chan" }, h("span", { class: "thsx-hop__phim" }, "Ctrl + Enter để ghi"), h("button", { class: "btn btn--ghost", type: "button" }, "Huỷ"), h("button", { class: "btn btn--accent", type: "button" }, "Ghi sản lượng")));
  return h("div", { class: "g-o" }, hop, k.vang || nh.vd ? h("div", { class: "g-nhan" }, "Ví dụ theo ghi chú của sổ, không có dòng thật.") : null);
}

function hopDungMay() {
  const nguoi = [["Tuấn", 1], ["Linh", 1]];
  const hop = h("div", { class: "thsx-hop thsx-hop--thuong thsx-hop--dt-toan" },
    h("header", { class: "thsx-hop__dau" }, h("div", { class: "thsx-hop__chu" }, h("h2", { class: "thsx-hop__tieu-de" }, "Ghi dừng máy"), h("div", { class: "thsx-hop__phu-de" }, "Máy 2 màu hư do công ty, ngày 17/08/2026")), h("button", { class: "thsx-hop__x", type: "button" }, "×")),
    h("div", { class: "thsx-hop__than" },
      h("div", { class: "thsx-gso" }, h("div", { class: "thsx-gso__dau" }, h("label", { class: "thsx-f__n" }, "Số ngày dừng")), h("div", { class: "thsx-gso__o" }, h("input", { class: "thsx-gso__in", value: "1", readonly: "" }), h("span", { class: "thsx-gso__dv" }, "ngày"))),
      h("div", { class: "thsx-f" }, h("span", { class: "thsx-f__n" }, "Lý do"), h("input", { class: "thsx-x-in", value: "Máy hư, do công ty", readonly: "" })),
      h("div", { class: "thsx-f" }, h("div", { class: "thsx-ng__dau" }, h("span", { class: "thsx-f__n" }, "Người làm lần này"), h("span", { class: "thsx-gm-mo thsx-num" }, "2 người")),
        h("ul", { class: "thsx-ng" }, nguoi.map(([ten]) => h("li", null, h("label", { class: "thsx-ng__o" }, h("input", { type: "checkbox", checked: true, disabled: "" }), h("span", { class: "thsx-ng__ten" }, ten)))))),
      h("label", { class: "thsx-f" }, h("span", { class: "thsx-f__n" }, "Ghi chú"), h("input", { class: "thsx-x-in", placeholder: "Không bắt buộc", readonly: "" }))),
    h("footer", { class: "thsx-hop__chan" }, h("span", { class: "thsx-hop__phim" }, "Ctrl + Enter để ghi"), h("button", { class: "btn btn--ghost", type: "button" }, "Huỷ"), h("button", { class: "btn btn--accent", type: "button" }, "Ghi dừng máy")));
  return h("div", { class: "g-o" }, hop, h("div", { class: "g-nhan" }, "Màn Ghi dừng máy ở Việc của tổ. Tiền một ngày chỉ tiêu do máy tính, thợ không thấy."));
}

function hopXeTai() {
  const o = (nhan, v, ph) => h("div", { class: "thsx-f" }, h("span", { class: "thsx-f__n" }, nhan), h("input", { class: "thsx-x-in", value: v, readonly: "" }), ph ? h("div", { class: "g-doc" }, ph) : null);
  const mot = (tieu, phu, than, nut) => h("div", { class: "g-o" }, h("div", { class: "thsx-hop thsx-hop--thuong thsx-hop--dt-toan" },
    h("header", { class: "thsx-hop__dau" }, h("div", { class: "thsx-hop__chu" }, h("h2", { class: "thsx-hop__tieu-de" }, tieu), h("div", { class: "thsx-hop__phu-de" }, phu))),
    h("div", { class: "thsx-hop__than" }, ...than),
    h("footer", { class: "thsx-hop__chan" }, h("button", { class: "btn btn--ghost", type: "button" }, "Thôi"), h("button", { class: "btn btn--accent", type: "button" }, nut))));
  const ng = (ds) => h("div", { class: "thsx-f" }, h("div", { class: "thsx-ng__dau" }, h("span", { class: "thsx-f__n" }, "Kíp xe"), h("span", { class: "thsx-gm-mo thsx-num" }, `${ds.length} người`)),
    h("ul", { class: "thsx-ng" }, ds.map((x) => h("li", null, h("label", { class: "thsx-ng__o" }, h("input", { type: "checkbox", checked: true, disabled: "" }), h("span", { class: "thsx-ng__ten" }, x))))));
  return [
    h("div", { class: "g-o" }, mot("Bắt đầu giao lượt L-0801", "Xe 5 tấn rời kho với 3 điểm đã lấy hàng, kíp xe Việt và Tín", [o("Số đồng hồ lúc rời kho", "18.420 km", "Số cuối của lượt trước, máy điền sẵn. Đồng hồ chỉ số khác thì gõ lại.")], "Bắt đầu giao"), h("div", { class: "g-nhan" }, "Màn thật: hộp Bắt đầu giao của lượt xe, ở Giao hàng.")),
    h("div", { class: "g-o" }, mot("Nhập kết quả điểm giao", "Chặng 1 đến điểm SSG, rồi chặng 2 đến LOCK, chặng 3 về SVN", [o("Số đồng hồ tới SSG", "18.533 km", "Chặng 1 dài 113 km"), o("Số đồng hồ tới LOCK", "18.579 km", "Chặng 2 dài 46 km"), o("Số đồng hồ tới SVN", "18.653 km", "Chặng 3 dài 74 km")], "Lưu kết quả"), h("div", { class: "g-nhan" }, "Mô phỏng: ô số đồng hồ nhập ở thẻ từng điểm của dải lộ trình, mỗi lần một điểm. Tài xế không thấy tiền, tổng 233 km và tiền chặng do máy tính.")),
    h("div", { class: "g-o" }, mot("Ghi lượt xe, Việt đi một mình", "Việt đi một mình, phụ xe không đi, tài xế ăn 100%", [o("Số đồng hồ lúc về tới kho", "19.020 km", "Chặng về kho chia cho kíp của điểm giao cuối.")], "Lưu về kho"), h("div", { class: "g-nhan" }, "Ví dụ theo ghi chú của sổ, không có dòng thật.")),
  ];
}

const ds3 = ma3 === "u" ? hopXeTai() : ch3.kiem.map((k, i) => k.chiDoi ? null : hopMot(k, i, PHU[ma3][i])).filter(Boolean).concat(ma3 === "m" ? [hopDungMay()] : []);
const dau3 = h("div", { class: "tr-dau" },
  h("div", {}, h("div", { class: "tr-dau__so" }, `Trường hợp ${ma3.toUpperCase()}`), h("div", { class: "tr-dau__ten" }, cas3.ten)),
  h("div", { class: "tr-dau__buoc" }, "Hình 3 trên 5: Tổ ghi sản lượng ở Việc của tổ", " ", h("span", { class: "tr-the tr-the--cu" }, ma3 === "u" ? "Hai hộp là màn thật, hộp giữa mô phỏng" : "Màn thật, dựng lại từ app")));
const moTa = ma3 === "u" ? "Lượt xe ghi theo số đồng hồ ở màn Giao hàng, không theo công đoạn. Tiền chặng tra bậc km theo từng chặng." :
  "Thợ gõ số lượng, tick người, tick tuỳ chọn. Bậc giá và những thứ lấy từ lệnh chỉ đọc. Thợ không thấy tiền, tiền chỉ hiện ở hình 4 và 5.";
document.getElementById("goc").append(h("div", { class: "tr-trang" }, dau3, h("div", { class: "g-luoi" }, ds3), h("div", { class: "tr-chan" }, h("span", {}, moTa))));
