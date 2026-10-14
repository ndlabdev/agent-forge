# Schedules — phân tích và kế hoạch nâng cấp

> Created: 2026-10-14 · Trạng thái: **ĐÃ LÀM** SC0–SC4 (2026-10-15). Các quyết định ở §7 do tôi chọn theo đề xuất: dừng sau 5 lỗi, chạy trễ tối đa ½ chu kỳ / 1 giờ, làm SC3, bỏ sắp xếp, để SC0 tự dừng các lịch đang lỗi. Tài liệu: [`features/schedules.md`](features/schedules.md), test case: [`features/schedules-test-cases.md`](features/schedules-test-cases.md).
> Cách phân tích:
> - đọc toàn bộ đường đi: `api/v1/schedules.py`, `schemas/schedule.py`, `models/agent_schedule.py`, `process_due_schedules` trong `workers/tasks.py`, thông báo của run, việc rời / bị xoá khỏi tổ chức, `ScheduleList.vue`, `ScheduleModal.vue`, `utils/cron.ts`;
> - xem dữ liệu dev;
> - chạy thử trên trình duyệt (tài khoản chính) và thử phần kiểm tra cron.
>
> Ký hiệu bằng chứng: **[thử]** đã tái hiện · **[dữ liệu]** thấy trong DB dev · **[code]** suy ra từ code.

## 1. Kết luận

Schedule chạy được và có nền móng tốt: claim nguyên tử để không chạy hai lần, lịch theo múi giờ, kiểm tra credit trước khi tạo run. Nhưng nó là kiểu **"bắn rồi quên"**:

- **Lỗi liên tục cũng không dừng, và không ai biết.** Trên dev có **2.109 run do lịch tạo, 0 run thành công**. Một lịch chạy mỗi giờ đã lỗi **1.347 lần liên tiếp** mà vẫn chạy. [dữ liệu]
- **Kết quả không đi đâu cả.** Thông báo chỉ chứa câu task, không chứa kết quả. Lịch "tóm tắt mỗi sáng" vẫn bắt người dùng tự mở app.
- **Thành viên đã rời tổ chức vẫn chạy lịch trên agent của tổ chức**, bằng credit của tổ chức, và vẫn đọc được kết quả. [code]
- **Giao diện có lỗi thật:**
  - dòng "Next:" luôn hiện "Just now";
  - mở Edit rồi bấm Update (không sửa gì) đổi một lịch cron tuỳ chỉnh thành "9:00 hằng ngày";
  - múi giờ mặc định là UTC, nên người ở Việt Nam chọn 9:00 thì lịch chạy lúc 16:00. [thử]

**Đề xuất:** nâng cấp, không viết lại. Năm phase, khoảng **4–4,5 ngày**, theo thứ tự rủi ro:

1. Chặn rủi ro.
2. Chạy đúng giờ và không âm thầm bỏ qua.
3. Thấy được kết quả.
4. Gửi kết quả đi.
5. Tài liệu.

## 2. Hiện tại

### 2.1 Luồng

```
Tab Schedules ─► tạo: cron (Hourly / Daily / Weekly / Monthly) + task + múi giờ
              ─► agent_schedules (tối đa 5 / agent / người), next_run_at
Celery beat, mỗi 60 s ─► process_due_schedules (khoá Redis 120 s)
     SELECT mọi lịch đến hạn (đang bật, agent và người dùng còn hoạt động) FOR UPDATE SKIP LOCKED
     từng lịch:
       _can_schedule_run: chưa đầy giới hạn run đồng thời, đủ credit cho 1 run (hoặc có BYOK)
         └─ không đạt → continue (next_run_at giữ nguyên → thử lại mỗi phút)
       UPDATE ... WHERE next_run_at <= now (claim nguyên tử) → next_run_at mới, total_runs + 1
       tạo Run (schedule_id, task tĩnh) → run_agent_task
Run kết thúc ─► thông báo theo cài đặt của agent (tiêu đề + 200 ký tự đầu của task), webhook của agent
```

### 2.2 Làm tốt — giữ lại

