# Tổ chức & Team — phân tích tận gốc và kế hoạch nâng cấp

> Created: 2026-10-17 · **Bản 2** (bản 1 cùng ngày, xem §0) · Trạng thái: **XONG O0–O5** (còn lại §9.5) — quyết định §11: theo đề xuất (2026-10-17). O0 xong (F9–F16) · O1 xong (F1–F8, F17, F20) · O2 xong (minh bạch) · rà soát sau O2 (§9.1) · O3a xong (lời mời) · O3b xong (chuyển quyền sở hữu) · O3c xong (xoá tổ chức) · O3 xong (O3a–O3f) · O4 xong (O4a–O4d: Usage, KB, prompt, step) · O5 xong (tài liệu: [`features/organizations.md`](features/organizations.md), [`organizations-test-cases.md`](features/organizations-test-cases.md)). Còn lại: §9.5.
>
> Ký hiệu bằng chứng: **[thử]** đã tái hiện trên Postgres thật · **[code]** đọc code, chưa chạy · **[dữ liệu]** DB dev.

## 0. Bản 1 thiếu gì, và cách làm bản này

**Bản 1 tìm đúng các lỗi lớn nhưng vẫn rời rạc:**
- chỉ đi qua khoảng một nửa số hành động trên agent;
- chưa xét bộ nhớ, phê duyệt, marketplace, xuất agent, analytics, API key, và dữ liệu còn lại sau khi rời tổ chức;
- chưa chỉ ra nguyên nhân gốc chung;
- chưa có bảng quyền đầy đủ cho từng vai trò.

**Bản này làm lại có hệ thống:**
1. **Kiểm kê toàn bộ:** 56 endpoint mở một agent (13 file); mọi tài nguyên mang `org_id` (agent, secret, custom tool, MCP server, knowledge base, prompt template, credit transaction); mọi chỗ dùng `users.active_org_id`; vòng đời tổ chức (tạo, mời, vào, đổi vai trò, rời, bị xoá, xoá tổ chức, xoá tài khoản); lúc chạy (registry tool, secret, phê duyệt, bộ nhớ, thanh toán); giao diện.
2. **Tái hiện bằng hai bài thử tạm** (đã xoá) trên Postgres thật, với chủ, 2 thành viên và 1 người ngoài: **24 nhận định**, trong đó 22 tái hiện được.
   - 2 nhận định **sai** và đã đính chính (§6):
     - người tạo agent đọc sự thật cá nhân qua `/memories/people`: sai đường; đọc qua `/memories?kind=person` thì **đúng**;
     - thành viên mất secret của mình khi rời: sai, họ vẫn giữ (và còn sửa được, xem F14).
3. **Gom lỗi theo nguyên nhân gốc** (§2), rồi thiết kế mô hình quyền đầy đủ: mỗi ô của bảng quyền đều có quy tắc (§7).

## 1. Kết luận

**Nên giữ tính năng.** Nhưng bản chất hiện tại là **một tài khoản cá nhân có "nhãn tổ chức"**, chưa phải một hệ thống nhiều người dùng có phân quyền: quyền chỉ có hai mức (chủ / không phải chủ), "nhìn thấy được" là "làm được tất cả", và tài nguyên của tổ chức lại thuộc về **người tạo**.

Hậu quả, tất cả đã tái hiện:
- người được gán để *dùng* một agent thì **sửa, xoá, công khai, xuất** được agent đó;
- thành viên **ghi đè, xoá secret** của tổ chức;
- **người đã rời tổ chức** vẫn sửa được secret và custom tool mà tổ chức đang dùng;
- thành viên **tự duyệt** các thao tác mà chủ yêu cầu phải duyệt;
- thành viên tạo agent **đọc được thông tin cá nhân của đồng nghiệp** trong bộ nhớ agent;
- lời mời không bao giờ tới được người nhận.

**Sửa từng lỗi riêng lẻ sẽ không bền**, vì cả 23 lỗi bắt nguồn từ 6 nguyên nhân gốc (§2). Kế hoạch sửa ở tầng gốc: một mô hình quyền, một điểm kiểm tra quyền, phạm vi tổ chức lấy theo tài nguyên, và tổ chức sở hữu tài nguyên của tổ chức. Giao diện hiển thị đúng bảng quyền mà server kiểm, để thành viên biết rõ mình được làm gì.

## 2. Nguyên nhân gốc

### RC1 — Không có mô hình phân quyền: "nhìn thấy được" = "làm được mọi thứ"

- Mỗi endpoint tự kiểm theo cách riêng. Phần lớn chỉ hỏi "người này có mở được tài nguyên không" (`get_owned_agent`, `_visibility_filter`, `_get_owned_custom_tool`), rồi cho làm mọi hành động.
- `core/permissions.py` có 4 vai trò và 14 quyền, nhưng `require_org_permission` **không được dùng ở đâu**. `GET /orgs/roles` lại trả bảng quyền đó cho giao diện, tức là **mô tả những quyền không hề được kiểm**.
- Lời mời gán vai trò `member`, một giá trị không nằm trong hệ thống vai trò.
- → Các lỗi F1–F8, F11, F17.

### RC2 — "Tổ chức đang chọn trên giao diện" bị dùng làm phạm vi bảo mật

`users.active_org_id` là lựa chọn hiển thị, đổi khi người dùng bấm chuyển tổ chức. Nhưng nó lại quyết định:
- tool và secret nào được giải lúc chạy (`tools/registry`, `custom_tool_executor`, `browser`);
- secret nào sửa được;
- tài nguyên mới được tạo vào đâu;
- API key hành xử ra sao. API key **không gắn với tổ chức** nên đi theo lựa chọn trên trình duyệt [code].

Vì vậy cùng một agent hay một API key cho kết quả khác nhau tuỳ người dùng đang chọn gì trên một tab khác. → F9, F10, F15.

### RC3 — Tài nguyên của tổ chức thuộc về *người tạo*, không thuộc về tổ chức

