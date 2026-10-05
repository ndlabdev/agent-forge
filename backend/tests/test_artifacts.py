"""Artifacts (docs/features/artifacts.md): validation per type, the data check
(number normalisation, rounding, percent, scale words, what counts as
evidence), the create / update tools with versioning, chat follow-ups,
ownership, limits, and the read API."""

from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import JSON
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core import artifacts as A
from app.core.database import Base

engine = create_async_engine("sqlite+aiosqlite:///:memory:")
Session = async_sessionmaker(engine, expire_on_commit=False)


# ── validation ───────────────────────────────────────────────


def chart(**over):
    spec = {"kind": "bar", "labels": ["2023", "2024"], "series": [{"name": "Revenue", "values": [12.5, 15]}],
            "unit": "USD bn"}
    spec.update(over)
    return spec


def test_chart_valid_and_numbers_collected():
    spec, values, warnings = A.validate("chart", {"chart": chart()})
    assert spec["kind"] == "bar" and values == [12.5, 15.0] and warnings == []


@pytest.mark.parametrize("over, msg", [
    ({"kind": "pie3d"}, "chart.kind"),
    ({"labels": []}, "chart.labels"),
    ({"series": [{"name": "a", "values": [1]}]}, "one number per label"),
    ({"series": [{"name": "a", "values": [1, "2"]}]}, "must be a number"),
    ({"series": [{"name": "a", "values": [1, float("nan")]}]}, "finite"),
    ({"series": [{"name": "a", "values": [1, True]}]}, "must be a number"),
    ({"unit": "", "y_label": ""}, "y_label or a unit"),
    ({"series": [{"name": str(i), "values": [1, 2]} for i in range(11)]}, "1–10 series"),
    ({"labels": [str(i) for i in range(201)], "series": [{"name": "a", "values": [1] * 201}]}, "1–200"),
])
def test_chart_rejects(over, msg):
    with pytest.raises(A.ArtifactError, match=msg):
        A.validate("chart", {"chart": chart(**over)})


def test_donut_rules():
    with pytest.raises(A.ArtifactError, match="exactly one series"):
        A.validate("chart", {"chart": chart(kind="donut", series=[{"name": "a", "values": [1, 2]}] * 2)})
    with pytest.raises(A.ArtifactError, match="negative"):
        A.validate("chart", {"chart": chart(kind="donut", series=[{"name": "a", "values": [-1, 2]}])})
    _, _, warnings = A.validate("chart", {"chart": chart(kind="donut", unit="%",
                                                         series=[{"name": "a", "values": [60, 30]}])})
    assert "add up to 90%" in warnings[0]


def test_labels_are_plain_text():
    spec, _, _ = A.validate("chart", {"chart": chart(labels=["<img src=x onerror=alert(1)>", "b\x00"],
                                                     series=[{"name": "<b>x</b>", "values": [1, 2]}])})
    assert spec["labels"] == ["img src=x onerror=alert(1)", "b"]
    assert spec["series"][0]["name"] == "bx/b"
    assert all("<" not in s and ">" not in s for s in spec["labels"])


def test_table_numbers_and_errors():
    data = {"table": {"columns": [{"label": "City"}, {"label": "Pop", "type": "number"},
                                  {"label": "Share", "type": "percent"}],
                      "rows": [["Hà Nội", "8,435,700", "8.6%"], ["HCM", "9.389.700", ""]]}}
    spec, values, _ = A.validate("table", data)
    assert values == [8435700.0, 8.6, 9389700.0]
    assert spec["columns"][0]["type"] == "text"
    data["table"]["rows"][1][1] = "lots"
    with pytest.raises(A.ArtifactError, match="not a number"):
        A.validate("table", data)
    data["table"]["rows"][1] = ["x"]
    with pytest.raises(A.ArtifactError, match="3 cells"):
        A.validate("table", data)


