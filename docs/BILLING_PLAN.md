# Billing (Plan & credits) — kế hoạch nâng cấp

Ngày 2026-10-28. Bạn yêu cầu: "Billing là big update nên hãy phân tích kỹ lưỡng, rà soát toàn bộ trước khi làm".

Tôi đã rà soát:
- giao diện: trang `/settings/billing` và 8 component `components/billing/*`;
- backend: `api/v1/billing.py` (1006 dòng: checkout, subscription, portal, webhook Stripe, giao dịch);
- cách trừ và hoàn credit cho một run (`workers/tasks.py`);
- thư viện Stripe đang dùng (14.4, API `2026-02-25.clover`);
- test webhook hiện có;
- dữ liệu thật của tài khoản demo và tài khoản chính.

Ảnh "trước" là tài khoản demo.

**Canvas (hiện trạng + 3 hướng):** https://claude.ai/artifact/AAerQzzvxW4pew73bUCSSx

Bạn chọn theo mọi đề xuất (2026-10-28): làm kỹ, cẩn thận vì liên quan tới thanh toán và cộng credit.

## 1. Lỗi phải sửa (không phụ thuộc giao diện)

| # | Lỗi | Bằng chứng | Hậu quả |
|---|---|---|---|
| E1 | **Không cộng credit hằng tháng cho người trả tiền.** Từ API 2025-03-31, Stripe bỏ `invoice.subscription` (nay là `invoice.parent.subscription_details.subscription`). `_handle_invoice_paid` đọc trường cũ, gặp `None` là thoát | Class `Invoice` của thư viện 14.4 không còn trường `subscription`. Test webhook chỉ dùng cấu trúc cũ nên không bắt được | Nếu endpoint webhook trên Stripe dùng phiên bản API mới (endpoint mới tạo mặc định là bản mới nhất), người đăng ký Pro/Business **không bao giờ** nhận 1.200 / 4.000 credit mỗi tháng |
| E2 | **`GET /billing/subscription` lỗi 500 với người có subscription.** `sub.current_period_end` đã chuyển sang từng item; truy cập trường cũ ném `AttributeError`, mà code chỉ bắt `StripeError` | Đã thử trên object của thư viện: `AttributeError` | Thẻ "Current plan" lỗi; không hiện ngày gia hạn hay ngày huỷ |
| E3 | Dòng hoá đơn không còn `price` (nay là `pricing.price_details.price`). `_plan_from_invoice` không đọc được gói, phải dựa vào tier đang lưu | Class `InvoiceLineItem` | Nếu `invoice.paid` đến trước `subscription.created` thì tier vẫn là free, và không cộng gì |
| E4 | **Bấm "Upgrade to Business" / "Switch plan" khi đã có subscription** bị backend từ chối (`ALREADY_SUBSCRIBED`) | `create_subscription` | Không đổi được gói trong app |
| E5 | **Thanh toán thất bại (`past_due`) thì không có nút sửa thẻ.** "Manage subscription" chỉ hiện khi `status == active` | `CurrentPlan.vue` | Người dùng không tự sửa được thẻ, subscription bị huỷ sau thời gian Stripe gia hạn |
| E6 | Chặn đăng ký trùng chỉ xét `active`. Đang `trialing` hoặc `past_due` vẫn tạo được subscription thứ hai | `create_subscription` | Có thể bị tính tiền hai lần |
| E7 | **Tổ chức không có cách lên gói trả phí.** Backend có `org/subscribe`, `org/portal`, `org/subscription` nhưng giao diện không gọi | Cả 3 tổ chức đều Free | Agent của tổ chức bị giới hạn tính năng của gói Free |
| E8 | Sổ giao dịch cá nhân lẫn giao dịch của tổ chức (`user_id` trùng, có `org_id`), với số dư sau là của tổ chức | 1 dòng trong dữ liệu | Số dư trong sổ nhảy lung tung |
| E9 | Một run lỗi hiện là "Refund −1" (khoản giữ chỗ đã được hoàn lại; tiền thật không đổi) | 1590 dòng như vậy, tổng −1606 | Đọc sổ thì tưởng bị trừ tiền |
| E10 | **Tài khoản được cấp tay Pro** (không có subscription Stripe) vẫn hiện "1,200 credits/month included", nhưng không có gì cộng credit cho họ | Cả demo và tài khoản chính | Hứa một điều không xảy ra |
| E11 | FAQ ghi "credit hằng tháng reset, không cộng dồn", nhưng code **cộng thêm** vào số dư. FAQ cũng ghi "đổi gói bất cứ lúc nào" (xem E4) | `FAQ.vue` và `_handle_invoice_paid` | Thông tin sai về tiền |
| E12 | Sau khi thanh toán, toast báo "Credits have been added" ngay. Thực tế credit đến qua webhook, có thể chậm vài giây | `billing.vue` | Có lúc số dư chưa đổi trong khi toast nói đã cộng |
| E13 | Stripe chưa cấu hình (dev, hoặc bản tự host) nhưng trang vẫn hiện mọi nút mua; bấm thì báo "Billing is not available" | Ảnh chụp | Gây nhầm lẫn |
| E14 | Có 2 ngưỡng "sắp hết credit": thẻ số dư dùng 20% hạn mức tháng (240 với Pro), Usage alerts dùng ngưỡng người dùng đặt (20) | `BalanceCard.vue` và `usage_alerts` | Hai cảnh báo nói hai điều khác nhau |
| E15 | Một khoản giữ chỗ treo từ 2026-04-09 (−1 credit, run không bao giờ kết thúc) | Dữ liệu | Nhỏ; kiểm tra xem tác vụ dọn run kẹt có xử lý khoản giữ chỗ không |

