# OAuth 2.1 cho MCP (#4 — giai đoạn 3) — phân tích & thiết kế

> Trạng thái: **Hoãn** (2026-10-05) — đã phân tích, chưa triển khai. MCP hiện dùng API key (Claude Code, Cursor, VS Code…); claude.ai / ChatGPT cần phần này · Thuộc [agent-interop.md](agent-interop.md)

## 1. Vấn đề

Hiện agent gọi được qua MCP bằng **API key** dán vào cấu hình — hợp với Claude Code, Cursor, VS Code (người dùng kỹ
thuật, tự dán header). Nhưng phần lớn người dùng dùng **claude.ai / Claude Desktop / Claude mobile** và **ChatGPT**:
ở đó họ chỉ nhập **URL** của server (custom connector) và bấm *Connect*. Các ứng dụng này **không có ô dán API key**
cho người dùng thường — chúng đăng nhập bằng **OAuth**: mở trang đăng nhập + đồng ý của AgentForge, người dùng bấm
"Cho phép", rồi ứng dụng tự nhận token.

| Cách xác thực của Claude (tài liệu chính thức) | Có dùng được với AgentForge hôm nay? |
|---|---|
| `oauth_cimd` / `oauth_dcr` — mặc định | **Không** (chưa có OAuth) |
| `static_headers` — API key trong header | **Beta, chỉ một số tổ chức**, Owner nhập — không phải người dùng thường |
| `none` — không xác thực | không chấp nhận được (agent tốn credit) |

ChatGPT tương tự: OAuth (CIMD / DCR / client cố định) hoặc không xác thực.

**→ Không có OAuth, AgentForge không vào được claude.ai và ChatGPT** — hai nơi có nhiều người dùng nhất.

## 2. OAuth 2.1 cho MCP hoạt động thế nào (spec 2026-07-28 + tài liệu Claude / ChatGPT)

```
Claude/ChatGPT                    AgentForge
  │ POST /api/v1/mcp (không token) ─►  401  WWW-Authenticate: Bearer resource_metadata="…"
  │ GET  resource_metadata ─────────►  {resource: <URL MCP>, authorization_servers: [<issuer>], scopes_supported}
  │ GET  <issuer>/.well-known/oauth-authorization-server ─► endpoints, PKCE S256, CIMD/DCR, iss…
  │ (CIMD) client_id = URL tài liệu của client  | (DCR) POST /register → client_id
  │ mở trình duyệt: /oauth/authorize?client_id&redirect_uri&code_challenge(S256)&state&resource&scope
  │            người dùng đăng nhập AgentForge → màn hình đồng ý (tên app, host redirect, agent nào) → Cho phép
  │ ◄── redirect_uri?code=…&state=…&iss=<issuer>
  │ POST /token (form-urlencoded): code + code_verifier + resource ─► access_token (+ refresh_token)
  │ POST /api/v1/mcp  Authorization: Bearer <access_token> ─► chạy như hôm nay
  │ access hết hạn → POST /token grant_type=refresh_token (xoay vòng)
```

Ba vai trò: **MCP server** (resource server — đã có), **authorization server** (phải làm mới), **client**
(Claude / ChatGPT / Claude Code — có sẵn).

## 3. Yêu cầu đã kiểm chứng (đọc trực tiếp)

**Spec MCP 2026-07-28** — authorization, authorization-server-discovery, client-registration, security-considerations:

- MCP server **phải** có Protected Resource Metadata (RFC 9728): `resource`, `authorization_servers`; trả `401` +
  `WWW-Authenticate: Bearer resource_metadata=…` (hoặc well-known `/.well-known/oauth-protected-resource/<path>`).
- Authorization server: OAuth 2.1, metadata RFC 8414 tại `<issuer>/.well-known/oauth-authorization-server`;
  `code_challenge_methods_supported: ["S256"]` (thiếu → client **phải từ chối**); `iss` trong response (RFC 9207,
  sắp thành bắt buộc).
- Đăng ký client: **CIMD** (khuyến nghị — `client_id` là URL HTTPS trỏ tới JSON của client; server tải về, kiểm
  `client_id` khớp URL, `redirect_uri` nằm trong danh sách) · **DCR** (RFC 7591, *deprecated* nhưng vẫn dùng rộng) ·
  client đăng ký trước.
- Token: gắn **audience** (`resource`, RFC 8707) — server **chỉ** nhận token cấp cho chính nó; access token ngắn hạn;
  **refresh token phải xoay vòng** với public client; endpoint HTTPS; redirect URI khớp **chính xác**; màn hình đồng ý
  **phải hiện rõ hostname của redirect**, cảnh báo thêm khi chỉ có redirect `localhost`; chống SSRF khi tải CIMD.

