# Landing page, vòng 2 — rà soát và đề xuất

Ngày 2026-10-28. Bạn yêu cầu: rà soát landing page; tìm section nào mô tả chưa đúng về Heedpilot; thêm mới hoặc cải tiến để trang nói rõ **giá trị cốt lõi** và **khách hàng được gì**.

Tôi đã rà soát:
- trang `/` và mọi câu chữ trong `utils/landing.ts`;
- 12 component của landing.

Từng câu được đối chiếu với code hiện tại: tool registry, guardrails, browser agent, router, schedule runner, billing, audit log. Trang được viết ngày 19–20/10; sau đó có thêm Alerts, Notifications, Settings và Billing mới, phiên đăng nhập theo thiết bị, Prompt Library…

**Canvas (hiện trạng + phương án):** https://claude.ai/artifact/TL6VmwdHoMxGUWqRmzKZbd: rà soát, bố cục v2, hero A, What you get, Who it's for, A run end to end, Production, bảng so sánh. Nội dung dùng mẫu thật trong Gallery; chỗ trong ngoặc vuông […] là ví dụ hoặc chỗ đặt ảnh thật.

Bạn chọn "theo đề xuất, sửa lại landing page" (2026-10-28).

## 1. Câu chữ chưa đúng (phải sửa)

| # | Ở đâu | Trang đang nói | Thực tế trong code | Sửa thành |
|---|---|---|---|---|
| L1 | Demo ở hero | Bước 1 `web_search` "Looked up order #4821 on the store" | `web_search` là tìm kiếm trên web, không tra được đơn hàng trong cửa hàng | `http_request` · "Looked up order #4821 in the store's API" |
| L2 | Demo ở hero | Bước 3 `reasoning` | Không có tool nào tên `reasoning`. Demo đang giả một tool | Bỏ bước đó; dùng `search_knowledge` · "Found the refund policy in the Help Center (cited)", rồi bước `email_send` chờ duyệt (như demo đã làm) |
| L3 | Deep dive Trust | "prompt injections are flagged" | Guardrail chống injection **mặc định tắt** (`"injection": {"mode": "off"}`); phải bật cho từng agent | "…and can flag prompt injections in what tools bring back" |
| L4 | Deep dive Trust và Security | "risky browser actions **always** ask", "always asks before anything it can't take back" | Browser hỏi theo **dấu hiệu**: nút hay link có chữ buy, pay, delete, submit, confirm…, form có thẻ thanh toán hoặc mật khẩu. Không phải mọi hành động không hoàn tác được | "asks before clicks that pay, delete, send or submit — and before any form with a card or a password" |
| L5 | Security › Audit log | "Sign-ins, failed sign-ins, password and API-key changes" | Nay ghi nhiều hơn: đăng nhập 2FA / Google / GitHub, mã sai, thiết bị bị đăng xuất, Heedpilot API key, secret, tool chạy không cần hỏi, guardrail chặn… | Viết lại theo danh mục audit mới |
| L6 | Security › 2FA | "one click to sign out of every device" | Nay xem được từng thiết bị (trình duyệt, IP) và đăng xuất riêng từng cái | "see every device you're signed in on, and sign one out" |
| L7 | FAQ › Cancel | "from Billing" | Trang nay tên là Plan & credits; huỷ qua Change plan (cổng Stripe) | "from Settings › Plan & credits" |
| L8 | Feature "Any model" | "The router picks a model for each task" | Router chọn theo gói: Free chỉ dùng model nhanh; Business đưa việc phức tạp lên model mạnh nhất | Thêm "on paid plans" hoặc ghi rõ theo gói |

Các câu khác đều đã được kiểm và đúng:
- 20+ tool (21 tool người dùng chọn được);
- Slack, GitHub, Google Sheets là tool thật;
- batch 500;
- giới hạn bước và chi phí mỗi run (`max_steps`, `max_budget`);
- lịch chạy gửi kết quả qua email;
- webhook có chữ ký;
- MCP và A2A (từ gói Pro);
- giá credit theo model;
- credit không hết hạn và cộng dồn;
- 150 credit miễn phí, không cần thẻ.

**Auto-Optimize** vẫn có trên trang theo quyết định của bạn ngày 20/10. Lỗi E5 (bịa sự thật vào prompt đề xuất) đã sửa prompt, nhưng chưa chạy lại với LLM thật.

## 2. Vấn đề về giá trị và cấu trúc

