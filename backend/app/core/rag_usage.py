"""Per-run accounting of retrieval helper calls (embeddings, reranker).

These calls are paid by the platform, not billed to the run, but they cost
real tokens — sometimes more than the run itself. The engine opens a
`RagUsage` for each run; embedding and rerank code record into whatever usage
is current (none during ingest), so nothing is threaded through call sites.
The total is stored on the run (`runs.retrieval_usage`) and survives an
approval pause via the snapshot.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import asdict, dataclass

from app.core.metrics import rag_helper_tokens_total


@dataclass
class RagUsage:
    embedding_calls: int = 0
    # Estimated (~4 chars/token) when the provider doesn't report usage.
    embedding_tokens: int = 0
    rerank_calls: int = 0
    rerank_input_tokens: int = 0
    rerank_output_tokens: int = 0
    cost: float = 0.0

    @property
    def empty(self) -> bool:
        return self.embedding_calls == 0 and self.rerank_calls == 0

    def to_dict(self) -> dict:
        data = asdict(self)
        data["cost"] = round(self.cost, 6)
        return data

    @classmethod
    def from_dict(cls, data: dict | None) -> "RagUsage":
        fields = cls.__dataclass_fields__
        return cls(**{k: v for k, v in (data or {}).items() if k in fields})


# A mutable object, so updates made inside tasks spawned by the run (which get
# a copy of the context) still land on the run's usage.
_current: ContextVar[RagUsage | None] = ContextVar("rag_usage", default=None)


def start(initial: dict | None = None) -> RagUsage:
    usage = RagUsage.from_dict(initial)
    _current.set(usage)
    return usage


def record_embedding(tokens: int) -> None:
    from app.config import get_settings
    rag_helper_tokens_total.labels(purpose="embedding", kind="input").inc(tokens)
    usage = _current.get()
    if usage is None:
        return
    usage.embedding_calls += 1
    usage.embedding_tokens += tokens
    usage.cost += tokens * get_settings().EMBEDDING_PRICE_PER_MTOK / 1_000_000


def record_llm(purpose: str, model: str, input_tokens: int, output_tokens: int) -> None:
    from app.core import llm_router
    rag_helper_tokens_total.labels(purpose=purpose, kind="input").inc(input_tokens)
    rag_helper_tokens_total.labels(purpose=purpose, kind="output").inc(output_tokens)
    usage = _current.get()
    if usage is not None and purpose == "guard":
        # Guardrails' second look at outside content: platform cost of the run.
        usage.cost += llm_router.estimate_cost(model, input_tokens, output_tokens)
        return
    if usage is None or purpose != "rerank":
        return
    usage.rerank_calls += 1
    usage.rerank_input_tokens += input_tokens
    usage.rerank_output_tokens += output_tokens
    usage.cost += llm_router.estimate_cost(model, input_tokens, output_tokens)
