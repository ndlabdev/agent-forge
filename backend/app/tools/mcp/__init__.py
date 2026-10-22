"""Heedpilot as an MCP *client*: agents use the tools of remote MCP servers.

The protocol itself is the official SDK's (``mcp``), so every generation of
server works — 2026-07-28 (stateless, ``server/discover``), the earlier
handshake ones (2025-03-26 … 2025-11-25, with sessions) and the deprecated
HTTP+SSE transport. What is ours:

- ``transport``: the only way out to the network — every request re-checked
  against SSRF and pinned to the checked IP, bounded in size and time;
- ``connection``: which transport a server speaks, and opening a client;
- ``headers``: the headers a server gets (auth + its own, decrypted);
- ``naming``: the stable tool names agents and models use;
- ``results``: a tool result as text for the model;
- ``discovery``: syncing a server's tool list.

docs/MCP_SERVERS_PLAN.md (MC0).
"""

import logging as _logging

# The SDK logs every message it sends at DEBUG — tool arguments included,
# which may be personal data. Only warnings and errors are kept.
for _name in ("mcp", "httpx2"):
    _logging.getLogger(_name).setLevel(_logging.WARNING)
