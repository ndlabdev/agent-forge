# Dashboard — kế hoạch nâng cấp UI/UX

> 2026-10-26. Khảo sát `/dashboard` trên tài khoản demo (94 agent, 163 run / 30 ngày): đọc code, API, ảnh chụp sáng / tối / 390px, axe, các request khi tải trang. **Chưa sửa gì** — chờ bạn duyệt §6.

## 1. Hiện trạng

Trang `pages/dashboard.vue`, 7 thành phần trong `components/dashboard/`:

| Khối | Dữ liệu | Khoảng thời gian |
|---|---|---|
| Lời chào + credit + chuông (navbar) | `/users/me` | — |
| 4 thẻ số: Credits, Agents, Total Runs, Tier | `/users/me`, `/agents`, `/analytics/overview` | Total Runs = 30 ngày (không ghi) |
| 4 nút: New Agent, Browse Templates, Run History, Analytics | — | — |
| Activity (7 days) — biểu đồ vùng | `/analytics/overview` → 7 ngày cuối | 7 ngày |
| Run Status — vòng % thành công + đếm theo trạng thái | `/analytics/overview` | 30 ngày (không ghi) |
| Recent Runs (5) | `/runs` | — |
| Your agents (5, dùng gần nhất — AG3) | `/agents?sort=recent` | — |
| Recent Activity (chỉ khi ở tổ chức) | `/org-activities` | — |

7 request khi tải; axe **sạch** sáng / tối; 390px không tràn ngang.

## 2. Vấn đề tìm thấy

### Số liệu sai hoặc dễ hiểu sai

| # | Vấn đề | Bằng chứng |
|---|---|---|
| D1 | **Trục X của Activity hiện 0, 1 … 6** thay vì ngày (cùng lỗi đã sửa ở Monitoring) | ảnh chụp; `x-axis="date"` không có `x-formatter` |
| D2 | Ngày dạng `2026-10-25` đọc như nửa đêm UTC → ở múi giờ âm lệch về hôm trước | `formatShortDate(d.date)` |
| D3 | **Ba khoảng thời gian trộn lẫn, không ghi**: "Total Runs 163" là 30 ngày, Activity là 7 ngày, Run Status là 30 ngày | `useAnalyticsOverviewQuery({ period: 30 })` |
| D4 | **Tỉ lệ thành công 77% (125/163) tính cả run đang chạy, đang chờ, bị huỷ** vào mẫu số | `StatusOverview.vue`: `success / totalRuns` |
| D5 | Đếm **cả run eval và run làm bước** của agent nhiều bước — một run 3 bước thành 4 run; khác trang Runs (mặc định ẩn run bước) và khác tab Overview / Monitoring của agent | `_base_filter` chỉ lọc `user_id` |
| D6 | Biểu đồ vùng làm mượt trên dữ liệu thưa tạo đỉnh giả (ảnh: đỉnh ~140 rồi tụt về 0) | `CurveType.MonotoneX` |
| D7 | **Thẻ Credits luôn là credit cá nhân** — khi đang ở tổ chức, agent của tổ chức chạy bằng credit tổ chức, con số trên thẻ không liên quan | `useCreditsQuery` = `user.credits` |
| D8 | Số liệu trộn phạm vi: run = run *bạn* chạy (cá nhân + tổ chức), agent = mọi agent bạn thấy, credit = cá nhân | các query trên |

### Ít giá trị, trùng lặp

| # | Vấn đề |
|---|---|
| D9 | Thẻ **Credits** trùng chip credit ngay trên navbar; thẻ **Tier** chỉ ghi "pro"; thẻ **Agents** (94) không giúp làm gì |
| D10 | Nút **Browse Templates** dẫn tới `/agents/new` (Templates đã thành Gallery); **Run History**, **Analytics** trùng menu bên |
| D11 | Trên điện thoại, 4 thẻ số + 4 nút chiếm hơn một màn hình trước khi tới thứ cần xem (run, agent) |

### Thiếu thứ một trang chủ nên có

