// Chương 6: Thuê gia công, một danh sách (spec 2026-12-24). GHI DỮ LIỆU THẬT, chỉ chạy trên DB thử.
// Chạy lần lượt BUOC=1, 2, 2b, 3 trên cùng một DB. DB cần: hai lệnh Nháp hay Sẵn sàng đặt trọn gói được (`TRON`, `GIAY`),
// một việc một phần có vật tư xưởng cấp và tổ trước đã giao sang (`CO_VAT_TU`), một việc tổ trước đã giao
// sang (`CO_HANG`), một lệnh có bước thuê ngoài chưa đặt (`MOT_PHAN`).
// BUOC=1: hộp Thuê gia công trọn gói rồi bấm xác nhận cho `TRON` và `GIAY`; khối Thuê gia công trên `TRON`.
// BUOC=2: màn Thuê gia công: hộp Đặt nhà, Mang đi, Nhận về (đều lưu), danh sách.
// BUOC=2b: ngăn chi tiết và hộp Lập phiếu chi, không ghi dữ liệu.
// BUOC=3: khối Thuê gia công chỉ xem trên `CO_VAT_TU`.
import { moLenh } from "./c03-ra-lenh.mjs";
const BUOC = process.env.BUOC || "1";
const { TRON = "LSX26-0006", GIAY = "LSX26-0017", CO_VAT_TU = "LSX26-0005", CO_HANG = "LSX26-0021" } = process.env;
const NHA = process.env.NHA || "Cán màng Minh Phát";

