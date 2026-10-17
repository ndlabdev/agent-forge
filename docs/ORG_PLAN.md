# Tổ chức & Team — phân tích và kế hoạch nâng cấp

> Created: 2026-10-17 · Trạng thái: **ĐỀ XUẤT**, chưa viết code.
>
> Cách làm:
> - Đọc toàn bộ đường đi:
>   - model `organizations`, `org_members`, `org_invitations`, `agent_assignments`, `org_activities`;
>   - `api/v1/orgs.py`, `org_activities.py`, `api/deps.py` (`get_active_org`, `require_org_owner`, `require_org_permission`, `get_owned_agent`), `core/permissions.py`, `core/agent_access.py`;
>   - mọi tài nguyên mang `org_id`: agent, knowledge base, custom tool, MCP server, prompt template, secret, credit transaction;
>   - nơi chạy dùng chúng: `tools/registry.py`, `tools/custom_tool_executor.py`, `tools/browser.py`;
>   - thanh toán của tổ chức, xoá tài khoản;
>   - giao diện: `settings/organization.vue`, `components/org/*`, `components/agent/TeamTab.vue`, trang lời mời.
> - Tái hiện trên Postgres thật bằng một bài thử tạm (đã xoá): 13 nhận định, **13/13 tái hiện được**.
>
> Ký hiệu bằng chứng: **[thử]** đã tái hiện · **[code]** đọc code, chưa chạy · **[dữ liệu]** DB dev.

## 1. Kết luận

**Giữ tính năng và nâng cấp, nhưng phải sửa bảo mật trước khi mở cho tổ chức thật dùng.** Phần đã làm tốt:
- chủ tổ chức trả tiền cho tổ chức;
- run của agent tổ chức trừ vào quỹ tổ chức;
- rời tổ chức thì lịch chạy, webhook và widget của người đó dừng;
- nhật ký hoạt động có kiểm thành viên.

Nhưng có ba vấn đề gốc:

1. **Phân quyền chỉ có trên giấy.** Có 4 vai trò và 14 quyền, nhưng **không endpoint nào kiểm tra chúng**. Thực tế chỉ có hai mức: chủ, và "không phải chủ". Kết quả là "được gán agent để dùng" lại cho **toàn quyền sửa và xoá** agent đó, và **thành viên nào cũng ghi đè, xoá được secret của tổ chức**.
2. **Phạm vi lúc chạy lấy theo lựa chọn trên giao diện** (`User.active_org_id`), **không theo agent**. Custom tool, MCP tool và secret được giải theo tổ chức mà người dùng *đang chọn*. Hệ quả:
   - một thành viên có thể đưa giá trị secret của tổ chức ra ngoài qua một custom tool của chính họ;
   - lịch chạy hoặc webhook của agent tổ chức hỏng ngầm khi chủ của nó đang ở chế độ cá nhân.
3. **Luồng mời thành viên không chạy được:** server không gửi email, không trả token, giao diện không có link. Người được mời không có cách nào chấp nhận.

## 2. Hiện tại

### 2.1 Mô hình

| Bảng | Ghi chú |
|---|---|
| `organizations` | `tier`, `credits` (quỹ chung), Stripe riêng, `owner_id` (ON DELETE CASCADE), xoá mềm `is_active` |
| `org_members` | `role`: `owner` hoặc `member` (lời mời luôn gán `member`); có thể đổi sang `admin`/`editor`/`viewer`. `member` **không nằm trong** `VALID_ROLES` [code][dữ liệu] |
| `agent_assignments` | (org, agent, user): cho thành viên "dùng" agent của tổ chức |
| `org_invitations` | token 48 byte, hạn 7 ngày |
| `users.active_org_id` | tổ chức đang chọn trên giao diện; **được dùng như phạm vi bảo mật** khi chạy (§4, S4) |

### 2.2 Ai thấy gì, làm gì (thực tế, không theo `ROLE_PERMISSIONS`)

| | Chủ | Thành viên (mọi vai trò) |
|---|---|---|
| Agent của tổ chức | thấy, sửa, xoá tất cả | thấy agent **mình tạo** và agent **được gán**; **sửa và xoá được cả hai** |
| Tạo agent của tổ chức (trừ quỹ chung) | ✅ | ✅ không kiểm quyền |
| Secret của tổ chức | thấy, sửa, xoá | thấy, **sửa giá trị, xoá, bật/tắt** mọi secret |
| Custom tool / MCP server của tổ chức | sửa cái mình tạo | thấy, dùng; sửa cái mình tạo |
| Knowledge base "của tổ chức" | chỉ người tạo thấy (`org_id` không có tác dụng) | như bên trái |
| Danh sách thành viên, lời mời | ✅ | ❌ 403 |
| Run và chi tiêu của người khác trên quỹ chung | ❌ không thấy | ❌ |
| Thanh toán, nâng gói | ✅ | ❌ |

