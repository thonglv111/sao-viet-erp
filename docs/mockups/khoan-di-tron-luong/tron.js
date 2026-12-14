/* Vẽ từng bước của một trường hợp. Dùng: buoc.html?c=a&b=1 (b từ 1 đến 5). */
const q = new URLSearchParams(location.search);
const maCa = q.get("c") || "a";
const buoc = Number(q.get("b") || 1);
const ca = CA[maCa];

function h(tag, attrs, ...con) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v; else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const c of con.flat()) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(c));
  return e;
}

const BUOC = [
  null,
  { ten: "Sổ Excel T08, ảnh chụp thật", the: ["tr-the--that", "Sổ thật"], cau: () => ca.gioiThieu || ca.mota },
  { ten: "Cấu hình ở tab Khoán của công đoạn", the: ["tr-the--moi", "Mockup, sau khi làm"], cau: () => "Quản lý khai một lần: công thức, các chip có giá trị, và các khối kíp, bù lỗ, giá theo khách nếu trường hợp cần." },
  { ten: "Tổ ghi sản lượng ở Việc của tổ", the: ["tr-the--cu", "Màn thật, thêm phần mới"], cau: () => "Thợ chỉ tick và gõ số lượng; tiền ra ngay theo công thức đã khai, tên người làm lấy từ tổ." },
  { ten: "Sổ sản lượng ở Khoán theo tổ", the: ["tr-the--cu", "Màn thật, thêm phần mới"], cau: () => "Dòng vừa ghi nằm trong Sổ sản lượng, cùng bộ cột với màn Khoán theo tổ hiện nay." },
  { ten: "Phần khoán trên phiếu lương cuối tháng", the: ["tr-the--cu", "Màn thật, thêm phần mới"], cau: () => "Phiếu lương lấy phần khoán từ Sổ sản lượng, so với bù lỗ, cộng tăng ca khoán." },
];

function tienCot(n) { return typeof n === "number" ? `${fmt(n)} đ` : n; }

function veBuoc1() {
  const khung = h("div", { class: "tr-anh-khung", style: "gap:var(--sp-2)" });
  const anhTo = (src, alt) => h("img", { class: "tr-anh", src, alt, style: "display:block;max-width:100%" });
  for (const e of ca.excel) {
    const loai = e.chi ? [e.chi] : ["f", "v"];
    const blk = h("div", {}, h("div", { class: "tr-anh-nhan" }, e.nhan));
    if (e.nhom) {
      for (let g = 1; g <= e.nhom; g++) for (const m of loai)
        blk.append(h("div", { class: "tr-anh-nhan", style: "margin:2px 0" }, (m === "f" ? "Ô công thức đang hiện" : "Giá trị ra tiền") + (e.nhom > 1 ? `, phần ${g} trên ${e.nhom}` : "")), anhTo(`anh-excel/${e.anh}_${g}${m}.png`, e.nhan));
    } else {
      for (const m of loai) {
        const img = h("img", { class: "tr-anh", src: `anh-excel/${e.anh}${m}.png`, alt: e.nhan, style: "width:100%" });
        img.onload = () => { img.style.maxWidth = Math.max(img.naturalWidth, 900) + "px"; img.style.width = "100%"; };
        blk.append(h("div", { class: "tr-anh-nhan", style: "margin:2px 0" }, m === "f" ? "Ô công thức đang hiện" : "Giá trị ra tiền"), img);
      }
    }
    khung.append(blk);
  }
  return khung;
}

function veBang(head, rows) {
  return h("table", { class: "tr-bang" },
    h("thead", {}, h("tr", {}, head.map((x, i) => h("th", { class: i === head.length - 1 && /\d/.test(rows[0]?.[i] || "") ? "r" : "" }, x)))),
    h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c, i) => h("td", { class: /^[\d.,%]+( đ)?$/.test(c) ? "r" : "" }, c))))));
}

