# Schedules — bộ test case

> Kế hoạch: [`SCHEDULES_PLAN.md`](../SCHEDULES_PLAN.md) · Tài liệu tính năng: [`schedules.md`](schedules.md) · Chạy ngày 2026-10-15.
>
> Tài khoản chính (gói Pro) · stack dev.
> - Test tự động: `tests/test_schedules_pg.py` (Postgres thật) và `tests/test_schedule_cron.py`.
> - Thử trên trình duyệt: Playwright; mọi lần chờ có giới hạn thời gian.
> - Dữ liệu giữ lại để xem:
>   - agent **Sched · Fails**: lịch "SC0 probe", đang tạm dừng;
>   - agent **Eval · Sneaky**: lịch "Morning briefing" (gửi email kết quả) và lịch cron tuỳ chỉnh, cả hai đang tạm dừng.
>
> Ký hiệu: ✅ đạt · 🐞 lỗi tìm thấy khi test (đã sửa).

## Tổng kết

| Phase | Tự động | Thử ngược (mutation) | Trình duyệt / chạy thật | Lỗi tìm thấy |
|---|---|---|---|---|
| SC0 — chặn rủi ro | 11 + 52 (cron) | 3 bị bắt | 5 | — |
| SC1 — đúng giờ | 5 | 2 bị bắt | 4 (beat thật) | 1 (cách đo chu kỳ) |
| SC2 — thấy được | 4 | — | 9 | 2 (regex cron ở frontend; Run now không được đếm) |
| SC3 — gửi kết quả | 5 | 1 bị bắt | 6 | 1 (null làm lỗi 500) |

Toàn bộ backend: **1.143 test đạt** với Postgres. Typecheck và lint frontend sạch với các file đã sửa.

## SC0

| # | Kiểm tra | Kết quả |
|---|---|---|
| 0.1 | Hai tick cùng lúc với một lịch đến hạn | ✅ đúng 1 run, lịch chuyển sang lần sau |
| 0.2 | Run trước còn `pending` / `waiting_approval` | ✅ bỏ qua (`still_running`), lịch chuyển sang lần sau |
| 0.3 | Lỗi, lỗi, thành công, rồi 5 lần lỗi / hết giờ liên tiếp; hook kết thúc run được gọi hai lần cho mỗi run | ✅ tạm dừng ở lần lỗi thứ 5 liên tiếp, đúng 1 thông báo; Resume đưa bộ đếm về 0 |
| 0.4 | Run con (có `parent_run_id`) bị lỗi | ✅ không tính |
| 0.5 | Thành viên bị gỡ khỏi agent, rồi lịch tới hạn | ✅ tạm dừng (`access_lost`), không tạo run, 1 thông báo; Resume bị từ chối |
| 0.6 | Bị xoá khỏi / tự rời tổ chức | ✅ lịch trên agent của tổ chức tạm dừng ngay; lịch trên agent cá nhân vẫn chạy |
| 0.7 | Chủ tổ chức với lịch của thành viên | ✅ thấy, tạm dừng được, xoá được; Resume → 403; sửa → 404 |
| 0.8 | Tạm dừng / tiếp tục gửi hai lần | ✅ không đổi trạng thái; không gửi body thì vẫn đảo như cũ |
| 0.9 | 8 lần tạo cùng lúc; giới hạn mỗi tài khoản | ✅ đúng 5 lịch mỗi agent; vượt giới hạn tài khoản → 400 |
| 0.10 | Giới hạn tần suất ghi; người khác thao tác | ✅ cùng một khoá cho mỗi người; người khác → 404 |
| 0.11 | `0,1 * * * *`, `0,59 * * * *`, `*/1 9 * * *`, `0,1 9 1 * *`, `58,59 23 * * *`, `*/2`, lưu ở 6 thời điểm khác nhau | ✅ bị từ chối ở mọi thời điểm; `0 0 30 2 *` → "never runs" |
| 0.12 | Trình duyệt: tạo lịch trên agent lỗi (Anthropic hết credit), cho tới hạn 5 lần | ✅ tự dừng sau đúng 5 lỗi; 1 thông báo; thẻ hiện "Paused"; Resume bắt đầu lại từ 0 |

Thử ngược: bỏ kiểm tra quyền, bỏ kiểm tra chồng lấn, hoặc bỏ việc tạm dừng khi rời tổ chức → mỗi lần đều có đúng một test trượt.

## SC1

