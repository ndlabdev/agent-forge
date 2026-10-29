# Thẻ duyệt (Approval) — rà soát và phương án vá

Ngày 2026-10-29. Bạn hỏi vì sao phần "Tool input" trên thẻ duyệt là một object JSON, rồi yêu cầu xem lại lỗi và đưa phương án vá.

**Đã xem:**
- 5 chỗ hiển thị một yêu cầu duyệt:
  1. `components/approval/Card.vue`, dùng ở chat (`chat/ApprovalPrompt.vue`), trang run khi đang tạm dừng (`run/PendingApproval.vue`) và danh sách `/approvals`;
  2. trang chi tiết `pages/approvals/[id].vue`;
  3. `run/LiveStream.vue`: duyệt inline khi run đang chạy (browser).
- Phía backend: cách engine tạo `tool_input` (`core/engine.py`: `_shown_input`, `_sanitize_tool_input`, `_wait_approval`), API duyệt (`api/v1/approvals.py`) và việc dọn approval quá hạn (`workers/tasks.py`: `_process_paused_runs`).
- 46 approval thật trong DB dev, gồm 8 loại tool.

**Canvas (hiện trạng + 3 phương án):** https://claude.ai/artifact/DrXWpqDEbp5YTbq6UHfQ5e

## 1. Lỗi tìm thấy

| # | Loại | Ở đâu | Hiện trạng | Bằng chứng |
|---|---|---|---|---|
| A1 | Hiển thị | Cả 5 chỗ | `tool_input` được in nguyên `JSON.stringify(...)`. Người duyệt phải đọc JSON mới biết agent sắp làm gì | Ảnh bạn gửi; `Card.vue:101`, `[id].vue:174`, `LiveStream.vue:156` |
| A2 | Hiển thị | Browser | `why` hiện 2 lần: trong khung vàng và trong JSON. `"ref": "e13"` là mã nội bộ của trang, người duyệt không hiểu | approval `6a4d85d3…` |
| A3 | Sai nội dung | Khung vàng | Dòng mô tả cố định "This may not be undoable…" lặp lại đúng câu `why` của browser. Với lý do từ **guardrails** (`http_request`: "this run read content that looks like a prompt injection…") câu này còn sai, và icon con trỏ chuột cũng sai | `Card.vue:76-83`; approval `http_request` có `why` từ guardrails |
| A4 | Thiếu | Trang chi tiết | Không hiện `why` (chỉ nằm trong JSON) | `[id].vue` |
| A5 | Không nhất quán | Tên tool | Thẻ ghi "Web Browser", trang chi tiết ghi `browser`, LiveStream ghi "Approval needed: browser". MCP hiện `mcp_ikl82v_create_ticket`; chuông và push cũng dùng tên thô | `[id].vue`, `LiveStream.vue:148`, `tasks.py:1472` |
| A6 | Đọc khó | Văn bản dài | `break-all` cắt giữa từ ("httpb / in.org"). Nội dung dài (`file_create`) chỉ thấy vài dòng trong ô cuộn 128 px | ảnh 390 px |
| B1 | **Lỗi** | Approval "chết" | Approval inline (browser) của một run đã kết thúc vẫn `pending` mãi. Bộ dọn chỉ hết hạn approval của run đang `waiting_approval`. Approval `6a4d85d3…` vẫn pending từ 20/10 (run `timeout`: "Task exceeded time limit") | SQL; `tasks.py:1770-1783` |
| B2 | **Lỗi** | Duyệt approval chết | Bấm Approve vẫn trả 200 và toast "Tool approved — resuming run", nhưng không có gì chạy tiếp. Approval đó còn được đếm trong số đang chờ | `approvals.py:178-226` |
| B3 | **Lỗi** | Trang chi tiết | Ghi "Without a decision by 10/20/2026, 3:11 PM…": hạn đã qua 9 ngày nhưng vẫn cho Approve | ảnh `detail_browser_pending` |
| S1 | **Bảo mật** | Che bí mật | `_SENSITIVE_KEYS` thiếu `webhook_url` (Slack incoming webhook: ai có URL là gửi được tin), `service_account_key` (JSON có private key của Google) và `presigned_url` (S3). Ba trường này hiện rõ trên thẻ duyệt, cho cả quản lý trong tổ chức, trong các bước của run và trong sự kiện stream. Hàm che bí mật cũng không đi vào list | `engine.py:91-111`; schema của `slack_notify`, `google_sheets`, `s3_upload` |
| S2 | Bảo mật (thiết kế) | Tool có sẵn | Slack, GitHub, Google Sheets và S3 nhận bí mật **làm tham số của model**, nên bí mật đi qua LLM. Custom tool, MCP và browser đã đọc từ Secrets (`{{NAME}}`). Ngoài phạm vi lần này; đề xuất làm sau | `custom_tool_executor.py`, `browser.py` |
| X1 | Accessibility | `/approvals` (sáng) | axe báo `color-contrast`: badge "pending" (chữ 8 px), chữ vàng trong khung vàng, nhãn nút Approve và Reject. Lỗi `aria-allowed-attr` ở accordion của sidebar có trên mọi trang, không thuộc thẻ duyệt | ap_axe |