`org_id` chỉ là nhãn; quyền gắn với `user_id`, tức người tạo. Hệ quả:
- **người tạo giữ quyền sửa sau khi đã rời** tổ chức (secret, custom tool, MCP server);
- chủ tổ chức **không gán được** agent do thành viên tạo (`assign` đòi `Agent.user_id == chủ`);
- **người tạo agent thấy sự thật cá nhân của mọi người**, còn chủ tổ chức thì không;
- knowledge base "của tổ chức" chỉ người tạo thấy.

→ F12–F16, F18.

### RC4 — Chia sẻ ngầm và không nhất quán

- Secret tạo khi đang chọn tổ chức thì **tự động** của tổ chức; knowledge base tự gắn `org_id` nhưng không chia sẻ.
- Agent, custom tool, MCP server: chia sẻ khi bật tuỳ chọn.
- Mỗi loại một quy tắc, người dùng không đoán được. → F10, F18.

### RC5 — Vòng đời thiếu bước

- Lời mời không có đường tới người nhận.
- Không chuyển được quyền sở hữu.
- Xoá tổ chức không huỷ Stripe.
- Rời hoặc bị xoá chỉ dừng lịch chạy, webhook và widget, **không thu hồi quyền sửa** trên tài nguyên đã tạo, **không thu hồi dữ liệu** của tổ chức (run, kết quả).

→ F19–F23, cộng F12–F14.

### RC6 — Không có lớp minh bạch

- Thành viên không biết mình được làm gì; giao diện hiện mọi tab và nút như nhau.
- Chủ không biết ai có quyền gì trên agent nào, và ai đang tiêu quỹ chung.
- Đổi vai trò được lưu và ghi nhật ký nhưng không có tác dụng: **giao diện nói một đằng, server làm một nẻo.**

## 3. Các tác nhân và tài nguyên

**Tác nhân:**
- Chủ tổ chức; thành viên theo vai trò (hiện có `member`, `admin`, `editor`, `viewer`, nhưng không khác nhau);
- người được gán một agent; người tạo một tài nguyên;
- người đã rời / bị xoá;
- người ngoài (khách widget, người gọi webhook, người gọi A2A/MCP qua API key).

**Tài nguyên của tổ chức:**
- agent và mọi thứ gắn với nó: cấu hình, phiên bản, ví dụ, ghi chú bộ nhớ, sự thật về từng người, knowledge base gắn kèm, lịch chạy, webhook, widget, bộ eval, optimize, connect, phê duyệt;
- secret, custom tool, MCP server, knowledge base, prompt template;
- quỹ credit, gói, Stripe;
- run, chat và kết quả trên agent của tổ chức;
- nhật ký hoạt động.

## 4. Hiện trạng: ai làm được gì (đã đo)

`✅` làm được · `❌` bị chặn · `—` không áp dụng. Cột "Được gán" là thành viên được gán agent, vai trò nào cũng như nhau.

| Hành động trên **agent của tổ chức** | Chủ | Người tạo (thành viên) | Được gán | Thành viên khác | Đã rời |
|---|---|---|---|---|---|
| Xem cấu hình (prompt, tool…) | ✅ | ✅ | ✅ | ❌ | ❌ |
| Chạy, chat, Deep Research | ✅ | ✅ | ✅ | ❌ | ❌ |
| Lịch chạy, webhook, widget (chạy nền, trừ quỹ chung) | ✅ | ✅ | ✅ [thử] | ❌ | dừng ✅ |
| Sửa cấu hình, phiên bản, ví dụ, optimize | ✅ | ✅ | **✅** [thử] | ❌ | ❌ |
| Ghi chú bộ nhớ (vào prompt của mọi người) | ✅ | ✅ | **✅** [thử] | ❌ | ❌ |
| Đọc sự thật cá nhân về **người khác** | **❌** [thử] | **✅** [thử] | ❌ | ❌ | ❌ |
| Xoá agent | ✅ | ✅ | **✅** [thử] | ❌ | ❌ |
| Công khai lên marketplace (lộ prompt cho mọi người) | ✅ | ✅ | **✅** [thử] | ❌ | ❌ |
| Xuất cấu hình đầy đủ | ✅ | ✅ | **✅** [thử] | ❌ | ❌ |
| Analytics (run, chi phí, lỗi của **mọi người**) | ✅ | ✅ | **✅** [thử] | ❌ | ❌ |
| Gán cho thành viên | chỉ agent **chủ** tạo [thử] | ❌ | ❌ | ❌ | ❌ |
| Duyệt thao tác nguy hiểm trong run của mình | ✅ | ✅ | **✅ tự duyệt** [code] | — | — |
| Xem run của **người khác** trên agent này | ❌ | ❌ | ❌ | ❌ | — |
| Xem run **của mình** sau khi rời | — | — | — | — | **✅** [thử] |

| **Tài nguyên dùng chung** | Chủ | Người tạo | Thành viên khác | Đã rời (là người tạo) |
|---|---|---|---|---|
| Secret của tổ chức: dùng lúc chạy | ✅* | ✅* | ✅* | ❌ |
| Secret: sửa giá trị, xoá, bật/tắt | ✅ | ✅ | **✅** [thử] | **✅ vẫn sửa được** [thử] |
| Custom tool của tổ chức: dùng | ✅* | ✅* | ✅* | ❌ |
| Custom tool: sửa (đổi URL) | **❌** | ✅ | ❌ | **✅ vẫn sửa được** [thử] |
| MCP server của tổ chức: sửa | ❌ | ✅ | ❌ | **✅** [code] |
| Knowledge base "của tổ chức" | ❌ | ✅ | ❌ | ✅ |

\* "Dùng" tính theo **tổ chức đang chọn trên giao diện**, không theo agent (RC2). Vì vậy agent *cá nhân* cũng dùng được, và đây là đường rò rỉ của F10.