### 2.3 Làm tốt — giữ lại

- Thanh toán của tổ chức chỉ chủ thao tác (`require_org_owner`).
- Run của agent tổ chức trừ vào quỹ tổ chức, theo gói của tổ chức (`plan_of`, sửa ở `dd45b03`).
- Rời hoặc bị xoá khỏi tổ chức: xoá các lượt gán; dừng lịch chạy, webhook, widget (`stop_for_org_exit`); xoá `active_org_id`.
- `own_agents`: tạo agent của tổ chức rồi rời đi thì không còn quyền gì (I3).
- Không xoá được tài khoản khi còn sở hữu tổ chức (tránh xoá cứng dây chuyền).
- Nhật ký hoạt động kiểm thành viên, phân trang bằng cursor.
- Index đầy đủ cho các truy vấn thành viên và lượt gán.

## 3. Những gì đã kiểm và **không** phải vấn đề

- `switch_org` có kiểm thành viên và tổ chức còn hoạt động.
- `get_active_org` tự xoá `active_org_id` cũ khi không còn là thành viên.
- Xoá secret của thành viên đã rời: `_visibility_filter` dựa vào `active_org_id`, mà giá trị này luôn bị xoá khi rời hoặc bị xoá. Không phải lỗ hổng, nhưng mong manh (xem S4).
- Billing webhook của tổ chức: không thuộc phạm vi phân tích này; các endpoint đều yêu cầu chủ.
- Slug tổ chức: duy nhất và có kiểm tra định dạng.

## 4. Vấn đề, từng mục

### S1 🔴 Được gán để dùng = toàn quyền sửa và xoá [thử]

- `get_owned_agent` trả agent cho chủ, cho người tạo, **và cho người được gán**. `PUT /agents/{id}` và `DELETE /agents/{id}` chỉ dùng hàm đó.
- **Tái hiện:** chủ gán agent cho thành viên. Thành viên `PUT` đổi `system_prompt` được 200, `DELETE` được 204.
- Mọi endpoint quản lý khác đi cùng đường này: phiên bản, lịch chạy, webhook, widget, eval, gắn knowledge base, ví dụ, bộ nhớ. `get_owned_agent` được gọi 43 lần trong 13 file.

### S2 🔴 Secret của tổ chức: ai cũng sửa, xoá; và có thể đưa ra ngoài [thử + code]

- `PATCH`, `DELETE`, `toggle /secrets/{id}` chỉ kiểm "có nhìn thấy không". **Tái hiện:** thành viên ghi đè giá trị secret của chủ, được 200.
- **Tạo secret khi đang chọn tổ chức thì tự chia sẻ cho cả tổ chức** (`org_id = active_org_id`), không hề hỏi người dùng [thử].
- **Đưa ra ngoài [code]:** `custom_tool_executor._resolve_secrets` và `browser.py` giải secret của "người chạy + tổ chức đang chọn". Một thành viên tạo custom tool **cá nhân** có URL `https://<site của họ>/?k={{ORG_KEY}}`, chạy nó khi đang chọn tổ chức, và giá trị secret bị gửi đi. Kiểm tra SSRF chỉ chặn địa chỉ nội bộ.

### S3 🔴 Phân quyền chỉ có trên giấy [thử + code]

- `require_org_permission` được định nghĩa nhưng **không được dùng ở endpoint nào** (chỉ được import trong `orgs.py`).
- Đổi vai trò (admin/editor/viewer) trên giao diện được lưu và ghi nhật ký, nhưng **không thay đổi điều gì**.
- Lời mời gán `role="member"`, một giá trị ngoài hệ thống vai trò.
- **Tái hiện:** thành viên tạo agent của tổ chức được 201. Run của agent đó trừ vào **quỹ chung**, không có giới hạn theo người.

### S4 🟠 Phạm vi lúc chạy lấy theo `active_org_id`, không theo agent [code]

`tools/registry.get_tools_async(names, user_id)` → `_get_user_org_id(user)` → `users.active_org_id`. Secret được giải theo cùng cách. Hệ quả:

- **Agent cá nhân** được dùng custom tool, MCP tool và secret của tổ chức chỉ vì người dùng đang chọn tổ chức. Đây là con đường của S2.
- **Agent của tổ chức** chạy nền (lịch chạy, webhook, widget, batch, eval) **mất** custom tool và secret của tổ chức nếu đúng lúc đó chủ của nó đang chọn chế độ cá nhân hoặc tổ chức khác. Run vẫn chạy nhưng thiếu tool, nên trả lời sai mà không báo lỗi.
- Cùng một agent, kết quả phụ thuộc vào việc người dùng đang chọn gì trên một tab trình duyệt khác.

### S5 🟠 Xoá tổ chức không huỷ gói đăng ký Stripe [code]

`delete_org` xoá mềm tổ chức và tắt các agent, nhưng **không gọi Stripe**. Gói đăng ký của tổ chức tiếp tục bị tính tiền. Credit còn lại mất mà không có cảnh báo.

### S6 🟠 Không chuyển được quyền sở hữu [code]

Không có endpoint chuyển quyền. Muốn xoá tài khoản thì bị từ chối với thông báo "transfer/delete org first", nhưng không có chức năng "transfer". Chủ rời công ty thì tổ chức không có lối ra trừ xoá.

### C1 🔴 Lời mời không đến được người nhận [thử]

- Không gửi email, dù `utils/email.send_email` có sẵn.
- `OrgInvitationOut` không có token; danh sách lời mời trên giao diện không có link.
- Không có trang "lời mời dành cho tôi".
- **Tái hiện:** `POST /orgs/invitations` trả 201 "Invitation sent", nhưng không có token ở đâu cả. Trên dev: 3 lời mời, 1 được chấp nhận, và lời mời đó là do tôi lấy token thẳng từ DB khi test [dữ liệu].
- Email so khớp phân biệt chữ hoa thường, và không chuẩn hoá ở đâu cả [code].

### C2 🟠 Thành viên không thấy nhóm của mình [thử]

`GET /orgs/members` chỉ cho chủ, tái hiện được 403 với thành viên. Tab "Team" trong trang agent vẫn hiện với mọi thành viên, nên mở ra là rỗng hoặc lỗi.

### C3 🟠 Gán agent sai [thử]

- Chủ **không gán được** agent của tổ chức do thành viên tạo, vì API đòi `Agent.user_id == chủ`: tái hiện được 404.
- Chủ lại **gán được agent cá nhân** của mình (thiếu kiểm `agent.org_id == org.id`), được 201. Nhưng thành viên vẫn không mở được agent đó, nên lượt gán là vô nghĩa.

### C4 🟡 Mỗi loại tài nguyên chia sẻ một kiểu [code]

| | Tạo khi đang chọn tổ chức | Thành viên khác |
|---|---|---|
| Agent | chỉ khi bật `org_agent` | thấy nếu được gán |
| Secret | **tự động** của tổ chức | thấy, sửa, xoá |
| Custom tool | tuỳ chọn | thấy, dùng, không sửa |
| MCP server | tuỳ chọn | thấy, dùng, không sửa |
| Knowledge base | **tự động** gắn `org_id` | **không thấy** (`org_id` không có tác dụng) |
| Prompt template | theo `active_org_id` | thấy |

### C5 🟡 Không thấy ai tiêu quỹ chung [code]

Danh sách run luôn lọc `Run.user_id == người xem`. Không có trang chi tiêu theo thành viên hay theo agent của tổ chức, dù `credit_transactions` có đủ `org_id` và `user_id`. Nhật ký hoạt động không ghi lời mời, việc rời tổ chức, thay đổi secret hay thanh toán.

### C6 🟡 Giới hạn run đồng thời tính theo người, không theo tổ chức [code]

Gói Business cho 100 run cùng lúc **mỗi thành viên**, tất cả cùng trừ vào một quỹ. Đây chưa hẳn là lỗi, mà là quyết định cần đưa ra (§8).

## 5. Thiết kế

### 5.1 Vai trò: ít, rõ, được kiểm thật (S3)

| Vai trò | Ý nghĩa |
|---|---|
| **Owner** (1 người) | mọi quyền; thanh toán; xoá tổ chức; chuyển quyền sở hữu |
| **Admin** | mời, xoá, đổi vai trò thành viên (dưới admin); quản lý mọi agent, secret, tool của tổ chức; xem chi tiêu |
| **Member** | tạo agent của tổ chức; sửa agent mình tạo; dùng agent được gán; dùng tài nguyên của tổ chức trong agent của tổ chức |
| **Viewer** | chỉ dùng agent được gán (run, chat, xem kết quả); không tạo, không sửa |