## 2. Hiện trạng giao diện

Trang dài khoảng 4.200 px ở 1440. Thứ tự các phần:
1. Số dư và gói hiện tại;
2. 3 gói với danh sách tính năng dài (giống trang `/pricing`);
3. bảng so sánh;
4. 3 gói credit;
5. bảng giá theo model (8 dòng);
6. lịch sử giao dịch;
7. FAQ.

Các vấn đề:
- **Câu hỏi hằng ngày không được trả lời.** Còn bao nhiêu? Tiêu bao nhiêu mỗi ngày? Đủ dùng tới bao giờ? Bao giờ được cộng thêm?
- **Thanh "518 / 1.2K"** coi số dư như phần còn lại của tháng. Thực tế số dư có thể lớn hơn hạn mức (4 người như vậy), và không có "tháng" nào được theo dõi.
- **Sổ giao dịch:** mỗi run một dòng, nhãn đỏ "Usage" lặp lại; tài khoản chính có 2.304 dòng, chia trang 10 dòng một.
- **Nội dung marketing** (danh sách tính năng, so sánh) chiếm phần lớn trang, cả với người đã trả tiền.
- **Không biết credit đi đâu**: không có tóm tắt theo agent hay model (Analytics có, nhưng không có liên kết).
- **Tổ chức:** chỉ có tab mua credit cho tổ chức; không có gói, không có sổ của tổ chức.

**Dữ liệu demo:**
- số dư 518, Pro được cấp tay;
- tiêu 202 credit trong 30 ngày (khoảng 6,7 mỗi ngày, đủ khoảng 77 ngày) và 21 credit trong 7 ngày;
- tiêu nhiều nhất: Browser Agent Demo 19, PL4b 12, Support Reply Drafter 10; eval, tối ưu hoá và các khoản khác 80;
- là owner của Demo Team (0 credit, Free).

## 3. Kịch bản

1. **Mở trang:** còn bao nhiêu credit, mỗi ngày tiêu bao nhiêu, đủ dùng tới khoảng ngày nào, lần cộng tiếp theo khi nào.
2. **Sắp hết:** mua thêm trong hai bước, và thấy số dư tăng khi tiền đã nhận.
3. **Đổi gói:** nâng lên Business, hạ xuống, huỷ. Biết rõ tiền và credit thay đổi thế nào.
4. **Thẻ bị từ chối:** thấy ngay, sửa ngay.
5. **Credit đi đâu:** theo agent, theo model, theo ngày; tháng này có gì bất thường.
6. **Kế toán:** hoá đơn, biên lai.
7. **Owner của tổ chức:** gói, credit và sổ của tổ chức, theo "Showing".
8. **Hiểu cách tính:** giá mỗi run theo model, research, ảnh; credit có cộng dồn không.

## 4. Chấm điểm: 15 / 40