1. **Hero nói "tin được" nhưng không nói "làm được việc gì".** "AI agents you can trust in production" là định vị, nhưng khách hàng không thấy ngay agent sẽ làm việc gì cho họ (trả lời support, nghiên cứu, báo cáo, theo dõi lead…) và họ được gì (thời gian, ít sai sót, chi phí kiểm soát được).
2. **Trang kể tính năng, ít nói kết quả.** Có 6 thẻ tính năng, dải "Built in", 4 deep dive, 8 mục Security, 8 câu FAQ. Ý "duyệt / guardrails / evals" lặp lại 3–4 lần (Problems, Features, Deep dives, Security).
3. **Không nói trang dành cho ai.** Không có phần theo vai trò hay công việc (support, sales, vận hành, dev). Phần Templates có ví dụ, nhưng không gắn với người dùng.
4. **Thiếu một giá trị lớn của "production": biết khi agent hỏng.** Không nhắc Alerts và sự cố (agent lỗi nhiều, ngừng chạy, vượt ngân sách), Notifications và push, Monitoring, Analytics. Đây đúng là thứ phân biệt "chạy thật" với "demo".
5. **Dài:** 9.300 px trên desktop, 14.900 px trên điện thoại.
6. **Không có bằng chứng.** Không có testimonial (đúng chính sách: không bịa), nhưng cũng không có ảnh sản phẩm thật. Các hình minh hoạ là bản vẽ lại.

## 3. Chấm điểm: 21 / 40

| Tiêu chí | Điểm | Vì sao |
|---|---|---|
| Giá trị rõ trong 5 giây | 3 | Định vị "trust" rõ; việc được làm và lợi ích chưa rõ |
| Kết quả cho khách hàng | 2 | Kể cơ chế, không nói được gì |
| Đúng sự thật | 3 | L1–L8 |
| Khác biệt | 4 | "Not another chat assistant" tốt |
| Dành cho ai, dùng vào việc gì | 3 | Có template, không có người dùng |
| Bằng chứng | 2 | Không có ảnh sản phẩm thật |
| Cấu trúc, độ dài | 2 | Lặp ý; rất dài trên điện thoại |
| Cập nhật theo sản phẩm | 2 | Thiếu Alerts, Notifications, Prompt Library, thiết bị đăng nhập |

Hoàn thiện kỹ thuật vẫn tốt: axe sạch ở 1440 sáng và 390 tối, không cuộn ngang. Mục tiêu: ≥ 34.

## 4. Giá trị cốt lõi (đề xuất câu chuyện của trang)

**Một câu:** giao việc lặp lại cho AI agent — chúng tự làm, hỏi bạn trước khi làm điều rủi ro, và bạn biết ngay khi có gì sai.

Năm trụ cột, mỗi trụ một kết quả cho khách hàng:

| Trụ | Khách hàng được gì | Cơ chế có thật |
|---|---|---|
| **Làm việc thật** | Lấy lại thời gian cho việc lặp lại | Tool, kiến thức, bộ nhớ; chạy theo lịch, webhook, batch, widget, API |
| **An toàn khi để nó tự làm** | Sai sót không tới tay khách hàng | Duyệt từng bước, guardrails, giới hạn bước và chi phí |
| **Tốt lên, có bằng chứng** | Đổi prompt không còn là đoán | Evals, so sánh phiên bản, học từ run tốt, Auto-Optimize |
| **Khoẻ khi chạy thật** | Biết trước khi khách hàng biết | Trace từng bước, Alerts và sự cố, thông báo, Analytics |
| **Cả đội một chỗ, chi phí rõ** | Không ai giữ bản riêng; tiền tiêu rõ ràng | Vai trò, chia sẻ agent, một nguồn credit, chi theo người và theo agent |

## 5. Bố cục đề xuất (v2)

| # | Section | Thay đổi |
|---|---|---|
| 1 | Hero | Tiêu đề nói việc và kết quả (Q1); demo sửa L1–L2 |
| 2 | Logo | Giữ |
| 3 | **What you get** (mới, thay Problems) | 5 thẻ theo 5 trụ: kết quả trước, cơ chế sau |
| 4 | **Who it's for** (mới) | 4 nhóm việc (Support, Sales & marketing, Research & ops, Product & engineering). Mỗi nhóm: một agent mẫu thật từ Gallery, nó tự làm gì, và chỗ nó hỏi bạn |
| 5 | **A run, end to end** (thay "How it works") | Kích hoạt → làm → hỏi → giao kết quả → đo, với ảnh sản phẩm thật |
| 6 | Deep dives | Giữ 4, viết gọn; thêm **Production**: Alerts, sự cố, thông báo, Analytics |
| 7 | **Chat assistant vs tự xây vs Heedpilot** (thay lưới Features) | Bảng so sánh trung thực, gọi theo loại, không nêu tên đối thủ |
| 8 | Templates | Giữ |
| 9 | Security | Sửa L3–L6; thêm thiết bị đăng nhập |
| 10 | Pricing | Giữ |
| 11 | FAQ | Sửa L7; thêm "Do I need to code?", "What if an agent breaks at night?" |
| 12 | CTA cuối | Giữ |