def test_flattened_fields_are_accepted():
    """E2E: Gemini sometimes sends columns / rows (or kind / labels / series)
    at the top level instead of under table / chart."""
    spec, values, _ = A.validate("table", {"columns": [{"label": "Q"}, {"label": "Rev", "type": "number"}],
                                           "rows": [["Q1", "1250"]], "title": "t"})
    assert spec["rows"] == [["Q1", "1250"]] and values == [1250.0]
    spec, values, _ = A.validate("chart", {"kind": "line", "labels": ["a"], "series": [{"name": "s", "values": [1]}],
                                           "unit": "%"})
    assert spec["kind"] == "line" and values == [1.0]
    with pytest.raises(A.ArtifactError, match="table.columns is required"):
        A.validate("table", {"rows": [["x"]]})


def test_code_types_and_limits():
    assert A.validate("diagram", {"code": "graph TD; A-->B"})[0] == {"syntax": "mermaid", "code": "graph TD; A-->B"}
    with pytest.raises(A.ArtifactError, match="longer"):
        A.validate("diagram", {"code": "x" * (A.MAX_MERMAID + 1)})
    with pytest.raises(A.ArtifactError, match="longer"):
        A.validate("html", {"html": "x" * (A.MAX_HTML + 1)})
    with pytest.raises(A.ArtifactError, match="type must be"):
        A.validate("svg", {})


def test_html_strips_navigation_elements():
    html = ('<META http-equiv="refresh" content="0;url=https://evil.test"><base href="https://evil.test/">'
            '<p>ok</p><script>1</script>')
    out = A.validate("html", {"html": html})[0]["html"]
    assert "refresh" not in out and "base" not in out.lower().replace("<p>", "")
    assert "<p>ok</p><script>1</script>" in out


def test_sources_only_known_ids():
    assert A.clean_sources(["S1", "S9", "x", "S1", "<S2>"], {"S1", "S2"}) == ["S1"]


# ── data check ───────────────────────────────────────────────


@pytest.mark.parametrize("value, evidence", [
    (1234.5, "revenue was 1,234.5 million"),        # US thousands
    (1234.5, "doanh thu 1.234,5 tỷ"),               # VN thousands + decimal comma
    (35.5, "tăng 35,5%"),                            # decimal comma
    (35.5, "grew 35.48 percent"),                    # rounded to the shown precision
    (0.355, "a share of 35.5%"),                     # fraction ↔ percent
    (35.5, "a share of 0.355"),
    (269000000, "chi phí 269 triệu đồng"),            # scale word
    (2.4e9, "2.4 billion users"),
    (8435700, "dân số 8 435 700 người"),               # space separated
    (-3.2, "fell by -3.2%"),
    (8.4, "8,435,700 people"),                         # in millions, rounded
    (35, "grew 35.48 percent"),                      # integer rounding
])
def test_grounded(value, evidence):
    assert A.data_check([value], A.evidence_numbers(evidence))["status"] == "verified"


@pytest.mark.parametrize("value, evidence", [
    (35.6, "grew 35.48 percent"),      # wrong at the shown precision
    (1240, "revenue was 1,234.5"),
    (42, "no numbers here"),
    (2025, "in 2024"),
])
def test_not_grounded(value, evidence):
    assert A.data_check([value], A.evidence_numbers(evidence))["status"] == "unverified"


def test_partial_and_summary():
    check = A.data_check([10, 20, 99, 99], A.evidence_numbers("values 10 and 20"))
    assert check == {"status": "partial", "checked": 4, "grounded": 2, "missing": ["99"]}
    assert A.data_check([], set())["status"] == "no_numbers"


