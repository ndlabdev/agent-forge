# Insights › Activity — kế hoạch nâng cấp

> 2026-10-26. Theo phương pháp đã dùng cho Dashboard và Analytics:
> kịch bản → thang điểm trên ảnh chụp → 3 hướng mockup bằng dữ liệu thật → bạn chọn → code → ảnh trước / sau, chấm lại → bạn duyệt rồi mới commit.
>
> **Canvas (khảo sát + 3 hướng):** https://claude.ai/artifact/E4UZUi1pjNkxMCFewgm5yX
>
> 2026-10-26: bạn duyệt Q1–Q7 theo đề xuất. Đã làm AC0–AC3; giao diện chờ bạn duyệt ảnh trước / sau rồi mới commit (§9).

## 1. Vì sao trang "lỗi toàn bộ"

| # | Nguyên nhân | Bằng chứng |
|---|---|---|
| 1 | **API không theo không gian đang chọn.** `GET /org-activities` chỉ biết tổ chức. Ở Personal nó trả `400 "No active organization"`. | Playwright: 2 lần `400 /org-activities?limit=20`. Tài khoản chính là owner của AgentForge Team nhưng `active_org_id` = null, tức đang ở Personal. |
| 2 | **Trang giấu lỗi.** `pages/activity.vue` không đọc `isError`, nên lỗi 400 trông y như "No activity yet". | Ảnh chụp trên canvas, bảng 0. |
| 3 | **Ghi quá ít.** `record_activity` chỉ được gọi trong 7 file, và chỉ cho agent, thành viên, run **trong tổ chức**. Không ghi knowledge base, custom tool, MCP, khoá, lịch chạy, webhook, widget, eval, Auto-Optimize hay prompt. Việc trong không gian cá nhân không bao giờ được ghi. | Cả bảng chỉ có 65 dòng, dòng cuối ngày 09/04. Tab Tools / Knowledge Bases chỉ có 3 dòng dữ liệu mẫu từ tháng 3. Tài khoản chính có 149 agent cá nhân và 818 run trong 30 ngày, nhưng 0 dòng. |
| 4 | **Run gây nhiễu.** Mỗi run ghi 2 dòng (started và completed), chiếm 28 / 65 dòng. Run đã có trang Runs và Analytics. | `workers/tasks.py` `event_map`, `api/v1/runs.py` |
| 5 | **Khó đọc.** | Nhãn thô ("role_changed"), chỉ có ngày mà không có giờ, không nhóm theo ngày. Chỉ 8 / 19 dòng agent còn trỏ tới agent có thật. |

Widget "Recent activity" trên Dashboard dùng cùng API. Nó chỉ hiện khi đang ở trong tổ chức.

## 2. Kịch bản

1. **Quay lại sau cuối tuần:** "Từ thứ Sáu tới giờ có gì thay đổi?" Trả lời được trong 10 giây, không phải cuộn qua 30 dòng giống nhau.
2. **Agent đổi cách trả lời:** "Agent này trả lời khác từ thứ Năm. Ai đã sửa gì?" Lọc theo agent, rồi mở phiên bản hoặc so sánh hai phiên bản.
3. **Chủ tổ chức:** "Tuần này nhóm làm gì, ai làm?" Lọc theo người.
4. **An toàn:** "Ai đổi khoá? Ai cho tool chạy không cần hỏi?" Thấy được việc đó, kèm tên người làm.
5. **Dọn dẹp:** "Tài liệu nào nạp lỗi?" Thấy dòng lỗi và bấm tới knowledge base.
6. **Trống hoặc lỗi:**
   - Không gian mới thì nói rõ sẽ có gì ở đây.
   - API lỗi thì nói đó là lỗi và cho thử lại.

## 3. Dữ liệu đã có — tài khoản demo, 30 ngày, đã kiểm trên DB dev

| Việc | Số | Đang nằm ở |
|---|---|---|
| Agent tạo / vào thùng rác | 109 / 14 | `agents` |
| Phiên bản agent đã lưu | 103 | `agent_versions` (**không ghi ai lưu**) |
| Knowledge base / tài liệu | 10 / 23 | `knowledge_bases`, `kb_documents` |
| MCP server / tool được duyệt | 13 / 28 | `mcp_servers`, `audit_logs` |
| Custom tool · lịch chạy · khoá | 3 · 4 · 3 | từng bảng riêng |
| Prompt phát hành | 20 | `audit_logs` |
| Run (của agent, không tính eval) | 150, trong đó 34 lỗi | `runs` |

