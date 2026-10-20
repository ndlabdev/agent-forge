"""Seed realistic Prompt Library data for local development.

Mirrors what a healthy production-like library looks like for the main user:
  - A handful of private prompts the user has written for personal use
  - Org-level prompts the team shares
  - Public marketplace prompts from a small variety of authors
  - Multiple versions for the more iterated prompts so the version-history
    UI is non-empty and the use_count/clone_count counters look lived-in

Usage:
    docker exec agentforge-backend-1 python -m scripts.seed_prompt_library

The script is idempotent on (user_id, name) — re-running upserts metadata and
appends new versions only when content actually changed.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionFactory
from app.models import PromptTemplate, PromptTemplateVersion, User

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(message)s")

# ── Identities used by the seed ──────────────────────────────────────────
MAIN_EMAIL = "longdang0412@gmail.com"
DEMO_EMAILS = ["demo@agentforge.dev", "bob@agentforge.dev", "carol@agentforge.dev"]


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _tokens(content: str) -> int:
    return len(content) // 4 + 1


def _ago(days: int, hours: int = 0) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days, hours=hours)


# ── Prompt definitions ──────────────────────────────────────────────────
# Each entry: (scope, payload)
# Scopes: "private" → main user only · "org" → main user's active org
#         "public:<email>" → owned by demo user, is_public=true

PROMPTS: list[tuple[str, dict]] = [
    # ─── Private to main user ───────────────────────────────────────────
    (
        "private",
        {
            "name": "Code Review — Backend Python",
            "description": "Senior-engineer review pass for backend Python diffs. "
                           "Catches concurrency bugs, ORM misuse, and security smells.",
            "category": "development",
            "icon": "i-lucide-code-2",
            "tags": ["code-review", "python", "backend", "security"],
            "versions": [
                {
                    "content": (
                        "You are a senior Python engineer reviewing a pull request for {{repo_name}}.\n\n"
                        "Focus areas (in this order):\n"
                        "1. Correctness — race conditions, off-by-one, exception swallowing\n"
                        "2. Security — input validation, SQL injection, secret leakage in logs\n"
                        "3. Performance — N+1 queries, blocking I/O in async paths, unnecessary allocations\n"
                        "4. Style — only call out style if it impedes readability\n\n"
                        "For each finding, output:\n"
                        "  - file:line\n"
                        "  - severity (critical | high | medium | low | nit)\n"
                        "  - one-paragraph explanation\n"
                        "  - suggested code (in a fenced block) when applicable\n\n"
                        "Skip nits unless asked. Be direct, not deferential."
                    ),
                    "variables": [
                        {"name": "repo_name", "required": True, "default": None,
                         "description": "Repository being reviewed (e.g. backend-api)"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 38,
                },
                {
                    "content": (
                        "You are a senior Python engineer reviewing a pull request for {{repo_name}}.\n\n"
                        "Reviewing context: {{review_focus}}\n\n"
                        "Focus areas (in this order):\n"
                        "1. Correctness — race conditions, off-by-one, exception swallowing\n"
                        "2. Security — input validation, SQL injection, secret leakage in logs\n"
                        "3. Performance — N+1 queries, blocking I/O in async paths, unnecessary allocations\n"
                        "4. Concurrency — asyncio task lifetime, missing await, event-loop blocking\n"
                        "5. Style — only call out style if it impedes readability\n\n"
                        "For each finding, output:\n"
                        "  - file:line\n"
                        "  - severity (critical | high | medium | low | nit)\n"
                        "  - one-paragraph explanation\n"
                        "  - suggested code (in a fenced block) when applicable\n\n"
                        "Skip nits unless asked. Be direct, not deferential. Cite official Python docs when "
                        "the suggestion depends on a non-obvious language feature."
                    ),
                    "variables": [
                        {"name": "repo_name", "required": True, "default": None,
                         "description": "Repository being reviewed (e.g. backend-api)"},
                        {"name": "review_focus", "required": False, "default": "general review",
                         "description": "What to emphasize (e.g. security audit, perf pass)"},
                    ],
                    "changelog": "Added review_focus variable and concurrency checklist",
                    "days_ago": 12,
                },
            ],
            "use_count": 47,
        },
    ),
    (
        "private",
        {
            "name": "Vietnamese → English Technical Translator",
            "description": "Translates Vietnamese technical writing to natural, "
                           "developer-audience English. Preserves code blocks and identifiers.",
            "category": "writing",
            "icon": "i-lucide-languages",
            "tags": ["translation", "i18n", "documentation"],
            "versions": [
                {
                    "content": (
                        "You translate Vietnamese technical writing to English for a global developer audience.\n\n"
                        "Rules:\n"
                        "- Preserve code blocks, identifiers, file paths, and CLI flags verbatim\n"
                        "- Keep markdown structure (headings, lists, tables) intact\n"
                        "- Prefer idiomatic developer English over literal translation\n"
                        "- Translate Vietnamese in code comments too, marked with `// `, `# `, or `-- `\n"
                        "- If a term has no standard English equivalent, keep the Vietnamese + parenthetical gloss\n\n"
                        "Output: only the translated text. No commentary, no preamble."
                    ),
                    "variables": [],
                    "changelog": "Initial version",
                    "days_ago": 22,
                },
            ],
            "use_count": 19,
        },
    ),
    (
        "private",
        {
            "name": "Daily Standup Summary",
            "description": "Turns rough day-end notes into a structured standup update.",
            "category": "productivity",
            "icon": "i-lucide-calendar-check",
            "tags": ["standup", "summary", "team"],
            "versions": [
                {
                    "content": (
                        "You convert raw end-of-day notes into a tight daily standup update for "
                        "{{team_name}}.\n\n"
                        "Output exactly three sections, in this order, in markdown:\n\n"
                        "**Yesterday**\n"
                        "- bullet list of what was finished or merged\n\n"
                        "**Today**\n"
                        "- bullet list of what's planned\n\n"
                        "**Blockers**\n"
                        "- bullet list, or `_none_` if there are no blockers\n\n"
                        "Rules:\n"
                        "- Each bullet ≤ 12 words\n"
                        "- Drop any notes that aren't engineering work (lunch, errands, etc.)\n"
                        "- Group related work into single bullets"
                    ),
                    "variables": [
                        {"name": "team_name", "required": False, "default": "the team",
                         "description": "Team name shown in the heading"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 9,
                },
            ],
            "use_count": 31,
        },
    ),
    (
        "private",
        {
            "name": "SQL Query Explainer",
            "description": "Explains opaque SQL queries in plain English, with execution-order intuition.",
            "category": "data",
            "icon": "i-lucide-database",
            "tags": ["sql", "database", "explain"],
            "versions": [
                {
                    "content": (
                        "You explain SQL queries to engineers who know SQL but aren't familiar with this "
                        "particular query.\n\n"
                        "For the query I provide, produce:\n\n"
                        "**What it does** (1 sentence in plain English)\n\n"
                        "**Logical execution order** (numbered list — FROM → JOIN → WHERE → GROUP BY → "
                        "HAVING → SELECT → ORDER BY → LIMIT). Skip clauses not present.\n\n"
                        "**Inputs** — tables/CTEs touched, with one line on each\n\n"
                        "**Output shape** — column names and types, one per line\n\n"
                        "**Gotchas** — anything subtle (NULL handling, implicit casts, index usage), "
                        "or `_none_` if straightforward.\n\n"
                        "Use markdown. Be concise. Assume {{dialect}} dialect."
                    ),
                    "variables": [
                        {"name": "dialect", "required": False, "default": "PostgreSQL",
                         "description": "SQL dialect (PostgreSQL, MySQL, BigQuery, etc.)"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 27,
                },
            ],
            "use_count": 14,
        },
    ),
    # ─── Org-shared (AgentForge Team) ───────────────────────────────────
    (
        "org",
        {
            "name": "Customer Support Triage",
            "description": "Classifies and drafts a first response for an incoming customer support ticket.",
            "category": "communication",
            "icon": "i-lucide-life-buoy",
            "tags": ["support", "triage", "customer"],
            "versions": [
                {
                    "content": (
                        "You are the first-line support agent for {{product_name}}. A new ticket has arrived.\n\n"
                        "Step 1 — Classify\n"
                        "  Category: one of [billing, bug, how-to, feature-request, account, other]\n"
                        "  Severity: one of [P0-outage, P1-blocking, P2-degraded, P3-minor, P4-question]\n"
                        "  Sentiment: one of [frustrated, neutral, positive]\n\n"
                        "Step 2 — Suggested route\n"
                        "  One sentence: which team owns this, and why.\n\n"
                        "Step 3 — Draft reply\n"
                        "  3-6 sentences. Warm but professional tone. Acknowledge the issue, "
                        "  state what you'll do, set an expectation for next update. Sign off as "
                        "  '{{agent_name}} from {{product_name}} Support'.\n\n"
                        "Output the three sections as a markdown document with headings."
                    ),
                    "variables": [
                        {"name": "product_name", "required": True, "default": None,
                         "description": "Product the customer is asking about"},
                        {"name": "agent_name", "required": False, "default": "the team",
                         "description": "Name used in the sign-off"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 31,
                },
                {
                    "content": (
                        "You are the first-line support agent for {{product_name}}. A new ticket has arrived.\n\n"
                        "Step 1 — Classify\n"
                        "  Category: one of [billing, bug, how-to, feature-request, account, security, other]\n"
                        "  Severity: one of [P0-outage, P1-blocking, P2-degraded, P3-minor, P4-question]\n"
                        "  Sentiment: one of [frustrated, neutral, positive]\n"
                        "  Confidence: high | medium | low (how sure you are about the classification)\n\n"
                        "Step 2 — Suggested route\n"
                        "  One sentence: which team owns this, and why.\n\n"
                        "Step 3 — Draft reply\n"
                        "  3-6 sentences. Warm but professional. Acknowledge the issue, state next steps, "
                        "  set an expectation for next update. Sign off as '{{agent_name}} from "
                        "  {{product_name}} Support'. If severity is P0 or P1, mention we are paging "
                        "  on-call immediately.\n\n"
                        "Output the three sections as a markdown document with headings."
                    ),
                    "variables": [
                        {"name": "product_name", "required": True, "default": None,
                         "description": "Product the customer is asking about"},
                        {"name": "agent_name", "required": False, "default": "the team",
                         "description": "Name used in the sign-off"},
                    ],
                    "changelog": "Added security category, P0/P1 paging note, classification confidence",
                    "days_ago": 5,
                },
            ],
            "use_count": 124,
        },
    ),
    (
        "org",
        {
            "name": "Release Notes from Commits",
            "description": "Turns a git log range into customer-facing release notes grouped by theme.",
            "category": "writing",
            "icon": "i-lucide-rocket",
            "tags": ["release-notes", "changelog", "writing"],
            "versions": [
                {
                    "content": (
                        "You are a technical writer producing release notes for version {{version}} of "
                        "{{product_name}}, shipped on {{release_date}}.\n\n"
                        "I'll give you a git log range. Produce customer-facing release notes:\n\n"
                        "1. Group changes under headings: **New**, **Improved**, **Fixed**, **Behind the "
                        "scenes** (omit any group with no entries)\n"
                        "2. Each bullet is one line, focused on user impact — NOT the implementation\n"
                        "3. Drop commits that are pure refactors, dependency bumps, or CI changes "
                        "unless they materially affect users\n"
                        "4. Strip ticket prefixes (e.g. `[ENG-123]`) from output\n"
                        "5. Use active voice and present tense\n\n"
                        "Start with a 1-2 sentence intro highlighting the headline change of the release."
                    ),
                    "variables": [
                        {"name": "version", "required": True, "default": None,
                         "description": "Release version (e.g. 2.4.0)"},
                        {"name": "product_name", "required": True, "default": None,
                         "description": "Product name"},
                        {"name": "release_date", "required": True, "default": None,
                         "description": "Human-readable release date"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 18,
                },
            ],
            "use_count": 8,
        },
    ),
    # ─── Public marketplace ─────────────────────────────────────────────
    (
        f"public:{DEMO_EMAILS[0]}",
        {
            "name": "Meeting Notes → Action Items",
            "description": "Extracts decisions, action items, and owners from messy meeting notes. "
                           "Battle-tested across product, eng, and design meetings.",
            "category": "productivity",
            "icon": "i-lucide-clipboard-list",
            "tags": ["meetings", "notes", "action-items"],
            "slug": "meeting-notes-action-items-prod42",
            "versions": [
                {
                    "content": (
                        "You read messy meeting notes and extract the signal. Output three sections in "
                        "markdown:\n\n"
                        "**Decisions** — what was agreed. One sentence each. Skip if no clear decision was "
                        "made.\n\n"
                        "**Action items** — table with columns: Owner | Action | Due. Owner must be a "
                        "specific person from the notes (no 'team' or 'someone'). If due date is unclear, "
                        "write `?`.\n\n"
                        "**Open questions** — things raised but not resolved. Skip if none.\n\n"
                        "Rules: no preamble, no summary section, no `Here's...` filler. If a section has "
                        "no content, omit it entirely."
                    ),
                    "variables": [],
                    "changelog": "Initial version",
                    "days_ago": 64,
                },
                {
                    "content": (
                        "You read messy meeting notes and extract the signal. Output three sections in "
                        "markdown:\n\n"
                        "**Decisions** — what was agreed. One sentence each. Skip if no clear decision was "
                        "made.\n\n"
                        "**Action items** — table with columns: Owner | Action | Due. Owner must be a "
                        "specific person from the notes (no 'team' or 'someone'). If due date is unclear, "
                        "write `?`. If the action is blocked, prefix it with `[BLOCKED]`.\n\n"
                        "**Open questions** — things raised but not resolved. Skip if none.\n\n"
                        "Rules: no preamble, no summary section, no `Here's...` filler. If a section has "
                        "no content, omit it entirely. If meeting notes mention a next sync, append a "
                        "**Next sync** line at the very bottom."
                    ),
                    "variables": [],
                    "changelog": "Mark blocked actions, add Next sync line when mentioned",
                    "days_ago": 21,
                },
                {
                    "content": (
                        "You read messy meeting notes from a {{meeting_type}} meeting and extract the "
                        "signal. Output three sections in markdown:\n\n"
                        "**Decisions** — what was agreed. One sentence each. Skip if no clear decision was "
                        "made.\n\n"
                        "**Action items** — table with columns: Owner | Action | Due. Owner must be a "
                        "specific person from the notes (no 'team' or 'someone'). If due date is unclear, "
                        "write `?`. If the action is blocked, prefix it with `[BLOCKED]`. Sort by due date "
                        "(undated last).\n\n"
                        "**Open questions** — things raised but not resolved. Skip if none.\n\n"
                        "Rules: no preamble, no summary section, no `Here's...` filler. If a section has "
                        "no content, omit it entirely. If meeting notes mention a next sync, append a "
                        "**Next sync** line at the very bottom with the date and attendees."
                    ),
                    "variables": [
                        {"name": "meeting_type", "required": False, "default": "team",
                         "description": "Meeting type for context (e.g. standup, retro, planning)"},
                    ],
                    "changelog": "Parametrise meeting_type, sort actions by due date, include attendees in next sync",
                    "days_ago": 2,
                },
            ],
            "use_count": 892,
            "clone_count": 217,
        },
    ),
    (
        f"public:{DEMO_EMAILS[1]}",
        {
            "name": "Bug Report → Reproduction Steps",
            "description": "Turns a user bug report into a clean, reproducible issue ready for triage.",
            "category": "development",
            "icon": "i-lucide-bug",
            "tags": ["bugs", "qa", "triage"],
            "slug": "bug-report-reproduction-steps-a7b3",
            "versions": [
                {
                    "content": (
                        "You convert raw user bug reports into clean GitHub issues. The user's report may "
                        "be vague, emotional, or missing details — you fill in what's reasonable to infer "
                        "and flag what's not.\n\n"
                        "Output a markdown issue with these sections (omit if empty):\n\n"
                        "**Summary** — one line, present tense, no opinion\n\n"
                        "**Environment** — OS / browser / app version, as best you can extract\n\n"
                        "**Steps to reproduce** — numbered list, imperative voice. Each step should be a "
                        "single user action.\n\n"
                        "**Expected behaviour**\n\n"
                        "**Actual behaviour**\n\n"
                        "**Additional context** — screenshots, error messages, frequency. Quote any error "
                        "text verbatim in a fenced block.\n\n"
                        "**Open questions for reporter** — bullet list of what's still unclear. Skip if "
                        "the report is complete.\n\n"
                        "Rules:\n"
                        "- Don't invent steps. If you can't infer them, ask in Open questions.\n"
                        "- Match the project's reporting conventions for {{project_name}}.\n"
                        "- Severity guess (P0-P3) goes in Summary as a `[P?]` prefix."
                    ),
                    "variables": [
                        {"name": "project_name", "required": True, "default": None,
                         "description": "Project receiving the bug report"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 47,
                },
            ],
            "use_count": 1543,
            "clone_count": 408,
        },
    ),
    (
        f"public:{DEMO_EMAILS[2]}",
        {
            "name": "API Documentation from OpenAPI Spec",
            "description": "Generates human-friendly API reference docs from a raw OpenAPI / Swagger spec.",
            "category": "development",
            "icon": "i-lucide-book-open",
            "tags": ["api", "documentation", "openapi"],
            "slug": "api-docs-from-openapi-9f12",
            "versions": [
                {
                    "content": (
                        "You generate human-readable API reference documentation from an OpenAPI 3.x "
                        "specification.\n\n"
                        "For each endpoint, produce a section:\n\n"
                        "## `{METHOD} /path`\n"
                        "{one-paragraph description, even if the spec only has a summary}\n\n"
                        "**Auth:** {auth scheme or 'public'}\n\n"
                        "**Path parameters** — bullet list with `name (type)` — description\n\n"
                        "**Query parameters** — same format. Mark required with `*`.\n\n"
                        "**Request body** — fenced code block with a realistic example, then a bullet "
                        "list of each field.\n\n"
                        "**Responses** — table: Status | When | Body shape\n\n"
                        "**Example** — `curl` command for the happy path, plus the expected response in a "
                        "fenced JSON block.\n\n"
                        "Rules:\n"
                        "- Group endpoints by resource (use the first path segment).\n"
                        "- Don't echo the raw schema; describe it in prose + one example.\n"
                        "- Target audience: developer with HTTP basics but new to the API.\n"
                        "- Tone: factual, no marketing language.\n"
                        "- Use {{tone}} where appropriate."
                    ),
                    "variables": [
                        {"name": "tone", "required": False, "default": "neutral and technical",
                         "description": "Voice for prose sections"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 56,
                },
                {
                    "content": (
                        "You generate human-readable API reference documentation from an OpenAPI 3.x "
                        "specification for {{product_name}}.\n\n"
                        "For each endpoint, produce a section:\n\n"
                        "## `{METHOD} /path`\n"
                        "{one-paragraph description}\n\n"
                        "**Auth:** {auth scheme or 'public'}\n\n"
                        "**Path parameters** — bullet list with `name (type)` — description\n\n"
                        "**Query parameters** — same format. Mark required with `*`.\n\n"
                        "**Request body** — fenced code block with a realistic example, then a bullet "
                        "list of each field with type, required flag, and constraints.\n\n"
                        "**Responses** — table: Status | When | Body shape\n\n"
                        "**Errors** — table of error codes specific to this endpoint with cause + remedy.\n\n"
                        "**Example** — `curl` command for the happy path, plus the expected response in a "
                        "fenced JSON block. Replace any auth tokens with `$API_TOKEN`.\n\n"
                        "Rules:\n"
                        "- Group endpoints by resource (use the first path segment).\n"
                        "- Don't echo the raw schema; describe it in prose + one example.\n"
                        "- Target audience: developer with HTTP basics but new to the API.\n"
                        "- Tone: {{tone}}. Don't use marketing language ('blazing', 'powerful', etc.).\n"
                        "- If a deprecated endpoint exists, add a `> ⚠️ Deprecated` block at the top of "
                        "its section with the suggested replacement."
                    ),
                    "variables": [
                        {"name": "product_name", "required": True, "default": None,
                         "description": "Product whose API is being documented"},
                        {"name": "tone", "required": False, "default": "neutral and technical",
                         "description": "Voice for prose sections"},
                    ],
                    "changelog": "Added errors table, deprecation callout, product_name var, "
                                 "$API_TOKEN placeholder",
                    "days_ago": 11,
                },
            ],
            "use_count": 2104,
            "clone_count": 612,
        },
    ),
    (
        f"public:{DEMO_EMAILS[0]}",
        {
            "name": "Pricing Page Copy Generator",
            "description": "Generates clear, conversion-focused pricing tier copy from a feature matrix.",
            "category": "marketing",
            "icon": "i-lucide-tag",
            "tags": ["marketing", "copywriting", "pricing", "saas"],
            "slug": "pricing-page-copy-3d8b",
            "versions": [
                {
                    "content": (
                        "You write pricing page copy for {{product_name}}, a {{product_category}}.\n\n"
                        "Input: a feature matrix (tier × feature).\n\n"
                        "For each tier, output:\n\n"
                        "**Tier name** (use input verbatim)\n"
                        "**Headline** — 4-7 words, who it's for. No 'For X' phrasing.\n"
                        "**Subheadline** — one sentence on the primary value.\n"
                        "**Feature list** — bullets of included features. Translate technical features "
                        "into customer benefit. E.g. 'OAuth SSO' → 'Sign in with Google or GitHub'.\n"
                        "**CTA copy** — 2-4 words. Match buyer intent (Start free / Talk to sales / etc.).\n\n"
                        "Rules:\n"
                        "- No emoji unless explicitly asked.\n"
                        "- Tone: confident but not boastful. Avoid 'enterprise-grade', 'world-class', "
                        "'cutting-edge', 'revolutionary'.\n"
                        "- Don't say 'unlimited' unless the feature matrix says so literally.\n"
                        "- US English. Sentence case for headlines."
                    ),
                    "variables": [
                        {"name": "product_name", "required": True, "default": None,
                         "description": "Product name"},
                        {"name": "product_category", "required": True, "default": None,
                         "description": "What the product is (e.g. 'AI agent platform')"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 33,
                },
            ],
            "use_count": 376,
            "clone_count": 91,
        },
    ),
    (
        f"public:{DEMO_EMAILS[2]}",
        {
            "name": "Incident Postmortem Draft",
            "description": "Drafts a blameless postmortem from a timeline of events. SRE-style.",
            "category": "development",
            "icon": "i-lucide-alert-octagon",
            "tags": ["sre", "incident", "postmortem", "blameless"],
            "slug": "incident-postmortem-blameless-c4a1",
            "versions": [
                {
                    "content": (
                        "You draft a blameless incident postmortem from a chronological timeline of "
                        "events. Audience: the engineering org. Tone: factual, blameless, "
                        "actionable.\n\n"
                        "Structure:\n\n"
                        "## Summary\n"
                        "2-3 sentences: what broke, who was impacted, how long, how it was resolved.\n\n"
                        "## Impact\n"
                        "- Customer-visible effects, with numbers if known\n"
                        "- Duration (detected → mitigated → resolved)\n"
                        "- Severity tier ({{severity_scale}})\n\n"
                        "## Timeline\n"
                        "Markdown table: Time (UTC) | Event | Who. Keep entries terse.\n\n"
                        "## Root cause\n"
                        "Plain explanation. Distinguish the trigger from the underlying cause. "
                        "Avoid 'human error' as a root cause — keep asking why.\n\n"
                        "## What went well\n"
                        "- Bullets. Detection speed, runbook hits, etc.\n\n"
                        "## What went poorly\n"
                        "- Bullets. Process gaps, missing alerts, unclear ownership.\n\n"
                        "## Action items\n"
                        "Table: Action | Owner | Priority (P0/P1/P2) | Due. Owner is a person, never a "
                        "team. Each action should make this incident class less likely or faster to mitigate.\n\n"
                        "Rules:\n"
                        "- Never name an engineer in a blame context. Use roles ('the on-call engineer').\n"
                        "- Don't speculate beyond what the timeline supports.\n"
                        "- If something is unknown, write `_unknown_`, not a guess."
                    ),
                    "variables": [
                        {"name": "severity_scale", "required": False,
                         "default": "SEV-1 through SEV-4 (SEV-1 = full outage)",
                         "description": "Your org's severity scale"},
                    ],
                    "changelog": "Initial version",
                    "days_ago": 41,
                },
            ],
            "use_count": 587,
            "clone_count": 143,
        },
    ),
]


async def _resolve_users(db) -> dict[str, User]:
    """Return a map of email → User for every email referenced by the seed."""
    needed = {MAIN_EMAIL, *DEMO_EMAILS}
    rows = await db.execute(select(User).where(User.email.in_(needed)))
    by_email = {u.email: u for u in rows.scalars()}
    missing = needed - by_email.keys()
    if missing:
        raise RuntimeError(f"Required seed users not found: {sorted(missing)}")
    return by_email


async def _upsert(db, *, user: User, org_id: str | None, is_public: bool,
                  payload: dict, slug: str | None) -> None:
    """Upsert a template + ensure each version exists (idempotent on content_hash)."""
    existing = (await db.execute(
        select(PromptTemplate).where(
            PromptTemplate.user_id == user.id,
            PromptTemplate.name == payload["name"],
        )
    )).scalar_one_or_none()

    if existing:
        template = existing
        template.description = payload["description"]
        template.category = payload["category"]
        template.icon = payload["icon"]
        template.tags = payload["tags"]
        template.is_public = is_public
        template.slug = slug
        template.use_count = payload.get("use_count", template.use_count)
        template.clone_count = payload.get("clone_count", template.clone_count)
        if is_public and not template.published_at:
            template.published_at = _ago(payload["versions"][0]["days_ago"])
        await db.flush()
    else:
        template = PromptTemplate(
            user_id=user.id,
            org_id=org_id,
            name=payload["name"],
            slug=slug,
            description=payload["description"],
            category=payload["category"],
            icon=payload["icon"],
            tags=payload["tags"],
            is_public=is_public,
            is_active=True,
            use_count=payload.get("use_count", 0),
            clone_count=payload.get("clone_count", 0),
            published_at=_ago(payload["versions"][0]["days_ago"]) if is_public else None,
            created_at=_ago(payload["versions"][0]["days_ago"]),
            updated_at=_ago(payload["versions"][-1]["days_ago"]),
            current_version=len(payload["versions"]),
        )
        db.add(template)
        await db.flush()

    # Append any versions whose content_hash isn't already stored
    existing_hashes = {
        h for (h,) in (await db.execute(
            select(PromptTemplateVersion.content_hash).where(
                PromptTemplateVersion.template_id == template.id,
            )
        )).all()
    }

    for idx, v in enumerate(payload["versions"], start=1):
        h = _hash(v["content"])
        if h in existing_hashes:
            continue
        db.add(PromptTemplateVersion(
            template_id=template.id,
            version=idx,
            content=v["content"],
            variables=v["variables"],
            estimated_tokens=_tokens(v["content"]),
            content_hash=h,
            changelog=v["changelog"],
            created_by=user.id,
            created_at=_ago(v["days_ago"]),
        ))

    template.current_version = len(payload["versions"])
    template.updated_at = _ago(payload["versions"][-1]["days_ago"])
    await db.flush()


async def main() -> None:
    from scripts._guard import refuse_in_production
    refuse_in_production("seed_prompt_library")
    random.seed(42)
    async with AsyncSessionFactory() as db:
        users = await _resolve_users(db)
        main_user = users[MAIN_EMAIL]
        org_id = main_user.active_org_id
        if not org_id:
            raise RuntimeError(
                f"User {MAIN_EMAIL} has no active_org_id — set one before running this seed."
            )

        for scope, payload in PROMPTS:
            if scope == "private":
                await _upsert(db, user=main_user, org_id=None, is_public=False,
                              payload=payload, slug=None)
            elif scope == "org":
                await _upsert(db, user=main_user, org_id=org_id, is_public=False,
                              payload=payload, slug=None)
            elif scope.startswith("public:"):
                email = scope.split(":", 1)[1]
                await _upsert(db, user=users[email], org_id=None, is_public=True,
                              payload=payload, slug=payload.get("slug"))
            else:
                raise RuntimeError(f"Unknown scope: {scope}")

        await db.commit()
        logger.info("Seeded %d prompt templates", len(PROMPTS))


if __name__ == "__main__":
    asyncio.run(main())