def test_compute_output_counts_only_from_grounded_inputs():
    """E2E B5: the agent typed remembered GDP figures into code_execute and
    charted the printed output. Output of a compute tool is evidence only if
    the numbers typed into it are evidence (call-level taint)."""
    task = ["Vẽ biểu đồ GDP của Việt Nam từ 2019 đến 2023 (tỷ USD)."]
    laundering = {"name": "code_execute", "input": {"code": "gdp = [261.92, 271.58, 366.28]\nprint(gdp)"},
                  "result": "[261.92, 271.58, 366.28]"}
    pool = A.evidence_pool(task, [laundering])
    assert A.data_check([261.92, 271.58, 366.28], pool)["status"] == "unverified"

    # E2E B1: computing from the user's own numbers is fine — derived values count.
    task = ["Doanh thu: Q1 1.250 triệu, Q2 1.480,5 triệu, Q3 1.320 triệu, Q4 1.910 triệu"]
    compute = {"name": "code_execute",
               "input": {"code": "v = [1250, 1480.5, 1320, 1910]\nprint(round(sum(v), 1), round((v[3]-v[0])/v[0]*100, 2))"},
               "result": "5960.5 52.8"}
    pool = A.evidence_pool(task, [compute])
    assert A.data_check([5960.5, 52.8, 1910], pool)["status"] == "verified"

    # A retrieval tool's result counts whatever its input; a later compute call
    # on retrieved numbers is clean; one using an invented constant is not.
    search = {"name": "web_search", "input": {"query": "GDP 2023 999"}, "result": "GDP 2023: 433.7 bn USD"}
    derived = {"name": "calculator", "input": {"expression": "433.7 * 25400"}, "result": "11015980"}
    pool = A.evidence_pool([], [search, derived])
    assert A.data_check([433.7], pool)["status"] == "verified"
    assert A.data_check([11015980], pool)["status"] == "unverified"  # 25400 came from nowhere
    pool = A.evidence_pool(["rate 25,400 VND per USD"], [search, derived])
    assert A.data_check([11015980], pool)["status"] == "verified"


# ── tools ────────────────────────────────────────────────────


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _tables():
    from sqlalchemy.dialects.postgresql import JSONB
    import app.models  # noqa: F401
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all, tables=[
            t for n, t in Base.metadata.tables.items() if n not in ("agent_examples", "agent_memories", "kb_chunks")])
    yield


@pytest_asyncio.fixture
async def world(monkeypatch):
    import app.core.database as database
    from app.models.agent import Agent
    from app.models.chat import ChatMessage, ChatSession
    from app.models.run import Run
    from app.models.user import User

    monkeypatch.setattr(database, "AsyncSessionFactory", Session)
    async with Session() as db:
        user = User(email=f"{uuid.uuid4().hex[:8]}@t.test", name="u", tier="pro", credits=100)
        other = User(email=f"{uuid.uuid4().hex[:8]}@t.test", name="o", tier="pro", credits=100)
        db.add_all([user, other])
        await db.flush()
        agent = Agent(user_id=user.id, name="A", system_prompt="s", model_preference="auto")
        agent2 = Agent(user_id=user.id, name="B", system_prompt="s", model_preference="auto")
        db.add_all([agent, agent2])
        await db.flush()
        session = ChatSession(agent_id=agent.id, user_id=user.id)
        db.add(session)
        await db.flush()
        prior = Run(agent_id=agent.id, user_id=user.id, task="sales by year", status="completed", steps=[
            {"tool_calls": [{"name": "code_execute", "input": {"code": "for y, v in db.sales(): print(y, v)"},
                             "result": "2023: 120\n2024: 150"},
                            {"name": "web_search", "input": {"query": "sales 777"}, "result": "no results"},
                            {"name": "create_artifact", "input": {}, "result": "Created … 999"}]}])
        current = Run(agent_id=agent.id, user_id=user.id, task="make it a line chart", status="running")
        db.add_all([prior, current])
        await db.flush()
        db.add_all([
            ChatMessage(session_id=session.id, sequence=1, role="user", content="sales by year"),
            ChatMessage(session_id=session.id, sequence=2, role="assistant", content="…", run_id=prior.id),
            ChatMessage(session_id=session.id, sequence=3, role="user", content="make it a line chart"),
            ChatMessage(session_id=session.id, sequence=4, role="assistant", content="", run_id=current.id),
        ])
        await db.commit()
    return {"user": user, "other": other, "agent": agent, "agent2": agent2, "session": session,
            "prior": prior, "current": current}