**Hai sổ, không sổ nào trả lời được kịch bản 1:**
- **Activity:** chỉ ghi việc trong tổ chức.
- **Audit log** (Settings): ghi đăng nhập, tool MCP, prompt và custom tool, chỉ cho chính bạn xem.

Dữ liệu thật có dạng **loạt thao tác**. Ví dụ, tối 25/10 trong 1 giờ 40 phút có:
- 14 agent được tạo;
- 13 agent bị chuyển vào thùng rác;
- 4 lịch chạy được thêm.

Liệt kê từng dòng một thì trang không đọc được (hướng B cho thấy rõ điều này).

## 4. Thang điểm — trang hiện tại 11 / 40

| Tiêu chí | Điểm | Bằng chứng |
|---|---|---|
| Chạy được, đúng | 1 | 400 ở Personal, hiện như trang trống |
| Ghi đủ việc quan trọng | 1 | Không có KB, tool, MCP, khoá, lịch chạy, webhook, eval; không có việc cá nhân |
| Thứ bậc thị giác | 2 | Mọi dòng như nhau; tên người nổi hơn việc đã làm |
| Dễ quét | 2 | Nhãn thô, chỉ có ngày, không có tiêu đề ngày |
| Ít nhiễu | 1 | Mỗi run 2 dòng; loạt thao tác không được gộp |
| Bấm tới nơi | 2 | Chỉ run và agent; agent đã xoá thì link chết |
| Lọc & phạm vi | 1 | Chỉ có tab theo loại; không lọc theo người, agent hay ngày; không theo không gian |
| Nhất quán với app | 1 | Dashboard và Analytics theo không gian, trang này thì không; trạng thái lỗi / trống sai |

Mục tiêu: ≥ 32 / 40.

## 5. Ba hướng (canvas)

Cả ba hướng dùng cùng dữ liệu thật của tài khoản demo, giờ +07, từ 23/10 đến 26/10.

| | A · Timeline theo ngày | B · Bảng nhật ký | C · Bản tin mỗi ngày |
|---|---|---|---|
| Bố cục | Tiêu đề ngày kèm 1 dòng run ("7 runs, all succeeded · see them"). Loạt thao tác giống nhau gộp thành một dòng ("Created 14 agents and moved 13 to trash"), mở ra được. Dòng lỗi màu đỏ, dòng quyền truy cập màu hổ phách. | Mỗi sự kiện một hàng: When / Who / Action / Kind / Item / Details. Có tìm kiếm, lọc và xuất CSV. | Mỗi ngày một thẻ gồm 4 con số (Runs, Agents, Knowledge, Tools…). Bấm vào số mới thấy từng thay đổi. |
| K1 sau cuối tuần | ✓✓ | ✗ (13 / 15 hàng đầu là cùng một loạt) | ✓✓ |
| K2 agent đổi | ✓✓ (lọc agent, có "compare v8 with v13") | ✓ | ✓ (phải mở thẻ) |
| K3 nhóm | ✓✓ (lọc người, tên trên mỗi dòng) | ✓✓ | ✓ |
| K4 an toàn | ✓✓ (dòng hổ phách) | ✓ (phải lọc) | ✓ (ô hổ phách, không nói ai) |
| K5 dọn dẹp | ✓✓ ("3 failed to load" ngay trên dòng) | ✓ | ✓ |
| Công sức | Vừa (gộp phía client) | Ít | Vừa (đếm theo ngày phía server) |

**Đề xuất: A.**
- B là dạng audit log. Với dữ liệu thật nó chỉ cho thấy nhiễu, và Settings › Audit log đã làm việc đó.
- C gọn nhưng giấu mất "ai, cái gì". Dòng run trên tiêu đề ngày của A đã mượn ý hay nhất của C.

### Ghi những gì (AC1)

Mỗi sự kiện ghi: không gian (tổ chức hoặc cá nhân), người làm, loại, đối tượng (id và tên lúc đó), `agent_id` nếu có, và chi tiết ngắn. **Không bao giờ ghi giá trị khoá hay nội dung tài liệu.**

