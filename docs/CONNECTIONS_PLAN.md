# Connections: kết nối app bằng một cú bấm (P1, phần 1)

Ngày 2026-10-29. Đây là phần đầu của P1 trong `docs/CORE_CAPABILITIES_ANALYSIS.md` §2.1.

Bạn đã chốt hướng chung (theo đề xuất):
- thị trường quốc tế trước;
- khoảng 12 connector;
- chấp nhận polling cho trigger;
- hộp thư của agent làm trước Slack.

Tài liệu này rà soát những gì đang có, đưa ra 3 hướng kiến trúc và 3 hướng giao diện, chia giai đoạn và nêu câu hỏi. **Chưa code gì.**

Canvas (hiện trạng và phương án): https://claude.ai/artifact/HqDNNbR6rGsCKK5QXSCfLh

---

## 1. Đang có gì

**MCP Servers** (MC0–MC4, `tools/mcp/*`, trang `/mcp-servers`), là nền tốt:
- OAuth 2.1 cho MCP: PKCE, resource, issuer, CIMD/DCR, token mã hoá, tự refresh, cần đăng nhập lại khi refresh bị từ chối (`tools/mcp/oauth.py`).
- Chọn tool nào được dùng; mỗi tool có "asks first" (duyệt), khớp với thẻ duyệt mới.
- Kiểm tra sức khoẻ định kỳ, báo lỗi rõ, phạm vi cá nhân hoặc tổ chức (`core/org_scope`).
- Thư mục máy chủ đã kiểm (`tools/mcp/directory.yaml`): DeepWiki, Cloudflare Docs, Context7, Hugging Face (không cần đăng nhập); Linear, Notion, Sentry, Atlassian (Jira/Confluence), Stripe (OAuth, mới tới mức "tìm thấy cách đăng nhập"). **Chưa ai đăng nhập thật lần nào** (C5 còn treo).

**Secrets** (Settings → Secrets): từ C2, Slack, GitHub và Sheets đọc bí mật ở đây.

**Custom tools:** tự khai báo một HTTP API.

**Hiện trạng chụp lại ngày 2026-10-29:**
- Kết nối nằm ở Library → MCP Servers → "Add server": dán URL, hoặc "From the directory". Từ ngữ là của dev ("MCP", "URL often ending in /mcp").
- Trong thư mục không có app nào về email, lịch, CRM hay helpdesk: những thứ đội support, sales, vận hành cần.
- Không kết nối được ngay chỗ cần: khi cấu hình agent hay khi cài mẫu từ Gallery.
- Danh sách MCP của tài khoản demo đầy server thử nghiệm đang lỗi. Đây là dữ liệu test, không phải lỗi sản phẩm.

### Chấm điểm hiện trạng: 15 / 40

| Tiêu chí | Điểm |
|---|---|
| Tìm ra chỗ kết nối app | 1 |
| Kết nối mà không cần biết kỹ thuật | 2 |
| Đủ app cho khách chính (email, lịch, CRM, helpdesk, chat) | 1 |
| Mặc định an toàn (ghi thì hỏi trước) | 4 |
| Trạng thái và sức khoẻ rõ ràng | 3 |
| Kết nối ngay trong ngữ cảnh (agent, mẫu Gallery) | 1 |
| Dùng chung trong đội | 3 |
| Sự kiện, trigger | 0 |

---

## 2. Thực tế bên ngoài (tháng 10/2026)

| App | MCP chính thức có OAuth? | Ghi chú |
|---|---|---|
| Linear, Notion, Atlassian, Sentry, Stripe | Có (đã có trong thư mục) | Chưa đăng nhập thử |
| GitHub | Có: `api.githubcopilot.com/mcp/` | OAuth hoặc token |
| HubSpot | Có (GA 13/4/2026, có quyền ghi) | Cần tạo "MCP auth app" của HubSpot, tức cần tài khoản developer |
| Slack | Có | Admin của từng workspace phải duyệt từng client |
| Gmail, Calendar, Drive (Google) | Developer Preview | Phải vào chương trình preview. Theo một nguồn, Gmail MCP **không gửi được** email, chỉ soạn nháp |
| Outlook (Microsoft 365), Zendesk | Chưa xác minh được | — |

