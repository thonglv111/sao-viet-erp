/* Mockup tab Khoán: các khối cấu hình dùng lại ở phương án A và B (C vẽ lưới riêng). Cần chung.js nạp trước. */

const CHIA_BAC_THEO = [["tick", "Tick tuỳ chọn"], ["mau", "Số màu"], ["con", "Số con"], ["lo", "Số lỗ"], ["dl", "Định lượng"], ["so", "Một số thợ gõ"], ["chon", "Danh sách chọn"]];

function bang(cot, dong, { cls = "" } = {}) {
  return h("div", { class: "tk-bang__khung" }, h("table", { class: "tk-bang " + cls },
    h("thead", null, cot), h("tbody", null, dong)));
}
const dongForm = (nhan, phu, ...gt) => h("div", { class: "tk-dong" }, h("div", { class: "tk-dong__nhan" }, nhan, phu ? h("small", null, phu) : null), h("div", { class: "tk-dong__gt" }, ...gt));
const oChu = (obj, khoa, nhan) => { const i = h("input", { class: "tk-o tk-o--chu", value: obj[khoa], "aria-label": nhan }); i.addEventListener("input", () => { obj[khoa] = i.value; baoDoi(); }); return i; };

/** Khối 1: cách đo và giá gốc. */
function khoiCachDo(cd) {
  const cach = ["Theo lần ghi", `Theo số lượng ${cd.donVi}`, "Theo diện tích tờ", "Theo kg", "Theo giờ"];
  const seg = h("div", { class: "tk-seg", role: "radiogroup", "aria-label": "Cách đo" }, cach.map((c, i) => h("button", { type: "button", role: "radio", class: i === 1 ? "is-on" : "", onclick: (e) => { seg.querySelectorAll("button").forEach((b) => b.classList.remove("is-on")); e.currentTarget.classList.add("is-on"); } }, c)));
  const oNg = h("input", { class: "tk-o", type: "text", "aria-label": "Ngưỡng số lượng", value: dinhDang(cd.nguong) });
  oNg.addEventListener("input", () => { cd.nguong = doiSo(oNg.value) || 0; baoDoi(); });
  oNg.addEventListener("blur", () => { oNg.value = dinhDang(cd.nguong); });
  const kq = [
    dongForm("Đo tiền theo", "Mỗi lần ghi sản lượng ra một khoản tiền.", seg),
    dongForm("Ngưỡng số lượng", "Phần dưới ngưỡng chỉ ăn giá cố định. Để 0 thì tính từ đơn vị đầu tiên.", h("span", { class: "tk-tien", "data-hau": cd.donVi === "tờ" ? "tờ" : "sp", style: "width:150px" }, oNg)),
    dongForm(cd.chuCD === "Giá bài" ? "Giá bài và tờ rớt" : "Giá cố định và đơn giá", "Khai theo từng bậc ở khối bên dưới, mỗi tổ một giá riêng.", h("span", { class: "tk-the" }, `${cd.bac.length} bậc`), h("span", { class: "tk-the" }, `${cd.to.length} tổ`)),
  ];
  if (cd.trungKhuon) kq.push(dongForm("Trùng khuôn", "Khi thợ tick trùng khuôn, bỏ giá cố định và phụ thu tính theo lần.", oTick(cd, "trungKhuon", "Bỏ giá cố định khi trùng khuôn")));
  return h("div", null, kq);
}

