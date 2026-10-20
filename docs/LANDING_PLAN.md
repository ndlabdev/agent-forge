# Landing page — kế hoạch

> Created: 2026-10-19 · Trạng thái: **ĐANG LÀM** — L0, R0 (đổi tên Heedpilot), L1–L5 xong (§12); việc chờ chủ sở hữu: docs/PENDING_DECISIONS.md · quyết định đã có (§11); còn chờ: người dùng mua domain heedpilot.com, thông tin pháp lý cho L4.
>
> Mục tiêu: một trang giới thiệu sản phẩm ở `/` cho người chưa đăng nhập, để thuyết phục họ đăng ký. Người đã đăng nhập đi thẳng vào dashboard. Yêu cầu: UI/UX tốt, SEO tốt, chạy tốt trên mobile.

## 0. Hiện trạng (đã kiểm trong code)

| Điều | Hiện tại | Ảnh hưởng tới landing |
|---|---|---|
| Cách render | `nuxt.config.ts`: **`ssr: false`** cho toàn app. Mọi trang là SPA, HTML gửi về **rỗng**, JavaScript chạy xong mới có nội dung | **Vấn đề SEO lớn nhất.** Google đọc được SPA nhưng chậm và không chắc chắn; Facebook, Zalo, LinkedIn, X **không chạy JS**, nên link chia sẻ không có ảnh hay mô tả |
| Trang `/` | Dashboard (`pages/index.vue`), bắt đăng nhập | Phải dời dashboard để nhường `/` cho landing |
| Trang công khai | Chỉ có `/login`, `/register`, `/forgot-password`, `/verify-email`, `/invitations/*` | Chưa có trang marketing, Privacy, Terms |
| Về `/` sau khi đăng nhập | `login.vue` (3 chỗ), `register.vue`, `auth/callback.vue` (OAuth), `error.vue`, `admin.ts`, thông báo đẩy (`sw.js`), logo trong sidebar | Phải đổi sang `/dashboard` |
| PWA | `manifest.webmanifest`: `start_url: "/"` | Đổi thành `/dashboard`, để app cài trên điện thoại mở thẳng dashboard |
| Service worker | Chỉ xử lý thông báo đẩy, **không cache trang** | Không gây rủi ro hiện landing cũ |
| Đăng nhập | Access token giữ trong bộ nhớ; refresh token là cookie httpOnly, chỉ gửi tới `/api/v1/auth` | Phía server render `/` **không biết** người xem đã đăng nhập hay chưa (xem §2.3) |
| Giá | `Plans.vue`, `PLAN_CONFIG`: Free $0 (150 credit một lần) · Pro $24/tháng (1.200) · Business $59/tháng (4.000) | Landing phải lấy giá từ **một nguồn chung**, không gõ lại lần thứ ba |
| Marketplace | `GET /marketplace` **bắt buộc đăng nhập** | Muốn khoe agent thật trên landing thì cần endpoint công khai mới (quyết định §10.4) |
| Giao diện | Nuxt UI + Tailwind 4, có dark mode, icon Lucide và Simple Icons (đóng gói sẵn, không gọi ra ngoài) | Dùng lại, cùng ngôn ngữ thiết kế với app |
| CSP | Meta `frame-src 'self' …` | Ảnh, font, analytics phải tự host hoặc thêm vào CSP |

## 1. Đối tượng và thông điệp

- **Đối tượng chính:** developer và team kỹ thuật muốn đưa AI agent vào việc thật, ví dụ nghiên cứu, hỗ trợ khách hàng, tự động hoá quy trình nội bộ.
- **Đối tượng phụ:** người quản lý team, quan tâm chi phí, phân quyền và kiểm soát.
- **Thông điệp chính** (bản nháp, cần duyệt): *"Build AI agents you can trust in production"*. Ý chính: dựng nhanh, chạy được ở mọi nơi (lịch, webhook, widget, API, MCP), và **người vẫn kiểm soát** (duyệt thao tác nguy hiểm từ điện thoại, guardrails, eval, phân quyền team).
- **Điểm khác biệt có thật trong code** (landing chỉ nói những gì app đã làm được):
  1. duyệt thao tác nguy hiểm, kể cả trên điện thoại (PWA và thông báo đẩy);
  2. agent nhiều bước có bước chờ duyệt và chạy tiếp sau sự cố;
  3. Eval Harness và Auto-Optimize có kiểm thử trước khi áp dụng;
  4. memory theo từng người;
  5. Deep Research;
  6. browser agent;
  7. tổ chức có vai trò, mức chia sẻ và trang Usage;
  8. kết nối bằng MCP/A2A, widget nhúng, webhook, lịch chạy;
  9. dùng được nhiều model (Claude, GPT, Gemini) và BYOK.

## 2. Kiến trúc

### 2.1 Định tuyến (đề xuất)

| URL | Trang | Render |
|---|---|---|
| `/` | Landing | **Prerender** (HTML tĩnh lúc build) |
| `/pricing` | Bảng giá chi tiết và FAQ về credit | Prerender |
| `/features/[slug]` | Trang chi tiết từng nhóm tính năng (giai đoạn sau, phục vụ SEO dài hạn) | Prerender |
| `/privacy`, `/terms` | Pháp lý | Prerender |
| `/login`, `/register`, … | Như hiện tại | SPA (như hiện tại) |
| `/dashboard` | Dashboard (dời từ `/`) | SPA |
| mọi trang app khác | Như hiện tại | SPA, `noindex` |

### 2.2 Render lai (hybrid)

Đổi `ssr: false` thành `ssr: true`, và dùng `routeRules` để giữ **toàn bộ app ở chế độ SPA như cũ**:

```ts
routeRules: {
  '/': { prerender: true },
  '/pricing': { prerender: true },
  '/features/**': { prerender: true },
  '/privacy': { prerender: true }, '/terms': { prerender: true },
  // Mọi trang khác: như hôm nay
  '/**': { ssr: false }
}
```

- Landing ra **HTML đầy đủ nội dung** ngay từ request đầu, dễ cache bằng CDN; bot của mạng xã hội đọc được thẻ OG.
- App không đổi hành vi, vì vẫn là SPA, nên không phải sửa `useApi` hay token.
- **Rủi ro cần kiểm:**
  - plugin và composable toàn cục sẽ chạy cả lúc prerender (trên server), nên cái nào dùng `window`, `localStorage` hay Notification phải được chặn chạy phía server;
  - nuxt-query và các module nặng (charts, mdc) không được nạp vào bundle của landing.
- Kiểm bằng cách build production, xem HTML nguồn của `/` (`curl`), và chạy lại toàn bộ E2E của app.

### 2.3 Người đã đăng nhập vào `/`

Server không đọc được trạng thái đăng nhập, vì refresh token là cookie httpOnly chỉ gửi tới `/api/v1/auth`. Đề xuất:

- **Cookie gợi ý** `af_session=1`, không chứa bí mật, không phải httpOnly. Đặt khi đăng nhập hoặc refresh thành công, xoá khi đăng xuất. Script nhỏ chạy sớm trên `/` thấy cookie này thì `location.replace('/dashboard')` trước khi vẽ trang (không có cảnh landing nháy lên rồi biến mất).
- Nếu cookie gợi ý sai (phiên đã hết hạn), dashboard đưa về `/login` như hiện nay, không có rủi ro bảo mật.
- Header của landing: đã đăng nhập thì nút là **"Open dashboard"**, chưa thì **"Sign in"** và **"Start free"**.

### 2.4 Dời dashboard sang `/dashboard`

Phải sửa tất cả các chỗ ở §0:
- những nơi điều hướng về `/` sau đăng nhập hoặc khi lỗi;
- link mặc định của thông báo đẩy và PWA `start_url`;
- logo trong sidebar.

Giữ `/` làm **trang tĩnh**, và thêm chuyển hướng phía client cho bookmark cũ (đã đăng nhập vào `/` thì sang `/dashboard`).

### 2.5 Thành phần