- Claim nguyên tử `next_run_at <= now`: hai worker không tạo hai run. [code]
- Lỡ nhiều chu kỳ (máy chết vài ngày) chỉ chạy **một** lần rồi tính lần tiếp theo từ bây giờ, không dồn cả loạt. [code]
- Múi giờ IANA được kiểm tra; giờ chạy tính theo múi giờ của lịch. [code]
- Kiểm tra quyền sở hữu agent khi tạo và sửa, có scope `schedules:read` / `schedules:write` cho API key. [code]
- Bỏ qua agent đã xoá hoặc người dùng bị khoá. [code]
- Agent nhiều bước và agent cần phê duyệt chạy đúng như run thường (run chờ phê duyệt không chiếm suất chạy đồng thời; mỗi agent có giới hạn số run chờ). [code]

### 2.3 Dữ liệu dev [dữ liệu]

- 20 lịch (15 đang bật) trên 6 agent.
- **2.109 run do lịch tạo: tất cả đều lỗi**:
  - 1.452 lần nhà cung cấp từ chối yêu cầu;
  - 226 lần Anthropic hết credit;
  - 160 lỗi nội bộ;
  - 138 lần server khởi động lại giữa chừng;
  - phần còn lại là lỗi kết nối hoặc rate limit.
- Lịch "Meeting Summarizer" chạy mỗi giờ: 1.347 lần, vẫn bật. Model của agent là `claude-haiku-4-5-20251001`, một model cũ.
- 249 thông báo "Run failed" cho run của lịch. Đó là những trường hợp có thông báo; còn lại thì im lặng, tuỳ cài đặt.
- Lịch 9:00 thứ 2–6 (giờ Việt Nam) chạy lần gần nhất lúc **10:27**, trễ gần 1,5 giờ.

## 3. Vấn đề

Ký hiệu mức: 🔴 rủi ro thật · 🟠 sai hoặc gây hiểu lầm · 🟡 thiếu.

### 3.1 An toàn và đúng đắn

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| R1 | 🔴 | **Không tự dừng khi lỗi liên tục.** Lịch mỗi giờ lỗi mãi; mỗi lần gọi nhà cung cấp (có thể tốn tiền với BYOK), làm đầy bảng runs, và thông báo dồn hoặc im lặng. | [dữ liệu] 2.109 / 0 |
| R2 | 🔴 | **Thành viên rời hoặc bị xoá khỏi tổ chức**: lịch của họ trên agent của tổ chức vẫn chạy với `user_id` của họ, trừ **credit của tổ chức**. Run thuộc về họ nên họ vẫn đọc được kết quả (có thể chứa dữ liệu knowledge của tổ chức). `remove_member` / `leave_org` chỉ xoá phân quyền agent, không đụng tới lịch. | [code] `orgs.py`, `_process_due_schedules` |
| R3 | 🟠 | **Chủ tổ chức không thấy và không dừng được lịch của thành viên** trên agent của tổ chức: danh sách lọc theo `user_id` của người xem. | [code] |
| R4 | 🟠 | **Bị bỏ qua thì không dời lịch**: khi thiếu credit hoặc đầy suất chạy, `next_run_at` giữ nguyên nên mỗi phút thử lại, và **chạy trễ bất kỳ lúc nào có chỗ** (báo cáo 9:00 có thể chạy lúc 15:00). Không ghi lại, không báo. | [code] + [dữ liệu] trễ 1,5 giờ |
| R5 | 🟠 | **Chồng lấn**: run trước của cùng lịch chưa xong vẫn tạo run mới. Ghi chú trong `models/run.py` nói có kiểm tra chồng lấn nhưng thực tế không có. | [code] |
| R6 | 🟠 | **Giới hạn 5 phút lách được**: chỉ xét hai lần chạy kế tiếp tính từ lúc lưu. `0,1 * * * *` (phút 0 và phút 1, cách nhau 1 phút) được nhận nếu lưu đúng phút 0; `0,59 * * * *` được nhận nếu lưu lúc phút 59. | [thử] |
| R7 | 🟡 | `toggle` **đảo** trạng thái: bấm hai lần, hoặc request bị gửi lại, là quay về trạng thái cũ. | [code] |
| R8 | 🟡 | Không giới hạn tần suất tạo / sửa / xoá; giới hạn 5 lịch mỗi agent đếm không khoá (hai request cùng lúc có thể vượt). Không có giới hạn tổng số lịch mỗi người (nhiều agent × 5). | [code] |
| R9 | 🟡 | Mỗi tick xử lý **mọi** lịch đến hạn trong một lượt, không `LIMIT`. Hàng nghìn lịch lúc 9:00 vượt khoá Redis 120 s; claim nguyên tử chặn chạy trùng, nhưng tick bị chậm. | [code] |

