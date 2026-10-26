"""Deep Research pipeline.

brief → research (parallel per sub-question: search → select → read →
extract notes; + the agent's knowledge bases) → reflect (find gaps, research
again; rounds per depth) → outline → write sections → summary → verify
citations → report.

Bounded by the depth profile (sub-questions, queries, pages, rounds) and a
wall-clock deadline: when time runs short, research stops early and the
report is written from what was gathered. Each phase becomes one step on the
run (with its searches and pages as tool calls) and emits a live
`research_progress` event.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from app.config import get_settings
from app.core.citations import SourceRegistry, public_view
from app.core.research import prompts
from app.core.research.fetch import fetch_page
from app.core.research.llm import ResearchLLM
from app.core.providers.errors import QuotaExhaustedError
from app.core.research.profiles import DepthProfile
from app.core.research.search import SearchResult, canonical_url, domain, search

logger = logging.getLogger(__name__)

Emit = Callable[[str, dict], Awaitable[None]]

_SEARCH_RESULTS = 8
_PAGE_CHARS = 12_000  # of each page given to the extractor
_MAX_PER_DOMAIN = 2  # pages per domain per sub-question
_NOTE_CHARS = 500
_KB_RESULTS = 4
_SEARCH_CONCURRENCY = 3  # metasearch engines throttle bursts
_EVIDENCE_NOTES = 8  # per cited source, kept on the run for evals
_EVIDENCE_NOTE_CHARS = 400
_REPORT_RESERVE = 0.35  # share of the deadline kept for outline + writing
_LABELS = {
    "vi": {"summary": "Tóm tắt", "sources": "Nguồn tham khảo"},
    "en": {"summary": "Summary", "sources": "Sources"},
}


class ResearchError(Exception):
    """Research could not produce a report (no usable sources, planner failed).
    Carries the steps taken so far, so a failed run still shows what was
    searched and read."""

    def __init__(self, message: str, steps: list[dict] | None = None) -> None:
        super().__init__(message)
        self.steps = steps or []


@dataclass
class Note:
    source_id: str
    subquestion: int
    text: str


@dataclass
class SubQuestion:
    question: str
    queries: list[str]
    searched: set[str] = field(default_factory=set)  # canonical URLs already considered


@dataclass
class ResearchResult:
    report: str
    title: str
    steps: list[dict]
    sources: list[dict]  # public views of the cited sources
    total_tokens: int
    total_cost: float
    stats: dict[str, Any]


_UNREADABLE_DOMAINS = (
    "youtube.com", "youtu.be", "tiktok.com", "facebook.com", "fb.com", "instagram.com", "x.com",
    "twitter.com", "linkedin.com", "pinterest.com", "threads.net", "vimeo.com", "play.google.com",
    "apps.apple.com", "spotify.com", "soundcloud.com",
)


def _clean_date(value: str) -> str:
    """Publication date as the extractor gave it, minus impossible parts
    ("2026-09-00" → "2026-09") and anything that isn't a date at all."""
    value = re.sub(r"(-00)+$", "", value.strip())[:40]
    return value if re.search(r"\d{4}", value) else ""


def _unreadable(url: str) -> bool:
    """Video, social and app-store pages: nothing to extract without a
    browser or a login."""
    host = domain(url)
    return any(host == d or host.endswith("." + d) for d in _UNREADABLE_DOMAINS)


_HEADING = re.compile(r"^(#{1,6})\s+")