- `layouts/marketing.vue`: header và footer marketing, không có sidebar app.
- `components/landing/*`: mỗi section một component, nhận nội dung qua props.
- `content/landing.ts`: toàn bộ chữ của landing tập trung một chỗ, dễ sửa và dễ dịch.
- **Giá:** tách `PLANS` khỏi `Plans.vue` thành `utils/plans.ts`, cho trang billing và landing dùng chung.
- Ảnh: thêm `@nuxt/image` (AVIF/WebP, `srcset`, lazy). Font tự host (Inter hoặc Geist, subset Latin), `font-display: swap`.

## 3. Các section của landing (theo thứ tự)

Mỗi section ghi: mục đích · nội dung · cách hiển thị · trên mobile.

### S1. Header (dính trên cùng)
- **Mục đích:** điều hướng, luôn thấy nút đăng ký.
- **Nội dung:** logo · Features · How it works · Use cases · Pricing · Docs (nếu có) · *Sign in* · nút chính **Start free**.
- **Hiển thị:** trong suốt khi ở đầu trang; khi cuộn thì có nền mờ (`backdrop-blur`) và viền mảnh; link của section đang xem được đánh dấu.
- **Mobile:** logo và nút *Start free* luôn hiện; menu hamburger mở ngăn kéo toàn màn hình, các mục to (≥ 44px); khoá cuộn trang khi mở.

### S2. Hero
- **Mục đích:** trong 5 giây nói được sản phẩm làm gì, cho ai, và vì sao tin được.
- **Nội dung:**
  - tiêu đề H1 (một câu, ≤ 10 từ) và một câu phụ;
  - hai nút: **Start free — 150 credits, no card** và *See how it works* (cuộn tới S6);
  - một dòng tin cậy: "Works with Claude · GPT · Gemini · your own keys".
- **Hình:** **ảnh hoặc hoạt cảnh của sản phẩm thật**, cụ thể là một run đang chạy: các bước hiện dần, một yêu cầu duyệt bật lên, rồi được duyệt. Làm bằng HTML/CSS (nhẹ, sắc nét, có dark mode), không dùng video nặng. Tắt chuyển động khi người dùng bật `prefers-reduced-motion`.
- **Mobile:** chữ trên, hình dưới; hình là bản rút gọn (một khung điện thoại đang duyệt yêu cầu, đúng với điểm "duyệt từ điện thoại"); hai nút xếp dọc, rộng hết màn hình.

### S3. Dải "Works with"
- **Nội dung:** logo các model và kết nối thật: Anthropic, OpenAI, Google Gemini, MCP, Slack/Discord (nếu webhook gửi tới đó), Stripe, Langfuse/OpenTelemetry.
- **Lưu ý:** chỉ đưa những gì app thật sự hỗ trợ. Logo thương hiệu dùng theo hướng dẫn thương hiệu của từng hãng, dạng "Works with", **không** ngụ ý được họ bảo trợ.
- **Mobile:** cuộn ngang tự động chậm (marquee) hoặc lưới 3 cột.

### S4. Vấn đề → giải pháp
- **Mục đích:** chạm đúng nỗi đau của người đọc.
- **Nội dung:** 3 cặp, ví dụ:
  - "Agent làm hỏng việc thật khi không ai coi" → duyệt trước khi chạy, guardrails, hạn mức chi tiêu;
  - "Không biết agent tốt lên hay tệ đi" → Evals và theo dõi theo version;
  - "Mỗi người một bản, không ai quản" → tổ chức, vai trò, chia sẻ, Usage.
- **Mobile:** mỗi cặp là một thẻ, xếp dọc.

### S5. Lưới tính năng
- **Nội dung:** 9 ô, mỗi ô có icon, tiêu đề, một câu mô tả và link "Learn more" (tới `/features/*` khi có):
  1. Agents & 17 built-in tools (+ custom HTTP tools, MCP)
  2. Knowledge bases (RAG có trích dẫn nguồn)
  3. Multi-step agents (song song, điều kiện, bước duyệt)
  4. Human approvals (cả trên điện thoại)
  5. Memory (theo từng người)
  6. Deep Research
  7. Browser agent
  8. Evals & Auto-Optimize
  9. Run anywhere: schedules · webhooks · widget · API · MCP/A2A
- **Hiển thị:** lưới kiểu *bento*, ô quan trọng to hơn, viền mảnh, sáng nhẹ khi rê chuột.
- **Mobile:** 1 cột, gọn; có thể gom thành 3 nhóm có tab (Build · Run · Trust).

### S6. Cách hoạt động (3 bước)
- **Nội dung:** **Build** (chọn template hoặc tự viết prompt, chọn tool và model) → **Connect** (KB, secret, MCP, webhook) → **Run & supervise** (chạy, duyệt, đo bằng eval). Mỗi bước kèm một ảnh nhỏ của màn hình thật.
- **Mobile:** dòng thời gian dọc.

### S7. Đi sâu (3–4 khối xen kẽ chữ trái/ảnh phải)
1. **Trust layer:** duyệt thao tác nguy hiểm, guardrails, secret mã hoá, nhật ký kiểm toán.
2. **Quality:** Evals, so sánh version, Auto-Optimize có kiểm thử trước khi lưu.
3. **Teams:** vai trò Owner/Admin/Member/Viewer, chia sẻ agent theo mức, Usage theo người và agent, chuyển quyền sở hữu.
4. **Ship it anywhere:** widget nhúng một dòng `<script>`, webhook, API key theo phạm vi, MCP cho Claude Code và Cursor.

Mỗi khối có 3 gạch đầu dòng lợi ích và một ảnh sản phẩm thật. **Mobile:** ảnh dưới chữ, không xen kẽ.

### S8. Use cases và template
- **Nội dung:** 6 thẻ use case, ví dụ: research analyst, support bot trên website, phân loại email/ticket, báo cáo định kỳ, theo dõi đối thủ, trợ lý tài liệu nội bộ. Mỗi thẻ: tool dùng, chi phí ước tính một run, nút "Use this template", dẫn tới đăng ký rồi tạo sẵn agent từ template.
- **Nguồn:** catalog `agent_templates` hiện có, chụp lại lúc build; hoặc endpoint công khai mới (§10.4).
- **Mobile:** carousel vuốt ngang, có điểm chỉ vị trí.

### S9. Bảo mật và tin cậy
- **Nội dung, chỉ những gì có thật:**
  - secret và BYOK mã hoá AES-256-GCM;
  - 2FA, phiên đăng nhập riêng cho từng thiết bị;
  - nhật ký kiểm toán;
  - phân quyền tổ chức;
  - chặn SSRF cho tool gọi web;
  - CSP;
  - dữ liệu cách ly theo không gian cá nhân và tổ chức.
- **Lưu ý:** **không** ghi SOC 2, GDPR-compliant hay chứng chỉ nào khi chưa có.
- **Mobile:** lưới 2 cột với icon.

### S10. Bảng giá
- **Nội dung:** 3 thẻ Free / Pro / Business, lấy từ `utils/plans.ts`. Thẻ Pro được nhấn mạnh ("Most popular" chỉ ghi khi đúng). Credit được giải thích bằng ví dụ dễ hiểu, kiểu "≈ 400 Sonnet runs/tháng", tính từ bảng giá model; có ghi chú BYOK. Link "Compare all features" tới `/pricing`.
- **Mobile:** thẻ xếp dọc, Pro lên đầu, hoặc vuốt ngang. Bảng so sánh chuyển thành accordion theo nhóm tính năng.

### S11. Đánh giá của khách hàng
- **Chỉ làm khi có** lời đánh giá thật (tên, vai trò, ảnh có sự đồng ý của họ). **Không dùng nội dung bịa.** Nếu chưa có, bỏ section này; có thể thay bằng số liệu thật, ví dụ số agent trên marketplace (nếu có endpoint).

