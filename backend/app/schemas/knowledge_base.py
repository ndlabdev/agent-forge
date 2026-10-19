from datetime import datetime

from pydantic import BaseModel, Field

# Tier limits: max KBs and total storage per user
KB_TIER_LIMITS = {
    "free": {"max_kbs": 3, "max_storage_mb": 50},
    "pro": {"max_kbs": 10, "max_storage_mb": 500},
    "business": {"max_kbs": 50, "max_storage_mb": 5000},
}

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

    model_config = {"from_attributes": True}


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
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentKBAssign(BaseModel):
    kb_ids: list[str] = Field(default_factory=list, max_length=10)
