from datetime import datetime

from pydantic import model_validator, BaseModel, Field

# Plan limits (an organization's KBs go by its plan): KBs, total storage, and
# per person per hour, new files and processing again (reprocess or replace).
# Processing is what costs — each passage gets a helper-model call and an
# embedding, paid by the platform: new files are also bounded by storage,
# processing again isn't, so it is held tighter (docs/KNOWLEDGE_BASES_UI_PLAN.md Q7).
# And per space per UTC day, passages processed (core/kb_meter, §11).
KB_TIER_LIMITS = {
    "free": {"max_kbs": 3, "max_storage_mb": 50, "uploads_per_hour": 20, "reprocessing_per_hour": 10,
             "passages_per_day": 2_000},
    "pro": {"max_kbs": 10, "max_storage_mb": 500, "uploads_per_hour": 100, "reprocessing_per_hour": 30,
            "passages_per_day": 20_000},
    "business": {"max_kbs": 50, "max_storage_mb": 5000, "uploads_per_hour": 300, "reprocessing_per_hour": 60,
                 "passages_per_day": 100_000},
}

# The worker's message when a document doesn't fit today's budget (error_code "daily_limit").
DAILY_LIMIT_MESSAGE = "Today's processing limit for your plan is reached — process it again tomorrow."

# Max document size per upload (10 MB)
MAX_DOCUMENT_SIZE_MB = 10

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
HTML_TYPE = "text/html"
# Converted to Markdown by core/kb_loaders.py. Browsers often send an empty or
# generic type for these, so the file extension decides the type.
LOADED_DOCUMENT_TYPES = {DOCX_TYPE, HTML_TYPE}
DOCUMENT_TYPE_BY_EXTENSION = {".docx": DOCX_TYPE, ".html": HTML_TYPE, ".htm": HTML_TYPE}

# Allowed document MIME types
ALLOWED_DOCUMENT_TYPES = {
    "application/pdf",
    "text/plain",
    "text/csv",
    "text/markdown",
    DOCX_TYPE,
    HTML_TYPE,
}

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".csv", ".md", ".docx", ".html", ".htm"}


class KBCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    # The organization's (its owner or an admin only); by default yours (core/org_scope).
    share_with_org: bool = False


class KBUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class KBOut(BaseModel):
    id: str
    user_id: str
    org_id: str | None = None
    name: str
    description: str | None = None
    total_documents: int
    total_size_bytes: int
    status: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    # "personal" or "org"; whether you may change it (rename, documents, delete) — set by the API.
    scope: str = "personal"
    can_manage: bool = True
    # total_documents counts ready ones; these, the others — and the live
    # agents it is attached to (set by the API).
    documents_processing: int = 0
    documents_failed: int = 0
    used_by: int = 0

    model_config = {"from_attributes": True}


# A failed document's message → what can be done (docs/KNOWLEDGE_BASES_UI_PLAN.md §3.3).
_ERROR_CODES = (
    ("could not be found", "file_missing"),        # upload it again
    ("permission denied", "file_missing"),
    ("embedding service", "temporary"),            # process it again later
    ("maximum page count", "too_long"),
    ("extract text from pdf", "unreadable"),
    ("corrupted", "unreadable"),
    ("no text content", "no_text"),                # a scan, an image
    ("no usable chunks", "no_text"),
    ("could not be decoded", "encoding"),
    ("processing limit", "daily_limit"),           # process it again tomorrow
)


def error_code(message: str | None) -> str | None:
    if not message:
        return None
    low = message.lower()
    return next((code for needle, code in _ERROR_CODES if needle in low), "failed")


class KBDocumentOut(BaseModel):
    id: str
    kb_id: str
    user_id: str
    filename: str
    content_type: str
    size_bytes: int
    chunk_count: int
    status: str
    error_message: str | None = None
    # file_missing | temporary | too_long | unreadable | no_text | encoding | daily_limit | failed
    error_code: str | None = None
    status_at: datetime | None = None
    # pending or processing with no worker left on it: process it again
    stuck: bool = False
    created_at: datetime

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def _code(self) -> "KBDocumentOut":
        from app.models.kb_document import KBDocumentStatus
        if self.status == KBDocumentStatus.ERROR:
            self.error_code = error_code(self.error_message)
        self.stuck = KBDocumentStatus.stuck(self.status, self.status_at)
        return self


class KBSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=10)


class AgentKBAssign(BaseModel):
    kb_ids: list[str] = Field(default_factory=list, max_length=10)