### 3.2 Giao diện

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| U1 | 🟠 | **"Next: Just now" với mọi lịch**: `formatTimeAgo` chỉ xử lý thời điểm trong quá khứ, thời điểm tương lai cho số phút âm. | [thử] |
| U2 | 🟠 | **Sửa một lịch cron tuỳ chỉnh** (tạo qua API, vd. `*/30 * * * *`): hộp thoại không đọc được nên dùng mặc định, rồi bộ theo dõi ghi đè cron. Bấm Update mà không sửa gì → **`0 9 * * *`**. | [thử] |
| U3 | 🟠 | Múi giờ mặc định **UTC**, không theo trình duyệt. Giờ hiện trong danh sách cũng không quy ra giờ của người xem. | [code] |
| U4 | 🟠 | **Không thấy kết quả**: thẻ lịch chỉ có lần chạy cuối và tổng số run (đếm cả lần lỗi). Không có trạng thái lần cuối, không link tới run, danh sách Runs không lọc được theo lịch. | [code] |
| U5 | 🟡 | Không có "Run now" để chạy thử task của lịch. | [code] |
| U6 | 🟡 | Nút lên / xuống sắp xếp **không ảnh hưởng gì** tới việc chạy; phân trang 5 khi tối đa chỉ có 5 lịch. | [code] |
| U7 | 🟡 | Weekly bỏ chọn hết ngày thì âm thầm thành thứ Hai; phút chỉ có bước 5; lịch không có tên. | [code] |
| U8 | 🟡 | Biểu tượng đang tải của nút tạm dừng dùng chung cho mọi dòng. | [code] |

### 3.3 Giá trị

| # | Mức | Vấn đề |
|---|---|---|
| V1 | 🟠 | **Kết quả không được gửi đi**: thông báo chỉ có tiêu đề và 200 ký tự đầu của **task**; email tắt mặc định và cũng không chứa kết quả. |
| V2 | 🟡 | **Task tĩnh**: không có `{{date}}` hay `{{last_run}}`, nên không viết được "tóm tắt những gì mới từ lần trước", và mỗi lần chạy model nhận đúng một câu như nhau. |
| V3 | 🟡 | Chưa có `docs/features/schedules.md`. |

### 3.4 Liên quan tới tính năng khác

| Tính năng | Hiện tại | Sau nâng cấp |
|---|---|---|
| Tổ chức | R2, R3 | Lịch chỉ chạy khi người tạo còn dùng được agent; rời / bị xoá → lịch tạm dừng có lý do; chủ tổ chức thấy và dừng được. |
| Phê duyệt | Run chờ người duyệt; giới hạn số run chờ mỗi agent | Không đổi; run đang chờ được tính là "chưa xong" nên lần tiếp theo bỏ qua (R5). |
| Agent nhiều bước | Chạy như run thường | Không đổi. |
| Thông báo | Mỗi run một thông báo theo cài đặt agent | Thêm thông báo của lịch (tự dừng, bị bỏ qua) — một lần cho mỗi đợt, không mỗi phút. |
| Webhook của agent | Bắn như run thường | Không đổi. |
| Model cũ trong agent | Lịch lỗi mãi | R1 tự dừng và báo lý do (lỗi cuối). |
| Analytics "Scheduled vs manual" | Đếm run có `schedule_id` | Không đổi ("Run now" của lịch tính là run của lịch). |
| Trang admin Schedules | Liệt kê | Thêm cột trạng thái / lý do tạm dừng. |
| Memory | Run của lịch không có người dùng đăng nhập → không có trí nhớ theo người | Không đổi (đúng). |