def tool(cls, w, run, evidence="", agent=None, user=None):
    t = cls()
    t.set_run_context(run.id, (user or w["user"]).id)
    t.set_artifact_context(agent_id=(agent or w["agent"]).id, evidence=lambda: ([evidence], []),
                           source_ids=lambda: {"S1"})
    return t


@pytest.mark.asyncio
async def test_create_checks_against_run_evidence(world):
    from app.tools.artifacts import CreateArtifactTool
    t = tool(CreateArtifactTool, world, world["prior"], evidence="2023 revenue 12.5, 2024 revenue 15.0")
    r = await t.execute(type="chart", title="Revenue", chart=chart(), sources=["S1", "S7"])
    assert not r.is_error, r.content
    assert "all 2 values were found" in r.content
    a = r.metadata["artifact"]
    assert a["version"] == 1 and a["root_id"] == a["id"]

    r = await t.execute(type="chart", title="Made up", chart=chart(series=[{"name": "x", "values": [12.5, 91]}]))
    assert "1 of 2 values were NOT found" in r.content and "91" in r.content


@pytest.mark.asyncio
async def test_invalid_input_is_an_error_for_the_agent(world):
    from app.tools.artifacts import CreateArtifactTool
    r = await tool(CreateArtifactTool, world, world["prior"]).execute(type="chart", title="x", chart={"kind": "bar"})
    assert r.is_error and "Artifact not saved" in r.content


@pytest.mark.asyncio
async def test_followup_turn_uses_earlier_tool_results_not_artifact_inputs(world):
    """Turn 2 of a chat: the numbers come from turn 1's code_execute output;
    turn 1's own artifact tool output (999) and tool inputs (777) are not evidence."""
    from app.tools.artifacts import CreateArtifactTool
    t = tool(CreateArtifactTool, world, world["current"])
    ok = await t.execute(type="chart", title="Sales", chart=chart(kind="line", series=[{"name": "s", "values": [120, 150]}]))
    assert "all 2 values" in ok.content
    bad = await t.execute(type="chart", title="Sales", chart=chart(series=[{"name": "s", "values": [999, 777]}]))
    assert "2 of 2 values were NOT found" in bad.content


@pytest.mark.asyncio
async def test_update_versions_and_inherits_checked_numbers(world):
    from app.tools.artifacts import CreateArtifactTool, UpdateArtifactTool
    created = await tool(CreateArtifactTool, world, world["prior"], evidence="12.5 and 15").execute(
        type="chart", title="Revenue", chart=chart())
    root = created.metadata["artifact"]["root_id"]
    # Next turn: no evidence in this run, but the previous version was verified.
    up = tool(UpdateArtifactTool, world, world["current"])
    r = await up.execute(artifact_id=root, type="chart", chart=chart(kind="line"))
    assert not r.is_error and "version 2" in r.content and "all 2 values" in r.content
    v2 = r.metadata["artifact"]
    assert v2["root_id"] == root and v2["version"] == 2 and v2["type"] == "chart" and v2["title"] == "Revenue"
    # E2E B2: a wrong id (or a type change) fails loudly instead of overwriting.
    r = await up.execute(artifact_id=root, type="table", table={"columns": [{"label": "a"}], "rows": [["x"]]})
    assert r.is_error and "keeps the type" in r.content and "'Revenue'" in r.content
    # Updating by a non-latest id still appends after the latest.
    r = await up.execute(artifact_id=root, type="chart", chart=chart(kind="line"))
    assert r.metadata["artifact"]["version"] == 3


@pytest.mark.asyncio
async def test_update_only_own_artifacts(world):
    from app.tools.artifacts import CreateArtifactTool, UpdateArtifactTool
    created = await tool(CreateArtifactTool, world, world["prior"]).execute(type="document", title="Doc", markdown="# hi")
    root = created.metadata["artifact"]["root_id"]
    for kw in ({"agent": world["agent2"]}, {"user": world["other"]}):
        r = await tool(UpdateArtifactTool, world, world["current"], **kw).execute(
            artifact_id=root, type="document", markdown="# pwned")
        assert r.is_error and "No artifact" in r.content


