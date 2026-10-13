# Các bước của agent (sau khi làm gọn) — bộ test case

> Thiết kế và quyết định: [`STEPS_SIMPLIFY_PLAN.md`](../STEPS_SIMPLIFY_PLAN.md) · Tài liệu tính năng: [`multi-step-agents.md`](multi-step-agents.md) · Chạy ngày 2026-10-13.
> Tài khoản `longdang0412@gmail.com` (gói Pro) · model `gemini-3.5-flash-lite` · stack dev (`docker compose`).
> Thao tác của người dùng (chọn mẫu, chọn agent, sửa bước, kéo / xóa bước, gửi tin nhắn, từ chối kèm ghi chú, duyệt, xem diff, khôi phục) làm **trên giao diện bằng Playwright**;
> kết quả kiểm bằng DB và API. Các ca nhóm K, J, L, N gọi thẳng API vì chúng kiểm chính API. Dữ liệu test **được giữ lại** để xem.
>
> Ký hiệu: ✅ đạt · ⚠️ đạt có ghi chú · 🐞 lỗi tìm thấy khi test (đã sửa).

## Tổng kết

| Nhóm | Số ca | Kết quả |
|---|---|---|
| T — test tự động | 5 | ✅ 5 |
| M — chuyển dữ liệu cũ | 3 | ✅ 3 |
| A — agent có từ trước, mở trong trình soạn mới | 4 | ✅ 4 |
| B — dựng từ mẫu "Draft → approve → publish" | 6 | ✅ 5 · 🐞 1 |
| C — chạy, từ chối kèm ghi chú, duyệt | 6 | ✅ 5 · ⚠️ 1 |
| D — kéo, xóa bước, nút Insert | 12 | ✅ 10 · 🐞 2 |
| E — ước tính credit | 1 | ✅ 1 |
| F — agent cần duyệt tool không làm bước được | 3 | ✅ 3 |
| G — "Classify → route" với điều kiện | 9 | ✅ 8 · ⚠️ 1 |
| H — chạy song song rồi tổng hợp | 5 | ✅ 5 |
| I — phiên bản, run cũ | 4 | ✅ 4 |
| J — xuất / nhập | 2 | ✅ 2 |
| K — API: viết theo số, các trường hợp bị từ chối | 2 (8 phép thử) | ✅ 2 |
| L — run chờ duyệt | 3 | ✅ 3 |
| N — không làm hỏng thứ khác | 2 | ✅ 2 |
| ERR — lỗi console trình duyệt | 5 lượt | ✅ 5 |

## Dữ liệu để xem lại

| Agent (Agents → tìm "Steps ·") | Có gì |
|---|---|
| **Steps · Draft, approve, publish** | Dựng từ mẫu. Có run bị từ chối kèm ghi chú rồi duyệt (xem task của lần làm lại ở trang run) và run duyệt ngay. |
| **Steps · Classify and route** | Ba run trong Chat: hóa đơn (bước 3 bị bỏ qua), lỗi kỹ thuật (bước 2 bị bỏ qua), hỏi giảm giá (cả hai bị bỏ qua). Trang run hiện "Skipped — condition not met". |
| **Steps · Two at once, one summary** | Một run: hai agent chạy cùng lúc, task của bước 2 có kết quả đứng dưới tên từng agent. |
| **Steps · Reorder check** | Tab Versions: diff đọc bằng số bước và lời. |
| **Steps · API, written by number** | Tạo qua API với `{{step_1.result}}`; có một batch 2 task. |
| **Steps · Draft, approve, publish (imported)** | Bản nhập lại từ file xuất, kèm bản sao hai agent của các bước. |
| **LangStack · Release note (steps)** | Agent có từ trước đợt này — để thấy dữ liệu cũ sau khi chuyển. |

Chi phí của đợt test: khoảng 23 credit (số dư còn 2.150).

## T. Test tự động

| # | Nội dung | Kết quả |
|---|---|---|
| T1 | Backend `pytest` với Postgres thật (`TEST_PG_URL`), không gồm `test_kb_hybrid_pg.py` | ✅ 1003 passed |
| T2 | Backend `pytest` không có Postgres | ✅ 892 passed |
| T3 | Riêng các bước: `test_pipeline_refs.py`, `test_pipeline_exec_pg.py`, `test_pipeline_api_pg.py`, `test_pipeline_schema.py`, `test_pipeline_graph.py` | ✅ 121 passed |
| T4 | Frontend ESLint các file đã sửa | ✅ 0 lỗi |
| T5 | Frontend `nuxt typecheck` | ✅ 0 lỗi |

Những gì chỉ test tự động chứng minh (không tạo được, hoặc quá tốn, trên stack dev):