function veBuoc2() {
  const c = ca.cauHinh;
  const goc = h("div", { class: "tr-khung" },
    h("div", { class: "tr-khung__dau" }, h("span", { class: "tr-khung__ten" }, `Công đoạn ${c.congDoan}`), h("span", { class: "tr-khung__phu" }, "Thông tin, Khoán, Công thức tính giá, Nhật ký. Đang mở tab Khoán.")),
    h("div", { class: "tr-khung__than" },
      h("div", {}, h("div", { class: "tr-nhan" }, "Công thức khoán"), h("div", { class: "tr-ct" }, c.congThuc)),
      h("div", {}, h("div", { class: "tr-nhan" }, "Chip có giá trị khai sẵn"),
        h("table", { class: "tr-bang" },
          h("thead", {}, h("tr", {}, ["Nhóm", "Chip", "Giá trị", "Ghi chú"].map((x) => h("th", {}, x)))),
          h("tbody", {}, c.chips.map((r) => h("tr", {}, r.map((x) => h("td", {}, x))))))),
      h("div", { class: "tr-luoi2" }, c.khoi.map((k) => h("div", {}, h("div", { class: "tr-nhan" }, k.ten), veBang(k.head, k.rows)))),
      h("div", { class: "tr-nut" }, h("button", { class: "tk-btn tk-btn--chinh" }, "Lưu"))));
  return goc;
}

function veHop(n) {
  const tickRows = n.ticks.map(([ten, gt, v]) => h("div", { class: "tr-tick" }, h("i", { class: "on" }), h("span", {}, `${ten}: ${gt}`), h("span", { class: "v" }, v)));
  const nguoi = n.nguoi.map(([ten, on]) => h("div", { class: "tr-tick" }, h("i", { class: on ? "on" : "" }), h("span", {}, ten)));
  return h("div", { class: "tr-khung tr-hop" },
    h("div", { class: "tr-khung__dau" }, h("span", { class: "tr-khung__ten" }, n.tieuDe), h("span", { class: "tr-khung__phu" }, n.phuDe)),
    h("div", { class: "tr-khung__than" },
      h("div", {}, h("div", { class: "tr-nhan" }, n.soNhan), h("span", { class: "tr-o tr-o--lon" }, n.so)),
      h("div", {}, h("div", { class: "tr-nhan" }, "Tuỳ chọn của công đoạn"), tickRows),
      h("div", {}, h("div", { class: "tr-nhan" }, "Người làm lần này"), nguoi),
      h("div", {}, n.ra.map(([a, b]) => h("div", { class: "tr-ra", style: "padding:2px 0;border:0" }, h("span", { class: "tr-phu" }, a), h("span", {}, b)))),
      h("div", { class: "tr-ra" }, h("span", {}, "Tiền ước tính"), h("span", { class: "tr-ra__so" }, tienCot(n.tien))),
      n.chia.length ? h("div", { class: "tr-phu" }, "Chia: " + n.chia.map(([a, b]) => `${a} ${fmt(b)} đ`).join(", ")) : null,
      n.vd ? h("div", { class: "tr-phu" }, "Ví dụ để so sánh, không ghi vào sổ") : h("div", { class: "tr-nut" }, h("button", { class: "tk-btn" }, "Huỷ"), h("button", { class: "tk-btn tk-btn--chinh" }, "Ghi sản lượng"))));
}

function veBuoc3() {
  return h("div", { class: ca.nhap.length > 1 ? "tr-luoi2" : "", style: ca.nhap.length > 2 ? `grid-template-columns:repeat(${ca.nhap.length > 3 ? 4 : 3},minmax(0,1fr))` : "" }, ca.nhap.map(veHop));
}

