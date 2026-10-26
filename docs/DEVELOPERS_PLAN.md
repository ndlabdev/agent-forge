# Developers — kế hoạch nâng cấp

> 2026-10-26. Làm theo cách đã dùng cho Dashboard, Analytics và Activity:
> kịch bản → chấm điểm trên ảnh chụp → 3 hướng mockup bằng dữ liệu thật → bạn chọn → code → ảnh trước / sau → bạn duyệt rồi mới commit.
>
> **Canvas (khảo sát + 3 hướng):** https://claude.ai/artifact/FBHQYg3TGxHN5pYMfBJUZ5
>
> Chưa sửa code. Đang chờ bạn trả lời §7.

## 1. Hiện trạng — đối chiếu với router thật

Trang `/developers` lấy dữ liệu từ một danh sách viết tay, `composables/useDeveloperExamples.ts` (814 dòng). Tôi viết script duyệt mọi route của `/api/v1` và kiểm tra dependency nào nhận API key (`require_scope`):
- 315 route tất cả;
- **93 route gọi được bằng API key**.

| | Số |
|---|---|
| Endpoint trang ghi | 55 |
| … mà API key gọi được và ghi đúng | 36 |
| … ghi là "JWT only" (Batch 9, Secrets 5, Approvals 3): nằm chung với API nhưng key không dùng được | 17 |
| … **sai** | 3 (bên dưới) |
| Endpoint key gọi được nhưng **không được ghi** | **57** |

**Ghi sai:**
- `POST /runs/{id}/cancel` **không tồn tại**, gọi vào sẽ ra 404. Cả app cũng không có cách dừng một run đang chạy.
- `GET /runs/{id}/trace` ghi scope `runs:read`, nhưng route chỉ nhận phiên đăng nhập.
- `POST /secrets/{id}/toggle`: method thật là `PATCH`.

**Không được ghi (57):**

| Nhóm | Số |
|---|---|
| Gallery | 14 |
| **Evals** (scope `evals:read` / `evals:run` có từ trước nhưng trang không có dòng nào) | 12 |
| Memory | 8 |
| Knowledge (chi tiết, sửa, xoá tài liệu, KB của agent) | 6 |
| Schedules (sửa, tạm dừng / tiếp tục, chạy ngay, xem trước, sắp xếp) | 5 |
| Agents (import / export, ước tính bước, prompt) | 5 |
| Auto-Optimize | 3 |
| Runs export, Deep Research plan, Artifacts | 4 |

**Có nhưng không có trên trang:**
- Webhook trigger (URL có token, `wait`, idempotency).
- MCP / A2A (dùng agent từ Claude Code, Cursor).
- File `GET /developer/openapi.json`: có, nhưng không link tới, và bộ lọc tag đã cũ (có `platform-keys` là chỉ đăng nhập, thiếu evals…).

**Khác:**
- Ví dụ dùng model "sonnet".
- Bảng rate limit ghi "Free 60/min", trong khi gói Free không tạo được key.
- Mục lục bên trái không dính khi cuộn.
- Không có ô tìm kiếm.
- Mỗi dòng endpoint chỉ có method và path.
- Nhãn scope chữ 8 px.
- axe báo một lỗi tương phản.

## 2. Kịch bản

1. **Gọi agent từ backend của tôi** trong 5 phút: tạo key → curl với agent thật → nhận kết quả.
2. **CI:** sau mỗi lần deploy, chạy bộ test và làm hỏng build nếu kết quả tụt.
3. **Nối hệ thống khác:** webhook (gọi vào, nhận callback) hoặc MCP / A2A.
4. **Tra nhanh một endpoint:** method, path, scope, tham số, ví dụ.
5. **Sinh client:** tải OpenAPI.
6. **Gỡ lỗi:** 401 / 403 thiếu scope / 402 hết credit / 429 nghĩa là gì và cần làm gì.

## 3. Chấm điểm: 21 / 40

| Tiêu chí | Điểm |
|---|---|
| Đúng với API | 2 |
| Đầy đủ | 2 |
| Tìm nhanh | 2 |
| Bắt đầu nhanh | 3 |
| Rõ quyền (scope) | 3 |
| Ví dụ copy được | 3 |
| Thứ bậc thị giác | 3 |
| Hoàn thiện | 3 |

Mục tiêu: ≥ 34.

## 4. Ba hướng (canvas)