- 10 run của một agent đang chờ duyệt → run thứ 11 kết thúc với `TOO_MANY_WAITING`; run đang chờ không chiếm chỗ chạy đồng thời của gói.
- Yêu cầu duyệt không ai trả lời được nhắc **đúng một lần** ở nửa thời gian.
- Một agent của bước song song lỗi + "Continue with the others": task của bước sau không chứa dòng lỗi nào.
- Bước lỗi + "Continue without it": bước đó không có kết quả; `{{previous}}` của bước sau là kết quả gần nhất có thật.
- Điều kiện đọc field của structured output; bảng chân trị 6 phép so ("YES." *is* "yes"; "disapproved" không *contains* "approved").
- Kết quả của một bước chứa `{{step_1.result}}` hay `{{input}}` là văn bản — không được thay lần hai.
- Từ chối 5 lần liên tiếp thì run dừng; 50 lượt bước thì cắt.
- Worker chết giữa bước, giao trùng task, checkpoint chưa kịp ghi (các ca từ đợt P1–P6 vẫn đạt với định dạng mới).

## M. Chuyển dữ liệu cũ (migration `wc3s4t5e6p7s`)

| # | Mục tiêu | Cách kiểm | Kết quả |
|---|---|---|---|
| M1 | Không bước nào đổi nghĩa | Chạy trên bản copy của DB dev; với 20 agent / 55 bước, so **task mỗi bước sẽ nhận** với cùng đầu vào, trước và sau | ✅ giống hệt |
| M2 | DB thật | Backup `~/agentforge-backups/2026-10-13-before-steps-simplify.dump`, rồi chạy | ✅ mọi bước có `id`, tham chiếu lưu theo id |
| M3 | Run cũ vẫn xem được | Mở một run nhiều bước của ngày trước (ca I4) | ✅ |

## A. Agent có từ trước

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| A1 | Đọc được ngay | Mở tab Steps của "LangStack · Release note (steps)" | 3 thẻ, mỗi thẻ một câu nói bước làm gì; bước duyệt ghi "step 1 is redone with your note" | ✅ |
| A2 | Tham chiếu hiện theo số | Mở bước 3 | Thấy `{{step_1.result}}`, `{{step_2.result}}`; không thấy id | ✅ |
| A3 | Lưu theo id | Xem DB | `{{step:<id>.result}}` | ✅ |
| A4 | Ước tính | Nhìn dưới danh sách bước | "≈ 2 credits per run" | ✅ |

## B. Dựng từ mẫu, không gõ ngoặc nhọn

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| B1 | Chỗ bắt đầu | New Agent → Agent with steps | 3 mẫu + "Start with one step" | ✅ |
| B2 | Mẫu được bày sẵn | Chọn "Draft → approve → publish" | 3 bước, chưa có chữ đỏ nào | ✅ |
| B3 | Lưu sớm thì nói thiếu gì | Bấm Create agent khi chưa chọn agent | "Choose the agent this step runs." trên bước 1 và 3; không lưu | ✅ |
| B4 | Chọn hai agent là xong | Chọn Writer cho bước 1, Reviewer cho bước 3 | Hết chữ đỏ; câu mô tả có tên agent | ✅ 🐞 |
| B5 | Ước tính trước khi lưu | — | "≈ 2 credits per run" | ✅ |
| B6 | Lưu đúng cấu trúc | Create agent | agent → approval → agent; "nếu từ chối" trỏ id bước 1; bước 3 dùng `{{previous}}` | ✅ |

🐞 **B4:** sau khi rời ô tên agent, dòng báo lỗi hiện ra đẩy cả trang xuống đúng lúc bấm, nên cú bấm kế tiếp (mở bước) bị trượt. Đã sửa: ô tên kiểm tra ngay khi gõ, không còn đợi lúc rời ô.

## C. Chạy, từ chối kèm ghi chú, duyệt

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| C1 | Bước duyệt hiện bản nháp | Chat → gửi yêu cầu | Run `waiting_approval`; thẻ duyệt hiện kết quả của bước 1 (bước duyệt không có câu hỏi) | ✅ |
| C2 | Ghi chú được lưu | Reject, gõ "Make it one short sentence. Keep {{input}} as it is." | `approval_requests.comment` đúng nguyên văn | ✅ |
| C3 | Bước làm lại nhận ghi chú | Xem task của run con thứ hai của bước 1 | Có "Your earlier answer" + bản nháp cũ + "The reviewer's note" + ghi chú; `{{input}}` trong ghi chú **vẫn là chữ**, không bị thay | ✅ |
| C4 | Ghi chú có tác dụng | So hai bản nháp | Bản hai khác bản một và theo ghi chú | ⚠️ |
| C5 | Duyệt thì đi tiếp | Approve | Run `success`, bước 3 chạy | ✅ |
| C6 | Tiền | Xem tổng | 3 credit: bước 1 hai lần + bước 3 | ✅ |

