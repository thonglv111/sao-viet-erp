import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import type { KhuonChonDuoc, KhuonMoiInput, LsxBaiGhep, LsxCongDoan } from "../api/client";
import { LsxRoutingTable, type HopBuocLenh } from "./LsxRoutingTable";

vi.mock("./tenDonVi", async (goc) => ({
  ...(await goc<typeof import("./tenDonVi")>()), useNapTenDonVi: () => undefined,
}));

const buoc = (p: Partial<LsxCongDoan> & { step_key: string; ten: string }): LsxCongDoan => ({
  id: null, cong_doan_id: null, nhom: "finishing", loai_buoc: "may", department_id: null,
  may_id: null, so_luong_vao: 1500, so_luong_ra: 1500, don_vi_vao: "to", don_vi_ra: "to",
  phu_thuoc_step_keys: [], vat_tus: [], ...p,
} as unknown as LsxCongDoan);

const giay = (id: number) => ({ hang_loai: "giay", vat_tu_id: id, vat_tu_ten: "Giấy", so_luong: 1 });

function ve(congDoans: LsxCongDoan[], songId: number | null, baiGhep: LsxBaiGhep | null = null) {
  return render(
    <LsxRoutingTable
      congDoans={congDoans} soLuongDat={1500} leadTime={null} baiGhep={baiGhep}
      congDoanRefs={[{ id: 7, ten: "Tề sóng", ma: "TS" }, { id: 8, ten: "In", ma: "IN" }]}
      toRefs={[]} mayRefs={[]} khuonRefs={[]} tenSanPham="Hộp" tenKhach="" onTaoKhuon={vi.fn()}
      vatTuRefs={[]} giayRefs={[]} phuThuocRefs={[]} canUpdate giuCho={false} saving={false}
      onSave={vi.fn()} onPatchLsx={vi.fn()} onMacDinhBuoc={vi.fn()} onXemTruocBuoc={vi.fn()}
      onXemTruocRouting={vi.fn()} onDirtyChange={vi.fn()}
      dvChuoi={{ to: "tờ", tp: "con" } as never}
      giayId={1} songId={songId}
    />,
  );
}

describe("LsxRoutingTable — lệnh nằm trong bài ghép", () => {
  const chuoi = [
    buoc({ step_key: "in", ten: "In", so_luong_vao: 1350, so_luong_ra: 1250 }),
    buoc({ step_key: "can", ten: "Cán", so_luong_vao: 1250, so_luong_ra: 1250 }),
    buoc({ step_key: "be", ten: "Bế", so_luong_vao: 1250, so_luong_ra: 5000, don_vi_ra: "con" }),
  ];
  const bai = (ra: number) => ({
    id: 1, ma: "GB26-0001", so_con_tren_to: 4,
    buoc_bi_de: { in: { gop_step_key: "g", ten: "In", to_ten: null, may_ten: null, so_luong_vao: ra + 100, so_luong_ra: ra, hao_hut: 100 } },
  }) as unknown as LsxBaiGhep;

  it("bước riêng đầu tiên nói nhận bao nhiêu và dư bao nhiêu, các bước sau thì không", () => {
    const { container } = ve(chuoi, null, bai(1334));
    const o = [...container.querySelectorAll(".khsx-rt__qty")].map((x) => x.textContent ?? "");
    expect(o[1]).toMatch(/Nhận 1\.334 .+, dư 84/);
    expect(o.filter((x) => x.includes("Nhận"))).toHaveLength(1);
  });

  it("bài chưa chốt số ở bước chung: lấy số tờ của bài, bước đổi ra con thì để trống, không in 0", () => {
    const b = (key: string) => ({ gop_step_key: key, ten: key, to_ten: null, may_ten: null, so_luong_vao: 0, so_luong_ra: 0, hao_hut: 0 });
    const { container } = ve(chuoi, null,
      { id: 1, ma: "GB26-0002", tong_to: 250, buoc_bi_de: { in: b("in"), be: b("be") } } as unknown as LsxBaiGhep);
    const o = [...container.querySelectorAll(".khsx-rt__qty")].map((x) => x.textContent ?? "");
    expect(o[0]).toMatch(/^250/);
    expect(o[2]).toMatch(/^250/);
    expect(o[2]).not.toContain("→");
    expect(o.join(" ")).not.toMatch(/(^| |→)0 ?[^\d.,]/);
  });

  it("không dư thì không ghi", () => {
    ve(chuoi, null, bai(1250));
    expect(screen.queryByText(/Nhận/)).toBeNull();
  });
});

