# Settings — kế hoạch nâng cấp

Ngày 2026-10-28. Bạn yêu cầu: "Tiếp tục lên plan cho phần cải tiến / nâng cấp trang Settings (/settings)".

Làm theo cách đã dùng cho các trang trước: kịch bản → chấm điểm trên ảnh chụp → 3 hướng mockup bằng dữ liệu thật → bạn chọn → code → ảnh trước / sau → bạn duyệt rồi mới commit.

**Canvas (hiện trạng + 3 hướng):** https://claude.ai/artifact/39MaXfANb87j5Zw1QrePGq

Đã làm xong ST0–ST3; giao diện chờ bạn duyệt (§8).

Tôi đã đọc 12 trang trong `pages/settings/` và các component, API phía sau. Ảnh "trước" chụp từ tài khoản demo, dữ liệu thật, ở 1440 px và 390 px, có chạy axe.

## 1. Hiện trạng

### 1.1 Không có menu riêng cho Settings
- `/settings` là danh sách 12 liên kết chia 6 nhóm. Danh sách chỉ rộng 670 trên 1200 px.
- Bên dưới danh sách là **Security** (mật khẩu, 2FA, "Last login", "Sign out everywhere") và **Danger zone**. Ở 1440 px, cả hai nằm dưới mép màn hình.
- Mỗi trang con có nút "← Settings" ở góc phải header. Muốn đi từ Secrets sang API Keys phải quay về danh sách trước.
- **Profile** chỉ có 5 dòng: gói, credit, đã xác minh, cách đăng nhập, ngày tham gia. Gói và credit trùng với Billing. Muốn sửa tên phải mở popup.

### 1.2 Tên dễ nhầm
- "API Keys" thực ra là key của nhà cung cấp LLM (OpenAI, Anthropic, Google), tức BYOK.
- "Platform API Keys" mới là key để gọi Heedpilot.
- Nhóm "Developer" chứa cả BYOK.
- Menu người dùng ghi "API Keys" nhưng dẫn tới trang BYOK.

### 1.3 Nội dung bị đẩy xuống
Bốn trang (API Keys, Platform API Keys, Secrets, Observability) cùng một khuôn:
- một thẻ giới thiệu;
- rồi 4 ô kiểu "AES-256-GCM · Encrypted before storage".

Hai phần này chiếm khoảng 250 px trước khi tới nội dung thật.

### 1.4 Bảo mật tài khoản mỏng
- **Phiên đăng nhập.** Server đã lưu từng phiên theo thiết bị (Redis `rt:{user}:{sid}`), nhưng app chỉ có "Sign out everywhere". Không xem được đang đăng nhập ở đâu, không đăng xuất được một thiết bị.
- **Audit log của tài khoản demo:**
  - 557 sự kiện, trong đó 491 là "Login". Gộp theo (ngày, IP, trình duyệt) chỉ còn **15 dòng**.
  - Code ghi **26 loại** sự kiện, nhưng chỉ 11 loại có nhãn. 15 loại còn lại hiện tên thô, ví dụ `mcp_tool.approved` (28 lần), `prompt.released` (20 lần).
  - Bộ lọc chỉ có 8 loại.
  - Trình duyệt hiện thô: "Chrome/153.0.8010.12".

### 1.5 Không rõ áp dụng cho ai
- Secrets có hai loại: của bạn và của tổ chức. Platform key gắn với một space.
- Key BYOK (`user_api_keys`) và nơi nhận trace (`trace_exports`) chỉ có `user_id`, tức chỉ của bạn.
- Khi "Showing" là một tổ chức, không trang nào nói rõ những điều này.

### 1.6 Không thấy trạng thái chung
Tài khoản demo đang có:
- 2FA tắt;
- chưa có key BYOK;
- chưa có nơi nhận trace;
- chưa có Platform key;
- 3 secrets;
- cảnh báo khi dưới 20 credit.

Muốn biết những điều này phải mở từng trang.

### 1.7 Thiếu múi giờ
Digest email gửi lúc 9:00 UTC, tức 16:00 ở Việt Nam. Report gửi lúc 09:05 UTC. Chưa có chỗ chọn múi giờ.

