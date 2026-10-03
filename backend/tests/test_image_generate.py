"""Image generation: providers + fallback (app.core.image_gen), the
image_generate tool (storage, naming, limits, cost), generated-file storage,
engine cost/attachment handling, and the orphan-upload cleanup that must not
delete files of existing runs. Provider SDKs are faked — no API calls."""

from __future__ import annotations

import base64
import os
import time
import uuid
from types import SimpleNamespace

import pytest

from app.core import image_gen
from app.core.image_gen import ImageGenError

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 32


@pytest.fixture
def settings(monkeypatch, tmp_path):
    from app.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(s, "GOOGLE_API_KEY", "g-test")
    monkeypatch.setattr(s, "IMAGE_GEN_PROVIDERS", "openai,google")
    monkeypatch.setattr(s, "IMAGE_GEN_OPENAI_MODEL", "gpt-image-2")
    monkeypatch.setattr(s, "IMAGE_GEN_GOOGLE_MODEL", "gemini-3.1-flash-image")
    monkeypatch.setattr(s, "IMAGE_GEN_OPENAI_COST_PER_IMAGE", 0.05)
    monkeypatch.setattr(s, "IMAGE_GEN_GOOGLE_COST_PER_IMAGE", 0.03)
    monkeypatch.setattr(s, "IMAGE_GEN_MAX_PER_RUN", 5)
    monkeypatch.setattr(s, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(s, "STORAGE_BACKEND", "local")
    import app.utils.storage as storage
    monkeypatch.setattr(storage, "_backend", None)
    return s


def _fake_openai(monkeypatch, *, raises: Exception | None = None, n_images: int = 1):
    import openai
    calls: list[dict] = []

    class Images:
        async def generate(self, **kw):
            calls.append(kw)
            if raises:
                raise raises
            return SimpleNamespace(
                data=[SimpleNamespace(b64_json=base64.b64encode(WEBP).decode(), revised_prompt=None)
                      for _ in range(kw["n"])],
                usage=SimpleNamespace(input_tokens=40, output_tokens=1000),
            )

    class Client:
        def __init__(self, **_kw):
            self.images = Images()

        async def close(self):
            pass

    monkeypatch.setattr(openai, "AsyncOpenAI", Client)
    return calls


def _openai_error(cls_name: str, code: str | None = None):
    import httpx2
    import openai
    request = httpx2.Request("POST", "https://api.openai.com/v1/images/generations")
    response = httpx2.Response(400, request=request)
    err = getattr(openai, cls_name)("boom", response=response, body={"error": {"code": code}})
    err.code = code
    return err


def _fake_google(monkeypatch, responses: list):
    from google import genai
    calls: list[dict] = []
    queue = list(responses)

    class Models:
        async def generate_content(self, **kw):
            calls.append(kw)
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    class Client:
        def __init__(self, **_kw):
            self.aio = SimpleNamespace(models=Models())

    monkeypatch.setattr(genai, "Client", Client)
    return calls


def _gemini_image(data: bytes = PNG, finish: str = "STOP", text: str | None = None):
    parts = [SimpleNamespace(inline_data=SimpleNamespace(data=data, mime_type="image/png"), text=None)] if data else []
    if text:
        parts.append(SimpleNamespace(inline_data=None, text=text))
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts), finish_reason=SimpleNamespace(name=finish))],
        prompt_feedback=None,
        usage_metadata=SimpleNamespace(prompt_token_count=12, candidates_token_count=1290),
    )


def _gemini_error(code: int):
    from google.genai import errors
    return errors.ClientError(code, {"error": {"code": code, "message": "x", "status": "X"}})


# ── Provider layer ───────────────────────────────────────────