### S12. FAQ
- **Nội dung:** 8–10 câu, ví dụ:
  - credit là gì;
  - tự dùng API key của mình (BYOK) được không;
  - dữ liệu của tôi có được dùng để train model không (cần câu trả lời đúng sự thật);
  - huỷ gói thế nào;
  - team dùng ra sao;
  - hỗ trợ model nào;
  - MCP là gì;
  - có self-host không.
- **Hiển thị:** accordion, có schema `FAQPage`.
- **Mobile:** accordion rộng hết màn hình.

### S13. Kêu gọi cuối trang
- Dải màu nổi bật: một câu và hai nút (*Start free*, *Talk to us* nếu có kênh liên hệ).

### S14. Footer
- **Nội dung:**
  - các cột Product (Features, Pricing, Marketplace, Changelog), Developers (Docs, API, MCP), Company (About, Contact), Legal (Privacy, Terms);
  - chọn sáng/tối;
  - mạng xã hội;
  - © năm.
- **Mobile:** các cột gập thành accordion.

## 4. UI/UX

- **Thiết kế:** Nuxt UI cùng token màu `primary` của app, để landing và dashboard liền mạch. Thang chữ rõ ràng (H1 48–64px trên desktop, 32–40px trên mobile), chiều rộng chữ ≤ 65 ký tự, khoảng cách section 96–128px trên desktop, 64px trên mobile.
- **Một hành động chính** trên mỗi màn hình: *Start free*, cùng chữ, cùng màu, cùng chỗ.
- **Dark mode:** theo hệ thống, có nút chuyển; ảnh sản phẩm có hai bản sáng và tối.
- **Chuyển động:** nhẹ (fade hoặc trượt ≤ 300ms khi section xuất hiện); không dùng parallax nặng; tôn trọng `prefers-reduced-motion`.
- **Trợ năng (WCAG 2.2 AA):**
  - tương phản ≥ 4.5:1;
  - focus nhìn thấy được;
  - có link "Skip to content";
  - landmark đúng (`header`, `main`, `nav`, `footer`);
  - ảnh có `alt`;
  - accordion và menu dùng đúng `aria-*`;
  - dùng được hoàn toàn bằng bàn phím.
- **Hiệu năng (đo trên mobile 4G):** LCP < 2.5s, CLS < 0.1, INP < 200ms. JS của trang `/` ≤ 100 KB gzip (không nạp nuxt-query, charts, mdc). Ảnh LCP được preload; ảnh khác lazy; font tự host có preload.

## 5. SEO

- **Nội dung trong HTML** nhờ prerender (§2.2). Mỗi trang có **một H1**, các heading theo đúng thứ bậc.
- **`useSeoMeta`** cho từng trang:
  - `title` (≤ 60 ký tự), `description` (≤ 155 ký tự);
  - `og:*`, `twitter:card=summary_large_image`;
  - `canonical` theo domain production (§10.7).
- **Ảnh OG** 1200×630 cho `/`, `/pricing` và từng `/features/*`, có thể sinh tự động bằng `nuxt-og-image`.
- **JSON-LD:**
  - `Organization` (tên, logo, các mạng xã hội);
  - `SoftwareApplication` (`applicationCategory: BusinessApplication`, `offers` lấy từ bảng giá);
  - `FAQPage`;
  - `BreadcrumbList` cho các trang con.
- **`sitemap.xml`** chỉ gồm trang marketing; **`robots.txt`** chặn các đường dẫn của app. Mọi trang app gắn `noindex`, và hai trang `/login`, `/register` cũng vậy.
- **Liên kết nội bộ:** landing → `/features/*` → `/pricing` → `/register`.
- **Ngôn ngữ:** xem §10.2. Nếu có hai ngôn ngữ, dùng `@nuxtjs/i18n` với `hreflang` và URL `/vi/...`.
- **Đo:** Google Search Console và Rich Results Test; Lighthouse SEO = 100.

## 6. Mobile

- **Thiết kế từ mobile trước.** Kiểm ở các độ rộng 360, 390, 414, 768, 1024, 1280, 1440px.
- **Tương tác:** vùng bấm ≥ 44×44px; không có tương tác chỉ dùng được bằng chuột (hover chỉ là trang trí).
- **Hiển thị:** không cuộn ngang ngoài ý muốn; bảng chuyển thành thẻ hoặc accordion; nút chính có thể dính đáy màn hình sau khi cuộn qua hero (tuỳ chọn, phải đo xem có che nội dung không).
- **Lighthouse mobile:** Performance ≥ 90, Accessibility ≥ 95, Best practices ≥ 95, SEO = 100.

## 7. Các phase

| Phase | Việc | Ước lượng | Cổng |
|---|---|---|---|
| **L0 — nền tảng** | Render lai và `routeRules`; dời dashboard sang `/dashboard` cùng mọi chỗ ở §0; cookie gợi ý và chuyển hướng; `layouts/marketing.vue`; `utils/plans.ts` dùng chung; `useSeoMeta` gốc; sitemap và robots; `noindex` cho app | 1,5 ngày | `curl /` thấy nội dung; toàn bộ E2E của app vẫn qua; đăng nhập (email, OAuth, 2FA) đưa về `/dashboard` |
| **L1 — khung** | S1 Header, S2 Hero (có hoạt cảnh sản phẩm), S13, S14; dark mode; trợ năng cơ bản | 1,5 ngày | Lighthouse mobile ≥ 90 cho khung |
| **L2 — nội dung** | S3–S8 | 2 ngày | Duyệt nội dung với bạn (đúng sự thật, đúng giọng) |
| **L3 — chuyển đổi** | S9, S10, S12 (có JSON-LD); trang `/pricing` | 1 ngày | Giá khớp `PLAN_CONFIG` (có test) |
| **L4 — pháp lý và hoàn thiện** | `/privacy`, `/terms` (nội dung do bạn cung cấp hoặc duyệt); ảnh OG; template từ catalog; endpoint công khai nếu chọn | 1 ngày | Rich Results Test đạt |
| **L5 — kiểm thử** | Playwright chụp ở 7 độ rộng; quét axe; Lighthouse CI; kiểm link hỏng; kiểm chia sẻ (Facebook Sharing Debugger, X card) | 1 ngày | Đạt mọi ngưỡng ở §4–§6 |

Tổng: **khoảng 8 ngày**. L0 làm trước vì đụng tới định tuyến và cách render của cả app. Sau L0, mỗi phase làm xong thì commit, kèm ảnh chụp giao diện để bạn duyệt.

## 8. Kiểm thử

- **Render:**
  - build production, rồi `curl` từng trang marketing: có H1, thẻ meta, JSON-LD;
  - mỗi trang app trả về `noindex`.
- **App không bị ảnh hưởng:** toàn bộ E2E và test frontend hiện có. Thử bằng tay:
  - đăng nhập email, OAuth, 2FA, đăng ký, link mời → đều về `/dashboard`;
  - bấm thông báo đẩy;
  - mở PWA đã cài.
- **Hiển thị:** Playwright chụp ảnh ở 7 độ rộng, cả sáng và tối.
- **Chất lượng:** Lighthouse CI (mobile, desktop); axe (0 lỗi nghiêm trọng).
- **Nội dung:** test đối chiếu giá trên landing với `PLAN_CONFIG`; kiểm link hỏng.

## 9. Ảnh hưởng dây chuyền

| Thay đổi | Ảnh hưởng | Cách giữ an toàn |
|---|---|---|
| `ssr: true` + `routeRules` | Plugin và composable chạy trên server lúc prerender | Chặn mã chỉ chạy trên trình duyệt; build và chạy E2E đầy đủ |
| `/` → `/dashboard` | Bookmark, link trong email, thông báo đẩy, PWA, chuyển hướng sau OAuth | Sửa đủ danh sách ở §0; chuyển hướng phía client cho người đã đăng nhập |
| Cookie gợi ý | Chỉ là gợi ý, không chứa bí mật | Không bao giờ dùng để cấp quyền |
| Thêm module (`@nuxt/image`, sitemap, og-image, i18n) | Kích thước bundle, CSP | Đo bundle của `/`; tự host mọi tài nguyên |
| Analytics | Quyền riêng tư, CSP | Chọn công cụ ở §10.8; có banner đồng ý nếu cần |