| **Quản trị tổ chức** | Chủ | Thành viên (mọi vai trò) |
|---|---|---|
| Xem danh sách thành viên | ✅ | ❌ [thử] |
| Mời, xoá, đổi vai trò | ✅ (đổi vai trò không có tác dụng) | ❌ |
| Thanh toán, nâng gói | ✅ | ❌ |
| Xem ai tiêu quỹ chung | ❌ (không có trang) | ❌ |
| Tạo agent của tổ chức (trừ quỹ chung) | ✅ | ✅ không kiểm tra [thử] |
| Chuyển quyền sở hữu | ❌ (không có) | — |

## 5. Danh mục lỗi theo nguyên nhân gốc

| # | Mức | Lỗi | Bằng chứng | Gốc |
|---|---|---|---|---|
| F1 | 🔴 | Được gán = sửa và xoá agent | [thử] `PUT` 200, `DELETE` 204 | RC1 |
| F2 | 🔴 | Được gán = công khai lên marketplace, lộ prompt cho mọi người dùng nền tảng | [thử] `is_public` 200 | RC1 |
| F3 | 🟠 | Được gán = xuất toàn bộ cấu hình | [thử] 200 | RC1 |
| F4 | 🔴 | Được gán = thêm ghi chú bộ nhớ, đưa chỉ dẫn vào prompt của **mọi** thành viên (lưu với `source="owner"`) | [thử] 201 | RC1 |
| F5 | 🟠 | Được gán = analytics của mọi người (số run, chi phí, `run_id` và lỗi của run người khác) | [thử] | RC1 |
| F6 | 🟠 | Được gán = tạo lịch chạy, webhook, widget, chạy nền không giới hạn trên quỹ chung | [thử] 201 | RC1 |
| F7 | 🔴 | Thành viên tự duyệt thao tác mà agent tổ chức yêu cầu phải duyệt (`ApprovalRequest.user_id = run.user_id`) | [code] `engine.py:1207`, `tasks.py:831` | RC1 |
| F8 | 🟠 | Thành viên nào cũng tạo được agent của tổ chức, trừ quỹ chung | [thử] 201 | RC1 |
| F9 | 🟠 | Tool, secret, MCP lúc chạy theo tổ chức đang chọn: agent tổ chức chạy nền **thiếu tool** khi chủ đang ở chế độ cá nhân | [code] `registry._get_user_org_id` | RC2 |
| F10 | 🔴 | Secret của tổ chức bị lấy ra qua custom tool *cá nhân* (`https://<site của họ>/?k={{ORG_KEY}}`) | [code] `_resolve_secrets` | RC2 |
| F11 | 🔴 | Thành viên ghi đè, xoá, tắt secret của tổ chức | [thử] 200 | RC1 |
| F12 | 🔴 | **Người đã rời** vẫn đổi được URL custom tool của tổ chức, dữ liệu run của tổ chức chảy về họ | [thử] 200 | RC3, RC5 |
| F13 | 🔴 | Người đã rời vẫn sửa được MCP server của tổ chức | [code] `mcp_servers.py` | RC3, RC5 |
| F14 | 🔴 | Người đã rời vẫn sửa được secret mà tổ chức đang dùng | [thử] 200 | RC3, RC5 |
| F15 | 🟠 | Secret tạo khi đang chọn tổ chức tự động của tổ chức; tổ chức giữ cả secret cá nhân của người đã rời | [thử] | RC2, RC4 |
| F16 | 🔴 | Thành viên tạo agent tổ chức đọc được **sự thật cá nhân của đồng nghiệp** (kể cả chủ); chủ thì không đọc được | [thử] | RC3 |
| F17 | 🟠 | Đổi vai trò không có tác dụng; `/orgs/roles` mô tả quyền không được kiểm; lời mời gán `member`, vai trò ngoài hệ thống | [thử] [code] | RC1, RC6 |
| F18 | 🟡 | Knowledge base có `org_id` nhưng không chia sẻ; mỗi tài nguyên một kiểu chia sẻ | [code] | RC4 |
| F19 | 🔴 | Lời mời không tới người nhận: không email, không link, không token; không có trang "lời mời của tôi"; email phân biệt hoa thường | [thử] | RC5 |
| F20 | 🟠 | Chủ không gán được agent thành viên tạo; lại "gán" được agent cá nhân (vô tác dụng) | [thử] 404 / 201 | RC3 |
| F21 | 🟠 | Không chuyển được quyền sở hữu, dù thông báo khi xoá tài khoản bảo làm vậy | [code] | RC5 |
| F22 | 🟠 | Xoá tổ chức không huỷ Stripe; credit còn lại mất không cảnh báo | [code] | RC5 |
| F23 | 🟡 | Người đã rời vẫn đọc run và kết quả của agent tổ chức; chủ không thấy run của thành viên; thành viên không thấy nhóm | [thử] | RC5, RC6 |

## 6. Đã kiểm, **không** phải lỗi, hoặc đã đính chính

- **Bộ nhớ:** sự thật về một người chỉ nhắc lại cho chính người đó; khách widget và người dùng API key không có bộ nhớ cá nhân (M0–M4). Lỗi duy nhất là *ai được đọc* (F16).
- **Đính chính 1:** thành viên tạo agent đọc sự thật cá nhân qua `/memories/people`: **sai**, endpoint đó chỉ trả nhãn và số lượng. Qua `/memories?kind=person&subject=…` thì **đúng** (F16).
- **Đính chính 2:** "thành viên mất secret của mình khi rời": **sai**. Họ vẫn thấy và sửa được (qua `user_id`), và chính điều đó lại là lỗi F14.
- Thanh toán của tổ chức: chỉ chủ. Nhật ký hoạt động có kiểm thành viên. `switch_org` có kiểm. Không xoá được tài khoản khi còn sở hữu tổ chức.
- Chat và run: mỗi người chỉ thấy của mình. Phê duyệt chỉ người được giao mới quyết định được (vấn đề là giao *cho ai*, F7).
- Gói và quỹ của agent tổ chức: thống nhất `plan_of` (`dd45b03`).
- Rời / bị xoá: dừng lịch chạy, webhook, widget (I3, G0); `own_agents` không còn quyền trên agent đã tạo.