export default async ({ page, chup, khoanh, xoaKhoanh, mo }) => {
  page.setDefaultTimeout(12000);
  // Nạp lại màn thì mất thẻ style, nên ẩn thông báo ngay trước mỗi lần chụp.
  const anThongBao = () => page.addStyleTag({ content: ".apx-toastwrap{display:none!important}" });
  // Ô số có đơn vị đứng cạnh: khoanh cả khung, không cắt ngang chữ đơn vị.
  const khung = (o) => o.locator("xpath=..");
  const vung = async (loc, pad = 12) => {
    const r = await loc.boundingBox();
    return { x: Math.max(0, r.x - pad), y: Math.max(0, r.y - pad), width: r.width + 2 * pad, height: r.height + 2 * pad };
  };
  const main = page.locator("main").first();
  const hop = page.locator("form[role=dialog]");
  const dong = (ma) => main.locator("table tbody tr").filter({ hasText: ma });
  const bam = async (ma, nut) => {
    await dong(ma).getByRole("button", { name: nut, exact: true }).first().click();
    await hop.waitFor();
    await page.waitForTimeout(800);
  };
  const luu = async () => {
    await hop.locator("button[type=submit]").click();
    await hop.waitFor({ state: "detached" });
    await page.waitForTimeout(1200);
  };
  const chonNha = async () => {
    const o = hop.getByRole("button", { name: "Nhà gia công", exact: true });
    await o.click();
    const co = page.getByRole("option", { name: NHA });
    await page.waitForTimeout(400);
    if (await co.count()) await co.first().click();
    else {
      await page.getByLabel("Tìm nhà gia công").pressSequentially(NHA, { delay: 15 });
      await page.waitForTimeout(400);
      await page.locator(".cdv__them").click();
    }
    await page.waitForTimeout(800);
    return o;
  };
  const chupKhoi = async (ten) => {
    const k = page.locator("section.tgc-khoi").first();
    await k.scrollIntoViewIfNeeded();
    await page.waitForTimeout(700);
    const d = k.locator(".tgc-khoi__dong").first();
    await khoanh([
      { loc: d.locator(".tgc-khoi__viec + *") },
      { loc: d.locator(".tgc-khoi__nha").or(d.locator(".tgc-khoi__so")).first() },
      { loc: d.getByRole("button", { name: "Xem ở Thuê gia công" }) },
      ...((await d.getByRole("button", { name: "Huỷ trọn gói" }).count())
        ? [{ loc: d.getByRole("button", { name: "Huỷ trọn gói" }) }] : []),
    ]);
    await chup(ten, await vung(k));
    await xoaKhoanh();
  };

  const nganVaPhieuChi = async () => {
    await dong(CO_VAT_TU).locator("td").nth(2).click();
    const ngan = page.locator(".kt-ngan").last();
    await ngan.waitFor();
    await page.waitForTimeout(1200);
    await khoanh([
      { loc: ngan.getByRole("button", { name: "Sửa giá, hẹn về" }) },
      { loc: ngan.getByText("Nhà gia công", { exact: true }).first().locator("xpath=../..") },
      { loc: ngan.getByRole("tab", { name: "Các lần ghi" }) },
      { loc: ngan.getByRole("button", { name: "Huỷ", exact: true }) },
    ]);
    const n = await ngan.boundingBox();
    const bang = await ngan.locator("table").last().boundingBox();
    await chup("khsx-57-ngan-viec", { x: n.x, y: n.y, width: n.width, height: bang.y + bang.height + 24 - n.y });
    await xoaKhoanh();
    await page.keyboard.press("Escape");
    await page.waitForTimeout(600);

    await dong(CO_HANG).getByRole("button", { name: "Lập phiếu chi" }).click();
    const chi = page.locator("[role=dialog]:visible").last();
    await chi.waitFor();
    await page.waitForTimeout(1500);
    await chup("khsx-58-lap-phieu-chi", await vung(chi, 20));
  };

  if (BUOC === "1") {
    for (const ma of [TRON, GIAY]) {
      await moLenh(page, mo, ma);
      await page.locator("button:visible").filter({ hasText: /Thuê gia công trọn gói/ }).first().click();
      const d = page.locator("[role=dialog]:visible, [role=alertdialog]:visible").last();
      await d.waitFor();
      await page.waitForTimeout(600);
      const nut = d.getByRole("button", { name: "Thuê gia công trọn gói" });
      if (ma === TRON) {
        await khoanh([{ loc: nut }]);
        await chup("khsx-51-dat-tron-goi", await vung(d, 20));
        await xoaKhoanh();
      }
      await nut.click();
      await page.waitForTimeout(3000);
      if (ma === TRON) await chupKhoi("khsx-52-tron-goi-sau-dat");
    }
    return;
  }

  if (BUOC === "3") {
    await moLenh(page, mo, CO_VAT_TU);
    await chupKhoi("khsx-50-gia-cong-mot-phan");
    return;
  }

  await mo("thue-gia-cong");
  await page.waitForTimeout(1500);
  await anThongBao();

  if (BUOC === "2b") return void (await nganVaPhieuChi());

  // Đặt nhà: chụp hộp của việc trọn gói xưởng cấp giấy vì đủ mọi ô nhất.
  await bam(GIAY, "Đặt nhà");
  const oNha = await chonNha();
  const gia = hop.locator("input[aria-label^='Đơn giá']").first();
  await gia.fill("5000");
  await hop.getByText("Xưởng cấp giấy", { exact: true }).click();
  await page.waitForTimeout(400);
  await khoanh([
    { loc: oNha },
    { loc: khung(hop.locator("[aria-label='Ngày hẹn về']").first()) },
    { loc: khung(gia) },
    { loc: hop.getByText("Xưởng cấp giấy", { exact: true }) },
    { loc: hop.locator("button[type=submit]") },
  ]);
  await chup("khsx-54-dat-nha", await vung(hop, 20));
  await xoaKhoanh();
  await luu();
  for (const [ma, so] of [[TRON, "350"], [CO_VAT_TU, "600"], [CO_HANG, "450"]]) {
    await bam(ma, "Đặt nhà");
    await chonNha();
    await hop.locator("input[aria-label^='Đơn giá']").first().fill(so);
    await luu();
  }

  // Một việc đi hết vòng để danh sách có đủ tình trạng.
  await bam(CO_HANG, "Mang đi");
  await luu();
  await bam(CO_HANG, "Nhận về");
  await luu();

  await page.mouse.move(5, 5);
  await anThongBao();
  await khoanh([
    { loc: main.locator(".lds-flt").first() },
    { loc: khung(main.getByLabel("Tìm việc thuê gia công")) },
    { loc: dong(CO_VAT_TU).locator("input[type=checkbox]") },
    { loc: dong(CO_VAT_TU).locator("[class*=chip]").first() },
    { loc: dong(CO_VAT_TU).getByRole("button", { name: "Mang đi" }) },
  ]);
  const b = await main.boundingBox();
  const cuoi = await main.locator("table tbody tr").last().boundingBox();
  await chup("khsx-53-danh-sach", { x: b.x, y: b.y, width: b.width, height: cuoi.y + cuoi.height + 16 - b.y });
  await xoaKhoanh();

  await bam(CO_VAT_TU, "Mang đi");
  const hang = hop.locator("table tbody tr");
  await khoanh([
    { loc: hang.first() },
    { loc: khung(hop.locator("input[aria-label^='Kho xuất']").first()) },
    { loc: hop.locator("button[type=submit]") },
  ]);
  await chup("khsx-55-mang-di", await vung(hop, 20));
  await xoaKhoanh();
  await luu();

  await bam(CO_VAT_TU, "Nhận về");
  const dat = hop.getByLabel(/^Số đạt/).first();
  const du = Number((await dat.inputValue()).replace(/\D/g, ""));
  await dat.fill(String(Math.floor(du * 0.9)));
  await page.waitForTimeout(500);
  await khoanh([
    { loc: khung(dat) },
    { loc: khung(hop.getByLabel(/^Số hỏng/).first()) },
    { loc: hop.getByText("Còn về tiếp", { exact: true }).locator("xpath=../..") },
    { loc: hop.locator("button[type=submit]") },
  ]);
  await chup("khsx-56-nhan-ve", await vung(hop, 20));
  await xoaKhoanh();
  await hop.getByText("Còn về tiếp", { exact: true }).click();
  await luu();
};