⚠️ **C4:** phép kiểm ban đầu so độ dài và báo trượt (171 → 171 ký tự). Đọc hai bản: bản một là hai câu, bản hai gộp thành **một câu** đúng như ghi chú yêu cầu — phép kiểm sai, không phải sản phẩm. Model có nghe ghi chú tới đâu là việc của model; phần sản phẩm bảo đảm là ghi chú và bản nháp cũ có mặt trong task (C3).

## D. Kéo, xóa bước, nút Insert

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| D1 | Bước mới nối sẵn với bước trên | Thêm "Run an agent" dưới bước 1 | Task là `{{previous}}` | ✅ |
| D2 | Insert | Bước 3 → "A step above" → chọn kết quả bước 1, rồi bước 2 | Task: `Combine: {{step_1.result}} {{step_2.result}}` | ✅ |
| D3 | Kéo bước không đổi nghĩa | Đẩy bước 1 (Alpha) xuống dưới Beta | Thứ tự Beta, Alpha, Gamma; task của Gamma tự thành `{{step_2.result}} {{step_1.result}}` — vẫn là Alpha rồi Beta | ✅ |
| D4 | Bước đầu không có "kết quả phía trên" | (sau D3) | Beta: "The task uses the result above, but this is the first step." | ✅ |
| D5 | Dùng bước chạy sau | Đẩy Gamma lên trên Beta | "The task uses step 3, which runs later. Move this step below it." | ✅ |
| D6 | Không lưu được khi còn chữ đỏ | Create agent | Ở lại trang, có dòng tổng kết lỗi | ✅ |
| D7 | Xóa bước đang được dùng thì hỏi trước | Xóa bước 1 | "Step 2 and step 3 use what this step makes…" | ✅ 🐞 |
| D8 | Sau khi xóa, chỉ chỗ cần sửa | Remove | "The task uses a step that was removed."; ô task hiện `{{step_?.result}}` | ✅ |
| D9 | Sửa tay | Gõ lại `{{step_1.result}}` | Hết chữ đỏ | ✅ |
| D10 | Lưu | Create agent | Bước 2 gọi bước 1 bằng id | ✅ |
| D11 | Xóa bước không ai dùng | Xóa bước cuối | Xóa luôn, không hỏi | ✅ |
| D12 | Gõ số bước không tồn tại | Gõ `{{step_9.result}}` | "The task uses step 9, which doesn't exist." | ✅ 🐞 |

🐞 **D7:** hộp cảnh báo chỉ kể các bước *gọi tên* bước bị xóa, bỏ sót bước ngay dưới đang dùng "the result above" (và bước duyệt không có câu hỏi) — đúng trường hợp xóa bước sẽ âm thầm đổi thứ bước dưới nhận. Đã sửa: các bước đó cũng được kể.
🐞 **D12:** số bước gõ tay không khớp bước nào chỉ bị server từ chối khi lưu (422). Đã sửa: báo ngay trên bước.

## E, F. Ước tính; agent cần duyệt tool

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| E1 | Deep Research tính đúng bội số | Bước 2 → Mode → "Deep research · Quick (×5 credits)" | Ước tính 2 → 6 credit | ✅ |
| F1 | Thấy mà không chọn được | Mở danh sách agent, tìm "Data Analyst" | "Data Analyst — asks for approval, can't be a step", mờ | ✅ |
| F2 | API cũng từ chối | `POST /agents` với agent đó làm bước | 400 `STEP_AGENT_NEEDS_APPROVAL` | ✅ |
| F3 | Bấm vào không chọn gì | Bấm dòng mờ | Bước vẫn chưa có agent | ✅ |

## G. "Classify → route"

Agent phân loại là **Ticket Classifier (Structured)** — trả về `category` (billing / technical / sales / other).

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| G1 | Field có cấu trúc được đưa ra trước | Mẫu "Classify → route" → bước 2 → mở ô "điều kiện nhìn vào" | "Step 1 · category", "· confidence", "· reason", rồi mới tới "what … answered" | ✅ |
| G2 | Điều kiện nói bằng lời | Chọn `category is billing` / `is technical` | Thẻ ghi: only when step 1 · category is "billing" | ✅ |
| G3 | Lưu | Create agent | `when.source = step:<id>.output.category` | ✅ |
| G4 | Yêu cầu về hóa đơn | Chat: "My invoice was charged twice…" | Chạy bước 1, 2; bỏ qua bước 3 | ✅ |
| G5 | Bước bị bỏ qua không tốn tiền | — | 2 credit | ✅ |
| G6 | Chat cho thấy | Nhìn tin nhắn đang chạy (run kỹ thuật) | "Step 2 · skipped (condition not met)" | ✅ |
| G7 | Trang run cho thấy | Mở run | Bước 3: "Skipped — condition not met" + điều kiện của nó | ✅ |
| G8 | Yêu cầu kỹ thuật | Chat: "The app crashes with error 500…" | Chạy bước 1, 3; bỏ qua bước 2 | ✅ |
| G9 | Không khớp nhánh nào | Chat: "Do you offer a discount for a team of fifty?" | Chỉ bước 1 chạy; run `success` | ⚠️ |