## 7. Mô hình đích

### 7.1 Năm nguyên tắc

1. **Tổ chức sở hữu tài nguyên của tổ chức.** Người tạo chỉ được ghi lại (`created_by`); quyền đến từ **vai trò** và **quyền trên từng agent**, không đến từ việc đã tạo. Rời tổ chức thì mất mọi quyền trên tài nguyên của tổ chức.
2. **Một điểm kiểm tra quyền:** `authorize(user, action, resource)`. Phạm vi tổ chức lấy từ **tài nguyên** (`resource.org_id`), không từ lựa chọn trên giao diện. Endpoint chỉ gọi hàm này; hành động chưa khai báo thì **từ chối**.
3. **Ít quyền nhất:** quyền mặc định là thấp nhất; chia sẻ phải tường minh, không bao giờ ngầm.
4. **Lúc chạy theo agent:** tool, secret và MCP của run là của **tổ chức sở hữu agent**. `active_org_id` chỉ còn là lựa chọn hiển thị.
5. **Minh bạch:** giao diện đọc **cùng một bảng quyền** với server. Ai cũng thấy mình làm được gì, không làm được gì và vì sao. Chủ và admin thấy ai có quyền gì.

### 7.2 Vai trò (cấp tổ chức)

| Vai trò | Dành cho | Tóm tắt |
|---|---|---|
| **Owner** (1 người) | người chịu trách nhiệm, trả tiền | mọi quyền; thanh toán; chuyển quyền sở hữu; xoá tổ chức |
| **Admin** | người quản lý nhóm | quản lý thành viên (dưới admin), mọi agent và tài nguyên của tổ chức; xem chi tiêu và run của mọi người |
| **Member** | người xây agent | tạo agent của tổ chức (thành người quản lý agent đó); dùng agent được chia sẻ; dùng tài nguyên chung trong agent của tổ chức |
| **Viewer** | người chỉ dùng | chỉ dùng agent được chia sẻ; không tạo, không chạy nền |

### 7.3 Quyền trên từng agent

Thay "gán" bằng **chia sẻ có mức**, cột `level` trong `agent_assignments`:

| Mức | Gồm |
|---|---|
| **Use** | xem mô tả; chạy, chat, Deep Research; xem run và kết quả **của mình**; chấm điểm câu trả lời của mình |
| **Use + Automate** | thêm: lịch chạy, webhook, widget của **mình** (chạy nền, trừ quỹ chung) |
| **Manage** | thêm: xem và sửa cấu hình (prompt, tool, model, phiên bản, ví dụ, ghi chú bộ nhớ, knowledge base gắn kèm, eval, optimize, connect, chính sách phê duyệt); xem run và analytics của **mọi người** trên agent; chia sẻ agent; duyệt các yêu cầu phê duyệt |

- Owner và admin có **Manage** trên mọi agent của tổ chức.
- Member tạo agent thì có **Manage** trên agent đó (ghi lại như một lượt chia sẻ, để admin thu hồi được).
- Viewer chỉ được **Use**, không bao giờ Automate hay Manage.

### 7.4 Bảng quyền đầy đủ (đích)

✅ được · ❌ không · "agent" = agent cụ thể với mức quyền ở §7.3.

**A. Quản trị tổ chức**

| Hành động | Owner | Admin | Member | Viewer |
|---|---|---|---|---|
| Xem tên, vai trò của thành viên | ✅ | ✅ | ✅ | ✅ |
| Xem email thành viên | ✅ | ✅ | ❌ (§11) | ❌ |
| Mời (chọn vai trò ≤ của mình); gửi lại, thu hồi lời mời | ✅ | ✅ (tới Member) | ❌ | ❌ |
| Đổi vai trò, xoá thành viên | ✅ | ✅ (dưới Admin) | ❌ | ❌ |
| Chuyển quyền sở hữu | ✅ | ❌ | ❌ | ❌ |
| Thanh toán, gói, mua credit | ✅ | ❌ | ❌ | ❌ |
| Xem quỹ còn lại | ✅ | ✅ | ✅ | ✅ |
| Xem chi tiêu theo người và theo agent | ✅ | ✅ | chỉ của mình | chỉ của mình |
| Xem nhật ký hoạt động | ✅ | ✅ | ✅ | ✅ |
| Xoá tổ chức | ✅ | ❌ | ❌ | ❌ |
| Rời tổ chức | ❌ (chuyển quyền trước) | ✅ | ✅ | ✅ |

**B. Agent của tổ chức**

| Hành động | Owner / Admin | Manage | Use + Automate | Use | Không được chia sẻ |
|---|---|---|---|---|---|
| Tạo agent của tổ chức | ✅ | — | Member ✅ / Viewer ❌ | — | — |
| Thấy agent trong danh sách | ✅ | ✅ | ✅ | ✅ | ❌ |
| Xem prompt, tool, cấu hình | ✅ | ✅ | ❌ (§11) | ❌ | ❌ |
| Chạy, chat, Deep Research | ✅ | ✅ | ✅ | ✅ | ❌ |
| Lịch chạy, webhook, widget của mình | ✅ | ✅ | ✅ | ❌ | ❌ |
| Sửa cấu hình, phiên bản, ví dụ, eval, optimize, connect | ✅ | ✅ | ❌ | ❌ | ❌ |
| Ghi chú bộ nhớ (vào prompt của mọi người) | ✅ | ✅ | ❌ | ❌ | ❌ |
| Gắn knowledge base, đổi chính sách phê duyệt | ✅ | ✅ | ❌ | ❌ | ❌ |
| Duyệt yêu cầu phê duyệt trong run của **người khác** | ✅ | ✅ | ❌ | ❌ | ❌ |
| Chia sẻ, đổi mức chia sẻ | ✅ | ✅ (tới Manage) | ❌ | ❌ | ❌ |
| Xem run và analytics của mọi người trên agent | ✅ | ✅ | chỉ của mình | chỉ của mình | ❌ |
| Xoá agent | ✅ | ✅ | ❌ | ❌ | ❌ |
| Công khai lên marketplace, xuất cấu hình | ✅ | ❌ | ❌ | ❌ | ❌ |
| Đọc sự thật cá nhân của **người khác** | ❌ | ❌ | ❌ | ❌ | ❌ |
| Xoá toàn bộ sự thật về một người (khi người đó yêu cầu) | ✅ | ❌ | ❌ | ❌ | ❌ |

