# LangSmith · LangGraph · LangChain — bộ test case trên tài khoản chính

> Thiết kế và kết quả kỹ thuật: [`LANGCHAIN_STACK_PLAN.md`](../LANGCHAIN_STACK_PLAN.md) · Chạy ngày 2026-10-11.
> Tài khoản `longdang0412@gmail.com` · model `gemini-3.5-flash-lite` · stack dev (`docker compose`), `WORKFLOW_ENGINE=langgraph`.
> Thao tác của người dùng (thêm đích trace, tạo workflow, chạy, duyệt, upload, chat) làm **trên giao diện bằng Playwright**;
> kết quả kiểm bằng DB, API và API của LangSmith. Dữ liệu test **được giữ lại** để xem.
>
> **Từ 2026-10-12 không còn workflow:** các workflow và run dưới đây đã thành agent nhiều bước và run của chúng (cùng tên, run giữ nguyên id) — xem ở Agents và Runs. Chi tiết: [`multi-step-agents.md`](multi-step-agents.md).
>
> Ký hiệu: ✅ đạt · ⚠️ đạt có ghi chú · 🐞 lỗi tìm thấy khi test (đã sửa).

## Dữ liệu để xem lại

| Ở đâu | Cái gì |
|---|---|
| Agents | **LangStack · Writer**, **LangStack · Reviewer**, **LangStack · KB Helper** |
| Workflows | **LangStack · Announce (parallel review)** — 2 run; **LangStack · Draft → approve → publish** — 2 run |
| Knowledge Bases | **LangStack · Docs (DOCX + HTML)** — `chinh-sach-hoan-tien.docx`, `huong-dan-ho-tro.html` |
| Agent KB Helper → Chat | 1 hội thoại, 2 câu hỏi có trích nguồn |
| Settings → Observability | đích **LangSmith** (bật "Include prompts and outputs") |
| LangSmith | project **`agentforge-main`** (trace từ app) và `agentforge-test` (trace tôi gửi thử bằng script) |
| Approvals | 2 yêu cầu của run đã xong (1 rejected, 1 approved) + 1 run **còn chờ duyệt** (xem A6) |

## 0. Test tự động

| # | Nội dung | Kết quả |
|---|---|---|
| T1 | Backend `pytest` với Postgres (`TEST_PG_URL`), không gồm `test_kb_hybrid_pg.py` | ✅ 877 passed, 1 xfailed (executor cũ không resume được — có chủ đích) |
| T2 | Backend `pytest` không có Postgres | ✅ 818 passed, 74 skipped |
| T3 | Frontend ESLint + `nuxt typecheck` các file đã sửa | ✅ 0 lỗi |
| T4 | `tests/test_kb_hybrid_pg.py` | ⚠️ 5 ca fail **từ trước** nhánh này (fail cả khi gỡ thay đổi) — chưa điều tra |
| T5 | Build image `backend` và `worker` từ `requirements.txt` mới (Linux, Python 3.12) | ✅ |

## L. LangSmith (P1)

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| L1 | Thêm đích bằng preset | Settings → Observability → Add Destination → Service **LangSmith (US)** → dán API key, Project `agentforge-main`, bật nội dung → Add | Tên và endpoint tự điền; nút Add khoá khi chưa có key; thẻ đích hiện header `x-api-key`, `Langsmith-Project` (giá trị ẩn) | ✅ |
| L2 | Gửi trace thử | Bấm **Send test trace** trên thẻ LangSmith | Toast "Test trace sent"; trace `invoke_agent Test agent` xuất hiện trong LangSmith | ✅ (đọc lại qua API LangSmith) |
| L3 | Run thật lên LangSmith | Chat với agent KB Helper (K5, K6) | Mỗi lượt chat là một trace có `thread_id`, có input | ✅ 2 trace |
| L4 | Workflow gom về một trace | Chạy workflow (W2) | Một trace: `workflow …` → 4 `invoke_agent` → các lần gọi model | ✅ |
| L5 | Run của agent khác cũng được gửi | — | Lịch chạy sẵn có của bạn (Meeting Summarizer) cũng lên LangSmith | ⚠️ Đúng thiết kế, nhưng lưu ý: đích đang bật gửi **nội dung** cho mọi agent của bạn |