| # | Thiếu | Dữ liệu đã có ở đâu |
|---|---|---|
| D12 | **Việc cần bạn xử lý** — không có chỗ nào gom lại: | |
| | · tool call đang chờ bạn duyệt | `/approvals/count` |
| | · agent lỗi nhiều gần đây | `runs` (`recent_failed` của AG1) |
| | · lịch chạy bị tạm dừng (lỗi liên tiếp, mất quyền) | `agent_schedules.paused_reason` |
| | · tài liệu KB xử lý lỗi / kẹt | `kb_documents.status` (KB1) |
| | · MCP server cần đăng nhập lại | `mcp_servers` (MC) |
| | · luật cảnh báo vừa kích hoạt | `alert_events` |
| | · sắp hết credit | `users.credits`, `/users/me/quotas` |
| | · callback webhook bị tạm dừng | `webhooks.callback_paused_reason` |
| D13 | **Đang chạy** — run đang chạy / chờ duyệt ngay lúc này | `runs.status` |
| D14 | **Sắp chạy** — lịch chạy kế tiếp trong 24 giờ | `agent_schedules.next_run_at` (chưa có API gộp) |
| D15 | **Credit đã dùng** trong kỳ so với mức của gói, ngày nạp lại | `credit_transactions`, `/users/me/quotas` |
| D16 | **Tài khoản mới**: mỗi khối hiện "No … yet" riêng, không có lối bắt đầu | — |

### Khác

- D17: chuông "99+" — 200 thông báo chưa đọc trên tài khoản demo, 78 trong đó là run thành công (Q7 ở tab Alerts đã tắt mặc định loại này), 46 là cập nhật Gallery. Không đổi trong đợt này.
- D18: Recent Activity (tổ chức) nằm một mình ở nửa trái một hàng.

**Không phải vấn đề:** axe, 390px không tràn, số request hợp lý, Recent Runs đã có nguồn run (R-phase), Your agents đã đúng thứ tự (AG3).

## 3. Đề xuất bố cục mới

Thứ tự theo câu hỏi người dùng mở trang: *có gì cần tôi làm? → đang có gì chạy? → mọi thứ thế nào? → quay lại việc dở.*

```
┌ Good afternoon, Demo User            [Personal ▾]  [New agent]  518 credits  🔔 ┐
│                                                                                 │
│ ⚠ Needs your attention (chỉ hiện khi có)                                        │
│   • 2 tool calls waiting for your approval                    [Review]          │
│   • "PL4b Agent" failed 3 times today                         [See errors]      │
│   • Schedule "Daily digest" paused after 3 failures           [Open]            │
│   • 1 document failed to process in "Help docs"               [Fix]             │
│                                                                                 │
│ Right now                         │ Coming up (24 h)                            │
│   ● 1 running · 1 waiting for you │   09:00  Daily digest — Support Drafter     │
│                                                                                 │
│ Last 7 days ▾ (7 / 30)                                                          │
│ [Runs 163] [Failed 38 · 23% of finished] [Credits used 142 of 1,200 · resets…] │
│ ▇▇▁▁▁▁▂  runs per day, succeeded / failed, dates on the axis                   │
│                                                                                 │
│ Recent runs (5)                    │ Your agents (5, recently used)             │
│ Recent activity (organization, full width)                                      │
└─────────────────────────────────────────────────────────────────────────────────┘
```

- **Needs your attention:** một API gộp, mỗi dòng có số, lý do bằng lời, nút đi thẳng tới chỗ sửa. Không có gì → một dòng "All clear" nhỏ (hoặc ẩn hẳn).
- **Right now / Coming up:** run đang chạy, đang chờ duyệt; 3–5 lịch chạy kế tiếp.
- **Số liệu:** chọn 7 / 30 ngày, ghi rõ khoảng; Runs, Failed (% của run *đã xong*), Credits used / mức của gói / ngày nạp lại. Đếm như trang Runs và tab Overview (không eval, không run bước).
- **Biểu đồ:** cột chồng thành công / lỗi mỗi ngày, trục X là ngày — **dùng lại** biểu đồ của Monitoring (tách thành component chung).
- **Bỏ:** thẻ Tier, Agents, Credits (đã có chip); 3 nút trùng menu. Giữ **New agent** trên navbar.
- **Tài khoản mới:** khối "Get started" thay cho các khối trống — 4 bước tự đánh dấu khi xong: tạo agent (hoặc lấy từ Gallery) → chạy lần đầu → thêm knowledge base → đặt lịch / webhook / widget; ẩn được.
- **Điện thoại:** Attention → Right now → số liệu → Recent runs → agents.
- **Tổ chức:** trang theo phạm vi đang chọn (Q2); Recent activity rộng hết hàng.