- **Phê duyệt:** yêu cầu phê duyệt trong run của một người không có Manage được gửi cho **những người có Manage** trên agent. Người có Manage tự duyệt run của chính mình như hiện nay.
- **Sự thật cá nhân:** không ai đọc được sự thật về người khác, kể cả owner. Mỗi người tự xem và xoá của mình. Owner chỉ được *xoá* (không đọc) để đáp ứng yêu cầu xoá dữ liệu.

**C. Tài nguyên dùng chung của tổ chức**

| Hành động | Owner / Admin | Member | Viewer |
|---|---|---|---|
| Secret của tổ chức: thấy tên | ✅ | ✅ | ❌ |
| Secret: tạo, sửa, xoá, bật/tắt | ✅ | ❌ | ❌ |
| Secret: được giải lúc chạy | chỉ trong run của **agent tổ chức** | như bên trái | như bên trái |
| Custom tool, MCP server của tổ chức: dùng trong agent tổ chức | ✅ | ✅ | qua agent được chia sẻ |
| Custom tool, MCP server: tạo, sửa, xoá | ✅ | ❌ (tạo bản cá nhân, admin đưa lên tổ chức) | ❌ |
| Knowledge base của tổ chức: gắn vào agent tổ chức | ✅ | ✅ | ❌ |
| Knowledge base của tổ chức: thêm, xoá tài liệu | ✅ | ❌ (§11) | ❌ |
| Prompt template của tổ chức: dùng / tạo, sửa | ✅ / ✅ | ✅ / ❌ | ✅ / ❌ |

- **Tài nguyên cá nhân** (của riêng một người) vẫn chỉ người đó thấy. Khi tạo, phải chọn rõ "Của tôi" hay "Của tổ chức" (chỉ admin và owner chọn được "Của tổ chức" cho secret, tool, MCP). Mặc định luôn là **Của tôi**.

**D. Khi rời hoặc bị xoá khỏi tổ chức**

| Thứ | Xử lý |
|---|---|
| Quyền trên mọi tài nguyên của tổ chức | mất ngay, kể cả cái mình đã tạo |
| Agent, secret, tool, MCP, knowledge base của tổ chức mình đã tạo | ở lại với tổ chức; `created_by` giữ để tra cứu |
| Lịch chạy, webhook, widget của mình trên agent tổ chức | dừng (đã có) |
| Run, chat của mình trên agent tổ chức | thuộc tổ chức: ẩn khỏi người đã rời; admin xem được (§11) |
| Secret, tool, knowledge base **cá nhân** | ở lại với họ |
| Phiên đăng nhập, API key | còn, nhưng không còn quyền trong tổ chức |

### 7.5 Minh bạch trên giao diện

- **Trang "Vai trò & quyền"** trong Settings → Organization: bảng §7.4, sinh từ **cùng bảng quyền** mà server dùng. `GET /orgs/roles` trả quyền *thật*, và một test so khớp giao diện với server.
- **Trên mỗi agent của tổ chức:** một dòng "Quyền của bạn: **Use** — chia sẻ bởi Lan, 12/10". Nút và tab ngoài quyền thì ẩn hoặc khoá, kèm câu giải thích ("Chỉ người quản lý agent mới sửa được cấu hình").
- **"Ai có quyền"** trên mỗi agent (Manage trở lên): danh sách người và mức quyền, đổi hoặc thu hồi tại chỗ.
- **Mỗi lần từ chối** trả `PERMISSION_DENIED` kèm *hành động* và *mức cần có*, để giao diện nói được lý do.
- **Nhật ký** ghi mọi thay đổi quyền: vai trò, chia sẻ, chuyển quyền sở hữu, lời mời, secret, thanh toán.
- **Thông báo** cho người bị đổi vai trò, được chia sẻ hoặc bị thu hồi quyền.

### 7.6 Thay đổi dữ liệu và lúc chạy

| Thay đổi | Ghi chú |
|---|---|
| `org_members.role`: `member`/`editor` → `member`; `admin`, `viewer` giữ nguyên | migration dữ liệu; kèm CHECK constraint |
| `agent_assignments.level` (`use` / `automate` / `manage`); lượt gán cũ → `automate` (giữ đúng những gì họ đang làm được, trừ phần sửa) | người tạo agent tổ chức hiện có → một dòng `manage` |
| Bỏ quyền ngầm "người tạo" trên tài nguyên tổ chức; quyền theo vai trò | `user_id` của tài nguyên tổ chức được giữ như `created_by` |
| Registry, custom tool, browser, MCP nhận `org_id` của agent | agent cá nhân không còn thấy tài nguyên tổ chức; **báo trước** cho các agent đang dùng |
| Secret, tool, MCP tạo mới: mặc định **của tôi** | dữ liệu cũ giữ nguyên phạm vi |
| `ApprovalRequest`: thêm người được duyệt (những ai có Manage) | trang Approvals hiện cả các yêu cầu của agent mình quản lý |
| API key: gắn tổ chức khi tạo (`org_id`, hoặc cá nhân) | key cũ: cá nhân |
| Lời mời: `role` do người mời chọn; email chuẩn hoá chữ thường; token gửi qua email và link copy được | |

## 8. Ảnh hưởng dây chuyền và cách giữ an toàn

