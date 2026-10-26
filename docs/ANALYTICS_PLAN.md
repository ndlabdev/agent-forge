# Insights › Analytics — kế hoạch nâng cấp

> 2026-10-26. Làm theo phương pháp đã thống nhất ở Dashboard (`docs/DASHBOARD_PLAN.md` §9):
> kịch bản → thang điểm trên ảnh chụp → 3 hướng mockup bằng dữ liệu thật → bạn chọn → code → ảnh trước / sau, chấm lại → bạn duyệt rồi mới commit.
>
> **Canvas (khảo sát + 3 hướng):** https://claude.ai/artifact/Pzy3bZHHp8M5uSMvwhxZum
>
> Chưa sửa code — chờ bạn duyệt §7.

## 1. Trang này để làm gì — 3 kịch bản

| # | Kịch bản | Câu hỏi |
|---|---|---|
| K1 | Xem lại tháng | Chạy bao nhiêu, tốn bao nhiêu credit, so với kỳ trước? |
| K2 | Tìm chỗ hỏng | Agent / nguồn / model nào lỗi nhiều, vì sao — và bấm tới đúng các run đó |
| K3 | Run đến từ đâu | Chạy tay, chat, lịch, webhook, widget, API, batch — mỗi nguồn bao nhiêu, khoẻ không? |

Khác Dashboard (trang "hôm nay có gì cần tôi"): Analytics là trang **phân tích một khoảng thời gian**, nên cần số đúng tuyệt đối, so sánh, phân tích theo chiều, và bấm xuống chi tiết.

## 2. Hiện trạng

`pages/analytics.vue` + 12 component trong `components/analytics/`, 5 endpoint:
`/analytics/overview`, `/error-trends`, `/cost-trends`, `/model-comparison`, `/scheduled-vs-manual` (+ `/export`).

Khối trên trang, từ trên xuống:
1. 4 thẻ số (Total Runs, Tokens, Credits Spent, Avg Duration) + "77% success";
2. Runs per Day;
3. Model Usage (tròn) và Status Distribution (tròn);
4. Top Agents;
5. Error Rate Trend và Error Categories (tròn);
6. Cost Trend và Token Usage;
7. Model Performance;
8. Scheduled vs Manual.

axe sạch sáng / tối; 390px không tràn.

## 3. Số liệu sai — đã kiểm trên DB dev (tài khoản demo, 30 ngày)

| # | Trang ghi | Thật ra | Vì sao |
|---|---|---|---|
| AN1 | **Credits Spent 122** | **202** (Dashboard cũng ghi 202) | cộng `runs.credits_used`; sổ credit còn có eval, ảnh, Auto-Optimize. Dùng quy tắc `core/org_usage` |
| AN2 | **163 run, 77% success** | **116 run, 79% của run đã xong** | đếm cả 37 run eval + 13 run làm bước (trang Runs và Dashboard không đếm); % tính cả run đang chạy / bị huỷ |
| AN3 | **Model Gemini: 100% success** | 89 run có model đều thành công; **27 run "không có model" — 24 lỗi** | chỉ tính run có `model_used`; run lỗi trước khi model trả lời bị loại |
| AN4 | **Error Categories: Other 97%** | Hết giờ 13 · hết quota nhà cung cấp 5 · nhà cung cấp quá tải 4 · giới hạn bước 1 · model từ chối 1 | `utils/error_classifier.py` tìm "timed out", "rate limit"… nhưng thông báo thật là "Task exceeded time limit", "quota is used up", "overloaded" |
| AN5 | **Manual 163 · Scheduled 0 (0% success)** | Started here 79 · Chat 37 | "manual" = mọi run không có lịch (gồm chat, webhook, widget, batch, eval); 0 run vẫn ghi "0%" |
| AN6 | **Avg Duration 2m 26s** | trung vị 9.7s, 95% trong 2m 58s | trung bình bị kéo bởi 1 run **chờ người duyệt** 3h 5m (23/10) — tính cả thời gian chờ; trang Runs đã tách `waited_ms` |
| AN7 | "+100% vs prev" khi kỳ trước = 0; run **huỷ** tính là lỗi; Status Distribution thiếu huỷ / chờ duyệt (không cộng ra tổng) | | |

## 4. Giao diện & hiệu năng

| # | Vấn đề |
|---|---|
| AN8 | **Không bấm được gì** — không từ agent, ngày, lý do lỗi, model, nguồn tới các run tương ứng |
| AN9 | **Chỉ lọc theo thời gian**; bỏ qua tổ chức đang chọn (Dashboard thì theo) |
| AN10 | **Hai đơn vị tiền** cạnh nhau không giải thích: credit (bạn trả) và `$` (nhà cung cấp tính) |
| AN11 | Biểu đồ tròn 1 màu (1 model = 100%); tiêu đề lặp ("Model Performance" × 2, "Scheduled vs Manual" × 2); 10 khối cùng kiểu thẻ; trang ~3.000 px |
| AN12 | **Cache 60s không bao giờ trúng** — khoá chứa `since = now − N ngày` (đổi từng giây); mỗi lần mở là ghi Redis vô ích |
| AN13 | Phân loại lỗi tải **mọi** `error_message` trong kỳ về Python, không giới hạn; 5 lần gọi API; cửa sổ thời gian lăn theo giây (khác Dashboard: ngày UTC tròn) |