| Nhóm (chip lọc) | Sự kiện |
|---|---|
| Agents | tạo · nhân bản · lưu phiên bản vN · chuyển vào thùng rác · khôi phục · xoá hẳn · chia sẻ / thôi chia sẻ · cài từ Gallery · đăng lên Gallery · áp dụng Auto-Optimize vN · eval xong (điểm) |
| Knowledge | tạo / đổi tên / xoá base · thêm tài liệu · tài liệu nạp lỗi · xoá tài liệu |
| Tools & connections | custom tool tạo / sửa / xoá · MCP server kết nối / đăng nhập / đăng xuất / gỡ · duyệt tool MCP |
| Schedules & webhooks | lịch chạy thêm / sửa / tạm dừng / tiếp tục / xoá / **tự tạm dừng vì lỗi** · webhook thêm / đổi secret / tắt / xoá · widget tạo / đổi domain / xoá |
| Keys & access | khoá thêm / đổi / xoá (chỉ tên) · tool MCP "chạy không cần hỏi" · API key tạo / thu hồi · prompt phát hành / xoá |
| Team (chỉ trong tổ chức) | thành viên: mời / vào / rời / đổi vai trò · chuyển quyền sở hữu · đổi tên tổ chức |

Không ghi từng run. Mỗi ngày có **một dòng run** đếm từ bảng `runs`, cùng định nghĩa với Dashboard (`core/dashboard`), có link sang trang Runs đã lọc sẵn ngày đó.

### Dữ liệu & API (AC1–AC2)

**Bảng.** Một migration mới, không sửa migration cũ:
- đổi tên `org_activities` → `activities`;
- `org_id` cho phép null (null nghĩa là không gian cá nhân);
- thêm `agent_id`;
- thêm index `(actor_id, created_at) WHERE org_id IS NULL` và `(agent_id, created_at)`.

**`record_activity(db, space, …)`:** một helper dùng chung. Gọi tại chỗ đã ghi audit và ở các route còn thiếu.

**`GET /activity?period=7|30|90 | from&to, kind?, agent_id?, actor_id?, cursor`** trả về:
- `items`: các sự kiện;
- `days`: run và lỗi theo từng ngày.

Phạm vi xem:
- Personal: việc của chính bạn.
- Tổ chức: theo Q3.

**Gộp loạt thao tác ở client:** cùng người, cùng nhóm, cùng ngày, các sự kiện cách nhau ≤ 30 phút thì gộp thành một dòng. Chuyển trang không làm vỡ nhóm, vì client gộp lại trên toàn bộ dữ liệu đã tải.

**`/org-activities`:** giữ lại như alias, vì nó có trong `docs/api/reference.md`.

**Trạng thái lỗi:** báo lỗi và có nút "Try again". Không còn hiện "No activity yet" khi API lỗi.

## 6. Hiệu năng & an toàn

- Mỗi lần ghi là 1 INSERT trong cùng transaction với thay đổi đó. Thay đổi rollback thì dòng activity cũng mất, nên không bao giờ ghi một việc chưa xảy ra.
- Bỏ ghi theo từng run, nên worker bớt 2 lần ghi mỗi run.
- Đọc theo index `(scope, created_at)`, phân trang bằng cursor, tối đa 100 dòng một trang. Dòng run theo ngày dùng lại truy vấn của Dashboard, theo cửa sổ ngày.
- Chi tiết của sự kiện đi qua `sanitize`: không có giá trị khoá, header hay URL kèm token.
- Thành viên bị xoá khỏi tổ chức thì không đọc được activity của tổ chức đó nữa (kiểm bằng test).

## 7. Cần bạn quyết định

> **2026-10-26: bạn duyệt Q1–Q7 theo đề xuất.**

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Chọn hướng nào? | **A**: timeline theo ngày, gộp loạt thao tác, một dòng run mỗi ngày |
| Q2 | Thôi ghi từng run (started / completed), thay bằng một dòng run mỗi ngày đếm từ `runs`? | Có |
| Q3 | Trong tổ chức ai thấy gì? | Mọi thành viên thấy thay đổi của nhóm. Nhóm **Keys & access** chỉ owner / admin thấy. |
| Q4 | Quan hệ với Settings › Audit log? | Audit log giữ việc an toàn tài khoản (đăng nhập, mật khẩu, API key). Việc làm thay đổi agent (MCP, khoá, prompt, tool) **ghi cả hai nơi**. |
| Q5 | Dựng lại lịch sử 90 ngày từ các bảng đã có (tạo agent / KB / tài liệu / tool / MCP / khoá / lịch chạy, phiên bản đã lưu, các sự kiện audit)? | Có, gắn nhãn "from records". Trong tổ chức chỉ dựng những gì biết rõ ai làm; phiên bản agent trong tổ chức thì bỏ, vì không biết ai lưu. |
| Q6 | Giữ activity bao lâu? | 1 năm, dọn hằng đêm |
| Q7 | Widget "Recent activity" trên Dashboard? | Giữ, hiện cả ở Personal, dùng dòng đã gộp (tối đa 5 dòng) |