/** Khối 2: bậc giá. */
function khoiBac(cd) {
  const goc = h("div");
  const t = cd.bacTheo;
  const coGomUv = t.kieu === "tick" && cd.bac.some((b) => "gomUv" in b);
  const ve = () => {
    const cotDK = t.kieu === "tick" ? t.cot.map((c) => h("th", null, cd.tuyChon.find((x) => x.ma === c).ten))
      : t.kieu === "so" ? [h("th", { class: "so" }, `${t.ten} từ`), h("th", { class: "so" }, "đến")] : [];
    const nhanDG = cd.chuCD === "Giá bài" ? "Tờ rớt" : "Đơn giá";
    const dai = (x) => h("th", { rowspan: 2, class: x.so ? "so" : "" }, x.ten);
    const dau = [
      h("tr", null, dai({ ten: "Tên bậc" }),
        t.kieu === "tick" ? t.cot.map((c) => dai({ ten: cd.tuyChon.find((x) => x.ma === c).ten })) : t.kieu === "so" ? [dai({ ten: `${t.ten} từ`, so: 1 }), dai({ ten: "đến", so: 1 })] : null,
        coGomUv ? dai({ ten: "Đã gồm UV" }) : null,
        cd.to.map((to) => h("th", { class: "tk-bang__nhom", colspan: 2 }, to))),
      h("tr", null, cd.to.map((to, i) => [h("th", { class: "so" + (i === 0 ? " trai" : "") }, "Giá cố định"), h("th", { class: "so" }, cd.chuCD === "Giá bài" ? "Tờ rớt" : "Đơn giá")])),
    ];
    const dong = cd.bac.map((b) => h("tr", null,
      h("td", null, oChu(b, "ten", "Tên bậc")),
      t.kieu === "tick" ? t.cot.map((c) => h("td", null, oChon(b.dk, c, [["khong", "Không"], ["co", "Có"]]))) : null,
      t.kieu === "so" ? [h("td", { class: "so" }, oSo(b, "tu", { hau: "" })), h("td", { class: "so" }, oSo(b, "den", { hau: "" }))] : null,
      coGomUv ? h("td", null, oTick(b, "gomUv", "")) : null,
      cd.to.map((to, i) => [h("td", { class: i === 0 ? "trai" : "" }, oSo(b.cd, i, { nhan: `Giá cố định ${to}` })), h("td", null, oSo(b.dg, i, { nhan: `Đơn giá ${to}` }))])));
    const chon = h("select", { class: "tk-o tk-o--chu", style: "width:200px", "aria-label": "Chia bậc theo" }, CHIA_BAC_THEO.map(([k, n]) => h("option", { value: k, selected: k === t.kieu }, n)));
    goc.replaceChildren(
      h("div", { style: "padding:var(--sp-3) var(--sp-4);border-bottom:1px solid var(--rule-hair)" },
        dongForm("Chia bậc theo", "Máy dò từ trên xuống, bậc nào khớp trước thì ăn giá bậc đó. Ô giá trống là tổ không chạy bậc này.", chon)),
      bang(dau, dong),
      h("div", { style: "padding:var(--sp-2) var(--sp-4) var(--sp-3)" }, h("button", { type: "button", class: "tk-btn tk-btn--nho", onclick: () => {
        const mo = { ten: `Bậc ${cd.bac.length + 1}`, cd: cd.to.map(() => null), dg: cd.to.map(() => null) };
        if (t.kieu === "tick") mo.dk = Object.fromEntries(t.cot.map((c) => [c, "khong"]));
        if (t.kieu === "so") { mo.tu = null; mo.den = null; }
        cd.bac.push(mo); ve(); baoDoi();
      } }, "＋ Thêm bậc")));
  };
  ve();
  return goc;
}

/** Khối 3: phụ thu theo tuỳ chọn. */
function khoiPhuThu(cd) {
  const goc = h("div");
  const nutThem = () => h("div", { style: "padding:var(--sp-2) var(--sp-4) var(--sp-3)" }, h("button", { type: "button", class: "tk-btn tk-btn--nho", onclick: () => {
    cd.phuThu.push({ ten: "Khoản mới", tc: cd.tuyChon[0].ma, theo: "lan", gia: cd.to.map(() => null) }); ve(); baoDoi();
  } }, "＋ Thêm phụ thu"));
  const ve = () => {
    if (!cd.phuThu.length) { goc.replaceChildren(h("div", { class: "tk-trong" }, "Công đoạn này chưa có phụ thu."), nutThem()); return; }
    const dau = h("tr", null, h("th", null, "Khoản phụ thu"), h("th", null, "Thợ nhập bằng"), h("th", null, "Cộng khi"), h("th", null, "Tính theo"),
      cd.to.map((to, i) => h("th", { class: "so" + (i === 0 ? " trai" : "") }, `Cộng thêm ${to}`)));
    const dong = cd.phuThu.map((p) => {
      const tc = cd.tuyChon.find((x) => x.ma === p.tc);
      const dk = p.tu !== undefined
        ? h("span", { style: "display:inline-flex;gap:6px;align-items:center" }, "từ", h("span", { style: "width:88px;display:inline-block" }, oSo(p, "tu", { hau: "", nhan: "Từ" })), "đến", h("span", { style: "width:88px;display:inline-block" }, oSo(p, "den", { hau: "", nhan: "Đến" })))
        : h("span", { class: "tk-phu" }, tc.kieu === "tick" ? "Thợ tick" : "Từ 1 trở lên");
      return h("tr", null, h("td", null, oChu(p, "ten", "Khoản phụ thu")),
        h("td", null, h("span", { class: "tk-the" }, tc.kieu === "tick" ? "Tick ô" : "Gõ số")), h("td", null, dk),
        h("td", null, h("span", { class: "tk-the" }, p.theo === "to" ? `Mỗi ${cd.donVi}` : "Mỗi lần")),
        cd.to.map((to, i) => h("td", { class: i === 0 ? "trai" : "" }, oSo(p.gia, i, { nhan: `${p.ten} ${to}` }))));
    });
    goc.replaceChildren(bang(dau, dong), nutThem());
  };
  ve();
  return goc;
}