## 10. Cần bạn quyết định

1. **URL:** landing ở `/`, dashboard ở `/dashboard` *(đề xuất)*? Hay giữ dashboard ở `/` và đặt landing ở `/home` (SEO kém hơn, vì trang gốc của domain là trang mạnh nhất)?
2. **Ngôn ngữ:** chỉ tiếng Anh *(đề xuất cho bản đầu, khớp với app)*, hay tiếng Anh và tiếng Việt ngay từ đầu?
3. **Hình ảnh:** ảnh chụp sản phẩm thật, tôi chụp từ dev stack với dữ liệu mẫu, *(đề xuất)*? Hay bạn có designer hoặc bộ nhận diện riêng (logo, màu, minh hoạ)? Hiện logo là icon `bot` của Lucide trên nền màu primary.
4. **Agent mẫu và template:** chụp catalog lúc build *(đề xuất, không mở API mới)*, hay thêm endpoint công khai `GET /public/featured` (chỉ tên, mô tả, tool, điểm đánh giá; không bao giờ có prompt)?
5. **Đánh giá và logo khách hàng:** bạn có cái nào thật không? Nếu không, bỏ S11 *(đề xuất)*.
6. **Privacy và Terms:** bạn cung cấp nội dung, hay tôi soạn bản nháp để bạn hoặc luật sư duyệt? Stripe và Google OAuth đều yêu cầu có hai trang này.
7. **Domain production** dùng cho canonical, sitemap và ảnh OG (ví dụ `agentforge.io`?).
8. **Analytics:** Plausible hoặc Umami (tôn trọng quyền riêng tư, không cần banner cookie) *(đề xuất)*, hay GA4 (cần banner đồng ý)?
9. **Tiêu đề hero và giọng văn:** duyệt bản nháp ở §1, hoặc gửi thông điệp bạn muốn.


## 11. Quyết định (2026-10-19) và đề xuất

| # | Quyết định |
|---|---|
| 1 | Landing ở `/`, dashboard ở `/dashboard` |
| 2 | **Chỉ tiếng Anh, luôn luôn.** Không dùng i18n; mọi chữ trên landing và các trang pháp lý viết bằng tiếng Anh |
| 3 | Chưa có designer: tôi tự làm hình (§11.3) |
| 4 | Template chụp từ catalog lúc build, không mở API mới |
| 5 | **Không dùng đánh giá giả** (§11.5) |
| 6 | Tôi soạn nháp Privacy và Terms (§11.6) |
| 7 | Cần domain rẻ: xem §11.7. Có vấn đề về tên thương hiệu |
| 8 | **GA4**, gắn sau. L4 làm sẵn banner xin đồng ý cookie (Consent Mode v2) và chỗ để gắn mã |
| 9 | Chưa rõ: tôi đề xuất 3 phương án (§11.9) |

### 11.3 Hình ảnh khi không có designer

- **Hero:** hoạt cảnh dựng bằng HTML/CSS theo đúng giao diện app (không phải ảnh): một run chạy từng bước, rồi một yêu cầu duyệt bật lên và được duyệt. Sắc nét ở mọi độ phân giải, tự đổi theo sáng/tối, nhẹ hơn ảnh và video.
- **Ảnh sản phẩm** (S6, S7): **chụp màn hình thật** của app bằng Playwright:
  - tài khoản **demo riêng** được tạo bằng chính trang đăng ký, không dùng tài khoản chính của bạn để ảnh không lộ dữ liệu riêng;
  - nạp dữ liệu mẫu bằng script: vài agent, run, yêu cầu duyệt, eval, tổ chức "Acme Inc" với 4 thành viên;
  - chụp ở độ phân giải 2× (retina), cả sáng và tối, desktop và mobile;
  - đặt ảnh vào khung trình duyệt hoặc khung điện thoại dựng bằng CSS, nén sang AVIF/WebP.
- **Logo:** giữ icon hiện tại (biểu tượng robot trong ô màu primary) cho bản đầu. Có thể làm logo riêng sau khi chốt tên (§11.7).
- **Minh hoạ:** dùng icon Lucide và hình nền dạng lưới hoặc gradient mờ; không dùng ảnh stock.
- **Cần bạn cho phép:** tạo tài khoản demo và nạp dữ liệu mẫu vào DB dev.

### 11.5 Không dùng đánh giá giả

- **Pháp lý:** ở Mỹ, quy định của FTC (16 CFR Part 465, có hiệu lực từ tháng 10/2024) cấm đánh giá và lời chứng thực giả, kể cả do AI viết hay gán cho người không có thật; vi phạm có thể bị phạt khoảng 52.000 USD mỗi lần. Luật Việt Nam về quảng cáo và bảo vệ người tiêu dùng cũng cấm thông tin sai lệch.
- **Uy tín:** developer rất nhanh nhận ra lời khen giả (ảnh stock, tên chung chung). Một lần bị phát hiện là mất niềm tin vào cả sản phẩm.
- **Thay vào đó:**
  1. **bỏ S11** cho bản đầu;
  2. trình bày use case là **"Example: …"**, ghi rõ là ví dụ minh hoạ, kèm chi phí ước tính thật;
  3. dùng số liệu thật của sản phẩm (17 built-in tools, 3 nhà cung cấp model, MCP/A2A);
  4. thêm một đoạn ngắn **"Why we built this"**, giọng thật của người làm;
  5. sau khi deploy, mở **beta / early access**: xin phép người dùng thật cho trích lời, lúc đó mới thêm S11.

### 11.6 Privacy Policy và Terms of Service

**Privacy Policy** cho người dùng biết app thu thập dữ liệu cá nhân gì, dùng để làm gì, gửi cho ai, giữ bao lâu, họ có quyền gì. Đây là yêu cầu bắt buộc của:
- Google (đăng nhập bằng Google);
- Stripe;
- GA4;
- Luật Bảo vệ dữ liệu cá nhân của Việt Nam (Luật 91/2025/QH15, hiệu lực 01/01/2026, áp dụng cả khi xử lý dữ liệu của công dân Việt Nam từ nước ngoài);
- GDPR (nếu có người dùng ở EU).

Bản nháp sẽ có:
1. ai là bên quản lý dữ liệu và cách liên hệ;
2. dữ liệu thu thập: tài khoản (email, tên, ảnh), hồ sơ OAuth, thanh toán (do Stripe xử lý, app không lưu số thẻ), nội dung người dùng đưa vào (prompt, tài liệu KB, file, tin nhắn chat), dữ liệu sử dụng (run, credit), dữ liệu kỹ thuật (IP, nhật ký);
3. mục đích sử dụng;
4. **bên thứ ba nhận dữ liệu:** nhà cung cấp model (Anthropic, OpenAI, Google), Stripe, Resend (email), dịch vụ hosting, GA4; kể cả dịch vụ quan sát nếu người dùng tự bật (Langfuse…);
5. memory của agent (nhớ thông tin theo từng người) và cách xoá;
6. cookie: phiên đăng nhập, cookie gợi ý, GA4 (cần người dùng đồng ý);
7. thời gian lưu giữ, xoá tài khoản (app đã có tính năng này);
8. quyền của người dùng (xem, sửa, xoá, rút lại đồng ý);
9. bảo mật;
10. trẻ em;
11. chuyển dữ liệu ra nước ngoài;
12. thay đổi chính sách.

**Terms of Service** là các quy tắc khi dùng dịch vụ. Bản nháp sẽ có:
1. tài khoản và độ tuổi;
2. **sử dụng được phép**: không dùng cho việc phạm pháp, spam, tấn công, thu thập dữ liệu trái phép bằng browser agent;
3. **credit và thanh toán**: gói tháng tự gia hạn, huỷ bất kỳ lúc nào; credit không hoàn lại; credit của tổ chức mất khi xoá tổ chức (đúng với cách app đang làm);
4. **kết quả của AI**: có thể sai, người dùng tự chịu trách nhiệm về hành động agent thực hiện, kể cả hành động họ đã duyệt;
5. nội dung của người dùng thuộc về người dùng; app chỉ được dùng nó để vận hành dịch vụ;
6. agent công khai trên marketplace;
7. API và giới hạn sử dụng;
8. tạm ngưng hoặc chấm dứt dịch vụ;
9. miễn trừ bảo đảm và giới hạn trách nhiệm;
10. luật áp dụng;
11. thay đổi điều khoản.

