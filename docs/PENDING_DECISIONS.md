# Việc đang chờ bạn

> Cập nhật: 2026-10-20. Gom mọi câu hỏi và việc cần bạn làm ở một chỗ. Mỗi mục ghi rõ: cần gì, đề xuất của tôi, và sửa ở đâu. Trả lời xong mục nào, tôi làm tiếp và gạch mục đó đi.

## A. Trước khi ra mắt (landing, pháp lý, thanh toán)

| # | Cần bạn | Đề xuất | Làm ở đâu |
|---|---|---|---|
| A1 | **7 thông tin pháp lý**: tên pháp nhân hoặc tên chủ sở hữu, địa chỉ, quốc gia, luật áp dụng, email liên hệ, chính sách hoàn tiền, ngày hiệu lực | Gửi tôi để tôi điền. Hoàn tiền, ví dụ: "hoàn tiền tháng đầu nếu yêu cầu trong 7 ngày, ngoài ra không hoàn" | [`frontend/app/utils/legal.ts`](../frontend/app/utils/legal.ts). Điền xong thì bỏ `noindex` của `/privacy` và `/terms` (routeRules), thêm vào sitemap và robots |
| A2 | Nhờ **luật sư** xem Privacy và Terms trước khi thu tiền | Nên làm. Bản nháp viết theo đúng cách app hoạt động, nhưng không phải tư vấn pháp lý | `/privacy`, `/terms` |
| A3 | **Mua domain** `heedpilot.com` | Mua sớm, tên đang trống (xem LANDING_PLAN §11.10) | Sau đó đặt `FRONTEND_URL` hoặc `NUXT_PUBLIC_SITE_URL`, rồi build lại (trang prerender ghi cứng địa chỉ lúc build) |
| A4 | **Mã GA4** (`G-…`) | Gắn khi có domain | `NUXT_PUBLIC_GA_ID`, rồi build lại. Trong GA4: tắt Enhanced measurement → "Page changes based on browser history events" |
| A5 | **Opus 5.5 / GPT-5.1 chỉ dành cho Business?** Hiện code cho Pro dùng mọi model; bảng giá cũ ghi Opus chỉ có ở Business | Giữ như code (Pro dùng mọi model): dễ bán Pro hơn, và credit 5/run đã bù chi phí | Nếu muốn giới hạn: sửa `llm_router.select_model` và bảng giá (`utils/plans.ts`) |
| A6 | **Hỗ trợ khách hàng:** có email hỗ trợ hay SLA không? Bảng giá cũ hứa "Email support" và "Priority support (SLA)" dù chưa có kênh nào, nên tôi đã bỏ | Ra mắt với một email hỗ trợ cho mọi gói; chưa hứa SLA | Có email thì tôi thêm vào bảng giá, footer và trang pháp lý |
| A7 | **"Bought credits don't expire"** (FAQ, Terms): đúng với code hiện tại. Bạn có muốn giữ cam kết này không? | Giữ: đơn giản và tạo thiện cảm | `utils/landing.ts` (FAQ), `pages/terms.vue` |
| A8 | **Tracing ra bên thứ ba ở production** (LangSmith, Langfuse do bạn bật): có bật không? | Không bật LangSmith ở production (nó gửi toàn bộ run). Nếu bật, phải liệt kê trong Privacy | `LANGGRAPH_LANGSMITH_TRACING` (mặc định tắt) |
| A9 | **Đổi tên header webhook** `X-AgentForge-*` thành `X-Heedpilot-*` trước khi ra mắt? Đây là tên kỹ thuật mà khách sẽ viết code dựa vào | Đổi trước khi ra mắt, vì sau đó đổi sẽ làm hỏng tích hợp của khách | Backend gửi webhook và tài liệu webhook |
| A11 | **Màu xanh chính của dashboard** (blue-500) quá nhạt cho chữ trắng và link: chỉ đạt 3,5–3,8:1, dưới chuẩn WCAG AA 4,5:1. Trang công khai và trang đăng nhập/đăng ký đã dùng blue-600 (class `primary-aa`) | Dùng blue-600 cho cả app: một dòng CSS, màu đậm hơn một chút | `app/assets/css/main.css` (`.primary-aa`): áp lên `<body>` hoặc layout `default` |
| A10 | Chạy **Rich Results Test**, **Facebook Sharing Debugger** và **X card** | Làm sau khi deploy, vì cần URL công khai | — |

## B. Tổ chức (Organizations)

| # | Cần bạn | Đề xuất | Làm ở đâu |
|---|---|---|---|
| B1 | Bấm **"Make personal"** cho secret `BANK_PIN`, `QUOTES_PASSWORD` và KB "DR Test · Bảng giá nội bộ", "LangStack · Docs" | Tôi không tự chuyển dữ liệu của bạn | Trong app |
| B2 | Hạn mức và tên trùng của **custom tool / MCP của tổ chức** đang tính theo người tạo. Tính theo tổ chức (như secret)? | Theo tổ chức | ORG_PLAN §9.5 |
| B3 | **Cách đăng nhập cho kiểm thử trình duyệt** theo từng vai trò (việc tạo token cho tài khoản chính bị chặn) | Cho phép tạo vài tài khoản thử trong DB dev, hoặc bạn đăng nhập giúp một lần | ORG_PLAN §10 |
| B4 | **Email mời thật** (cần `RESEND_API_KEY`) và **xoá tổ chức trên Stripe test thật** | Kiểm tra khi có key | `.env` (bạn tự đặt) |

## C. Kiểm thử còn treo

| # | Việc | Chờ gì |
|---|---|---|
| C1 | Browser R2/R5, Secrets C1–C6 ([`features/pending-llm-tests.md`](features/pending-llm-tests.md)) | Hạn mức LLM |
| C2 | E2E của Auto-Optimize với LLM thật | Hạn mức LLM |
| C3 | E2E trình duyệt cho tab Widget của chủ agent | Cách đăng nhập (như B3) |
| C4 | Đăng nhập OAuth (Google, GitHub) và 2FA chạy thật tới `/dashboard` | Key OAuth thật |

## D. Git

| # | Việc | Ghi chú |
|---|---|---|
| D1 | **Push nhánh `dev`**: 9 commit sau `049722e` (plan landing, đổi tên Heedpilot, L0–L4) mới chỉ có ở máy bạn | Tôi chỉ push khi bạn bảo |
| D2 | Một số quyết định trong "steps simplify" (S1–S6) do bạn giao cho tôi tự chọn, bạn chưa duyệt lại | [`STEPS_SIMPLIFY_PLAN.md`](STEPS_SIMPLIFY_PLAN.md) |