/* Hình 4: Sổ sản lượng của Khoán theo tổ, đúng bộ cột của BangSo trong KhoanTheoToTab.tsx (có cột Ghi chú vì là sổ của tổ). */
function veBuoc4() {
  const s = ca.so;
  const chNhap = (typeof CH !== "undefined" && CH[maCa] && CH[maCa].cd) ? CH[maCa].cd.tc.map((t) => t.ten.toLowerCase()) : [];
  const tuyChonTu = [...chNhap, "thay một kẽm", "xuống bài"];
  const chip = (t, mau) => h("span", { class: `tr-chipt tr-chipt--${mau}` }, t);
  const hang = (rows) => rows.map((x) => {
    const parts = String(x[3] ?? "").split(", ").filter(Boolean);
    const tcs = x[10] || parts.filter((p) => tuyChonTu.some((k) => p.toLowerCase().includes(k)));
    const phuCD = parts.filter((p) => !tcs.includes(p)).join(" ");
    const kt = x[9];
        return h("tr", { class: x[7] === true ? "hl" : "" },
      h("td", {}, x[0]), h("td", {}, x[1]), h("td", { class: "tr-trong" }, "—"),
      h("td", {}, x[2], phuCD ? h("div", { class: "tr-phu" }, phuCD) : null, kt ? h("div", {}, chip(`Không trả: ${kt.ly}`, "cam"), " ", h("span", { class: "tr-moi" }, "Mới")) : null),
      h("td", {}, tcs.length ? h("div", { class: "tr-chips" }, tcs.map((c) => chip(c, "cyan"))) : null),
      h("td", {}, x[8] ? h("div", {}, x[8]) : h("span", { class: "tr-trong" }, "—")),
      h("td", { class: "r" }, x[4] && typeof x[4] === "object" ? x[4].ra : x[4]),
      h("td", { class: "r" }, tienCot(x[5]), kt ? h("div", { class: "tr-phu tr-gach" }, tienCot(kt.may)) : null),
      h("td", {}, x[6]), h("td", {}, ""));
  });
  const phan = (ngay, rows) => [
    h("tr", { class: "ngay" }, h("td", { colspan: 6 }, ngay[0].nhan), h("td", { class: "r" }, ngay[0].tong ? "Tổ làm" : ""), h("td", { class: "r" }, ngay[0].tong ? tienCot(ngay[0].tong) : ""), h("td", {}, ""), h("td", {}, "")),
    ...hang(rows),
  ];
  const body = s.nhom ? s.nhom.flatMap((g) => phan([{ nhan: g.nhan, tong: g.tong }], g.rows)) : [...phan(s.ngay, s.rows)];
  if (s.ngay2) body.push(...phan(s.ngay2, s.rows2));
  if (s.chanTong) body.push(h("tr", { class: "tong" }, h("td", { colspan: 7 }, s.chanTong[0]), h("td", { class: "r" }, tienCot(s.chanTong[1])), h("td", {}, ""), h("td", {}, "")));
  const cot = ["Lệnh sản xuất", "Khách hàng", "Giấy và quy cách (cm)", "Công đoạn", "Tuỳ chọn", "Việc phát sinh", "Số lượng", "Tiền", "Người tham gia", "Ghi chú"];
  const co = [...(s.rows || []), ...(s.rows2 || [])].find((x) => x[9]);
  const pop = co ? h("div", { class: "tr-pop" }, h("div", { class: "tr-phu" }, "Bấm vào dòng có cờ thì mở ô Tiền của lần ghi, chọn lý do ngay trong ô, không thêm nút lên từng dòng. Chỉ người có quyền sửa khoán thấy lựa chọn này (màn Khoán theo tổ, mockup khong-tra đã chốt)."), h("div", { class: "tr-pop__o" }, h("span", { class: "tr-phu" }, "Tiền của lần ghi này"), h("span", { class: "tr-chipt tr-chipt--cam" }, `Lý do: ${co[9].ly}`), h("span", { class: "tr-phu" }, `Bật bởi ${co[9].boi}, ${co[9].luc}. Sản lượng vẫn tính cho lệnh, tiền ra 0 đ.`))) : null;
  return h("div", { class: "tr-khung" },
    h("div", { class: "tr-khung__dau" }, h("span", { class: "tr-khung__ten" }, "Sổ sản lượng"), h("span", { class: "tr-khung__phu" }, maCa === "u" ? "Khoán km theo lượt xe, tháng 08/2026" : "Khoán theo tổ, tháng 08/2026")),
    h("table", { class: "tr-bang" }, h("thead", {}, h("tr", {}, cot.map((x, i) => h("th", { class: i === 6 || i === 7 ? "r" : "" }, x)))), h("tbody", {}, body)), pop);
}

