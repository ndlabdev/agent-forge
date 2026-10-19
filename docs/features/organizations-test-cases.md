# Tổ chức & Team — bộ test case

> Kế hoạch: [`ORG_PLAN.md`](../ORG_PLAN.md) · Tài liệu tính năng: [`organizations.md`](organizations.md) · Thực hiện 2026-10-17 → 2026-10-19, nhánh `feat/langchain-stack`.
>
> - **Test tự động:** chạy trên Postgres thật (`TEST_PG_URL`, container `agentforge-test-pg`), gọi endpoint thật. Redis, Stripe và email được thay bằng bản giả.
> - **Thử ngược (mutation):** cố ý làm hỏng từng chốt chặn chính. Ít nhất một test phải thất bại; chỉ tính là "bắt được" khi test *thất bại* (không tính khi test *lỗi* vì code hỏng cú pháp).
> - **Dữ liệu dev:** chỉ đọc. Dùng để đo trước và đối chiếu sau (tài khoản chính `48cc23fb…`). Mọi việc chuyển dữ liệu của người dùng đều để người dùng tự bấm.
> - **Trình duyệt:** ⏸ chưa chạy. Không tạo được token đăng nhập cho tài khoản chính (§Chưa làm).
>
> Ký hiệu: ✅ đạt · 🐞 lỗi tìm thấy (đã sửa) · ⏸ chưa chạy được.

## Tổng kết

| Phase | Commit | Test tự động | Thử ngược | Lỗi tìm thấy |
|---|---|---|---|---|
| O0 — chặn rò rỉ | `e524be0` | `test_org_scope_pg.py` | 15, bắt hết | F9–F16 |
| O1 — mô hình quyền | `9ea74c2` | `test_org_roles_pg.py`, `test_agent_access_pg.py` | 18, bắt hết | F1–F8, F17, F20 |
| O2 — minh bạch | `a2bbc3d` | `test_org_roles_pg.py` | 7, bắt hết | — |
| Rà soát sau O2 | `4763d55` | `test_org_roles_pg.py`, `test_org_scope_pg.py` | 9, bắt hết (1 test flaky do email ngẫu nhiên, đã sửa) | R1–R7 |
| O3a — lời mời | `4719846` | `test_org_lifecycle_pg.py` | 11, bắt hết (thêm test cho tranh chấp) | F19 |
| O3b — chuyển quyền | `cba89bc` | `test_org_lifecycle_pg.py` | 6, bắt hết (thêm test hai lệnh cùng lúc) | F21 |
| O3c — xoá tổ chức | `67c40a9` | `test_org_lifecycle_pg.py` | 9, bắt hết | F22 |
| O3d — run thuộc tổ chức | `216bd09` | `test_org_lifecycle_pg.py` | 12, bắt hết | F23 |
| O3e — API key một không gian | `2ef584a` | `test_org_lifecycle_pg.py` | 10, bắt hết | 🐞 `agent_ids` bỏ qua ở REST |
| O3f — chat, ô chọn agent của key | `2fd4800` | `test_org_lifecycle_pg.py` | 6, bắt hết | L1, L2 |
| L3 — email hoa thường | `a5b4316` | `test_email_case.py` | 4, bắt hết | 🐞 hai tài khoản một địa chỉ |
| O4a — Usage | `9497c5a` | `test_org_usage_pg.py` | 8, bắt hết (một điều kiện lặp, đã gộp) | — |
| O4b — knowledge base | `89c50da` | `test_org_kb_pg.py` | 10, bắt hết (thêm kiểm file nằm đúng chỗ) | F18 + 🐞 |
| O4c — prompt template | `a5545ca` | `test_org_prompts_pg.py` | 8, bắt hết | L5 + 🐞 |
| O4d — step của agent nhiều bước | `e0e24a2` | `test_org_steps_pg.py` | 5, bắt hết | L6 |

Số test theo file: `test_org_scope_pg` 15 · `test_org_roles_pg` 32 · `test_org_lifecycle_pg` 36 · `test_org_usage_pg` 4 · `test_org_kb_pg` 5 · `test_org_prompts_pg` 4 · `test_org_steps_pg` 5 · `test_agent_access_pg` 4 · `test_email_case` 4.

Toàn bộ backend: **1335 test qua theo cả thứ tự xuôi lẫn ngược** (2026-10-19). Một lần máy quá tải (load average 21) có 3 test webhook/pipeline phụ thuộc thời gian thất bại; chạy riêng và chạy lại cả bộ đều qua.

## Lỗi tìm thấy và đã sửa

Các lỗi F1–F23 đã được tái hiện trước khi sửa, xem [`ORG_PLAN.md`](../ORG_PLAN.md) §5. Dưới đây là các lỗi tìm thêm trong lúc làm:

| # | Lỗi | Sửa |
|---|---|---|
| 🐞1 | Comment HTML nằm trong `<KeepAlive>` làm hỏng trang agent (Vue tính comment là một con) | `35c56fb`; đã quét mọi `KeepAlive`/`Transition` |
| 🐞2 (R1) | Debug trace che secret theo tổ chức *đang chọn*: member chạy agent tổ chức ở chế độ cá nhân thì thấy giá trị secret của tổ chức | Che theo tổ chức của agent của run |
| 🐞3 (R2, R3) | Chia sẻ agent theo tổ chức đang chọn; tab Team của agent cá nhân hiện nút Share mà bấm thì lỗi (123 agent của tài khoản chính) | Theo tổ chức của agent; tab giải thích "agent cá nhân" |
| 🐞4 (R4) | Email lọt tới member qua "Ai có quyền", "chia sẻ bởi", nhật ký hoạt động, thông báo | Chỉ owner/admin thấy email; nơi khác dùng tên |
| 🐞5 (R6, R7) | Người duyệt không biết yêu cầu của ai; Export và danh sách tool theo tổ chức đang chọn | Hiện tên; theo `access_via` và tổ chức của agent |
| 🐞6 | API key giới hạn agent (`agent_ids`) chỉ bị kiểm ở MCP/A2A, REST bỏ qua | Một điểm kiểm (`core/key_scope`) cho cả hai |
| 🐞7 | Form tạo API key chỉ có 20 agent đầu (tài khoản chính có 124 agent) | `/agents?space=`, tìm kiếm phía server |
| 🐞8 | `Lan@x.com` và `lan@x.com` đăng ký được thành hai tài khoản; đăng nhập phải gõ đúng hoa thường | Email chữ thường; `CHECK` trong DB |
| 🐞9 | Member có Manage gắn được KB *cá nhân* vào agent tổ chức, đồng nghiệp truy vấn được tài liệu riêng | KB theo phạm vi của agent khi gắn và lúc chạy |
| 🐞10 | File KB lưu theo người thao tác: admin B xoá KB do A tải lên thì file của A bị bỏ sót | Một thư mục cho mỗi KB (thư mục người tạo) |
| 🐞11 | Tab Knowledge gửi lại cả KB sai phạm vi, nên server từ chối và không gỡ được KB nào | Chỉ gửi các KB đang dùng |
| 🐞12 | Người đã rời vẫn sửa được prompt template tổ chức họ tạo | `visible_templates` theo `core/org_scope` |
| 🐞13 | Form tạo agent nhiều bước không chọn được "của tổ chức" | Thêm "Whose agent" |
| 🐞14 | `_named_first` viết hoa cả tên thật của người dùng | Chỉ viết hoa chuỗi dự phòng |

## Test case theo vai trò (rút từ test tự động)

| # | Tình huống | Kỳ vọng | KQ |
|---|---|---|---|
| T1 | Owner, admin, member (manage/automate/use), viewer, người ngoài × mọi hành động trên agent tổ chức | Đúng ô của bảng §7.4 B; người ngoài 404, thiếu quyền 403 `ACCESS_REQUIRED` | ✅ |
| T2 | Viewer tạo agent tổ chức | 403 `ROLE_REQUIRED` | ✅ |
| T3 | Admin mời admin / đổi vai trò admin | 403; chỉ hành động trên vai trò dưới mình | ✅ |
| T4 | Hạ chia sẻ xuống *use* / thu hồi / thành viewer | Lịch chạy, webhook, widget của họ dừng ngay | ✅ |
| T5 | Run của người chỉ có *use* cần duyệt | Chờ người quản lý; họ được báo, mở được run | ✅ |
| T6 | Agent cá nhân dùng secret của tổ chức qua custom tool cá nhân | Không giải được | ✅ |
| T7 | Run nền của agent tổ chức khi chủ ở chế độ cá nhân | Đủ tool và secret của tổ chức | ✅ |
| T8 | Người đã rời đổi secret, custom tool, MCP, template họ tạo | 404/403 | ✅ |
| T9 | Đọc sự thật cá nhân của người khác (kể cả owner) | 404; owner chỉ thấy nhãn và số, xoá được khi được yêu cầu | ✅ |
| T10 | Mời → link → chấp nhận (email khác hoa thường) | Vào đúng vai trò; lần hai 404; DB chỉ có hash | ✅ |
| T11 | "Invitations for you" khi email chưa xác minh | Không thấy, không chấp nhận được | ✅ |
| T12 | Gửi lại / thu hồi lời mời | Link cũ hết hiệu lực; chỉ dưới vai trò mình | ✅ |
| T13 | Chuyển quyền cho member / admin; hai lệnh cùng lúc | Member: 409; admin: thành owner; chỉ một owner | ✅ |
| T14 | Xoá tổ chức có subscription; Stripe lỗi | Lỗi: không xoá gì; thành công: huỷ subscription trước, dừng mọi thứ | ✅ |
| T15 | Rời tổ chức rồi mở run, chat, artifact của mình trên agent tổ chức | 404; owner vẫn thấy, kèm tên người chạy | ✅ |
| T16 | Người quản lý xem run, chat của người khác | Đọc được; chấm điểm, chạy lại, đổi tên, xoá: 404 | ✅ |
| T17 | API key cá nhân / của tổ chức / giới hạn agent, đổi tổ chức đang chọn | Chỉ không gian của key; rời tổ chức: 401 `KEY_ORG_LEFT` | ✅ |
| T18 | Usage với đủ loại giao dịch (refund âm/dương, reservation, nạp) | Tổng = theo người = theo agent = theo ngày = tính tay | ✅ |
| T19 | Member xem Usage | Chỉ phần của mình | ✅ |
| T20 | KB / template của tổ chức: member, viewer, admin | Dùng được; chỉ owner/admin sửa; viewer không thấy KB | ✅ |
| T21 | Step của agent tổ chức do người khác tạo; agent không được chia sẻ; khác phạm vi | Được / từ chối / từ chối | ✅ |

