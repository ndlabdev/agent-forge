# Monitoring — Prometheus + Grafana (local, phương án A)

> 2026-10-06 · branch `perf/observability` · chỉ chạy khi bật thêm file compose giám sát.

## Chạy

```bash
docker compose -f docker-compose.yml -f docker-compose.override.yml \
  -f docker-compose.monitoring.yml up -d
```

| Dịch vụ | Địa chỉ | Ghi chú |
|---|---|---|
| Grafana | http://127.0.0.1:3001 | user `admin`, mật khẩu `GRAFANA_ADMIN_PASSWORD` trong `.env` (mặc định dev: `change-me-dev`) · dashboard **AgentForge → AgentForge — Overview** |
| Prometheus | http://127.0.0.1:9090 | Targets, Alerts |

Tắt: thêm `down` cho các service giám sát, hoặc chạy lại compose không có file monitoring (`postgres` quay về cấu hình
thường sau khi tạo lại container).

## Thu thập gì

| Job | Nguồn | Nội dung |
|---|---|---|
| backend | `backend:8000/metrics` | request / độ trễ theo **mẫu route**, LLM, RAG, research |
| worker | `worker:9100`, `worker-default:9100` | metric trong Celery task (LLM, …) |
| celery | celery-exporter | độ dài queue, task nhận / thành công / lỗi, thời gian chạy, worker up |
| postgres | postgres-exporter + `pg_stat_statements` | kết nối, giao dịch, cache hit, câu lệnh tốn thời gian nhất |
| redis | redis-exporter (3 instance) | bộ nhớ, lệnh/s, hit ratio, client |

Cảnh báo (`infra/monitoring/alerts.yml`, xem ở Prometheus → Alerts): target chết, 5xx > 2 %, p95 API > 1 s,
queue Celery > 20, không có worker, Postgres > 80 % kết nối, Redis > 90 % bộ nhớ.

## Bảo mật

- Prometheus, exporter: chỉ trong mạng Docker nội bộ; Grafana / Prometheus publish trên **127.0.0.1**.
- Exporter Postgres dùng role `agentforge_monitor` (`pg_monitor`: chỉ đọc thống kê, không đọc bảng dữ liệu, tối đa 3
  kết nối). Mật khẩu: `MONITOR_DB_PASSWORD` (mặc định dev; production phải đặt).
- Grafana: không cho đăng ký, không truy cập ẩn danh, tắt gửi thống kê ra ngoài.
- Nhãn metric HTTP là **mẫu route** (`/api/v1/webhooks/{token}/trigger`) — không chứa id, token, tên file; đường dẫn
  không khớp route gom về `unmatched`. Log request che giá trị `{token}`, `{widget_key}`.

## Load test (k6)

```bash
# TOKEN: access token ngắn hạn của tài khoản test — không commit
docker run --rm -i --network agentforge_default -e BASE=http://backend:8000/api/v1 \
  -e TOKEN=... -e AGENT_ID=... -e RUN_ID=... \
  -v "$PWD/infra/loadtest:/scripts" grafana/k6:1.2.2 run /scripts/api-read.js
```

`api-read.js`: chỉ GET (không ghi dữ liệu, không gọi LLM), tăng 10 → 25 → 50 người dùng ảo.

## Load test cho run (model giả)

`FAKE_LLM_ENABLED=true` + `EMBEDDING_PROVIDER=fake` trên worker (một file compose override riêng — **không** đặt trong
`.env` production; cấu hình từ chối khi `APP_ENV=production`), agent có `model_preference = loadtest-fake`. Kết quả
đợt 2: `docs/perf/baseline-2026-10-06.md`.
