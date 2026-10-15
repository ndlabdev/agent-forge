# Webhooks — phân tích và kế hoạch

> Created: 2026-10-15 · Trạng thái: **ĐÃ LÀM** W0–W4 (2026-10-15) theo các đề xuất ở §7 (gỡ webhook của API key, tắt webhook chưa dùng, băm token, mặc định không gửi cho chat). Tài liệu: [`features/webhooks.md`](features/webhooks.md), test case: [`features/webhooks-test-cases.md`](features/webhooks-test-cases.md).
> Phân tích bằng cách:
> - đọc toàn bộ: `api/v1/webhooks.py`, `_send_webhook_callback` trong `workers/tasks.py`, các model `agent_webhook` / `webhook_delivery` / `platform_key_webhook`, `api/v1/platform_keys.py`, giao diện `WebhookSettings` / `TriggerUrl` / `CallbackForm` / `WebhookDeliveries`;
> - đọc dữ liệu dev;
> - tái hiện độc lập lỗi kết nối HTTPS và lỗi chữ ký.
>
> Ký hiệu bằng chứng: **[thử]** đã tái hiện · **[dữ liệu]** thấy trong DB dev · **[code]** suy ra từ code.

## 1. Kết luận

"Webhook" trên nền tảng hiện là **ba thứ khác nhau**:

| | Là gì | Tình trạng |
|---|---|---|
| **Trigger URL** (vào) | URL có token bí mật; `POST {"task": "…"}` → chạy agent, không cần đăng nhập | Chạy được, nhưng hở về quyền và tiền, và gần như không dùng được với dịch vụ thật (chỉ nhận `{"task"}`). |
| **Callback** (ra) | Khi run của agent kết thúc → `POST` tới URL của bạn | **Hỏng**: mọi callback HTTPS thật đều thất bại; payload không có câu trả lời; chữ ký không kiểm được. |
| **Webhook của API key** (Developers) | Đăng ký URL nhận `run.completed` / `run.failed` cho một API key | **Chết**: chỉ có tạo / xem / xoá, **không có chỗ nào gửi đi**. |

**Nhận định:**
- **Không xoá** Trigger URL và Callback. Đây là cách duy nhất để nối agent với Zapier / Make / n8n / form / CI mà không phải viết code gọi API. Connect (MCP / A2A / API key) phục vụ lập trình viên, không thay được hai thứ này. Nhưng cả hai cần **sửa trước, nâng cấp sau**.
- **Xoá webhook của API key**: tính năng chết, trên dev có 0 dòng; khi người dùng đăng ký, họ tưởng mình sẽ nhận sự kiện nhưng thực tế không bao giờ nhận. Nếu sau này cần thì làm lại trên cùng bộ máy gửi của Callback, không phải một hệ thứ hai.

## 2. Hiện tại

### 2.1 Luồng

```
Tab Webhooks ─► GET /agents/{id}/webhooks
                 └─ chưa có → TỰ TẠO một webhook đang bật với token mới (gói trả phí)
              ─► PUT: callback_url (HTTPS, kiểm SSRF), callback_secret (mã hoá), events, is_active
              ─► POST /test: gửi payload mẫu tới URL (không ghim IP)

Trigger:  POST /api/v1/webhooks/{token}/trigger {"task"}   (không đăng nhập, 10 / phút / token)
            token đúng + agent còn + chủ còn hoạt động + credit CÁ NHÂN đủ + chưa đầy suất chạy
            → Run (của chủ webhook) → run_agent_task → 201 với run

Callback: run kết thúc (_finish_run, trừ run của eval), ngay trong worker đang chạy agent:
            SELECT webhook WHERE agent_id = … AND is_active        (không xét người chạy)
            check_ssrf → thay host bằng IP (chống DNS rebinding)
            payload {event, agent, run_id, task[:200], status, duration, output?, steps?, batch_id?}
            ký HMAC-SHA256(json.dumps(payload, sort_keys=True)) → X-Webhook-Signature
            POST một lần, timeout 10 s → ghi webhook_deliveries
```

### 2.2 Làm tốt — giữ lại

- Kiểm SSRF cho URL callback (lúc lưu, lúc test, lúc gửi), không theo redirect. [code]
- Secret callback được mã hoá AES-GCM, chỉ trả về 4 ký tự cuối. [code]
- Trigger có giới hạn tần suất theo token, khoá advisory khi đếm suất chạy, kiểm credit trước. [code]
- Có nhật ký gửi (`webhook_deliveries`) và nút Test hiện request / response. [code]
- Run của eval không bắn callback. [code]