## 4. API cần thêm / sửa

| API | Nội dung |
|---|---|
| `GET /dashboard/summary?period=7\|30&space=` (mới) | một lần gọi trả: `attention[]` (loại, số, mô tả, link), `running` / `waiting`, `upcoming[]` (≤5 lịch kế tiếp trong 24h), `numbers` (runs, succeeded, failed, credits_used, daily[]), `credits` (còn lại, mức gói, ngày nạp lại), `getting_started` (các bước đã xong). Mọi truy vấn có giới hạn, theo quyền (`accessible_agents`), cache ngắn (~30s) trong Redis theo user + space |
| `/analytics/overview` | giữ nguyên cho trang Analytics (không đổi hành vi trang đó) |

## 5. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **DB0 — sửa nhanh** | trục X ngày + đọc ngày đúng múi giờ (D1, D2); ghi khoảng thời gian, chọn 7 / 30 (D3); % thành công trên run đã xong (D4); biểu đồ cột (D6); nút Gallery thay Browse Templates, bỏ nút trùng (D10) | E2E + axe |
| **DB1 — API `summary`** | attention, running / waiting, upcoming, numbers, credits, getting_started; quyền, giới hạn, cache; đếm như Overview (D5) | test PG + đột biến |
| **DB2 — bố cục mới** | Needs your attention, Right now / Coming up, số liệu mới, biểu đồ chung; bỏ thẻ ít giá trị (D9); thứ tự trên điện thoại (D11) | E2E thao tác thật, axe sáng / tối, 390px |
| **DB3 — tài khoản mới + tổ chức** | Get started (D16); theo phạm vi (D7, D8); Recent activity rộng (D18) | E2E tài khoản mới + tổ chức |
| **DB4 — tài liệu** | `docs/features/dashboard.md` (mới), Developers nếu API công khai | — |

Mỗi giai đoạn: rà soát an toàn / bảo mật / hiệu năng rồi commit riêng.

## 6. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Dashboard đếm run **như trang Runs và tab Overview** (không tính run eval, không tính run làm bước)? | Có |
| Q2 | Khi đang chọn **một tổ chức**: Dashboard chỉ hiện agent, run, credit **của tổ chức đó**; ở "Personal" chỉ hiện của riêng bạn? (Hiện tại trộn cả hai, credit luôn là cá nhân) | Có — theo phạm vi đang chọn, giống lựa chọn Personal / tổ chức ở menu |
| Q3 | Thêm khối **Needs your attention** gồm các mục ở D12? Bỏ bớt mục nào? | Có, đủ 8 mục; mục nào bằng 0 thì không hiện |
| Q4 | Bỏ thẻ **Credits / Agents / Tier** và nút **Run History / Analytics**, thay bằng số liệu theo kỳ + "Credits used of plan"? | Có |
| Q5 | Thêm khối **Get started** cho tài khoản mới (ẩn khi xong hoặc khi bấm ẩn)? | Có |
| Q6 | "Right now" tự cập nhật thế nào? | Hỏi lại mỗi 30 giây khi tab đang mở (không mở thêm kết nối realtime) |

## 7. Phân tích kỹ trước khi làm (2026-10-26)

> Bạn yêu cầu phân tích kỹ rồi triển khai tuần tự → Q1–Q6 **theo đề xuất**, với các điều chỉnh dưới đây. Mỗi điều chỉnh có lý do từ code / dữ liệu.

### 7.1 Phạm vi — cái gì theo "Personal / tổ chức", cái gì không

- `users.active_org_id` là tổ chức đang chọn — theo `core/org_scope.py`, nó **chỉ quyết định app hiện gì**, không ảnh hưởng lúc chạy. Dashboard theo nó là đúng nghĩa (Q2).
- **Theo phạm vi:** số liệu, biểu đồ, credit, run gần đây, agent, đang chạy, sắp chạy.
  - Personal: run *bạn* chạy trên agent cá nhân; credit cá nhân.
  - Tổ chức: owner / admin thấy **mọi run và credit** của tổ chức; thành viên khác thấy **của mình** — cùng quy tắc với tab Monitoring và trang chi tiêu của tổ chức (`core/org_usage.py`).
