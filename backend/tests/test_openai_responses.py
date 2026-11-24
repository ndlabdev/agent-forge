"""GPT-6 through OpenAI's Responses API (core/providers/openai_responses.py):
the request, the history sent back, the answer read, and the stream — with a
fake client. Checked live on 2026-11-24 (GPT-6 Luna / Terra / Sol / Astra: tool
loops, parallel calls, structured output, images, the output cap, encrypted
reasoning sent back)."""

import json
from types import SimpleNamespace as NS

import pytest

from app.core.providers import openai_responses as R
from app.core.providers.openai_adapter import OpenAIAdapter, _normalize_messages_for_openai

TOOL = NS(name="get_time", description="d", input_schema={"type": "object", "properties": {"city": {"type": "string"}}})


def _response(*output, status="completed", reason=None, inp=100, out=20, cached=40):
    return NS(object="response", status=status, output=list(output),
              incomplete_details=NS(reason=reason) if reason else None,
              usage=NS(input_tokens=inp, output_tokens=out, input_tokens_details=NS(cached_tokens=cached)))


class _Item(NS):
    def model_dump(self, **_):
        return {k: v for k, v in vars(self).items() if v is not None}


REASONING = _Item(type="reasoning", id="rs_1", encrypted_content="gAAAA…", summary=[])
CALL = _Item(type="function_call", id="fc_1", call_id="call_1", name="get_time", arguments='{"city": "Hanoi"}', status="completed")
MESSAGE = _Item(type="message", id="msg_1", role="assistant", content=[NS(type="output_text", text="It is 14:05.")])


def test_which_models_go_to_responses():
    assert all(R.uses_responses(m) for m in ("gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-6.2-astra"))
    assert not any(R.uses_responses(m) for m in ("gpt-5.4-mini", "gpt-4.1", "o4-mini"))


def test_the_request_is_stateless_and_carries_reasoning_back():
    kw = R.request("gpt-6.2-sol", "be brief", [{"role": "user", "content": "hi"}], [TOOL], 8000,
                   {"openai": {"type": "object"}, "strict": True})
    assert kw["store"] is False and kw["include"] == ["reasoning.encrypted_content"]
    assert kw["instructions"] == "be brief" and kw["max_output_tokens"] == 8000
    assert kw["tools"] == [{"type": "function", "name": "get_time", "description": "d",
                            "parameters": TOOL.input_schema, "strict": False}]
    assert kw["text"]["format"]["type"] == "json_schema" and kw["text"]["format"]["strict"] is True
    assert "reasoning" not in kw  # each model's default (medium); Sol / Astra reject "none"
    assert "temperature" not in kw and "max_tokens" not in kw