| Thay đổi | Luồng bị ảnh hưởng | Cách giữ an toàn |
|---|---|---|
| `authorize()` thay `get_owned_agent` | 56 endpoint, 13 file: agents, versions, examples, memories, chat, runs, batch, eval, schedules, webhooks, widgets, interop, optimize, analytics, notification settings, KB | Khai báo hành động cho từng endpoint; hành động chưa khai báo thì từ chối; **test ma trận** (vai trò × mức quyền × hành động) sinh từ chính bảng quyền |
| Lúc chạy theo agent | engine, registry, custom tool, browser, MCP; mọi run nền (schedule, webhook, widget, batch, eval, A2A/MCP, step của agent nhiều bước) | Test: run nền của agent tổ chức đủ tool khi chủ đang ở chế độ cá nhân; agent cá nhân không giải được secret của tổ chức; trước khi bật, đếm và báo các agent bị ảnh hưởng |
| Bỏ quyền người tạo | secret, custom tool, MCP, KB, memory (`_people_seen`) | Migration ghi `manage`; người đã rời mất quyền; test F12–F16 |
| Phê duyệt | engine, approvals API, thông báo, trang Approvals | Run của người có Manage giữ như cũ; chỉ đổi người duyệt khi run thuộc người chỉ có Use hoặc Automate |
| Ẩn run của người đã rời | danh sách run, chat, export, trace | Lọc theo quyền hiện tại trên agent của run, không chỉ `user_id` |
| API key gắn tổ chức | toàn bộ API, MCP/A2A | Key cũ: cá nhân; hiện rõ phạm vi của key trong trang API keys |
| Giao diện theo quyền | trang agent (tab), Settings → Organization, Secrets, Custom tools, MCP, Approvals | Giao diện đọc quyền từ server (`my_access` trên agent, vai trò trên tổ chức); không tự suy luận |

**Hiệu năng:** kiểm quyền là **một truy vấn** mỗi request (thành viên + tổ chức + mức chia sẻ, đều có index), làm trong request rồi dùng lại. Danh sách agent lọc trong SQL, không N+1. Lúc chạy: `org_id` lấy từ agent đã nạp, không thêm truy vấn.

## 9. Các phase

Mỗi phase: test tự động (gồm test ma trận) → thử ngược (mutation) → rà soát bảo mật và tối ưu → chạy thật trên tài khoản chính → commit.

| Phase | Việc | Ước lượng | Cổng |
|---|---|---|---|
| **O0 — chặn rò rỉ** | Lúc chạy theo agent (F9, F10); người đã rời mất quyền trên tài nguyên tổ chức (F12–F14); chỉ admin/owner quản lý secret của tổ chức (F11, F15); không ai đọc sự thật cá nhân của người khác (F16) | 2 ngày | Bài thử F9–F16 đều bị chặn; run nền của agent tổ chức đủ tool |
| **O1 — mô hình quyền** | `authorize()` và bảng quyền; vai trò thật (F17); mức chia sẻ use/automate/manage (F1–F6, F8, F20); phê duyệt cho người quản lý (F7); migration | 3 ngày | Test ma trận đầy đủ; xếp loại đủ 56 endpoint; dữ liệu dev chuyển đúng |
| **O2 — minh bạch** | Trang Vai trò & quyền; "Quyền của bạn" và "Ai có quyền" trên agent; giao diện ẩn hoặc khoá theo quyền; lý do từ chối; nhật ký và thông báo | 2 ngày | Trên trình duyệt, với từng vai trò: thấy đúng những gì được làm |
| **O3 — lời mời và vòng đời** | Lời mời qua email, link, trang "lời mời của tôi", chọn vai trò (F19); chuyển quyền sở hữu (F21); xoá tổ chức huỷ Stripe, cảnh báo credit (F22); run của người đã rời (F23); API key gắn tổ chức | 2,5 ngày | Mời bằng email thật → chấp nhận trên trình duyệt; chuyển quyền; xoá tổ chức trên Stripe test |
| **O4 — chi tiêu và chia sẻ thống nhất** | Trang Usage theo người và agent; knowledge base của tổ chức chia sẻ thật (F18) | 1,5 ngày | Số liệu khớp `credit_transactions` |
| **O5 — tài liệu** | Cập nhật `features/organizations.md` (đọc bản hiện có trước), bộ test case | 0,5 ngày | — |

Tổng: **khoảng 11–12 ngày**.
- O0 phải làm trước tiên: nó đóng các đường rò rỉ dữ liệu và secret, kể cả từ người đã rời.
- O1 và O2 nên làm liền nhau, để quyền mới và giao diện giải thích nó ra cùng lúc.

### 9.1 Rà soát sau O2 (2026-10-18)

Rà lại O0–O2 theo từng ô của §7.4 và từng nguyên tắc §7.1. **Đã sửa** (mỗi chỗ một test, đảo ngược thì test thất bại):

| # | Lệch so với plan | Nguyên tắc | Sửa |
|---|---|---|---|
| R1 | Debug trace che secret theo **tổ chức đang chọn**: member chạy agent tổ chức ở chế độ cá nhân thì **thấy giá trị secret của tổ chức** trong trace | 2, 4 (RC2 còn sót ở O0) | che theo tổ chức của agent của run |
| R2 | Chia sẻ agent (`assign`, `unassign`, `assignments`) lấy tổ chức đang chọn: người quản lý ở chế độ khác thì tab Team lỗi | 2 | lấy tổ chức của agent; danh sách người để chia sẻ cũng của tổ chức đó |
| R3 | Tab Team của agent **cá nhân** liệt kê thành viên và nút Share, bấm thì lỗi (tài khoản chính: 123 agent) | 5 | giải thích "agent cá nhân chỉ của bạn" |
| R4 | Email lọt tới member: "Ai có quyền", "chia sẻ bởi", nhật ký hoạt động, thông báo | §11.6 | chỉ owner/admin thấy email; nơi khác dùng tên ("a member" nếu không có tên). Mục nhật ký **cũ** giữ nguyên |
| R5 | Bảng quyền ghi "xem run của mọi người", server chưa làm (chỉ analytics) | 5 ("không hứa điều chưa thực thi") | sửa câu chữ; xem run của người khác chuyển sang O3 (F23) |
| R6 | Người quản lý duyệt yêu cầu của người khác: không biết của ai; nút "Open run" ra 404 | 5 | hiện "trong run của X", ẩn nút khi run không phải của mình |
| R7 | Nút Export và danh sách tool khi sửa agent dựa vào tổ chức đang chọn | 2 | Export theo `access_via`; `GET /tools?org_id=` (phải là thành viên) theo tổ chức của agent |
| R8 | Comment trong `<KeepAlive>` làm hỏng trang agent | — | `35c56fb`; đã quét toàn bộ, không còn chỗ nào |