## 4. Thiết kế

### 4.1 Trạng thái của một lịch

Thêm vào `agent_schedules`, tất cả nullable hoặc có giá trị mặc định nên không khoá bảng:

- `name` (tuỳ chọn).
- `last_run_id`, `last_status`: lần chạy gần nhất kết thúc ra sao.
- `consecutive_failures`.
- `paused_reason`: `failures` / `access_lost` / `user`, kèm `paused_detail` (lỗi cuối, đã làm sạch).
- `skipped_count`, `last_skipped_at`, `last_skip_reason`: `credits` / `concurrency` / `still_running` / `late`.
- `deliver`: `in_app` (mặc định) / `email`, và `deliver_on`: `always` / `failure`.

Cập nhật khi run kết thúc, trong `_finish_run` của run có `schedule_id`, một câu `UPDATE` theo khoá chính:

- thành công → `consecutive_failures = 0`;
- lỗi hoặc hết giờ → `+1`;
- tới **5** → tự tạm dừng (`is_active = false`, `paused_reason = failures`) và **một** thông báo: "Lịch X đã tạm dừng sau 5 lần lỗi liên tiếp: <lỗi cuối>". Có nút Resume.

### 4.2 Một tick của beat

```
SELECT lịch đến hạn ... ORDER BY next_run_at LIMIT 200 FOR UPDATE SKIP LOCKED   (lặp tới khi hết hoặc gần hết khoá)
từng lịch:
  người tạo còn dùng được agent? (cùng quy tắc get_owned_agent: chủ, hoặc còn là thành viên có quyền)
     không → tạm dừng, paused_reason = access_lost, thông báo một lần
  trễ quá hạn chờ? (now − next_run_at > min(½ chu kỳ, 1 giờ))
     → bỏ lần này (late), dời tới lần sau, ghi lại
  run trước của lịch chưa xong (pending / running / waiting_approval)?
     → bỏ (still_running), dời tới lần sau
  thiếu credit / đầy suất chạy?
     → hết suất chạy: thử lại tới hạn chờ ở trên rồi mới bỏ;
       hết credit: bỏ ngay (credit không tự có lại trong vài phút), dời tới lần sau
  claim nguyên tử như cũ → tạo Run (task đã thay biến) → enqueue
```

Mỗi lần bỏ được ghi vào lịch. Thông báo "bị bỏ qua" chỉ gửi **lần đầu của mỗi đợt**: đợt kết thúc khi lịch chạy được.

### 4.3 Kiểm tra cron

- Khoảng cách tối thiểu 5 phút tính trên **mọi** lần chạy trong 8 ngày tới (đủ cho mọi lịch theo giờ, ngày, tuần; tối đa ~2.300 lần lặp, cắt ở 3.000), không chỉ hai lần đầu (R6).
- Endpoint `POST /schedules/preview` `{cron, timezone, task}` trả về:
  - 3 lần chạy tới (giờ của lịch và UTC);
  - mô tả dễ đọc;
  - task sau khi thay biến.

  Hộp thoại dùng nó thay cho phần đoán ở frontend.

### 4.4 Biến trong task (V2)

Các biến: `{{date}}` (2026-10-14), `{{time}}`, `{{weekday}}`, `{{last_run_date}}` (lần chạy **thành công** trước đó; chưa có thì là "never"). Tất cả theo múi giờ của lịch.

Chỉ thay chuỗi (không Jinja, không truy cập thuộc tính), làm khi tạo run. Run lưu task **đã thay**, nên trang run hiện đúng câu agent đã nhận.

### 4.5 Gửi kết quả (V1)

`deliver = email`: khi run của lịch kết thúc (theo `deliver_on`), gửi email tới **chủ lịch** gồm:
- tên lịch;
- trạng thái;
- kết quả (tối đa ~8.000 ký tự, escape HTML; dài hơn thì cắt và có link);
- link tới run.

Dùng hạ tầng email sẵn có, giới hạn 100 email mỗi ngày cho mỗi người. Không gửi tới địa chỉ khác: muốn gửi ra ngoài thì dùng tool `email_send` hoặc webhook của agent.

