// Sơ đồ bình bài LIVE — vẽ tờ in ② + lưới con ③ xếp ĐÚNG engine (/api/tinh-gia/binh-bai).
// KHÔNG tự tính layout kiểu khác: gọi endpoint (debounce ~300ms) → dùng cols/rows/rotated/usable
// để hình luôn khớp số con thật. con=0 (khổ TP > khổ in) → cảnh báo đỏ "không vừa". SVG thuần,
// viewBox theo khổ (mm), token repo (rust accent), KHÔNG emoji.
import "./ImpositionDiagram.css";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, type BinhBaiOut } from "../api/client";
import { chuCon } from "../lib/chuCon";
import { useAuth } from "../auth/useAuth";

interface Props {
  khoInDai: number; // ② mm
  khoInRong: number; // ② mm
  daiTP: number; // ③ mm
  rongTP: number; // ③ mm
  /** Cao hộp (mm). > 0 thì server bình trên TẤM TRẢI và các con xếp đối đầu lồng nhau; trống/0 = như cũ. */
  caoTP?: number;
  chuaMm: number; // chừa GỘP (mm) trừ đều mỗi chiều — đường cũ, dùng khi không tách chiều
  chuaDai?: number; // chừa chiều DÀI (nhíp giấy + đuôi) — ưu tiên hơn chuaMm
  chuaRong?: number; // chừa chiều RỘNG (lề hông ×2)
  /** Hoặc đưa nguyên CÁC KHOẢN CHỪA của phiếu/quy cách → server tự tách chiều. Ưu tiên dùng cách
   *  này: nơi gọi khỏi lặp lại phép cộng của engine (đúng chỗ màn lệnh từng cộng sai). */
  chuaTho?: {
    chua_nhip?: number;   // ô đè của phiếu
    nhip_giay_mm?: number; le_hong_mm?: number; duoi_thang_mau_mm?: number;  // danh mục MÁY
  };
  soCon: number; // Số con hiện tại (có thể được đè tay)
  /** > 1 = SÁCH (gấp tay) → vẽ lưới TAY thay cho lưới con. Xem `luoiTay` bên dưới. */
  trangMoiTay?: number;
  /** TÊN đơn vị cho câu "99 con/tờ" dưới hình. Component này dùng chung Tính giá ↔ Lệnh SX, mà tên
   *  đơn vị do XƯỞNG khai trong danh mục (có thể là "cái/tờ" hay "SẢN PHẨM XONG/TỜ CHẠY MÁY") —
   *  nên nơi gọi đã đọc được đơn vị của chuỗi thì truyền xuống, hình không tự đi tra danh mục.
   *  Bỏ trống ⇒ chữ mặc định, để nơi gọi cũ không vỡ. */
  dvCon?: string;
  dvTo?: string;
}

/** Lưới của một TAY SÁCH — hỏi câu khác hẳn bình bài, nên không dùng chung đáp án được:
 *  bình bài hỏi "tờ này nhét được mấy con", tay sách thì số ô ĐÃ CHỐT (= trang mỗi tay ÷ 2),
 *  việc còn lại chỉ là xếp đúng chừng ấy ô cho vừa tờ. Lấy `con` của engine vẽ tay 16 trang
 *  là ra 16 ô trong khi đúng phải 8.
 *
 *  Thử mọi cách chia `cols × rows = oMoiMat`, cả hai hướng trang. Diện tích giấy ăn vào NHƯ NHAU
 *  ở mọi cách chia (tích cols×rows không đổi) nên KHÔNG phân xử được bằng phế liệu. Thứ tự chấm:
 *
 *   ① TRANG ĐỨNG trước — chỉ xoay 90° khi để đứng không cách nào vừa. Chấm bằng độ phủ trước
 *     rồi mới tính hướng thì tay 16 khổ 65×86 ra "2×4 xoay 90°": vẫn vừa tờ, vẫn đúng 8 ô, ăn
 *     giấy y hệt, nhưng không ai bình bài kiểu đó — thợ xếp 4×2 trang đứng.
 *   ② cùng hướng thì lấy cái phủ đều hai chiều nhất (`min(phủ ngang, phủ dọc)` lớn nhất).
 *
 *  ĐÂY LÀ HÌNH MINH HOẠ, KHÔNG PHẢI BẢN BÌNH BÀI ĐEM IN: không đánh số trang, không hướng gấp,
 *  không thớ giấy. Muốn mấy thứ đó thì phải dựng `folding_scheme` ở docs/spec-quy-tac-binh-bai.md. */