### 1.8 Lỗi axe trên 9 / 12 trang

| Lỗi | Ở đâu |
|---|---|
| Chữ trắng trên nút xanh không đủ tương phản | Add Key, Create Key, Add Secret, Add Destination |
| Badge chữ 8 px | Pro, Verified, Active (Profile, Organization, Secrets) |
| 9 nút chỉ có biểu tượng, không có tên | Secrets (sửa, tạm dừng, xoá) |
| Nút không có tên | Audit log; nút bút chì của Profile ở 390 px |
| Nhãn 10 px, chữ mờ | Billing |
| Liên kết không phân biệt được với chữ | "API Documentation" (Platform API Keys) |

### 1.9 Phải giữ nguyên
- Mọi URL `/settings/*`. Có 86 chỗ trong code dẫn tới chúng, trong đó 16 chỗ ở backend (email, thông báo); riêng `/settings/billing` là 37 chỗ.

## 2. Kịch bản

1. **"Key OpenAI của tôi để ở đâu?"** Tìm ra trong một bước, nhờ tên rõ ràng hoặc ô tìm kiếm.
2. **Kiểm tra bảo mật:**
   - đang đăng nhập ở những thiết bị nào;
   - đăng xuất chiếc laptop bị mất;
   - xem có lần đăng nhập thất bại nào không, mà không phải lướt qua 491 dòng "Login".
3. **Đi lại giữa các mục:** sửa secret, rồi sang key BYOK, rồi sang trace export, không phải quay về danh sách.
4. **Làm việc trong một tổ chức:** biết cái nào là của mình, cái nào là của tổ chức.
5. **Nhìn một lần là biết cần làm gì:** 2FA đang tắt, sắp hết credit.
6. **Trên điện thoại:** đổi một cài đặt thông báo.

## 3. Chấm điểm: 14 / 40

| Tiêu chí | Điểm | Vì sao |
|---|---|---|
| Tìm đúng chỗ (tên, nhóm) | 2 | BYOK tên là "API Keys", nằm trong nhóm "Developer" |
| Đi giữa các mục | 1 | Không có menu, phải quay về danh sách |
| Nội dung trước, ít thừa | 2 | Thẻ giới thiệu và 4 ô trên 4 trang; Profile gần như trống |
| Bảo mật tài khoản (phiên, sự kiện) | 2 | Chỉ có "Sign out everywhere"; audit log toàn "Login" |
| Rõ phạm vi (bạn hay tổ chức) | 2 | Chỉ Secrets nói rõ |
| Nhất quán giữa các trang | 2 | Ba kiểu đầu trang khác nhau |
| Thấy trạng thái chung | 1 | Phải mở từng trang |
| Hoàn thiện (a11y, điện thoại) | 2 | Lỗi axe trên 9 / 12 trang |

Mục tiêu: ≥ 34.

## 4. Ba hướng (canvas)

Canvas có 5 board: hiện trạng, A (desktop và điện thoại), B, C. Tất cả dùng dữ liệu thật của tài khoản demo.

| | A · Menu Settings bên trái | B · Tổng quan trạng thái | C · Một trang dài |
|---|---|---|---|
| Bố cục | Menu riêng cho Settings, chia nhóm, có ô tìm kiếm. Mỗi mục kèm trạng thái ngắn ("2FA off", "3", "none"). Trang đang mở nằm bên phải. Trên điện thoại, `/settings` là danh sách menu này | `/settings` là lưới thẻ: mỗi thẻ có trạng thái và một nút hành động; trên cùng là "1 thing to look at". Trang con giữ nút "← Settings" | Profile, Security, Notifications… nằm trên một trang, mục lục dính bên phải. Billing và Organization vẫn là trang riêng |
| K1 tìm chỗ | ✓✓ (menu + tìm kiếm) | ✓ | ✓ (mục lục) |
| K3 đi lại | ✓✓ | ✗ (vẫn phải quay về) | ✓ (cuộn) |
| K5 trạng thái chung | ✓ (trạng thái ở từng mục) | ✓✓ | ✗ |
| K6 điện thoại | ✓✓ | ✓ | ✓ (trang rất dài) |
| Rủi ro | Thấp. Nuxt có route lồng nhau, mọi URL giữ nguyên | Trang tổng quan phải gọi 8 nguồn dữ liệu | Một trang tải mọi thứ; các trang dài (Secrets, Observability) không hợp ghép chung |