@pytest.mark.asyncio
class TestProviders:
    async def test_openai_sizes_quality_format_and_cost(self, settings, monkeypatch):
        calls = _fake_openai(monkeypatch)
        result = await image_gen.generate("a red bicycle", aspect_ratio="16:9", quality="low", n=2)
        assert calls[0]["model"] == "gpt-image-2" and calls[0]["size"] == "1536x864"
        assert calls[0]["quality"] == "low" and calls[0]["output_format"] == "webp" and calls[0]["n"] == 2
        assert [i.mime_type for i in result.images] == ["image/webp", "image/webp"]
        assert result.images[0].data == WEBP
        assert (result.provider, result.output_tokens, result.cost) == ("openai", 1000, pytest.approx(0.10))

    async def test_older_gpt_image_models_use_standard_sizes(self, settings, monkeypatch):
        monkeypatch.setattr(settings, "IMAGE_GEN_OPENAI_MODEL", "gpt-image-1-mini")
        calls = _fake_openai(monkeypatch)
        await image_gen.generate("x", aspect_ratio="16:9")
        await image_gen.generate("x", aspect_ratio="9:16")
        assert [c["size"] for c in calls] == ["1536x1024", "1024x1536"]

    async def test_invalid_options_normalized(self, settings, monkeypatch):
        calls = _fake_openai(monkeypatch)
        await image_gen.generate("x", aspect_ratio="5:1", quality="ultra", n=99)
        assert (calls[0]["size"], calls[0]["quality"], calls[0]["n"]) == ("1024x1024", "auto", 4)

    async def test_quota_falls_back_to_next_provider(self, settings, monkeypatch):
        _fake_openai(monkeypatch, raises=_openai_error("RateLimitError", "insufficient_quota"))
        _fake_google(monkeypatch, [_gemini_image()])
        result = await image_gen.generate("x", aspect_ratio="4:3")
        assert result.provider == "google" and result.size == "4:3"
        assert result.attempts and result.attempts[0].startswith("openai:")
        assert result.cost == pytest.approx(0.03) and result.output_tokens == 1290

    async def test_safety_block_is_not_retried_elsewhere(self, settings, monkeypatch):
        _fake_openai(monkeypatch, raises=_openai_error("BadRequestError", "moderation_blocked"))
        google_calls = _fake_google(monkeypatch, [_gemini_image()])
        with pytest.raises(ImageGenError) as exc:
            await image_gen.generate("x")
        assert exc.value.kind == "blocked" and google_calls == []

    async def test_gemini_free_tier_quota_and_safety(self, settings, monkeypatch):
        monkeypatch.setattr(settings, "IMAGE_GEN_PROVIDERS", "google")
        _fake_google(monkeypatch, [_gemini_error(429)])
        with pytest.raises(ImageGenError) as exc:
            await image_gen.generate("x")
        assert exc.value.kind == "quota" and "free tier" in str(exc.value)

        _fake_google(monkeypatch, [_gemini_image(data=b"", finish="IMAGE_SAFETY")])
        with pytest.raises(ImageGenError) as exc:
            await image_gen.generate("x")
        assert exc.value.kind == "blocked"

    async def test_gemini_variations_are_separate_calls(self, settings, monkeypatch):
        monkeypatch.setattr(settings, "IMAGE_GEN_PROVIDERS", "google")
        calls = _fake_google(monkeypatch, [_gemini_image(), _gemini_image(text="Here you go")])
        result = await image_gen.generate("x", aspect_ratio="9:16", n=2)
        assert len(calls) == 2 and len(result.images) == 2
        assert calls[0]["config"].response_modalities == ["IMAGE"]
        assert calls[0]["config"].image_config.aspect_ratio == "9:16"
        assert result.note == "Here you go"

    async def test_all_providers_down_reports_each(self, settings, monkeypatch):
        _fake_openai(monkeypatch, raises=_openai_error("AuthenticationError"))
        _fake_google(monkeypatch, [_gemini_error(429)])
        with pytest.raises(ImageGenError) as exc:
            await image_gen.generate("x")
        assert "openai:" in str(exc.value) and "google:" in str(exc.value)

    async def test_providers_without_keys_skipped(self, settings, monkeypatch):
        monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
        assert image_gen.configured_providers() == [("google", "g-test")]
        # BYOK keys replace platform keys entirely (no fallback to platform-paid keys)
        assert image_gen.configured_providers({"openai": "user-key"}) == [("openai", "user-key")]
        monkeypatch.setattr(settings, "IMAGE_GEN_PROVIDERS", "google")
        assert image_gen.configured_providers({"openai": "user-key"}) == []
        monkeypatch.setattr(settings, "GOOGLE_API_KEY", "")
        with pytest.raises(ImageGenError) as exc:
            await image_gen.generate("x")
        assert exc.value.kind == "not_configured"


