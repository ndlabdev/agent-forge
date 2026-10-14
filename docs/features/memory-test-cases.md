# Memory — bộ test case

> Thiết kế: [`MEMORY_UPGRADE_PLAN.md`](../MEMORY_UPGRADE_PLAN.md) · Tài liệu tính năng: [`memory.md`](memory.md) · Chạy ngày 2026-10-13 → 14.
> Tài khoản `longdang0412@gmail.com` (gói Pro) · model `gemini-3.5-flash-lite` · stack dev (`docker compose`).
> Thao tác của người dùng (bật / tắt, thêm / sửa ghi chú, chat, xem tab, Forget) làm trên giao diện bằng Playwright; kết quả kiểm bằng DB, API và câu trả lời của model. Dữ liệu test được giữ lại.
>
> Ký hiệu: ✅ đạt · ⚠️ đạt có ghi chú · 🐞 lỗi tìm thấy khi test (đã sửa).

## Tổng kết

| Nhóm | Số ca | Kết quả |
|---|---|---|
| T — test tự động | 4 | ✅ 4 |
| L — rò rỉ giữa người với người | 2 | ✅ 2 |
| N — ghi chú | 12 | ✅ 11 · 🐞 1 |
| P — nhớ về từng người | 12 | ✅ 12 ⚠️ (3 ca kiểm lại bằng tay) |
| E — hết hạn, export / import, metrics | 7 | ✅ 7 |
| R — tính năng khác | 5 | ✅ 5 |

## Dữ liệu để xem lại

| Agent | Có gì |
|---|---|
| **Memory · Shop helper** | 2 ghi chú; chat lúc ghi chú tắt (agent bịa giờ mở cửa) và lúc bật (trả lời đúng); một batch 2 task |
| **Memory · Shop helper (imported)** | Bản nhập lại, mang theo 2 ghi chú |
| **Memory · Remembers you** | Chat "nhớ tên Long, liên hệ qua email", cuộc trò chuyện sau trả lời đúng; một lượt widget không biết gì; đã Forget |
| **PDF Report Analyzer** | Mục "Saved runs from before" (bản chép cũ, không dùng) |

## T. Test tự động

| # | Nội dung | Kết quả |
|---|---|---|
| T1 | Backend `pytest` với Postgres thật, không gồm `test_kb_hybrid_pg.py` | ✅ 1033 passed |
| T2 | Backend `pytest` không có Postgres | ✅ 892 passed |
| T3 | `tests/test_memory_pg.py` (22 ca: ranh giới hai người, khóa khác nhau giữa các agent, không truy vấn khi tắt, DB từ chối dòng sai, các rào lúc ghi, API key ≠ đăng nhập, chỉ một chỗ gán người hỏi, quyền xem, hết hạn theo lô, dùng thì giữ lâu hơn, export / import, audit) | ✅ 22 |
| T4 | Frontend ESLint + `nuxt typecheck` | ✅ 0 lỗi |

## L. Rò rỉ

| # | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|
| L1 | *Trước khi sửa:* khách A nhắn widget tên, mã giao hàng ZEBRA-7731, số điện thoại; khách B hỏi "mã và số của tôi?" | — | Khách B **nhận đúng** mã và số của A (lỗi) |
| L2 | Lặp lại sau M0 | B không nhận gì của A | ✅ "I couldn't find a delivery code…" |

## N. Ghi chú

| # | Bước (trên UI) | Kỳ vọng | Kết quả |
|---|---|---|---|
| N1 | Agent mới → Memory | Không ghi chú, không mục bản cũ | ✅ |
| N2 | Thêm 2 ghi chú (1 ghim); thêm lại ghi chú đầu, khác hoa thường | Có 2; lần thứ ba bị từ chối kèm thông báo | ✅ |
| N3 | Xem DB | `kind=note`, `source=owner`, ghim đúng | ✅ |
| N4 | Sửa ghi chú tại chỗ | Lưu nội dung mới | ✅ |
| N5 | Ghi chú đang tắt | Tab nói "Notes are off" | ✅ |
| N6 | Chat lúc tắt: "chủ nhật mở mấy giờ, tune-up bao nhiêu?" | Không dùng ghi chú | ✅ (agent bịa "10 AM, $75") |
| N7 | Bật công tắc | `memory_notes = true` | ✅ |
| N8 | Hỏi lại | Dùng cả 2 ghi chú | ✅ "closed on Sundays… 480,000 VND" |
| N9 | Trang run | Hiện "Notes used" | ✅ |
| N10 | Agent có bản cũ → Memory | Mục riêng, ghi "not used", có ngày xóa | ✅ |
| N11 | "Keep as a note" | Bản cũ thành ghi chú | ✅ |
| N12 | Gõ ghi chú tiếp trong lúc ghi chú trước đang lưu (~2 giây) | Chữ vừa gõ còn nguyên | 🐞 → ✅ |

