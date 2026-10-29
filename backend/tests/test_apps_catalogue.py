"""The app catalogue (tools/mcp/directory.yaml) and Heedpilot's own OAuth
clients for the servers that take only hand-made ones (docs/CONNECTIONS_PLAN.md CN1, CN4)."""

from __future__ import annotations

import json

import pytest

from app.tools.mcp import oauth
from app.tools.mcp.directory import entries, entry


def test_every_app_is_complete_and_checked():
    apps = entries()
    assert len({a["key"] for a in apps}) == len(apps)
    for a in apps:
        assert a["url"].startswith("https://") and a["docs"].startswith("https://")
        assert a["icon"].startswith("i-") and a["category"]
        if a["client"] == "preregistered":
            assert a["auth"] == "oauth"
    # The CN0 check (2026-10-29): which need Heedpilot's own client.
    assert {a["key"] for a in apps if a["client"] == "preregistered"} == {"hubspot", "slack", "github", "asana"}
    assert entry("linear")["client"] == "auto" and entry("nope") is None


@pytest.fixture
def clients(monkeypatch):
    from app.config import get_settings

    def use(value):
        monkeypatch.setattr(get_settings(), "MCP_OAUTH_CLIENTS", value if isinstance(value, str) else json.dumps(value))
    return use


def test_heedpilots_own_client_is_read_from_config(clients):
    clients("")
    assert oauth.preregistered_client("hubspot") is None
    clients({"hubspot": {"client_id": "id1", "client_secret": "s1"}, "slack": {"client_id": "id2"},
             "github": {"client_id": "id3", "auth_method": "private_key_jwt"}, "asana": {"client_secret": "x"}})
    assert oauth.preregistered_client("hubspot") == {"client_id": "id1", "client_secret": "s1",
                                                     "auth_method": "client_secret_post"}
    assert oauth.preregistered_client("slack") == {"client_id": "id2", "client_secret": None, "auth_method": "none"}
    assert oauth.preregistered_client("github") is None  # a method Heedpilot can't do
    assert oauth.preregistered_client("asana") is None  # no client id
    assert oauth.preregistered_client(None) is None
    clients("{not json")
    assert oauth.preregistered_client("hubspot") is None


def _plan(registration: bool) -> oauth.Plan:
    return oauth.Plan(issuer="https://mcp.hubspot.com", authorization_endpoint="https://a.example/authorize",
                      token_endpoint="https://a.example/token", registration_endpoint="https://a.example/register" if registration else None,
                      revocation_endpoint=None, resource="https://mcp.hubspot.com", scope=None, iss_supported=False,
                      cimd=False)


@pytest.mark.asyncio
async def test_an_app_signs_in_as_heedpilots_own_client_when_it_has_one(clients):
    clients({"hubspot": {"client_id": "id1", "client_secret": "s1"}})
    got = await oauth._client(_plan(False), {}, "hubspot")
    assert (got["client_id"], got["kind"], got["auth_method"]) == ("id1", "preregistered", "client_secret_post")
    # Without one, an app whose server registers no clients says it isn't set up.
    clients("")
    with pytest.raises(oauth.OAuthError) as err:
        await oauth._client(_plan(False), {}, "hubspot")
    assert err.value.code == "not_set_up"