- **Không theo phạm vi: "Needs your attention".**
  - Lý do: đang xem tổ chức mà lịch chạy cá nhân hỏng thì vẫn phải biết.
  - Mỗi dòng ghi nó thuộc phạm vi nào (khi bạn có tổ chức).
- Đổi phạm vi ngay trên Dashboard (nếu bạn thuộc ít nhất một tổ chức) bằng đúng thao tác của Settings → Organization (`switch` / `deselect`).
- Chip credit trên navbar hiện **ví của phạm vi đang chọn** (hiện tại luôn là ví cá nhân — chip chỉ có ở Dashboard).

### 7.2 Từng mục "Needs your attention" — nguồn, ai thấy, khi nào hiện

| Mục | Nguồn | Ai | Hiện khi |
|---|---|---|---|
| Tool call chờ duyệt | `approval_requests` pending, `_decidable` (như `/approvals/count`) | người được duyệt | ≥ 1 |
| Agent lỗi | run của bạn (không eval, không run bước), lỗi / quá giờ trong **24 giờ**, gom theo agent, 3 agent nhiều nhất | bạn | ≥ 1 |
| Lịch chạy bị dừng | `agent_schedules` của bạn, `paused_reason` ∈ {failures, access_lost}, agent còn hoạt động (không tính `agent_deleted` — agent đang trong thùng rác) | chủ lịch | ≥ 1 |
| Tài liệu KB lỗi / kẹt | `kb_documents` `error`, hoặc `stuck` (pending/processing quá 35 phút) | người quản lý KB (cá nhân: chủ; tổ chức: owner/admin) | ≥ 1 |
| MCP server hỏng / cần đăng nhập lại | `mcp_servers.needs_sign_in` hoặc `last_error`, còn hoạt động | người quản lý server (như `tools/mcp/health.managers`) | ≥ 1 |
| Luật cảnh báo vừa kích hoạt | `alert_events` của bạn trong 24 giờ | bạn | ≥ 1 |
| Callback webhook bị dừng | `agent_webhooks.callback_paused_reason` trên agent bạn quản lý | người quản lý agent | ≥ 1 |
| Sắp hết credit | ví cá nhân < ngưỡng "low credit" của bạn (`usage_alerts.low_credit_threshold`, mặc định 20); ví tổ chức < cùng ngưỡng — **chỉ owner**: chỉ owner mua được credit cho tổ chức (`/billing/org/checkout` dùng `require_org_owner`; ban đầu tôi ghi owner/admin — sai, đã sửa khi làm DB2) | như cột trước | dưới ngưỡng |

### 7.3 Điều chỉnh so với §3–§5

| # | Kế hoạch cũ | Sau phân tích | Lý do |
|---|---|---|---|
| A1 | Cache `summary` 30s trong Redis | **Không cache phía server**; client `staleTime` 30s; mọi truy vấn có giới hạn và chỉ mục | duyệt một tool call xong quay lại Dashboard vẫn thấy "2 waiting" tới 30–60s — sai đúng lúc người dùng vừa hành động |
| A2 | "Credits used of plan · resets …" | Bỏ **ngày nạp lại**; giữ "N credits a month on Pro" | ngày nạp lại chỉ có khi gọi Stripe (`/billing/subscription` gọi `stripe.Subscription.retrieve`) — không gọi dịch vụ ngoài mỗi lần mở trang chủ |
| A3 | "Credits used" | Dùng **đúng quy tắc** `org_usage.counts / spent`: deduction, usage, reservation là chi; refund âm (run lỗi trả lại) không tính; refund dương trừ đi | sổ credit có 5 loại giao dịch; cộng `amount` thô sẽ sai (dev: 1.587 refund âm) |
| A4 | DB0 sửa nhanh trên các khối cũ | **Gộp DB0 vào DB2** | DB2 thay các khối đó; sửa trục X / % thành công trên khối sắp bỏ là việc bỏ đi. Riêng biểu đồ: tách biểu đồ cột của Monitoring thành component chung, dùng cho cả hai |
| A5 | Get started lưu "đã ẩn" | Lưu trong trình duyệt (`localStorage`, theo user) | chỉ là tiện ích hiển thị; không cần migration. Các bước tự đánh dấu từ dữ liệu thật |
| A6 | "Recent runs" lấy từ `/runs` | Lấy trong `summary` theo phạm vi | `/runs` không lọc được theo phạm vi |