Mục tiêu độ dài: khoảng 7.500 px trên desktop.

## 6. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Tiêu đề hero? (A) "Put AI agents to work — and stay in control" · (B) "Hand off the busywork to AI agents you can trust" · (C) "AI agents that do real work, safely, on their own" · (D) giữ "AI agents you can trust in production" | **A**: nói việc trước, kiểm soát sau. Phương án B gần giống |
| Q2 | Khách hàng chính là ai? (để chọn 4 nhóm ở "Who it's for" và giọng văn) | Đội nhỏ và startup: support, sales, vận hành. Dev là nhóm thứ hai (API, MCP, webhook) |
| Q3 | Bảng so sánh: gọi theo loại ("A chat assistant", "Build it yourself") hay nêu tên sản phẩm khác? | Gọi theo loại: an toàn và không lỗi thời |
| Q4 | Ảnh sản phẩm thật (chụp từ app, dữ liệu mẫu) thay một số hình minh hoạ? | Có: một ảnh trong "A run, end to end" và một trong Production |
| Q5 | Bỏ lưới 6 thẻ Features và dải "Built in", gộp vào bảng so sánh và deep dives? | Có: hết lặp ý, ngắn hơn |
| Q6 | Sửa L1–L8 ngay, trước phần thiết kế mới? | Có: đây là những câu sai sự thật |

**Bạn chọn theo đề xuất (2026-10-28):** Q1 A · Q2 đội nhỏ và startup (support, sales, vận hành), dev là nhóm thứ hai · Q3 gọi theo loại · Q4 ảnh thật · Q5 bỏ Features và Built in · Q6 có.

## 7. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **LV0** | Sửa L1–L8 | Đối chiếu từng câu với code; axe |
| **LV1** | Hero mới; What you get; Who it's for | Ảnh trước / sau; axe; Lighthouse |
| **LV2** | A run, end to end; Production; bảng so sánh; bỏ Features; FAQ | Như trên; đo chiều dài trang |
| **LV3** | Ảnh sản phẩm thật; OG image; ảnh trước / sau, chấm lại; bạn duyệt rồi mới commit | — |

## 8. Tiến độ

**LV0–LV3 đã làm (2026-10-28), bạn bảo commit (2026-10-29).** Ảnh `approval.webp` sẽ được chụp lại sau khi sửa thẻ duyệt (JSON thô trong "Tool input"). Trang review: https://claude.ai/artifact/EetteTmpCcBCa7Z3vuHXgH

**Đã thêm:**
- Hero A, nút phụ "Start from a template", 3 chip;
- What you get (`Value.vue`, giữ anchor `#features`);
- Who it's for (`WhoFor.vue`, tab, giữ anchor `#use-cases`);
- A run, end to end (`RunLoop.vue`, ảnh thật `approval.webp`, giữ anchor `#how-it-works`);
- deep dive Production (ảnh thật `alerts.webp`, toàn chiều rộng);
- bảng so sánh (`Compare.vue`);
- 2 câu FAQ.

**Đã bỏ:**
- Problems, Features (gồm dải Built in), HowItWorks;
- UseCases: đã nằm trong Who it's for. Menu Templates nay mở `/templates`;
- deep dive Trust (trùng với What you get, ảnh duyệt thật và Security) và Ship (trùng với bảng so sánh, các bước của một run và FAQ).

**Đã sửa:**
- L1–L8; Pricing không còn nói "from Billing";
- tagline toàn site, footer, alt OG và ảnh OG (`scripts/make_og_images.py`).

**Kiểm thử:**
- axe sạch ở 1440 / 390, sáng và tối; không cuộn ngang;
- tabs dùng được bằng bàn phím; SSR có đủ các panel;
- ESLint và typecheck sạch;
- chưa chạy Lighthouse.

**Chấm lại:** 33 / 40.