## 5. Thang điểm (ảnh chụp 1440 × 900 và toàn trang)

| Tiêu chí | Nay | Mục tiêu |
|---|---|---|
| Số liệu đúng, khớp các trang khác | 1 | 5 |
| Thứ bậc thị giác | 2 | 4 |
| Màn đầu có ích | 3 | 5 |
| Dễ quét | 3 | 5 |
| So sánh / xu hướng | 2 | 4 |
| Bấm vào xem chi tiết | 1 | 5 |
| Nhất quán | 3 | 5 |
| Lọc & phạm vi | 1 | 4 |
| **Tổng** | **16 / 40** | **≥ 36** |

## 6. Ba hướng (canvas) và đề xuất

| | A · Report | B · Small multiples | C · Explorer |
|---|---|---|---|
| Bố cục | 4 số → 1 biểu đồ chính có tab (Runs / Credits / Failure rate / Time) → 4 bảng: theo agent, lý do lỗi, nguồn, model | 4 biểu đồ nhỏ cùng trục ngày, mỗi cái một con số → top agents, lý do lỗi | Bộ lọc bên trái → "Group by" (Agent / Source / Model / Why it failed / Day) → một bảng tổng hợp sắp xếp được |
| K1 xem lại tháng | ✓✓ | ✓✓ (xu hướng rõ nhất) | ✓ |
| K2 tìm chỗ hỏng | ✓✓ (mỗi dòng bấm tới run) | ✓ (thấy ngày xấu, không biết vì sao) | ✓✓ |
| K3 nguồn | ✓✓ | — | ✓✓ |
| Công sức | vừa | ít | nhiều (lọc + pivot phía server) |

**Đề xuất: A làm nền + bộ lọc Agent / Source của C.**
- B đẹp nhưng chỉ trả lời "khi nào", không trả lời "vì sao" — K2 là lý do chính người dùng mở trang này.
- C mạnh nhất nhưng giống một công cụ BI; giữ "Group by" cho một đợt sau nếu cần.
- Biểu đồ dùng `ChartDailyBars` (đã có, `docs/features/charts.md`); Failure rate là đường, **không vẽ** ngày không có run.

### API

`GET /analytics/report?period=7|30|90 | start&end, agent_id?, source?` — một lần gọi, cùng định nghĩa với Dashboard (`core/dashboard`):
- run của chính agent (không eval, không run bước — số eval ghi riêng);
- cửa sổ ngày UTC tròn; theo phạm vi đang chọn (owner / admin tổ chức thấy tất cả);
- trả về:
  - `kpis`: run, thành công, lỗi, khác, credit (sổ credit), chi phí nhà cung cấp, trung vị / p95 **thời gian làm** (trừ thời gian chờ người duyệt), và kỳ trước;
  - `daily`: thành công / lỗi / khác, credit, trung vị;
  - `by_agent` (top 5 + tổng số), `by_source` (7 nguồn của trang Runs — trừ eval và run bước), `by_model` (kèm "No model answered"), `by_reason` (phân loại mới, chạy trong SQL).
- Bỏ cache hỏng (hoặc khoá theo ngày); không tải mọi thông báo lỗi.
- Các endpoint cũ giữ cho CSV / API công khai, sửa cùng định nghĩa.

### Bấm xuống chi tiết

Mỗi dòng / ngày / lý do mở **trang Runs đã lọc sẵn**:
- trang Runs đã có `agent`, `status`, `source`, `model`;
- cần thêm `from` / `to` (theo ngày) và `reason` (lý do lỗi, cùng phân loại).

## 7. Cần bạn quyết định

> **2026-10-26: bạn duyệt Q1–Q7 theo đề xuất.**

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Đếm run như trang Runs và Dashboard (không eval, không run bước; số eval ghi riêng)? | Có |
| Q2 | Credit theo **sổ credit** (gồm eval, ảnh, Auto-Optimize) là con số chính; `$` nhà cung cấp chỉ là dòng phụ "AI providers charged $…"? | Có |
| Q3 | Hướng **A + bộ lọc Agent / Source**? ("Group by" của C để sau) | Có |
| Q4 | Theo **phạm vi đang chọn** (Personal / tổ chức) như Dashboard? | Có |
| Q5 | Bỏ biểu đồ tròn (model, trạng thái, lý do lỗi) — thay bằng bảng có số và % | Có |
| Q6 | Phân loại lỗi mới, **dùng chung với trang Runs** (lọc `reason`): Ran out of time · AI provider quota · AI provider overloaded · Model rejected · Step limit · Tools unavailable · Out of credits · Other | Có |
| Q7 | "Thời gian" = **thời gian làm** (trừ lúc chờ người duyệt), trung vị + p95 thay cho trung bình? | Có |