## W. Workflow trên executor LangGraph (P2a)

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| W1 | Tạo workflow trong editor | Workflows → New: Agent (Writer) → Parallel (2 × Reviewer) → Agent (Writer) → Save | Lưu được; DB: 3 step `agent, parallel, agent` | ✅ |
| W2 | Chạy bình thường | Tab Run → nhập "the new offline mode of our mobile app" → Run Workflow | `success`; `engine = langgraph`; có bản chụp `steps`; 4 agent run; trừ đúng 4 credit | ✅ 19 giây, 4 credit |
| W3 | **Kill worker giữa chừng** | Run với "a 20% discount for annual plans this week"; khi step 1 xong và 2 nhánh đang chạy: `docker kill agentforge-worker-1`, rồi `docker compose up -d worker` | Run giữ `running`; tự chạy tiếp; step 1 không chạy lại; 2 nhánh dở thành `timeout` và được hoàn credit; trừ đúng 4 credit | ✅ tự chạy tiếp sau 108 giây, 4 credit |
| W4 | Live stream trang run | Mở trang run khi đang chạy | WebSocket kết nối được | 🐞 **Lỗi có từ trước:** endpoint WS của workflow đòi `?token=` trong khi frontend gửi token qua subprotocol → 403. Đã sửa; sau khi sửa không còn lỗi console |
| W5 | Danh sách "Step Runs" trên trang run | Mở trang run đã xong | Hiện các run của từng step | 🐞 **Lỗi có từ trước:** API tính `child_runs` nhưng schema trả về bỏ mất trường này → khối không bao giờ hiện. Đã sửa |

## A. Step chờ duyệt (P2b)

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| A1 | Tạo step approval | Editor: Agent (Writer) → **Approval** (message có `{{step_1.result}}`, If rejected → *Go to Step 1*) → Agent (Reviewer) → Save; mở lại tab Configuration | Lưu `agent, approval(on_reject_step=1), agent`; editor mở lại vẫn hiện step approval | ✅ |
| A2 | Workflow dừng chờ | Run với "our new dark mode" | Trạng thái *Awaiting approval*, bước 2/3; thẻ duyệt hiện bản nháp; có thông báo "Approval needed: …"; khối Step Runs hiện 1 run | ✅ |
| A3 | Từ chối → quay lại | Bấm **Reject** trên trang run | Writer chạy lần hai; có yêu cầu duyệt thứ hai; thẻ duyệt hiện lại | ✅ 2 yêu cầu: `rejected`, `pending` |
| A4 | Duyệt từ trang review | Mở `/approvals/{id}` → **Approve** | Trang ghi "Workflow waiting for approval" và hiện message; workflow `success`; step 3 nhận `approved` | ✅ 3 credit cho 3 agent run |
| A5 | Hộp duyệt chung | Mở `/approvals` | Có thẻ của workflow, hiện message thay vì JSON | ✅ |
| A6 | Run còn chờ để bạn tự thử | — | Run đầu tiên của workflow này (lần chạy script bị lỗi selector) đang ở *Awaiting approval* | ⚠️ Hết hạn khoảng 00:13 ngày 12/10; quá giờ không ai duyệt thì workflow dừng với lỗi |
| A7 | Hết hạn không tự lặp | (test tự động) | Yêu cầu hết hạn → workflow dừng, **không** đi theo đường "If rejected" | 🐞 Ban đầu hết hạn bị coi như từ chối → workflow không ai trông sẽ tự viết lại và hỏi lại mỗi giờ, tới 50 bước. Đã đổi: chỉ từ chối thật mới quay lại |