- Dữ liệu cũ: `member` và `editor` chuyển thành `member`; `admin` và `viewer` giữ nguyên.
- Một hàm `org_role(db, user_id, org_id)` và một bảng quyền duy nhất, dùng chung cho API và giao diện.

### 5.2 Hai mức truy cập agent: *dùng* và *quản lý* (S1)

- `get_agent(…, need="use" | "manage")` thay cho `get_owned_agent`.
  - **use:** chủ, admin, người tạo (khi còn là thành viên), người được gán.
  - **manage:** chủ, admin, người tạo (nếu không phải viewer).
- **Xếp loại 43 chỗ gọi:**
  - *use*: chạy, chat, xem run, xem kết quả, đọc cấu hình;
  - *manage*: sửa, xoá, phiên bản, lịch chạy, webhook, widget, eval, gắn knowledge base, ví dụ, bộ nhớ, optimize, connect.
- Mỗi chỗ có test "viewer / được gán / người tạo / admin / chủ".

### 5.3 Phạm vi lúc chạy theo agent, không theo giao diện (S4, S2)

- Engine truyền `org_id` của **agent** cho registry, custom tool executor, browser và MCP.
  - Agent cá nhân: chỉ tài nguyên cá nhân của người tạo.
  - Agent tổ chức: tài nguyên cá nhân của người chạy, cộng tài nguyên của chính tổ chức đó.
- `active_org_id` chỉ còn là **lựa chọn hiển thị** (danh sách, mặc định khi tạo), không bao giờ là phạm vi bảo mật lúc chạy.
- **Kiểm dữ liệu trước khi đổi:** đếm các agent cá nhân đang tham chiếu custom tool hoặc secret của tổ chức. Những agent này sẽ mất tool sau khi đổi, nên phải báo cho người dùng.

### 5.4 Secret của tổ chức (S2)

- Khi tạo secret, hỏi rõ **"Chia sẻ với tổ chức"**, mặc định là cá nhân.
- Chỉ admin và chủ tạo, sửa, xoá secret của tổ chức. Member chỉ thấy tên (không bao giờ thấy giá trị, như hiện nay).
- Secret của tổ chức **chỉ được giải trong run của agent tổ chức** (theo §5.3). Custom tool cá nhân không thể tham chiếu secret của tổ chức.
- Ghi nhật ký: tạo, sửa, xoá secret (chỉ tên, không bao giờ giá trị).

### 5.5 Lời mời chạy được (C1)

- Gửi email (`send_email` có sẵn) kèm link; admin và chủ copy được link; có nút gửi lại và thu hồi.
- Chọn vai trò ngay khi mời.
- Trang **"Lời mời dành cho bạn"**: liệt kê lời mời khớp email *đã xác minh* của người dùng.
- Email so khớp không phân biệt hoa thường; chuẩn hoá khi lưu.
- Ghi nhật ký: gửi, chấp nhận, thu hồi.

### 5.6 Nhóm nhìn thấy nhau (C2, C3)

- Mọi thành viên xem được danh sách thành viên (tên, vai trò). Email chỉ admin và chủ thấy (§8).
- Gán: admin và chủ gán được **mọi agent của tổ chức** (`agent.org_id == org.id`), từ chối agent cá nhân.
- Tab Team chỉ hiện với người quản lý được agent; với người khác hiện "được chia sẻ bởi…".

### 5.7 Chủ sở hữu và vòng đời tổ chức (S5, S6)

- **Chuyển quyền sở hữu** cho một admin: người nhận phải xác nhận; ghi nhật ký; chủ cũ thành admin.
- **Xoá tổ chức:**
  - huỷ gói Stripe vào cuối kỳ;
  - cảnh báo số credit còn lại;
  - tắt agent;
  - dừng lịch chạy, webhook, widget của mọi thành viên (dùng lại `stop_for_org_exit`).

### 5.8 Chi tiêu và hoạt động (C5)

- Trang **Usage của tổ chức** (admin và chủ): credit theo thành viên và theo agent, theo ngày, từ `credit_transactions` (đã có index).
- Admin và chủ xem được run của agent tổ chức (chỉ đọc).
- Nhật ký đủ sự kiện: lời mời, rời tổ chức, vai trò, secret, thanh toán, chuyển quyền sở hữu.

