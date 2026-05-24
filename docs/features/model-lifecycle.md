# Model Lifecycle (Auto-Sync Catalog)

## 1. Purpose

Provider model IDs are a moving target. Anthropic rolled `claude-opus-4-6` over to `claude-opus-4-7`; OpenAI retired `gpt-4.1-mini` (the endpoint started returning 404 on 2026-02-16) and replaced `o4-mini` with `gpt-5.1`; Google rotates Gemini preview suffixes every few months. Any agent row, template, or workflow whose `model_preference` still references one of those dead IDs throws at the LLM gateway the moment it runs.

Manually keeping the `ai_models` table in sync — by reading provider changelogs and writing migrations — is the kind of thing that gets forgotten until production starts erroring at 2 a.m. The model lifecycle subsystem automates the two halves of that work: detecting **deprecations** (rows we still consider active that the provider no longer lists) and detecting **new releases** (IDs the provider is now serving that we have never seen). Both run as Celery beat tasks, both emit an audit trail, and both have hard safety thresholds that refuse to mutate the catalog if the upstream signal looks wrong.

The system also pairs with a one-shot Alembic migration (`m3d4l5r6f7r8_refresh_ai_model_catalog.py`) that handled the May 2026 catalog refresh — inserting the new IDs, remapping `agents` / `agent_versions` / `agent_templates`, and deactivating (not deleting) the old rows so historical `Run.model_used` still renders.

## 2. Two complementary Celery tasks

| Task | Schedule (UTC) | Purpose |
|---|---|---|
| `daily_model_health_check` | `crontab(hour="3", minute="17")` | Deactivate `ai_models` rows that no longer appear in the provider's live `/v1/models` response. |
| `weekly_model_catalog_poll` | `crontab(hour="3", minute="42", day_of_week="1")` | Insert new provider IDs as `is_active=false, needs_pricing=true` placeholders for admin review. |

Both are wired into `celery_app.conf.beat_schedule` (`backend/app/workers/celery_app.py:71`) and routed to the `maintenance` queue so they don't compete with `agent_runs`. The minutes (`:17`, `:42`) are deliberately odd — top-of-hour cron storms across the wider infra ecosystem occasionally degrade provider APIs, and 03:17 / 03:42 dodges that.

## 3. Provider fetcher contract

All three fetchers live in `backend/app/core/model_catalog.py` and share an explicit signature:

```python
async def fetch_anthropic_model_ids() -> set[str] | None: ...
async def fetch_openai_model_ids()    -> set[str] | None: ...
async def fetch_google_model_ids()    -> set[str] | None: ...
```

The two return shapes carry different semantics, and the calling tasks branch on them:

- `None` — fetch failed (no API key configured, non-200 response, network exception). The caller logs a `fetch_failed` event for that provider and **skips diffing**. Treating a failed fetch as "the live set is empty" would deactivate the entire catalog, so we never do.
- `set[str]` — the filtered set of live model IDs. Already filtered down to production-frontier chat models — no preview, snapshot, audio, embedding, image, or research variants. The set may legitimately be small (e.g. Anthropic only ships ~5 Claude SKUs at a time).

`fetch_all_provider_catalogs()` runs all three concurrently via `asyncio.gather` and returns `{"anthropic": ..., "openai": ..., "google": ...}`.

## 4. Filter heuristics

The filter functions (`_is_interesting_*`) decide which provider IDs we surface. They exist because OpenAI's `/v1/models` alone returns ~80 entries — embeddings, TTS, fine-tune snapshots, audio, search-preview, dated snapshots, dall-e, moderation. Without filtering, the catalog poll would dump dozens of irrelevant rows into the admin table every Monday.

**Anthropic** (`_is_interesting_anthropic`)
- Keep everything starting with `claude-`. Anthropic's response only contains Claude IDs, so the surface is naturally narrow.
- Inside `fetch_anthropic_model_ids` we also strip any entry whose `deprecated_at` / `deprecation_date` is in the past — Anthropic continues to list deprecated models, so we honour that flag.

