"""Organization roles — what each one may do, as the server enforces it
(docs/ORG_PLAN.md §7.2, §7.4).

This table is the one source: the endpoints check against it
(core/agent_access for agents, api/v1/orgs for the organization), and
GET /orgs/roles hands it to the app, which shows it as it is. Nothing here
is aspirational — a line is only added once the server enforces it.
"""

from __future__ import annotations

ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ROLE_MEMBER = "member"
ROLE_VIEWER = "viewer"

ROLES = (ROLE_OWNER, ROLE_ADMIN, ROLE_MEMBER, ROLE_VIEWER)
# The owner is never given, only handed over (ownership transfer).
ASSIGNABLE_ROLES = (ROLE_ADMIN, ROLE_MEMBER, ROLE_VIEWER)

# Higher may act on lower: invite to, change, remove.
ROLE_RANK: dict[str, int] = {ROLE_VIEWER: 0, ROLE_MEMBER: 1, ROLE_ADMIN: 2, ROLE_OWNER: 3}

# What each role may do — in words the app shows as they are.
ROLE_CAPABILITIES: dict[str, list[str]] = {
    ROLE_OWNER: [
        "Everything an admin can do",
        "Billing: plan, credits, payment",
        "Make others admins",
        "Hand the organization over to an admin",
        "Forget what its agents remember about someone, when they ask — without reading it",
        "Delete the organization",
    ],
    ROLE_ADMIN: [
        "Manage every agent of the organization: settings, sharing, deleting",
        "Publish its agents to the marketplace, export them",
        "Add and change its secrets, custom tools, MCP servers, knowledge bases and prompts",
        "Invite people as members or viewers; change and remove members and viewers",
        "Decide approvals on its agents",
        "See everyone's runs and analytics on its agents (Runs, filtered by an agent: everyone's)",
        "See what its credits went on, by person and by agent (Usage)",
    ],
    ROLE_MEMBER: [
        "Make the organization's agents (and manage the ones they make)",
        "Use the agents shared with them, at the level they are shared",
        "Use the organization's secrets, custom tools, MCP servers and knowledge bases in its agents, and its prompts",
        "See what they spent of its credits (Usage)",
    ],
    ROLE_VIEWER: [
        "Use (run, chat) the agents shared with them",
        "Use the organization's prompts",
        "No schedules, webhooks or widgets; no making or changing agents",
    ],
}

# Agent share levels (core/agent_access.Access), for the same page.
LEVEL_CAPABILITIES: dict[str, list[str]] = {
    "use": ["See what it does, run it, chat with it", "Your own runs, results and analytics"],
    "automate": ["Also your schedules, webhooks, widgets and batches on it (they use the organization's credits)"],
    "manage": ["Also its settings, versions, examples, notes, knowledge, evals",
               "Share it and change how far it is shared", "Decide approvals on it; see everyone's runs and analytics on it",
               "Delete it"],
}


def outranks(actor_role: str | None, target_role: str | None) -> bool:
    """Whether someone of *actor_role* may act on (invite to, change, remove) *target_role*."""
    return ROLE_RANK.get(actor_role or "", -1) > ROLE_RANK.get(target_role or "", 99)
