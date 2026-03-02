# AgentForge Feature Roadmap

## Priority Order

### P1 — Agent Scheduling
- Chạy agent theo lịch (cron expression)
- Backend: Celery Beat hoặc APScheduler, bảng `schedules` lưu cron + agent_id
- Frontend: UI chọn tần suất (mỗi giờ, mỗi ngày, tuỳ chỉnh cron)
- Cần: pause/resume, execution history, timezone support
- **Status**: Not started

### P2 — Notifications
- Gửi thông báo khi run hoàn thành hoặc lỗi
- Channels: Email (đã có Resend), Webhook callback, In-app
- Backend: bảng `notification_settings` per agent, trigger sau khi run kết thúc
- Frontend: UI cấu hình notification per agent
- **Status**: Not started

### P3 — Webhooks
- Trigger agent chạy qua HTTP POST endpoint
- Mỗi agent có webhook URL + secret token để verify
- Backend: bảng `webhooks`, endpoint `/webhooks/:token/trigger`
- Response trả về run_id, user poll hoặc dùng callback URL nhận kết quả
- **Status**: Not started

### P4 — Run Export
- Download kết quả run dạng Markdown, JSON, PDF
- Backend: endpoint `/runs/:id/export?format=md|json|pdf`
- PDF: dùng WeasyPrint hoặc markdown → HTML → PDF
- Frontend: nút Download trên run detail page
- **Status**: Not started

### P5 — Agent Templates
- Templates có sẵn: SEO Writer, Code Reviewer, Data Analyst, Email Assistant...
- Backend: bảng `agent_templates` (seeded), endpoint clone template → agent
- Frontend: template gallery khi tạo agent mới, "Start from template"
- **Status**: Not started

### P6 — Multi-Agent Workflows
- Chain nhiều agent: output agent A → input agent B
- Backend: bảng `workflows` + `workflow_steps`, engine chạy tuần tự/parallel
- Frontend: visual workflow builder (drag & drop)
- Phức tạp, cần scheduling + notifications ổn trước
- **Status**: Not started

### P7 — Agent Versioning
- Lưu lịch sử thay đổi config agent (system prompt, tools, model)
- Backend: bảng `agent_versions`, tự tạo version mỗi lần update
- Frontend: version history, diff view, rollback button
- **Status**: Not started

### P8 — Team/Organization
- Mời members vào org, shared agents, role-based access (owner/editor/viewer)
- Backend: bảng `organizations`, `org_members`, `org_agents`
- Redesign permission system, billing per org
- Phức tạp nhất, cần khi có nhiều user
- **Status**: Not started