/** Khối 4: hệ số nhân. */
function khoiHeSo(cd) {
  if (!cd.heSo.length) return h("div", { class: "tk-trong" }, "Công đoạn này không có hệ số nhân.");
  const dau = h("tr", null, h("th", null, "Khi thợ tick"), h("th", { class: "so" }, "Nhân"), h("th", null, "Nhân vào"), h("th", null, "Ghi chú"));
  const dong = cd.heSo.map((x) => h("tr", null,
    h("td", null, cd.tuyChon.find((t) => t.ma === x.tc).ten),
    h("td", { class: "so" }, h("span", { style: "width:90px;display:inline-block" }, oSo(x, "he", { hau: "×", nhan: "Hệ số" }))),
    h("td", null, oChon(x, "nhan", [["dong", "Cả dòng tiền"], ["sl", "Số lượng ghi"]])),
    h("td", null, x.boNeuGomUv ? oTick(x, "boNeuGomUv", "Không nhân khi giá bậc đã gồm UV") : h("span", { class: "tk-mo" }, "Không có"))));
  return bang(dau, dong);
}

/** Khối 5: tiền canh chia số lần chạy. */
function khoiCanh(cd) {
  if (!cd.canh) return h("div", { class: "tk-trong" }, "Công đoạn này không có tiền canh máy.");
  const c = cd.canh;
  return h("div", null,
    dongForm("Tiền canh mỗi lệnh", "Chia đều cho số lần chạy của lệnh.", cd.to.map((to, i) => h("span", { style: "width:170px;display:inline-block" }, h("div", { class: "tk-phu" }, to), oSo(c.gia, i, { nhan: `Tiền canh ${to}` })))),
    dongForm("Số lần chạy", "Thợ gõ ở lần ghi.", h("span", { class: "tk-the" }, "Gõ số")),
    dongForm("Không ăn canh", "Thợ tick thì lần ghi này không có tiền canh.", h("span", { class: "tk-the" }, "Tick ô")));
}

/** Khối 6: việc phát sinh, cùng kiểu bảng giá theo tổ. */
function khoiPhatSinh(cd) {
  if (!cd.phatSinh.length) return h("div", { class: "tk-trong" }, "Công đoạn này chưa có việc phát sinh.");
  const dau = h("tr", null, h("th", null, "Việc phát sinh"), h("th", null, "Cách tính"), cd.to.map((to, i) => h("th", { class: "so" + (i === 0 ? " trai" : "") }, `Giá ${to}`)));
  const dong = cd.phatSinh.map((p) => h("tr", null, h("td", null, p.ten), h("td", null, h("span", { class: "tk-the" }, p.cach)),
    cd.to.map((to, i) => h("td", { class: i === 0 ? "trai" : "" }, oSo(p.gia, i, { nhan: `${p.ten} ${to}` })))));
  return bang(dau, dong);
}

/** Vỏ khối đánh số. */
function vo(so, ten, goi, than, { bangRong = false } = {}) {
  return h("section", { class: "tk-khoi" },
    h("div", { class: "tk-khoi__dau" }, h("span", { class: "tk-khoi__so" }, so), h("span", { class: "tk-khoi__ten" }, ten), h("span", { class: "tk-khoi__goi" }, goi)),
    h("div", { class: "tk-khoi__than" + (bangRong ? " tk-khoi__than--bang" : "") }, than));
}
