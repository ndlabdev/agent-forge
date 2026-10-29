# Năng lực cốt lõi của nền tảng AI agent: Heedpilot đang ở đâu, cần gì tiếp

Ngày 2026-10-29. Bạn hỏi: với tốc độ phát triển của AI hiện nay, Heedpilot cần thêm tính năng gì để cạnh tranh; rồi yêu cầu phân tích sâu vào các tính năng cốt lõi.

**Cách làm:**
- Chia nền tảng agent thành 12 lớp năng lực.
- Với mỗi lớp, ghi:
  - mặt bằng thị trường (tháng 10/2026);
  - Heedpilot có gì, **đã kiểm trong code** (file ghi kèm);
  - khoảng cách và mức ưu tiên.
- Nguồn thị trường ở §6. Phần lớn là blog của các hãng và trang tổng hợp, nên chỉ coi là định hướng; số liệu giá và số tích hợp lệch nhau giữa các nguồn.

**Khách hàng chính** (đã chốt ở LANDING_V2 Q2): đội nhỏ và startup làm support, sales, vận hành. Dev là nhóm thứ hai.

---

## 0. Phải sửa trước mọi tính năng mới

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| **C1** | **Nghiêm trọng** | **`code_execute` không thật sự là sandbox.** Code chạy bằng `subprocess` ngay trong container worker, cùng user `appuser`, chỉ bị giới hạn bằng rlimit (`tools/code_execute.py`). Nó **đọc được biến môi trường của tiến trình worker** qua `/proc/<pid>/environ` và **ra internet được**. Kiểm trên dev ngày 2026-10-29 (chỉ in tên biến, không in giá trị): đọc được `JWT_SECRET_KEY`, `SECRET_KEY`, `STRIPE_SECRET_KEY`, `DATABASE_URL`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, các key LLM, `RESEND_API_KEY`, `GOOGLE/GITHUB_CLIENT_SECRET`… | Bất kỳ ai tạo agent có `code_execute` đều làm được. Tool không giới hạn theo gói (bảng `tools` có `config = {}`). Có thể làm trực tiếp, hoặc qua prompt injection, vì `code_execute` nằm trong `LOCK_EXEMPT_TOOLS` (`core/guardrails.py:45`) và vẫn chạy khi dry run (`tools/dry_run.py:19`). **Hậu quả:** `JWT_SECRET_KEY` cho phép giả token đăng nhập của bất kỳ ai, kể cả admin. `SECRET_KEY` sinh khoá mã hoá mọi API key BYOK và secret của người dùng (`utils/crypto.py:21`). `STRIPE_SECRET_KEY` cho toàn quyền với tài khoản Stripe. `DATABASE_URL` mở toàn bộ dữ liệu |
| C2 | Cao | **Bí mật đi qua model** ở Slack, GitHub, Google Sheets, S3 (S2 của APPROVAL_CARD_PLAN) | Schema của các tool này nhận `webhook_url`, `token`, `service_account_key`, `presigned_url` làm tham số |
| C3 | Cao | **Không chuyển provider khi một provider hết quota.** Hôm nay Anthropic rồi OpenAI hết credit: mọi run `auto` lỗi ngay ("AI provider quota is used up"), dù Gemini vẫn chạy | Run `ba93bf36…`, `5014653a…` |

**Đề xuất cho C1 (làm ngay):**
- Chuyển `code_execute` ra một container sandbox riêng, như browser đang làm:
  - không có biến môi trường của app;
  - nằm trên mạng `internal`, không ra internet (hoặc chỉ qua egress-proxy, tuỳ bạn);
  - user khác, root filesystem chỉ đọc, `/tmp` tạm cho mỗi lần chạy;
  - có giới hạn CPU, RAM và số tiến trình.
- Worker gọi sandbox qua HTTP nội bộ có chữ ký.
- Trong lúc chờ: tắt `code_execute` bằng cờ cấu hình, và bỏ nó khỏi `LOCK_EXEMPT_TOOLS`.
- Nếu môi trường production đã từng bật tool này: **xoay vòng toàn bộ bí mật** (JWT, SECRET_KEY kèm mã hoá lại dữ liệu, Stripe, DB, Redis, các key LLM, OAuth client secret).

---

## 1. Bảng tổng: 12 lớp năng lực

Ký hiệu: ✅ ngang hoặc hơn thị trường · 🟡 có nhưng thiếu · 🔴 thiếu, ảnh hưởng tới việc bán

