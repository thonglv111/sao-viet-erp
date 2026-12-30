// Dải "TIẾP THEO: GỬI DUYỆT" đầu ngăn đơn mua (phương án B, 15/10/2026,
// docs/mockups/dieu-khoan-theo-nut-bam.html). Cọc là con số người duyệt đồng ý, nên nó nằm ngay cạnh
// nút Gửi duyệt và được gửi CÙNG lần gửi — không còn hộp "Sửa điều khoản" riêng mà người dùng phải
// tự nhớ ghé trước khi gửi.
//
// HẠN TRẢ chỉ ĐỌC (16/10/2026, docs/prd-dieu-khoan-tra-tien-theo-ncc.md): điều khoản trả thuộc nhà
// cung cấp, đơn không có điều khoản riêng — muốn đổi thì sang hồ sơ NCC. Thoả thuận riêng cho một
// đơn ghi vào Nội dung.
//
// MỘT HÀNG GỌN (user 15/10/2026: bản thẻ hai tầng "to đùng"): nợ NCC là chip nhỏ rê chuột ra số.
// Điện thoại xếp dọc, nút Gửi duyệt cuối và rộng hết hàng.
//
// Chỉ hiện ở Nháp và Bị từ chối (gửi duyệt). Chờ duyệt thì khoá, cột phải ngăn hiện số cọc đã gửi; dải chỉ
// còn khi đơn kẹt không lượt duyệt nào chạy hay bản cài không duyệt đơn mua. Bên dưới là "gửi đi sẽ qua ai".
import { useEffect, useState } from "react";
import { type PurchaseRequestRow, type SupplierCredit } from "../../../../api/client";
import { useAuth } from "../../../../auth/useAuth";
import { useTat } from "../../../../auth/permissions";
import { Button } from "../../../../components/Button";
import { DaiGuiDuyet as DaiSeQuaAi, useXemTruoc } from "../../../../components/duyet/DaiGuiDuyet";
import { Icon } from "../../../../components/Icons";
import { OGoDinhDang } from "../../../../components/OGoDinhDang";
import { money } from "../../../../utils/format";
import { moTaHanTra } from "../../don-mua-chung/hanTra";
import "../../trang-thai-mua.css";

export function DaiGuiDuyet({
  row,
  credit,
  guiBusy,
  onGui,
  onRut,
  onMoNcc,
}: {
  row: PurchaseRequestRow;
  credit?: SupplierCredit | null;
  guiBusy: boolean;
  onGui: (coc: number) => void;
  onRut: () => void;
  onMoNcc?: (supplierId: number) => void;
}) {
  const { token } = useAuth();
  // Bản cài không duyệt đơn mua (phân hệ `duyet_don_mua` tắt): nút là Chốt đơn, đơn sang Đã duyệt ngay.
  // Đơn kẹt Chờ duyệt từ trước khi tắt cũng hiện nút Chốt đơn.
  const khongDuyet = useTat()("duyet_don_mua");
  const choDuyet = row.status === "pending_approval" && !khongDuyet;
  const [coc, setCoc] = useState(String(row.deposit_expected || ""));
  useEffect(() => setCoc(String(row.deposit_expected || "")), [row.deposit_expected]);
  const [loi, setLoi] = useState<string | null>(null);

  const soCoc = Math.max(0, Math.round(Number(coc) || 0));
  const tong = row.total_estimate ?? 0;
  const cocVuot = soCoc > tong;
  const han = moTaHanTra(row.supplier_credit_days, row.supplier_debt_cutoff_day);

  // "Gửi đi sẽ qua ai": hỏi theo đơn đã lưu, cộng số cọc đang gõ.
  const xemTruoc = useXemTruoc(token ?? "", "don_mua_hang", {
    id: row.id, giaTri: { coc: soCoc }, nhip: `${row.status}:${tong}`,
    bat: !khongDuyet && (row.status === "draft" || row.status === "rejected"),
  });

  function gui() {
    if (cocVuot) {
      setLoi(`Cọc lớn hơn tổng đơn (${money(tong)}). Cọc là ứng trước một phần của chính đơn này.`);
      return;
    }
    setLoi(null);
    onGui(soCoc);
  }

  return (
    <div style={{ display: "grid", gap: 12 }}>
    <section className="mh-tiep" aria-label={choDuyet ? "Đơn đang chờ duyệt" : khongDuyet ? "Việc tiếp theo: chốt đơn" : "Việc tiếp theo: gửi duyệt"}>
      <span className="mh-tiep__nhan">
        {choDuyet ? "Đang chờ duyệt" : khongDuyet ? "Tiếp theo: chốt đơn"
          : row.status === "rejected" ? "Tiếp theo: gửi duyệt lại" : "Tiếp theo: gửi duyệt"}
      </span>
      <label
        className="mh-tiep__o"
        title={khongDuyet ? "Chốt đơn xong là khoá."
          : "Người duyệt đồng ý đúng số này, duyệt xong là khoá."}
      >
        Cọc
        <span className={`mh-dk__tien${cocVuot ? " is-loi" : ""}`}>
          <OGoDinhDang
            inputMode="numeric"
            value={soCoc > 0 ? soCoc.toLocaleString("vi-VN") : ""}
            onChange={(e) => setCoc(e.target.value.replace(/\D/g, ""))}
            placeholder="Không cọc"
            aria-label="Cọc"
            aria-invalid={cocVuot || undefined}
          />
          <span>đ</span>
        </span>
      </label>
      <span className="mh-tiep__o mh-tiep__han" title={han.phu}>
        Hạn trả
        <span className="mh-tiep__gt">{han.chinh}</span>
        {onMoNcc && row.supplier_id != null && (
          <button type="button" className="mh-lk" onClick={() => onMoNcc(row.supplier_id!)}
            title="Điều khoản trả thuộc nhà cung cấp, mọi đơn của nhà cung cấp này dùng chung.">
            Sửa ở hồ sơ nhà cung cấp
          </button>
        )}
      </span>
      {credit?.vuot_han_muc && (
        <span
          className="mh-tiep__no"
          title={`Đang nợ nhà cung cấp ${money(credit.no_hien_tai)}, vượt hạn mức ${money(credit.vuot_bao_nhieu)}. Chỉ nhắc, không chặn.`}
        >
          Vượt hạn mức nợ {money(credit.vuot_bao_nhieu)}
        </span>
      )}
      {khongDuyet && row.ket_duyet && (
        <span className="mh-tiep__o" role="status">Đơn gửi duyệt từ trước, nay không cần duyệt. Bấm Chốt đơn để đi tiếp.</span>
      )}
      <span className="mh-gian" />
      {choDuyet && row.ket_duyet ? (
        <>
          <span className="mh-tiep__o" role="status">Đơn không nằm trong lượt duyệt nào, rút về nháp rồi gửi lại.</span>
          <Button variant="secondary" loading={guiBusy} onClick={onRut}>Rút về nháp</Button>
        </>
      ) : (
        <Button variant="accent" loading={guiBusy} onClick={gui}>
          {khongDuyet ? <><Icon name="check" size={14} /> Chốt đơn</>
            : <><Icon name="send" size={14} /> {row.status === "rejected" ? "Gửi duyệt lại" : "Gửi duyệt"}</>}
        </Button>
      )}
      {loi && <small className="mh-tiep__loi" role="alert">{loi}</small>}
    </section>
    <DaiSeQuaAi xemTruoc={xemTruoc} gui={{ onGui: gui, dangGui: guiBusy }} />
    </div>
  );
}