**Claude** ([Authentication for connectors](https://claude.com/docs/connectors/building/authentication)) — chặt hơn spec:

| Điểm | Yêu cầu |
|---|---|
| Bắt đầu đăng nhập | **phải** là `401` có `resource_metadata` (bỏ qua header trên `200`) |
| `resource` | **bằng đúng** URL người dùng nhập, kể cả path |
| `authorization_servers` | chỉ dùng phần tử **đầu tiên** |
| Chọn CIMD | chỉ khi metadata có **cả** `client_id_metadata_document_supported: true` **và** `"none"` trong `token_endpoint_auth_methods_supported`; thiếu → lùi về DCR |
| Redirect | web / Desktop / mobile: `https://claude.ai/api/mcp/auth_callback`; Claude Code: loopback `http://localhost:<cổng bất kỳ>/callback` và `http://127.0.0.1:<cổng>/callback` (khớp **bỏ qua cổng**); CIMD của Claude Code: `https://claude.ai/oauth/claude-code-client-metadata` |
| PKCE | luôn `S256` |
| Scope | lấy từ `scope` trong `WWW-Authenticate`, không có thì từ `scopes_supported`; tự thêm `offline_access` nếu AS liệt kê → có refresh token |
| `/token` | `application/x-www-form-urlencoded`; refresh hỏng → `invalid_grant`; refresh chủ động 5 phút trước hạn và khi gặp `401` |
| Thời gian | discovery / register / token ≤ **10 s**, refresh ≤ 30 s |
| Mạng | gọi từ `160.79.104.0/21` — AS phải truy cập được từ Internet |
| DCR | tạo **client mới mỗi lần kết nối** → khuyến nghị CIMD cho lưu lượng lớn |

**ChatGPT** ([Authentication](https://developers.openai.com/plugins/build/auth)):
- CIMD ưu tiên (`https://chatgpt.com/oauth/client.json`), DCR vẫn hỗ trợ; xác thực ở `/token`: `none` hoặc `private_key_jwt`.
- Redirect: `https://chatgpt.com/connector/oauth/{callback_id}`, hoặc **ổn định** `https://chatgpt.com/connector_platform_oauth_redirect`
  khi AS khai `authorization_response_iss_parameter_supported: true` và trả `iss` ở **mọi** response.
- Protected Resource Metadata **phải** có `scopes_supported`; `resource` gửi ở cả authorize lẫn token → ghi vào audience.

## 4. Hiện trạng AgentForge liên quan

| Có | Ảnh hưởng thiết kế |
|---|---|
| Đăng nhập web: access token **trong bộ nhớ** frontend, refresh token **cookie httpOnly** `SameSite=Strict`, path `/api/v1/auth/refresh` | màn hình đồng ý phải là **trang frontend**; trang tự lấy lại phiên qua `/auth/refresh` (request cùng site → cookie Strict vẫn gửi) — **phải kiểm chứng bằng điều hướng chéo site thật** |
| Trang `/login` luôn về `/` sau khi đăng nhập | cần `?redirect=` (chỉ đường nội bộ) để quay lại trang đồng ý |
| Có 2FA | luồng đồng ý đi qua đăng nhập 2FA bình thường |
| `app/interop`: `authenticate()` nhận `af_…` | thêm loại token OAuth; `401` thêm `resource_metadata` + `scope` |
| SSRF guard (`app/tools/_ssrf.py`) | dùng khi tải CIMD |
| Caddy chỉ chuyển `/api/*` về backend | thêm route `/.well-known/oauth-*` |

## 5. Quyết định thiết kế

1. **Tự làm authorization server trong backend** (không thêm IdP ngoài như Auth0 / Keycloak): người dùng đã đăng nhập
   AgentForge; thêm hệ thống ngoài = thêm hạ tầng, chi phí, tài khoản thứ hai. Bề mặt nhỏ: 2 metadata, `authorize`,
   `token`, `register`, `revoke`.
2. **Hỗ trợ cả CIMD (chính) và DCR (tương thích)**: CIMD là chuẩn được khuyến nghị và Claude / ChatGPT ưu tiên; DCR vì
   client khác (Inspector, VS Code, client cũ) có thể chỉ biết DCR. Client DCR không dùng tới bị dọn sau 30 ngày.
3. **Public client + PKCE S256 bắt buộc**, `token_endpoint_auth_methods_supported: ["none"]` (đủ cho Claude, ChatGPT,
   Claude Code). `private_key_jwt` của ChatGPT: để sau.
4. **Token mờ (opaque), lưu băm** như platform key, tiền tố `afo_`: access **1 giờ**, refresh **30 ngày, xoay vòng**,
   dùng lại refresh cũ → thu hồi cả "họ" token (phát hiện bị đánh cắp). Gắn: user, client, **resource** (URL MCP),
   scope, **agent được chọn lúc đồng ý**.
5. **Màn hình đồng ý** (frontend `/oauth/authorize`): tên ứng dụng (từ CIMD / DCR, nhãn "đã xác minh" cho
   claude.ai / chatgpt.com), **hostname của redirect** (bắt buộc), cảnh báo khi chỉ có `localhost`, **chọn agent**
   (tất cả agent đã mở MCP, hoặc vài agent), quyền sẽ cấp, *Cho phép* / *Từ chối*. Lỗi trước khi xác thực được
   `client_id` + `redirect_uri` → hiện lỗi tại trang, **không bao giờ redirect** (chống open redirect).
6. **Scope** = scope đang dùng (`agents:read runs:create runs:read`) + `offline_access`; `401` ghi rõ scope cần.
7. **Một issuer = origin công khai** (`PUBLIC_API_URL`); `authorization_endpoint` trỏ về frontend; trả `iss` ở mọi
   response → ChatGPT dùng redirect ổn định.
8. **Quản lý**: trang **Settings → Connected apps** (ứng dụng, agent, lần dùng cuối, *Thu hồi*). Thu hồi = token chết
   ngay.
9. **Gói Pro+** như MCP/A2A; credit tính cho người đã đồng ý.
10. **Chưa làm**: OAuth cho A2A (card khai `oauth2` — sau), `private_key_jwt`, mTLS của ChatGPT, Enterprise Managed Auth.

## 6. Kế hoạch

| Bước | Nội dung |
|---|---|
| 1 — AS lõi | bảng `oauth_clients`, `oauth_codes`, `oauth_tokens`; metadata RFC 9728 (theo path) + RFC 8414; `/oauth/register` (DCR); tải + cache CIMD (SSRF guard, ≤ 3 s, kiểm `client_id` = URL, redirect khớp, loopback bỏ qua cổng); `/oauth/authorize/preview` + `/decision`; `/oauth/token` (code + PKCE + resource; refresh xoay vòng + phát hiện tái sử dụng; lỗi RFC 6749); `/oauth/revoke` |
| 2 — Resource server | `authenticate()` nhận `afo_…` (kiểm hạn, audience = URL endpoint, scope, agent); `401` có `resource_metadata` + `scope`; Caddy route `/.well-known/oauth-*` |
| 3 — Giao diện | trang đồng ý; `/login?redirect=`; Settings → Connected apps; tab Connect: hướng dẫn "Add custom connector" cho claude.ai / ChatGPT |
| 4 — Kiểm thử | unit theo từng MUST (PKCE, redirect, audience, rotation, reuse, `iss`, lỗi); E2E bằng client OAuth thật: Python SDK `OAuthClientProvider`, **Claude Code** (CIMD + loopback, có mở trình duyệt); **claude.ai / ChatGPT thật** cần URL HTTPS công khai → tunnel tạm (cần bạn đồng ý, xem rủi ro) |

**Rủi ro:** đây là phần **nhạy cảm bảo mật nhất** của #4 (cấp quyền dùng tài khoản + credit cho ứng dụng ngoài): open
redirect, đánh cắp code, đồng ý giả mạo (clickjacking — trang đồng ý phải chặn iframe), SSRF qua CIMD, token lộ. Mỗi
điểm có test riêng. Test với claude.ai / ChatGPT thật bắt buộc phải mở server dev ra Internet qua tunnel trong lúc test
— chỉ làm khi bạn đồng ý, với user tạm, đóng ngay sau đó.

## Nguồn
- MCP 2026-07-28: [authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) ·
  [server discovery](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/authorization-server-discovery) ·
  [client registration](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/client-registration) ·
  [security considerations](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/security-considerations)
- Claude: [Authentication for connectors](https://claude.com/docs/connectors/building/authentication) ·
  [Add a custom connector](https://claude.com/docs/connectors/custom/remote-mcp)
- ChatGPT: [Authentication](https://developers.openai.com/plugins/build/auth) ·
  [Developer mode](https://developers.openai.com/api/docs/guides/developer-mode)