describe("LsxRoutingTable — bảng Các bước theo mockup", () => {
  const rows = [
    buoc({ step_key: "in", ten: "In", cong_doan_id: 8, department_ten: "Tổ in",
      so_luong_vao: 1560, so_luong_ra: 1500, vat_tus: [giay(1)] as never }),
    buoc({ step_key: "ts", ten: "Tề sóng", cong_doan_id: 7, vat_tus: [giay(2)] as never }),
    buoc({ step_key: "boi", ten: "Bồi", phu_thuoc_step_keys: ["in", "ts"] }),
    buoc({ step_key: "be", ten: "Bế", phu_thuoc_step_keys: ["boi"], don_vi_ra: "con" }),
    buoc({ step_key: "kp", ten: "Kiểm phẩm", phu_thuoc_step_keys: ["be"], loai_buoc: "thue_ngoai",
      don_vi_vao: "con", don_vi_ra: "con" }),
  ];

  it("có cột Nhánh, vạch theo nhánh, Làm sau ghi Bắt đầu và tên bước gộp", () => {
    const { container } = ve(rows, 2);
    expect(screen.getByRole("columnheader", { name: "Nhánh" })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Loại" })).toBeNull();
    const tr = container.querySelectorAll("tbody tr");
    expect(tr[0].className).toContain("khsx-rt__row--n-giay");
    expect(tr[1].className).toContain("khsx-rt__row--n-song");
    expect(tr[2].className).toContain("khsx-rt__row--n-gop");
    expect(within(tr[0] as HTMLElement).getByText("Bắt đầu")).toBeInTheDocument();
    expect(within(tr[1] as HTMLElement).getByText("Bắt đầu")).toBeInTheDocument();
    expect(within(tr[2] as HTMLElement).getByText("In và Tề sóng")).toBeInTheDocument();
    // Bước nối thẳng dòng trên thì ô Làm sau trống.
    expect((tr[3] as HTMLElement).querySelector(".khsx-rt__sau")?.textContent).toBe("");
    expect(screen.getByText("Ô Làm sau để trống là làm ngay sau bước ở dòng trên.")).toBeInTheDocument();
  });

  it("chip Chuẩn bị cho Tề sóng, chip Gia công ngoài chưa có đơn thì mời đặt ở màn Thuê gia công, không chữ Nội bộ", () => {
    const { container } = ve(rows, 2);
    const tr = container.querySelectorAll("tbody tr");
    expect(within(tr[1] as HTMLElement).getByText("Chuẩn bị")).toBeInTheDocument();
    expect(within(tr[0] as HTMLElement).queryByText("Chuẩn bị")).toBeNull();
    expect(within(tr[4] as HTMLElement).getByText("Gia công ngoài")).toBeInTheDocument();
    expect(within(tr[4] as HTMLElement).getByText("đặt ở màn Thuê gia công")).toBeInTheDocument();
    expect(within(tr[0] as HTMLElement).getByText("Tổ in")).toBeInTheDocument();
    expect(container.querySelector("tbody")?.textContent).not.toContain("Nội bộ");
    expect(within(tr[0] as HTMLElement).getByText("1 vật tư")).toBeInTheDocument();
  });

  it("số lượng một dòng: vào bằng ra thì chỉ ghi một số", () => {
    const { container } = ve(rows, 2);
    const tr = container.querySelectorAll("tbody tr");
    expect((tr[0] as HTMLElement).querySelector(".khsx-rt__vr")?.textContent).toContain("→");
    expect((tr[2] as HTMLElement).querySelector(".khsx-rt__vr")?.textContent).not.toContain("→");
  });

  it("lệnh không sóng thì không có cột Nhánh và không vạch", () => {
    const { container } = ve(rows.filter((r) => r.step_key !== "ts"), null);
    expect(screen.queryByRole("columnheader", { name: "Nhánh" })).toBeNull();
    expect(container.querySelector(".khsx-rt__row--n-giay")).toBeNull();
  });
});

describe("LsxRoutingTable — khuôn ngay trên dòng bước", () => {
  const kb = (id: number): KhuonChonDuoc => ({
    id, ma: `KB-000${id}`, ten: `Khuôn ${id}`, loai: "khuon_be", dai_cm: 42, rong_cm: 30,
  } as KhuonChonDuoc);
  const goc = [
    buoc({ id: 1, step_key: "in", ten: "In", ghi_chu: "" } as never),
    buoc({ id: 2, step_key: "be", ten: "Bế", requires_tooling: true, tooling_types: ["khuon_be"], khuons: [] } as never),
  ];

  /** Trang lệnh thu gọn: tạo khuôn xong thì công đoạn về kèm khuôn, như `themKhuonVaoLenh`. */
  function Trang({ tao, onDirty, khoa = null }: {
    tao?: (v: KhuonMoiInput) => Promise<KhuonChonDuoc>; onDirty: (d: boolean) => void; khoa?: string | null;
  }) {
    const [cds, setCds] = useState(goc);
    return (
      <LsxRoutingTable
        congDoans={cds} soLuongDat={1500} leadTime={null} baiGhep={null} khoa={khoa}
        congDoanRefs={[]} toRefs={[]} mayRefs={[]} khuonRefs={[kb(1), kb(2)]} tenSanPham="Hộp kem" tenKhach="An Phúc"
        onTaoKhuon={async (v) => {
          const k = await tao!(v);
          setCds((cu) => cu.map((b) => (b.id === v.buoc_id ? { ...b, khuons: [k] } as LsxCongDoan : b)));
          return k;
        }}
        vatTuRefs={[]} giayRefs={[]} phuThuocRefs={[]} canUpdate giuCho={false} saving={false}
        onSave={vi.fn()} onPatchLsx={vi.fn()} onMacDinhBuoc={vi.fn()} onXemTruocBuoc={vi.fn()}
        onXemTruocRouting={vi.fn()} onDirtyChange={onDirty} dvChuoi={{ to: "tờ", tp: "con" } as never}
        giayId={1} songId={null}
      />
    );
  }
  const cuoi = (f: ReturnType<typeof vi.fn>) => f.mock.calls[f.mock.calls.length - 1]?.[0];

  it("chọn khuôn có sẵn trên dòng, không mở ngăn bước", async () => {
    const onDirty = vi.fn();
    render(<Trang onDirty={onDirty} />);
    fireEvent.click(screen.getByRole("button", { name: "Chọn khuôn cho bước Bế" }));
    const hop = screen.getByRole("dialog", { name: "Khuôn của bước" });
    fireEvent.click(within(hop).getByRole("button", { name: /^Khuôn 2/ }));
    expect(await screen.findByRole("button", { name: /Khuôn KB-0002 của bước Bế/ })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(cuoi(onDirty)).toBe(true);
  });

  it("tạo khuôn mới trên dòng: gắn luôn, không báo chưa lưu", async () => {
    const onDirty = vi.fn();
    const tao = vi.fn(async () => kb(9));
    render(<Trang tao={tao} onDirty={onDirty} />);
    fireEvent.click(screen.getByRole("button", { name: "Chọn khuôn cho bước Bế" }));
    fireEvent.click(screen.getByRole("button", { name: "Khuôn mới" }));
    expect(screen.getByLabelText("Tên khuôn")).toHaveValue("Hộp kem");
    fireEvent.click(screen.getByRole("button", { name: "Tạo khuôn" }));
    expect(await screen.findByRole("button", { name: /Khuôn KB-0009 của bước Bế/ })).toBeInTheDocument();
    expect(tao).toHaveBeenCalledWith(expect.objectContaining({ buoc_id: 2, ten: "Hộp kem", loai: "khuon_be" }));
    await waitFor(() => expect(cuoi(onDirty)).toBe(false));
  });

  it("đang ghi chú dở mà tạo khuôn thì ghi chú còn nguyên", async () => {
    const onDirty = vi.fn();
    render(<Trang tao={async () => kb(9)} onDirty={onDirty} />);
    fireEvent.click(screen.getAllByRole("button", { name: /ghi chú/i })[0]);
    fireEvent.change(screen.getByRole("textbox", { name: "Ghi chú kỹ thuật cho thợ" }), { target: { value: "canh màu" } });
    fireEvent.click(screen.getByRole("button", { name: "Xong" }));
    fireEvent.click(screen.getByRole("button", { name: "Chọn khuôn cho bước Bế" }));
    fireEvent.click(screen.getByRole("button", { name: "Khuôn mới" }));
    fireEvent.click(screen.getByRole("button", { name: "Tạo khuôn" }));
    await screen.findByRole("button", { name: /Khuôn KB-0009/ });
    expect(screen.getByRole("button", { name: /canh màu/ })).toBeInTheDocument();
    expect(cuoi(onDirty)).toBe(true);
  });

  it("lệnh đã khoá thì chỉ hiện chip, không bấm được", () => {
    render(<Trang onDirty={vi.fn()} khoa="Lệnh đã phát hành" />);
    expect(screen.getByText("chưa chốt khuôn")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Chọn khuôn/ })).toBeNull();
  });
});

