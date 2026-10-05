# Tính năng thế hệ mới (2026-10)

> Trạng thái: **Đề xuất** · Cập nhật: 2026-10-04
> Bối cảnh: so với các nền tảng AI dẫn đầu (ChatGPT Agent, Claude, Gemini, Perplexity, Manus, Cursor),
> AgentForge đã có agent + tool, RAG có trích dẫn, memory, workflow, approvals, eval/A-B, MCP client,
> widget, lịch chạy, batch, tạo ảnh — nhưng thiếu các năng lực "thế hệ mới" dưới đây.

## Tổng quan

| # | Tính năng | Độ khó | Thứ tự đề xuất | Trạng thái |
|---|---|---|---|---|
| 1 | Deep Research | 🟡 Vừa | 1 | ✅ Giai đoạn 1–3 — [plan chi tiết](features/deep-research.md) |
| 2 | Browser Agent (computer use) | 🔴 Khó | 4 | ✅ trình duyệt cô lập + egress proxy, duyệt thao tác rủi ro — [plan](features/browser-agent.md) · [test](features/browser-agent-test-cases.md) |
| 3 | Agent tự tối ưu (Auto-Optimize) | 🟡 Vừa | 2 | ✅ Giai đoạn 0–3 — [plan chi tiết](features/auto-optimize.md) |
| 4 | Agent thành MCP Server / A2A | 🟢 Dễ–vừa | 3 | ✅ MCP + A2A (OAuth chưa) — [plan](features/agent-interop.md) · [test](features/agent-interop-test-cases.md) |
| 5 | Voice Agent realtime | 🔴 Khó | 5 | Đề xuất |
| 6 | Artifacts / Generative UI | 🟡 Vừa | 6 | ✅ chart, bảng, sơ đồ, tài liệu, HTML sandbox — [plan](features/artifacts.md) · [test](features/artifacts-test-cases.md) |

---

## 1. Deep Research

**Là gì.** Người dùng đặt một câu hỏi lớn ("So sánh các nền tảng vector DB cho startup 2026"); hệ thống tự
lập kế hoạch, tìm kiếm song song hàng chục nguồn, đọc, đối chiếu, phát hiện chỗ còn thiếu và tìm tiếp,
rồi viết một báo cáo dài có cấu trúc với trích dẫn `[S1]` tới từng nguồn. Chạy nền vài phút, xong thì
thông báo.

**Vì sao.** Tính năng chủ lực của ChatGPT, Gemini, Perplexity, Claude Research — loại câu hỏi mà một lượt
chat không trả lời tốt được.

**Tận dụng.** Hệ trích dẫn `[S#]` (SourceRegistry), run chạy nền + trạng thái, uỷ quyền agent con,
web search/scrape (có SSRF guard), RAG (nghiên cứu cả tài liệu nội bộ), push notification, lưu file.

Plan chi tiết: [features/deep-research.md](features/deep-research.md).

## 2. Browser Agent (computer use)

**Là gì.** Agent điều khiển một trình duyệt thật trong sandbox: mở trang, bấm, cuộn, điền form, đăng nhập,
trích dữ liệu. Người dùng xem trực tiếp qua ảnh chụp màn hình theo từng bước, có thể dừng / tiếp quản.

**Vì sao.** Kiểu ChatGPT Agent / Operator, Claude computer use — làm được việc trên các web không có API.

**Cần lưu ý.** Trình duyệt chạy cô lập (container riêng, không truy cập mạng nội bộ), mọi thao tác nguy
hiểm (thanh toán, gửi, xoá) đi qua Approvals; chi phí vận hành cao (CPU/RAM, token ảnh chụp màn hình).

**Tận dụng.** Approvals + resumable runs, SSRF guard, file đính kèm (ảnh chụp, file tải về).

## 3. Agent tự tối ưu (Auto-Optimize)

**Là gì.** Một nút "Tối ưu agent": hệ thống phân tích run bị 👎 và eval case thất bại, đề xuất system prompt
mới (và tool / example nên thêm), chạy Eval Harness so sánh trước/sau, hiện diff + điểm để người dùng duyệt
và áp dụng (tạo agent version mới).

**Vì sao.** Biến feedback thành vòng tự cải thiện — hiếm nền tảng có, và AgentForge đã có đủ nguyên liệu.

**Tận dụng.** Eval Harness, A/B test, đánh giá 👍/👎, Learned Examples, agent versions.

Plan chi tiết: [features/auto-optimize.md](features/auto-optimize.md).

## 4. Agent thành MCP Server / A2A

**Là gì.** Mỗi agent (tuỳ chọn) có endpoint chuẩn **MCP** (Model Context Protocol) và **A2A**
(Agent-to-Agent) để Claude Desktop, Cursor, ChatGPT hay agent của hệ thống khác gọi trực tiếp — xác thực
bằng platform API key, tính credit như run thường.

**Vì sao.** MCP / A2A là chuẩn kết nối của hệ sinh thái agent; AgentForge trở thành nơi các AI khác gọi tới,
không chỉ là một web app.

**Tận dụng.** Platform API keys + scope, tính credit, run engine, webhook.

Plan chi tiết: [features/agent-interop.md](features/agent-interop.md).

## 5. Voice Agent realtime

**Là gì.** Nói chuyện với agent bằng giọng nói, độ trễ thấp, ngắt lời được; agent vẫn dùng tool và KB khi
đang nói. Dùng trong app (PWA) và widget nhúng web.

**Vì sao.** Giao diện tự nhiên kế tiếp; hợp chăm sóc khách hàng, trợ lý di động.

**Cần lưu ý.** API realtime speech-to-speech trả phí, cần WebRTC/WebSocket audio, đo độ trễ kỹ.

**Tận dụng.** Widget, tool, KB, PWA, transcription.

## 6. Artifacts / Generative UI

**Là gì.** Agent trả về biểu đồ, bảng tương tác, trang HTML, sơ đồ (Mermaid) hiển thị ngay trong chat và
trang run, chỉnh sửa và tải về được — thay vì chỉ có chữ.

**Vì sao.** Kiểu Claude Artifacts / ChatGPT Canvas — câu trả lời có giá trị sử dụng ngay.

**Cần lưu ý.** Render HTML do model sinh trong iframe sandbox (không chạm cookie / token của app).

**Tận dụng.** Chat, run result, file do tool tạo (lưu như attachment).
