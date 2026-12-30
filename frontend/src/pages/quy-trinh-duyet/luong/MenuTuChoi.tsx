// Menu mở từ dòng "Từ chối →" trên thẻ. Theo `flow/reject-menu.tsx` của qt-mold.
import { useState } from "react";
import { ChevronLeft } from "lucide-react";

import {
  returnSteps, setReject, setRejectEverywhere,
  type FlowGraph, type ResubmitMode, type ReturnTarget, type StepNode,
} from "../../../lib/so-do-duyet/index.ts";
import type { MoTa } from "./chu";
import { MenuNoi, MucMenu } from "./Menu";

export function MenuTuChoi({ neo, graph, node, moTa, dich, ten, sua, onDong }: {
  neo: HTMLElement;
  graph: FlowGraph;
  node: StepNode;
  moTa: MoTa;
  dich: Record<ReturnTarget, string>;
  ten: string;
  sua: (g: FlowGraph) => void;
  onDong: () => void;
}) {
  const [chonBuoc, setChonBuoc] = useState(false);
  const tren = returnSteps(graph, node.id);
  const chon = (returnTo: ReturnTarget, returnStep?: string, resubmit: ResubmitMode = node.resubmit) => {
    sua(setReject(graph, node.id, { returnTo, resubmit, ...(returnStep ? { returnStep } : {}) }));
    onDong();
  };
  return (
    <MenuNoi neo={neo} nhan="Từ chối thì chuyển về" rong={288} khoaVe={String(chonBuoc)} onDong={onDong}>
      {chonBuoc ? (
        <>
          <MucMenu icon={<ChevronLeft size={15} />} onClick={() => setChonBuoc(false)}>Quay lại</MucMenu>
          {tren.map((id) => (
            <MucMenu key={id} chon={node.returnTo === "step" && node.returnStep === id} onClick={() => chon("step", id)}>
              {moTa.tenBuoc(id)}
            </MucMenu>
          ))}
        </>
      ) : (
        <>
          <p className="qtl__menu-dau">Khi {ten} từ chối, trả về</p>
          {(Object.keys(dich) as ReturnTarget[]).filter((k) => k !== "step" || tren.length > 0).map((k) => (
            <MucMenu key={k} chon={node.returnTo === k} onClick={() => (k === "step" ? setChonBuoc(true) : chon(k))}>{dich[k]}</MucMenu>
          ))}
          <hr />
          <p className="qtl__menu-dau">Người lập gửi lại thì</p>
          <MucMenu chon={node.resubmit === "restart"} onClick={() => chon(node.returnTo, node.returnStep, "restart")}>Duyệt lại từ đầu</MucMenu>
          <MucMenu chon={node.resubmit === "resume"} onClick={() => chon(node.returnTo, node.returnStep, "resume")}>Duyệt tiếp từ chỗ dừng</MucMenu>
          <hr />
          <MucMenu onClick={() => {
            sua(setRejectEverywhere(graph, { returnTo: node.returnTo === "step" ? "previous" : node.returnTo, resubmit: node.resubmit }));
            onDong();
          }}>Áp cách này cho mọi bước</MucMenu>
        </>
      )}
    </MenuNoi>
  );
}