**Đã kiểm, không phải lỗi:**
- Cả 3 đường lưu (approval khi tạm dừng, approval inline, bước của run) đều qua `_sanitize_tool_input`.
- Chữ gõ vào ô mật khẩu được browser che ("••••").
- Quyết định duyệt có điều kiện `status = pending`, nên không có hai quyết định cùng thắng.
- Snapshot để resume giữ input gốc: cần cho việc chạy tiếp, và chỉ nằm trong state nội bộ.

## 2. Chấm điểm hiện trạng: 12 / 40

| Tiêu chí | Điểm |
|---|---|
| Biết agent sắp làm gì trong 3 giây | 1 |
| Đọc được mà không cần hiểu JSON | 1 |
| Lý do rõ, không lặp | 2 |
| Đúng theo nguồn (browser hay guardrails) | 1 |
| Nhất quán giữa 5 chỗ, chuông và push | 2 |
| Trạng thái đúng (hết hạn, run đã kết thúc) | 1 |
| Che bí mật | 2 |
| Accessibility | 2 |

## 3. Phương án

**Phần không cần chọn (lỗi và bảo mật), làm ngay ở AP0:**
- S1: thêm `webhook_url`, `service_account_key`, `presigned_url` vào danh sách che; đi vào cả list.
- B1: bộ dọn hết hạn **mọi** approval `pending` quá `created_at + timeout` (thêm 60 giây) mà run không còn `waiting_approval`, và mọi approval `pending` của run đã kết thúc. Approval `6a4d85d3…` sẽ tự hết hạn ở lần dọn đầu tiên.
- B2: API duyệt từ chối approval đã quá hạn hoặc thuộc run đã kết thúc (`APPROVAL_EXPIRED`) và đánh dấu nó hết hạn. UI hiện "Đã hết hạn" thay vì toast "resuming".

**Phần giao diện, cần bạn chọn 1 trong 3 hướng (canvas):**
- **A. Tóm tắt + trường** (đề xuất):
  - một câu nói agent sắp làm gì, ví dụ "Click “Submit order” on httpbin.org", "POST to host.docker.internal:8765/report", "Create a ticket in Desk Approve 110803: Printer offline", "Email team@… · Weekly digest";
  - các trường quan trọng có nhãn (Người nhận / Tiêu đề / Nội dung; Method / URL / Body…);
  - lý do hiện một lần, icon và giọng đúng theo nguồn (browser: "may not be undoable"; guardrails: "đọc phải nội dung giống prompt injection");
  - JSON gốc gập trong "Show details".
- **B. Xem trước như thật:** email hiện như một email, request như một dòng HTTP kèm body, ticket như một thẻ ticket, browser như một nút được đánh dấu trên trang. Đẹp và rõ nhất, nhưng mỗi tool cần một mẫu riêng, nhiều việc hơn.
- **C. Một dòng:** chỉ câu tóm tắt và chip lý do; trường và JSON đều gập. Gọn nhất, hợp với chat và run, nhưng nội dung email hay body phải mở ra mới thấy.