**Đề xuất: A**, thêm hai thứ của B:
- trạng thái ngắn ở từng mục menu;
- dải "cần xem" (ví dụ 2FA tắt) ở đầu trang Security.

Đi kèm với hướng nào cũng có:
- trang **Security** riêng: mật khẩu, 2FA, các thiết bị đang đăng nhập, sự kiện bảo mật gần đây, xoá tài khoản;
- đổi tên các mục (URL giữ nguyên);
- bỏ thẻ giới thiệu và 4 ô, thay bằng một dòng dưới tiêu đề;
- mỗi trang nói rõ phạm vi: của bạn, hay của tổ chức;
- sửa toàn bộ lỗi axe.

## 5. Thay đổi backend

| # | Thay đổi | Vì sao |
|---|---|---|
| S1 | **Phiên đăng nhập.** Lưu trình duyệt, IP, lúc đăng nhập và lúc dùng gần nhất vào hash của mỗi phiên (Redis, hết hạn cùng phiên). Thêm `GET /users/me/sessions` (đánh dấu phiên hiện tại) và `DELETE /users/me/sessions/{sid}`, có ghi audit. Phiên cũ không có `sid` thì không liệt kê được | Kịch bản 2 |
| S2 | **Danh mục audit** (`core/audit.py`, giống `core/notify.py`): mỗi loại có nhãn, nhóm (Đăng nhập, Bảo mật, Key và secret, Tool, Prompt, Tổ chức) và mức độ. Có test kiểm tra mọi `record_audit(...)` đều có trong danh mục. API lọc theo nhóm, gộp các lần lặp (loại, IP, trình duyệt, ngày theo múi giờ của bạn) kèm số lần. Server đọc user agent ra dạng "Chrome on macOS" | Kịch bản 2; hết tên thô |
| S3 | **Tóm tắt cho menu:** `GET /users/me/settings-summary` trả 2FA, số key BYOK, secrets, Platform key, nơi nhận trace, ngưỡng cảnh báo credit, vai trò trong tổ chức. Đếm bằng một lần truy vấn gộp | Trạng thái ở từng mục |
| S4 | **Múi giờ** (nếu Q5 đồng ý): cột `users.timezone` (IANA). Lần đầu lấy từ trình duyệt, sửa được. Digest gửi lúc 9:00 và report lúc 9:05 **theo giờ của bạn** | Kịch bản 5; múi giờ |
| S5 | Kiểm tra IP trong audit: ở dev luôn là `172.24.0.1` (gateway của docker). Xem lại việc đọc `X-Forwarded-For` sau proxy | IP đúng thì danh sách thiết bị mới có ích |

## 6. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **ST0 — sửa lỗi** | Lỗi axe (§1.8); nhãn cho 15 loại audit chưa có tên | axe sạch trên 12 trang |
| **ST1 — API** | S1, S2, S3, cùng S4 nếu đồng ý, S5 | Test PG; test "mọi loại audit đều có trong danh mục"; kiểm tra chỉ chủ tài khoản thấy và đăng xuất được phiên của mình |
| **ST2 — khung Settings** | Route lồng nhau `pages/settings.vue` với menu, tìm kiếm, trạng thái; danh sách menu trên điện thoại; đổi tên các mục | E2E thao tác thật: đi qua mọi mục, tìm kiếm; 390 px |
| **ST3 — các trang** | Trang Security mới; Profile sửa trực tiếp, không cần popup; Audit log gộp và lọc theo nhóm; Preferences (nếu có S4); bỏ thẻ giới thiệu; dòng phạm vi trên từng trang | E2E: đăng xuất một phiên khác (hai trình duyệt), bật 2FA, sửa tên |
| **ST4 — kết thúc** | `docs/features/settings.md`; ảnh trước / sau, chấm lại; bạn duyệt rồi mới commit giao diện | — |