**Bạn cần cung cấp:**
- tên người hoặc pháp nhân sở hữu app;
- quốc gia và luật áp dụng;
- email liên hệ;
- có hoàn tiền không (ví dụ trong 7 ngày đầu, hay không hoàn).

Bản nháp chỉ là điểm khởi đầu, **không phải tư vấn pháp lý**. Nên nhờ luật sư xem trước khi bắt đầu thu tiền.

### 11.7 Domain và tên thương hiệu

**Vấn đề:** whois ngày 2026-10-19 cho thấy các domain sau **đều đã có chủ**:
- `agentforge` với đuôi `.com`, `.ai`, `.io`, `.dev` (trỏ về Vercel), `.app` (GoDaddy), `.cloud`, `.sh`;
- các biến thể `getagentforge.com`, `useagentforge.com`, `tryagentforge.com`, `agentforgehq.com`, `agentforgeapp.com`, `agentforgeai.com`, `agentforgelabs.com`.

Nhiều dự án khác đang dùng chung tên này, và tên rất gần **"Agentforce" của Salesforce**. Hệ quả:
- khó lên top Google khi người ta tìm đúng tên app;
- dễ bị nhầm thương hiệu;
- có rủi ro bị khiếu nại nhãn hiệu khi bắt đầu thu tiền.

**Đề xuất:**
1. **Đổi tên trước khi mua domain và launch** *(khuyên làm)*. Đổi lúc chưa có người dùng thì gần như không tốn gì; đổi sau khi launch thì tốn kém hơn nhiều. Tôi sẽ đưa 8–10 tên đi kèm domain .com **đã kiểm tra là còn trống**, để bạn chọn.
2. Nếu vẫn giữ "AgentForge", chọn một domain ghép còn trống (tôi sẽ tìm) và chấp nhận các hạn chế ở trên.

**Nơi mua, giá tham khảo** (cần xem lại giá trên trang của nhà đăng ký trước khi mua):
- **Cloudflare Registrar**: `.com` khoảng **10,5 USD/năm**, giá gia hạn không tăng, có ẩn thông tin whois miễn phí; bắt buộc dùng DNS của Cloudflare (miễn phí, và vốn nên dùng);
- **Porkbun**: `.com` khoảng **11 USD/năm**.

Nên chọn **`.com`**. Tránh các đuôi rẻ năm đầu (`.xyz`, `.online`…): giá gia hạn cao, và uy tín đuôi thấp nên email dễ vào spam. `.ai` và `.io` thì đắt (40–80 USD/năm).

### 11.9 Tiêu đề hero và giọng văn

**Giọng văn:** rõ ràng, cụ thể, tự tin nhưng không phóng đại. Nói với developer như một đồng nghiệp: ít tính từ, nhiều việc cụ thể. Không viết "revolutionary", "10x", hay những cam kết không đo được.

**3 phương án:**

| | Tiêu đề (H1) | Câu phụ | Nhấn vào |
|---|---|---|---|
| **A** *(đề xuất)* | **AI agents you can trust in production** | Build agents with tools, knowledge and memory, run them on schedules, webhooks or your website — and approve anything risky from your phone. | Tin cậy, kiểm soát: điểm khác biệt rõ nhất |
| B | **From prompt to production agent in minutes** | Pick a template, connect your tools and data, ship it as a widget, webhook or API. Evals tell you when it gets better — or worse. | Tốc độ, đủ trọn vòng |
| C | **Your team's AI agents, under control** | Shared agents with roles and budgets, human approval for sensitive actions, and a full trace of every run. | Team, quản trị |

Tôi đề xuất **A**: đúng với điểm mạnh thật của app (duyệt thao tác, guardrails, evals, phân quyền), và nhắm vào nỗi lo lớn nhất khi đưa agent vào dùng thật.


### 11.10 Tên mới: danh sách rút gọn (domain `.com` còn trống theo whois Verisign, 2026-10-19)

Quyết định: **đổi tên** trước khi launch; tiêu đề hero **A**; tạo tài khoản demo và nạp dữ liệu mẫu: **được phép**; trang pháp lý: **làm sau**.

Đã kiểm khoảng 110 tên. Gần như mọi tên ngắn ghép từ một từ tiếng Anh thường đều đã có chủ; các tên có dấu gạch ngang đã bị loại.

| # | Tên | Domain | Ý nghĩa | Ghi chú |
|---|---|---|---|---|
| 1 | **Heedpilot** *(đề xuất)* | heedpilot.com | *heed* = chú ý, để tâm + *pilot* = lái: agent tự lái, còn bạn vẫn để mắt tới | Khớp thông điệp A; dễ đọc, dễ đánh vần; tìm trên web không thấy sản phẩm trùng tên |
| 2 | **Keeltrail** | keeltrail.com | *keel* (sống thuyền: ổn định) + *trail* (dấu vết kiểm toán) | Tìm trên web không thấy trùng |
| 3 | **Overseerly** | overseerly.com | người giám sát | Tìm trên web không thấy trùng; hơi dài |
| 4 | Agentheed | agentheed.com | agent + chú ý | Có chữ "agent", rõ đang làm gì |
| 5 | Pilotheed | pilotheed.com | lái + chú ý | |
| 6 | Agentbosun | agentbosun.com | *bosun*: người quản đội thuỷ thủ trên tàu | Hình ảnh hay, nhưng ít người biết từ này |
| 7 | Overseeo | overseeo.com | giám sát (tên tự tạo) | Ngắn, dễ nhớ |
| 8 | Bosunwise | bosunwise.com | | |
| 9 | Agenttend | agenttend.com | trông coi agent | Hai chữ *t* đi liền nhau, dễ gõ sai |
| 10 | Vantro AI | vantroai.com | tên tự tạo | Không gợi nghĩa gì |

**Trước khi mua:**
1. Kiểm lại domain ngay tại trang nhà đăng ký, vì domain có thể bị người khác mua bất cứ lúc nào.
2. Tra nhãn hiệu trên **USPTO** (tmsearch.uspto.gov), **WIPO Global Brand Database** và **IP Việt Nam** (nhóm 9 và 42 cho phần mềm).
3. Kiểm tên tài khoản trên GitHub, X và LinkedIn.

**Đổi tên trong code** là một phase riêng (R0), chỉ làm sau khi chốt tên: logo, `<title>`, manifest, email, tài liệu, chữ trong app. Không đổi tên package hay tên repo nếu không cần thiết.


## 12. Tiến độ

### L0 — nền tảng: xong (2026-10-19)

- **Render lai:** `ssr: true` + `routeRules`. `/`, `/terms`, `/privacy` được dựng sẵn thành HTML lúc build; mọi trang khác `ssr: false`, như trước.
  - Lỗi gặp khi làm: quy tắc `'/**': { ssr: false }` cũng khớp với `/`, nên `/` ra HTML rỗng. Cách sửa: ghi lại `ssr: true` ở từng trang công khai.
- **Dashboard dời sang `/dashboard`:**
  - đổi 15 chỗ (đăng nhập ×3, đăng ký, OAuth, xác minh email, lời mời, sidebar ×2, "Back to App" của trang admin, middleware admin ×2, thông báo đẩy ×2, `start_url` của PWA);
  - giữ `id` của PWA là `/`, để app đã cài không bị coi là app khác;
  - trang lỗi vẫn trỏ về `/`.