**Nếu tự làm connector Gmail:** các scope đọc và gửi thư là loại "restricted" hoặc "sensitive". Google bắt duyệt app, và với scope restricted thì phải qua **kiểm định bảo mật CASA hằng năm**; một đơn vị kiểm định báo giá khoảng 3.000 USD. Các nguồn còn lệch nhau scope nào thuộc loại nào, nên phải kiểm lại trên trang chính thức của Google.

Nguồn: [Google Workspace MCP](https://developers.google.com/workspace/guides/configure-mcp-servers), [Gmail MCP bị giới hạn](https://www.usecarly.com/blog/gmail-mcp/), [Remote MCP servers](https://mcpservers.org/remote-mcp-servers), [Skyvia: MCP servers 2026](https://skyvia.com/blog/best-mcp-servers/), [Scalekit: Gmail MCP vs API](https://www.scalekit.com/blog/gmail-mcp-vs-api), [Google: restricted scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification?hl=zh-cn), [Unipile: Google OAuth 2026](https://www.unipile.com/integrating-google-oauth-2-0-user-authentication-into-your-app/), [Leviathan: CASA](https://www.leviathansecurity.com/programs/google-casa-cloud-application-security-assessment). Phần lớn là blog thứ cấp; phải kiểm tài liệu chính thức của từng hãng trước khi làm.

---

## 3. Ba hướng kiến trúc

| | **A. MCP trước** (đề xuất) | B. Connector tự làm | C. Nền tảng tích hợp (Nango, Composio, Pipedream Connect) |
|---|---|---|---|
| Cách làm | Danh mục "Apps" gồm MCP server chính thức của các hãng, đăng nhập OAuth một cú bấm, dùng lại toàn bộ MC0–MC4 | App OAuth và tool của riêng mình cho từng hãng (Google, Microsoft, Slack, HubSpot…) | Thuê bên thứ ba lo OAuth, tool và sự kiện |
| Tốc độ | Nhanh: chủ yếu là danh mục và giao diện | Chậm: mỗi app vài tuần, cộng thời gian xét duyệt | Nhanh nhất về số lượng |
| Ai bảo trì tool | Hãng | Mình | Bên thứ ba |
| Trigger (sự kiện) | MCP không có sự kiện, nên phải làm riêng | Tự làm (webhook, watch, polling) | Có sẵn |
| Gmail | Chờ MCP của Google (preview, chưa gửi được) | Phải qua duyệt app và CASA hằng năm | Có, nhưng token và dữ liệu đi qua bên thứ ba |
| Bảo mật và câu chuyện "tin được" | Tốt: token ở mình, mọi hành động ghi qua thẻ duyệt | Tốt nhất | Yếu hơn: dữ liệu khách đi qua bên khác |
| Chi phí | Thấp | Cao (công sức và CASA) | Phí theo kết nối hoặc theo lượt gọi |

**Đề xuất A, kèm hai phần tự làm có chọn lọc:**
- **Hộp thư của agent** (phần 3 của P1): địa chỉ riêng cho mỗi agent, nhận email qua forward. Không cần scope Gmail, nên không vướng CASA.
- **Trigger:** làm riêng sau, cho các app có webhook (HubSpot, Linear, GitHub…) hoặc polling.

Gmail và Outlook đọc/gửi bằng hộp thư của chính người dùng thì để sau, khi MCP của Google hoặc Microsoft ra bản chính thức, hoặc khi bạn quyết định làm CASA (Q2).

---

## 4. Ba hướng giao diện

- **U1. Trang "Apps"** (mục riêng trên sidebar):
  - lưới app có logo, mô tả việc agent làm được, nút Connect;
  - trạng thái, ai kết nối, số agent đang dùng;
  - mở một app ra là danh sách hành động: đọc thì tự làm, ghi thì hỏi trước (bật/tắt từng cái).
  - MCP Servers và Custom tools chuyển xuống phần "Nâng cao".
- **U2. Kết nối ngay chỗ cần:**
  - trong Configuration của agent, nút "Thêm app" mở danh sách app và kết nối tại chỗ;
  - mẫu Gallery khai báo app cần dùng (`requirements.apps`), khi cài hiện "Kết nối HubSpot" ngay trong bước cài.
- **U3. Hướng dẫn lúc bắt đầu:** người mới chọn "đội bạn dùng app nào", kết nối, rồi nhận gợi ý mẫu phù hợp.

**Đề xuất U1 + U2.** U3 để sau, khi đã có đủ app.

---

## 5. Thiết kế backend (hướng A)

- **Danh mục app** (`tools/mcp/apps.yaml`, mở rộng từ directory.yaml): key, tên, logo (simple-icons), nhóm (Email & lịch, CRM, Helpdesk, Dự án, Tài liệu, Dev, Thanh toán), URL MCP chính thức, cách đăng nhập (`dcr`, `cimd`, hoặc `preregistered`), các hành động gợi ý, những hành động mặc định hỏi trước (mọi hành động ghi), link tài liệu, ngày kiểm.
- **Kết nối = một McpServer tạo từ danh mục** (thêm cột `app_key`): dùng lại OAuth, kiểm tra sức khoẻ, chọn tool, phạm vi. Không thêm bảng mới cho token.
- **Client đăng ký trước:** cho hãng không nhận DCR (HubSpot, có thể cả Slack). Client ID và secret để trong cấu hình máy chủ (`.env`), mã hoá khi lưu; admin bật hoặc tắt từng app.
- **Phạm vi:** giống MCP và Secrets: cá nhân hoặc tổ chức. Ghi rõ "kết nối bằng tài khoản của ai".
- **Agent:** trong cấu hình agent, chọn app thay vì chọn từng tool. Tool của app hiện dưới tên app, và ghi thì hỏi trước.
- **Gallery:** thêm `requirements.apps`; bước cài kiểm tra app đã kết nối chưa.

---

## 6. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **CN0** | Đăng nhập thật vào Linear, Notion, Atlassian, GitHub, HubSpot (C5), ghi lại cách đăng nhập và tool của từng app. **Cần tài khoản thử của bạn** (Q3) | Đăng nhập, liệt kê tool, gọi một lệnh đọc, gọi một lệnh ghi có duyệt |
| **CN1** | Danh mục `apps.yaml`, cột `app_key`, API danh sách app và kết nối | pytest, Postgres |
| **CN2** | Trang Apps (U1) | E2E trên tài khoản demo, axe, ảnh trước và sau; bạn duyệt |
| **CN3** | Kết nối ngay chỗ cần (U2): Configuration của agent, `requirements.apps` trong Gallery | Như trên |
| **CN4** | Client đăng ký trước (HubSpot; Slack nếu cần) | Đăng nhập thật |
| Sau | Gmail và Outlook (theo Q2), trigger theo sự kiện, hộp thư của agent | Plan riêng |

---

## 7. Câu hỏi cho bạn

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Kiến trúc: A (MCP trước), B (tự làm), hay C (nền tảng thứ ba)? | **A**, kèm hộp thư của agent tự làm |
| Q2 | Gmail và Outlook bằng hộp thư của người dùng: (a) chờ MCP chính thức của Google và Microsoft · (b) tự làm và qua duyệt app, CASA hằng năm · (c) tạm thời dùng hộp thư của agent (forward) cùng email gửi từ Heedpilot | **c ngay, a khi các hãng ra bản chính thức.** b chỉ khi có khách trả tiền cần nó |
| Q3 | Bạn tạo được tài khoản thử ở Linear, Notion, Atlassian, GitHub, HubSpot (đều có gói miễn phí) và tài khoản developer HubSpot không? Không có thì không kiểm được đăng nhập thật | **Có**: mình sẽ ghi từng bước tạo |
| Q4 | Giao diện: U1, U2, U3? | **U1 + U2** |
| Q5 | Sidebar: thêm mục "Apps", chuyển MCP Servers và Custom tools xuống phần "Nâng cao" trong Apps? | **Có** |
| Q6 | Kết nối thuộc không gian (cá nhân hoặc tổ chức) giống Secrets và MCP? | **Có** |

## 8. Tiến độ

Chưa code. Chờ Q1–Q6.