## K. Knowledge base nhận DOCX và HTML (P3)

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| K0 | Tạo KB | Knowledge Bases → New → Create | KB tạo được; ô upload ghi "PDF, DOCX, HTML, TXT, CSV, MD" | ✅ |
| K1 | Upload DOCX | Chọn `chinh-sach-hoan-tien.docx` (heading, danh sách, bảng) | `ready`, có chunk | ✅ 4 chunk |
| K2 | Upload HTML | Chọn `huong-dan-ho-tro.html` (có nav, script, footer) | `ready`; không lẫn nav/script/footer vào chunk | ✅ 4 chunk, 0 chunk lẫn rác |
| K3 | File giả mạo | Chọn file text đổi đuôi `.docx` | Bị từ chối, toast "This file is not a Word (.docx) document"; không tạo document | ✅ |
| K4 | Chữ đậm trong câu | (HTML có `<b>BIZ-4420</b>` giữa câu) | Câu giữ nguyên trong chunk | 🐞 Ban đầu chữ đậm bị tách ra dòng riêng ("mã truy cập . BIZ-4420"). Đã sửa, upload lại, có test |
| K5 | Hỏi từ DOCX | Agent KB Helper → Chat → New conversation: *"Mã nội bộ phải ghi vào phiếu hoàn tiền là gì, và gói Pro được hoàn tiền trong bao nhiêu ngày?"* | Trả lời `RF-7731`, `45 ngày`; nguồn có đường dẫn mục | ✅ nguồn: `… > Chính sách hoàn tiền nội bộ > Mã xử lý`, `… > Thời hạn` |
| K6 | Hỏi từ HTML | *"Cổng hỗ trợ mở cửa lúc mấy giờ và mã truy cập đường dây ưu tiên của khách Business là gì?"* | Trả lời `07:30`, `BIZ-4420`; nguồn có đường dẫn mục | ✅ nguồn: `… > Cổng hỗ trợ`, `… > Cổng hỗ trợ > Kênh ưu tiên` |

## U. Giao diện workflow (sau phản hồi 2026-10-11)

| # | Mục tiêu | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| U1 | Mô tả trên thẻ workflow không bị cắt chữ | Mở Workflows | Mô tả dừng ở 2 dòng, có dấu "…", không lộ nửa dòng thứ ba | ✅ (padding nằm trên chính phần tử bị cắt dòng nên dòng 3 lộ ra) |
| U2 | Thẻ workflow gọi đúng tên step | Mở Workflows | Step parallel hiện "2× parallel", step approval hiện "Approval" (trước là "Step 2") | ✅ |
| U3 | Trang run khi đang chạy | Chạy "Announce (parallel review)", xem trang run | Khối **Steps**: từng step với loại, agent, trạng thái (Done / Running / Up next), và kết quả của từng agent run hiện dần | ✅ |
| U4 | Thanh tiến độ | Như U3 | Step đang chạy chưa được tính là xong (step 2/3 đang chạy = 33%, trước là 67%) | ✅ |
| U5 | Không dội thông báo | Như U3 | Không còn một pop-up cho mỗi step; thông báo vẫn nằm trong chuông | ✅ |
| U6 | Trang run khi chờ duyệt | Mở run đang chờ | Thanh tiến độ màu cam; step approval ghi "Waiting for you"; step sau ghi "Up next" | ✅ |
| U7 | Run cũ | Mở run tạo trước thay đổi này | Vẫn hiện danh sách "Step Runs" dạng phẳng | ✅ (các run test hôm nay đã được gắn số step nên dùng giao diện mới) |

## Chưa test

- PgBouncer: stack dev nối thẳng Postgres.
- Model khác ngoài `gemini-3.5-flash-lite` (tài khoản Anthropic của bạn đang hết credit).
- Workflow chờ duyệt lâu trên LangSmith: span gốc chỉ gửi khi workflow kết thúc, nên run đang chờ (A6) **chưa hiện** trong LangSmith.
- Thông báo đẩy (web push) cho approval của workflow.