# ── Tool ─────────────────────────────────────────────────────


@pytest.fixture
def free_billing(monkeypatch):
    """Billing is covered in test_image_billing; here every call is BYOK-like
    (authorized, no credits) so tests focus on generation and storage."""
    from app.core import image_billing

    async def authorize(run_id, user_id, n, quality):
        return image_billing.ImageAuthorization(n=n, quality=quality)

    async def settle(auth, produced, provider):
        return 0
    monkeypatch.setattr(image_billing, "authorize", authorize)
    monkeypatch.setattr(image_billing, "settle", settle)


def _tool(run_id: str = "run-1", user_id: str = "user-1"):
    from app.tools.image_generate import ImageGenerateTool
    tool = ImageGenerateTool()
    tool.set_run_context(run_id, user_id)
    return tool


@pytest.mark.asyncio
@pytest.mark.usefixtures("free_billing")
class TestTool:
    async def test_images_stored_as_downloadable_attachments(self, settings, monkeypatch):
        _fake_openai(monkeypatch)
        result = await _tool().execute(prompt="Một chiếc xe đạp đỏ, flat style!", n=2)
        assert not result.is_error, result.content
        atts = result.metadata["attachments"]
        assert [a["filename"] for a in atts] == ["mot-chiec-xe-dap-do-flat-1.webp", "mot-chiec-xe-dap-do-flat-2.webp"]
        for a in atts:
            # Same convention the UI downloads: /files/{run}/{id}_{filename}
            assert a["storage_path"] == f"user-1/run-1/{a['id']}_{a['filename']}"
            assert a["source"] == "tool" and a["content_type"] == "image/webp"
            with open(os.path.join(settings.UPLOAD_DIR, a["storage_path"]), "rb") as f:
                assert f.read() == WEBP
        assert result.metadata["cost"] == pytest.approx(0.10)
        assert result.metadata["image_generation"]["model"] == "gpt-image-2"
        assert "http" not in result.content and "displayed to the user" in result.content

    async def test_per_run_limit_caps_variations(self, settings, monkeypatch):
        calls = _fake_openai(monkeypatch)
        tool = _tool()
        await tool.execute(prompt="a", n=4)
        await tool.execute(prompt="b", n=4)  # only 1 left of 5
        assert [c["n"] for c in calls] == [4, 1]
        third = await tool.execute(prompt="c")
        assert third.is_error and "limit" in third.content

    async def test_blocked_prompt_guides_the_model(self, settings, monkeypatch):
        _fake_openai(monkeypatch, raises=_openai_error("BadRequestError", "moderation_blocked"))
        result = await _tool().execute(prompt="x")
        assert result.is_error and "Rephrase" in result.content and "attachments" not in result.metadata

    async def test_needs_run_context(self, settings, monkeypatch):
        from app.tools.image_generate import ImageGenerateTool
        _fake_openai(monkeypatch)
        result = await ImageGenerateTool().execute(prompt="x")
        assert result.is_error

    async def test_timeout_fits_slow_generations(self):
        from app.tools.image_generate import ImageGenerateTool
        assert ImageGenerateTool.timeout_seconds >= 150


# ── Generated-file storage (shared by file_create / TTS / images) ──


@pytest.mark.asyncio
class TestGeneratedStorage:
    async def test_tts_filename_matches_download_convention(self, settings):
        from app.tools.text_to_speech import TextToSpeechTool
        tool = TextToSpeechTool()
        tool.set_run_context("run-9", "user-9")
        att = await tool._save_audio(b"ID3audio", "mp3")
        # Before: filename already carried the id → UI requested {id}_{id}_tts.mp3 (404).
        assert att["filename"] == "speech.mp3"
        assert att["storage_path"].endswith(f"/{att['id']}_speech.mp3")

    async def test_s3_backend_used_when_configured(self, settings, monkeypatch):
        import app.utils.storage as storage
        stored: dict = {}

        class FakeS3(storage.LocalStorageBackend):
            async def save_bytes(self, relative_path, data, content_type):
                stored.update(path=relative_path, data=data, type=content_type)

        monkeypatch.setattr(storage, "_backend", FakeS3())
        att = await storage.save_generated_file("u", "r", "../evil name.png", PNG, "image/png")
        assert att["filename"] == "evil_name.png"
        assert stored == {"path": f"u/r/{att['id']}_evil_name.png", "data": PNG, "type": "image/png"}


