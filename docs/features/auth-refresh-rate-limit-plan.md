# Kế hoạch: giới hạn tần suất `/auth/refresh`

> Trạng thái: **Giai đoạn 1 đã triển khai & kiểm thử** · 2026-10-06 · branch `fix/auth-refresh` · giai đoạn 2 chờ số liệu

## 1. Hiện trạng

| Điểm | Hiện tại | Hệ quả |
|---|---|---|
| Giới hạn | `rl:refresh:{ip}` **10 lần / 15 phút / IP** (`core/rate_limit.py:292`) | — |
| Khi nào gọi refresh | App là SPA (`ssr: false`), access token chỉ ở bộ nhớ (chống XSS) → **mỗi lần tải trang / mở tab mới** = 1 refresh; thêm 1 lần mỗi 15 phút mỗi tab | Người dùng F5 nhiều, mở nhiều tab, hoặc chuyển trang bằng link ngoài nhanh chóng chạm 10 |
| Khi refresh thất bại | Frontend coi **mọi lỗi** (429, mạng, timeout, 5xx) như phiên hết hạn → `forceLogout()` / về `/login` | Một lỗi tạm thời cũng đá người dùng ra |
| Khóa theo IP | Nhiều người chung IP (văn phòng, NAT nhà mạng, VPN) **dùng chung 10 lượt** | Cả văn phòng bị đăng xuất |
| **Production** | Caddy chạy ở container riêng → backend thấy IP của container Caddy; `TRUSTED_PROXIES` mặc định chỉ `127.0.0.1, ::1` và chỉ so sánh **IP chính xác** (không hỗ trợ dải CIDR) | Nếu `.env` production không khai báo IP của Caddy, **toàn bộ người dùng chung một IP** → cả nền tảng chỉ có 10 lần refresh / 15 phút (áp dụng cả cho login / register…). **Cần kiểm tra ngay trên server** |

Vì sao từng đặt giới hạn này: chặn spam vào endpoint. Nhưng refresh token là JWT có chữ ký, kèm phát hiện tái sử dụng
(theo session), nên **không thể dò/đoán** — giới hạn chặt theo IP không thêm bảo mật đáng kể mà gây hại cho người
dùng thật.

## 2. Đề xuất

### Giai đoạn 1 — sửa gốc (khuyến nghị làm ngay, ~0.5–1 ngày)

1. **Giới hạn theo phiên đăng nhập, không theo IP**
   - Đọc `sid` từ refresh token (verify chữ ký trước — token rác không có `sid` hợp lệ).
   - Token hợp lệ: `rl:refresh:sid:{sid}` **60 lần / 15 phút** (đủ cho F5 liên tục + nhiều tab; kẻ lấy được token
     cũng không spam được).
   - Trần theo IP nới rộng cho NAT: `rl:refresh:ip:{ip}` **600 lần / 15 phút** (chống flood hạ tầng).
   - Token rác / thiếu / sai chữ ký: `rl:refresh:bad:{ip}` **30 lần / 15 phút** (chặn dò quét), trả 401 như cũ.
2. **Frontend không đăng xuất vì lỗi tạm thời**
   - Chỉ đăng xuất khi refresh trả **401** (token hết hạn / thu hồi / tái sử dụng).
   - 429: chờ theo `Retry-After` (tối đa 1 lần), sau đó hiện thông báo "Too many requests — retrying" thay vì
     về `/login`.
   - Lỗi mạng / timeout / 5xx: thử lại với backoff (1 s, 3 s), giữ nguyên trang, hiện toast "Connection problem".
   - Middleware `auth.ts`: chỉ chuyển `/login` khi lỗi là 401.
3. **`TRUSTED_PROXIES` hỗ trợ dải CIDR** + cố định subnet mạng Docker trong `docker-compose.prod.yml`
   (vd. `172.28.0.0/24`) và đặt mặc định `TRUSTED_PROXIES` khớp dải đó; log cảnh báo một lần khi request có
   `X-Forwarded-For` đến từ IP nội bộ không nằm trong danh sách (dấu hiệu cấu hình sai).

### Giai đoạn 2 — giảm số lần refresh (tuỳ chọn, ~0.5 ngày)

4. **Chia sẻ access token giữa các tab** bằng `BroadcastChannel` (trong bộ nhớ, không ghi storage → giữ nguyên
   chính sách chống XSS): tab mới hỏi tab đang mở trước khi gọi refresh; chỉ một tab làm refresh định kỳ.
5. **Quan sát**: metric Prometheus `auth_rate_limited_total{endpoint}` + alert khi tăng đột biến.

### Không làm

- Lưu access token vào `localStorage` / cookie đọc được bằng JS — đi ngược quyết định bảo mật CRIT-SEC-2.
- Bỏ hẳn giới hạn — vẫn cần trần chống flood.

## 3. Bảo mật — đánh giá thay đổi

| Rủi ro | Trước | Sau |
|---|---|---|
| Dò / đoán refresh token | Không khả thi (JWT ký + reuse detection) | Không đổi; token rác bị giới hạn 30 / 15 phút / IP |
| Kẻ có token bị đánh cắp spam refresh | Giới hạn theo IP (dễ đổi IP) | Giới hạn theo **session** — đổi IP không giúp; reuse detection vẫn thu hồi session |
| Flood hạ tầng | 10 / IP | 600 / IP + 30 token rác / IP |
| Giả mạo `X-Forwarded-For` | Đã chặn (chỉ tin proxy trong danh sách) | Không đổi; CIDR chỉ áp cho dải nội bộ do mình khai báo |