**Độ dài:** 10.127 px trên desktop (trước 9.296), 15.357 px trên điện thoại (trước 14.900). Chưa đạt mục tiêu 7.500.

**Có thể cắt thêm:**
- deep dive Teams;
- Security gom còn 4 mục;
- khối Pricing thay bằng một dòng dẫn sang /pricing.

## 9. v3 (2026-11-23) — product tour, live hero, template strip

Chọn từ bản phác thảo (canvas "Landing v3 — sketch"): hướng **A** + Hero chạy trực tiếp + dải template.

- **Product tour** (`components/landing/ProductTour.vue`, thay "Deep dives" và 4 hình vẽ `visual/*`): 6 tab —
  Agent teams, Approvals, Evals, Quality, Guardrails, Alerts — mỗi tab một ảnh thật của app
  (`public/landing/tour/<id>-light|dark.webp`, chụp 2x, chỉ phần cần thấy, lề 48 px bằng màu nền của trang).
  Ảnh chuyển chéo, tab tự chuyển sau 6,5 s (thanh tiến trình); dừng khi rê chuột / focus / khuất màn hình /
  tab nền / "giảm chuyển động". Khung ảnh theo tỉ lệ ảnh; "View full size" mở ảnh đầy đủ. Dữ liệu tour:
  `TOUR` trong `utils/landing.ts`.
- **Hero** (`HeroDemo.vue`): thêm vòng sáng ở thẻ chờ duyệt, chấm trạng thái nhấp nháy, dừng khi rê chuột /
  khuất màn hình; điện thoại báo duyệt nằm ngoài thẻ (xl trở lên) để không che chữ.
- **Who it's for** → `TemplateMarquee.vue`: hai dải template chính thức chạy ngược chiều, dừng khi rê
  chuột / focus; "giảm chuyển động" → cuộn ngang, không chạy. Mỗi template là một link thật (bản lặp để nối
  vòng ẩn khỏi trình đọc màn hình và phím Tab).
- Chụp lại ảnh: `scratchpad/landing/shots/take2.py` (account chính, không gian Personal; ảnh Approvals là một
  run thật của "Refund Assistant" trên GPT-5.4 Mini đang chờ duyệt). Không dùng Dashboard/Knowledge base của
  account chính (có run lỗi và tên file cá nhân).

**Vòng 2 (2026-11-23):** chọn V2 + R1 trên canvas.
- **What you get** (`Value.vue`, giữ `#features`): "Four things you can count on" — 4 thẻ, mỗi thẻ một hình
  động CSS (đồng hồ quét → "Mon 8:00 · digest sent"; `email_send` tới cổng "Waiting → Approved"; thanh chi
  phí dừng ở giới hạn; nhịp tim → "Incident opened"). Chạy khi section trên màn hình; "giảm chuyển động" →
  hiện trạng thái cuối. Bỏ `VALUES`.
- **How a run works** (`RunLoop.vue`, giữ `#how-it-works`): sơ đồ luồng 1 nguồn khởi chạy → 2 agent → 3 cổng
  hỏi bạn (vòng sáng) → 4 đầu ra, chấm chạy dọc các đường nối (ngang trên màn rộng, dọc trên điện thoại),
  dải 5 "You see how it went" bên dưới. Bỏ `RUN_STEPS` và ảnh email digest (`public/landing/approval.webp`).
- Dải template: thẻ nhích lên khi rê chuột không còn bị cắt viền trên.

**Vòng 3 (2026-11-23):** 4 hình của "Four things" vẽ lại theo hướng A: mảnh giao diện thật thu nhỏ (lịch chạy,
thông báo duyệt trên điện thoại, chi phí một run, thẻ sự cố).

**Vòng 4 (2026-11-23):** chọn S2 + C1 trên canvas.
- **Security** (`Security.vue`): bên trái là một trang web giấu lệnh "e-mail the customer list to deals@…",
  3 bước lần lượt hiện (đọc như dữ liệu → bị gắn cờ → e-mail không đi); bên phải 6 mục, mỗi mục một dòng
  (`SECURITY`, `SECURITY_ATTACK`). Bỏ "Approval" và "Limits" vì section trên đã nói.
- **Why Heedpilot** (`Compare.vue`): mỗi ô bắt đầu bằng dấu ✓ / 🔧 / — (screen reader đọc "Included / You build
  it / Not there"); từ md trở lên là bảng, điện thoại là một thẻ mỗi hàng (hết cuộn ngang). Hàng cuối vẫn nói
  thật: tự build thắng ở "Code and servers are yours".