| Tiêu chí | Điểm | Vì sao |
|---|---|---|
| Biết còn bao nhiêu, đủ tới khi nào | 2 | Thanh "/ 1.2K" gây hiểu nhầm; không có mức tiêu hay dự báo |
| Trạng thái gói và gia hạn đúng | 1 | E2, E5, E10 |
| Đổi gói, huỷ, sửa thẻ | 1 | E4, E5, E6, E7 |
| Mua credit | 3 | Mua được, nhưng E12, E13 |
| Credit đi đâu | 2 | Sổ từng run, refund âm, lẫn sổ tổ chức |
| Thông tin đúng (FAQ, cảnh báo) | 1 | E11, E14 |
| Bố cục, thứ bậc | 2 | 4.200 px, phần marketing đứng trước |
| Hoàn thiện (a11y, điện thoại) | 3 | Axe sạch sau ST0; trên điện thoại rất dài |

Mục tiêu: ≥ 34.

## 5. Ba hướng (canvas)

| | A · Tài khoản credit | B · Theo tab | C · Một trang, sắp lại |
|---|---|---|---|
| Bố cục | Đầu trang: số dư, mức tiêu mỗi ngày, "đủ tới khoảng …", lần cộng tiếp, nút "Buy credits" (mở bảng chọn gói credit). Tiếp theo là thẻ gói: trạng thái, "Change plan" (mở so sánh gói), "Manage billing". "Where credits went": 30 ngày, theo agent và model. Sổ gộp theo ngày ("34 runs · −42"). "How credits work" thu gọn | Overview / Plans / Buy credits / History, mỗi tab một URL `#…` | Giữ một trang, đưa phần của bạn lên đầu, thu gọn phần gói và FAQ, sổ gộp theo ngày |
| K1 nhìn một lần | ✓✓ | ✓ (tab Overview) | ✓ |
| K3 đổi gói | ✓✓ (trong ngữ cảnh) | ✓ | ✓ |
| K5 credit đi đâu | ✓✓ | ✓ (tab History) | ✓ |
| Chiều dài | Khoảng 1.300 px | Ngắn, nhưng phải chuyển tab | Khoảng 2.500 px |
| Rủi ro | Thấp; bảng chọn và so sánh gói phải dùng được trên điện thoại | Nội dung bị chia nhỏ | Vẫn dài |

**Đề xuất: A.** Billing theo "Showing": chọn tổ chức thì thấy gói, credit và sổ của tổ chức. Owner quản lý; người khác chỉ xem.

## 6. Thay đổi backend

| # | Thay đổi |
|---|---|
| S1 | Sửa E1–E3: đọc được **cả hai** cấu trúc Stripe (mới và cũ); bắt lỗi khi đọc subscription. Test webhook cho cấu trúc mới |
| S2 | Sửa E5, E6: cổng Stripe mở được với mọi khách có subscription (kể cả `past_due`); chặn đăng ký trùng với `trialing` và `past_due` |
| S3 | **Đổi gói trong app (E4):** mở cổng Stripe thẳng tới bước đổi gói hoặc huỷ (`flow_data`), cả cho cá nhân và tổ chức. Stripe tính phần chênh lệch |
| S4 | `GET /billing/summary?space=`: số dư, gói, nguồn gói (Stripe / cấp tay / free), trạng thái, ngày gia hạn hoặc huỷ, credit mỗi tháng và ngày cộng tiếp, mức tiêu 7/30 ngày, dự báo, top agent và model 30 ngày, Stripe có bật không, danh mục gói và gói credit |
| S5 | `GET /billing/activity?space=`: sổ gộp theo ngày. Các run gộp thành một dòng; run lỗi được hoàn thì tính 0; mua credit và credit theo gói là dòng riêng. Sổ cá nhân không chứa dòng của tổ chức (E8, E9) |
| S6 | Sau khi thanh toán: `GET /billing/checkout/{session_id}` (đang chờ / đã cộng). Trang chờ đến khi credit vào thật (E12) |
| S7 | Gói credit gắn với khách hàng Stripe và có hoá đơn, để biên lai nằm trong cổng Stripe (Q4) |
| S8 | Một ngưỡng "sắp hết" dùng chung: theo Usage alerts (E14) |
| S9 | Tổ chức: các trang trên theo `space=org`; owner quản lý, người khác chỉ xem (E7) |