**Còn thiếu, chưa thuộc phase nào — đề xuất đưa vào:**
- **O3:** owner xoá (không đọc) sự thật về một người khi người đó yêu cầu (§7.4 B); xem run của người khác cho người có Manage (cùng F23).
- **O4:** prompt template của tổ chức: hiện member/viewer tạo và sửa được (§7.4 C ghi ❌), quyền vẫn theo người tạo; step của agent nhiều bước chỉ nhận agent **cùng người tạo** (an toàn nhưng là dấu vết RC3: admin không ghép được agent của các người khác nhau).
- Kiểm tra trên trình duyệt từng vai trò (cổng O2) vẫn chờ cách đăng nhập (§10).

### 9.2 O3 — chia nhỏ

| Bước | Việc | Trạng thái |
|---|---|---|
| **O3a** | Lời mời (F19): gửi email, link copy được (chỉ hiện một lần, chỉ lưu hash), gửi lại (link mới, link cũ hết hiệu lực), thu hồi (chỉ lời mời dưới vai trò của mình), trang mở link cho biết tổ chức, vai trò, người mời; "Invitations for you" (chỉ khi email đã xác minh), chấp nhận / từ chối; email so không phân biệt hoa thường; thông báo trong app; nhật ký không ghi email | xong |
| **O3b** | Chuyển quyền sở hữu (F21): chỉ owner, chỉ cho một admin; xác nhận bằng tên tổ chức và mật khẩu; owner cũ thành admin; email khách hàng Stripe chuyển sang owner mới; hai lệnh cùng lúc vẫn chỉ ra một owner | xong |
| **O3c** | Xoá tổ chức (F22): xem trước (credit sẽ mất, gói đang trả, số người, agent, lịch chạy/webhook/widget, lời mời); xác nhận bằng tên và mật khẩu; huỷ subscription Stripe trước — Stripe không huỷ được thì không xoá; dừng mọi thứ chạy nền trên agent của tổ chức; thu hồi lời mời; báo cho mọi người | xong |
| **O3d** | Run và chat trên agent tổ chức (F23): một quy tắc `core/run_access` — run của mình khi còn quyền trên agent (đã rời, bị thu hồi: không thấy nữa), và run của mọi người trên agent mình Manage (chi tiết, trace, tree, export, file, artifact; danh sách: "Everyone's runs" khi lọc theo agent mình quản lý; tên người chạy, không email). Chấm điểm, chạy lại vẫn chỉ run của mình. Owner của tổ chức thấy *ai* và *bao nhiêu* sự thật, xoá khi người đó yêu cầu, không đọc; người đó được báo. Chưa làm: admin xem chat của người khác | xong |
| **O3e** | API key một không gian (`core/key_scope`): cá nhân (mặc định, mọi key cũ) hoặc một tổ chức, chọn khi tạo; chỉ thấy và chạy agent của không gian đó, tổ chức đang chọn trên web không ảnh hưởng; rời tổ chức thì key của nó ngừng (401 `KEY_ORG_LEFT`); gói của key tổ chức theo gói tổ chức. **Kèm sửa lỗ hổng có từ trước:** giới hạn `agent_ids` của key chỉ được kiểm ở MCP/A2A, REST API bỏ qua — giờ kiểm ở cùng một chỗ cho cả hai | xong |

### 9.4 O4 — chia nhỏ

| Bước | Việc | Trạng thái |
|---|---|---|
| **O4a** | Trang Usage (Settings → Organization → Usage): chi tiêu của quỹ chung theo người, theo agent, theo ngày; 7/30/90 ngày. Owner/admin thấy của mọi người (có email), người khác chỉ của mình. Quy tắc "đã chi" một chỗ (`core/org_usage`): deduction, usage, reservation; refund dương trừ đi; refund âm (đặt trước đã trả) và nạp tiền không tính. Đã khớp với truy vấn tay trên dữ liệu dev | xong |
| **O4b** | Knowledge base của tổ chức (F18), theo `core/org_scope` như secret/tool/MCP: tạo mặc định *của tôi*, chỉ owner/admin tạo *của tổ chức*; thành viên thấy và gắn vào agent tổ chức, viewer không thấy; sửa, xoá, thêm/xoá tài liệu: owner/admin. Gắn và lúc chạy theo phạm vi của agent — **đóng rò rỉ**: trước đây member có Manage gắn được KB *cá nhân* vào agent tổ chức cho người khác truy vấn. Gắn sai phạm vi từ trước: không đọc, hiện "Not used". "Make personal" cho KB tạo nhầm. File của một KB nằm một chỗ (thư mục người tạo), trước đây theo người thao tác. Hạn mức KB tổ chức theo gói tổ chức. **Dữ liệu dev:** 2 KB của bạn là KB tổ chức gắn vào 2 agent cá nhân — bấm "Make personal" | xong |
| **O4c** | Prompt template của tổ chức (L5), theo `core/org_scope`: tạo mặc định *của tôi*; mọi người trong tổ chức (kể cả viewer) thấy và dùng; đổi tên, version mới, publish, xoá: owner/admin. **Sửa lỗ hổng RC3:** người đã rời vẫn sửa được template tổ chức họ tạo. Bản copy từ marketplace luôn là của mình. Một quy tắc `visible_templates` cho thư viện, gắn vào agent và khôi phục version | xong |
| **O4d** | Step của agent nhiều bước (L6): một quy tắc `step_space` — agent tổ chức chạy bất kỳ agent nào của tổ chức (không còn "cùng người tạo"), agent cá nhân vẫn chỉ agent của mình; người đặt step phải dùng được agent đó; kiểm lại lúc chạy; xoá agent đang là step của agent người khác bị chặn. Giao diện: tạo agent nhiều bước chọn được "của tổ chức" (trước đây luôn cá nhân), ô chọn agent chỉ hiện agent cùng phạm vi | xong |