### 2.3 Dữ liệu dev [dữ liệu]

- **29 webhook, cả 29 đang bật**, chỉ 5 cái có callback URL; tổng cộng 97 lần trigger. Phần lớn được tạo chỉ vì ai đó *mở tab*.
- `webhook_deliveries`:
  - **28 / 28 callback `run.success` thật đều lỗi** `CERTIFICATE_VERIFY_FAILED: IP address mismatch` (thêm 1 `run.error` cũng vậy);
  - nút Test thì thành công 9 / 11 lần.
- `platform_key_webhooks`: 0 dòng.

## 3. Vấn đề

Ký hiệu mức: 🔴 rủi ro thật / hỏng · 🟠 sai hoặc gây hiểu lầm · 🟡 thiếu.

### 3.1 Callback (ra)

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| C1 | 🔴 | **Mọi callback HTTPS thật đều thất bại.** Để chống DNS rebinding, code thay host bằng IP rồi gửi `https://<ip>/…` với header `Host`. TLS kiểm chứng chỉ theo IP (hoặc server từ chối vì thiếu SNI) → lỗi. Mà URL **bắt buộc HTTPS** → callback không bao giờ tới được. | [dữ liệu] 28/28 · [thử] `example.com` ghim IP → handshake lỗi, bình thường → 200 |
| C2 | 🔴 | **Nút Test nói dối**: Test không ghim IP nên thành công, người dùng tin mọi thứ ổn, còn callback thật thì lỗi. | [dữ liệu] Test 9 ✓ / thật 0 ✓ |
| C3 | 🟠 | **Payload không có câu trả lời**: chỉ có `task[:200]`, `status`, `output` (khi có structured output). Payload Test lại có `"result": "Test successful"` → người dùng tưởng sẽ nhận `result`. Không có `error_message` khi run lỗi. | [code] |
| C4 | 🟠 | **Chữ ký không kiểm được**: ký trên `json.dumps(payload, sort_keys=True)`, nhưng body gửi đi là JSON khác (thứ tự khoá, khoảng trắng, `é` → `é`). Bên nhận tính HMAC trên raw body sẽ không khớp. Chữ ký không có thời điểm → gửi lại (replay) được mãi. | [thử] `signed == sent: False` |
| C5 | 🔴 | **Agent của tổ chức**: tìm webhook theo `agent_id` mà không xét người chạy. Hai thành viên cùng đặt callback → `scalar_one_or_none` lỗi → **không ai nhận gì**. Một thành viên đặt callback → **nhận task / kết quả của run do thành viên khác chạy**. | [code] |
| C6 | 🟠 | **Gửi ngay trong worker chạy agent**, một lần, timeout 10 s: endpoint chậm thì chiếm suất worker; lỗi tạm thời (503, timeout) mất luôn, không thử lại. | [code] |
| C7 | 🟠 | **Bắn cho mọi run kết thúc của agent**, kể cả run con của bước / giao việc (là run của agent khác) và mỗi tin nhắn chat. Không lọc theo nguồn. | [code] |
| C8 | 🟡 | URL lỗi mãi thì không tự tắt, không báo; không có nút gửi lại một lần đã lỗi. | [code] |

### 3.2 Trigger (vào)

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| T1 | 🔴 | **Rời / bị xoá khỏi tổ chức vẫn trigger được agent của tổ chức** (chỉ kiểm chủ webhook còn hoạt động), run chạy bằng **credit của tổ chức**. Giống lỗi đã sửa ở Schedule. | [code] |
| T2 | 🟠 | Kiểm credit và giới hạn suất chạy theo **gói và credit cá nhân**, kể cả với agent của tổ chức (run thật trừ quỹ tổ chức) → cho qua sai hoặc chặn sai. Không kiểm gói: hạ xuống Free vẫn trigger được. | [code] |
| T3 | 🟠 | **Mở tab là tạo URL trigger đang bật**: `GET` tự tạo webhook `is_active = true`. 29/29 webhook trên dev đang bật, phần lớn không ai định dùng. Token lưu dạng thô trong DB. | [code] + [dữ liệu] |
| T4 | 🟠 | **Chỉ nhận `{"task": "…"}`**: GitHub, Stripe, Typeform, Zapier… gửi JSON của họ → bị 422. Muốn dùng phải có lớp trung gian. | [code] |
| T5 | 🟡 | Không có `Idempotency-Key`: bên gửi tự thử lại (Zapier, GitHub…) → chạy hai lần, tốn hai lần credit. | [code] |
| T6 | 🟡 | Bên gọi không lấy được kết quả (xem run cần đăng nhập), nên phải dựa vào callback — mà callback đang hỏng (C1). | [code] |