| # | Kiểm tra | Kết quả |
|---|---|---|
| 1.1 | Lịch hằng ngày trễ 61 phút / 55 phút | ✅ bỏ qua (`late`), 1 thông báo / vẫn chạy |
| 1.2 | Lịch mỗi giờ trễ 31 phút / 29 phút | ✅ bỏ qua / vẫn chạy |
| 1.3 | Hết credit 3 lần liên tiếp, có credit lại, rồi bỏ qua lần nữa | ✅ chỉ 1 thông báo cho đợt đầu; lần chạy được kết thúc đợt; đợt sau có thông báo mới |
| 1.4 | Đã dùng hết số run đồng thời của gói | ✅ thử lại khi còn kịp giờ; quá hạn → bỏ qua (`concurrency`) |
| 1.5 | 8 lịch đến hạn, lô 3, một lịch có múi giờ không còn tồn tại | ✅ đủ 7 run; lịch hỏng không chặn các lịch khác |
| 1.6 | Beat thật: lịch hằng ngày trễ 2 giờ | ✅ bỏ qua (`late`), không chạy bù, 1 thông báo, log không có lỗi |

🐞 Chu kỳ ban đầu được tính từ `next_run_at` tới lần chạy kế tiếp. Nếu `next_run_at` không rơi đúng một điểm của cron thì chu kỳ bị tính ngắn. Đã sửa: lấy khoảng cách giữa hai điểm cron liền nhau bao quanh thời điểm đến hạn.

## SC2

| # | Kiểm tra | Kết quả |
|---|---|---|
| 2.1 | Xem trước `0 9 * * 1-5` theo giờ Hồ Chí Minh | ✅ 3 lần chạy tới, đều 09:00 (+07:00) = 02:00 UTC, đều là ngày trong tuần; cron quá dày / múi giờ lạ → 422; người khác → 404 |
| 2.2 | Run now | ✅ run thường của chính người tạo, được tính cho lịch, không đổi lần chạy tiếp theo; có trong `/runs?schedule_id=`; người khác → 404 |
| 2.3 | Chủ tổ chức với lịch của thành viên | ✅ không chạy được thay; thấy "by u1" |
| 2.4 | Tên lịch | ✅ khoảng trắng đầu cuối bị cắt; gửi rỗng thì xoá tên; > 100 ký tự → 422 |
| B1–B3 | Trình duyệt: lịch Weekly | ✅ không chọn ngày → không lưu được; xem trước 3 lần; lưu Tue 09:00 theo múi giờ trình duyệt (Asia/Saigon) |
| B4–B5 | Cron tuỳ chỉnh | ✅ cron quá dày bị chặn trước khi lưu; mở Edit rồi bấm Update giữ nguyên `*/30 9-17 * * 1-5` |
| B6–B9 | Thẻ lịch | ✅ "Next: Tue 09:00 AM (in 5d)"; Run now → run thành công; "Last run succeeded" có link; "1 run →" mở Runs đã lọc |

🐞 Regex kiểm tra cron ở frontend (có từ trước) không nhận `*/30` hay `MON`. Form âm thầm không submit, và vì ô cron không có trường lỗi nên người dùng không thấy gì. Đã sửa: để server quyết định, và lỗi hiện dưới ô cron.
🐞 Run now chưa tăng `total_runs`, nên link "N runs →" không hiện. Đã sửa.

## SC3

| # | Kiểm tra | Kết quả |
|---|---|---|
| 3.1 | Thay biến lúc 23:30 UTC theo giờ Hồ Chí Minh | ✅ ngày hôm sau, Wednesday, 06:30; `{{other}}` và `{date}` giữ nguyên; chưa có lần chạy thành công → "never" |
| 3.2 | Tick, xem trước, Run now | ✅ run nhận ngày đã thay; `{{last_run_date}}` lấy lần chạy thành công gần nhất |
| 3.3 | Email mọi kết quả, kết quả có `<script>` và dài 9.000 ký tự; hook được gọi hai lần | ✅ 1 email tới chủ lịch; đã escape; ghi "Shortened"; có link tới run |
| 3.4 | Chỉ gửi khi lỗi; tài khoản tắt email; giới hạn mỗi ngày | ✅ chỉ gửi lần lỗi; tắt email → không gửi; vượt giới hạn → dừng |
| 3.5 | Chỉ trong app; `deliver` sai giá trị; cập nhật với `null` | ✅ không gửi email; 422; `null` không thay đổi gì |
| C1–C5 | Trình duyệt | ✅ xem trước "Next run gets: … 2026-10-20 (Tuesday)"; lưu email mọi kết quả; thẻ có nhãn "Emails results"; Run now nhận ngày hôm nay; log worker ghi `schedule_result_emailed` cho đúng run |

Thử ngược: bỏ escape HTML → test 3.3 trượt.
Lưu ý: dev chưa cấu hình `RESEND_API_KEY`, nên email không thực sự được gửi đi. Đường đi tới bước gửi đã được kiểm qua log; nội dung email được kiểm bằng test tự động.
🐞 `PUT` với `null` cho một trường bắt buộc ghi `None` vào DB và gây lỗi 500 (có từ trước). Đã sửa.