- **Cookie gợi ý `af_session`:**
  - `utils/sessionHint.ts` và plugin `session-hint.client.ts` theo dõi token (đủ cả 9 chỗ ghi token);
  - middleware `auth` xoá cookie khi phiên hết hạn thật;
  - script trong `<head>` của `/` chuyển người đã đăng nhập sang `/dashboard`.
- **Layout `marketing`:**
  - header dính trên cùng, menu mobile, link "Skip to content", footer;
  - trang `/` ở dạng khung: hero A và các vùng S5/S6/S10;
  - `/terms`, `/privacy` là trang tạm, `noindex`.
- **SEO:**
  - `useSeoMeta`, `canonical`, OG/Twitter, JSON-LD `SoftwareApplication` với giá lấy từ `utils/plans.ts`;
  - `robots.txt` và `sitemap.xml` là route của server, dùng `NUXT_PUBLIC_SITE_URL`;
  - `noindex`: thẻ meta mặc định trong `app.vue` cộng header `X-Robots-Tag` cho cả app.
- **`utils/plans.ts`:** nguồn giá dùng chung cho billing và landing. Sửa luôn lỗi có sẵn: gói Free ghi "Org roles (Owner/Admin/**Editor**/Viewer)", trong khi vai trò Editor đã bị bỏ từ ORG O1.
- **Lỗi có sẵn đã sửa:** link "Terms of Service" ở trang đăng nhập và đăng ký trỏ về `/`.

**Đã kiểm:**
- build production đạt; `curl` thấy nội dung, header và các file tĩnh đều đúng;
- Playwright: landing không có lỗi console hay hydrate; ở 390px không cuộn ngang; menu mobile đóng/mở được; có cookie gợi ý thì chuyển sang `/dashboard`;
- typecheck: 0 lỗi; lint: sạch trên các file đã sửa.

**Chưa kiểm được (stack dev đang tắt):**
- đăng nhập bằng email, OAuth, 2FA, đăng ký, link mời → `/dashboard`;
- thông báo đẩy; mở PWA đã cài;
- cookie gợi ý được đặt khi đăng nhập và xoá khi đăng xuất.

**Ghi chú cho L5:**
- Trang dựng sẵn được phục vụ dạng tĩnh nên **không có header CSP**. Landing không chứa nội dung do người dùng nhập, nhưng nên thêm CSP bằng hash.
- Nhãn "16 built-in tools" trong bảng giá cần đối chiếu với DB (registry có 20 loại tool); landing không ghi con số này.


### R0 — đổi tên sang Heedpilot: xong (2026-10-19, `0676fe7`)

- **App:** tên hiện ở tiêu đề trang, ảnh chia sẻ, logo, app cài trên điện thoại, thông báo đẩy, footer và các đoạn chữ. Tên được gom vào một hằng số: `utils/brand.ts`.
- **API:**
  - tiêu đề API và trang docs;
  - email: tiêu đề, nội dung, người gửi `noreply@heedpilot.com` (phải xác minh domain với Resend khi mua domain);
  - tên app trong ứng dụng 2FA; tên hiển thị của MCP/A2A; widget;
  - trang chặn của trình duyệt agent;
  - User-Agent khi agent đọc web (trước đây ghi `agentforge.dev`, domain của người khác).
- **Giữ nguyên, có chủ đích:**
  - `info` của khoá mã hoá token (đổi là không giải mã được token đã cấp);
  - tên thuộc tính trace `agentforge.*`; URI MCP `ui://agentforge/...`;
  - header webhook `X-AgentForge-*`, tiền tố key `af_`, tên app Celery, tên service ở `/health`, tên repo và tên container.
  - Header webhook là hợp đồng API: nên quyết định đổi hay không **trước khi launch**.

### L1 — khung landing: xong (2026-10-19)

- **Hero A, hai cột:**
  - **hoạt cảnh** `components/landing/HeroDemo.vue`: một run chạy các bước, chờ duyệt (có khung điện thoại bật thông báo), được duyệt, rồi hoàn tất, sau đó lặp lại;
  - làm bằng HTML/CSS, tự đổi theo sáng/tối; với người tắt hiệu ứng chuyển động thì hiện ngay trạng thái cuối;
  - tên trong hoạt cảnh là ví dụ, chỉ dùng tool có thật (`web_search`, `database_query`, `email_send`).
- **Header:** trong suốt ở đầu trang, có nền khi cuộn; nút sáng/tối; menu mobile với vùng bấm ≥ 44px.
- **Footer:** 3 cột (Product, Account, Legal), gập thành accordion trên mobile.
- **S13:** dải kêu gọi cuối trang.
- **Tương phản:** trong các trang marketing, màu primary đậm hơn một nấc (600 ở chế độ sáng) để chữ trắng đạt WCAG AA; app giữ màu của nó.
- **Hiệu năng:** file tĩnh được nén sẵn lúc build (`nitro.compressPublicAssets`, brotli và gzip).
  - Trước: Performance mobile 62, LCP 7,9 s. Sau: 97, LCP 2,4 s.
  - JS của trang còn khoảng 160 KB gzip, trên ngân sách 100 KB đặt ra ở §4, nhưng Lighthouse vẫn 97. Phần lớn là JS dùng chung của app (Nuxt UI, icon); để tối ưu thêm ở L5.

**Lighthouse** (bản build production):

| | Performance | Accessibility | Best practices | SEO | LCP | CLS |
|---|---|---|---|---|---|---|
| Mobile | 97 | 100 | 100 | 100 | 2,4 s | 0 |
| Desktop | 100 | 100 | 100 | 100 | 0,6 s | 0,011 |

**Đã kiểm thêm trên trình duyệt** (stack dev, tài khoản demo `demo@example.com`): đăng ký → `/dashboard` (cookie gợi ý được đặt) → mở `/` thì chuyển sang `/dashboard` → đăng xuất (cookie bị xoá) → mở `/` thì thấy landing → đăng nhập → `/dashboard`. Không có lỗi trang.

**Chưa thử thật:** OAuth Google/GitHub và 2FA (dùng cùng đoạn code chuyển hướng).

### L2 — các section nội dung: xong (2026-10-19)

- **Lời văn ở một chỗ:** `app/utils/landing.ts`. Mỗi câu là việc app làm được hôm nay (đã đối chiếu với code); không có lời chứng thực, chứng nhận hay con số không chứng minh được.
- **S3 Works with:** biểu tượng Claude, OpenAI, Gemini, MCP, Slack, GitHub, Google Sheets, OpenTelemetry (đều là tích hợp có thật).
- **S4 Problems:** ba vấn đề và cách giải quyết (duyệt bởi người, evals, đội nhóm).
- **S5 Features:** lưới bento 9 ô; ba ô rộng trên desktop.
- **S6 How it works:** Build → Connect → Run & watch.
- **S7 Deep dives:** Trust, Quality, Teams, Ship. Mỗi phần có một hình minh hoạ bằng HTML/CSS (`components/landing/visual/*`): `role="img"` và `aria-label`, tự đổi theo sáng/tối.
  - Đoạn code trong hình Ship dùng endpoint thật: `…/widget/embed.js` và `POST /api/v1/webhooks/…/trigger`.
- **S8 Use cases:** 6 trong 13 template của catalog (bản chụp ngày 2026-10-19), mỗi template ghi tool nó dùng; nút "Start from a template" dẫn tới đăng ký.
- Nav và footer có thêm mục **Templates** (`/#use-cases`).
- **Tương phản:** nhãn và chữ màu vàng cam (cảnh báo) trong hình Trust và hoạt cảnh hero ban đầu không đạt 4,5:1. Đã đổi sang tông đậm hơn (amber-800 trên nền amber-100, amber-300 ở chế độ tối). Accessibility từ 96 lên 100; axe không còn lỗi tương phản, kể cả lúc hero đang chờ duyệt.

**Lighthouse** (bản build production, mobile chạy 3 lần):

| | Performance | Accessibility | Best practices | SEO | LCP |
|---|---|---|---|---|---|
| Mobile | 96 / 96 / 96 | 100 | 100 | 100 | 2,5–2,6 s |
| Desktop | 100 | 100 | 100 | 100 | 0,6 s |