| # | Lớp | Heedpilot | Mức | Ghi chú ngắn |
|---|---|---|---|---|
| 1 | **Hành động: tích hợp app** | 21 tool có sẵn, MCP, custom HTTP tool | 🔴 | Đối thủ có hàng nghìn kết nối, OAuth một cú bấm |
| 2 | **Kích hoạt** | Lịch, webhook, chat, widget, API, A2A, batch | 🔴 | Chưa có sự kiện từ app (email mới, lịch họp, tin Slack, ticket mới) |
| 3 | **Kênh: agent sống ở đâu** | Widget web, REST API, MCP server | 🔴 | Chưa có bot Slack/Teams, hộp thư riêng, SMS/điện thoại, Zalo/Telegram |
| 4 | Kiến thức | Upload file, tìm kiếm hybrid, trích dẫn, ngân sách đoạn trích | 🟡 | Chưa đồng bộ từ Drive/Notion/website, chưa tự làm mới |
| 5 | Bộ nhớ | Memory dựng lại M0–M2, M4 | ✅ | Còn M3: nhận diện người dùng qua widget, API, webhook |
| 6 | Thực thi | Bước nối tiếp, chạy song song, giao việc cho agent khác, browser, deep research | 🟡 | Một run tối đa khoảng 55 phút (`soft_time_limit=3300`). Chưa có bước tự kiểm. **C1** |
| 7 | Kiểm soát và an toàn | Duyệt (vừa nâng cấp), guardrails PII và injection, giới hạn bước và chi phí, audit log | ✅ | Điểm mạnh. Phải sửa C1, C2 |
| 8 | Chất lượng | Evals, phiên bản, ví dụ học được, Auto-Optimize | ✅ | Thiếu chấm điểm trên lưu lượng thật (online eval) |
| 9 | Vận hành | Trace, OTel/Langfuse, Analytics, Alerts và sự cố, Notifications và push | ✅ | Điểm mạnh |
| 10 | **Tạo agent** | Gallery mẫu, Prompt Library, tự viết | 🔴 | Chưa có "mô tả bằng một câu → agent" |
| 11 | Model | Claude, GPT, Gemini; router theo gói; BYOK | 🟡 | **C3**: không fallback. Model Advisor đã có plan nhưng chưa làm |
| 12 | Đội và thương mại | Tổ chức, vai trò, credit chung, Stripe, BYOK | ✅ | SSO đã bỏ khỏi plan. Marketplace có thu phí: để sau |

**Đọc bảng:**
- Phần "phía sau" của Heedpilot mạnh: kiểm soát, chất lượng, vận hành. Đó là điều mà thị trường enterprise nói là khó nhất ("dễ ra mắt agent, khó chứng minh nó chạy đúng").
- Phần "phía trước" yếu: agent chạm được vào app nào, bắt đầu từ đâu, sống ở kênh nào, tạo ra nhanh tới mức nào. Đây là điều khách nhỏ nhìn thấy đầu tiên, và cũng là lý do triển khai hay bị kẹt (lỗi tích hợp).

---

## 2. Phân tích từng khoảng trống lớn

### 2.1 Tích hợp app (lớp 1)

**Thị trường:**
- Lindy được nói là có hơn 5.000 tích hợp; Zapier Agents hơn 6.000.
- Kết nối bằng OAuth, chọn tài khoản là xong.
- Một hướng dẫn mua enterprise khuyên tối thiểu khoảng 300 connector dựng sẵn. Đây là con số của một hãng, chỉ để tham khảo.

**Heedpilot hôm nay:**
- Tool có sẵn: `email_send` (gửi qua Resend từ địa chỉ của hệ thống, **không phải hộp thư của người dùng**), `slack_notify` (incoming webhook, chỉ gửi), `github` (token dán tay), `google_sheets` (dán service-account key), `http_request`.
- MCP: người dùng tự thêm server; OAuth cho MCP đã làm, nhưng chưa test thật (C5).
- Custom tool: tự khai báo HTTP; có secret dạng `{{NAME}}`.

**Khách nhỏ cần gì (theo 4 nhóm việc trên landing):**