### 7.4 Thứ tự làm

1. **DB1 — `GET /dashboard/summary`** (backend + test PG + đột biến).
2. **DB2 — bố cục mới** (gồm cả D1–D6, D9–D11), biểu đồ chung.
3. **DB3 — đổi phạm vi trên Dashboard, Get started, Recent activity rộng.**
4. **DB4 — tài liệu** (`docs/features/dashboard.md`, Developers).

## 8. Tiến độ

### DB1 — `GET /dashboard/summary` — xong (2026-10-26)

- `app/core/dashboard.py` (logic) + `app/api/v1/dashboard.py` (router) + `app/schemas/dashboard.py`.
- `period` = 7 hoặc 30; giá trị khác → 422 `INVALID_PERIOD`.
- Chỉ phiên đăng nhập (`get_current_user` — JWT); khoá API không gọi được → không đưa vào Developers.
- Trả về:
  - `space`: phạm vi đang chọn;
  - `attention`: 8 loại, mỗi loại có số và tối đa 3 ví dụ, mỗi ví dụ ghi tổ chức (nếu có);
  - `running` (đang chạy / chờ người), `upcoming` (24 giờ tới);
  - `numbers`: run, thành công, lỗi, tỉ lệ trên run đã xong, theo ngày;
  - `credits`: ví của phạm vi, mức của gói, đã chi theo quy tắc `org_usage`, ai được nạp;
  - `recent_runs`, `getting_started`.
- Dev, tài khoản demo:
  - 7 ngày: 116 run (không tính eval / run bước), 92 thành công, 24 lỗi, 79% trên run đã xong (trang cũ ghi 77% trên 163 run trong 30 ngày, trộn cả hai);
  - credit đã chi 202;
  - attention: 1 tool call chờ duyệt, 5 MCP server hỏng.
  - ~30 ms khi đã nạp.

**Kiểm thử:**
- `tests/test_dashboard_pg.py`: 14 test.
- Đột biến **28/28** bị bắt; đột biến sống sót lúc đầu ("thành viên thấy lịch chạy của người khác") đã được bổ sung test.
- Chú thích test credit sửa theo đúng sổ: run lỗi đổi chính dòng `reservation` thành `refund`.

### DB2 — bố cục mới — xong (2026-10-26)

- **Một request** `/dashboard/summary` thay cho `/analytics/overview` + `/runs`; danh sách agent theo cùng phạm vi (`/agents?sort=recent&space=`).
- Hỏi lại **mỗi lần quay về** (`staleTime: 0`, vẫn hiện dữ liệu cũ trong lúc chờ) và mỗi 30 giây khi tab đang mở — duyệt một tool call xong quay lại là thấy ngay (A1).
- **Thứ tự:**
  - Needs your attention: 8 loại, có ví dụ và nút đi thẳng; không có gì → "Nothing needs you right now.";
  - Right now / Coming up;
  - Last 7 / 30 days: Runs, Failed (% run đã xong), Credits used / còn lại / mức gói / Add credits;
  - biểu đồ cột chồng có ngày;
  - Recent runs + Your agents;
  - Recent activity (tổ chức).
- **Biểu đồ chung** `RunOutcomeChart` (+ `formatDay`, `useDayTicks`) — tab Monitoring dùng chung, không còn chép code.
- **Navbar:** "New agent"; chip credit là **ví của phạm vi đang chọn** (trước luôn là ví cá nhân).
- **Bỏ:** thẻ Credits / Agents / Total Runs / Tier, các nút Browse Templates / Run History / Analytics, `QuickActions`, `ActivityChart`, `StatusOverview` (chỉ Dashboard dùng). `StatsGrid` giữ — trang Analytics dùng.
- **Điện thoại:** hai thẻ số một hàng, thẻ credit cả hàng.
- **Sửa khi làm:** owner mới mua được credit tổ chức → cảnh báo "credit tổ chức sắp hết" và "Add credits" chỉ cho owner (d61238e).

