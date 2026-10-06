# Tính năng thế hệ mới — đợt 2 (phân tích 2026-10)

> Đợt 1 ([NEXT_GEN_FEATURES.md](NEXT_GEN_FEATURES.md)) đã xong: Deep Research, Auto-Optimize, MCP/A2A, Artifacts +
> MCP Apps, Browser Agent (+ Secrets), CSP, phiên đăng nhập. Còn: Voice (#5 — hoãn, xem §5). Tài liệu này trả lời:
> **tiếp theo làm gì, vì sao, theo thứ tự nào.**

## 1. Thị trường đang đo một nền tảng agent bằng gì

Các bảng xếp hạng nền tảng agent doanh nghiệp 2026 thống nhất **3 tầng**: (1) nơi xây agent, (2) **connector** để agent
chạm vào hệ thống / dữ liệu thật, (3) **governance + observability** (guardrails, audit, tracing, RBAC). OpenAI AgentKit
(Agent Builder, **Connector Registry**, **Guardrails**, ChatKit, evals) là ví dụ rõ nhất; Notion / Microsoft / Google
đều có agent chạy **tự động theo sự kiện** ("ambient agents") trên Gmail / Slack / Calendar.

| Tầng | AgentForge đã có | Còn thiếu so với thị trường |
|---|---|---|
| Xây agent | prompt, tool (~20), KB/RAG, memory, examples, versions, A/B, eval, Auto-Optimize, workflow (tuần tự + song song), delegation, Deep Research, Browser, Artifacts | **structured output**, **Agent Skills** (chuẩn mở), trợ lý tạo agent bằng ngôn ngữ tự nhiên, workflow kéo-thả |
| Connector | API key tools (GitHub, Sheets, Slack webhook, email, S3, DB), MCP client, custom HTTP tools, inbound webhook, lịch chạy | **kết nối OAuth theo người dùng** (Gmail, Calendar, Drive, Slack, Notion, Microsoft 365) + **trigger theo sự kiện** của các app đó |
| Governance / observability | audit log, approvals, RBAC org, alerts, admin, CSP, egress proxy, Secrets theo site, steps của run | **guardrails** (PII, prompt-injection, chính sách nội dung), **tracing chuẩn OpenTelemetry**, **đánh giá trực tuyến** trên traffic thật |

Kết luận: tầng 1 của AgentForge **mạnh hơn mặt bằng chung** (Deep Research, Auto-Optimize, Browser, Artifacts hiếm nền
tảng có đủ). **Khoảng trống lớn nằm ở tầng 2 và 3** — đúng hai thứ doanh nghiệp hỏi đầu tiên khi mua: "agent có truy
cập được Gmail / Slack của tôi không?" và "làm sao tôi kiểm soát & theo dõi nó?".

## 2. Các ứng viên

Thang đo: **Giá trị** (người dùng / bán hàng), **Công** (🟢 ≤ 1 tuần · 🟡 1–3 tuần · 🔴 > 3 tuần), **Chi phí vận hành**,
**Rủi ro**.

### A. Connections — kết nối OAuth theo người dùng  ⭐ giá trị cao nhất

**Là gì.** Người dùng bấm "Connect Google / Slack / Notion / GitHub / Microsoft"; agent dùng quyền đó để đọc mail,
tạo sự kiện lịch, tìm file Drive, đăng Slack, cập nhật Notion… thay mặt họ. Token lưu mã hoá, tự refresh, thu hồi
được, mỗi agent chỉ dùng các kết nối được gán, phạm vi (scope) tối thiểu.

**Vì sao.** Đây là tầng mà thị trường coi là bắt buộc (AgentKit Connector Registry, Auth0 Token Vault, Nango, Arcade).
Hiện AgentForge buộc người dùng dán API key / webhook — không làm được "đọc Gmail của tôi".

**Tận dụng.** Mã hoá Secrets, luồng OAuth đăng nhập Google / GitHub sẵn có, approvals cho thao tác gửi/xoá, egress /
SSRF guard. Mở khoá luôn **OAuth cho MCP** (đã hoãn ở #4) vì cùng hạ tầng token.

**Chi phí & rủi ro.** Tiền API ≈ 0. **Rủi ro quy trình**: Google xếp Gmail đọc/ghi là *restricted scope* → cần xác minh
app + đánh giá bảo mật (CASA) mất nhiều tuần; Calendar / Drive (file do app tạo) nhẹ hơn. Microsoft cần đăng ký app
Entra. Bắt đầu bằng **Slack, Notion, GitHub, Google Calendar + Drive** (dễ duyệt), Gmail sau.

**Công.** 🔴 (khung chung 🟡 + mỗi nhà cung cấp 2–4 ngày).

### B. Triggers — agent chạy theo sự kiện ("ambient agents")

**Là gì.** "Khi có email mới từ khách hàng → agent phân loại & soạn trả lời (chờ duyệt)", "khi ai đó @mention trong
Slack → trả lời", "issue GitHub mới → gắn nhãn", "trang web thay đổi → tóm tắt". Kèm **hộp đề xuất**: agent đề xuất,
người duyệt một chạm.

**Tận dụng.** Lịch chạy, inbound webhook, approvals (resumable), notifications, Browser (theo dõi trang).
**Phụ thuộc A** (push / poll từ app đã kết nối). **Công** 🟡. **Chi phí**: mỗi sự kiện = một run → cần giới hạn & credit.

### C. Guardrails — chính sách an toàn cho agent  ⭐ doanh nghiệp hỏi ngay

**Là gì.** Mỗi agent bật được: phát hiện & che **PII** (email, SĐT, CCCD, thẻ) ở đầu vào / đầu ra / log; phát hiện
**prompt injection** trong kết quả tool (web, email, file); danh sách chủ đề / từ cấm; giới hạn hành động (không gửi
ra ngoài miền X); kiểm tra đầu ra theo schema. Vi phạm → chặn / che / yêu cầu duyệt, ghi vào run + audit.

**Vì sao.** Có trong mọi nền tảng doanh nghiệp (AgentKit Guardrails mã nguồn mở, Salesforce Trust Layer…). AgentForge
đã có các mảnh (đánh dấu nội dung web không tin cậy, approvals, Secrets theo site) nhưng **chưa có chính sách cấu hình
được** cho từng agent.

**Công** 🟡 (bộ phát hiện regex + model nhỏ / LLM rẻ cho injection). **Chi phí** thấp. **Rủi ro**: báo nhầm → cần chế độ
"chỉ ghi nhận" trước khi "chặn".

### D. Tracing chuẩn OpenTelemetry (GenAI)

**Là gì.** Xuất mỗi run thành trace chuẩn OTel GenAI (span cho agent, lần gọi LLM, tool, retrieval; token, chi phí,
độ trễ) tới Langfuse / Datadog / Grafana / Honeycomb của khách qua OTLP; trong app thêm biểu đồ thác nước (waterfall).

**Vì sao.** Đầu 2026 các span client của GenAI semconv đã ổn định; Datadog, Langfuse, Arize, Grafana đều nhận native —
doanh nghiệp muốn agent hiện trong công cụ giám sát sẵn có của họ. **Công** 🟢–🟡, **chi phí** ≈ 0, **rủi ro** thấp
(phần agent span vẫn "experimental" — bám đúng tên thuộc tính).

### E. Agent Skills — chuẩn SKILL.md

**Là gì.** Gói kỹ năng (thư mục có `SKILL.md` + file tham chiếu / script) gắn vào agent; agent chỉ thấy tên + mô tả
(~100 token / skill), **tải nội dung khi cần** (progressive disclosure). Nhập / xuất skill tương thích Claude, Codex,
Gemini CLI, Cursor (chuẩn mở từ 12/2025, 26+ nền tảng đã theo).

**Vì sao.** Tiết kiệm context so với nhét mọi hướng dẫn vào system prompt; chia sẻ được qua Marketplace; khách mang
skill sẵn có từ hệ sinh thái khác vào. **Tận dụng**: KB, code_execute, Marketplace, Prompt Library. **Công** 🟡.

### F. Structured output — agent trả JSON theo schema  ⭐ nền móng, rẻ

**Là gì.** Agent khai báo schema đầu ra; câu trả lời được ép / kiểm theo schema (dùng structured output của provider,
sửa lại khi lệch); workflow, API, webhook, MCP (`outputSchema`) nhận dữ liệu có kiểu thay vì chữ tự do.

**Vì sao.** Mọi tự động hoá (B, workflow, tích hợp) cần đầu ra có kiểu; giảm lỗi phân tích ở bước sau. **Công** 🟢.

### G. Đánh giá trực tuyến (online evals)

**Là gì.** Lấy mẫu run thật → chấm theo rubric / judge, theo dõi chất lượng theo thời gian, cảnh báo khi tụt, tự đưa
case xấu vào bộ eval / Auto-Optimize. **Tận dụng** Eval Harness, Alerts, Auto-Optimize. **Công** 🟡. **Chi phí**: token
judge (lấy mẫu 5–10%).

### H. Trợ lý tạo agent ("mô tả → agent")

**Là gì.** "Tôi cần agent CSKH cho shop giày, trả lời từ file chính sách, chuyển người khi khách giận" → tạo prompt,
chọn tool, gợi ý KB, sinh luôn 5–10 eval case. **Vì sao**: rút thời gian tới agent đầu tiên (kích hoạt người dùng mới).
**Công** 🟢–🟡.

### I. Workflow kéo-thả (visual editor)

L3 đã hoãn của Advanced Workflow. AgentKit / n8n / Make đều trực quan. **Công** 🔴; giá trị phụ thuộc người dùng có làm
workflow phức tạp hay không — chưa có số liệu.

### J. Code Interpreter thế hệ mới

Sandbox giữ trạng thái theo phiên (tải CSV → phân tích nhiều bước → biểu đồ → artifact), cài thư viện, file vào/ra.
Cần cô lập mạnh (gVisor / Firecracker) — **công** 🔴, **rủi ro** bảo mật cao nhất danh sách.

### K. Bàn giao cho người thật (human handoff) trong widget

Hộp thư trực tiếp: agent CSKH chuyển cuộc chat cho nhân viên, nhân viên trả lời ngay trong widget. Hợp nhóm khách CSKH.
**Công** 🟡.

### Khác (đã biết, để sau)

Voice realtime (§5), Browser "tiếp quản", Mobile app, Marketplace thu phí (cần pháp lý), Plugin system.

## 3. Chấm điểm

| | Giá trị | Công | Chi phí vận hành | Rủi ro | Phụ thuộc | Đề xuất |
|---|---|---|---|---|---|---|
| **F** Structured output | cao (nền móng) | 🟢 | ≈ 0 | thấp | — | **Đợt 1** |
| **D** Tracing OTel | trung-cao (doanh nghiệp) | 🟢–🟡 | ≈ 0 | thấp | — | **Đợt 1** |
| **C** Guardrails | cao (doanh nghiệp) | 🟡 | thấp | trung bình (báo nhầm) | — | **Đợt 1** |
| **A** Connections | **rất cao** | 🔴 | ≈ 0 + duyệt app | trung bình (quy trình Google) | — | **Đợt 2** |
| **B** Triggers | rất cao | 🟡 | theo số sự kiện | trung bình | A | **Đợt 2** |
| **E** Agent Skills | trung-cao | 🟡 | ≈ 0 | thấp | — | Đợt 3 |
| **G** Online evals | trung bình | 🟡 | token judge | thấp | — | Đợt 3 |
| **H** Trợ lý tạo agent | trung bình (kích hoạt) | 🟢–🟡 | thấp | thấp | F giúp | Đợt 3 |
| K Handoff | trung bình (CSKH) | 🟡 | thấp | thấp | — | khi có khách CSKH |
| I Workflow kéo-thả | chưa rõ | 🔴 | — | trung bình | — | khi có dữ liệu dùng |
| J Code Interpreter mới | trung bình | 🔴 | hạ tầng sandbox | **cao** | — | sau |
| Voice realtime | cao nếu có use case | 🔴 | **$0,01–0,10/phút** | trung bình | billing theo phút | khi có nhu cầu |

## 4. Lộ trình đề xuất

| Đợt | Nội dung | Kết quả cho người dùng |
|---|---|---|
| **0 — ngay** | Deploy production phần đã lên main; chạy các test chờ quota ([pending-llm-tests.md](features/pending-llm-tests.md)) | Tính năng đợt 1 dùng được thật |
| **1 — "tin cậy được"** (≈ 3–4 tuần) | F Structured output → D Tracing OTel → C Guardrails (chế độ ghi nhận → chặn) | Doanh nghiệp kiểm soát & theo dõi được agent; đầu ra có kiểu cho tự động hoá |
| **2 — "chạm vào công việc thật"** (≈ 5–7 tuần) | A Connections (Slack, Notion, GitHub, Google Calendar/Drive; Gmail khi xong xác minh) → B Triggers + hộp đề xuất | Agent làm việc trên tài khoản của người dùng và tự chạy theo sự kiện |
| **3 — "mở rộng hệ sinh thái"** | E Skills, G Online evals, H Trợ lý tạo agent | Dễ bắt đầu, dễ chia sẻ, chất lượng tự cải thiện |

Vì sao thứ tự này: đợt 1 rẻ, rủi ro thấp và là **điều kiện** để đợt 2 an toàn (agent có quyền vào Gmail/Slack thì
phải có guardrails và trace trước). Nên **nộp xác minh Google OAuth ngay khi bắt đầu đợt 1** để chạy song song thời
gian chờ duyệt.

## 5. Voice (#5) — vẫn hoãn

Chi phí ≈ $0,01–0,03/phút (Gemini Live) đến $0,06–0,10/phút (OpenAI gpt-realtime-2.1), hội thoại dài đắt dần, cần tính
credit theo phút, cần nới chính sách micro (CSP / Permissions-Policy). Làm khi có khách cần tổng đài / CSKH bằng giọng
nói; nếu muốn sớm: "Voice lite" (nói → chữ, đọc câu trả lời) bằng `transcription` / `text_to_speech` sẵn có, 2–3 ngày.

## Nguồn

- Nền tảng agent doanh nghiệp 2026: [Kore.ai](https://www.kore.ai/blog/7-best-agentic-ai-platforms) ·
  [Airtable](https://www.airtable.com/articles/best-enterprise-ai-agent-platforms-2026) ·
  [TrueFoundry](https://www.truefoundry.com/blog/agentic-ai-platforms)
- OpenAI AgentKit (Agent Builder, Connector Registry, Guardrails, ChatKit):
  [VentureBeat](https://venturebeat.com/orchestration/openai-unveils-agentkit-that-lets-developers-drag-and-drop-to-build-ai) ·
  [Nudge Security](https://www.nudgesecurity.com/post/openai-agentkit-and-agent-builder-building-secure-ai-agents)
- Agent Skills: [Firecrawl](https://www.firecrawl.dev/blog/agent-skills) ·
  [Agentman — ecosystem 2026](https://agentman.ai/blog/agent-skills-ecosystem-report-2026)
- OpenTelemetry GenAI: [Zylos Research](https://zylos.ai/research/2026-02-28-opentelemetry-ai-agent-observability/) ·
  [Datadog OTel](https://docs.datadoghq.com/llm_observability/instrumentation/otel_instrumentation/) ·
  [Trạng thái ổn định (DEV)](https://dev.to/azena-ai/opentelemetrys-genai-semantic-conventions-are-not-stable-yet-heres-what-actually-shipped-in-2026-3mke)
- Kết nối OAuth cho agent: [Nango](https://nango.dev/blog/guide-to-secure-ai-agent-api-authentication/) ·
  [Arcade (DEV)](https://dev.to/arcade/how-to-manage-multi-user-ai-agent-authentication-and-authorization-in-2026-oauth-21-oidc-and-2943) ·
  [Auth0 Token Vault (DEV)](https://dev.to/mukesh_13/auth0-token-vault-letting-an-autonomous-agent-call-slack-and-google-apis-without-ever-holding-the-46d8)
- Voice: xem [phân tích chi phí](#5-voice-5--vẫn-hoãn)