function luoiTay(
  oMoiMat: number, dungW: number, dungH: number, pieceR: number, pieceD: number,
): { cols: number; rows: number; xoay: boolean } | null {
  if (oMoiMat < 1 || dungW <= 0 || dungH <= 0 || pieceR <= 0 || pieceD <= 0) return null;
  let best: { cols: number; rows: number; xoay: boolean; phu: number } | null = null;
  for (const xoay of [false, true]) {
    for (let cols = 1; cols <= oMoiMat; cols++) {
      if (oMoiMat % cols !== 0) continue;
      const rows = oMoiMat / cols;
      const cw = xoay ? pieceD : pieceR;
      const ch = xoay ? pieceR : pieceD;
      const canW = cols * cw;
      const canH = rows * ch;
      if (canW > dungW || canH > dungH) continue;
      const phu = Math.min(canW / dungW, canH / dungH);
      if (!best || phu > best.phu) best = { cols, rows, xoay, phu };
    }
    // ① Đã có cách xếp trang ĐỨNG thì dừng — vòng `xoay = true` chỉ là phương án cứu.
    if (best) break;
  }
  return best ? { cols: best.cols, rows: best.rows, xoay: best.xoay } : null;
}

/** Ngưỡng ẩn tai: khi cạnh NGẮN của một con vẽ ra dưới chừng này (px trên màn) thì bỏ tai dán và tai
 *  chống bụi, chỉ giữ thân + hai nắp — nhiều con thì nét dày, tai chỉ làm rối. */
const NGUONG_AN_TAI_PX = 70;

/** Một con HỘP vẽ ở dạng TRẢI PHẲNG, toạ độ cục bộ: u dọc tấm_rộng (nắp | thân | nắp), v dọc tấm_dài
 *  (tai dán, rồi 4 mặt dài – rộng – dài – rộng). Mọi kích thước lấy từ server (piece_dai/piece_rong,
 *  long_mm) và props; KHÔNG tự tính lại công thức trải.
 *  Nắp đầu trái nằm trên mặt dài thứ nhất, nắp đầu phải trên mặt dài thứ hai (khác mặt nhau) để hai con
 *  quay 180° lồng được vào nhau; tai chống bụi nằm trên hai mặt rộng. */