⚠️ **G9:** đúng thiết kế, nhưng nên biết: khi không nhánh nào chạy, câu trả lời của run là kết quả của bước cuối cùng *đã chạy* — ở đây là JSON của bộ phân loại. Muốn có câu trả lời tử tế cho "các trường hợp còn lại" thì thêm một bước với điều kiện `category is other` (hoặc `is not billing`…).

## H. Song song rồi tổng hợp

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| H1 | Lấy riêng từng agent | Mẫu "Several at once → one summary" → bước 2 → "A step above" | "All their results", "Only LangStack · Writer", "Only LangStack · Reviewer" | ✅ |
| H2 | Câu mô tả và ước tính | — | "Runs … and … at the same time…"; ≈ 3 credit | ✅ |
| H3 | Chạy | Chat: "a four-day work week" | `success`; 2 run con ở bước 1, 1 ở bước 2 | ✅ |
| H4 | Biết ai nói gì | Task của bước 2 | Mỗi kết quả đứng dưới **tên agent**; không còn "[Branch 1]" | ✅ |
| H5 | Tiền | — | 3 credit, đúng ước tính | ✅ |

## I. Phiên bản, run cũ

| # | Mục tiêu | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| I1 | Sửa bước thì giữ bản trước | Đổi task + thêm điều kiện cho bước 2 | Có phiên bản mới | ✅ |
| I2 | Diff đọc được | Versions → Diff | `2. Gamma: Shorten: {{step_1.result}} (only when step 1 contains "launch")` — số bước và lời, không có id | ✅ |
| I3 | Khôi phục | Restore trên bản cũ nhất → xác nhận | Task về như cũ, điều kiện mất | ✅ |
| I4 | Run từ trước đợt này | Mở trang run | Các bước hiện đủ | ✅ |

## J, K. Xuất / nhập; API

| # | Mục tiêu | Cách kiểm | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| J1 | File xuất không mang id của tài khoản | `GET /agents/{id}/export` | Agent của bước nằm dưới khóa tự đặt (`agent_1`, `agent_2`) | ✅ |
| J2 | Nhập lại | `POST /agents/import` | 3 bước; "nếu từ chối" trỏ về bước 1 **của chính nó**; agent của bước là bản sao mới | ✅ |
| K1 | API nhận cách viết theo số | `POST /agents` với `{{step_1.result}}`, `when.source = "{{step_1.result}}"`, `on_error: "skip"` | Lưu theo id; `skip` → `continue` | ✅ |
| K2 | Từ chối đúng chỗ | Dùng bước phía sau · bước không tồn tại · bước `condition` · bước duyệt đứng đầu · phép so `regex` · agent của người khác | 422 ×5, 400 `INVALID_STEP_AGENT` | ✅ |

## L, N. Run chờ duyệt; thứ khác

| # | Mục tiêu | Cách kiểm | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| L1 | Run chờ không chiếm chỗ | `GET /users/me/quotas` trước và trong lúc một run chờ duyệt | Số run đang tính không đổi | ✅ |
| L2 | Ghi chú chỉ giữ khi từ chối | Approve kèm `comment` | Run `success`; `comment` không được lưu | ✅ |
| L3 | Giới hạn ghi chú / quyết định hai lần | `decide` lần nữa với ghi chú 1001 ký tự | 422 | ✅ |
| N1 | Agent thường | Chạy LangStack · Writer | `success` | ✅ |
| N2 | Batch trên agent nhiều bước | Batch 2 task trên agent 3 bước | `completed`; mỗi task 3 run con, 3 credit | ✅ |

## Chưa test

- Lời nhắc ở nửa thời gian và giới hạn 10 run chờ: chỉ có test tự động (chờ thật mất 30 phút trở lên / cần 11 run).
- Agent của tổ chức có bước (ước tính với `org_agent`, chọn agent của tổ chức làm bước): chưa chạy trên trình duyệt trong đợt này.
- Giao diện trên màn hình hẹp (điện thoại).