| Nhóm | Connector tối thiểu | Hành động cần duyệt |
|---|---|---|
| Support | Gmail/Outlook (đọc, soạn nháp, gửi), Zendesk/Freshdesk/Intercom, Help Center | Gửi trả lời, đóng ticket |
| Sales | Gmail/Outlook, Google Calendar, HubSpot/Pipedrive, LinkedIn (qua browser) | Gửi email, sửa deal |
| Vận hành | Google Drive/Docs/Sheets, Notion, Slack (bot), Calendar | Đăng lên kênh, sửa tài liệu |
| Dev | GitHub (OAuth app), Linear/Jira, Sentry | Mở issue, comment |

**Đề xuất:** một hệ "Connections" gồm:
1. **Kho token OAuth** cho mỗi người hoặc tổ chức: mã hoá, tự refresh, thu hồi được, phạm vi quyền rõ ràng.
2. **Khoảng 12 connector tuyển chọn** theo bảng trên, mỗi connector là một nhóm tool có sẵn. Mặc định đọc thì tự làm, ghi thì hỏi trước: dùng lại thẻ duyệt vừa làm.
3. Phần còn lại đi qua **MCP**: danh mục MCP server đã kiểm, kết nối OAuth một cú bấm.

**Lợi thế riêng:** "agent làm việc trong Gmail/HubSpot của bạn, mỗi email hay mỗi lần sửa CRM đều qua thẻ duyệt, có trace và cảnh báo". Zapier và n8n có nhiều kết nối hơn, nhưng không kể câu chuyện an toàn này mạnh bằng.

**Phụ thuộc:** sửa C2 trước. Connector dùng token trong kho, không bao giờ để model thấy bí mật.

### 2.2 Kích hoạt theo sự kiện (lớp 2)

**Thị trường:** Lindy kích hoạt theo email mới, sự kiện lịch, tin Slack, webhook, lịch chạy. Copilot Studio cũng thêm trigger.

**Heedpilot:** lịch, webhook có chữ ký, chat, widget, API, A2A, batch. Muốn "khi có email mới thì…", người dùng phải tự dựng webhook từ hệ thống khác.

**Đề xuất:** trigger gắn với connector, mỗi trigger có:
- **bộ lọc**: người gửi, nhãn, từ khoá;
- **khử trùng lặp**: một sự kiện chỉ chạy một lần;
- **giới hạn tần suất** và ngân sách theo ngày, để chống một vòng lặp email đốt credit;
- **xem trước**: chạy thử trên 3 sự kiện gần nhất bằng dry run, đã có sẵn.

Cách nhận sự kiện: push nếu app hỗ trợ (Gmail watch qua Pub/Sub, Slack Events, HubSpot webhooks), còn lại polling. Hạ tầng hiện có dùng lại được: webhook trigger key, deliveries, alert "no runs for a day".

### 2.3 Kênh: agent sống ở đâu (lớp 3)

**Thị trường:**
- Agent "luôn bật" trong Slack/Teams (OpenAI dots; Copilot có tài khoản riêng cho agent).
- Lindy triage hộp thư và soạn nháp chờ duyệt, có cả phone agent qua Twilio. Reviewer chê phần thoại là gắn thêm, chưa hoà vào sản phẩm.

**Heedpilot:** widget web, API, MCP server cho Claude Code/Cursor/VS Code.

**Đề xuất theo thứ tự:**
1. **Slack app** (rồi Teams): @agent trong kênh hoặc tin nhắn riêng; **thẻ duyệt ngay trong Slack** (nút Approve/Reject); thông báo sự cố vào kênh.
2. **Hộp thư riêng cho agent** (`support-bot@…` hoặc forward vào): email đến thì chạy agent; trả lời là bản nháp chờ duyệt. Hợp đúng nhóm Support.
3. Zalo OA / Telegram nếu bán ở Việt Nam. Thoại và điện thoại để sau.

### 2.4 Tạo agent từ mô tả (lớp 10)

**Thị trường:** Lindy cho mô tả agent bằng lời thường là có agent. Copilot cho dựng app bằng ngôn ngữ tự nhiên.

**Heedpilot:** Gallery mẫu, Prompt Library, form cấu hình. Người không biết kỹ thuật phải tự chọn tool, viết prompt và bật duyệt.

**Đề xuất:** người dùng gõ một câu, ví dụ "trả lời email khách hỏi về đơn hàng, hỏi tôi trước khi gửi". Hệ thống sinh ra một bản nháp đầy đủ:
- prompt;
- tool hoặc connector cần dùng;
- tool nào phải duyệt;
- trigger;
- 5 test case cho Evals.