### 4.6 Giao diện

Thẻ lịch hiện:
- tên lịch;
- "Weekdays at 09:00 (Asia/Ho_Chi_Minh) · next: Tue 09:00 — in 14 h";
- giờ của người xem, nếu múi giờ khác;
- **huy hiệu lần chạy cuối** (✓ / ✗ / đang chạy) kèm link tới run;
- "Runs of this schedule": mở Runs, lọc theo lịch;
- **Run now**;
- dải vàng khi lịch đang tạm dừng vì lý do hệ thống, có nút Resume, hoặc khi lịch bị bỏ qua gần đây.

Hộp thoại:
- thêm chế độ **Custom (cron)** để không ghi đè cron (U2);
- múi giờ mặc định theo trình duyệt (U3);
- xem trước 3 lần chạy tới và task sau khi thay biến;
- tên lịch;
- chọn cách gửi kết quả;
- Weekly phải có ít nhất một ngày (U7).

Bỏ: sắp xếp lên / xuống và phân trang (U6). Endpoint `reorder` giữ lại cho API cũ, cột `position` không xoá.

Sửa `formatTimeAgo` cho thời điểm tương lai (U1): dùng chung cho mọi nơi, kèm test. Mỗi dòng có trạng thái tải riêng (U8).

### 4.7 Bảo mật và rào chắn

| Rủi ro | Rào chắn |
|---|---|
| Người không còn quyền chạy agent của tổ chức | Kiểm tra quyền ở mỗi lần chạy (cùng quy tắc `get_owned_agent`); rời / bị xoá → tạm dừng lịch ngay trong `remove_member` / `leave_org` (cùng giao dịch); chủ tổ chức thấy và dừng được lịch trên agent của tổ chức. |
| Lịch lỗi đốt tiền / làm đầy DB | Tự dừng sau 5 lỗi liên tiếp; một thông báo cho mỗi đợt. |
| Lịch dày đặc | Kiểm tra khoảng cách trên 8 ngày; giới hạn 50 lịch mỗi người (tổng); rate limit tạo / sửa 30 / giờ. |
| Biến trong task | Thay chuỗi cố định, không tính toán; độ dài sau khi thay vẫn ≤ 10.000. |
| Email kết quả | Chỉ tới chủ lịch; escape HTML; giới hạn mỗi ngày; không gửi khi agent đã xoá hoặc người dùng bị khoá. |
| Run now | Đi qua cùng đường với run thường (quyền, giới hạn, credit); rate limit. |
| Beat quá tải | `LIMIT` từng lô; claim nguyên tử như cũ; tick không giữ khoá DB khi enqueue. |

## 5. Các phase

Mỗi phase gồm: test tự động → rà soát bảo mật / tối ưu → chạy thật trên tài khoản chính, thao tác trên trình duyệt, mọi lần chờ có giới hạn → commit.

| Phase | Việc | Ước lượng | Cổng |
|---|---|---|---|
| **SC0 — Chặn rủi ro** | Migration các cột ở §4.1; tự dừng sau 5 lỗi; kiểm tra quyền mỗi lần chạy, tạm dừng khi rời / bị xoá khỏi tổ chức, chủ tổ chức thấy và dừng được; bỏ qua khi run trước chưa xong; cron kiểm tra trên 8 ngày; `PATCH {is_active}` tường minh (toggle cũ vẫn chạy); rate limit, giới hạn tổng, khoá khi đếm. | 1 ngày | Lịch lỗi 5 lần → tạm dừng, đúng 1 thông báo; thành viên bị xoá → lịch dừng, không run nào mới, không trừ credit tổ chức; `0,1 * * * *` bị từ chối ở mọi thời điểm lưu. |
| **SC1 — Đúng giờ, không âm thầm** | Hạn chờ trễ; bỏ qua có ghi lý do và dời lịch; thông báo mỗi đợt; tick theo lô `LIMIT 200`. | 0,5–1 ngày | Hết credit lúc 9:00 → bỏ, ghi `credits`, không chạy lúc 15:00; 1.000 lịch đến hạn cùng lúc → tạo đủ 1.000 run, không trùng, tick không quá khoá. |
| **SC2 — Thấy được** | `POST /schedules/preview`; `last_status` / `last_run_id`; lọc Runs theo `schedule_id`; Run now; thẻ lịch mới; hộp thoại với Custom cron, múi giờ trình duyệt, tên; bỏ sắp xếp và phân trang; sửa `formatTimeAgo`. | 1 ngày | Trình duyệt: "next: in 14 h"; sửa lịch `*/30` rồi bấm Update → cron giữ nguyên; Run now → run hiện ở "Runs of this schedule"; dải tạm dừng → Resume. |
| **SC3 — Gửi kết quả đi** | Biến trong task (preview, lưu task đã thay); gửi email kết quả cho chủ lịch (always / failure), giới hạn mỗi ngày. | 1 ngày | Task `"Tin {{date}}"` → run nhận đúng ngày theo múi giờ của lịch; email có kết quả, đã escape, tới đúng người, không vượt giới hạn. |
| **SC4 — Tài liệu** | `docs/features/schedules.md`, bộ test case, mục lục; sửa ghi chú sai ở `models/run.py`. | 0,5 ngày | — |

