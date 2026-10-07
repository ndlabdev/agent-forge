# CPU mỗi request API

> 2026-10-07 · branch `perf/api-cpu` · đo trong container backend (dev), tài khoản chính, chỉ đọc.
> Máy đang tải nền nặng (load 7–13 trên 8 nhân, do ứng dụng khác) → chỉ tin **A/B xen kẽ**; số tuyệt đối dao động 2–5×.

## 1. Cách đo

| Công cụ | Dùng cho |
|---|---|
| `process_time` quanh N request ASGI trong process (7 endpoint đọc phổ biến) | CPU / request |
| **Nhiều biến thể app trong cùng một process, gửi xen kẽ từng lô** | so sánh middleware (nhiễu chia đều) |
| Process cũ / mới chạy luân phiên 5–6 vòng, lấy median | so sánh cấu hình Sentry (global, không chung process được) |
| `py-spy record --gil` | CPU thật sự (thread giữ GIL), gom theo lớp |
| Đếm SQL / Redis mỗi request (event listener) | tìm N+1 |
| k6 tốc độ cố định vào 2 server uvicorn (cũ / mới), CPU process từ `/proc` | **không dùng được** — máy quá tải, hết pool DB, p95 vài giây ở cả hai bên |

## 2. Phát hiện

| # | Vấn đề | Bằng chứng |
|---|---|---|
| C1 | **Sentry Starlette/FastAPI integration bọc mọi middleware**; ở *mỗi* lớp nó so khớp lại request với toàn bộ router chỉ để đặt tên transaction — chạy với **mọi** request, kể cả 95 % không được lấy mẫu | py-spy: `sentry_sdk` 23 % CPU trong app, riêng `_create_span_call` 20.5 %; kéo theo phần lớn "FastAPI routing" |
| C2 | 3 `BaseHTTPMiddleware` (log + metric, giới hạn body, security headers): mỗi lớp chạy phần còn lại của app trong một task mới, chuyển response qua memory stream | in-process A/B: +0.45 ms / request (+13 %) so với ASGI thuần |
| C3 | Test gửi event lên **Sentry thật** (`.env` local có DSN; suite cố ý raise lỗi) | log urllib3 → `ingest.sentry.io` khi chạy pytest |
| C4 | `Vary: Origin, Origin` trên widget API (CORS + security headers cùng thêm) | test M6 — vô hại, giữ nguyên |
| — | Không có N+1: mọi endpoint 2–6 SQL, 2–4 Redis | đếm trực tiếp |
| — | JSON encode ~1 %, gzip ~1 % (mức 6 vs 9 không khác), Prometheus < 1 %, telemetry gốc của FastAPI 0.142 đang tắt | py-spy, A/B |

## 3. Đã làm

| # | Thay đổi |
|---|---|
| S1 | `core/http_middleware.py`: **một middleware ASGI thuần** thay 3 `BaseHTTPMiddleware` — request id, metric + log, giới hạn body, security headers. Header gắn vào `http.response.start`, body đi thẳng (stream vẫn stream). Lỗi giữa chừng khi response đã bắt đầu → để server đóng kết nối |
| S2 | Sentry: **tắt integration Starlette + FastAPI**, thay bằng **một** `SentryAsgiMiddleware` ngoài cùng (ngữ cảnh request trên event, transaction 5 % như cũ). Tên transaction = route template (`GET /api/v1/runs/{run_id}`), không bao giờ là path thật (id, token) |
| S3 | Lỗi vẫn tới Sentry: lỗi không bắt → `logger.exception` (có traceback) → logging integration; `HTTPException` 5xx → handler ghi `logger.error(exc_info=…)` rồi trả response mặc định |
| S4 | `tests/conftest.py`: test không bao giờ gửi lên Sentry |
| S5 | `sentry_sdk` chỉ được import khi Sentry bật (nó không có trong `requirements.txt`, chỉ đi kèm gián tiếp) |

Không làm (đo thấy lợi ≤ 1 %): orjson, đổi mức nén gzip.

## 4. Test case

| # | Case | Kết quả |
|---|---|---|
| M1 | Request id: sinh 12 hex; nhận từ client (≤ 128 ký tự, cắt 64); quá dài → sinh mới; endpoint đọc được | Pass |
| M2 | Request id được reset sau request | Pass |
| M3 | Metric theo route template; 404 → `unmatched`; token không lọt vào label (test cũ `test_metrics_labels`) | Pass |
| M4 | Log `GET /path 200 Nms`; `/api/health` không log; token webhook bị che | Pass |
| M5 | Content-Length > 10 MB → 413 trước khi đọc body; không hợp lệ → 400; có security headers | Pass |
| M6 | Security headers mặc định; widget embed cho phép iframe (không X-Frame-Options); widget API echo Origin; HSTS chỉ production; không header nào bị lặp | Pass |
| M7 | Lỗi không bắt → 500 JSON chung chung (không lộ chi tiết), đếm metric 500, log có traceback | Pass |
| M8 | Stream **không bị buffer** (kiểm theo thứ tự: chunk đầu gửi trước khi generator chạy tiếp) — đã thử với một middleware buffer cố ý: test bắt được | Pass |
| M9 | WebSocket đi qua bình thường | Pass |
| M10 | Gzip cho response > 1 000 B, không cho response nhỏ | Pass |
| M11 | Sentry (transport giả trong bộ nhớ): integration Starlette tắt; lỗi không bắt → 1 event có traceback + method/url, Authorization bị lọc; `HTTPException` 503 → event; 404 → không; transaction mang tên route template, không có id | Pass |
| M12 | Toàn bộ pytest | **804 passed**, 20 skipped |
| M13 | App dev thật: header trên `/api/health`, 413 với body quá lớn, chat trên UI (2 agent × 2 lượt) stream bình thường, 0 mất chữ đầu | Pass |

16 test M1–M10 được viết và **chạy trên code cũ trước** (chốt hành vi), rồi mới thay middleware.

## 5. Kết quả

| So sánh | CPU / request (median) |
|---|---|
| Middleware cũ → mới (cùng process, xen kẽ 40 vòng) | 3.64 → 3.19 ms (**−13 %**); mới ≈ không có middleware nào (3.33 ms) |
| `main` → branch (process luân phiên 6 vòng, Sentry bật như dev) | 4.09 → 3.17 ms (**−22 %**) |
| Branch, Sentry trace 5 % / trace 0 / tắt hẳn | 3.50 / 3.15 / 2.39 ms |

Số trong process còn gồm CPU của chính test client (httpx) — như nhau ở hai bên — nên % giảm phía server thật lớn hơn.
Thông lượng tương ứng (CPU-bound): ~ +28 % request / nhân.

## 6. Còn lại

| Hướng | Ghi chú |
|---|---|
| `SENTRY_TRACES_SAMPLE_RATE=0` ở production | −0.35 ms / request nữa; đã có Prometheus cho độ trễ. **Quyết định của bạn** (mất trace hiệu năng trên Sentry, vẫn có lỗi) |
| Sentry breadcrumb SQL / Redis (asyncpg, redis, sqlalchemy integration) | phần lớn ~0.75 ms còn lại khi trace = 0; đổi lại mất ngữ cảnh khi debug lỗi |
| FastAPI 0.142 routing (giải router con "lười" mỗi request, `_get_routes_version` đệ quy) | ~18–21 % CPU trong app; nằm trong framework — thử gộp router con khi đo được trên máy ổn định |
| Load test k6 trên máy không tải nền | để có số tuyệt đối req/s / nhân |