- Trang dài gấp mấy lần L1, nên LCP mobile nhích từ 2,4 lên 2,5–2,6 s (ngưỡng "tốt" là 2,5 s, đo ở mạng 4G giả lập chậm). Để giảm thêm ở L5: CSS chặn render và ngân sách JS.
- Không có lỗi hydration, không tràn ngang ở 1440, 768 và 390 px, cả sáng lẫn tối.

### L3 — chuyển đổi: xong (2026-10-20)

- **S9 Security:** 8 điều app làm thật: mã hoá AES-256-GCM, 2FA và đăng xuất mọi thiết bị, guardrail dữ liệu cá nhân, duyệt trước hành động rủi ro, vai trò và mức chia sẻ, audit log, chặn địa chỉ mạng nội bộ, giới hạn mỗi run. Không ghi chứng chỉ nào.
- **S10 Pricing:** ba thẻ lấy từ `utils/plans.ts`. Thẻ Pro được nhấn mạnh với nhãn "Recommended" (không ghi "Most popular" vì chưa có khách); trên mobile thẻ Pro lên đầu. Có giải thích credit và BYOK, và link "Compare all plans".
- **S12 FAQ:** 8 câu, dùng `<details>` nên câu trả lời nằm sẵn trong HTML, có JSON-LD `FAQPage`.
- **Trang `/pricing`** (prerender, có trong sitemap, robots cho phép):
  - thẻ giá, bảng credit theo model, gói mua thêm credit;
  - bảng so sánh đầy đủ, gập theo nhóm, có header bảng cho trình đọc màn hình;
  - FAQ về giá, JSON-LD `BreadcrumbList` và `FAQPage`.
- **Nav và footer:** mục "Pricing" trỏ tới `/pricing`.
- **Một nguồn cho con số:** `frontend/app/utils/plan-limits.json` (credit, số run chạy song song, ảnh, knowledge base, độ sâu research, gói credit).
  - `backend/tests/test_pricing_sync.py` so từng con số với hằng số backend thực thi nó (`PLAN_CONFIG`, mặc định `User.credits`, `TIER_CONCURRENT_LIMITS`, `TIER_IMAGE_LIMITS`, `KB_TIER_LIMITS`, `RESEARCH_DEPTHS_*`, `IMAGE_GEN_DAILY_LIMIT_*`, `CREDIT_PACKS`, `RUNS_PER_MINUTE`).
  - Đã thử cố ý làm sai 3 con số: test bắt được cả 3.
  - Giá đô la nằm ở Stripe, backend không có nên không test được.
  - Bảng so sánh trong trang Billing của app giờ dùng chung `COMPARE`.

**Sửa các lời hứa sai về gói** (trước đây hiện cả trong trang Billing của app):
- Free ghi "≈ 50 Sonnet runs", nhưng Free chỉ dùng được model nhanh (`select_model`) → "≈ 150 runs on a fast model". Danh sách model của Free có thêm Claude Haiku 4.5 và GPT-5.4 Nano.
- "Priority queue" (Pro) và "Dedicated workers" (Business): không có trong code (mọi run chung một hàng đợi `agent_runs`) → bỏ.
- "Community / Email / Priority support (SLA)": chưa có kênh hỗ trợ hay SLA nào → bỏ.
- Evals và Audit log bị ghi là chỉ có ở gói trả phí, nhưng code không chặn theo gói → đưa vào Free.
- Opus 5.5 và GPT-5.1 bị ghi là chỉ có ở Business, nhưng code cho Pro chọn mọi model → Pro ✓. Khác biệt thật của Business: auto routing gửi việc khó cho model mạnh nhất.
- "16 built-in tools" → "20+" (registry có 21).
- Thêm các dòng có thật: độ sâu Deep Research, giới hạn knowledge base theo gói.
- Số được in cố định theo `en-US`, để trang prerender và trình duyệt (ví dụ locale vi-VN) không lệch nhau khi hydrate.

**Tương phản (sửa luôn lỗi còn sót từ L1, L2):**
- Ở chế độ tối, chữ trắng trên nền primary-400 chỉ đạt 2,6:1. Các chỗ chữ trắng trên nền primary (dải CTA cuối trang, nút Approve ở hero, số bước trong How it works, nhãn Recommended, link skip) giờ dùng primary-600 cố định.
- Chữ trên nền gradient (axe không tự đo được) được đo bằng pixel tối nhất phía sau chữ. Đã sửa:
  - hiệu ứng sáng của CTA 0,22 → 0,12, chữ phụ của CTA thành trắng đặc;
  - pill "Human approval built in" có nền riêng (đường lưới của hero làm tụt xuống 4,05:1);
  - dòng `email_send` ở hero đổi sang `text-toned`.
- Dải template vuốt ngang trên mobile giờ focus được bằng bàn phím.
- Kết quả: axe sạch (WCAG 2.2 AA và best-practice) trên `/` và `/pricing`, sáng và tối, 1440/390 px.

**Lighthouse** (bản build production, mobile chạy 3 lần):

| | Performance | Accessibility | Best practices | SEO | LCP |
|---|---|---|---|---|---|
| `/` mobile | 95 / 95 / 95 | 100 | 100 | 100 | 2,6–2,7 s |
| `/` desktop | 100 | 100 | 100 | 100 | 0,6 s |
| `/pricing` mobile | 98 / 98 / 98 | 100 | 100 | 100 | 2,3 s |
| `/pricing` desktop | 100 | 100 | 100 | 100 | 0,5 s |

- Không có lỗi hydration, không tràn ngang ở 1440, 768 và 390 px.
- Trang Billing trong app (tài khoản demo) hiện đúng nội dung mới. Lỗi 404 duy nhất là `/orgs/current`, có từ trước (tài khoản không thuộc tổ chức nào).

**Chờ người dùng quyết:**
- Opus có nên chỉ dành cho Business không (hiện code cho Pro dùng).
- Có hỗ trợ qua email hay SLA không (cần kênh liên hệ).
- Câu "Bought credits don’t expire" phải khớp với Terms ở L4.
- Nếu bật tracing ra bên thứ ba (LangSmith hay Langfuse) ở production, trang Privacy phải liệt kê.

### L4 — pháp lý và hoàn thiện: xong phần code (2026-10-20)

- **Privacy Policy và Terms of Service:** bản nháp tiếng Anh, viết theo đúng cách app hoạt động.
  - Đối chiếu với code: dịch vụ nhận dữ liệu (`config.py`), thời gian lưu (audit log 180 ngày, memory 30 hoặc 180 ngày, khách của widget 90 ngày), xoá tài khoản, cookie, cách tính credit trong `billing.py`.
  - 7 thông tin chỉ chủ sở hữu điền được nằm trong `frontend/app/utils/legal.ts`: pháp nhân, địa chỉ, quốc gia, luật áp dụng, email, chính sách hoàn tiền, ngày hiệu lực.
  - Chưa điền thì trang hiện `[placeholder]` tô vàng và thông báo "Draft", và giữ `noindex`.
  - Điền xong: bỏ `noindex` trong `routeRules`, thêm hai trang vào sitemap và robots.
  - Không phải tư vấn pháp lý: nên nhờ luật sư xem trước khi thu tiền.
- **GA4 với Consent Mode v2 (basic):**
  - Không tải gì của Google trước khi người xem bấm Accept; nút Accept và Reject dễ bấm như nhau.
  - Chỉ đo các trang công khai (`/`, `/pricing`, trang pháp lý, đăng nhập, đăng ký), không đo trong app.
  - Rút lại đồng ý bằng "Cookie settings" ở footer: gửi consent denied và xoá cookie `_ga`.
  - CSP chỉ cho phép domain của Google khi có GA id.
  - Tắt hoàn toàn khi `NUXT_PUBLIC_GA_ID` rỗng: không banner, không link, không request.
  - Khi gắn GA4: tắt Enhanced measurement → "Page changes based on browser history events"; page view do app gửi.
  - Code: `utils/analytics.ts`, `plugins/analytics.client.ts`, `composables/useConsent.ts`, `components/ConsentBanner.vue`.
