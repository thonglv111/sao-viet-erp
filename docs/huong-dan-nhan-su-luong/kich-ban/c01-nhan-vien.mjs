// Việc của mỗi nhân viên, chụp cỡ điện thoại (CHUP_RONG=390 CHUP_CAO=844), đăng nhập thợ in.
// GHI DỮ LIỆU THẬT: gửi đơn nghỉ, phiếu tăng ca, phiếu về sớm, yêu cầu chỉnh công, đề nghị tạm ứng.
// BUOC=cham | cong | vang | nghi | tangca | tamung | doncho (đơn nghỉ đang chờ) | huy (sau khi tổ trưởng duyệt) | phieu (sau khi công bố lương) | hoso | denghi
const B = process.env.BUOC;
export default async ({ page: p, chup, khoanh, mo }) => {
  const nut = (t) => p.getByRole("button", { name: t }).filter({ visible: true });
  const cho = (ms = 700) => p.waitForTimeout(ms);
  if (B === "cham") {
    await mo("cham-cong"); await p.getByText("Trong vùng").first().waitFor();
    await khoanh([{ loc: p.getByText("Trong vùng").first() }, { loc: nut(/CHẤM (VÀO|RA)/).first(), pad: 0 }, { loc: p.getByText(/máy chấm công/).first() }, { loc: nut("Lịch sử chấm công") }]);
    await chup("ns-01-cham-cong");
  }
  if (B === "cong") {
    await mo("cham-cong"); await p.locator("button").filter({ hasText: /^\s*Công của tôi\s*$/ }).first().click(); await cho(1500);
    await p.getByText("22", { exact: true }).first().click(); await cho();
    await nut(/Xin chỉnh công/).last().evaluate((e) => e.scrollIntoView({ block: "center" })); await cho(300);
    await khoanh([{ loc: p.getByText("22", { exact: true }).first().locator("xpath=..") }, { loc: nut(/Xin chỉnh công/).last() }]);
    await chup("ns-02-cong-cua-toi");
    await nut(/Xin chỉnh công/).last().click(); await cho();
    console.log((await p.locator("[role=dialog]").last().innerText()).replace(/\n+/g, " | "));
    await nut("Quên chấm").click(); await cho(300);
    await p.locator("[role=dialog] input").first().click(); await p.locator("[role=dialog] input").first().fill("16:35"); await p.keyboard.press("Tab"); await cho(300);
    await khoanh([{ loc: nut("Chấm ra") }, { loc: p.locator("[role=dialog] input").first() }, { loc: nut("Quên chấm") }, { loc: nut(/Gửi nhân sự duyệt/) }]);
    await chup("ns-03-chinh-cong");
    await nut(/Gửi nhân sự duyệt/).click(); await cho(1200);
    console.log((await p.locator("body").innerText()).replace(/\n+/g, " | ").slice(0, 900));
  }
  const hop = p.locator("[role=dialog]").first();
  const o = (i) => hop.locator("input:not([type=checkbox])").nth(i);
  const go = async (i, v) => { await o(i).click(); await o(i).fill(v); await p.keyboard.press("Tab"); await cho(300); };
  const gui = async (t) => { await hop.getByRole("button", { name: t }).click(); await cho(1300); if (await p.locator("[role=dialog]").count()) console.log("CÒN HỘP", (await hop.innerText()).replace(/\n+/g, " | ").slice(0, 500)); };
  if (B === "vang") {
    await mo("cham-cong"); await nut(/Đi muộn/).first().click(); await cho(1000);
    await nut(/Xin đi muộn/).first().click(); await cho();
    await go(0, "28/12/2026"); await hop.getByRole("button", { name: "Về sớm", exact: true }).click(); await cho(400);
    await go(1, "15:30"); await go(2, "16:30"); await o(3).fill("Đón con"); await cho(300);
    console.log(await hop.locator("input").evaluateAll((e) => e.map((x) => x.type + "=" + x.value)), (await hop.innerText()).replace(/\n+/g, " | "));
    await khoanh([{ loc: o(0) }, { loc: hop.getByRole("button", { name: "Về sớm", exact: true }) }, { loc: o(1) }, { loc: hop.getByRole("button", { name: "Gửi phiếu" }) }]);
    await chup("ns-04-ve-som"); await gui("Gửi phiếu");
  }
  if (B === "nghi") {
    await mo("nghi-phep"); await khoanh([{ loc: nut("Xin nghỉ phép").first() }, { loc: p.getByText("còn 10/12 ngày").first(), pad: 5 }, { loc: nut(/Chờ duyệt/).first() }]); await chup("ns-05-nghi-phep");
    await nut("Xin nghỉ phép").first().click(); await cho();
    await hop.locator("select").first().selectOption({ index: 1 });
    await go(0, "30/12/2026"); await go(1, "30/12/2026");
    await hop.locator("textarea").fill("Đưa con đi khám"); await cho();
    await khoanh([{ loc: hop.locator("select").first() }, { loc: o(0) }, { loc: o(1) }, { loc: hop.getByRole("button", { name: "Gửi đơn xin nghỉ" }) }]);
    await chup("ns-06-don-nghi"); await gui("Gửi đơn xin nghỉ");
  }
  if (B === "tangca") {
    await mo("tang-ca"); await nut(/Gửi phiếu/).first().click(); await cho();
    await go(0, "26/12/2026"); await go(1, "17:00"); await go(2, "19:00"); await o(3).fill("In hộp bánh Tết"); await cho(300);
    await khoanh([{ loc: o(0) }, { loc: o(1) }, { loc: o(2) }, { loc: hop.getByRole("button", { name: "Gửi phiếu" }) }]);
    await chup("ns-07-tang-ca"); await gui("Gửi phiếu");
  }
  if (B === "tamung") {
    await mo("luong"); await nut("Tạm ứng của tôi").first().click(); await cho();
    await nut(/Đề nghị tạm ứng/).first().click(); await cho();
    console.log(await hop.locator("input").evaluateAll((e) => e.map((x) => x.type + "=" + x.value)));
    const tien = hop.locator("input").filter({ visible: true }).nth(1); await tien.click(); await p.keyboard.press("Control+a"); await p.keyboard.type("2000000"); await hop.locator("input").filter({ visible: true }).nth(2).fill("Đóng học phí cho con"); await cho(300);
    await khoanh([{ nhan: "Kỳ lương" }, { loc: tien }, { loc: hop.getByText(/đủ điều kiện/i).first(), pad: 6 }, { loc: hop.getByRole("button", { name: "Gửi đề nghị" }) }]);
    await chup("ns-08-tam-ung"); await gui("Gửi đề nghị"); await chup("ns-09-tam-ung-da-gui");
  }
  if (B === "doncho") {
    await mo("nghi-phep"); await p.getByText("Đưa con đi khám").filter({ visible: true }).first().click(); await cho(2500);
    await khoanh([{ loc: nut("Rút lại").last() }]); await chup("ns-09-don-cho");
  }
  if (B === "huy") {
    await mo("nghi-phep"); await p.getByText("Đưa con đi khám").filter({ visible: true }).first().click(); await cho(2500);
    await khoanh([{ loc: nut(/Xin hủy/).last() }]); await chup("ns-10-xin-huy");
    await nut(/Xin hủy/).last().click(); await cho();
    const h = p.locator(".cdlg-overlay,[role=alertdialog],[role=dialog]").last(); console.log((await h.innerText()).replace(/\n+/g, " | ").slice(0, 400));
    await h.locator("textarea").fill("Lịch khám dời sang tháng sau");
    await h.getByRole("button", { name: /Gửi|Xin hủy/ }).last().click(); await cho(2000); await chup("ns-11-da-xin-huy");
  }
  if (B === "phieu") { await mo("luong"); await cho(1200); const c = p.getByTitle("Xem phiếu lương cá nhân"); if (await c.count()) await c.first().click(); await cho(1500); console.log((await p.locator("body").innerText()).replace(/\n+/g, " | ").slice(250, 2600)); await chup("ns-12-phieu-luong"); }
  if (B === "hoso") { await mo("ho-so-cua-toi"); await cho(1500); console.log((await p.locator("body").innerText()).replace(/\n+/g, " | ").slice(250, 1800)); await chup("ns-13-ho-so"); }
  if (B === "denghi") { await mo("ho-so-cua-toi"); await cho(1200); await nut("Gửi đề nghị").first().click(); await cho(1000); const h = p.locator("[role=dialog]").last();
    const o = (t) => h.locator("label,div").filter({ hasText: new RegExp("^\\s*" + t) }).locator("input,textarea").first();
    await o("Số tài khoản").fill("0004100654321"); await o("Lý do đề nghị").fill("Đổi tài khoản nhận lương"); await o("Số tài khoản").scrollIntoViewIfNeeded(); await cho(400);
    await khoanh([{ loc: o("Số tài khoản") }, { loc: h.getByRole("button", { name: "Gửi đề nghị" }) }]); await chup("ns-14-de-nghi-cap-nhat");
    await h.getByRole("button", { name: "Gửi đề nghị" }).click(); await cho(1500); console.log("còn hộp", await p.locator("[role=dialog]").count(), (await p.locator("body").innerText()).replace(/\n+/g, " | ").slice(700, 1100)); }
};