## 8. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **AC0 — hết lỗi** | API theo không gian, Personal trả danh sách thay vì 400. Trang có trạng thái lỗi và nút thử lại. Empty state nói đúng theo không gian. | Test PG cho cả Personal và tổ chức; E2E trang không còn 400 |
| **AC1 — ghi đủ** | Migration (§5). `record_activity` theo không gian. Ghi các sự kiện ở bảng §5. Bỏ ghi theo run. Backfill nếu Q5 đồng ý. | Test PG cho từng nhóm sự kiện; test đột biến; không lộ giá trị khoá |
| **AC2 — API** | `GET /activity` có bộ lọc và `days`; giữ alias `/org-activities`; phạm vi xem theo Q3 | Test PG phạm vi (owner / admin / member / cựu thành viên) |
| **AC3 — giao diện** | Hướng đã chọn: lọc trong URL, gộp loạt, link tới đối tượng (so sánh phiên bản, KB, tool…), widget Dashboard | E2E thao tác thật (tạo KB trên UI → dòng xuất hiện), axe sáng / tối, 390 px |
| **AC4 — kết thúc** | `docs/features/activity.md`; ảnh trước / sau và chấm lại (≥ 32); bạn duyệt rồi mới commit giao diện | — |

## 9. Tiến độ

### AC0 — hết lỗi — xong (5ec9cfd)
- `/org-activities` theo không gian: ở Personal trả việc của chính bạn thay vì 400; bảng đổi tên `activities` (`org_id` NULL = của riêng bạn), thêm `agent_id` và index.
- Trang báo lỗi và có "Try again".

### AC1 + AC2 — ghi đủ, API — xong (98b52e1, c24ea80)
- Ghi mọi thay đổi trong bảng §5 (chỉ tên, không bao giờ giá trị khoá / URL / nội dung); bỏ 2 dòng mỗi run.
- Dựng lại 90 ngày từ các bảng đã có (gắn `from_records`, không ghi trùng dòng đã có); dọn dòng cũ hơn 1 năm mỗi đêm.
- `GET /activity`: lọc kỳ / loại / agent / người, theo ngày giờ của người xem, dòng run mỗi ngày đếm như Dashboard; Keys & access chỉ owner / admin.
- 16 test PG; thử đột biến (bỏ chặn quyền, bỏ múi giờ, lộ giá trị khoá, ghi lại lần lưu không đổi, ghi trùng lịch sử…) đều bị bắt.
- **Khác với §5:** prompt (phát hành / xoá) nằm ở nhóm **Agents**, không phải Keys & access — để thành viên vẫn thấy prompt mà agent của họ dùng đổi.

### AC3 + AC4 — giao diện, tài liệu — đã làm, **chờ bạn duyệt ảnh trước / sau rồi mới commit**
- Hướng A: ngày theo giờ của bạn, dòng run có "see them" mở đúng các run của ngày đó (trang Runs nhận `days=local`, có "Back to Activity"), loạt thao tác gộp (cùng người, cùng loại, cách nhau ≤ 30 phút, kể cả xen kẽ loại khác), "Show all N", đỏ / hổ phách, lọc trong URL, "Earlier changes".
- Widget "What changed" trên Dashboard ở mọi không gian.
- `docs/features/activity.md`.

**Mockup có 3 chỗ sai, dữ liệu thật cho thấy:**
- 26/10/2026 là **thứ Hai**, không phải Chủ nhật.
- Tối 25/10: 14 agent được tạo rồi **xoá hẳn ngay** (Delete now), không phải "chuyển 13 vào thùng rác" — `deleted_at` và `purged_at` cùng một lúc.
- Đếm lịch sử từ `status_at` của tài liệu lỗi thì sai (cột được điền sau, ngày 25/10) — dùng `created_at`.

## 10. Vòng 2 — giao diện chưa ưng (2026-10-26)