# ── Engine: tool cost + multiple attachments ─────────────────


from tests import test_resumable_approvals as _ra  # noqa: E402

harness = _ra.harness  # re-exported so pytest registers the fixture here


@pytest.mark.asyncio
async def test_engine_adds_tool_cost_and_collects_attachments(harness):
    from app.tools.base import ToolResult
    tools, script, _sent = harness

    async def paid(**_kw):
        return ToolResult(content="Generated 2 image(s)", metadata={
            "attachments": [{"id": "a"}, {"id": "b"}], "cost": 0.08,
            "image_generation": {"provider": "openai", "images": 2},
        })
    tools["safe"]._run = paid
    script.append(_ra._tool_use(("t1", "safe")))
    script.append(_ra._final("Here are your images."))
    result = await _ra._start(_ra._agent(approval_tools=()), _ra._run())

    assert [a["id"] for a in result.attachments] == ["a", "b"]
    llm_cost = sum(s["cost"] for s in result.steps)
    assert result.total_cost == pytest.approx(llm_cost + 0.08)
    assert result.steps[0]["tool_calls"][0]["image_generation"]["images"] == 2


# ── Orphan cleanup must spare existing runs ──────────────────


@pytest.mark.asyncio
async def test_cleanup_removes_only_orphans(settings, monkeypatch):
    from sqlalchemy import JSON
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.core.database import Base
    from app.models.ab_test import ABTest
    from app.models.agent import Agent
    from app.models.run import Run
    from app.models.user import User
    from app.workers import tasks

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    live_run, orphan_run = str(uuid.uuid4()), str(uuid.uuid4())
    live_test, orphan_test = str(uuid.uuid4()), str(uuid.uuid4())
    async with factory() as db:
        user = User(email="c@t.test", name="c", credits=0)
        db.add(user)
        await db.flush()
        agent = Agent(user_id=user.id, name="a", system_prompt="s")
        db.add(agent)
        await db.flush()
        db.add(Run(id=live_run, agent_id=agent.id, user_id=user.id, task="t"))
        db.add(ABTest(id=live_test, agent_id=agent.id, user_id=user.id, name="ab",
                      **{k: v for k, v in _ab_required().items()}))
        await db.commit()

    root = settings.UPLOAD_DIR
    names = [live_run, orphan_run, f"ab_{live_test}", f"ab_{orphan_test}", "kb", "avatar", "misc", "fresh"]
    old = time.time() - 7200
    for name in names:
        path = os.path.join(root, "user-x", name if name != "fresh" else str(uuid.uuid4()))
        os.makedirs(path)
        open(os.path.join(path, "f.png"), "wb").close()
        if name != "fresh":
            os.utime(path, (old, old))

    class _Redis:
        async def set(self, *a, **k):
            return True

    async def fake_redis():
        return _Redis()

    monkeypatch.setattr(tasks, "_get_redis", fake_redis)
    monkeypatch.setattr(tasks, "_get_session_factory", lambda: factory)
    await tasks._cleanup_orphan_uploads()

    left = sorted(os.listdir(os.path.join(root, "user-x")))
    assert orphan_run not in left and f"ab_{orphan_test}" not in left
    for kept in (live_run, f"ab_{live_test}", "kb", "avatar", "misc"):
        assert kept in left
    assert len(left) == 6  # + the fresh (recent) orphan, too young to judge
    await engine.dispose()


def _ab_required() -> dict:
    """Non-null ABTest columns without defaults, filled with minimal values."""
    from app.models.ab_test import ABTest
    values: dict = {}
    for col in ABTest.__table__.columns:
        if col.nullable or col.default is not None or col.server_default is not None or col.primary_key:
            continue
        if col.name in ("agent_id", "user_id", "name"):
            continue
        py = getattr(col.type, "python_type", str)
        values[col.name] = {str: "x", int: 1, float: 1.0, bool: False, list: [], dict: {}}.get(py, "x")
    return values