describe("Ngăn bước của lệnh trong bài, mở từ trang bài", () => {
  const moNgan = async (so: Record<string, { vao: number | null; ra: number | null }>) => {
    let hop: HopBuocLenh | null = null;
    render(
      <LsxRoutingTable
        trongBai={{ onNhap: vi.fn(), so, an: { onRows: vi.fn(), dieuKhien: (h) => { hop = h; } } }}
        congDoans={[buoc({ step_key: "can", ten: "Cán", so_luong_vao: 1000, so_luong_ra: 1000 })]}
        soLuongDat={1000} leadTime={null} baiGhep={null} congDoanRefs={[]} toRefs={[]} mayRefs={[]}
        khuonRefs={[]} tenSanPham="Hộp" tenKhach="" onTaoKhuon={vi.fn()} vatTuRefs={[]} giayRefs={[]}
        phuThuocRefs={[]} canUpdate giuCho={false} saving={false} onSave={vi.fn()} onPatchLsx={vi.fn()}
        onMacDinhBuoc={vi.fn()} onXemTruocBuoc={vi.fn().mockResolvedValue({})}
        onXemTruocRouting={vi.fn()} onDirtyChange={vi.fn()} dvChuoi={{ to: "tờ", tp: "con" } as never}
        giayId={1} songId={null}
      />,
    );
    await waitFor(() => expect(hop).not.toBeNull());
    act(() => hop!.moNgan("can"));
    return [...document.querySelectorAll(".khsx-flow-node__val")].map((x) => x.textContent);
  };

  it("hiện số của bài, không phải số lúc lệnh còn rời", async () => {
    expect(await moNgan({ can: { vao: 2000, ra: 2000 } })).toEqual(["2.000", "2.000"]);
  });

  it("bài chưa đủ số con thì để trống", async () => {
    expect(await moNgan({})).toEqual(["—", "—"]);
  });
});
