"""Unit tests for retrieval-quality building blocks: structure-aware chunking,
keyword query building, LLM reranking and contextual retrieval (LLM faked)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.core import contextualize, kb, llm_router, rerank
from app.core.chunking import MAX_CHARS, Chunk, chunk_document


class TestChunking:
    def test_markdown_sections_carry_heading_path(self):
        md = "# Guide\n\nIntro text.\n\n## Install\n\nRun npx sv create.\n\n### Options\n\nUse --template."
        chunks = chunk_document(md, "text/markdown")
        assert [(c.section, c.text) for c in chunks] == [
            ("Guide", "Intro text."),
            ("Guide > Install", "Run npx sv create."),
            ("Guide > Install > Options", "Use --template."),
        ]

    def test_sibling_heading_replaces_previous(self):
        md = "# A\n\n## B\n\nb\n\n## C\n\nc"
        assert [c.section for c in chunk_document(md, "text/markdown")] == ["A > B", "A > C"]

    def test_code_fence_not_split_and_hash_inside_fence_is_not_heading(self):
        code = "```bash\n# not a heading\n" + "\n".join(f"echo {i}" for i in range(30)) + "\n```"
        md = f"# Setup\n\n{code}"
        chunks = chunk_document(md, "text/markdown")
        assert len(chunks) == 1 and chunks[0].section == "Setup"
        assert "# not a heading" in chunks[0].text

    def test_csv_chunks_repeat_header(self):
        rows = "\n".join(f"{i},item-{i},{'x' * 40}" for i in range(200))
        chunks = chunk_document(f"id,name,notes\n{rows}", "text/csv")
        assert len(chunks) > 1
        assert all(c.text.startswith("id,name,notes\n") for c in chunks)
        assert all(len(c.text) <= MAX_CHARS for c in chunks)

    def test_plain_text_respects_max_and_keeps_all_content(self):
        paras = [f"Paragraph {i}. " + ("word " * 60) for i in range(20)]
        chunks = chunk_document("\n\n".join(paras), "application/pdf")
        assert all(len(c.text) <= MAX_CHARS for c in chunks)
        joined = " ".join(c.text for c in chunks)
        assert all(f"Paragraph {i}." in joined for i in range(20))

    def test_oversized_paragraph_split_by_sentence(self):
        para = " ".join(f"Sentence number {i} is here." for i in range(200))
        chunks = chunk_document(para, "text/plain")
        assert len(chunks) > 1 and all(len(c.text) <= MAX_CHARS for c in chunks)

    def test_empty(self):
        assert chunk_document("   \n\n ", "text/plain") == []


class TestTableChunking:
    HEAD = "| Country | Office | Parental leave (weeks) |\n| --- | --- | --- |"

    def _table(self, n: int) -> str:
        return "\n".join([self.HEAD, *(f"| Country {i} | Office in city {i} | {i % 15} |" for i in range(n))])

    @pytest.mark.parametrize("content_type", ["text/markdown", "text/plain"])
    def test_a_long_table_is_split_by_rows_each_piece_repeating_the_header(self, content_type):
        chunks = chunk_document(f"Leave by country.\n\n{self._table(120)}", content_type)
        pieces = [c.text[c.text.index(self.HEAD):] for c in chunks if self.HEAD in c.text]
        assert len(pieces) > 2 and len(pieces) == sum("| Country " in c.text for c in chunks)
        assert all(len(c.text) <= MAX_CHARS for c in chunks)
        rows = [line for p in pieces for line in p.splitlines()[2:]]
        assert rows == [f"| Country {i} | Office in city {i} | {i % 15} |" for i in range(120)]  # none cut, none lost

    def test_a_table_without_blank_lines_around_it_is_still_one_table(self):
        text = f"# Leave\nThe table:\n{self._table(120)}\nAsk HR for exceptions."
        chunks = chunk_document(text, "text/markdown")
        assert len(chunks) > 2 and all(c.section == "Leave" for c in chunks)
        with_rows = [c for c in chunks if "| Country " in c.text]
        assert all(self.HEAD in c.text for c in with_rows)  # every piece of the table has its header
        assert "The table:" in chunks[0].text and chunks[-1].text.endswith("Ask HR for exceptions.")
        assert not any("The table:\n|" in c.text or "|\nAsk HR" in c.text for c in chunks)  # text and table apart

    def test_a_short_table_stays_whole_with_its_text(self):
        (chunk,) = chunk_document(f"Leave by country.\n\n{self._table(3)}", "text/plain")
        assert chunk.text == f"Leave by country.\n\n{self._table(3)}"

    def test_lines_that_only_start_with_a_pipe_are_not_a_table(self):
        text = "|" + " not a table, a long paragraph." * 80
        chunks = chunk_document(text, "text/plain")
        assert all(len(c.text) <= MAX_CHARS for c in chunks)


class TestTsQuery:
    def test_or_of_meaningful_terms_without_syntax(self):
        assert kb._tsquery("What is the refund policy for AF-2291?") == "refund | policy | af | 2291"

    def test_hostile_input_cannot_inject_tsquery_syntax(self):
        q = kb._tsquery("a & !b | (c:*) <-> 'd'")
        assert all(ch not in q for ch in "&!():*<>'")

    def test_unicode_and_dedupe(self):
        assert kb._tsquery("hoàn tiền hoàn tiền") == "hoàn | tiền"

    def test_empty(self):
        assert kb._tsquery("the a of") == ""


@pytest.fixture
def fake_llm(monkeypatch):
    calls: list[dict] = []
    reply = {"text": ""}

    async def call_llm(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(text=reply["text"])

    monkeypatch.setattr(llm_router, "call_llm", call_llm)
    return calls, reply


@pytest.mark.asyncio
class TestRerank:
    async def test_scores_normalized_in_order(self, fake_llm):
        calls, reply = fake_llm
        reply["text"] = 'Sure: {"scores": [10, 3, 7.5]}'
        assert await rerank.rerank("q", ["a", "b", "c"]) == [1.0, 0.3, 0.75]
        assert calls[0]["model"] == rerank.settings.RAG_HELPER_MODEL
        assert "api_key" not in calls[0]  # platform key, never the user's

    async def test_wrong_length_or_garbage_is_none(self, fake_llm):
        _, reply = fake_llm
        reply["text"] = '{"scores": [1]}'
        assert await rerank.rerank("q", ["a", "b"]) is None
        reply["text"] = "no json here"
        assert await rerank.rerank("q", ["a"]) is None

    async def test_out_of_range_clamped(self, fake_llm):
        _, reply = fake_llm
        reply["text"] = '{"scores": [42, -3]}'
        assert await rerank.rerank("q", ["a", "b"]) == [1.0, 0.0]

    async def test_disabled_or_failing(self, fake_llm, monkeypatch):
        monkeypatch.setattr(rerank.settings, "RAG_RERANK_ENABLED", False)
        assert await rerank.rerank("q", ["a"]) is None
        monkeypatch.setattr(rerank.settings, "RAG_RERANK_ENABLED", True)

        async def boom(**_kw):
            raise RuntimeError("down")
        monkeypatch.setattr(llm_router, "call_llm", boom)
        assert await rerank.rerank("q", ["a"]) is None


@pytest.mark.asyncio
class TestContextualize:
    async def test_combines_section_and_model_context(self, fake_llm, monkeypatch):
        calls, reply = fake_llm
        monkeypatch.setattr(contextualize.settings, "RAG_CONTEXTUAL_RETRIEVAL", True)
        reply["text"] = "  From the Q3 report,\n the revenue section. "
        chunks = [Chunk("Revenue grew 3%.", "Report > Revenue"), Chunk("Plain chunk.", None)]
        out = await contextualize.contextualize("Q3 report.\n\nRevenue grew 3%.", chunks, title="q3.md")
        assert out == [
            "Section: Report > Revenue. From the Q3 report, the revenue section.",
            "From the Q3 report, the revenue section.",
        ]
        assert "<chunk>\nRevenue grew 3%.\n</chunk>" in calls[0]["messages"][0]["content"]

    async def test_failure_keeps_section_only(self, monkeypatch):
        async def boom(**_kw):
            raise RuntimeError("down")
        monkeypatch.setattr(llm_router, "call_llm", boom)
        monkeypatch.setattr(contextualize.settings, "RAG_CONTEXTUAL_RETRIEVAL", True)
        out = await contextualize.contextualize("doc", [Chunk("x", "A"), Chunk("y", None)])
        assert out == ["Section: A.", None]

    async def test_disabled_makes_no_calls(self, fake_llm, monkeypatch):
        calls, _ = fake_llm
        monkeypatch.setattr(contextualize.settings, "RAG_CONTEXTUAL_RETRIEVAL", False)
        out = await contextualize.contextualize("doc", [Chunk("x", "A")])
        assert out == ["Section: A."] and calls == []

    async def test_cap_on_chunks_per_document(self, fake_llm, monkeypatch):
        calls, reply = fake_llm
        reply["text"] = "ctx"
        monkeypatch.setattr(contextualize.settings, "RAG_CONTEXTUAL_RETRIEVAL", True)
        monkeypatch.setattr(contextualize.settings, "RAG_CONTEXT_MAX_CHUNKS_PER_DOC", 2)
        out = await contextualize.contextualize("doc", [Chunk(str(i)) for i in range(5)])
        assert len(calls) == 2 and out == ["ctx", "ctx", None, None, None]

    def test_window_finds_chunk_position(self):
        doc = "A" * 10_000 + "NEEDLE text here" + "B" * 10_000
        window = contextualize._window(doc, "NEEDLE text here")
        assert "NEEDLE text here" in window and len(window) < 10_000