function HopTrai({ td, tr, dai, rong, cao, anTai, longT = false, longP = false }: {
  td: number; tr: number; dai: number; rong: number; cao: number; anTai: boolean;
  /** Đầu trái / phải có con khác lồng vào: ở đầu đó chỉ vẽ nắp, không vẽ tai chống bụi (dao cắt không chồng). */
  longT?: boolean; longP?: boolean;
}) {
  const L = Math.max((tr - cao) / 2, 0); // phần nắp = phần lồng (server: 0,9 × rộng)
  const tai = Math.max(td - 2 * (dai + rong), 0); // tai dán
  const x1 = L, x2 = L + cao;
  const P = [tai, tai + dai, tai + dai + rong, tai + 2 * dai + rong, td]; // mép các mặt dọc v
  const nap = 0.55 * L, taiB = 0.4 * L, bo = 0.16 * L, xien = Math.min(0.14 * L, rong / 4);
  const taiXien = Math.min(tai / 2, 0.14 * L);
  const nets: JSX.Element[] = [];
  const path = (key: string, d: string) => nets.push(<path key={key} className="tg-imp__net" d={d} />);
  // Thân
  nets.push(<rect key="than" className="tg-imp__net" x={x1} y={P[0]} width={cao} height={td - tai} />);
  if (!anTai && tai > 0) {
    path("taidan", `M${x1} ${P[0]} L${x1 + taiXien * 1.2} 0 L${x2 - taiXien * 1.2} 0 L${x2} ${P[0]} Z`);
  }
  // Đầu trái: nắp trên mặt 1 (dài)
  path("napT", `M${x1} ${P[0]} L${x1 - nap} ${P[0]} Q${x1 - L} ${P[0]} ${x1 - L} ${P[0] + bo} L${x1 - L} ${P[1] - bo} Q${x1 - L} ${P[1]} ${x1 - nap} ${P[1]} L${x1} ${P[1]} Z`);
  // Đầu phải: nắp trên mặt 3 (dài)
  path("napP", `M${x2} ${P[2]} L${x2 + nap} ${P[2]} Q${x2 + L} ${P[2]} ${x2 + L} ${P[2] + bo} L${x2 + L} ${P[3] - bo} Q${x2 + L} ${P[3]} ${x2 + nap} ${P[3]} L${x2} ${P[3]} Z`);
  if (!anTai) {
    // Tai chống bụi trên hai mặt rộng (mặt 2 và mặt 4); đầu đang lồng với con khác thì bỏ tai
    [[P[1], P[2]], [P[3], P[4]]].forEach(([a, c], i) => {
      if (!longT) path(`tdT${i}`, `M${x1} ${a} L${x1 - taiB} ${a + xien} L${x1 - taiB} ${c - xien} L${x1} ${c} Z`);
      if (!longP) path(`tdP${i}`, `M${x2} ${a} L${x2 + taiB} ${a + xien} L${x2 + taiB} ${c - xien} L${x2} ${c} Z`);
    });
  }
  return (
    <>
      {nets}
      {[P[1], P[2], P[3]].map((y) => (
        <line key={y} className="tg-imp__gap" x1={x1} y1={y} x2={x2} y2={y} />
      ))}
      <line className="tg-imp__gap" x1={x1 - nap} y1={P[0]} x2={x1 - nap} y2={P[1]} />
      <line className="tg-imp__gap" x1={x2 + nap} y1={P[2]} x2={x2 + nap} y2={P[3]} />
    </>
  );
}