## 8. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **AN0 — số đúng** | `GET /analytics/report` theo §6; phân loại lỗi mới (dùng chung); sửa các endpoint cũ cùng định nghĩa (CSV); bỏ cache hỏng | test PG + đột biến; đối chiếu Dashboard và trang Runs cùng một con số |
| **AN1 — giao diện A** | 4 số, biểu đồ chính có tab, 4 bảng; bỏ biểu đồ tròn và tiêu đề lặp | E2E thao tác thật, axe sáng / tối, 390px |
| **AN2 — lọc & bấm xuống** | lọc Agent / Source trong URL; theo phạm vi; trang Runs nhận `from` / `to` / `reason`; mọi dòng bấm tới run | E2E: bấm từ từng bảng → đúng số run |
| **AN3 — kết thúc** | `docs/features/analytics.md`; ảnh trước / sau + chấm lại (≥ 36); bạn duyệt rồi mới commit | — |

## 9. Tiến độ

### AN0 — số đúng — xong (f2433d4)

- `GET /analytics/report` (`core/analytics.py`) và lý do lỗi dùng chung (`core/run_reasons.py`, SQL + Python, một test giữ hai bản khớp nhau).
- CSV (`/analytics/export`) cho đúng những con số của trang; error-trends không còn tính run huỷ là lỗi; khoá cache overview theo ngày.
- **Kiểm thử:** 8 test PG (đếm như Dashboard, credit theo sổ, thời gian làm trừ chờ duyệt, nguồn / model, lý do, khoảng ngày, phạm vi + top agent, CSV gồm cả chặn công thức); đột biến **17/17** bị bắt.
- Dev, demo, 30 ngày:
  - 116 run, 24 lỗi (21% run đã xong), 202 credit;
  - 9.3s trung vị (95% trong 2m 14s) — run chờ người duyệt 3 giờ không còn kéo lệch;
  - lý do: hết giờ 13, hết quota 5, nhà cung cấp bận 4, model từ chối 1, giới hạn bước 1.

### AN2 (backend) — bấm xuống chi tiết — xong (5260c12)

- `/runs` nhận `reason`, `status=failed` (lỗi hoặc hết giờ).
- `date_from` / `date_to` dạng `YYYY-MM-DD` = **cả ngày UTC** — trước đây `date_to` cắt mất ngày cuối ở 0 giờ.
- **Test:** mỗi con số trên Analytics (tổng, lỗi, từng lý do, một ngày) bằng đúng số run trang Runs trả về; đột biến 3/3 bị bắt.

### AN1 + AN2 (giao diện) + AN3 — đã làm, **chờ bạn duyệt ảnh trước / sau rồi mới commit**

- **Trang mới (hướng A):**
  - bộ lọc kỳ / Custom / agent / nguồn trong URL;
  - 4 con số so với kỳ trước;
  - biểu đồ theo ngày có tab Runs / Credits / Failure rate / Time — bấm một ngày mở run ngày đó;
  - 4 bảng (theo agent, lý do lỗi, nguồn, model) — dòng nào cũng mở đúng các run;
  - Export Summary / By agent / Every run.
- Bỏ 12 component cũ (3 biểu đồ tròn, tiêu đề lặp).
- **Trang Runs:**
  - nhận `from` / `to` / `reason`;
  - hiện thành nhãn có nút xoá và "Back to Analytics".
- **Tab Monitoring:** lý do lỗi hiện bằng chữ (Ran out of time…) thay vì mã.
- `ChartDailyBars`:
  - giá trị `null` (ngày không có gì để tính tỉ lệ) không vẽ cột, tooltip "—";
  - bấm một ngày (`pick`).
- `AgentSelectMenu` nhận `aria-label`.
- **Sửa khi làm:**
  - mục "All sources" giá trị rỗng làm trang lỗi 500 (Select của reka không nhận giá trị rỗng) → giá trị `all`;
  - trục "Time" bước theo mili-giây (16m 40s…) → bước theo phút hoặc giây (0, 20, 40, 60 min).
- **Kiểm tra số liệu:** khảo sát ghi "Support Reply Drafter 10 run", trang ghi 8 — tài khoản demo có **3 agent cùng tên** (8 + 1 + 1); trang đúng (nhóm theo agent), truy vấn khảo sát của tôi nhóm theo tên.
- `docs/features/analytics.md` (mới).
- **E2E (demo, thao tác thật):**
  - số khớp API;
  - 4 tab có `aria-pressed`, trục ghi ngày;
  - "Ran out of time" → Runs: 13 run, đúng bằng con số; "see them" → `status=failed`;
  - bấm cột ngày 20/10 → run ngày đó;
  - lọc Chat → 37; lọc Browser Agent Demo → 21 run, "Credits spent on these runs 19";
  - Custom 20–21/10 → 104 (95 + 9);
  - Export Summary → CSV đúng số.
- axe sạch sáng / tối, 1440 / 390px (cả trang Runs đã lọc); 390px không tràn; không lỗi JavaScript.
- **Chấm lại: 16 → 35 / 40:**
  - số đúng 5, thứ bậc 4, màn đầu 4, dễ quét 4, so sánh 4, bấm xuống 5, nhất quán 5, lọc & phạm vi 4;
  - mục tiêu 36 chưa đạt: các bảng nằm dưới màn 900 px.