**Còn lại sau O4:** danh sách agent được phép *ủy quyền* (`collaboration_config.allowed_agent_ids`) vẫn theo "cùng người tạo" — cùng kiểu L6, ngoài phạm vi O4; đề xuất làm theo `step_space`.

### 9.5 Còn lại sau O5

| Việc | Ghi chú |
|---|---|
| Kiểm trên trình duyệt từng vai trò (cổng O2) | chờ cách đăng nhập (§10) |
| ~~Viewer thấy tên secret, custom tool, MCP~~ · ~~ủy quyền không theo phạm vi~~ · ~~Auto-Optimize đọc được sau khi mất quyền~~ | **xong** trong lần rà soát sau O5 |
| Hạn mức và tên trùng của custom tool/MCP *của tổ chức* vẫn theo người tạo | đề xuất theo tổ chức, như secret |
| Lời mời qua email thật, xoá tổ chức trên Stripe test thật | đã kiểm bằng bản giả |
| Người dùng bấm "Make personal": secret `BANK_PIN`, `QUOTES_PASSWORD`; KB "DR Test · Bảng giá nội bộ", "LangStack · Docs" | không tự chuyển dữ liệu |

Ghi chú O3a: môi trường dev chưa cấu hình `RESEND_API_KEY`, nên giao diện báo "chưa gửi email, hãy copy link".

### 9.3 Còn lại sau O3 — mỗi mục một chỗ trong plan

| # | Việc | Nguồn | Vì sao chưa làm | Làm ở |
|---|---|---|---|---|
| L1 | **Admin xem chat của người khác** trên agent tổ chức | §7.4 D, quyết định §11.5 | — | **xong (O3f)**: người quản lý agent đọc chat của mọi người ("Everyone's conversations"), chỉ đọc; đổi tên, xoá, viết tiếp vẫn của người đó |
| L2 | **Form tạo API key:** danh sách agent lấy theo tổ chức đang chọn và chỉ trang đầu (20 agent) | lỗi giao diện của O3e (+ giới hạn 20 có từ trước) | — | **xong (O3f)**: `/agents?space=` (cá nhân hoặc một tổ chức của mình), tìm kiếm phía server |
| L3 | **Email phân biệt hoa thường khi đăng ký và đăng nhập** | ngoài plan tổ chức | — | **xong**: đăng ký, đăng nhập, quên mật khẩu, OAuth dùng email chữ thường; `CHECK (email = lower(email))` trong DB; migration dừng lại và nêu tên nếu có tài khoản trùng (dev: 0) |
| L4 | **Kiểm tra trên trình duyệt** O0–O3 theo từng vai trò | cổng O2, §10 | tạo token đăng nhập cho tài khoản chính bị chặn | khi có cách đăng nhập |
| L5 | Prompt template của tổ chức: member/viewer tạo, sửa được (§7.4 C ghi ❌) | §9.1 | đã gắn O4 | **O4** |
| L6 | Step của agent nhiều bước chỉ nhận agent cùng người tạo | §9.1 | đã gắn O4 | **O4** |

## 10. Kiểm thử

- **Test ma trận:** bảng quyền §7.4 là dữ liệu. Một test sinh ra mọi tổ hợp (vai trò × mức chia sẻ × hành động), gọi đúng endpoint và so với ô tương ứng. Thêm endpoint mà không khai báo hành động thì test thất bại.
- **Kịch bản tấn công**, mỗi lỗi F1–F23 một test:
  - người đã rời đổi URL tool hoặc secret;
  - custom tool cá nhân tham chiếu secret của tổ chức;
  - ghi chú bộ nhớ của người chỉ có Use;
  - tự duyệt; công khai lên marketplace; xuất cấu hình;
  - đọc sự thật cá nhân của người khác.
- **Lúc chạy:** run nền của agent tổ chức với chủ đang ở chế độ cá nhân, ở chế độ tổ chức khác, và với API key.
- **Migration:** chạy trên bản sao dữ liệu dev; đếm trước và sau.
- **Trình duyệt, tài khoản chính:** mỗi vai trò đăng nhập và thấy đúng các nút, tab và lý do. *Cần cách đăng nhập cho nhiều tài khoản thử; tạo token đang bị chặn (xem widget-test-cases.md).*

## 11. Cần bạn quyết định

1. **Bốn vai trò** Owner / Admin / Member / Viewer như §7.2 *(đề xuất)*?
2. **Ba mức chia sẻ agent** Use / Use + Automate / Manage như §7.3 *(đề xuất)*? Lượt gán cũ chuyển thành *Use + Automate*. Khi đó người được gán **mất quyền sửa và xoá** (đúng nghĩa của "dùng").
3. Người chỉ có **Use** có **xem prompt và cấu hình** không? *(đề xuất: không, prompt là tài sản của tổ chức; họ thấy mô tả và những tool agent dùng)*
4. **Secret của tổ chức chỉ giải được trong agent của tổ chức**, chỉ admin/owner quản lý *(đề xuất)*? Agent cá nhân đang dùng secret của tổ chức sẽ mất quyền này, và tôi sẽ báo trước.
5. **Run và chat trên agent tổ chức thuộc tổ chức:** ẩn khỏi người đã rời, admin xem được *(đề xuất)*? Hay để người đã rời giữ lịch sử của mình?
6. **Email của thành viên:** chỉ admin và owner thấy *(đề xuất)*?
7. **Knowledge base của tổ chức:** member chỉ gắn vào agent, thêm/xoá tài liệu cần admin *(đề xuất)*? Hay member được thêm tài liệu?
8. **Giới hạn run cùng lúc** của tổ chức: giữ theo từng thành viên và thêm trang Usage để theo dõi *(đề xuất)*?