### 3.3 Webhook của API key

| # | Mức | Vấn đề |
|---|---|---|
| P1 | 🟠 | Có model, API, giao diện ở Developers, nhưng **không có code gửi**. Người dùng đăng ký và chờ mãi. 0 dòng trên dev. |

## 4. Hướng đi

### 4.1 Callback

- **Ghim IP mà vẫn đúng TLS** (C1): kết nối tới IP đã kiểm SSRF, nhưng đặt SNI và kiểm chứng chỉ theo **tên miền** (`extensions={"sni_hostname": host}` của httpx), dùng một helper chung cho mọi request ra ngoài (`tools/_ssrf`). Nút Test đi **đúng đường** đó (C2).
- **Payload v2** (C3):
  - giữ các trường cũ;
  - thêm `result` (≤ 20.000 ký tự, kèm `result_truncated`) và `error`;
  - thêm `run_url`, `source` (`api` / `chat` / `schedule` / `trigger` / `widget`…), `user_id` của người chạy.
- **Chữ ký mới** (C4): header `X-AgentForge-Signature: t=<unix>,v1=<hmac_sha256(secret, "<t>.<raw body>")>`, ký **đúng các byte được gửi**, và bên nhận từ chối khi `t` lệch quá 5 phút. Header cũ `X-Webhook-Signature` giữ một thời gian, tính lại trên raw body. Tài liệu kèm mẫu kiểm chữ ký (Python / Node).
- **Đúng người** (C5): webhook là của (agent, người). Run chỉ bắn webhook của **người đã chạy run đó**.
- **Gửi ngoài worker, có thử lại** (C6, C8):
  - task Celery `deliver_webhook` trên hàng đợi `notifications`;
  - thử lại khi 5xx / timeout / lỗi mạng: 1 phút, 5 phút, 30 phút, 2 giờ, 6 giờ;
  - không thử lại khi 4xx (trừ 408 / 429);
  - mỗi lần gửi có `X-AgentForge-Delivery: <id>` để bên nhận bỏ trùng;
  - **20 lần thất bại liên tiếp → tự tắt callback** và báo một lần;
  - nhật ký có nút **Gửi lại**.
- **Chỉ run cấp cao nhất** (C7): bỏ run con của bước / giao việc; chọn được nguồn (mặc định: mọi nguồn trừ chat).

### 4.2 Trigger

- **Quyền** (T1): cùng quy tắc `can_use_agent` như Schedule; rời / bị xoá khỏi tổ chức → tắt webhook trên agent của tổ chức.
- **Tiền** (T2): kiểm theo quỹ và gói thật của run (tổ chức hay cá nhân); gói Free → 403.
- **Không tự bật** (T3): mở tab không tạo gì; bấm **Enable** mới tạo token. Migration tắt các webhook *chưa từng được trigger và không có callback*.
- **Nhận JSON bất kỳ** (T4): body có `task` thì dùng như cũ; nếu không, dùng **mẫu task** của webhook với `{{payload}}` (toàn bộ JSON, cắt 8.000 ký tự) và `{{payload.a.b}}` (một trường). Thay chuỗi, không thực thi gì. Giới hạn body 64 KB.
- **Không chạy hai lần** (T5): header `Idempotency-Key` → cùng khoá trong 24 giờ trả lại đúng run cũ.
- **Chờ kết quả** (T6, tuỳ chọn): `?wait=30` → chờ tối đa 30 s; xong thì trả luôn `result`, chưa xong thì trả 202 kèm run id.
- Token: giữ hiển thị như hiện nay (đổi được bằng Regenerate). Băm token trong DB để lộ DB không đồng nghĩa lộ quyền trigger. Đây là quyết định của bạn (mục 7).

### 4.3 Webhook của API key

Gỡ (model, API, giao diện Developers, bảng) — xem mục 7.

## 5. Các phase

Mỗi phase: test tự động → rà soát bảo mật / tối ưu → chạy thật trên tài khoản chính (thao tác trên trình duyệt; callback gửi tới một endpoint HTTPS cục bộ do test dựng lên, không gửi ra ngoài) → commit.

