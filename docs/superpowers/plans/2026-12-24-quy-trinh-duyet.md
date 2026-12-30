# Quy trình duyệt, Hộp thư, Công việc: kế hoạch phân việc

> **Người làm:** mỗi gói một session riêng. Đọc hết phần chung và đúng gói của mình, làm từng bước đánh dấu `- [ ]`.

**Mục tiêu:** mọi việc duyệt trong ERP chạy theo luồng tự cấu hình, giống qt-mold; có Hộp thư và Công việc để gom việc duyệt và thông báo.

**Cách làm:** máy chủ có một bộ máy duyệt chung (`backend/app/services/duyet/`), mỗi loại chứng từ khai một tệp nối. Giao diện lấy lại phần tính
sơ đồ TypeScript của qt-mold, màn dựng lại bằng thành phần của mình theo đúng bố cục qt-mold.

**Thiết kế:** `docs/superpowers/specs/2026-12-24-quy-trinh-duyet-design.md`

**Chuẩn để so:** `D:\jobs\SVN\.tham-khao-qt-mold\` (ngoài git, chỉ đọc). Ảnh màn thật ở `anh/`, code ở `client/`, `server/`, `packages/`, luật ở
`.agents/rules/approval.md`, `inbox.md`, thiết kế ở `docs/design/`. Khi thiết kế bên mình không nói gì về một chi tiết thì làm như qt-mold.

## Phần chung cho mọi gói

- Đọc `AGENTS.md` và các tệp `.agents/rules/` liên quan trước khi sửa. Tiếng Việt ở mọi chữ người dùng thấy, ở commit và tài liệu.
- Không mở session khác, không gọi subagent. Vướng thì nhắn session điều phối rồi làm tiếp phần không vướng.
- Làm thẳng trong thư mục được giao ở nhánh `dev`. Nhiều session dùng chung thư mục: chỉ sửa tệp thuộc gói mình, chỉ `git add` đúng tệp mình,
  đọc `git diff --cached` trước khi commit. Không `-A`, `stash`, `reset`, `checkout` đè, `--no-verify`, worktree, nhánh mới. **Không push.** Commit
  có tiền tố `feat`/`fix`/`docs`, không có dòng Co-Authored-By.
- Đang có người khác sửa dở, không được đụng hay commit: `.claude/launch.json`, hunk 0508 trong `backend/app/db_migrations.py`,
  `backend/app/models/stock_lot.py`, `backend/tests/test_chong_ghi_trung.py`, hunk `ma_lo` trong `docs/DB_SCHEMA.md`, `scripts/do-tai/*`.
  Hai tệp có hunk lẫn thì dựng patch chỉ gồm hunk của mình rồi `git apply --cached`.
- Không chạm Postgres dev, không bật Docker, không chạy `python` trần trong `backend/`. Test: `python -m pytest tests/<tệp> -q`, `npx tsc --noEmit`,
  `npx vitest run <tệp>`. Không chạy cả bộ, không chạy `init.ps1`. Lệnh chậm thì chia nhỏ, chạy song song.
- Migration viết bằng SQL thô, đọc cột và bảng trước lệnh ghi đầu tiên, chạy lại không hỏng, đúng trên cả Postgres và SQLite. Bảng và cột mới phải có
  trong `docs/DB_SCHEMA.md`.
- Giao diện: không chữ đậm, không nối dữ liệu bằng dấu `·` hay dấu phẩy, không viền một cạnh, không ô ngày gốc trình duyệt (dùng `ChonNgay`), ô tiền dùng
  `OGoDinhDang`, chân bảng `PhanTrangDayDu`, trạng thái dùng chip `--tt-*`. Không hiện mã thô ra màn. Kiểm ở 1440, 1024 và 390.
- Test đỏ thì nói đỏ. Bước nào bỏ qua thì nói bỏ qua. Không in mật khẩu, không commit bí mật.
- Tắt tiến trình theo đúng PID mình bật. Tối đa một trình duyệt mỗi session.
- Xong gói: báo commit, test đã chạy và kết quả, ảnh đã chụp (đường dẫn), chỗ nào khác qt-mold và vì sao, chỗ nào chưa chắc.

## Giao diện: chủ dự án rất để ý, đây là điều kiện nhận việc

Chủ dự án nói: "phải dễ dùng và dễ hiểu như qt-mold", "module phải được đặt đúng chỗ".

Chỗ đặt trên thanh bên (`Sidebar.tsx`, `NAV`), không tự đổi:

| Mục | Nhóm | Vị trí |
| --- | --- | --- |
| Hộp thư | Tổng quan | đầu tiên, có số việc chờ duyệt, ai cũng thấy |
| Công việc | Tổng quan | ngay dưới Hộp thư, ai cũng thấy |
| Quy trình duyệt | Quản lý hệ thống | trước Nhật ký, theo quyền `quy_trinh_duyet` |
| Phiếu giao hàng | Kinh doanh | giữa Đơn hàng bán và Khách hàng |

Điện thoại: thanh dưới giữ năm ô như cũ; Hộp thư vào từ chuông và từ đầu menu.

Trước khi viết một màn: mở ảnh chuẩn, đọc code màn đó của qt-mold, ghi ra bố cục (vùng nào, cột nào, nút nào ở đâu, trạng thái trống, đang tải, lỗi). Dựng
đúng bố cục đó bằng thành phần, màu và cỡ chữ của mình. Sau khi viết: chụp cùng khổ, đặt cạnh ảnh chuẩn, tự sửa rồi mới báo. Tự soát từng ảnh:

- mỗi màn chỉ một nút chính; nút nằm đúng chỗ như ảnh chuẩn; không nút mặc định của trình duyệt;
- không chữ bị cắt, bị ép cột một từ một dòng, không cuộn ngang ngoài ý muốn, các hàng và cột thẳng lề;
- không tên trường, mã, tiếng Anh lọt ra màn; câu chữ là lời người trong xưởng hiểu ngay; không câu giải thích dài;
- có trạng thái trống nói việc tiếp theo, trạng thái tải không giật bố cục, lỗi nói được phải làm gì;
- thao tác không chờ: bấm là thấy phản hồi, danh sách không nhảy chỗ khi có việc mới;
- việc làm nhiều nhất ít cú bấm nhất: duyệt một việc một cú bấm, đổi người duyệt một bước không quá bốn cú bấm;
- 1440, 1024 và 390 đều dùng được, vùng chạm trên điện thoại từ 44px.

## Các gói và thứ tự

| Gói | Việc | Chờ gói |
| --- | --- | --- |
| A | Bộ máy duyệt ở máy chủ | |
| B | Màn Quy trình duyệt | hợp đồng API dưới đây, nối thật khi A xong |
| C | Hộp thư, Công việc › Duyệt | A |
| K | Tab Quy trình, dải gửi duyệt, khối duyệt trên ngăn chứng từ | A, chạy song song với C |
| D | Nối Báo giá, Đơn mua hàng, bỏ màn Kế toán | A, C, K |
| I | Phân việc ở máy chủ | A |
| J | Việc của tôi, Việc phòng, ngăn một việc, khai người nhận | C, I |
| E | Nối Nghỉ phép, Tăng ca, hai loại xin hủy, Đi muộn | A, C |
| F | Nối Chỉnh công, Máy chấm công, Tạm ứng, Cập nhật hồ sơ | E |
| G | Phiếu giao hàng, nối khâu giao hàng và hóa đơn vào phân việc | D, I, có thiết kế và kế hoạch riêng |
| H | Hà Phương, kiểm và sửa ma trận phân quyền, soát tài liệu | mọi gói |

Không quá bốn session chạy cùng lúc (chủ dự án nâng từ hai lên bốn tối 24/12), hai session không sửa chung một tệp. Điều phối nghiệm thu xong gói trước mới giao gói sau.

## Hợp đồng dùng chung

### Khóa loại chứng từ

`bao_gia`, `don_mua_hang`, `nghi_phep`, `huy_nghi_phep`, `tang_ca`, `huy_tang_ca`, `di_muon`, `chinh_cong`, `may_cham_cong`, `tam_ung`, `cap_nhat_ho_so`,
`phieu_giao_hang`.

### Sơ đồ

JSON đúng kiểu `FlowGraph` schema 2 trong `packages/approval-graph/src/types.ts`, giữ nguyên tên trường camelCase, chỉ khác:

- bỏ nguồn `deputy`, `unitDeputies`;
- nguồn `role`: `role` là id vai dạng chuỗi, thêm `scope?: 'all' | 'unit'` (mặc định `all`; `unit` là chỉ người mà phòng của họ là phòng của đơn hoặc phòng
  cấp trên của nó);
- mọi nguồn thêm `allowSelf?: boolean` (mặc định `false`): có nhận chính người đứng tên đơn hay không.
- bước duyệt thêm `requireComment?: boolean` (mặc định `false`): bắt ghi ý kiến khi duyệt, máy chủ từ chối nếu thiếu.
- giá trị mặc định thì không ghi vào sơ đồ. Lưu ý `selfApprove` chỉ phát khi nguồn `head`/`headChain` có `allowSelf`.

### API

Tiền tố `/api/duyet`. Hình dạng trả về giống qt-mold từng trường, camelCase, mọi id là chuỗi, giờ là ISO. Kiểu TypeScript gốc nằm ở tệp ghi cạnh.

| Đường dẫn | Kiểu ở qt-mold |
| --- | --- |
| `GET /tasks/count` → `{pending, overdue}` | |
| `GET /tasks?view=pending\|handled\|submitted&type=&overdue=&q=&limit=&cursor=` → `{items, nextCursor}` | `components/approval/model.ts` `TaskItem`, `SubmittedItem`, kèm `party`, `amount`, `steps` như `pages/work/approvals-tab.tsx` |
| `GET /tasks/{id}` | `TaskDetail`, thêm `summary` và `inputs` (dưới) |
| `POST /tasks/{id}/approve\|reject\|consult\|answer\|addAfter\|addWith\|transfer` thân `{comment, reason, returnTo, userIds, agree, inputs, lineIds}` | |
| `POST /tasks/bulk` thân `{taskIds, decision, comment}` → `{done: [], failed: [{taskId, message}]}` | |
| `GET /documents/{type}/{id}/progress` | `ProgressRound[]` |
| `GET /documents/{type}/{id}/road` | `components/approval/road-model.ts` `DocumentRoad`; `work`, `pending`, `next` rỗng tới khi có gói I |
| `POST /route/preview` thân `{type, id?, values}` | `server/process/path.ts` `previewPath` |
| `GET /documents/{type}/{id}/summary` → `{hasRuns, taskId, canWithdraw}` | |
| `POST /documents/{type}/{id}/withdraw` | |
| `GET\|POST /delegations`, `POST /delegations/{id}/cancel`; bản quản trị `/admin/delegations` | `pages/approval/delegations.tsx` |
| `GET /userOptions?search=` → `[{id, name, unit}]` | |
| `GET /unitOptions` → `[{id, name, depth, headName}]`, thứ tự cây. Hiện đủ mọi phòng đang dùng | |
| `GET /types` | `flow/data.ts` `FlowRow[]` |
| `GET\|PUT /types/{type}/flow` | `TypeFlow`; PUT nhận `{definition?, active?, expectedVersion}`, 409 `FLOW_CONFLICT`, 400 `FLOW_INVALID` kèm `issues` |
| `GET /types/{type}/fields`, `/roleHolders`, `/flowVersions`, `/flowVersions/{version}`, `/sampleDocuments`, `/states`, `/log` | `flow/data.ts`, `flow/log-data.ts` |
| `GET /types/{type}/options/{field}?search=&ids=` → `[{id, name}]`, tối đa 20, `ids` để lấy tên cái đã chọn | `components/condition-sentences.tsx` `optionsSource` |
| `POST /types/{type}/resolve` | `Trial` |
| `GET /suggestions?type=` | `Suggestion[]` |
| `GET /runs`, `/runs/counts`, `/runs/{id}` | `runs-model.ts` |
| `GET /admin/replaceApprover/preview`, `POST /admin/replaceApprover`, `GET /admin/lockedApprovers` | `replace-approver.tsx` |

`roleHolders` trả **mọi vai**, khóa là id vai: `{name, unit, total, emptyUnits, people: [{id, name, delegate?: {id, name, until}}]}`; `unit` là tên phòng của vai (sáu vai "Tổ trưởng SX" trùng tên), vai
chưa ai giữ vẫn có mặt với `total: 0`. Màn cấu hình không gọi `/api/roles` hay `/api/departments`, vì người cấu hình có thể không có quyền Phòng ban.

Quyền: `/types`, `/suggestions`, `/runs`, `/unitOptions` đọc cần `quy_trinh_duyet:read`; PUT, `/admin/*` cần `quy_trinh_duyet:update`. Phần còn lại chỉ cần đăng nhập, việc của người
khác trả 404. Lỗi nghiệp vụ trả `{detail: {code, message}}`, `message` là câu tiếng Việt hiện thẳng được.

`summary` (để Hộp thư vẽ, không cần biết loại):

```ts
interface TomTat {
  title: string; number: string | null; party: string | null; amount: number | null;
  columns: { key: string; label: string; kind: 'text' | 'number' | 'money'; note?: string }[];
  rows: Record<string, string | number | null>[]; moreRows: number;
  facts: { label: string; value: string; tone?: 'warning' | 'danger' | 'success' }[];
  open: { nav: string; params: Record<string, unknown> } | null;
}
interface ONhap { key: string; label: string; kind: 'time' | 'boolean' | 'choice' | 'text'; required: boolean;
  options?: { value: string; label: string }[]; value?: unknown }
```

### Python

```python
# backend/app/services/duyet/dang_ky.py
@dataclass(frozen=True)
class TruongDuyet: ten: str; nhan: str; kieu: str; ref: str | None = None; lua_chon: tuple[tuple[str, str], ...] = (); danh_muc: Callable | None = None   # danh_muc(db, tim, ids) -> [(id, tên)] cho khách hàng, nhà cung cấp, loại nghỉ
@dataclass(frozen=True)
class CotDong: ten: str; nhan: str; kieu: str; tien: bool = False   # một cột của dong(); cot_tien_dong suy ra từ tien
@dataclass
class BanGhiDuyet: gia_tri: dict; so: str | None; nguoi_lap_id: int; dung_ten_id: int | None; phong_id: int | None; doi_tac: str | None; so_tien: Decimal | None

class LoaiDuyet:  # mỗi loại kế thừa, đăng ký bằng dang_ky(LoaiX())
    khoa: str; ten: str; phan_he: str; truong: tuple[TruongDuyet, ...]; truong_tien: str | None
    tra_ve_nguoi_lap: bool; tat_ca_hoac_khong: bool = False
    def dang_bat(self) -> bool
    def khoa_dong(self, db, ban_ghi_id: int) -> Any            # SELECT ... FOR UPDATE, None nếu không có
    def doc(self, db, obj) -> BanGhiDuyet
    def doc_nhieu(self, db, ids: list[int]) -> dict[int, BanGhiDuyet]
    def tom_tat(self, db, obj, user) -> dict
    def o_nhap(self, db, obj) -> list[dict]
    def kiem(self, db, obj, *, luc_duyet: bool, nhap: dict) -> None   # raise LoiDuyet(code, message)
    def khi_duyet(self, db, obj, *, nguoi: User | None, y_kien: str | None, nhap: dict) -> None
    def khi_tu_choi(...) -> None; def khi_tra_ve(...) -> None; def khi_rut(self, db, obj, *, nguoi) -> None
    def xem_duoc(self, db, user, obj) -> bool
    def dong(self, db, obj) -> list[dict]                       # dòng hàng {id, ten, ...}, để tick dòng cần sửa và so lần gửi sau; loại không có dòng trả []
    cot_dong: tuple[CotDong, ...]                               # nhãn cột dòng hàng, trả ra lineFieldInfo
    def truong_an(self, db, user) -> set[str]                   # trường tiền người này không được xem, máy chủ bỏ khỏi mọi câu trả lời
    def trang_thai(self) -> dict                                # {states: [{key,label,tone}], moves: [{from,to,label}]}
    def mau_thu(self, db, limit: int) -> list[dict]

# backend/app/services/duyet/may.py — không hàm nào tự commit, người gọi commit; tin báo đẩy sau commit
def gui_duyet(db, loai: str, ban_ghi_id: int, *, actor: User, tu_qua_buoc_dau: bool = False, loi_nhan: str | None = None) -> DuyetLuot | None
def gui_nhieu(db, loai: str, ids: list[int], *, actor: User, tu_qua_buoc_dau: bool = False) -> None
def quyet(db, viec_id: int, *, actor: User, duyet: bool, y_kien: str | None, tra_ve: int | None = None, nhap: dict | None = None) -> DuyetLuot
def quyet_nhieu(db, viec_ids: list[int], *, actor: User, duyet: bool, y_kien: str | None) -> tuple[list[int], list[tuple[int, str]]]
def viec_cua(db, loai: str, ban_ghi_ids: list[int], user_id: int) -> dict[int, int]   # bản ghi -> việc đang chờ người này
def rut_lai(db, loai: str, ban_ghi_id: int, *, actor: User) -> None
def dong_luot(db, loai: str, ban_ghi_id: int, *, ly_do: str) -> None                  # chứng từ bị hủy, xóa ngoài luồng duyệt
def quet(db, luc: datetime) -> None                                                    # nhắc hạn, quá hạn, bắt đầu ủy quyền, gửi lại tin sót
```

`gui_duyet` trả `None` khi không phải qua ai: `khi_duyet` đã chạy xong. `tu_qua_buoc_dau` dùng cho lập hộ.

### Bảng

`duyet_luong(id, loai unique, bat, ban_hien_tai, tao_luc, sua_luc)`, `duyet_luong_ban(id, luong_id, so_ban, so_do JSON, nguoi_luu_id, luu_luc)` duy nhất theo
`(luong_id, so_ban)`, `duyet_nhat_ky_luong(id, luong_id, viec, gia_tri, nguoi_id, luc)`, `duyet_luot`, `duyet_viec`, `duyet_uy_quyen`: cột theo
`database/main/migrations/202611211900_create_approval.ts` cộng `active`, `route` của `202612141000`. Duy nhất `(loai, ban_ghi_id, vong)`; chỉ mục như bản gốc.

---

## Gói A: bộ máy duyệt ở máy chủ

Tệp: tạo `backend/app/models/duyet.py`, `backend/app/repositories/duyet_repo.py`, `backend/app/services/duyet/{__init__,so_do,dang_ky,nguon,may,thong_bao,cau_hinh,luot_chay}.py`,
`backend/app/routers/duyet.py`, `backend/tests/duyet/`; sửa `db_migrations.py` (0538), `models/__init__.py`, `main.py`, `seed.py` (module quyền), `docs/DB_SCHEMA.md`,
`chuong_thong_bao.py`, `thong_bao_man.py`, `audit_registry.py`.

Đọc trước: `packages/approval-graph/src/*`, `server/approval/{service,sources,state,graph,design,runs,log,notify}.ts`, `.agents/rules/approval.md`.

- [ ] A1. `so_do.py`: `chuan_hoa(raw, truong)`, `duong_di(so_do, gia_tri)`, `kiem_so_do(so_do, truong, nguoi_giu_vai)`, `san_sang`, `to_tien`, `hau_due`, `gan_nhat_da_qua`. Ca thử lấy
  từ `packages/approval-graph/tests/{route,check}.test.ts`, chuyển thành tệp JSON `backend/tests/duyet/ca_so_do.json` (sơ đồ, giá trị, kết quả mong đợi) để gói B
  chạy cùng tệp đó bằng vitest. Đủ mọi mã lỗi R và lưu ý W của bản gốc.
- [ ] A2. Bảng, migration 0538, module quyền `quy_trinh_duyet` (Xem, Sửa) cấp sẵn cho vai đang có `phong_ban:manage_permissions`. Test chạy migration hai lần.
- [ ] A3. `nguon.py` và `may.py`. Một loại giả `LoaiThu` nằm trong test. Mỗi ý một test: không có luồng hoặc luồng tắt thì duyệt ngay; một người, tất cả, lần lượt, đủ số;
  điều kiện theo mốc và tự đặt; song song, hai nhánh xong cùng lúc chỉ mở bước sau một lần; năm kiểu từ chối; gửi lại từ đầu và tiếp tục; người lập bị loại, `allowSelf`
  thì nhận; `scope: unit` chỉ lấy người trùm phòng; `tu_qua_buoc_dau` qua đúng bước đầu, bước sau vẫn chờ; không tìm được ai hai kiểu; ủy quyền; người đã duyệt ở bước
  tổ tiên thì tự qua; hỏi ý kiến, thêm sau, thêm cùng, chuyển; rút lại chỉ khi chưa ai quyết; `kiem` chặn thì việc vẫn chờ; người thứ hai bấm nhận câu
  "{tên} đã quyết việc này"; khóa tài khoản thì chuyển việc; quá hạn ba kiểu; `gui_nhieu` 300 bản ghi có số câu SQL không tăng theo số bản ghi.
- [ ] A4. API đủ bảng trên, SSE loại `duyet` cho người có việc và người gửi, tin chuông `duyet_viec_moi`, `duyet_ket_qua`, `duyet_nhac_han` không chứa số tiền. Danh sách việc: số câu SQL không
  tăng theo số dòng. Test quyền: người khác nhận 404, thiếu quyền cấu hình nhận 403.
- [ ] A6 (làm trước A5). Đường đi của chứng từ theo `server/process/path.ts`, `server/approval/changes.ts`: `road`, `route/preview`, `lineIds` khi trả lại, lời nhắn và phần đã sửa khi gửi lại.
  Xem trước dùng đúng hàm của `gui_duyet`, thiếu người duyệt thì liệt kê chứ không báo lỗi. Test: nhánh đã đi và nhánh không đi, ba lần gửi, trường tiền bị giấu ở cả mốc và tên nhánh.
- [ ] A5. Lượt quét mỗi phút trong `lifespan`, chỉ một tiến trình chạy (theo khuôn khóa của các vòng quét đang có).

Đạt khi: mọi test trên xanh, `test_schema_documented` và `test_catalog_registry` xanh, đối chiếu từng luật ở mục "How it plugs in" và "Flow as a branching diagram" của
`approval.md` ghi rõ đã có hay cố ý bỏ.

## Gói B: màn Quy trình duyệt

Tệp: tạo `frontend/src/lib/so-do-duyet/` (lấy từ `packages/approval-graph/src`, sửa theo mục Sơ đồ), `frontend/src/api/duyet.ts`, `frontend/src/pages/quy-trinh-duyet/`; sửa `AppShell.tsx`,
`Sidebar.tsx`, `PermissionMatrix.tsx` (dòng `quy_trinh_duyet`).

Chuẩn: ảnh `qt-01` đến `qt-10`, `docs/design/luong-duyet-dag.md` mục 4 đến 10, `client/pages/settings/process/`.

- [ ] B1. Thư viện sơ đồ cùng test gốc chạy xanh bằng vitest (`route`, `check`, `edit`, `diff`), thêm test cho `scope`, `allowSelf`.
- [ ] B2. Ba tab và bảng loại chứng từ (ảnh 01).
- [ ] B3. Trang luồng: sơ đồ, dấu cộng, thẻ ba dòng, đường từ chối khi rê, thu phóng, bảng cấu hình bước và điều kiện, song song, menu từ chối, "một bước ở trên", danh sách
  lỗi có nút sửa, hoàn tác, phím tắt, thanh lưu, luồng trống có mẫu gợi ý (ảnh 02 đến 05, 07). Vẽ bằng SVG và thẻ HTML theo `layoutFlow`, không thêm thư viện.
  **Phần đặt điều kiện rẽ nhánh là một mục nhận riêng**, làm đủ từng gạch ở mục "Đặt điều kiện để rẽ nhánh" của thiết kế, bám `condition-sentences.tsx`; test vitest theo
  `tests/client/process-conditions.test.ts`; ảnh riêng cho chia theo mốc, tự đặt điều kiện, từng loại ô giá trị, tab Khác, nhánh lồng nhánh.
- [ ] B4. Thử với chứng từ và giả sử từ chối, tab Trạng thái, tab Nhật ký có so hai bản.
- [ ] B5. Tab Ủy quyền, ngăn Thay hẳn một người, tab Lượt chạy và ngăn một lượt (ảnh 08 đến 10).
- [ ] B6. Bản 390 dạng danh sách dọc như mục 5.7.

Khi A chưa xong thì chạy với dữ liệu giả trong `frontend/src/pages/quy-trinh-duyet/__thu__/`, không để lọt vào bản dựng. Đạt khi: chạy thật với máy chủ của A, từng ảnh đặt cạnh ảnh
chuẩn cùng khổ và nói được mỗi chỗ khác, `tsc` xanh.

## Gói C: Hộp thư, Công việc › Duyệt

Tệp: tạo `frontend/src/components/duyet/` (`ThanhQuyet`, `DaiQuaAi`, `ChuoiNguoi`, `HoanDuyet`, `HopTraLai`), `frontend/src/pages/hop-thu/`, `frontend/src/pages/cong-viec/`,
`backend/app/routers/hop_thu.py`, `backend/app/services/hop_thu.py`; sửa `Sidebar.tsx`, `AppShell.tsx`, `ChuongThongBao.tsx`, `MobileTabBar.tsx`, bảng `thong_bao_da_doc(user_id, thong_bao_id)`.

Chuẩn: ảnh `chu-01`, `chu-03`, `qt-11` đến `qt-13b`; `.agents/rules/inbox.md`, `client/extensions/nocobase-inbox/`, `client/pages/work/{index,approvals-tab,shared,dialogs}.tsx`,
`client/components/approval/{decision-bar,person-chain,step-strip,task-panel}.tsx`; câu chữ ở `client/locales/{inbox-page,work-steps}/vi-VN.ts`.

- [ ] C1. `GET /api/hop-thu?tab=all|todo|unread|done&loai=&overdue=&q=&cursor=` gộp việc duyệt và dòng chuông, phân trang ở máy chủ, không trùng (tin "có việc duyệt" gộp vào việc đó, tin giống nhau
  trong ngày gộp "N lần"); đánh dấu đã đọc từng dòng, cả ngày, tất cả; `GET /api/hop-thu/dem` là nguồn duy nhất của mọi con số.
- [ ] C2. Hộp thư: bốn tab có số; tìm; lọc loại và quá hạn; đã đọc hết; menu (Ủy quyền của tôi, Phím tắt); gom theo ngày; dòng có chấm chưa đọc, tiền, hạn, giờ, rê chuột ra nút duyệt nhanh và mở;
  ngăn đọc: tiêu đề, mã, tiền lớn, hạn, dải người có thanh màu, bảng dòng hàng, dữ kiện; đáy: ô ý kiến, Mở chứng từ, Thêm (bốn mục), Trả lại, Duyệt, Duyệt và sang việc kế tiếp; tick nhiều; "Đã hết."
- [ ] C3. Công việc › Duyệt: đủ ba chế độ, cột, menu dòng, duyệt nhiều như thiết kế. Khung màn đã có thanh tab để gói J thêm Việc của tôi; trước khi J xong thì không hiện tab trống.
- [ ] C4. Duyệt chờ 5 giây có Hoàn tác, dùng chung cho mọi nơi; rời trang hay đóng tab thì vẫn gửi; người khác duyệt trước thì nói tên người đó.
- [ ] C5. Đường dẫn từ chuông và thông báo app mở đúng việc; phím tắt như bản gốc.

Đạt khi: bấm thật bằng loại thử, hai người hai cửa sổ thấy nhau ngay, ảnh so chuẩn ở 1440, 1024, 390.

## Gói K: tab Quy trình, dải gửi duyệt, khối duyệt trên ngăn chứng từ

Tệp: tạo trong `frontend/src/components/duyet/`: `DuongDi.tsx` (sơ đồ ngang), `TabQuyTrinh.tsx`, `DaiGuiDuyet.tsx`, `DaiTraLai.tsx`, `NutDuyetChungTu.tsx`, `duongDi.ts`. Gói C giữ `ThanhQuyet`, `HoanDuyet`, `HopTraLai`; K chỉ dùng lại.

Chuẩn: ảnh `chu-02`; `client/components/approval/{road-view,road-diagram,send-strip,submit-actions,approval-progress,choice-select}.tsx`, `road-model.ts`, `road-branches.ts`, `resend-note.ts`, `send-preview.ts`;
`client/locales/work-steps/vi-VN.ts` phần `docRoad`; test `tests/client/` liên quan.

- [ ] K1. `duongDi.ts` với test vitest: thứ tự ô, ô rẽ nhánh có giá trị thật, câu của nhánh không đi, song song, nhiều lần gửi, bước bỏ qua, bước tự qua, duyệt thay.
- [ ] K2. `TabQuyTrinh`: ô ngang trên, bảng lịch sử dưới, như ảnh `chu-02`. Hẹp thì xếp dọc.
- [ ] K3. `DaiGuiDuyet` cho phiếu nháp, `DaiTraLai` cho phiếu bị trả, tick dòng cần sửa khi trả lại, ô nhắn khi gửi lại.
- [ ] K4. `NutDuyetChungTu` cho đầu ngăn: Thêm, Trả lại, Duyệt, menu; người không giữ việc chỉ thấy chip trạng thái.

Đạt khi: đặt cạnh `chu-02` cùng khổ không chỗ nào thiếu. Gói này chưa gắn vào màn thật, gói D, E, F gắn.

- [ ] K5. Nút "Mở chứng từ" ở ngăn một lượt chạy (`pages/quy-trinh-duyet/NganLuot.tsx`, ảnh `qt-10`): nối theo từng loại chứng từ khi gói D, E, F gắn ngăn của loại đó.

## Gói D: Báo giá, Đơn mua hàng, bỏ màn Kế toán

- [ ] D1. `services/duyet/loai/bao_gia.py`, `don_mua_hang.py`; tách commit khỏi `record_approval`, `change_status`, `submit`, `approve`, `reject`. Báo giá: từ chối là Bị từ chối như nay, trả về là về
  Nháp. Bắt ghi ý kiến khi duyệt báo giá là một ô bật trên bước, luồng ban đầu bật.
- [ ] D2. Migration dựng luồng ban đầu đúng mục "Ngày đưa lên" của thiết kế, mở lượt cho chứng từ đang chờ. Test so: với từng vai cũ, tập người duyệt được trước và sau bằng nhau.
- [ ] D3. Ngăn Báo giá và Đơn mua có tab Quy trình, dải gửi duyệt, dải trả lại, nút duyệt của gói K; bố cục đầu ngăn theo ảnh `chu-02`, không làm tab Chứng từ và Bình luận. Bỏ `frontend/src/pages/ke-toan/don-mua-hang/`, API và các chỗ ăn ké theo bảng mục 3 của thiết kế; Phiếu chi, Công nợ mở ngăn đơn mua chỉ xem.
- [ ] D4. Sửa tài liệu Kinh doanh, Cấu hình phần nói về duyệt báo giá và đơn mua.

## Gói E và F: đơn nhân sự

- [ ] Mỗi loại một tệp trong `services/duyet/loai/`, giữ mọi điểm ở bảng mục 4 của thiết kế. Mọi đường cũ (duyệt lẻ, duyệt nhiều, lập hộ, xin hủy) gọi `may.py`; có test quét không còn hàm nào khác đổi trạng thái.
- [ ] Migration dựng luồng ban đầu theo thứ tự nguồn: Trưởng đơn vị của người đứng tên, các vai phạm vi Tất cả, rồi mới tới vai phạm vi phòng (`scope: unit`) cho người chưa được
  hai nguồn trên phủ. Test so tập người duyệt trước và sau. Không chỗ nào trong code tự lọc tổ trưởng ngoài cấu hình của bước.
- [ ] Tab Duyệt cũ thành danh sách tra cứu, nút duyệt chỉ hiện cho người giữ việc; ngăn của mỗi đơn có tab Quy trình và nút duyệt của gói K.
- [ ] Cập nhật hồ sơ có số tài khoản mà người duyệt thiếu quyền Sửa lương: chặn và nói rõ.
- [ ] Sửa tài liệu Nhân sự và lương.

## Gói I: phân việc ở máy chủ

Tệp: tạo `backend/app/models/phan_viec.py`, `backend/app/repositories/phan_viec_repo.py`, `backend/app/services/phan_viec/{__init__,khau,nhan_viec,may,mo_ta,thong_bao}.py`, `backend/app/routers/phan_viec.py`, `backend/tests/phan_viec/`.

Chuẩn: `server/assignment/*`, `.agents/rules/assignment.md`, `docs/design/assignment.md`, `tests/server/{assignment,work-steps,work-receivers,receivers-heads}.test.ts`.

- [x] I1. Bảng `phan_viec_khau` (bật, hạn chia, hạn làm, số bản), `phan_viec_khau_ban`, `phan_viec_nhan` (loại chứng từ, vai, cách, người), `phan_viec` theo hai migration gốc, migration và DB_SCHEMA.
- [x] I2. `khau.py`: mười khâu ở thiết kế, mỗi khâu một hàm `do_con_lai(db, ids)` gọi đúng hàm hàng chờ đang có. Test so: với cùng dữ liệu, tổng còn lại bằng màn hàng chờ cũ.
- [x] I3. `may.py`: sinh việc khi nguồn tới trạng thái, cập nhật còn lại, tự xong, mở lại, chia, nhận, tự làm, trả lại, chia theo món, thu lại; nguồn hủy thì việc hủy; người nghỉ việc thì về hàng; hai người nhận cùng lúc thì
  một người được. Lập lệnh sản xuất dùng người được giao sẵn có.
- [ ] I4. API theo mục Endpoints của `assignment.md`, tiền tố `/api/phan-viec`; điền `work`, `pending`, `next` cho đường đi của gói A. Danh sách không tăng số câu SQL theo số dòng. Test quyền: việc người khác là 404.
- [ ] I5. SSE, chuông, nhắc hạn trong lượt quét của gói A.

## Gói J: Việc của tôi, Việc phòng, ngăn một việc, khai người nhận

Tệp: `frontend/src/pages/cong-viec/` (thêm `ViecCuaToi`, `ViecPhong`, `ChonNguoi`, `NganViec`, `LocViec`, `DaiViecTrenPhieu`), `frontend/src/api/phanViec.ts`, phần nhận việc trong màn Vai trò và quyền, tab Phân việc trong `quy-trinh-duyet/`.

Chuẩn: ảnh `chu-04`; `client/pages/work/{mine-table,unit-table,item-drawer,assignee,filter,work-form-bar}.tsx`, `client/components/assignment/`, `client/pages/settings/process/work-steps.tsx`; câu chữ `workPage`.

- [ ] J1. Việc của tôi. J2. Việc phòng và chọn người. J3. Ngăn một việc, chia theo món, trả lại. J4. Nút Làm mở đúng màn lập, điền sẵn, có dải việc trên phiếu cho cả mười khâu.
- [ ] J5. Khai người nhận ở vai trò, hạn ở tab Phân việc. J6. Khổ 1024 và 390 dạng thẻ.
- [ ] J6b. Hộp thư chỉ có tin và việc duyệt; việc được giao nằm ở màn Công việc, không thành dòng riêng và không vào số "Cần duyệt" (`inbox.md` dòng 16, `use-inbox-data.ts` dòng 165; sửa lại bản
  viết trước vì viết sai). Tin về việc (được giao, chờ chia, bị trả, quá hạn) vào nhãn lọc "Việc được giao", bấm mở đúng ngăn một việc (`?workItem=`).
- Chia phiên: C làm J1, J2, J3, J6, J6b; B làm J5 rồi J4. Tệp của C ở `components/phan-viec/` đặt tên riêng, không sửa `KhoiPhanViec`, `usePhanViec`, `phan-viec.css`, `api/phanViec.ts` của B.

Đạt khi: đi trọn bằng chuột từ đơn mua duyệt xong tới Nhận hàng rồi Ghi hóa đơn mua qua ba người, mỗi người chỉ mở Công việc.

## Gói G: Phiếu giao hàng

Thiết kế: `docs/superpowers/specs/2026-12-24-phieu-giao-hang-design.md`. Kế hoạch: `docs/superpowers/plans/2026-12-24-phieu-giao-hang.md`. Chuẩn: ảnh `gh-01` đến `gh-14`.

## Gói H: Hà Phương, ma trận phân quyền, tài liệu

- [ ] Gộp sang `D:\jobs\HAPHUONG`, sửa phần chỉ có ở đó, luồng ban đầu theo thiết kế.
- [ ] Làm đúng mục "Ma trận phân quyền" của thiết kế và bốn bước kiểm cuối, cả hai repo.
- [ ] Soát lại mọi cuốn tài liệu có nhắc tới duyệt.

## Dễ sai, phải có test

- Hai người duyệt cùng lúc, hoặc một người bấm hai lần: chỉ một kết quả, người sau nhận câu rõ ràng.
- Đơn mở từ trước khi nâng cấp: vẫn có người duyệt.
- Người duyệt nghỉ việc khi đang giữ việc: việc không mất.
- Kỳ công hoặc kỳ lương chốt trong lúc đơn đang chờ: bấm duyệt bị chặn, đơn không đổi.
- Tổ trưởng không thấy và không duyệt được đơn tổ khác, kể cả gọi thẳng API bằng id.

## Bảng nghiệm thu theo mục tiêu của chủ dự án

Bảng mục tiêu và mức đã đạt nằm ở đầu tệp [lời dặn của chủ dự án](2026-12-24-loi-dan-cua-chu.md), chỉ giữ một chỗ để không lệch nhau.