**Kiểm thử:**
- Typecheck 0 lỗi, eslint sạch.
- **E2E (demo, thao tác thật):**
  - attention khớp API (1 tool call, 5 MCP server);
  - "Review" → `/approvals`; ví dụ MCP → trang server đó;
  - lịch chạy mỗi giờ tạo cho phép thử hiện ở "Coming up";
  - số liệu khớp API (116 / 92 / 24, credit 202 / 518 / 1,200);
  - trục X là ngày; "30 days" `aria-pressed`.
- Monitoring sau khi dùng biểu đồ chung: vẫn đạt.
- **axe sạch** sáng / tối, 1440 / 390px; 390px không tràn; không lỗi JavaScript.
- **Ghi chú môi trường:** dev server frontend treo vì chokidar lỗi trên một file tạm khi ghi file — khởi động lại container `frontend` là chạy lại.

### DB3 — đổi phạm vi, Get started — xong (2026-10-26)

- **Đổi phạm vi ngay trên Dashboard** (`SpaceSwitch (components/space/Switch.vue — since 2026-10-26 once, in the sidebar of layouts/default, for every page)`):
  - chỉ hiện khi bạn thuộc ít nhất một tổ chức;
  - Personal / từng tổ chức, đúng thao tác của Settings → Organization (`switch` / `deselect`);
  - navbar trên màn rộng, đầu trang trên điện thoại;
  - đổi xong, Dashboard và danh sách agent tải lại (`resetOrgQueries` thêm `dashboard`).
- **Get started** (Q5):
  - 4 bước, mỗi bước tự đánh dấu từ dữ liệu thật: tạo agent (Gallery) → giao việc → thêm tài liệu → cho chạy tự động (lịch / webhook / widget);
  - bước kế tiếp được làm nổi; "N of 4 done";
  - "Hide" lưu trong trình duyệt theo user (A5); tự ẩn khi xong cả 4.
- **Recent activity** (tổ chức): rộng hết hàng.
- **Sửa khi làm:**
  - nút chuông thông báo có tên ("Notifications, N unread") — bộ lọc axe của tôi bỏ sót nó vì nhận nhầm là lỗi của khung giao diện;
  - nút đóng banner "verify your email" có tên ("Dismiss").

**Kiểm thử — E2E, tài khoản mới tạo bằng form đăng ký thật:**
- **Get started:** "0 of 4 done"; attention "Nothing needs you right now."; không có bộ chọn phạm vi (chưa thuộc tổ chức nào).
- Có agent đầu tiên → "1 of 4 done".
- **Hide:** ẩn ngay, tải lại vẫn ẩn; trình duyệt khác vẫn hiện.
- **Đổi phạm vi:** thêm một tổ chức → bộ chọn hiện "Personal" → chọn tổ chức → "Everyone's runs in Dash Org …", chip credit của tổ chức, DB `active_org_id` đúng, có Recent Activity → chọn lại Personal → DB `null`.
- **390px tối:** không tràn, bộ chọn hiện trong trang.
- axe: chỉ còn lỗi đã biết của menu bên (reka `aria-controls=""`); không lỗi JavaScript.
- Tài khoản thử: `dash-e2e-…@example.com`, giữ lại để bạn xem; mật khẩu chỉ ở scratchpad `dash_e2e_account.json`.

### DB4 — tài liệu — xong (2026-10-26)

- `docs/features/dashboard.md` (mới): bốn câu hỏi của trang, phạm vi (cái gì theo Personal / tổ chức), 8 loại "Needs your attention" (nguồn, ai thấy, đi đâu), cách tính số và credit, Get started, độ mới dữ liệu, API, file.
- Developers: **không thêm** — endpoint chỉ dành cho phiên đăng nhập (JWT), khoá API không gọi được.

## 9. Vòng 2 — phương pháp làm giao diện tốt hơn (2026-10-26)

> Bạn: "Giao diện UI/UX của dashboard chưa thật sự tốt lắm, cần một phương pháp cải tiến tốt hơn."

**Vì sao vòng 1 chưa tốt:** tôi đi từ dữ liệu / API ra giao diện và chỉ kiểm độ **đúng** (số khớp API, axe, E2E). Không chấm phần **nhìn**, không đưa phương án để bạn chọn trước khi code.