export function ImpositionDiagram({
  khoInDai, khoInRong, daiTP, rongTP, caoTP = 0, chuaMm,
  chuaDai, chuaRong, chuaTho, soCon, trangMoiTay = 1,
  dvCon = chuCon(), dvTo = "tờ",
}: Props) {
  const { token } = useAuth();
  // Máy chủ từ chối (403) thì nói ra, không vẽ tờ in trắng.
  const [tuChoi, setTuChoi] = useState(false);
  const [lay, setLay] = useState<BinhBaiOut | null>(null);
  const [pending, setPending] = useState(false);
  const seq = useRef(0);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [svgPx, setSvgPx] = useState({ w: 0, h: 0 }); // kích thước SVG trên màn, để biết con vẽ ra to hay nhỏ

  const ready = khoInDai > 0 && khoInRong > 0 && daiTP > 0 && rongTP > 0;

  useEffect(() => {
    if (!token || !ready) {
      setLay(null);
      return;
    }
    setPending(true);
    const my = ++seq.current;
    const h = window.setTimeout(() => {
      api.tinhGia
        .binhBai(token, {
          kho_in_dai: khoInDai,
          kho_in_rong: khoInRong,
          dai_thanh_pham: daiTP,
          rong_thanh_pham: rongTP,
          ...(caoTP > 0 ? { cao_thanh_pham: caoTP } : {}),
          chua_mm: chuaMm,
          chua_dai_mm: chuaDai,
          chua_rong_mm: chuaRong,
          ...(chuaTho ?? {}),
        })
        .then((res) => {
          if (my === seq.current) {
            setLay(res);
            setTuChoi(false);
            setPending(false);
          }
        })
        .catch((e) => {
          if (my === seq.current) {
            setTuChoi((e as { status?: number } | null)?.status === 403);
            setLay(null);
            setPending(false);
          }
        });
    }, 300);
    return () => window.clearTimeout(h);
    // `chuaTho` là object → so bằng CHUỖI, không thì mỗi lần render lại là một tham chiếu mới và
    // effect bắn liên tục (debounce 300ms không cứu nổi).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, ready, khoInDai, khoInRong, daiTP, rongTP, caoTP, chuaMm, chuaDai, chuaRong,
      JSON.stringify(chuaTho ?? null)]);

  useLayoutEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const doDo = () => {
      const r = el.getBoundingClientRect();
      setSvgPx((o) => (Math.abs(o.w - r.width) < 1 && Math.abs(o.h - r.height) < 1 ? o : { w: r.width, h: r.height }));
    };
    doDo();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(doDo);
    ro.observe(el);
    return () => ro.disconnect();
    // Chỉ đo lại khi thẻ svg được gắn mới; đổi kích thước thì ResizeObserver báo. Đo sau mỗi lần vẽ
    // từng làm sập trang lệnh ("Maximum update depth exceeded") khi thu màn hay đổi tab.
  }, [ready, tuChoi]);

  // Chưa đủ khổ → khối hướng dẫn.
  if (!ready) {
    return (
      <div className="tg-imp tg-imp--empty">
        <ImpIcon />
        <p className="tg-imp__hint">Nhập khổ tờ in và khổ thành phẩm để xem sơ đồ bình bài.</p>
      </div>
    );
  }

  if (tuChoi) {
    return (
      <div className="tg-imp tg-imp--empty">
        <ImpIcon />
        <p className="tg-imp__hint">Bạn không có quyền xem sơ đồ bình khổ.</p>
      </div>
    );
  }

  // ── Kích thước vẽ theo mm (viewBox = khổ tờ in) ──
  // Trục X = chiều RỘNG (②), trục Y = chiều DÀI (②) — khớp cols=RỘNG / rows=DÀI của engine.
  const W = khoInRong;
  const H = khoInDai;
  const pad = Math.max(W, H) * 0.04;
  // Chừa vẽ lấy THEO CHIỀU từ chính engine (`chua_dai`/`chua_rong`) — chia đôi về hai biên.
  const insetY = (lay ? Math.max(0, lay.chua_dai) : 0) / 2; // trục Y = chiều DÀI
  const insetX = (lay ? Math.max(0, lay.chua_rong) : 0) / 2; // trục X = chiều RỘNG

  // Kích thước 1 ô trên trục vẽ (X=rộng, Y=dài) = đúng thành phẩm, con xếp sát nhau (bleed và
  // khe cắt gỡ 07/11/2026). Nhánh dự phòng: lưới tay vẽ được TRƯỚC khi /binh-bai trả lời.
  const pieceD = lay?.piece_dai ?? daiTP;
  const pieceR = lay?.piece_rong ?? rongTP;

  const toKho = dvTo || "in";
  const moiTo = dvTo || "khổ in";

  // ── SÁCH: lưới TAY, không phải lưới con ──
  const laTay = trangMoiTay > 1;
  const oMoiMat = laTay ? Math.max(1, Math.ceil(trangMoiTay / 2)) : 0; // tay in 2 mặt → chia đôi
  const tay = laTay
    ? luoiTay(oMoiMat, Math.max(W - (lay?.chua_rong ?? 0), 0), Math.max(H - (lay?.chua_dai ?? 0), 0),
              pieceR, pieceD)
    : null;

  const cols = laTay ? tay?.cols ?? 0 : lay?.cols ?? 0;
  const rows = laTay ? tay?.rows ?? 0 : lay?.rows ?? 0;
  const rotated = laTay ? !!tay?.xoay : !!lay?.rotated;
  // Số ô VẼ: tay sách luôn đủ `oMoiMat` (không có chuyện xếp thiếu trang), tờ rời theo engine.
  const con = laTay ? (tay ? oMoiMat : 0) : lay?.con ?? 0;
  const cellW = rotated ? pieceD : pieceR; // theo trục X (rộng ②)
  const cellH = rotated ? pieceR : pieceD; // theo trục Y (dài ②)

  // Bình bài xếp KÍN nên vẽ từ mép chừa là đúng. Tay sách thì số ô chốt cứng, thường chỉ ăn
  // nửa tờ — vẽ từ góc sẽ ra một khối lệch trông như hình vẽ hỏng, nên căn giữa vùng khả dụng.
  const canhX =
    laTay && con > 0
      ? Math.max((W - insetX * 2 - cols * cellW) / 2, 0)
      : 0;
  const canhY =
    laTay && con > 0
      ? Math.max((H - insetY * 2 - rows * cellH) / 2, 0)
      : 0;

  // XẾP ĐỐI ĐẦU (hộp có cao): dọc trục `long_truc` các con xen xuôi/ngược, con sau chồng lên con
  // trước đúng phần lồng — bước nhảy = cạnh tấm − lồng. Không lồng (long_mm = 0) thì bước = cạnh, như cũ.
  const longMm = !laTay && lay?.long_truc ? Math.max(lay.long_mm ?? 0, 0) : 0;
  const longTruc = longMm > 0 ? lay?.long_truc : null; // "rong" → trục X, "dai" → trục Y
  // HỘP: server trả cao_tp > 0 ⇒ mỗi con vẽ thành hình hộp trải phẳng (kể cả khi chỉ có 1 con, chưa lồng).
  const laHop = !laTay && (lay?.cao_tp ?? 0) > 0 && caoTP > 0;
  const hopDai = lay?.piece_dai ?? 0; // tấm_dài (server)
  const hopRong = lay?.piece_rong ?? 0; // tấm_rộng (server)
  const heSoPx = svgPx.w > 0 && svgPx.h > 0 ? Math.min(svgPx.w / (W + pad * 2), svgPx.h / (H + pad * 2)) : 0;
  const anTai = laHop && heSoPx > 0 && Math.min(cellW, cellH) * heSoPx < NGUONG_AN_TAI_PX;
  const buocX = longTruc === "rong" ? cellW - longMm : cellW;
  const buocY = longTruc === "dai" ? cellH - longMm : cellH;
  const pieces: { x: number; y: number; used: boolean; nguoc: boolean; longT: boolean; longP: boolean }[] = [];
  const soTrenTruc = longTruc === "rong" ? cols : longTruc === "dai" ? rows : 1;
  if (con > 0) {
    let index = 0;
    for (let r = 0; r < rows; r++) {
      for (let cix = 0; cix < cols; cix++) {
        const thuTuTrenTruc = longTruc === "rong" ? cix : longTruc === "dai" ? r : 0;
        pieces.push({
          x: insetX + canhX + cix * buocX,
          y: insetY + canhY + r * buocY,
          used: laTay || index < soCon,
          nguoc: thuTuTrenTruc % 2 === 1,
          // Nắp lồng luôn nằm dọc trục u của tấm: đầu phải (u lớn) của con xuôi nhìn về phía con sau,
          // con ngược thì đảo lại. Có láng giềng ở phía đó nghĩa là đầu ấy đang lồng.
          ...(() => {
            const coTruoc = thuTuTrenTruc > 0, coSau = thuTuTrenTruc < soTrenTruc - 1;
            const nguoc = thuTuTrenTruc % 2 === 1;
            return { longT: nguoc ? coSau : coTruoc, longP: nguoc ? coTruoc : coSau };
          })(),
        });
        index++;
      }
    }
  }
  // Đánh số ô = số con thứ mấy. Tay sách KHÔNG đánh: 1..8 ở đây dễ bị đọc nhầm thành số TRANG,
  // mà thứ tự trang thật thì phụ thuộc kiểu gấp — thứ hình này không biết và không hứa.
  const showIndex = !laTay && con > 0 && con <= 24;
  // Phần tờ thật sự dùng — tay 16 trên tờ chứa nổi 32 thì con số này rơi xuống ~50%, nhìn là biết.
  const phuTay =
    laTay && tay && W > 0 && H > 0
      ? Math.round(((oMoiMat * cellW * cellH) / ((W - (lay?.chua_rong ?? 0)) * (H - (lay?.chua_dai ?? 0)))) * 100)
      : 0;
  const chuaD = lay?.chua_dai ?? 0;
  const chuaR = lay?.chua_rong ?? 0;
  const coThongSo = chuaD > 0 || chuaR > 0 || !!lay?.long_truc;

  return (
    <div className={`tg-imp${con === 0 && (lay || laTay) ? " tg-imp--bad" : ""}`}>
      <div className="tg-imp__stage">
        <svg
          ref={svgRef}
          className="tg-imp__svg"
          viewBox={`${-pad} ${-pad} ${W + pad * 2} ${H + pad * 2}`}
          preserveAspectRatio="xMidYMid meet"
          role="img"
          aria-label={
            laTay
              ? con > 0
                ? `Sơ đồ tay sách: ${oMoiMat} trang mỗi mặt ${moiTo}, lưới ${cols}×${rows}`
                : `Khổ ${toKho} không xếp nổi ${oMoiMat} trang mỗi mặt`
              : con > 0
                ? `Sơ đồ bình bài: ${soCon} ${dvCon} mỗi ${moiTo} (tổng ${con})`
                : `Khổ thành phẩm lớn hơn khổ ${toKho} — không vừa`
          }
        >
          {/* Tờ in */}
          <rect
            className="tg-imp__sheet"
            x={0}
            y={0}
            width={W}
            height={H}
            rx={Math.max(W, H) * 0.008}
            vectorEffect="non-scaling-stroke"
          />
          {/* Vùng khả dụng (trừ chừa) — chừa lệch nhau giữa 2 chiều nên vẽ theo từng trục */}
          {(insetX > 0 || insetY > 0) && (
            <rect
              className="tg-imp__usable"
              x={insetX}
              y={insetY}
              width={Math.max(W - insetX * 2, 0)}
              height={Math.max(H - insetY * 2, 0)}
              vectorEffect="non-scaling-stroke"
            />
          )}
          {/* Lưới con */}
          {pieces.map((p, i) => {
            const cls = `tg-imp__piece${p.used ? "" : " tg-imp__piece--unused"}`;
            // Toạ độ tâm THÂN của con hộp trong hệ tờ (để đặt số thứ tự đứng thẳng, không bị quay 180°).
            let tx = p.x + cellW / 2;
            let ty = p.y + cellH / 2;
            if (laHop) {
              const tai = Math.max(hopDai - 2 * (daiTP + rongTP), 0);
              const u = hopRong / 2;
              const v = (tai + hopDai) / 2;
              const lx = rotated ? hopDai - v : u;
              const ly = rotated ? u : v;
              tx = p.x + (p.nguoc ? cellW - lx : lx);
              ty = p.y + (p.nguoc ? cellH - ly : ly);
            }
            return (
              <g key={i}>
                {laHop ? (
                  <g
                    className={`tg-imp__hop${p.used ? "" : " tg-imp__hop--unused"}`}
                    transform={
                      (p.nguoc ? `translate(${p.x + cellW} ${p.y + cellH}) rotate(180)` : `translate(${p.x} ${p.y})`) +
                      (rotated ? ` translate(${hopDai} 0) rotate(90)` : "")
                    }
                  >
                    <HopTrai td={hopDai} tr={hopRong} dai={daiTP} rong={rongTP} cao={caoTP} anTai={anTai} longT={p.longT} longP={p.longP} />
                  </g>
                ) : (
                  <rect
                    className={cls}
                    x={p.x}
                    y={p.y}
                    width={cellW}
                    height={cellH}
                    vectorEffect="non-scaling-stroke"
                  />
                )}
                {p.used && showIndex && (
                  <text
                    className="tg-imp__pnum"
                    x={tx}
                    y={ty}
                    dominantBaseline="central"
                    textAnchor="middle"
                    fontSize={Math.min(cellW, cellH) * (laHop ? 0.3 : 0.42)}
                  >
                    {i + 1}
                  </text>
                )}
              </g>
            );
          })}
          {/* Cảnh báo không vừa */}
          {con === 0 && (lay || laTay) && (
            <line
              className="tg-imp__cross"
              x1={insetX || W * 0.12}
              y1={insetY || H * 0.12}
              x2={W - (insetX || W * 0.12)}
              y2={H - (insetY || H * 0.12)}
              vectorEffect="non-scaling-stroke"
            />
          )}
        </svg>
      </div>

      <div className="tg-imp__caption">
        {laTay ? (
          con > 0 ? (
            <>
              <span className="tg-imp__con">{oMoiMat}</span>
              <span className="tg-imp__con-unit">trang/mặt</span>
              <span className="tg-imp__eff">hiệu suất {phuTay}%</span>
              <span className="tg-imp__grid">
                {cols}×{rows}
                {rotated && <span className="tg-imp__xoay">xoay 90°</span>}
              </span>
            </>
          ) : (
            <span className="tg-imp__warn">
              Khổ {toKho} không xếp nổi {oMoiMat} trang mỗi mặt.
            </span>
          )
        ) : con > 0 ? (
          <>
            <span className="tg-imp__con">{soCon}</span>
            <span className="tg-imp__con-unit">{dvTo ? `${dvCon}/${dvTo}` : dvCon}</span>
            {/* Đè số con LỚN HƠN sức chứa lưới → giá vốn thiếu tờ. Chỉ NHẮC, không tự sửa. */}
            {soCon > con ? (
              <span className="tg-imp__over">đè quá số xếp được là {con}</span>
            ) : soCon < con ? (
              <span className="tg-imp__overridden-hint" style={{ fontSize: "12px", color: "var(--ash-2)", marginLeft: "2px" }}>
                xếp được {con}
              </span>
            ) : null}
            {/* Hiệu suất của LƯỚI engine — không nhân tỉ lệ đè, tránh vọt quá 100%. */}
            <span className="tg-imp__eff">hiệu suất {Math.round(lay?.hieu_suat ?? 0)}%</span>
            <span className="tg-imp__grid">
              {cols}×{rows}
              {rotated && <span className="tg-imp__xoay">xoay 90°</span>}
            </span>
          </>
        ) : lay ? (
          <span className="tg-imp__warn">Khổ thành phẩm lớn hơn khổ {toKho} — không vừa.</span>
        ) : (
          <span className="tg-imp__loading">{pending ? "Đang tính bình bài…" : "—"}</span>
        )}
      </div>

      {/* Thông số ĐANG áp dụng — để nhìn ra ngay vì sao số con đổi, khỏi phải đoán. */}
      {lay && coThongSo && (
        <div className="tg-imp__params">
          {(chuaD > 0 || chuaR > 0) && (
            <span className="tg-imp__param">
              chừa dài <b>{chuaD}</b> <span className="tg-imp__xoay">rộng <b>{chuaR}</b></span>
            </span>
          )}
          {longTruc && <span className="tg-imp__param">Xếp đối đầu</span>}
          {longTruc && (
            <span className="tg-imp__param">
              Nắp lồng nhau {longMm.toLocaleString("vi-VN", { maximumFractionDigits: 1 })} mm
            </span>
          )}
        </div>
      )}
    </div>
  );
}

const ImpIcon = () => (
  <svg
    width="26"
    height="26"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.5"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <rect x="3" y="3" width="18" height="18" rx="2" />
    <path d="M3 9h18M3 15h18M9 3v18M15 3v18" />
  </svg>
);