Dù chọn hướng nào:
- Câu tóm tắt dùng chung cho cả 5 chỗ.
- Chuông và push dùng tên dễ đọc ("Web Browser", "create_ticket · Desk Approve 110803 (MCP)") và **không** đưa nội dung lên push.
- Badge trạng thái viết hoa chữ đầu, đủ tương phản. Nút đủ tương phản.

## 4. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **AP0** | S1, B1, B2 (backend) | pytest: khoá mới bị che (cả trong list); approval chết hết hạn qua bộ dọn; duyệt approval chết → 400 `APPROVAL_EXPIRED`; approval của run đang `waiting_approval` không đổi. Review rồi commit |
| **AP1** | `utils/approvalSummary.ts`: tool → câu tóm tắt, trường, lý do theo nguồn; tên tool qua `useToolMaps`; test đơn vị cho từng tool có trong DB dev và cho `email_send`, `slack_notify` | vitest / typecheck |
| **AP2** | Thẻ theo hướng đã chọn ở cả 5 chỗ; trang chi tiết hiện lý do, hết hạn đúng; chuông và push dùng tên dễ đọc; sửa tương phản | E2E trên tài khoản demo, bấm Approve và Reject thật; axe sáng và tối, 1440 và 390; ảnh trước và sau; bạn duyệt rồi mới commit |
| **AP3** | Chụp lại `public/landing/approval.webp` bằng một lần duyệt `email_send` thật (Weekly News Digest) | So ảnh trên landing |
| Sau | S2: Slack, GitHub, Google Sheets, S3 đọc bí mật từ Secrets | Kế hoạch riêng |

## 5. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Hướng giao diện: A, B hay C? | **A**. Nếu muốn, lấy thêm phần xem trước email của B, vì email là hành động rủi ro phổ biến nhất |
| Q2 | Làm AP0 (lỗi và bảo mật) ngay, không chờ Q1? | **Có**: không phụ thuộc giao diện |
| Q3 | Push và chuông có hiện câu tóm tắt không (ví dụ "Email team@…")? | **Không**: chỉ hiện tên tool và tên agent; nội dung có thể lộ trên màn hình khoá |
| Q4 | S2 (bí mật đi qua model ở 4 tool có sẵn) lên kế hoạch riêng? | **Có**, sau AP3 |

## 6. Tiến độ

Bạn chọn theo đề xuất (2026-10-29): Q1 A, Q2 có, Q3 không hiện nội dung, Q4 làm sau.

- **AP0, commit `21135e5`:**
  - che `webhook_url`, `service_account_key`, `presigned_url`, cả trong list;
  - bộ dọn hết hạn approval inline sau hạn 60 giây, và mọi approval của run đã kết thúc;
  - duyệt approval quá hạn hoặc của run đã kết thúc trả `APPROVAL_EXPIRED`;
  - chuông và push dùng tên tool dễ đọc (`core/tool_label.py`);
  - danh sách approval có `agent_name`.
  - Kiểm thử: 1868 test backend qua (cả Postgres); mutation test bắt được cả hai lỗi cũ.
- **AP1–AP3, chưa commit, chờ bạn duyệt:**
  - `utils/approvalSummary.ts` (9 unit test bằng bun, trên input thật) và `components/approval/Summary.vue`;
  - thẻ duyệt, trang chi tiết, live stream; xử lý `APPROVAL_EXPIRED`; trạng thái Expired ngay khi quá hạn; tương phản;
  - ảnh landing `approval.webp` mới: email thật của Weekly News Digest.
  - Kiểm thử: E2E 19/19 trên tài khoản demo với LLM thật (Gemini; Anthropic và OpenAI đã hết credit); axe sạch ở thẻ và trang chi tiết.
  - Trang review: https://claude.ai/artifact/CZp7KkT8AHLjaXgJV2Qrpd
- **Chấm lại:** 36/40.
- **Phát hiện mới:** chat của agent nhiều bước không hiện approval của bước con. Đề xuất làm thành việc riêng.