Sau đó chạy Evals luôn và cho xem kết quả trước khi lưu. Tận dụng Evals, "Test before saving" và Auto-Optimize đã có. Đây là chỗ biến điểm mạnh về chất lượng thành trải nghiệm bắt đầu nhanh.

### 2.5 Thực thi dài và tự kiểm (lớp 6)

**Thị trường:** Notion cho một tác vụ chạy hơn 24 giờ. Bubble ra Agent 2 tự kiểm tra kết quả của mình.

**Heedpilot:**
- Run trần khoảng 55 phút.
- Duyệt thì tạm dừng không giữ worker (tốt), nhưng phần làm việc vẫn bị giới hạn bởi một task Celery.
- Chưa có bước "kiểm lại trước khi giao".

**Đề xuất:**
- Run dài dạng checkpoint: mỗi bước lưu trạng thái, chạy lại từ bước dở. Hạ tầng resume đã có cho approval.
- Bước tự kiểm tuỳ chọn: một lượt đối chiếu kết quả với yêu cầu và với tiêu chí trong Evals.
- Online eval: chấm mẫu một phần run thật bằng LLM-judge, đưa vào Alerts ("chất lượng giảm").

---

## 3. Khoảng trống nhỏ hơn

- **Kiến thức:** đồng bộ từ Google Drive, Notion, website (crawl), tự làm mới theo lịch, xoá khi nguồn xoá. Hiện chỉ upload file (`models/kb_document.py`).
- **Model:**
  - fallback chéo provider khi hết quota hoặc gặp lỗi 5xx (C3);
  - Model Advisor (đã có plan): gợi ý model rẻ hơn khi Evals cho thấy chất lượng tương đương. Notion vừa ra bộ chọn model tự động theo chi phí.
- **Bộ nhớ M3:** nhận diện người dùng cuối qua widget, API, webhook.
- **Approval trong chat của agent nhiều bước** không hiện ra (phát hiện 2026-10-29).

---

## 4. Thứ tự đề xuất

| Đợt | Việc | Vì sao | Ước lượng |
|---|---|---|---|
| **P0, ngay** | C1 sandbox `code_execute` (tạm tắt tool trong lúc làm) · C2 bí mật qua model · C3 fallback provider · approval của bước con trong chat | Rủi ro mất toàn bộ hệ thống; độ tin cậy | 1–2 tuần |
| **P1** | **Connections**: kho OAuth + khoảng 12 connector + danh mục MCP đã kiểm | Khoảng cách lớn nhất với đối thủ; mở khoá mọi thứ sau | 4–6 tuần |
| **P1** | **Trigger theo sự kiện** trên các connector đó | Không có trigger thì connector chỉ dùng được trong chat | 2–3 tuần (sau Connections) |
| **P1** | **Slack app** có thẻ duyệt trong Slack · **hộp thư của agent** | Agent ở nơi đội đang làm việc; hợp đúng nhóm Support và vận hành | 3–4 tuần |
| **P2** | Mô tả → agent (sinh luôn test case và chạy Evals) | Rút ngắn thời gian từ đăng ký tới lúc agent làm được việc | 2–3 tuần |
| **P2** | Đồng bộ kiến thức (Drive, Notion, web) · Model Advisor | Chất lượng và chi phí | 3–4 tuần |
| **P3** | Run dài có checkpoint, bước tự kiểm, online eval · Teams · Zalo/Telegram · thoại | Bắt kịp xu hướng; ít khách nhỏ cần ngay | — |

**Không đề xuất lúc này:**
- Marketplace có thu phí, Plugin system, app mobile: như FEATURE_BUILD_PLAN đã xếp.
- Thêm nhiều tool lẻ: connector và MCP giải quyết cùng nhu cầu, tốt hơn.

---

## 5. Câu hỏi cho bạn

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Sửa C1 ngay (sandbox riêng), và tắt `code_execute` trong lúc làm? Production đã từng bật tool này chưa? Nếu có thì phải xoay vòng bí mật | **Có**, làm trước mọi việc khác |
| Q2 | Thị trường đầu tiên: quốc tế (Slack, Gmail, HubSpot) hay Việt Nam (Zalo OA, Gmail, Sheets)? | Quyết định danh sách connector và kênh |
| Q3 | 12 connector đầu tiên: theo bảng §2.1? | Gmail, Google Calendar/Drive/Sheets, Outlook, Slack (bot), Notion, HubSpot, Zendesk, GitHub (OAuth), Linear, Jira |
| Q4 | Trigger: chấp nhận polling cho app chưa có push (độ trễ 1–5 phút)? | Có |
| Q5 | Kênh đầu tiên: Slack trước hay hộp thư trước? | Hộp thư nếu khách chính là support; Slack nếu là đội vận hành và dev |

