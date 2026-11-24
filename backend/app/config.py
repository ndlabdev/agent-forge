import json
from typing import Annotated

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode
from functools import lru_cache


_MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    APP_ENV: str = "development"
    DEBUG: bool = False
    ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    SECRET_KEY: str
    DATABASE_URL: str
    DATABASE_READ_URL: str = ""  # Read replica — falls back to DATABASE_URL
    REDIS_URL: str
    REDIS_BROKER_URL: str = ""  # Celery broker — falls back to REDIS_URL
    REDIS_PUBSUB_URL: str = ""  # WebSocket pub/sub — falls back to REDIS_URL
    PGBOUNCER_ENABLED: bool = False  # Use NullPool when behind PgBouncer
    # Load tests only: model "loadtest-fake" sleeps FAKE_LLM_LATENCY_MS and
    # answers canned text (core/providers/fake_adapter.py). Refused in production.
    FAKE_LLM_ENABLED: bool = False
    FAKE_LLM_LATENCY_MS: int = 2000
    # SQLAlchemy pool per API process (see core/database.py).
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    # Celery task engine pool per worker process (workers/tasks.py).
    WORKER_DB_POOL_SIZE: int = 8
    WORKER_DB_MAX_OVERFLOW: int = 8
    # Checkpointer of multi-step runs (core/checkpointer.py): its own psycopg
    # pool per worker process. The URL defaults to DATABASE_URL.
    STEP_CHECKPOINT_DATABASE_URL: str = ""
    STEP_CHECKPOINT_POOL_SIZE: int = 4
    # Let LangGraph report multi-step runs to LangSmith through its own SDK
    # (LANGSMITH_* environment). Development only: it sends the whole run
    # state — users' step results — without the content opt-in of trace exports.
    LANGGRAPH_LANGSMITH_TRACING: bool = False
    JWT_SECRET_KEY: str
    # Previous key kept valid for verification during rotation grace period.
    # See utils/security.py and PRODUCTION_AUDIT CRIT-SEC-4.
    JWT_SECRET_KEY_PREVIOUS: str = ""
    JWT_ACCESS_TOKEN_EXPIRES: int = 900
    JWT_REFRESH_TOKEN_EXPIRES: int = 604800

    # Observability
    SENTRY_DSN: str = ""
    SENTRY_TRACES_SAMPLE_RATE: float = 0.05
    SENTRY_PROFILES_SAMPLE_RATE: float = 0.0
    # Run traces (core/tracing.py) to the operator's OTLP/HTTP endpoint, e.g.
    # http://otel-collector:4318 ('/v1/traces' is added). Headers: "k=v,k2=v2".
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    OTEL_EXPORTER_OTLP_HEADERS: str = ""
    OTEL_SERVICE_NAME: str = "agentforge"
    # Include prompts / answers / tool arguments in platform traces.
    OTEL_TRACE_CONTENT: bool = False
    RELEASE_TAG: str = ""
    ANTHROPIC_API_KEY: str
    OPENAI_API_KEY: str = ""  # optional — OpenAI models
    GOOGLE_API_KEY: str = ""  # optional — Google Gemini models
    RESEND_API_KEY: str = ""  # optional — email_send tool
    ADMIN_NOTIFICATION_EMAIL: str = ""  # optional — model lifecycle + system alerts
    # Embeddings for RAG (knowledge bases, run memory, learned examples).
    # Vectors live in Postgres (pgvector); EMBEDDING_DIMENSIONS must match the
    # vector(N) columns — changing it needs a migration + re-embed.
    EMBEDDING_PROVIDER: str = "google"  # "google" | "openai"
    EMBEDDING_MODEL: str = "gemini-embedding-2"
    EMBEDDING_DIMENSIONS: int = 1536
    # USD per 1M input tokens, for the retrieval-cost estimate on each run
    # (embedding APIs aren't in the model catalog). 0.15 is the list price of
    # gemini-embedding-001 — set it to your provider's current price.
    EMBEDDING_PRICE_PER_MTOK: float = 0.15

    # Image generation (image_generate tool) — app/core/image_gen.py.
    # Providers in fallback order; those without an API key are skipped. The
    # Gemini free tier has no image quota, so with a free Google key the
    # second provider is what actually runs.
    IMAGE_GEN_PROVIDERS: str = "openai,google"
    IMAGE_GEN_OPENAI_MODEL: str = "gpt-image-2"
    IMAGE_GEN_GOOGLE_MODEL: str = "gemini-3.1-flash-image"
    # Estimated USD per image, for run cost and agent budgets (providers return
    # no price). Placeholders — set them from your providers' current pricing.
    IMAGE_GEN_OPENAI_COST_PER_IMAGE: float = 0.04
    IMAGE_GEN_GOOGLE_COST_PER_IMAGE: float = 0.04
    IMAGE_GEN_MAX_PER_RUN: int = 5
    # The model use one credit pays for. A run is charged its model's credits,
    # or more when its model use cost more: ceil(cost / this). Below the least
    # a credit sells for (Business: $59 / 4,000 ≈ $0.0148), so no run costs
    # more than it brings in (app/core/run_billing.py).
    CREDIT_VALUE_USD: float = 0.01
    # Run on a list: each row costs this (it is a run of its own: stored, queued)
    # plus its model use — not its model's credits, which for small rows were
    # many times what they cost (core/run_billing.py).
    LIST_ROW_CREDITS: float = 0.1
    # Platform-key images are billed in credits (1 credit ≈ $0.015–0.02), with a
    # daily cap per plan (0 = not included). BYOK images: neither.
    IMAGE_GEN_CREDITS_LOW: int = 2
    IMAGE_GEN_CREDITS_STANDARD: int = 3  # auto / medium, and every Gemini image
    IMAGE_GEN_CREDITS_HIGH: int = 6
    IMAGE_GEN_DAILY_LIMIT_FREE: int = 0
    IMAGE_GEN_DAILY_LIMIT_PRO: int = 30
    IMAGE_GEN_DAILY_LIMIT_BUSINESS: int = 200
    IMAGE_GEN_HIGH_QUALITY_TIERS: str = "business"

    # Deep Research (runs.mode = "research") — app/core/research/.
    # Search: "ddgs" (free, no key) or "tavily" / "brave" with their API key.
    RESEARCH_SEARCH_PROVIDER: str = "ddgs"
    TAVILY_API_KEY: str = ""
    BRAVE_SEARCH_API_KEY: str = ""
    # Source selection and note extraction (most of the tokens); planning and
    # writing use the agent's own model.
    RESEARCH_FAST_MODEL: str = "gemini-3.5-flash-lite"
    RESEARCH_LLM_CONCURRENCY: int = 3
    RESEARCH_FETCH_CONCURRENCY: int = 6
    RESEARCH_MAX_SECONDS: int = 1200
    # Depths each plan may use (comma-separated: quick, standard, deep).
    RESEARCH_DEPTHS_FREE: str = "quick"
    RESEARCH_DEPTHS_PRO: str = "quick,standard"
    RESEARCH_DEPTHS_BUSINESS: str = "quick,standard,deep"
    # PDF export (app/utils/pdf_export.py): a Unicode TrueType font. Empty =
    # DejaVu Sans from fonts-dejavu-core (installed in the image).
    PDF_FONT_PATH: str = ""
    PDF_FONT_BOLD_PATH: str = ""
    # LLM judge for eval assertions and Auto-Optimize comparisons. Empty = the
    # cheapest model from the agent's own provider (a provider the agent
    # already calls successfully, with the user's BYOK key if any).
    EVAL_JUDGE_MODEL: str = ""
    # MCP / A2A (app/interop). PUBLIC_API_URL: how outside clients reach the
    # API (agent cards, connection snippets); empty = derived from the request.
    PUBLIC_API_URL: str = ""
    # A tools/call waits this long for the run, then returns its run_id for
    # get_run_result — MCP clients commonly time out at 60 s.
    MCP_SYNC_WAIT_SECONDS: int = 45
    INTEROP_MAX_BODY_BYTES: int = 1_000_000
    # Auto-Optimize (app/core/optimize/): the model that diagnoses failures and
    # proposes prompt edits. Empty = the agent's model. A strong model
    # proposes markedly better edits.
    OPTIMIZER_MODEL: str = ""
    # Retrieval quality. Helper calls run on the platform key (never billed to
    # the user) with a cheap model that's in the ai_models catalog.
    RAG_HELPER_MODEL: str = "gemini-3.5-flash-lite"
    RAG_RERANK_ENABLED: bool = True
    # Reranker relevance (0–1) a passage needs to be injected. Without a
    # reranker, a cosine-distance cutoff applies instead.
    RAG_MIN_RELEVANCE: float = 0.5
    # Calibrated on gemini-embedding-2 @1536: relevant passages ≲ 0.38,
    # unrelated ones ≳ 0.48 cosine distance.
    RAG_MAX_VECTOR_DISTANCE: float = 0.42
    # Kill switch for agent memory (core/memory.py): false and no run reads any.
    MEMORY_ENABLED: bool = True
    # Knowledge prefetch skips the LLM reranker when every candidate is farther
    # than this from the question (core/kb.py; measured: related ≤ 0.27, unrelated ≥ 0.40).
    RAG_PREFETCH_GATE_DISTANCE: float = 0.40
    # Contextual retrieval at ingest: a short situating context per chunk.
    RAG_CONTEXTUAL_RETRIEVAL: bool = True
    RAG_CONTEXT_MAX_CHUNKS_PER_DOC: int = 200
    # Knowledge base PDFs without a text layer (scans): read by OCR in the
    # worker (Tesseract, core/kb_ocr.py) when on. Off: such a page has no text
    # and a scanned document fails saying it's a scan.
    # Tool calls of one model turn run at the same time, at most this many
    # (engine/tool_executor.py; tools marked parallel_safe). 1: one at a time.
    TOOL_CALL_CONCURRENCY: int = 4
    KB_OCR_ENABLED: bool = False
    KB_OCR_LANGUAGES: str = "eng+vie"      # Tesseract language packs, installed in the worker image
    KB_OCR_MAX_PAGES: int = 20             # pages recognised per document
    KB_OCR_PAGE_TIMEOUT_SECONDS: int = 30  # one page; a page past it is skipped
    KB_OCR_TESSERACT_CMD: str = ""         # the binary; empty: `tesseract` on PATH
    FRONTEND_URL: str = "http://localhost:3000"

    # Browser Agent (docs/features/browser-agent.md): Playwright server on the
    # internal browser network, reached only through the egress proxy.
    BROWSER_WS_URL: str = "ws://browser:3000"
    BROWSER_WS_SECRET: str = "browser"
    BROWSER_PROXY_URL: str = "http://egress-proxy:8888"
    BROWSER_MAX_ACTIONS: int = 40
    BROWSER_SESSION_SECONDS: int = 600
    BROWSER_TIERS: str = "pro,business"

    # Code sandbox for code_execute (infra/sandbox/server.py): its own container
    # on an internal network, no app config or secrets. Agent code never runs
    # in the worker.
    SANDBOX_URL: str = "http://sandbox:8080"
    SANDBOX_TOKEN: str = "sandbox"

    # OAuth apps Heedpilot registered by hand with the MCP servers that don't
    # register clients themselves (tools/mcp/directory.yaml, client:
    # preregistered — HubSpot, Slack, GitHub, Asana): JSON
    # {"hubspot": {"client_id": "…", "client_secret": "…"}, …}. Each app's
    # redirect URL is FRONTEND_URL + /mcp-servers/oauth/callback. An app not
    # here shows as "not set up yet" (docs/CONNECTIONS_PLAN.md CN4).
    MCP_OAUTH_CLIENTS: str = ""
    VERIFICATION_TOKEN_EXPIRES: int = 86400  # 24 hours

    # Web Push (VAPID). All optional — feature stays disabled until configured.
    # VAPID_PRIVATE_KEY is a SECRET: env only, never persisted or returned to clients.
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_SUBJECT: str = "mailto:admin@agentforge.local"

    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRO_PRICE_ID: str = ""
    STRIPE_BUSINESS_PRICE_ID: str = ""
    # Proxy addresses or CIDR ranges (e.g. the Docker network Caddy is on)
    # whose X-Forwarded-For is trusted. Comma-separated or a JSON list.
    TRUSTED_PROXIES: Annotated[list[str], NoDecode] = ["127.0.0.1", "::1"]
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""

    # File uploads
    UPLOAD_DIR: str = "/data/uploads"
    UPLOAD_MAX_FILE_SIZE_MB: int = 10
    # Audio is transcribed up front; OpenAI's transcription API caps input at 25MB.
    AUDIO_MAX_FILE_SIZE_MB: int = 25
    UPLOAD_MAX_FILES_PER_RUN: int = 5
    UPLOAD_ALLOWED_TYPES: Annotated[list[str], NoDecode] = [
        "application/pdf",
        "text/plain",
        "text/csv",
        "text/markdown",
        "image/png",
        "image/jpeg",
        "image/webp",
        # Audio (transcribed to text via the transcription service)
        "audio/mpeg",
        "audio/mp3",
        "audio/wav",
        "audio/x-wav",
        "audio/webm",
        "audio/mp4",
        "audio/x-m4a",
        "audio/m4a",
        "audio/ogg",
    ]

    # Audio transcription (speech-to-text). Enabled when OPENAI_API_KEY is set.
    TRANSCRIPTION_MODEL: str = "whisper-1"

    # Storage backend
    STORAGE_BACKEND: str = "local"  # "local" or "s3"
    S3_BUCKET: str = ""
    S3_REGION: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_ENDPOINT_URL: str = ""  # For R2/MinIO
    S3_PRESIGN_EXPIRES: int = 3600

    @field_validator("ALLOWED_ORIGINS", "TRUSTED_PROXIES", "UPLOAD_ALLOWED_TYPES", mode="before")
    @classmethod
    def _list_from_env(cls, v):
        """Lists from the environment: a JSON list or comma-separated values
        (.env.example uses the latter — JSON-only parsing failed at startup)."""
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [item.strip() for item in v.split(",") if item.strip()]
        return v

    @field_validator("STORAGE_BACKEND")
    @classmethod
    def storage_backend_must_be_valid(cls, v: str) -> str:
        allowed = ("local", "s3")
        if v.lower() not in allowed:
            raise ValueError(f"STORAGE_BACKEND must be one of {allowed}, got '{v}'")
        return v.lower()

    @model_validator(mode="after")
    def s3_fields_required_when_s3(self) -> "Settings":
        if self.STORAGE_BACKEND == "s3":
            missing = [f for f in ("S3_BUCKET",) if not getattr(self, f)]
            if missing:
                raise ValueError(
                    f"STORAGE_BACKEND is 's3' but required field(s) missing: {', '.join(missing)}"
                )
        return self

    @field_validator("SECRET_KEY", "JWT_SECRET_KEY")
    @classmethod
    def secrets_must_be_strong(cls, v: str, info) -> str:
        if len(v) < _MIN_SECRET_LENGTH:
            raise ValueError(
                f"{info.field_name} must be at least {_MIN_SECRET_LENGTH} characters. "
                f"Generate with: openssl rand -hex 32"
            )
        return v

    @field_validator("FAKE_LLM_ENABLED")
    @classmethod
    def no_fake_llm_in_production(cls, v: bool, info) -> bool:
        if v and info.data.get("APP_ENV") == "production":
            raise ValueError("FAKE_LLM_ENABLED must be False in production")
        return v

    @field_validator("DEBUG")
    @classmethod
    def no_debug_in_production(cls, v: bool, info) -> bool:
        # Validated after APP_ENV is set — access via info.data
        if v and info.data.get("APP_ENV") == "production":
            raise ValueError("DEBUG must be False in production")
        return v

    class Config:
        env_file = ("../.env", ".env")  # project root (local) hoặc workdir (Docker)
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