| | A · Reference ba cột | B · Hướng dẫn trước | C · Console |
|---|---|---|---|
| Bố cục | Trái: tìm kiếm + nhóm có số đếm. Giữa: một endpoint (mô tả, tham số, lỗi). Phải: code cURL / Python / JS dùng **agent của bạn**, kèm response | 6 thẻ việc ("Run an agent", "Test in CI", "Webhooks", "MCP"…), mỗi thẻ là hướng dẫn từng bước kèm code; Reference ở một tab riêng | Chọn endpoint, điền form, bấm **Send** để gọi thật, xem response, kèm lệnh curl tương ứng |
| K1 gọi agent | ✓✓ | ✓✓ | ✓✓ |
| K2 CI | ✓ (có trang hướng dẫn) | ✓✓ | ✓ |
| K4 tra nhanh | ✓✓ | ✓ | ✓ |
| Rủi ro | Thấp | Thấp | Gọi thật: tốn credit, có thể xoá dữ liệu; cần chặn |
| Công sức | Vừa | Vừa | Nhiều |

**Đề xuất: A, cộng phần "Get started" của B** (Quickstart, Test in CI, Webhooks, MCP & A2A, Errors) ở đầu mục lục. C để sau, chỉ khi thật cần.

**Reference sinh từ OpenAPI** để không bị lệch như hiện nay:
- Backend gắn `x-scopes` vào từng operation, lấy từ `require_scope`.
- `/developer/openapi.json` chỉ gồm route gọi được bằng key.
- Trang đọc file spec này. Chỉ phần hướng dẫn và ví dụ là viết tay.
- Một test đảm bảo mọi route nhận key đều có trong spec, kèm mô tả.

## 5. Thêm hoặc sửa API

| # | Thay đổi | Scope | Vì sao |
|---|---|---|---|
| G1 | **`POST /runs/{id}/cancel`** (mới), thêm nút "Stop" trên trang run | `runs:create` | Trang đã hứa endpoint này; app cũng chưa có cách dừng run |
| G2 | `GET /runs/{id}/trace` nhận API key | `runs:read` | Đúng như trang đang ghi |
| G3 | `POST /agents/{id}/run?wait=60` (tối đa 120 giây): trả kết quả ngay trong lời gọi | `runs:create` | Hiện phải hỏi đi hỏi lại; webhook trigger đã có `wait` |
| G4 | Batch runs nhận API key | `runs:create` | Chạy hàng loạt từ code |
| G5 | Approvals nhận API key, scope mới `approvals:write` | mới | Duyệt từ Slack hoặc công cụ riêng |
| G6 | Scope mới `usage:read`: `/analytics/report`, số dư và giao dịch credit | mới | Theo dõi chi phí từ hệ thống của mình |
| G7 | OpenAPI: chỉ gồm route nhận key, có `x-scopes`, có link tải trên trang | — | Sinh client; Reference đọc từ đây |
| — | Secrets **giữ chỉ đăng nhập**, ghi rõ trên trang | — | Không đưa giá trị khoá ra qua API key |

## 6. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **DV0 — API đúng** | G1, G2, G3; spec G7 có `x-scopes`; test "mọi route nhận key đều có trong spec" | Test PG + đột biến |
| **DV1 — API thêm** | G4, G5, G6 (tuỳ câu trả lời) | Test PG phạm vi (key của tổ chức, key giới hạn agent) |
| **DV2 — giao diện** | Hướng đã chọn: Reference từ spec, tìm kiếm, mục lục dính, code dùng agent của bạn, Get started, tải OpenAPI | E2E thao tác thật (copy curl, chạy, so khớp), axe, 390 px |
| **DV3 — kết thúc** | `docs/features/developers.md`; ảnh trước / sau, chấm lại (≥ 34); bạn duyệt rồi mới commit giao diện | — |

## 7. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Hướng nào? | **A + Get started của B** |
| Q2 | Reference sinh từ OpenAPI (một nguồn duy nhất), chỉ hướng dẫn là viết tay? | Có |
| Q3 | G1: thêm endpoint dừng run, và nút "Stop" trong app? | Có |
| Q4 | G3: `?wait=` (tối đa 120 giây) khi chạy agent? | Có |
| Q5 | G4: batch runs qua API key? | Có |
| Q6 | G5: scope mới `approvals:write` để duyệt qua API? | Có |
| Q7 | G6: scope mới `usage:read` (Analytics report, credit)? | Có |
| Q8 | Ghi 14 endpoint Gallery lên trang? | Có, nhóm cuối của Reference |
| Q9 | Secrets giữ chỉ đăng nhập? | Có |