## 7. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Hướng nào? | **A**, có trạng thái ở từng mục menu |
| Q2 | Đặt tên lại? | "API Keys" → **Model provider keys**; "Platform API Keys" → **Heedpilot API keys**; "Observability" → **Trace export**. URL giữ nguyên |
| Q3 | Lưu trình duyệt và IP của từng phiên để liệt kê thiết bị? | Có. Chỉ bạn thấy, và xoá khi phiên hết hạn |
| Q4 | Audit log: gộp các lần lặp và mặc định lọc nhóm "Bảo mật" (đăng nhập thất bại, mật khẩu, 2FA, phiên, key)? | Có; vẫn có lựa chọn "Tất cả" |
| Q5 | Thêm múi giờ (trang Preferences)? | Có. Lấy từ trình duyệt; digest và report gửi theo giờ của bạn |
| Q6 | Trên desktop, `/settings` mở trang nào? | Mở Profile, menu nằm bên trái. Trên điện thoại, `/settings` là danh sách menu |
| Q7 | Billing (trang dài: gói, mua credit, giá model, lịch sử, FAQ) có làm lại trong đợt này không? | Không. Chỉ đưa vào khung mới và sửa lỗi axe; làm lại Billing ở một đợt riêng |

**Bạn chọn "theo đề xuất, triển khai toàn bộ" (2026-10-28):** Q1 A · Q2 đổi tên như đề xuất · Q3 có · Q4 có · Q5 có · Q6 Profile (điện thoại: danh sách) · Q7 Billing chỉ vào khung mới và sửa axe.

## 8. Tiến độ

### ST1 — API (xong)
- **S1:** mỗi phiên lưu trình duyệt, IP và lúc đăng nhập. Có `GET /users/me/sessions` và `POST /users/me/sessions/sign-out {ids}` (đăng xuất nhiều phiên một lần, không bao giờ phiên đang dùng). "Sign out everywhere" có thêm `?others_only=true`.
- **S2:** danh mục `utils/audit.KINDS` (6 nhóm). `GET /audit-logs` gộp theo ngày và lọc theo một hoặc nhiều nhóm; thêm `GET /audit-logs/kinds`. Từ nay ghi thêm:
  - đăng nhập bằng 2FA, mã dự phòng, Google, GitHub;
  - mã 2FA sai;
  - tạo, xoay, thu hồi Heedpilot API key;
  - thêm, đổi giá trị, xoá secret;
  - đăng xuất một thiết bị.
- **S3:** `GET /users/me/settings-summary`.
- **S4:** cột `users.timezone` (migration `st1t2z3o4n5e`). Digest và report gửi lúc 9 giờ theo múi giờ của từng người.
- **S5 (lỗi thật):** audit log và admin log ghi IP của proxy, không phải IP người dùng. Nay đọc qua `client_ip()`, chỉ tin proxy trong danh sách.
- **Phát hiện khi chạy E2E:** tài khoản demo có khoảng 370 phiên còn hạn. Mỗi lần đăng nhập tạo một phiên sống 7 ngày, và đăng nhập lại trên cùng trình duyệt không xoá phiên cũ. Vì vậy giao diện gộp phiên theo thiết bị + IP, và API đăng xuất nhận nhiều phiên một lần.

### ST0 + ST2 + ST3 — giao diện (xong, chờ bạn duyệt)
- Khung `pages/settings.vue`: menu, tìm kiếm, trạng thái ngắn ở từng mục; trên điện thoại `/settings` là danh sách menu.
- Trang mới: Security, Preferences.
- Profile sửa trực tiếp; Audit log gộp theo nhóm và theo ngày.
- Bỏ thẻ giới thiệu và 4 ô ở 4 trang; mỗi trang có dòng phạm vi.
- Đổi tên các mục, URL giữ nguyên.
- Sửa lỗi axe (đã sạch trên 14 trang).
- Tài liệu: `docs/features/settings.md`.