| Phase | Việc | Ước lượng | Cổng |
|---|---|---|---|
| **W0 — Sửa cho chạy được, chặn rủi ro** | C1 ghim IP đúng TLS (helper chung), Test đi cùng đường; C5 đúng người; T1 quyền + tắt khi rời tổ chức; T2 quỹ / gói thật; T3 không tự bật + migration | 1 ngày | Callback HTTPS tới chứng chỉ thật thành công; thành viên A không nhận run của B; rời tổ chức → trigger 404, không trừ credit tổ chức; mở tab không tạo token |
| **W1 — Gửi đáng tin** | Payload v2, chữ ký mới (+ header cũ đúng), gửi qua Celery có thử lại, id lần gửi, tự tắt sau 20 lỗi, Gửi lại, chỉ run cấp cao nhất | 1 ngày | Bên nhận kiểm chữ ký trên raw body; 503 hai lần rồi 200 → nhận đúng một lần, cùng delivery id; worker chạy agent không chờ HTTP |
| **W2 — Trigger hữu ích** | JSON bất kỳ + mẫu task; `Idempotency-Key`; `?wait=` | 0,5–1 ngày | Gửi payload kiểu GitHub → agent nhận task đã điền; gửi lại cùng khoá → cùng một run, trừ credit một lần |
| **W3 — Gỡ webhook của API key** | Gỡ model, API, giao diện, bảng (sao lưu trước); tài liệu | 0,5 ngày | Không còn tham chiếu; test đạt |
| **W4 — Giao diện + tài liệu** | Tab Webhooks: Enable / Disable, mẫu task + xem trước, chọn nguồn, nhật ký có Gửi lại và lý do lỗi, mẫu code kiểm chữ ký; `docs/features/webhooks.md`, bộ test case | 0,5–1 ngày | Trình duyệt: bật, cấu hình, test, nhận callback, gửi lại |

Tổng: **khoảng 3,5–4,5 ngày.** W0 là bắt buộc (đang hỏng / hở); các phase còn lại tăng giá trị.

## 6. Kiểm thử

- **TLS:** máy chủ HTTPS cục bộ với chứng chỉ tự ký cho `hook.test` (CA tin cậy trong test) → callback ghim IP thành công; tên miền trỏ tới IP nội bộ → bị chặn; redirect → không theo.
- **Chữ ký:** HMAC trên raw body khớp; `t` lệch 6 phút → mẫu kiểm từ chối; ký tự Unicode / lồng nhau.
- **Thử lại:** 503 → 503 → 200 = 3 lần gửi, cùng `X-AgentForge-Delivery`; 400 → không thử lại; 20 lỗi liên tiếp → tự tắt, 1 thông báo; Gửi lại tạo lần gửi mới.
- **Đúng người / tổ chức:** A và B cùng đặt callback trên agent tổ chức → mỗi người chỉ nhận run của mình; B rời → trigger của B 404, webhook của B tắt.
- **Tiền:** agent tổ chức với quỹ tổ chức 0 → 402; tài khoản Free → 403; đầy suất chạy theo gói tổ chức → 429.
- **Trigger:** JSON lạ + mẫu task; `{{payload.a.b}}` thiếu → chuỗi rỗng; body > 64 KB → 413; `Idempotency-Key` trùng / khác; `wait` xong kịp / không kịp.
- **Không bắn:** run của eval, run con của bước, chat (khi bỏ chọn).
- **Trình duyệt:** bật, đổi URL, Test (đúng đường), xem nhật ký, Gửi lại, Regenerate, Disable.

## 7. Cần bạn quyết định

1. **Gỡ webhook của API key** (tính năng chết, 0 dòng) *(đề xuất)*, hay làm cho nó gửi thật?
2. **Migration tắt các webhook chưa từng dùng** (chưa trigger lần nào, không có callback) *(đề xuất)*? Ai đã dùng thì giữ nguyên.
3. **Băm trigger token trong DB?** Khi đó URL chỉ hiện **một lần** lúc tạo / Regenerate (giống API key). An toàn hơn, nhưng đổi thói quen *(đề xuất: có)*.
4. **Callback cho tin nhắn chat** mặc định tắt *(đề xuất)*, hay giữ như hiện nay (mọi run)?
5. **Thứ tự:** làm W0 ngay (đang hỏng / hở) rồi W1–W4 *(đề xuất)*, hay chỉ W0?