/* Hình 5: PayslipCard.tsx, hai bảng Các khoản THU và Các khoản TRỪ. Chỉ vẽ dòng khoán, các dòng khác của phiếu không đổi. */
function veBuoc5() {
  const l = ca.luong, xe = maCa === "u";
  const rows = l.rows;
  const buLo = rows.find((r) => /bù lỗ/i.test(r[0]));
  const tc = rows.find((r) => /Tăng ca khoán/.test(r[0]));
  const khoan = l.tong[1] - (tc ? tc[1] : 0);
  const thu = [[xe ? "Khoán km giao hàng" : "Lương khoán / sản lượng", khoan, buLo ? [xe ? "Đem so: lương thời gian (theo công gồm phụ cấp + tăng ca theo giờ) — thấp hơn → ăn khoán" : "Đem so: lương bù lỗ theo công (gồm phụ cấp) — thấp hơn → ăn khoán", buLo[1]] : null]];
  if (tc) thu.push(["Tăng ca khoán", tc[1], null]);
  const bang = (ten, ds) => h("table", { class: "tr-bang" }, h("thead", {}, h("tr", {}, h("th", {}, ten), h("th", { class: "r" }, "Số tiền"))),
    h("tbody", {}, ds.flatMap(([a, v, sub]) => [h("tr", {}, h("td", {}, a), h("td", { class: "r" }, v ? tienCot(v) : "—")), sub ? h("tr", { class: "tr-sub" }, h("td", {}, sub[0]), h("td", { class: "r" }, tienCot(sub[1]))) : null]),
      ));
  return h("div", { class: "tr-khung tr-hop--rong" },
    h("div", { class: "tr-khung__dau" }, h("span", { class: "tr-khung__ten" }, "PHIẾU LƯƠNG"), h("span", { class: "tr-khung__phu" }, `${l.ten}, ${l.chuc}, tháng 08/2026${l.ngayCong ? `, ngày công ${l.ngayCong}` : ""}`), h("span", { class: "tr-khung__phu" }, "Tạm tính")),
    h("div", { class: "tr-khung__than" },
      h("div", { class: "tr-hai" }, bang("Các khoản THU", thu), bang("Các khoản TRỪ", [["Khoán không có khoản trừ riêng", 0, null]])),
      h("div", { class: "tr-ghichu" }, "Phiếu chỉ in dòng khoán ở trên, các dòng lương theo công, cơm ca, bảo hiểm giữ nguyên như hiện nay."),
      h("div", { class: "tr-khung__phu", style: "margin-top:var(--sp-2)" }, "Cách máy ra số khoán, không in trên phiếu"),
      h("table", { class: "tr-bang" }, h("tbody", {}, rows.map(([a, b, c]) => h("tr", {}, h("td", {}, a), h("td", { class: "tr-phu" }, c), h("td", { class: "r" }, tienCot(b)))), h("tr", { class: "tong" }, h("td", { colspan: 2 }, l.tong[0]), h("td", { class: "r" }, tienCot(l.tong[1]))))),
      h("div", { class: "tr-ghichu" }, l.ghi)));
}

const phan4 = [null, veBuoc1, veBuoc2, veBuoc3, veBuoc4, veBuoc5][buoc];
const b = BUOC[buoc];
const trang = h("div", { class: "tr-trang" },
  h("div", { class: "tr-dau" },
    h("div", {}, h("div", { class: "tr-dau__so" }, `Trường hợp ${maCa.toUpperCase()}`), h("div", { class: "tr-dau__ten" }, ca.ten)),
    h("div", { class: "tr-dau__buoc" }, `Hình ${buoc} trên 5: ${b.ten}`, " ", h("span", { class: `tr-the ${b.the[0]}` }, b.the[1]))),
  h("div", { class: "tr-than" }, phan4()),
  h("div", { class: "tr-chan" }, h("span", {}, b.cau()), buoc === 1 ? h("span", { class: "tr-chan__nguon" }, ca.nguon) : null));
document.body.append(trang);