**OpenAI** (`_is_interesting_openai`)
- Keep `gpt-4.*` (e.g. `gpt-4.1-mini`, `gpt-4.5`), `gpt-5*`, and `o<digit>*` (o1, o3-mini, o4-mini).
- Strip legacy: anything starting `gpt-3.` or `gpt-4-` (`gpt-4-turbo`, `gpt-4-0613`).
- Strip dated snapshots via regex `-20\d{2}-\d{2}-\d{2}$` (`gpt-4o-2024-08-06`).
- Strip keyword variants: `audio`, `realtime`, `transcribe`, `search`, `preview`, `instruct`, `moderation`, `embedding`, `vision`, `image`, `tts`.

**Google** (`_is_interesting_google`)
- Keep only current production lines: `gemini-2.5-*`, `gemini-3-*`, `gemini-3.*`.
- Require `generateContent` in `supportedGenerationMethods` (filters embedding / image / TTS endpoints).
- Strip keyword variants: `preview`, `tts`, `audio`, `image`, `embedding`, `vision`, `customtools`, `research`, `deep-research`. Also implicitly excludes `gemma-*`, `lyria-*`, `nano-banana-*` because none of them match the `gemini-` prefix.

The heuristics are tuned against live catalogs as of 2026-05 and are covered by 53 parameterized cases in `backend/tests/test_model_catalog.py`.

## 5. Safety thresholds

Both tasks enforce hard limits against runaway mutations:

- `_MAX_DEACTIVATE_RATIO = 0.5` — the health check refuses to deactivate more than 50% of a provider's currently-active rows in a single run. If exceeded the task logs `threshold_aborted` (severity `error`), records the would-have-been-affected IDs in the event details, and moves on to the next provider without touching the DB. This protects against a provider API regression that, e.g., returns an empty list because of an upstream outage.
- `_MAX_INSERTS_PER_RUN = 20` — the catalog poll refuses to insert more than 20 placeholder rows per provider per run. During the first smoke test, before the filter keyword list was tightened, OpenAI's poll attempted to insert 114 rows in one go (audio / preview / fine-tune variants). The cap means a filter regression is a noisy false alarm rather than a flooded admin table.

Both thresholds are deliberately conservative — they prefer to "do nothing and alert" over "do something and silently break things". When abort fires, the next scheduled run will retry from the same baseline.

## 6. Audit log

Every action is persisted to the `model_lifecycle_events` table (`backend/app/models/model_lifecycle_event.py`, migration `e1v2e3n4t5l6`). The schema is intentionally read-mostly and indexed on `(created_at)` plus `(event_type, created_at)`.

| `event_type` | Severity | Emitted when |
|---|---|---|
| `run_started` | info | Task entry, with `details.task = daily_health_check | weekly_catalog_poll`. |
| `run_completed` | info | Task exit, with `details.deprecated` or `details.new_models`. |
| `fetch_failed` | warning | A provider fetcher returned `None`. |
| `model_deprecated` | warning | A row was flipped to `is_active=false`. Records `display_name` in details. |
| `model_new_detected` | info | A placeholder row was inserted. |
| `threshold_aborted` | error | One of the two safety caps tripped. Details include `would_deactivate` / `would_insert`, the ratio, and the affected IDs. |

All writes happen inside the task's single transaction; `db.commit()` runs after the per-provider loop completes. The audit log doubles as the source for the admin dashboard event panel.

## 7. Email notification

When the health check deactivates one or more rows, `_notify_deprecation()` sends a Resend email to `settings.ADMIN_NOTIFICATION_EMAIL`. The email is **best-effort** — if Resend is unconfigured or the API call throws, the task swallows the exception (the failure is already in the audit log). Every interpolated value (`provider`, each `model_id`) is passed through `html.escape()` before composing the HTML body, because the IDs come from upstream provider responses and we don't want a hypothetical hostile string landing as raw HTML in an admin inbox.