- **Ảnh OG** 1200×630 cho `/` và `/pricing` (`public/og/`):
  - vẽ bằng `frontend/scripts/make_og_images.py` (HTML qua Playwright), chạy lại khi đổi chữ;
  - có `og:image` kèm kích thước và alt, và `twitter:image`.
- **JSON-LD `Organization`** trên `/`.
- **Lỗi triển khai có từ L0, đã sửa:** trang prerender ghi cứng `siteUrl` lúc build, nhưng Dockerfile build không có biến này, nên production sẽ có canonical, sitemap và ảnh OG trỏ về `localhost:3000`.
  - Giờ `NUXT_PUBLIC_SITE_URL` và `NUXT_PUBLIC_GA_ID` là build arg, truyền vào cả lúc build lẫn lúc chạy.
  - `NUXT_PUBLIC_SITE_URL` mặc định lấy `FRONTEND_URL`; build production sẽ cảnh báo nếu thiếu.
- **Kiểm tra:**
  - Build có GA id thử: không gọi Google trước khi chọn; Reject thì không tải; Accept thì tải; page view chỉ cho `/` và `/pricing`; trang app không tải gì; rút đồng ý thì xoá `_ga`; CSP ở `/login` không báo lỗi.
  - Build mặc định: axe sạch trên `/`, `/privacy`, `/terms`, sáng và tối, ở 1440 px và 390 px.
  - Lighthouse mobile: `/` đạt 95/100/100/100. `/privacy` đạt SEO 66 vì cố ý để `noindex` khi còn là bản nháp.
- **Chưa làm được:** Rich Results Test cần URL công khai; chạy sau khi deploy. JSON-LD đã được parse và kiểm tra cấu trúc.

### L5 — kiểm thử và hoàn thiện: xong (2026-10-20)

**Lỗi triển khai nghiêm trọng, có từ L0, đã sửa:**
- Mỗi trang prerender mang theo toàn bộ cấu hình công khai lúc build, kể cả `apiBase`. Dockerfile build không truyền `NUXT_PUBLIC_API_BASE`, nên trang chủ trên production sẽ chứa `http://localhost:8000/api/v1`.
- Hậu quả: người vào từ landing rồi bấm "Sign in" (chuyển trang không tải lại) sẽ gọi API sai và không đăng nhập được.
- Giờ mọi biến `NUXT_PUBLIC_*` (API, CDN, địa chỉ site, GA) đều là build arg, giống hệt lúc chạy (`frontend/Dockerfile`, `docker-compose.prod.yml`). Build production cảnh báo khi thiếu.

**CSP cho trang prerender** (trước đây không có):
- Lúc tạo trang, `withMetaCsp` (`server/utils/cspPolicy.ts`) băm (sha256) các script inline và ghi policy vào `<meta>` đầu `<head>`.
- Policy này **giống hệt** của app (cùng hàm `buildCsp`), vì người dùng đi tiếp từ landing vào app mà không tải lại trang.
- `frame-ancestors` và `X-Frame-Options` gửi bằng header (`routeRules`).
- Đã thử hành trình landing → Sign in → Sign up không tải lại, ở 1440 px và 390 px: meta CSP của landing vẫn còn hiệu lực, **0 vi phạm**, không lỗi.
- Tài liệu: `docs/features/frontend-csp.md`.

**LCP mobile:**
- Phần tử LCP là đoạn mô tả ở hero (chữ có sẵn trong HTML). Khi chặn hết JS, LCP còn 1,9 s: tức là 150 KB JS tranh băng thông với CSS.
- JS chủ yếu là framework (Vue, router, Nuxt, Nuxt UI); `h3` do chính Nuxt kéo vào. Giảm xuống 100 KB thì phải mổ framework, không đáng.
- Thay vào đó, trên trang prerender, script và modulepreload có `fetchpriority="low"` (`server/utils/prerenderHtml.ts`).
- Đo trên trình duyệt thật (4G chậm, CPU chậm 4×, trung vị 4 lần): LCP **805 → 690 ms**; trang chạy được JS muộn hơn khoảng 160 ms.
- Lighthouse (mô phỏng) không mô hình được độ ưu tiên này nên vẫn ra 2,6–2,7 s.

**Script kiểm tra** `frontend/scripts/check_public_pages.py`, chạy trên bản build đang chạy:
- 7 độ rộng, sáng và tối: không cuộn ngang, không lỗi console hay hydration, không vi phạm CSP;
- axe (WCAG 2.2 AA và best practice);
- SEO: một h1, độ dài title và description, canonical tuyệt đối, og:image tải được, JSON-LD parse được;
- link nội bộ và `#anchor` tồn tại; robots.txt và sitemap khớp với `noindex`.
- Kết quả: **all checks passed**.

**Trang đăng nhập / đăng ký / quên mật khẩu:**
- Lời văn khớp với landing; bỏ "Enterprise-grade security", "Lightning-fast" và "visual platform".
- Logo dẫn về `/`; bỏ dấu cách thừa trước dấu chấm sau link; "Login" đổi thành "Sign in".
- Tương phản: link và nút primary ở chế độ sáng chỉ đạt 3,5–3,8:1; giờ dùng class chung `primary-aa` (blue-600) như landing; chữ footer trên mobile chuyển sang `text-muted`.
- axe sạch trên cả 3 trang, sáng và tối, ở 320 / 390 / 1440 px.

**Lỗi do tôi gây ra ở L3, đã sửa** (`bf27afa`):
- `utils/plans.ts` export `formatNumber`, trùng tên với `utils/formatters.ts`. Nuxt tự import theo tên, nên cả app hiện số đầy đủ ("1,200") thay vì gọn ("1.2K").
- Đổi tên thành `formatPlanNumber`; đã quét: không còn tên trùng trong `utils/` và `composables/`.

**Lighthouse cuối** (mobile): `/` đạt 95/100/100/100, `/pricing` đạt 99/100/100/100 (LCP 2,1 s).

**Chưa làm được:**
- Lighthouse CI và kiểm tra chia sẻ link (Facebook, X) cần URL công khai.
- Màu primary của dashboard (blue-500) cũng thiếu tương phản: đây là quyết định của bạn (PENDING_DECISIONS A11).

### Màu nền "A + B" (2026-10-20, người dùng chọn)

Tôi dựng thử 3 hướng trên trang thật (CSS chèn tạm, chụp so sánh sáng/tối): A Aurora, B Bands, C Grid + spotlight. Người dùng chọn **A + B kết hợp**:

- **Hero:** vầng sáng xanh–tím–cyan (`.landing-aurora`), kéo lên dưới header trong suốt; tiêu đề chuyển màu (`.text-gradient-brand`).
  - Mọi điểm màu của gradient đều ≥ 4,5:1.
  - Ở chế độ high contrast của Windows, tiêu đề hiện chữ thường.
- **Nhịp section:**
  - Features: nền nhạt xanh → tím; icon mỗi ô một màu.
  - Deep dives và FAQ: dải xám nhạt.
  - Templates: vầng tím ở đỉnh.
  - **Security: dải xanh đậm ở cả hai chế độ**; `SectionHeading` có thêm prop `inverted`.
  - Pricing: vầng sáng sau các thẻ.
  - CTA cuối: gradient blue-600 → violet-700.
- **Tương phản:** chữ trên nền gradient được đo bằng pixel tối nhất phía sau chữ.
  - Đoạn dẫn của Features chỉ đạt 4,43 → làm nền nhạt hơn, lên 4,55.
  - Các chỗ báo 1,0 là sai số đo (chữ xuống dòng nên khung đo chồng lên chữ khác); đo riêng thì đạt 4,74 / 6,78.
- **Kết quả:** `check_public_pages.py` đạt hết; Lighthouse mobile `/` 95/100/100/100, `/pricing` 98/100/100/100.