## 4. Kiểm thử dự kiến

| # | Case | Kỳ vọng |
|---|---|---|
| R1 | F5 30 lần trong 5 phút | Vẫn đăng nhập |
| R2 | 5 tab mở cùng lúc, tải lại cả 5 | Không tab nào bị đăng xuất |
| R3 | 3 tài khoản cùng 1 IP, mỗi người 20 lần tải trang | Không ai bị đăng xuất |
| R4 | 61 refresh cùng 1 session trong 15 phút | Lần 61 → 429; frontend **không** đăng xuất, chờ rồi thử lại |
| R5 | 31 request token rác từ 1 IP | 401 ×30, rồi 429 |
| R6 | Refresh token đã dùng lại (reuse) | 401 → đăng xuất, session bị thu hồi (như cũ) |
| R7 | Backend tắt 10 s rồi bật lại | Trang không về `/login`; hiện "Connection problem" rồi tự hồi phục |
| R8 | Request qua Caddy (prod-like compose) | Rate limit tính theo IP thật của client, không phải IP Caddy |
| R9 | Unit test: khóa limiter, CIDR, frontend phân loại lỗi | Pass |

## 5. Việc cần làm ngay trên production (không cần code)

Kiểm tra `.env` production có `TRUSTED_PROXIES` chứa IP container Caddy chưa. Nếu chưa, tạm thêm IP đó (xem bằng
`docker inspect <caddy> --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'`) rồi restart backend.

## 6. Kết quả triển khai giai đoạn 1

### Phát hiện thêm trong lúc làm (đã sửa)

| # | Vấn đề | Mức độ | Sửa |
|---|---|---|---|
| X1 | Làm đúng theo `.env.example` (`TRUSTED_PROXIES=127.0.0.1,::1`) thì backend **không khởi động** — config chỉ đọc JSON cho kiểu danh sách. Cũng áp dụng cho `ALLOWED_ORIGINS`, `UPLOAD_ALLOWED_TYPES`. Hệ quả: production nhiều khả năng **không đặt** biến này → mọi người dùng chung IP Caddy | Cao | Nhận cả JSON lẫn dạng phân tách dấu phẩy |
| X2 | **5 tab tải lại cùng lúc → cả 5 bị đăng xuất**: các request cùng mang token cũ, mỗi cái xoay vòng thêm một lần → token của tab khác bị coi là "dùng lại" → thu hồi cả phiên | Cao (khôi phục trình duyệt nhiều tab) | Xoay vòng **nguyên tử** (Lua compare-and-rotate) |
| X3 | **F5 liên tục khi refresh đang chạy**: trình duyệt huỷ response chứa cookie mới → sau 30 s token cũ bị coi là "dùng lại" → đăng xuất | Trung bình | Trong 30 s ân hạn, token cũ nhận **lại đúng token mới** (lưu tạm, mã hoá AES-GCM gắn với session, tự hết hạn) |
| X4 | Khi mất kết nối, trang chỉ hiện khung tải trống | Thấp | Thông báo *Connection problem* 30 s + nút **Retry** |

### Kiểm thử

- Backend: **758 passed** (thêm 16 test: giới hạn theo session / IP / token rác, CIDR, cảnh báo proxy, đọc biến danh
  sách, 5 tab đồng thời, thua race xoay vòng, response bị huỷ, token cũ quá ân hạn vẫn bị thu hồi, seal gắn session).
- Frontend: typecheck + ESLint sạch.

| # | Case | Kết quả |
|---|---|---|
| R1 | F5 30 lần trong 30 s | ✅ 30/30 refresh = 200, vẫn đăng nhập |
| R2 | 5 tab cùng một phiên, tải lại đồng loạt 3 lần | ✅ (trước khi sửa X2: ❌ cả 5 tab bị đăng xuất) |
| R3 | 3 phiên cùng một IP × 20 lần tải trang (60 refresh) | ✅ |
| R4 | Vượt giới hạn phiên | ✅ 58 × 200 rồi 429 — **vẫn đăng nhập** (trước khi sửa X3: ❌ bị đăng xuất) |
| R5 | 32 token rác từ một IP | ✅ 401 × 30, rồi 429 |
| R6 | Token cũ dùng lại sau 30 s ân hạn | ✅ 401, cả phiên bị thu hồi (chống trộm token giữ nguyên); trong ân hạn trả lại đúng token mới |
| R7 | Backend tắt ~10 s | ✅ ở lại trang, hiện *Connection problem* + Retry; bật lại dùng tiếp |
| R8 | Qua Caddy thật | ✅ cấu hình mới: mỗi client một khoá theo IP thật; cấu hình cũ: mọi client chung IP Caddy + log `untrusted_proxy` |

### Triển khai

1. Deploy backend trước (tương thích frontend cũ), rồi frontend.
2. **Một lần**: `docker compose -f docker-compose.yml -f docker-compose.prod.yml down && … up -d` để tạo lại mạng
   với subnet cố định (`APP_SUBNET`, mặc định `172.28.0.0/24` — đổi nếu trùng mạng trên server).
3. Nếu có load balancer khác phía trước Caddy, thêm địa chỉ / dải của nó vào `TRUSTED_PROXIES`.
4. Sau deploy: kiểm tra log không còn `untrusted_proxy`.