@pytest.mark.asyncio
async def test_per_run_limit(world, monkeypatch):
    from app.tools import artifacts as T
    monkeypatch.setattr(T, "MAX_ARTIFACTS_PER_RUN", 2)
    t = tool(T.CreateArtifactTool, world, world["current"])
    results = [await t.execute(type="document", title=f"d{i}", markdown="x") for i in range(3)]
    assert [r.is_error for r in results] == [False, False, True]


@pytest.mark.asyncio
async def test_history_names_artifacts(world):
    from app.tools.artifacts import CreateArtifactTool
    from app.workers.tasks import _artifact_notes
    r = await tool(CreateArtifactTool, world, world["prior"]).execute(type="diagram", title="Flow", code="graph TD;A-->B")
    async with Session() as db:
        notes = await _artifact_notes(db, [world["prior"].id])
    assert r.metadata["artifact"]["root_id"] in notes[world["prior"].id]
    assert "diagram 'Flow'" in notes[world["prior"].id]


# ── API ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_api_owner_only_latest_versions(world):
    from app.api.v1 import artifacts as api
    from app.tools.artifacts import CreateArtifactTool, UpdateArtifactTool
    c = await tool(CreateArtifactTool, world, world["prior"]).execute(type="document", title="Doc", markdown="v1")
    root = c.metadata["artifact"]["root_id"]
    await tool(UpdateArtifactTool, world, world["current"]).execute(artifact_id=root, type="document", markdown="v2")
    async with Session() as db:
        items = (await api.list_artifacts(run_id=None, session_id=world["session"].id,
                                          current_user=world["user"], db=db))["data"]
        doc = next(i for i in items if i["root_id"] == root)
        assert doc["version"] == 2 and doc["spec"]["markdown"] == "v2"
        assert doc["run_id"] == world["prior"].id and doc["updated_in_run_id"] == world["current"].id
        assert (await api.list_artifacts(run_id=None, session_id=world["session"].id,
                                         current_user=world["other"], db=db))["data"] == []
        assert (await api.list_artifacts(run_id=world["prior"].id, session_id=None,
                                         current_user=world["other"], db=db))["data"] == []
        one = (await api.get_artifact(artifact_id=root, current_user=world["user"], db=db))["data"]
        assert one["version"] == 1 and one["latest_version"] == 2 and len(one["versions"]) == 2
        with pytest.raises(HTTPException):
            await api.get_artifact(artifact_id=root, current_user=world["other"], db=db)
        with pytest.raises(HTTPException):
            await api.list_artifacts(run_id=None, session_id=None, current_user=world["user"], db=db)


def test_engine_evidence_excludes_model_text():
    from app.core.citations import SourceRegistry
    from app.core.engine import _artifact_evidence
    reg = SourceRegistry()
    reg.add_web("https://x.test", "X", "market size 4.2 bn")
    texts, calls = _artifact_evidence(
        "system 11",
        [{"role": "user", "content": "task 22"}, {"role": "assistant", "content": "made up 33"},
         {"role": "user", "content": [{"type": "text", "text": "history 44"},
                                      {"type": "tool_result", "content": "x"}]}],
        [{"tool_calls": [{"name": "web_search", "input": {"q": "55"}, "result": "found 66"},
                         {"name": "update_artifact", "result": "77"},
                         {"name": "web_scrape", "result": "err 88", "is_error": True}]}],
        reg,
    )
    text = "\n".join(texts + [c["result"] for c in calls]) + str([c["input"] for c in calls])
    assert [c["name"] for c in calls] == ["web_search"]
    for present in ("11", "22", "44", "66", "4.2"):
        assert present in text
    for absent in ("33", "77", "88"):
        assert absent not in text


def test_engine_strips_copied_history_note():
    from app.core.engine import _ARTIFACT_NOTE
    answer = "Done.\n\n[Already shown with this answer: chart 'X' (artifact_id: abc, version 1)]"
    assert _ARTIFACT_NOTE.sub("", answer) == "Done."