> **Canvas vòng 2:** https://claude.ai/artifact/8iKQz2zzwvReUYDNd1uR7D — dữ liệu thật của tài khoản chính (Personal, 30 ngày: 171 thay đổi, 631 run, 297 lỗi) và của AgentForge Team (5 thay đổi trong 90 ngày).

**Chấm lại vòng 1: 25 / 40.** Lần trước tôi tự chấm 34 là quá tay. Số liệu đúng và ghi đủ, nhưng các điểm dưới đây đều yếu:
- Chữ dính: "Long Dang Nguyen**knowledge** base…". Vue bỏ mất dấu cách sau tên; lỗi này đã sửa.
- Câu đọc như log máy: "knowledge base X: created, then document added".
- Không có icon theo loại hay avatar, mọi dòng cùng cỡ.
- Dòng chữ dài tới 1.700 px.
- Bộ lọc chiếm 2 hàng.
- "Show all 2" bắt bấm thêm chỉ để thấy 2 việc.
- Ngày không có thay đổi vẫn lặp tiêu đề.
- Không có bức tranh chung của cả kỳ.

| | A · Feed | B · Tóm tắt + timeline | C · Theo đối tượng |
|---|---|---|---|
| Bố cục | Cột hẹp 760 px; icon theo loại; tên đối tượng in đậm; giờ bên phải; một nút "Filter" | Như A, thêm cột trái: tổng số thay đổi, số theo từng loại (bấm để lọc), số run, "Needs a look" | Mỗi agent / KB một thẻ, liệt kê việc đã xảy ra với nó; có nút "By day" |
| Ít dữ liệu (tổ chức) | Một dòng giữa trang trống | Cột tóm tắt vẫn cho bức tranh: "5 changes by 2 people" | Vài thẻ |
| Nhiều dữ liệu | Tốt | Tốt | 73 thẻ, thành một bức tường |
| Câu hỏi "hôm thứ Ba có gì" | ✓✓ | ✓✓ | ✗ |
| Câu hỏi "agent X bị đổi gì" | ✓ (lọc agent) | ✓ (lọc agent) | ✓✓ |

**Đề xuất: B.** Cả ba hướng dùng chung các thay đổi sau:
- **R2. Gộp theo ngày.** Gộp theo (ngày, người, loại) thay vì cửa sổ 30 phút. Câu viết theo kiểu con người: "Made 8 agents — Memory · Shop helper ×3…", "Ran 15 tests on Eval · Mailer — 8 passed in full; saved it 4 times, v2 → v5".
- **R3. Nhóm nhỏ không cần bấm.** Nhóm có từ 3 việc trở xuống hiện thẳng ra.
- **R4. Gộp chuỗi ngày yên lặng.** Các ngày liền nhau không có thay đổi nào gộp thành một dòng: "Oct 16 – Today · nothing changed · 31 runs, 18 failed →".
- **R5. Icon theo loại, cột hẹp.** Mỗi dòng có icon theo loại; khi ở trong tổ chức thì có thêm avatar. Cột nội dung rộng tối đa khoảng 760 px.
- **R6. Bỏ hàng chip.** Các loại nằm trong cột tóm tắt, kèm số đếm. Trên điện thoại, phần tóm tắt nằm trên đầu.
- **R7. "Needs a look".** Chỉ hiện khi có việc cần xem: run lỗi liên tục, tài liệu nạp lỗi, lịch chạy bị tạm dừng. Ví dụ thật: Meeting Summarizer lỗi cả 17 run từ 17/10 vì hết quota nhà cung cấp AI.

Chờ bạn chọn hướng và duyệt R2–R7. Giao diện vòng 1 (AC3) chưa commit.

### Vòng 2 — đã làm (2026-10-26), **chờ bạn duyệt ảnh trước / sau rồi mới commit giao diện**
- Bạn duyệt hướng B và R2–R7.
- Backend (đã commit): trang đầu của `GET /activity` có `summary`: số thay đổi theo loại / người và "Needs a look" (agent lỗi liên tiếp, tài liệu nạp lỗi, lịch chạy / callback bị Heedpilot tạm dừng). 18 test PG.
- Giao diện: hai cột; gộp theo (ngày, người, loại); câu kể theo từng đối tượng; chuỗi ngày yên lặng gộp một dòng; icon theo loại; mặc định 30 ngày.
- Sửa thêm: "Needs a look" tính tài liệu lỗi theo ngày thêm vào (cột `status_at` của tài liệu cũ bị điền hàng loạt ngày 25/10 nên không dùng được).
