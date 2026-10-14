"""The agent's tools for remembering the person it talks to (core/memory.py).

Given to the model only when the agent remembers people and the run knows,
for certain, who it is talking to. Every rule on what may be kept lives in
``memory.PersonMemory``; these only carry the model's call to it.
"""

from __future__ import annotations

from typing import Any

from app.core.memory import FACT_CHARS, PersonMemory
from app.tools.base import Tool, ToolResult


class RememberTool(Tool):
    name = "remember"
    description = (
        "Save one short fact about the person you are talking to, so you know it next time: "
        "something they told you about themselves that will still be true later — their name, "
        "a preference, their plan, an issue that is still open. Write it as a plain sentence "
        "about them (\"Prefers email to phone calls\"). Save it when they ask you to remember "
        "something, or when it clearly helps them later. Never save passwords, codes, card "
        "numbers, or anything about other people. A few facts per conversation at most."
    )
    input_schema = {
        "type": "object",
        "properties": {"fact": {"type": "string", "maxLength": FACT_CHARS,
                                "description": "One fact about the person, as a short sentence."}},
        "required": ["fact"],
    }

    def __init__(self, person: PersonMemory) -> None:
        self._person = person

    async def _run(self, **kwargs: Any) -> ToolResult:
        said = await self._person.remember(str(kwargs.get("fact") or ""))
        return ToolResult(content=said, metadata={"memory": "remember"})


class ForgetTool(Tool):
    name = "forget"
    description = (
        "Delete something you remembered about the person you are talking to — when they ask "
        "you to forget it, or it is no longer true. Describe the fact; the closest one saved is "
        "deleted. Use \"everything\" to delete all you remember about them."
    )
    input_schema = {
        "type": "object",
        "properties": {"fact": {"type": "string", "maxLength": FACT_CHARS}},
        "required": ["fact"],
    }

    def __init__(self, person: PersonMemory) -> None:
        self._person = person

    async def _run(self, **kwargs: Any) -> ToolResult:
        said = await self._person.forget(str(kwargs.get("fact") or ""))
        return ToolResult(content=said, metadata={"memory": "forget"})