---

## 6. Nguồn

- Tin tháng 10/2026: [Optimizely](https://www.optimizely.com/field-notes/videos/whats-new-in-optimizely-agent-platform-october-2026), [MarketingProfs](https://www.marketingprofs.com/opinions/2026/56056/ai-update-october-02-2026-ai-news-and-views-from-the-past-week), [aiagentstore tuần 27/10](https://aiagentstore.ai/ai-agent-news/this-week), [aiagentstore 20/10](https://aiagentstore.ai/ai-agent-news/today), [note.com](https://note.com/rionlab_koba/n/n69538f910252?hl=en), [aiagentsdirectory 16/10](https://aiagentsdirectory.com/news/ai-agents-news-brief-october-16-2026)
- So sánh công cụ no-code: [Lindy](https://www.lindy.ai/blog/no-code-ai-agent-builder), [Rework](https://resources.rework.com/tools/ai-agents/best-no-code-ai-agent-builders-2026), [nocode.mba](https://www.nocode.mba/articles/best-ai-agent-builders-2026), [FrankX](https://www.frankx.ai/blog/best-no-code-ai-agent-builders-2026)
- Tính năng Lindy: [ZoomInfo](https://pipeline.zoominfo.com/sales/lindy-ai-features), [Asian Efficiency](https://www.asianefficiency.com/technology/lindy-ai-review/), [Sacra](https://sacra.com/c/lindy/)
- Năng lực enterprise: [Dataiku](https://dataiku.com/blog/best-enterprise-agentic-ai-platforms), [Ampcome](https://www.ampcome.com/post/cio-guide-enterprise-ai-agent-platform-selection), [Capgemini](https://www.capgemini.com/wp-content/uploads/2026/04/Agentic_Control_and_Management_One_Pager.pdf), [Vellum](https://www.vellum.ai/md/blog/top-13-ai-agent-builder-platforms-for-enterprises)

Nhiều chi tiết (tên model "GPT-6 Astra", tin OpenAI Agent Builder ngừng, giá và số tích hợp) chưa đối chiếu được với thông báo chính thức.

---

## 7. Tiến độ

Bạn chọn theo đề xuất (2026-10-29). Mình hiểu như sau:
- Q1: sửa ngay.
- Q2: thị trường quốc tế trước, theo danh sách connector ở Q3.
- Q3: danh sách §2.1.
- Q4: chấp nhận polling.
- Q5: hộp thư trước, vì khách chính là support.

**P0 xong (chưa push):**

| Việc | Commit | Kiểm thử |
|---|---|---|
| C1: sandbox `code_execute` (`infra/sandbox`) | `df46469` | 12 bài thử tấn công trên container thật. Code chỉ đọc được biến môi trường của chính nó; không ra được internet, postgres, redis hay backend; không kill được server; không đọc được thư mục của lần chạy khác. Memory bomb, fork bomb và vòng lặp vô hạn đều bị chặn |
| C2: Slack, GitHub, Sheets lấy bí mật từ Secrets | `fff9b20` | Unit test; test phạm vi trên Postgres; Gallery cập nhật hướng dẫn |
| C3: chuyển provider khi hết quota | `5e94d89` | Unit test và test Postgres; mutation test. Chạy thật: Anthropic hết quota thì bước sau tự sang Gemini; OpenAI bị đánh dấu khi tới lượt |
| Approval của bước con hiện trong chat | `c4249b4` | Test API. **Chưa E2E thật được**: Anthropic và OpenAI hết credit, còn Gemini chậm (một lượt gọi 71 giây) nên bước "Find news" hết giờ ở mốc 120 giây |

Toàn bộ test backend qua: 1892 test. Docker compose (dev và prod) có thêm service `sandbox` và mạng `sandbox_net`. Production cần thêm `SANDBOX_TOKEN` vào `.env`.

**Tiếp theo: P1 Connections**, làm theo cách cũ: rà soát, mockup để bạn chọn, rồi mới code.