The email lists the deactivated IDs and reminds the admin that existing agents referencing those IDs will fall back to the cheapest eligible model (the LLM router's safety behaviour) until migrated at `/admin/ai-models`.

## 8. Retry semantics

Both Celery tasks are decorated with:

```python
_RETRY_KW = {
    "autoretry_for": (httpx.RequestError, OSError),
    "retry_backoff": True,
    "retry_backoff_max": 600,
    "retry_kwargs": {"max_retries": 3},
}
```

So a transient network blip retries with exponential backoff (60s → 120s → 240s, capped at 600s) up to three times. After exhaustion the task fails and the next cron tick picks it up — the system is convergent rather than retry-forever.

Note: `autoretry_for` only triggers on the listed exception classes. A non-200 response inside a fetcher does **not** raise; the fetcher returns `None`, and that provider is skipped (with `fetch_failed` logged). This is intentional — a 500 from one provider shouldn't replay the entire task.

## 9. Cache invalidation

After a successful health check that deactivated at least one row, the task calls `invalidate_model_cache()` (`backend/app/core/llm_router.py:92`). That clears the local in-memory model cache and publishes a Redis pubsub message on the `ai_models` channel. Every other backend / worker process subscribed via `cache_invalidation` drops its 5-min TTL cache immediately, so a freshly-deprecated ID never gets handed back from a stale cache to a request thread that's about to dispatch a chat completion.

## 10. Admin manual triggers

Two POST endpoints let an admin run the tasks on-demand:

- `POST /admin/ai-models/lifecycle/health-check`
- `POST /admin/ai-models/lifecycle/catalog-poll`

Both:
- Require admin auth (`require_admin` dependency).
- Are rate-limited via `model_lifecycle_trigger_rate_limit` — 3 calls per 5 minutes per admin (`backend/app/core/rate_limit.py:111`). Each run does 3 outbound provider calls plus DB writes; spamming would burn API quota.
- Record an admin action via `admin_service.record_admin_action` for the global audit log.
- Execute the underlying `_run_health_check()` / `_run_catalog_poll()` coroutine synchronously and return the telemetry dict — `{"deprecated": N}` or `{"new_models": N}`.

## 11. Event log endpoint

`GET /admin/ai-models/lifecycle/events?limit=50&event_type=...` (`backend/app/api/admin/ai_models.py:284`) returns the most recent rows from `model_lifecycle_events`, optionally filtered by `event_type`. `limit` is capped at 200. The admin dashboard uses this to render the collapsible event log.

## 12. Admin UI

`/admin/ai-models` (`frontend/app/pages/admin/ai-models.vue`) renders the model catalog table plus a control strip with:

- **Run health check** button — calls `useAdminTriggerHealthCheckMutation` then toasts the deprecated count.
- **Run catalog poll** button — same, returning the new-model count.
- **Collapsible event log** — fed by `useAdminLifecycleEventsQuery(30)` with severity-coloured badges (error → red, warning → amber, info → neutral).
- A **Status** cell on every row that resolves to one of three badges: **Active** (`is_active=true`), **Needs pricing** (`needs_pricing=true`, i.e. auto-discovered and awaiting admin pricing), or **Deprecated** (`is_active=false` and not needs-pricing).

Pricing for a placeholder is set via the existing `PATCH /admin/ai-models/{id}` form — flip `is_active` to true and clear `needs_pricing` once the input/output prices and credit cost are set.

## 13. Daily health check sequence

```mermaid
sequenceDiagram
    participant Beat as Celery Beat
    participant Task as daily_model_health_check
    participant Prov as Provider /v1/models
    participant DB as Postgres
    participant Redis as Redis pubsub
    participant SMTP as Resend

    Beat->>Task: 03:17 UTC tick
    Task->>Task: log run_started
    par fan-out
        Task->>Prov: GET anthropic /v1/models
        Task->>Prov: GET openai /v1/models
        Task->>Prov: GET google /v1beta/models
    end
    Prov-->>Task: live sets (or None on failure)
    Task->>DB: SELECT * FROM ai_models WHERE is_active=true
    DB-->>Task: rows grouped by provider
    loop per provider
        alt fetch returned None
            Task->>DB: INSERT fetch_failed event
        else live set OK
            Task->>Task: diff active rows vs live
            alt ratio > 0.5
                Task->>DB: INSERT threshold_aborted event
                Note over Task: refuse to mutate
            else within threshold
                Task->>DB: UPDATE is_active=false
                Task->>DB: INSERT model_deprecated event(s)
            end
        end
    end
    Task->>DB: INSERT run_completed; COMMIT
    opt deprecated > 0
        Task->>Redis: PUBLISH ai_models invalidation
        Task->>SMTP: POST /emails (deprecated IDs, HTML-escaped)
    end
```

## 14. Weekly catalog poll sequence

```mermaid
sequenceDiagram
    participant Beat as Celery Beat
    participant Task as weekly_model_catalog_poll
    participant Prov as Provider /v1/models
    participant DB as Postgres

    Beat->>Task: Mon 03:42 UTC tick
    Task->>Task: log run_started
    par fan-out
        Task->>Prov: GET anthropic /v1/models
        Task->>Prov: GET openai /v1/models
        Task->>Prov: GET google /v1beta/models
    end
    Prov-->>Task: filtered live sets (or None)
    loop per provider
        alt fetch returned None
            Task->>DB: INSERT fetch_failed event
        else live set OK
            Task->>DB: SELECT model_id FROM ai_models WHERE provider=?
            DB-->>Task: known set
            Task->>Task: candidates = sorted(live - known)
            alt len(candidates) > 20
                Task->>DB: INSERT threshold_aborted event
                Note over Task: refuse — filter probably too broad
            else within cap
                loop per new_id
                    Task->>DB: INSERT ai_models(is_active=false, needs_pricing=true)
                    Task->>DB: INSERT model_new_detected event
                end
            end
        end
    end
    Task->>DB: INSERT run_completed; COMMIT
    Note over Task: admin reviews placeholder rows at /admin/ai-models
```

## 15. Tests

Coverage is split between pure-logic and behavioural tests:

- `backend/tests/test_model_catalog.py` — 53 parameterized cases across `TestOpenAIFilter`, `TestGoogleFilter`, `TestAnthropicFilter`. Every accepted/rejected ID is anchored to a real catalog entry or a known noise variant so the suite catches filter regressions.
- `backend/tests/test_model_lifecycle.py` — two async tests that mock `AsyncSessionFactory` and `fetch_all_provider_catalogs` to exercise the threshold logic end-to-end. They assert that when the ratio cap or insert cap is exceeded, **no `AIModel` rows are mutated** and the result dict reports `0` work done.

Run locally:

```bash
pytest backend/tests/test_model_catalog.py backend/tests/test_model_lifecycle.py
```

## 16. Operational notes

- **Repeated threshold aborts**: if `threshold_aborted` shows up day after day for the same provider, that's almost certainly an upstream API regression — check the provider's status page. The cron will retry next day automatically; no intervention is required to "unjam" the task itself. If the provider is genuinely cutting half their lineup, deactivate the affected rows manually via the admin UI, which brings the active count down and the next health check will operate below the ratio threshold.
- **New placeholder rows**: review weekly. Sort the admin table by `created_at desc` and look for `Needs pricing` badges. Set `input_price`, `output_price`, `credit_cost`, capabilities, and flip `is_active=true` to publish.
- **API keys missing**: if `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, or `GOOGLE_API_KEY` is unset, the corresponding fetcher returns `None` on every run and the audit log fills with `fetch_failed` warnings. This is by design — the catalog will simply not auto-sync for that provider until the key is added.
- **Manual one-off refresh**: hit `POST /admin/ai-models/lifecycle/health-check` (or use the dashboard button) right after rotating a provider key, rather than waiting for 03:17 UTC.