Tổng: **khoảng 4–4,5 ngày.** Có thể dừng sau SC2: phần đó sửa mọi rủi ro và lỗi. SC3 là phần thêm giá trị.

## 6. Kiểm thử

- **Tự dừng:** 4 lỗi + 1 thành công → bộ đếm về 0; 5 lỗi liên tiếp → tạm dừng, 1 thông báo; Resume → chạy lại, bộ đếm 0; lỗi do hết credit được tính là bỏ qua, không tính là lỗi.
- **Tổ chức:** thành viên bị xoá / tự rời → lịch tạm dừng (`access_lost`); quyền bị thu hồi ngoài hai đường đó vẫn bị chặn ở lần chạy; chủ tổ chức liệt kê và dừng được; người ngoài 404.
- **Chồng lấn:** run trước đang `running` / `waiting_approval` → bỏ (`still_running`), dời lịch.
- **Trễ:** beat chết 3 giờ với lịch hằng ngày → chạy một lần (trong hạn chờ) hoặc bỏ (quá hạn), không bao giờ chạy dồn.
- **Cron:** `0,1 * * * *`, `0,59 * * * *`, `*/1 9 * * *` bị từ chối ở mọi thời điểm lưu (cố định đồng hồ); `0 9 * * 1-5`, `*/5 * * * *` được nhận; múi giờ có đổi giờ mùa hè (America/New_York) cho đúng giờ địa phương.
- **Lô:** 1.000 lịch đến hạn → 1.000 run, không trùng (hai tick chạy song song).
- **Biến:** ngày theo múi giờ của lịch quanh nửa đêm; `{{last_run_date}}` lấy lần thành công; chuỗi lạ `{{x}}` giữ nguyên.
- **Email:** chỉ chủ lịch; HTML trong kết quả bị escape; vượt giới hạn ngày thì ngừng, có ghi log.
- **Giao diện (trình duyệt, tài khoản chính):** U1, U2, U3, U7, U8; Run now; lọc Runs; Resume; điện thoại.

## 7. Cần bạn quyết định

1. **Tự dừng sau bao nhiêu lỗi liên tiếp?** Đề xuất: **5**.
2. **Chạy trễ:** khi tới lượt mà không chạy đúng giờ được thì chạy trễ trong hạn chờ (đề xuất: ≤ ½ chu kỳ, tối đa 1 giờ), quá hạn thì bỏ. Hay luôn chạy trễ (như hiện nay), hay luôn bỏ?
3. **SC3 — gửi kết quả qua email và biến trong task:** làm luôn *(đề xuất)*, hay dừng sau SC2?
4. **Bỏ sắp xếp lên / xuống** trong giao diện *(đề xuất)*?
5. **Các lịch đang lỗi trên dev** (vd. "Meeting Summarizer" mỗi giờ, model cũ `claude-haiku-4-5-20251001`): tạm dừng ngay bây giờ, hay để SC0 tự dừng chúng sau khi triển khai?