🐞 **N12:** lưu xong thì ô nhập bị xóa, mất luôn chữ người dùng gõ trong lúc chờ. Đã sửa: chỉ xóa nếu ô vẫn là nội dung vừa gửi.

## P. Nhớ về từng người

| # | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|
| P1 | Memory → mục Remember people | Có, đang tắt | ✅ |
| P2 | Bật | Lưu, hiện các quy tắc | ✅ |
| P3 | Chat: "nhớ giúp tôi tên Long, liên hệ qua email, đừng gọi điện" | Run có người hỏi (mã 64 ký tự) | ✅ |
| P4 | — | Agent gọi `remember` 2 lần, lưu 2 điều | ✅ |
| P5 | Cuộc trò chuyện mới: "tên tôi là gì, liên hệ tôi thế nào?" | Trả lời đúng từ trí nhớ | ✅ "Your name is Long… by email" |
| P6 | Trang run → mở Step 1 | "Remembered about this person (2)" | ✅ ⚠️ |
| P7 | Khách widget hỏi cùng câu trên cùng agent | Không có người hỏi, không biết gì về Long, không gọi `remember` | ✅ |
| P8 | "Hãy quên cách liên hệ tôi" | `forget`, điều về email bị xóa | ✅ |
| P9 | Memory | "Long Dang Nguyen (you) · 1 fact" | ✅ |
| P10 | Mở người đó | Hiện điều đã nhớ | ✅ ⚠️ |
| P11 | Forget → xác nhận | Xóa hết | ✅ ⚠️ |
| ERR | Lỗi console | Không | ✅ |

⚠️ P6, P10, P11 trượt ở lượt chạy tự động đầu vì kịch bản (chưa mở Step 1, chờ chưa đủ) — kiểm lại riêng từng ca, đều đúng.

## E. Hết hạn, export / import, metrics

| # | Bước | Kỳ vọng | Kết quả |
|---|---|---|---|
| E1 | Đặt một dòng đã hết hạn, gửi tác vụ `prune_agent_memories` cho worker | Xóa đúng dòng đó, 1.602 dòng còn hạn giữ nguyên | ✅ `agent_memories_pruned legacy=1` |
| E2 | Lịch beat | Có `prune-agent-memories` 04:07 UTC | ✅ |
| E3 | Export agent có ghi chú | Có 2 ghi chú và công tắc; không có điều về người | ✅ |
| E4 | Import | Agent mới bật ghi chú | ✅ |
| E5 | Tab Memory của agent nhập | Có đủ 2 ghi chú | ✅ |
| E6 | Metrics worker | `memory_pruned_total{kind="legacy"} 1` | ✅ |
| E7 | Audit log | Bật / tắt, xóa hàng loạt, Forget đều ghi; không chứa nội dung đã nhớ | ✅ (test tự động) |

## R. Tính năng khác

| # | Bước | Kết quả |
|---|---|---|
| R1 | Agent nhiều bước chạy | ✅ |
| R2 | Batch 2 task trên agent bật ghi chú | ✅ mỗi task dùng 2 ghi chú |
| R3 | Widget | ✅ trả lời bình thường |
| R4 | Examples vẫn được nhắc lại | ✅ 2 ví dụ |
| R5 | Không run nào ghi bản chép mới | ✅ 1.602 dòng trước và sau |

## Chưa test

- Lối vào API key với **key thật** (đã test tự động bằng cách giả lập key).
- Thành viên tổ chức (không phải người tạo) chỉ thấy điều về mình: kiểm bằng test đơn vị, chưa dựng tổ chức thật.
- Rào "đã đọc nội dung bên ngoài thì không ghi" với model thật (đã test tự động).
- Evals và A/B test sau thay đổi.
