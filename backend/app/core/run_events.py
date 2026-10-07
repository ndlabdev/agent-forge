"""A run's live events with replay.

Run events (text deltas, tool calls, `done`…) go out over Redis pub/sub,
which keeps nothing: a WebSocket that subscribes a moment after the worker
started streaming lost the first tokens, and one that subscribed just after
the run finished never got `done` (the chat stayed "typing" until the socket
timed out). Each event on a `run:*` channel now also:

- gets a sequence number (`seq`, 1, 2, …) — one atomic Lua call publishes it,
- is appended to a capped Redis list (`<channel>:log`, last LOG_MAX events,
  expiring LOG_TTL_SECONDS after the last one).

A WebSocket subscribes first, then sends the log, then live events with a
higher seq — nothing lost, nothing twice. Clients skip any seq they already
have, so a reconnect that replays the log doesn't duplicate text.
"""

from __future__ import annotations

import json
from typing import Any

LOG_MAX = 3000
LOG_TTL_SECONDS = 1800

# KEYS: seq, log, channel   ARGV: event JSON body without the opening "{", max, ttl
_PUBLISH = """
local seq = redis.call('INCR', KEYS[1])
local msg = '{"seq":' .. seq .. ',' .. ARGV[1]
redis.call('RPUSH', KEYS[2], msg)
redis.call('LTRIM', KEYS[2], -tonumber(ARGV[2]), -1)
redis.call('EXPIRE', KEYS[2], ARGV[3])
redis.call('EXPIRE', KEYS[1], ARGV[3])
redis.call('PUBLISH', KEYS[3], msg)
return seq
"""


def logged(channel: str) -> bool:
    return channel.startswith("run:")


def _keys(channel: str) -> tuple[str, str]:
    return f"{channel}:seq", f"{channel}:log"


async def publish(conn: Any, channel: str, event: str, data: dict) -> None:
    body = json.dumps({"event": event, "data": data})
    if not logged(channel):
        await conn.publish(channel, body)
        return
    seq_key, log_key = _keys(channel)
    await conn.eval(_PUBLISH, 3, seq_key, log_key, channel, body[1:], LOG_MAX, LOG_TTL_SECONDS)


async def backlog(conn: Any, channel: str) -> list[str]:
    """Events published so far (oldest first), as sent."""
    if not logged(channel):
        return []
    return await conn.lrange(_keys(channel)[1], 0, -1)


def seq_of(message: str) -> int | None:
    # Every logged message starts with {"seq":N, — read it without a full parse.
    if message.startswith('{"seq":'):
        end = message.find(",", 7)
        if end > 7:
            try:
                return int(message[7:end])
            except ValueError:
                return None
    return None