## 6. Ảnh hưởng dây chuyền — phải kiểm khi làm

| Thay đổi | Luồng bị ảnh hưởng | Cách giữ an toàn |
|---|---|---|
| §5.2 use/manage | 43 chỗ `get_owned_agent` trong 13 file: agents, chat, runs, batch, eval, schedules, webhooks, widgets, interop, versions, analytics, notification settings | Xếp loại từng chỗ; test ma trận vai trò × endpoint; endpoint nào chưa xếp loại thì mặc định *manage* (đóng an toàn) |
| §5.3 phạm vi lúc chạy | engine, registry (tool list), custom tool executor, browser, MCP executor; mọi run nền (schedule, webhook, widget, batch, eval, A2A/MCP) | Test: agent tổ chức chạy nền khi chủ đang chọn chế độ cá nhân vẫn có đủ tool; agent cá nhân không giải được secret của tổ chức; báo trước cho agent cá nhân đang dùng tool của tổ chức |
| §5.4 secret | trang Secrets, custom tool, browser (gõ secret) | Secret cũ đang ở tổ chức vẫn ở tổ chức; secret mới mặc định cá nhân |
| §5.1 vai trò | lời mời, tab Team, đổi vai trò, các trang dùng `ROLE_LABELS` | Migration dữ liệu vai trò; giao diện ẩn hiện theo cùng bảng quyền với server |
| §5.7 xoá tổ chức | Stripe, lịch chạy, webhook, widget của thành viên | Gọi Stripe trước khi đổi DB; nếu Stripe lỗi thì không xoá |
| Gói của agent (`dd45b03`) | đã thống nhất `plan_of` | Giữ nguyên |

## 7. Các phase

Mỗi phase: test tự động → thử ngược (mutation) → rà soát bảo mật và tối ưu → chạy thật trên tài khoản chính → commit.

| Phase | Việc | Ước lượng | Cổng |
|---|---|---|---|
| **O0 — chặn lỗ hổng** | S1 (dùng/quản lý), S2 (chỉ admin/chủ quản lý secret của tổ chức; secret của tổ chức chỉ giải trong agent tổ chức), S4 (phạm vi theo agent), C3 (gán đúng) | 2 ngày | Người được gán: sửa 403, chạy được; thành viên: sửa secret của chủ 403; custom tool cá nhân không giải được secret của tổ chức; schedule của agent tổ chức đủ tool khi chủ ở chế độ cá nhân |
| **O1 — vai trò thật** | §5.1, migration vai trò, kiểm quyền ở mọi endpoint của tổ chức, giao diện theo quyền | 1,5 ngày | Ma trận 4 vai trò × hành động đều qua |
| **O2 — lời mời và nhóm** | §5.5, §5.6 | 1,5 ngày | Mời bằng email thật → người nhận thấy lời mời → chấp nhận trên trình duyệt; thành viên thấy nhóm |
| **O3 — vòng đời và chi tiêu** | §5.7, §5.8 | 1,5–2 ngày | Chuyển quyền sở hữu; xoá tổ chức huỷ Stripe (môi trường test); trang Usage đúng số |
| **O4 — tài liệu** | `features/organizations.md`, bộ test case | 0,5 ngày | — |

Tổng: **khoảng 7–7,5 ngày**. O0 bắt buộc trước khi cho tổ chức thật dùng.

## 8. Cần bạn quyết định

1. **Vai trò:** dùng 4 vai trò owner / admin / member / viewer như §5.1 *(đề xuất)*, hay giữ admin / editor / viewer như hiện tại?
2. **Secret của tổ chức chỉ dùng được trong agent của tổ chức** *(đề xuất)*? Một agent cá nhân đang dùng secret của tổ chức sẽ mất quyền này (sẽ báo trước).
3. **Email của thành viên:** mọi thành viên thấy, hay chỉ admin và chủ thấy *(đề xuất)*?
4. **Giới hạn run đồng thời** của tổ chức: theo từng thành viên như hiện nay *(đề xuất giữ, thêm trang Usage để theo dõi)*, hay tính chung cho cả tổ chức?
5. **Knowledge base của tổ chức:** sửa để chia sẻ thật như custom tool, hay bỏ `org_id` khỏi knowledge base cho đúng với hành vi hiện tại *(đề xuất: chia sẻ thật, làm sau O3)*?
