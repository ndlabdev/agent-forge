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