**Phương pháp vòng 2:**
1. **Kịch bản:** sáng mở app 10 giây; có sự cố; người mới.
2. **Thang điểm** 8 tiêu chí × 5, chấm trên ảnh chụp 1440 × 900 — trước khi sửa.
   - Hiện tại **17 / 40**: thứ bậc 2, màn đầu 2, dễ quét 2, nút gần nội dung 2, ngữ cảnh 1, nhất quán 3, trạng thái trống 2, điện thoại 3.
3. **3 hướng mockup** bằng dữ liệu thật của tài khoản demo, trên canvas: https://claude.ai/artifact/TtBQefjBzWBMeQFkirLtmx
   - **A · Focus** — việc cần làm trên cùng (nền vàng, nút sát chữ), dải số liệu có biểu đồ nhỏ, run gần đây dạng bảng căn cột, agent có thanh sức khoẻ.
   - **B · Agent board** — thẻ từng agent (khoẻ / có lỗi, Run / Chat), việc cần làm dạng chip, số tuần ở cột phải.
   - **C · Inbox** — dòng sự kiện theo ngày, "Waiting for you" ghim trên, run giống nhau gộp một dòng, số liệu cột phải.
4. **Quy tắc chung**, dùng lại cho cả app:
   - một kiểu thẻ;
   - thang chữ 12 / 13 / 15 / 28 (số 32);
   - khoảng cách 8 px;
   - màu trạng thái có cả độ sáng khác nhau.
5. **Code hướng bạn chọn** → ảnh trước / sau cùng khung 1440 và 390 → chấm lại thang điểm (mục tiêu ≥ 36 / 40) → axe, E2E như cũ.
6. **Bạn duyệt ảnh trước / sau rồi mới commit.**

**Sửa trong lúc làm mockup** (kiểm dữ liệu trước khi đưa lên):
- "Across 6 agents" → thật là 51;
- "Ran this week · 2" → thật là 55.
- Hai con số này tôi đã ghi khi chưa kiểm; đã sửa trước khi gửi.

**Phát hiện thêm từ ảnh:** tổ chức mới tạo (gói free, 0 credit) bị báo "Credits running low" — cảnh báo vô ích; tên tổ chức lặp hai lần. Sẽ sửa cùng vòng 2.

### Vòng 2 — đã code hướng A (2026-10-26) — chờ bạn duyệt

- **Chọn A làm nền** — tốt nhất cho kịch bản "10 giây buổi sáng" và "có sự cố"; lấy nhãn sức khoẻ agent từ B; thêm: người mới không thấy trang toàn số 0. B không co giãn khi có 94 agent; C cần một hệ thống gom sự kiện mới ở backend và trùng vai trò trang Runs.
- **Backend:**
  - `numbers.previous`, `credits.previous_used` — kỳ trước cùng độ dài;
  - run và credit dùng **chung một cửa sổ** (trước đây run theo ngày UTC, credit lùi 7 × 24 giờ);
  - tổ chức chỉ bị báo sắp hết credit **khi đã chi tiêu trong 30 ngày**, và không lặp tên tổ chức.
  - Đột biến 7/7 bị bắt (2 đột biến sống sót lúc đầu → đã thêm dữ liệu trước kỳ trước).
- **Giao diện:**
  - dải vàng "N things need you" với nút ngay sau câu;
  - dải 3 số liệu (Runs + cột mini, Failed + thanh %, Credits + thanh còn lại), mỗi số so với kỳ trước;
  - bảng run gần đây căn cột, run chậm tô vàng;
  - agent có thanh sức khoẻ;
  - "Now & next" một dòng khi trống, "Nothing needs you right now." khi không có việc;
  - tiêu đề "Dashboard" + lời chào / phạm vi; chip credit bỏ khỏi navbar (đã ở ô Credits).
- **Chấm lại: 17 → 35 / 40** (mục tiêu 36 chưa đạt — thẻ phía dưới còn cùng độ nặng, Get started còn thẻ lồng thẻ). Ảnh trước / sau: canvas, bảng "Kết quả".
- **Kiểm thử:**
  - E2E thao tác thật: 30 days `aria-pressed`; "see them" → `/runs?status=error`; "Review" → `/approvals`; "Open MCP servers" → `/mcp-servers`; dòng run → trang run; lịch chạy mỗi giờ hiện ở "Coming up"; đổi phạm vi sang tổ chức và về Personal;
  - axe sạch sáng / tối 1440 / 390; 390px không tràn; không lỗi JavaScript.