## Đối chiếu trên dữ liệu dev (chỉ đọc)

- Tài khoản chính quản lý 124 agent; member không thấy agent tổ chức chưa chia sẻ.
- Usage của "AgentForge Team": trang = tính tay = tổng theo người = tổng theo agent (1 credit).
- 117 người dùng: không ai có email viết hoa, không trùng, nên migration L3 an toàn.
- `EXPLAIN ANALYZE` danh sách run: 1,06 ms (cũ) so với 1,49 ms (mới), cache đã nóng.

## Việc người dùng cần làm

- **Secrets:** bấm "Make personal" cho `BANK_PIN`, `QUOTES_PASSWORD` (agent cá nhân "Browser Agent Demo" đang không dùng được chúng).
- **Knowledge Bases:** bấm "Make personal" cho "DR Test · Bảng giá nội bộ" và "LangStack · Docs (DOCX + HTML)" (đang gắn vào agent cá nhân và hiện "Not used").

## Rà soát toàn bộ sau O5 (2026-10-19)

Quét cả codebase tìm dấu vết của 6 nguyên nhân gốc (RC1–RC6), không chỉ đọc lại các commit:

| Kiểm | Kết quả |
|---|---|
| `active_org_id` còn được đọc ở đâu | chỉ `deps.selected_org_id` và `get_active_org` ✅ |
| So khớp theo người tạo trên tài nguyên dùng chung | 9 chỗ, đều là hạn mức và kiểm trùng tên, không phải kiểm quyền; nhưng tool/MCP của tổ chức vẫn tính theo người tạo (§Giới hạn) |
| Mọi route có `{agent_id}` gọi một kiểm quyền (script AST) | 9 route nghi vấn: 8 kiểm qua helper; **1 lỗ thật** 🐞15 |
| Giao diện quyết định theo tổ chức *đang chọn* cho một agent cụ thể | 12 chỗ dùng `useOrgRole`: đều là form tạo mới hoặc trang của tổ chức ✅ |
| Typecheck, lint, `KeepAlive`, migration dev, log frontend | 0 lỗi TS; 7 file lint lỗi có từ trước O0; không comment trong `KeepAlive`; dev ở head |

| # | Lỗi tìm thấy khi rà soát | Sửa |
|---|---|---|
| 🐞15 | Kết quả Auto-Optimize (chứa prompt của agent) vẫn mở được bởi người đã mất quyền Manage hoặc đã rời tổ chức | `_owned` đòi quyền Manage; test + thử ngược |
| 🐞16 | Ủy quyền (delegation) không giới hạn theo phạm vi: agent điều phối của tổ chức gọi được agent *cá nhân* của người chạy (tool, secret, KB cá nhân chạy trong luồng tổ chức), và ngược lại | `delegable()` = `step_space` + quyền Use, dùng ở 4 chỗ |
| 🐞17 | Ô chọn agent để ủy quyền trộn các phạm vi và chỉ có 20 agent đầu | `AgentSelectMenu` theo `space`, tìm kiếm phía server |
| 🐞18 | Viewer thấy tên secret, custom tool, MCP của tổ chức (§7.4 C ghi ❌) | `org_scope.seen_org` cho cả bốn loại tài nguyên |

Đính chính: ở báo cáo O4 tôi ghi danh sách ủy quyền "vẫn theo cùng người tạo". Thực ra lúc lưu và lúc chạy đã theo quyền Manage từ O1; chỉ đường khôi phục version còn theo người tạo. Vấn đề thật là 🐞16, không giới hạn phạm vi.

## Chưa làm

| | Việc | Vì sao |
|---|---|---|
| ⏸ | Kiểm trên trình duyệt từng vai trò (trang agent, Team, Settings → Organization, Usage, Secrets, KB, prompt, Approvals, Runs/Chat "Everyone's") | Không tạo được token đăng nhập cho tài khoản chính |
| ⏸ | Gửi lời mời qua email thật | Dev chưa cấu hình `RESEND_API_KEY`; đã kiểm bằng email giả và nhánh "copy link" |
| ⏸ | Xoá tổ chức trên Stripe test thật | Đã kiểm bằng Stripe giả (huỷ được, lỗi, đã huỷ trước đó) |
| — | Hạn mức và tên trùng của custom tool/MCP *của tổ chức* vẫn theo người tạo | Lỗi đúng/sai, không phải bảo mật; đề xuất sửa như secret (theo tổ chức) |
