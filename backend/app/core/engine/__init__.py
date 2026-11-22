"""The agent engine: one agent run — the model and its tools, step by step, until an answer.

    core           AgentEngine.run: sets a run up, runs its loop under a deadline, checks the answer
    loop           the agent loop: call the model, act on why it stopped, until an answer or a limit
    tool_setup     the tools a run has (its own, delegation, memory, knowledge, research, browser…)
    tool_executor  running one step's tool calls: approvals, guardrails, what is recorded
    approval       human in the loop: pausing a run on an approval (snapshot) or waiting inline
    context        the system prompt and opening messages; keeping history within budget
    attachments    files sent with a message: text, PDFs, images, audio transcripts
    llm_call       one model call: streaming, retries of transient errors, time to first token
    state          what a run works with (RunContext) and carries step to step (RunState)
    redaction      what of a tool call is stored and shown (credentials redacted)
    limits         steps, tool calls, deadlines
    result         EngineResult

Other packages use the names below; a module's own helpers are imported from that module.
"""
from app.core.engine.attachments import (
    AUDIO_CONTENT_TYPES,
    IMAGE_CONTENT_TYPES,
    TIER_AUDIO_LIMITS,
    TIER_IMAGE_LIMITS,
    build_history_image_blocks,
    estimate_image_tokens,
    get_audio_limits,
    get_image_limits,
    has_audio_attachments,
    has_image_attachments,
    image_attachment_names,
)
from app.core.engine.context import truncate_chat_history
from app.core.engine.core import AgentEngine
from app.core.engine.limits import (
    MAX_EXTRA_TIMEOUT_SECONDS,
    MAX_INLINE_APPROVAL_WAIT_SECONDS,
    MAX_STEPS,
    MAX_TOOL_CALLS,
    TIMEOUT_SECONDS,
)
from app.core.engine.result import EngineResult

__all__ = [
    "AUDIO_CONTENT_TYPES",
    "IMAGE_CONTENT_TYPES",
    "MAX_EXTRA_TIMEOUT_SECONDS",
    "MAX_INLINE_APPROVAL_WAIT_SECONDS",
    "MAX_STEPS",
    "MAX_TOOL_CALLS",
    "TIER_AUDIO_LIMITS",
    "TIER_IMAGE_LIMITS",
    "TIMEOUT_SECONDS",
    "AgentEngine",
    "EngineResult",
    "build_history_image_blocks",
    "estimate_image_tokens",
    "get_audio_limits",
    "get_image_limits",
    "has_audio_attachments",
    "has_image_attachments",
    "image_attachment_names",
    "truncate_chat_history",
]