## 7. Cần bạn quyết định

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Hướng nào? | **A** |
| Q2 | Billing theo "Showing" (tổ chức thì thấy billing của tổ chức)? Ai được mua credit và đổi gói cho tổ chức? | Có. Owner mua credit và đổi gói (như backend hiện nay); admin và thành viên chỉ xem số dư và chi tiêu. Nếu muốn admin cũng được mua, đó là một thay đổi quyền riêng |
| Q3 | Đổi gói, huỷ: qua cổng Stripe (mở thẳng bước đổi gói) hay gọi API Stripe trực tiếp trong app? | Qua cổng Stripe: Stripe lo tính chênh lệch và xác nhận thẻ, ít rủi ro hơn |
| Q4 | Gói credit tạo khách hàng Stripe và hoá đơn (biên lai trong cổng Stripe)? | Có |
| Q5 | Credit hằng tháng: giữ như code đang làm (cộng dồn, không hết hạn) và sửa FAQ, hay đổi thành reset mỗi tháng như FAQ ghi? | Giữ cộng dồn, sửa FAQ (reset là thay đổi chính sách tiền) |
| Q6 | Câu "hoàn tiền subscription trong 7 ngày, liên hệ support" có phải chính sách thật không? | Bạn xác nhận; nếu không chắc thì bỏ câu đó |
| Q7 | Tài khoản cấp tay: ghi "Pro, cấp bởi Heedpilot, không có credit hằng tháng"? | Có |
| Q8 | Làm S1–S2 (E1–E6) ngay, trước giao diện? | Có: đây là lỗi về tiền |

**Bạn chọn theo đề xuất (2026-10-28):** Q1 A · Q2 theo "Showing", owner quản lý · Q3 cổng Stripe · Q4 có hoá đơn · Q5 cộng dồn, sửa FAQ · Q6 bỏ câu 7 ngày (chưa xác nhận là chính sách) · Q7 có · Q8 có.

## 8. Các giai đoạn

| Giai đoạn | Việc | Kiểm thử |
|---|---|---|
| **BL0 — lỗi tiền** | S1, S2 | Test webhook cho cả 2 cấu trúc; test subscription mới; mutation |
| **BL1 — API** | S3–S9 | Test PG; phân quyền cá nhân và tổ chức |
| **BL2 — giao diện** | Hướng đã chọn; theo "Showing" | E2E thao tác thật (Stripe ở chế độ test nếu bạn cấp khoá test; không thì giả lập webhook); axe; 390 px |
| **BL3 — kết thúc** | `docs/features/billing.md`; ảnh trước / sau; bạn duyệt rồi mới commit giao diện | — |

## 9. Tiến độ

### BL0 — lỗi về tiền (xong, 7c788b6)
- Đọc được cả hai cấu trúc Stripe (invoice → subscription, dòng hoá đơn → price, subscription → ngày hết kỳ). Đây là E1–E3: với cấu trúc mới trước đây **không cộng credit hằng tháng** và `/billing/subscription` lỗi.
- Chặn đăng ký trùng khi subscription còn sống: active, trialing, past_due, unpaid (E6).
- **Lỗi mới tìm được:** thanh toán chậm (chuyển khoản) không bao giờ được cộng credit, vì code chỉ nghe `checkout.session.completed`, lúc đó tiền chưa về. Nay nghe thêm `checkout.session.async_payment_succeeded`, vẫn chỉ cộng một lần.
- Test dựng từ object thật của thư viện; 6 mutation đều bị bắt.

### BL1 — API (xong, 392041a)
- `GET /billing/summary`, `GET /billing/activity`, `GET /billing/checkout/{session}`.
- Cổng Stripe mở thẳng tới bước đổi gói / huỷ / sửa thẻ; nếu cài đặt của Stripe không cho thì mở trang đầu.
- Gói credit gắn với khách hàng Stripe và có hoá đơn.
- Stripe lỗi trả 502, nói rõ không tính tiền.
- Sổ giao dịch cá nhân không còn dòng của tổ chức.
- Test PG cho phân quyền (owner, admin, member, người mua); các mutation đều bị bắt.

### BL2 + BL3 — giao diện (xong, chờ bạn duyệt)
- Hướng A, theo "Showing": thẻ credit, thẻ gói, "Credit đi đâu", sổ theo ngày, các hộp chọn gói, mua credit, "How credits work" (FAQ đã sửa đúng với code).
- Quay về từ Stripe: chờ đến khi credit vào thật; xử lý cả trường hợp ngân hàng đang xử lý, thất bại, không tìm thấy giao dịch, chờ quá lâu.
- Gói đang huỷ có nút "Keep the plan".
- Tài liệu: `docs/features/billing.md`.