def _clean_section(text: str) -> str:
    """Section body as the report expects it: no leading heading (models
    often repeat the section title despite being told not to) and no
    top-level headings inside it (they would break the report's structure)."""
    lines = text.strip().splitlines()
    if lines and _HEADING.match(lines[0]):
        lines.pop(0)  # the repeated section title
        while lines and not lines[0].strip():
            lines.pop(0)
    out = []
    for line in lines:
        m = _HEADING.match(line)
        if m and len(m.group(1)) <= 2:
            line = "### " + line[m.end():]
        out.append(line)
    return "\n".join(out).strip()


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class ResearchPipeline:
    def __init__(
        self,
        *,
        question: str,
        depth: DepthProfile,
        llm: ResearchLLM,
        kb_ids: list[str] | None = None,
        emit: Emit | None = None,
        max_seconds: int | None = None,
        plan: dict | None = None,
        context: str = "",
        answers: list[dict] | None = None,
        stopped: Callable[[], Awaitable[bool]] | None = None,
    ) -> None:
        self.question = question.strip()
        # Someone stopped the run: checked as each phase begins (core/run_cancel).
        self._stopped = stopped
        self._phases = 0  # begun so far: stopped before the first, nothing was done
        self.plan = plan  # reviewed by the user → used as is, no planning call
        self.context = context
        self.answers = answers or []
        self.depth = depth
        self.llm = llm
        self.kb_ids = list(kb_ids or [])
        self._emit = emit
        self.started = time.monotonic()
        self.deadline = self.started + (max_seconds or get_settings().RESEARCH_MAX_SECONDS)
        self.registry = SourceRegistry()
        self.notes: list[Note] = []
        self.subquestions: list[SubQuestion] = []
        self.steps: list[dict] = []
        self.brief: dict[str, Any] = {}
        self.pages_read = 0
        self.pages_failed = 0
        self.searches = 0
        self.searches_with_results = 0
        self._fetch_sem = asyncio.Semaphore(max(1, get_settings().RESEARCH_FETCH_CONCURRENCY))
        self._search_sem = asyncio.Semaphore(_SEARCH_CONCURRENCY)
        self._consumed: set[str] = set()  # canonical URLs read (or tried) in this run
        self._blocked_domains: set[str] = set()  # sites that refused us (401/403/429)
        self.evidence: dict[str, list[str]] = {}

    # ── helpers ─────────────────────────────────────────────

    async def _progress(self, phase: str, message: str, **data: Any) -> None:
        if self._stopped is not None and await self._stopped():
            from app.core.run_cancel import RunCancelled
            raise RunCancelled(worked=self._phases > 0)
        self._phases += 1
        if self._emit:
            try:
                await self._emit("research_progress", {"phase": phase, "message": message, **data})
            except Exception:
                logger.debug("research_emit_failed", exc_info=True)

    def _time_left(self) -> float:
        return self.deadline - time.monotonic()

    def _research_time_left(self) -> bool:
        """Still time to research, keeping a reserve for writing."""
        total = self.deadline - self.started
        return self._time_left() > total * _REPORT_RESERVE

    def _step(self, phase: str, started: float, output: str, tool_calls: list[dict] | None = None,
              tokens_before: int = 0, cost_before: float = 0.0, **extra: Any) -> None:
        self.steps.append({
            "step": len(self.steps) + 1,
            "phase": phase,
            "model": self.llm.smart_model,
            "stop_reason": "research",
            "tokens": self.llm.total_tokens - tokens_before,
            "cost": round(self.llm.total_cost - cost_before, 6),
            "latency_ms": round((time.monotonic() - started) * 1000),
            "output": output,
            "tool_calls": tool_calls or [],
            **extra,
        })

    @property
    def language(self) -> str:
        return (self.brief.get("language") or "en").lower()[:2]

    def _label(self, key: str) -> str:
        return _LABELS.get(self.language, _LABELS["en"])[key]

    # ── 1. brief ────────────────────────────────────────────

    async def _make_brief(self) -> None:
        from app.core.research import planner

        t0, tok, cost = time.monotonic(), self.llm.total_tokens, self.llm.total_cost
        if self.plan:
            plan, source = self.plan, "reviewed"
        else:
            await self._progress("brief", "Planning the research")
            plan = await planner.make_plan(self.llm, self.question, self.depth,
                                           context=self.context, answers=self.answers)
            source = "generated"
        self.brief = {
            "title": plan["title"],
            "language": plan["language"],
            "objective": planner.objective_with_answers(plan["objective"], self.answers),
        }
        self.subquestions = [SubQuestion(sq["question"], list(sq["queries"])) for sq in plan["subquestions"]]
        listing = "\n".join(f"{i + 1}. {s.question}" for i, s in enumerate(self.subquestions))
        assumed = "".join(
            f"\n- Assumed: {c['assumption']} ({c['question']})" for c in plan.get("clarifications") or []
            if c.get("assumption")
        )
        note = "Plan reviewed by the user.\n\n" if source == "reviewed" else ""
        self._step("brief", t0, f"{note}{self.brief['objective']}\n\n{listing}{assumed}",
                   tokens_before=tok, cost_before=cost, plan_source=source,
                   plan=[{"question": s.question, "queries": s.queries} for s in self.subquestions],
                   clarifications=plan.get("clarifications") or [])
        await self._progress("brief", f"Plan ready: {len(self.subquestions)} sub-questions",
                             subquestions=[s.question for s in self.subquestions])

    # ── 2. research ─────────────────────────────────────────

    async def _select(self, sub: SubQuestion, results: list[SearchResult], k: int) -> list[SearchResult]:
        """Up to k results worth reading — the fast model picks, a heuristic
        (search rank, domain diversity) fills in or takes over on failure."""
        if len(results) <= k:
            return results
        listing = "\n".join(
            f"{i + 1}. {r.title} — {domain(r.url)}\n   {r.snippet[:240]}" for i, r in enumerate(results)
        )
        picks: list[int] = []
        try:
            data = await self.llm.json(
                "fast", prompts.SELECT.format(k=k),
                f"SUB-QUESTION: {sub.question}\n\nRESULTS:\n{listing}", max_tokens=1024,
            )
            if isinstance(data, dict):
                picks = [int(p) - 1 for p in data.get("picks") or [] if str(p).isdigit()]
        except QuotaExhaustedError:
            raise
        except Exception as exc:
            logger.warning("research_select_failed err=%s", type(exc).__name__)
        chosen = [results[i] for i in dict.fromkeys(picks) if 0 <= i < len(results)]
        for r in results:  # fill by rank when the model picked too few
            if len(chosen) >= k:
                break
            if r not in chosen:
                chosen.append(r)
        return chosen[:k]

    async def _read(self, sub_index: int, result: SearchResult) -> dict:
        """Fetch one page and extract notes. Returns a tool-call record."""
        sub = self.subquestions[sub_index]
        record: dict[str, Any] = {"name": "read_page", "input": {"url": result.url}, "is_error": False}
        async with self._fetch_sem:
            try:
                page = await fetch_page(result.url)
            except Exception as exc:  # FetchError, network, parser
                self.pages_failed += 1
                if str(exc).startswith(("HTTP 401", "HTTP 403", "HTTP 429")):
                    self._blocked_domains.add(domain(result.url))  # bot wall: skip the site
                record.update(result=f"Could not read: {str(exc)[:120]}", is_error=True)
                return record
        self.pages_read += 1
        try:
            data = await self.llm.json(
                "fast", prompts.EXTRACT.format(today=_today()),
                f"OBJECTIVE: {self.brief['objective']}\nSUB-QUESTION: {sub.question}\n\n"
                f"<untrusted_source url=\"{page.url}\" title=\"{page.title[:200]}\">\n"
                f"{page.text[:_PAGE_CHARS]}\n</untrusted_source>",
                max_tokens=1536,
            )
        except QuotaExhaustedError:
            raise
        except Exception as exc:
            record.update(result=f"Extraction failed ({type(exc).__name__})", is_error=True)
            return record
        notes = []
        if isinstance(data, dict) and data.get("relevant") is not False:
            notes = [str(n).strip()[:_NOTE_CHARS] for n in data.get("notes") or [] if str(n).strip()][:8]
        if not notes:
            record.update(result="Not relevant")
            return record
        published = _clean_date(str((data or {}).get("published") or ""))
        title = page.title or result.title or domain(page.url)
        source = self.registry.add_web(
            page.url, title, " · ".join(notes), key=canonical_url(result.url),
        )
        if published:
            source.section = published  # shown as the source's date
        self.notes.extend(Note(source.id, sub_index, n) for n in notes)
        record.update(result=f"{source.id}: {len(notes)} notes — {title[:80]}", source_id=source.id)
        return record

    async def _research_sub(self, sub_index: int, queries: list[str]) -> list[dict]:
        sub = self.subquestions[sub_index]
        calls: list[dict] = []
        found: list[SearchResult] = []
        async def bounded(q: str) -> list[SearchResult]:
            async with self._search_sem:
                return await search(q, _SEARCH_RESULTS)

        searches = await asyncio.gather(*(bounded(q) for q in queries))
        for query, results in zip(queries, searches):
            self.searches += 1
            if results:
                self.searches_with_results += 1
            calls.append({"name": "web_search", "input": {"query": query},
                          "result": f"{len(results)} results", "is_error": not results})
            for r in results:
                key = canonical_url(r.url)
                if key in sub.searched or key in self._consumed:
                    continue
                sub.searched.add(key)
                found.append(r)
        # Pages with no readable text (video, social, app stores) never get
        # a slot; then domain diversity before selection.
        found = [r for r in found if not _unreadable(r.url)]
        per_domain: dict[str, int] = {}
        diverse = []
        for r in found:
            d = domain(r.url)
            if per_domain.get(d, 0) < _MAX_PER_DOMAIN:
                per_domain[d] = per_domain.get(d, 0) + 1
                diverse.append(r)
        target = self.depth.pages_per_subquestion
        chosen = await self._select(sub, diverse, target)
        # Backups, in search order, for chosen pages that turn out unreadable
        # (bot walls, 403s, PDFs that won't parse).
        backups = [r for r in diverse if r not in chosen]
        batch = chosen
        useful = 0
        for _ in range(3):  # the selected batch, then up to two top-up rounds
            batch = [r for r in batch if domain(r.url) not in self._blocked_domains]
            if not batch:
                break
            for r in batch:
                self._consumed.add(canonical_url(r.url))
            results = await asyncio.gather(*(self._read(sub_index, r) for r in batch))
            calls.extend(results)
            useful += sum(1 for c in results if c.get("source_id"))
            missing = target - useful
            if missing <= 0 or not backups:
                break
            batch, backups = backups[:missing], backups[missing:]
        return calls

    async def _research_kb(self) -> list[dict]:
        """The agent's knowledge bases, one hybrid search per sub-question."""
        if not self.kb_ids:
            return []
        from app.core import embeddings, kb
        from app.core.database import AsyncSessionFactory

        calls = []
        for i, sub in enumerate(self.subquestions):
            try:
                vector = await embeddings.embed_query(sub.question)
                async with AsyncSessionFactory() as db:
                    chunks = await kb.recall_kb(db, self.kb_ids, sub.question, vector, n=_KB_RESULTS, origin="tool")
            except Exception as exc:
                logger.warning("research_kb_failed err=%s", type(exc).__name__)
                calls.append({"name": "search_knowledge", "input": {"query": sub.question},
                              "result": "Knowledge base unavailable", "is_error": True})
                continue
            for chunk in chunks:
                source = self.registry.add_chunk(chunk)
                self.notes.append(Note(source.id, i, chunk.content[:1200]))
            calls.append({"name": "search_knowledge", "input": {"query": sub.question},
                          "result": f"{len(chunks)} passages", "is_error": False})
        return calls

    async def _research_round(self, label: str, work: list[tuple[int, list[str]]]) -> None:
        t0, tok, cost = time.monotonic(), self.llm.total_tokens, self.llm.total_cost
        await self._progress("research", f"{label}: searching {sum(len(q) for _, q in work)} queries")
        results = await asyncio.gather(*(self._research_sub(i, q) for i, q in work))
        calls = [c for group in results for c in group]
        if label == "Research":
            calls.extend(await self._research_kb())
        read_ok = sum(1 for c in calls if c["name"] == "read_page" and c.get("source_id"))
        self._step("research", t0,
                   f"{label}: {sum(1 for c in calls if c['name'] == 'web_search')} searches, "
                   f"{read_ok} useful sources, {len(self.notes)} notes in total.",
                   calls, tokens_before=tok, cost_before=cost)
        await self._progress("research", f"{label}: {len(self.registry)} sources, {len(self.notes)} notes",
                             sources=len(self.registry), notes=len(self.notes))

    # ── 3. reflect ──────────────────────────────────────────

    def _notes_digest(self, max_per_sub: int = 12) -> str:
        lines = []
        for i, sub in enumerate(self.subquestions):
            sub_notes = [n for n in self.notes if n.subquestion == i]
            lines.append(f"[{i}] {sub.question} — {len(sub_notes)} notes")
            lines.extend(f"  - ({n.source_id}) {n.text[:200]}" for n in sub_notes[:max_per_sub])
        return "\n".join(lines)

    async def _reflect(self, round_no: int) -> list[tuple[int, list[str]]]:
        t0, tok, cost = time.monotonic(), self.llm.total_tokens, self.llm.total_cost
        await self._progress("reflect", f"Looking for gaps (round {round_no})")
        max_queries = self.depth.queries_per_subquestion * 2
        data = await self.llm.json("smart", prompts.REFLECT.format(today=_today(), max_queries=max_queries),
                                   f"OBJECTIVE: {self.brief['objective']}\n\n{self._notes_digest()}",
                                   max_tokens=1536)
        work: dict[int, list[str]] = {}
        assessment = ""
        if isinstance(data, dict):
            assessment = str(data.get("assessment") or "")
            for gap in data.get("gaps") or []:
                if not isinstance(gap, dict):
                    continue
                queries = [str(q).strip() for q in gap.get("queries") or [] if str(q).strip()]
                if not queries:
                    continue
                idx = gap.get("subquestion")
                if not isinstance(idx, int) or not 0 <= idx < len(self.subquestions):
                    self.subquestions.append(SubQuestion(str(gap.get("question") or queries[0]), queries))
                    idx = len(self.subquestions) - 1
                work.setdefault(idx, []).extend(queries)
        total = 0
        trimmed: list[tuple[int, list[str]]] = []
        for idx, queries in work.items():
            keep = queries[: max(0, max_queries - total)]
            if keep:
                trimmed.append((idx, keep))
                total += len(keep)
        self._step("reflect", t0, assessment or ("No gaps found." if not trimmed else "Gaps found."),
                   tokens_before=tok, cost_before=cost,
                   gaps=[{"subquestion": i, "queries": q} for i, q in trimmed])
        return trimmed

    # ── 4–6. outline, write, verify ─────────────────────────

    def _notes_for(self, source_ids: list[str] | None) -> list[Note]:
        if source_ids:
            wanted = set(source_ids)
            picked = [n for n in self.notes if n.source_id in wanted]
            if picked:
                return picked
        return self.notes

    @staticmethod
    def _format_notes(notes: list[Note]) -> str:
        return "\n".join(f"- [{n.source_id}] {n.text}" for n in notes)

    def _source_list(self) -> str:
        return "\n".join(
            f"- {s.id}: {s.title}" + (f" ({s.section})" if s.url and s.section else "")
            for s in self.registry.all()
        )

    async def _outline(self) -> list[dict]:
        t0, tok, cost = time.monotonic(), self.llm.total_tokens, self.llm.total_cost
        await self._progress("outline", "Outlining the report")
        n_sections = {"quick": "3-4", "standard": "4-6", "deep": "6-8"}.get(self.depth.name, "4-6")
        data = await self.llm.json(
            "smart", prompts.OUTLINE.format(today=_today(), language=self.language, sections=n_sections),
            f"OBJECTIVE: {self.brief['objective']}\n\nSOURCES:\n{self._source_list()}\n\n"
            f"NOTES:\n{self._format_notes(self.notes)}",
            max_tokens=2048,
        )
        sections = []
        if isinstance(data, dict):
            for s in data.get("sections") or []:
                if isinstance(s, dict) and str(s.get("heading") or "").strip():
                    sections.append({
                        "heading": str(s["heading"]).strip()[:150],
                        "covers": str(s.get("covers") or ""),
                        "sources": [str(x) for x in s.get("sources") or []],
                    })
        if not sections:  # fall back to one section per sub-question
            sections = [{"heading": sub.question, "covers": sub.question,
                         "sources": sorted({n.source_id for n in self.notes if n.subquestion == i})}
                        for i, sub in enumerate(self.subquestions) if any(n.subquestion == i for n in self.notes)]
        self._step("outline", t0, "\n".join(f"- {s['heading']}" for s in sections),
                   tokens_before=tok, cost_before=cost)
        return sections

    async def _write(self, sections: list[dict]) -> tuple[list[str], str]:
        t0, tok, cost = time.monotonic(), self.llm.total_tokens, self.llm.total_cost
        await self._progress("write", f"Writing {len(sections)} sections")
        low, high = (int(x) for x in self.depth.report_words.split("-"))
        words = max(150, ((low + high) // 2) // max(1, len(sections)))

        async def one(section: dict) -> str:
            notes = self._notes_for(section["sources"])
            text = await self.llm.complete(
                "smart", prompts.WRITE_SECTION.format(language=self.language, today=_today(), words=words),
                f"REPORT OBJECTIVE: {self.brief['objective']}\nSECTION: {section['heading']}\n"
                f"COVERS: {section['covers']}\n\nNOTES:\n{self._format_notes(notes)}",
                max_tokens=4096,
            )
            return f"## {section['heading']}\n\n{_clean_section(text)}"

        bodies = list(await asyncio.gather(*(one(s) for s in sections)))
        await self._progress("write", "Writing the summary")
        summary = await self.llm.complete(
            "smart", prompts.SUMMARY.format(language=self.language),
            f"OBJECTIVE: {self.brief['objective']}\n\n" + "\n\n".join(bodies), max_tokens=2048,
        )
        self._step("write", t0, f"{len(bodies)} sections and a summary written.", tokens_before=tok, cost_before=cost)
        return bodies, summary.strip()

    _MARKER = re.compile(r"\[(S\d{1,4}(?:\s*,\s*S\d{1,4})*)\]")

    def _verify(self, text: str) -> str:
        """Drop citation markers for sources that don't exist."""
        def fix(match: re.Match) -> str:
            ids = [i.strip() for i in match.group(1).split(",") if self.registry.get(i.strip())]
            return f"[{', '.join(ids)}]" if ids else ""
        return self._MARKER.sub(fix, text)

    def _renumber(self, body: str) -> tuple[str, list]:
        """Renumber sources S1, S2, … in the order the report first cites them
        (ids were handed out in reading order, so the report would otherwise
        cite S5 before S1). Uncited sources follow. The report, the cited
        source list and the steps' page records all use the new ids."""
        cited = self.registry.cited(body)
        order = cited + [s for s in self.registry.all() if s not in cited]
        new_id = {s.id: f"S{i + 1}" for i, s in enumerate(order)}

        def fix(match: re.Match) -> str:
            return "[" + ", ".join(new_id.get(i.strip(), i.strip()) for i in match.group(1).split(",")) + "]"
        body = self._MARKER.sub(fix, body)
        for step in self.steps:
            for call in step.get("tool_calls") or []:
                old = call.get("source_id")
                if old in new_id:
                    call["source_id"] = new_id[old]
                    call["result"] = new_id[old] + call["result"][len(old):]
        # What each cited source actually said (the extracted notes), under
        # the final ids — lets evals check claims against it later without
        # re-reading the web. Bounded: a few notes per source.
        self.evidence = {
            new_id[s.id]: [n.text[:_EVIDENCE_NOTE_CHARS] for n in self.notes if n.source_id == s.id][:_EVIDENCE_NOTES]
            for s in cited
        }
        return body, [replace(s, id=new_id[s.id]) for s in cited]

    def _assemble(self, bodies: list[str], summary: str) -> tuple[str, list]:
        body = self._verify("\n\n".join([f"## {self._label('summary')}\n\n{summary}", *bodies]))
        body, cited = self._renumber(body)
        lines = [f"# {self.brief['title']}", "", body, "", f"## {self._label('sources')}", ""]
        for s in cited:
            if s.url:
                date = f" — {s.section}" if s.section else ""
                lines.append(f"- **[{s.id}]** [{s.title}]({s.url}){date}")
            else:
                lines.append(f"- **[{s.id}]** {s.title}")
        return "\n".join(lines).strip() + "\n", cited

    def _no_sources_message(self) -> str:
        """Why there is nothing to report, from what actually happened —
        a vague question and a search outage need different advice.
        (Shown to the user as is: keep the prefix, ≤ 200 characters.)"""
        if self.searches and not self.searches_with_results:
            return ("No usable sources were found: web search returned no results. The search service may be "
                    "unavailable or rate-limited — try again in a few minutes.")
        if not self.pages_read:
            return ("No usable sources were found: search results were found, but none of the pages could be "
                    "read (blocked or unavailable). Try again later or rephrase.")
        return (f"No usable sources were found: {self.pages_read} pages were read but none answer this "
                "question. It may be unclear or too specific — rephrase it with more detail.")

    # ── run ─────────────────────────────────────────────────

    async def run(self) -> ResearchResult:
        await self._make_brief()
        await self._research_round("Research", [(i, s.queries) for i, s in enumerate(self.subquestions)])
        for round_no in range(1, self.depth.reflection_rounds + 1):
            if not self.notes or not self._research_time_left():
                break
            gaps = await self._reflect(round_no)
            if not gaps:
                break
            await self._research_round(f"Follow-up {round_no}", gaps)
        if not self.notes:
            raise ResearchError(self._no_sources_message(), steps=self.steps)
        sections = await self._outline()
        bodies, summary = await self._write(sections)
        await self._progress("verify", "Checking citations")
        report, cited = self._assemble(bodies, summary)
        stats = {
            "depth": self.depth.name,
            "subquestions": len(self.subquestions),
            "searches": self.searches,
            "pages_read": self.pages_read,
            "pages_failed": self.pages_failed,
            "sources": len(self.registry),
            "sources_cited": len(cited),
            "notes": len(self.notes),
            "seconds": round(time.monotonic() - self.started),
            "usage": {m: vars(u) for m, u in self.llm.usage.items()},
        }
        self._step("verify", time.monotonic(), f"{len(cited)} of {len(self.registry)} sources cited.",
                   stats=stats, evidence=self.evidence)
        return ResearchResult(
            report=report, title=self.brief["title"], steps=self.steps,
            sources=[public_view(s) for s in cited],
            total_tokens=self.llm.total_tokens, total_cost=self.llm.total_cost, stats=stats,
        )