def test_the_history_as_input_items():
    items = R.to_input([
        {"role": "user", "content": [{"type": "text", "text": "what is this?"},
                                     {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAA"}}]},
        {"role": "assistant", "content": None, R.ITEMS_KEY: [{"type": "reasoning", "id": "rs_1"}, {"type": "function_call", "call_id": "c1"}],
         "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "42"},
        # A turn not made through Responses: rebuilt from its chat shape.
        {"role": "assistant", "content": "ok", "tool_calls": [{"id": "c2", "type": "function", "function": {"name": "y", "arguments": "{\"a\":1}"}}]},
        {"role": "tool", "tool_call_id": "c2", "content": "done"},
    ])
    assert items[0] == {"role": "user", "content": [{"type": "input_text", "text": "what is this?"},
                                                     {"type": "input_image", "image_url": "data:image/png;base64,AAA", "detail": "auto"}]}
    assert items[1:3] == [{"type": "reasoning", "id": "rs_1"}, {"type": "function_call", "call_id": "c1"}]  # replayed as is, in order
    assert items[3] == {"type": "function_call_output", "call_id": "c1", "output": "42"}
    assert items[4] == {"role": "assistant", "content": "ok"}
    assert items[5] == {"type": "function_call", "call_id": "c2", "name": "y", "arguments": "{\"a\":1}"}
    assert items[6]["type"] == "function_call_output"


def test_an_answer_with_tool_calls_and_reasoning():
    r = R.parse(_response(REASONING, CALL))
    assert r.stop_reason == "tool_use" and [(t.id, t.name, t.input) for t in r.tool_calls] == [("call_1", "get_time", {"city": "Hanoi"})]
    assert (r.input_tokens, r.output_tokens, r.cache_read_tokens) == (100, 20, 40)
    msg = R.assistant_message(r)
    json.dumps(msg)  # kept in run snapshots
    assert msg["tool_calls"][0]["id"] == "call_1" and [i["type"] for i in msg[R.ITEMS_KEY]] == ["reasoning", "function_call"]
    assert msg[R.ITEMS_KEY][0]["encrypted_content"] == "gAAAA…"


@pytest.mark.parametrize(("resp", "stop", "text"), [
    (_response(MESSAGE), "end_turn", "It is 14:05."),
    (_response(MESSAGE, status="incomplete", reason="max_output_tokens"), "max_tokens", "It is 14:05."),
    (_response(status="incomplete", reason="content_filter"), "refusal", ""),
    (_response(_Item(type="message", content=[NS(type="refusal", refusal="I can't help with that.")])), "refusal", "I can't help with that."),
])
def test_how_it_ended(resp, stop, text):
    r = R.parse(resp)
    assert (r.stop_reason, r.text) == (stop, text)


def test_bad_arguments_dont_crash_the_run():
    r = R.parse(_response(_Item(type="function_call", call_id="c", name="x", arguments="{not json")))
    assert r.tool_calls[0].input == {}


def test_chat_completions_never_get_the_responses_items():
    out = _normalize_messages_for_openai([{"role": "assistant", "content": "x", R.ITEMS_KEY: [{"type": "reasoning"}]}])
    assert out == [{"role": "assistant", "content": "x"}]


class _Responses:
    def __init__(self, result=None, events=None):
        self.kwargs, self.result, self.events = {}, result, events

    async def create(self, **kwargs):
        self.kwargs = kwargs
        if kwargs.get("stream"):
            async def gen():
                for e in self.events:
                    yield e
            return gen()
        return self.result


@pytest.fixture()
def fake(monkeypatch):
    from app.core.providers import openai_adapter

    def install(**kw):
        responses = _Responses(**kw)
        monkeypatch.setattr(openai_adapter, "_get_client", lambda: NS(responses=responses, chat=None))
        return responses
    return install


@pytest.mark.asyncio
async def test_gpt6_calls_go_to_responses(fake):
    responses = fake(result=_response(REASONING, CALL))
    adapter = OpenAIAdapter()
    r = await adapter.call(model="gpt-6.2-astra", system_prompt="s", messages=[{"role": "user", "content": "hi"}], tools=[TOOL])
    assert responses.kwargs["model"] == "gpt-6.2-astra" and r.stop_reason == "tool_use"
    assert R.ITEMS_KEY in adapter.format_assistant_message(r)


@pytest.mark.asyncio
async def test_a_failed_response_raises(fake):
    fake(result=_response(status="failed"))
    with pytest.raises(RuntimeError, match="failed"):
        await OpenAIAdapter().call(model="gpt-6-luna", system_prompt="s", messages=[{"role": "user", "content": "hi"}])


@pytest.mark.asyncio
async def test_the_stream_yields_text_and_ends_with_the_whole_answer(fake):
    final = _response(MESSAGE)
    fake(events=[NS(type="response.created"), NS(type="response.output_text.delta", delta="It is "),
                 NS(type="response.output_text.delta", delta="14:05."), NS(type="response.completed", response=final)])
    holder: list = []
    chunks = [e.text async for e in OpenAIAdapter().stream(
        model="gpt-6.1-terra", system_prompt="s", messages=[{"role": "user", "content": "hi"}], response_holder=holder)]
    assert "".join(chunks) == "It is 14:05." == holder[0].text and holder[0].raw_response is final


@pytest.mark.asyncio
@pytest.mark.parametrize("events", [
    [NS(type="response.output_text.delta", delta="x")],                       # ended without a final response
    [NS(type="error", message="boom")],
    [NS(type="response.failed", response=NS(error="server_error"))],
])
async def test_a_broken_stream_raises(fake, events):
    fake(events=events)
    with pytest.raises(RuntimeError):
        async for _ in OpenAIAdapter().stream(model="gpt-6-luna", system_prompt="s", messages=[{"role": "user", "content": "hi"}]):
            pass
