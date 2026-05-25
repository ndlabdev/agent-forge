"""Role-Based Access Control (RBAC) — permission constants and role definitions."""

# ── Individual Permissions ────────────────────────────────────

AGENTS_CREATE = "agents.create"
AGENTS_EDIT = "agents.edit"
AGENTS_DELETE = "agents.delete"
AGENTS_RUN = "agents.run"
RUNS_VIEW = "runs.view"
BILLING_MANAGE = "billing.manage"
MEMBERS_MANAGE = "members.manage"
MEMBERS_INVITE = "members.invite"
SETTINGS_MANAGE = "settings.manage"
WORKFLOWS_MANAGE = "workflows.manage"
KNOWLEDGE_MANAGE = "knowledge.manage"
PROMPTS_CREATE = "prompts.create"
PROMPTS_EDIT = "prompts.edit"
PROMPTS_DELETE = "prompts.delete"
PROMPTS_PUBLISH = "prompts.publish"

ALL_PERMISSIONS = frozenset({
    AGENTS_CREATE, AGENTS_EDIT, AGENTS_DELETE, AGENTS_RUN,
    RUNS_VIEW, BILLING_MANAGE, MEMBERS_MANAGE, MEMBERS_INVITE,
    SETTINGS_MANAGE, WORKFLOWS_MANAGE, KNOWLEDGE_MANAGE,
    PROMPTS_CREATE, PROMPTS_EDIT, PROMPTS_DELETE, PROMPTS_PUBLISH,
})

# ── Role Definitions ──────────────────────────────────────────

ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ROLE_EDITOR = "editor"
ROLE_VIEWER = "viewer"

VALID_ROLES = frozenset({ROLE_OWNER, ROLE_ADMIN, ROLE_EDITOR, ROLE_VIEWER})

# Assignable roles (owner cannot be assigned, only transferred)
ASSIGNABLE_ROLES = frozenset({ROLE_ADMIN, ROLE_EDITOR, ROLE_VIEWER})

# ── Role → Permission Mapping ─────────────────────────────────

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    ROLE_OWNER: ALL_PERMISSIONS,
    ROLE_ADMIN: frozenset({
        AGENTS_CREATE, AGENTS_EDIT, AGENTS_DELETE, AGENTS_RUN,
        RUNS_VIEW, MEMBERS_INVITE, SETTINGS_MANAGE,
        WORKFLOWS_MANAGE, KNOWLEDGE_MANAGE,
        PROMPTS_CREATE, PROMPTS_EDIT, PROMPTS_DELETE, PROMPTS_PUBLISH,
    }),
    ROLE_EDITOR: frozenset({
        AGENTS_CREATE, AGENTS_EDIT, AGENTS_RUN,
        RUNS_VIEW, WORKFLOWS_MANAGE, KNOWLEDGE_MANAGE,
        PROMPTS_CREATE, PROMPTS_EDIT,
    }),
    ROLE_VIEWER: frozenset({
        RUNS_VIEW,
    }),
}

# ── Role Hierarchy (higher = more power) ──────────────────────

ROLE_HIERARCHY: dict[str, int] = {
    ROLE_VIEWER: 0,
    ROLE_EDITOR: 1,
    ROLE_ADMIN: 2,
    ROLE_OWNER: 3,
}


def has_permission(role: str, permission: str) -> bool:
    """Check if a role has a specific permission."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def can_manage_role(actor_role: str, target_role: str) -> bool:
    """Check if actor can manage (change/remove) a member with target_role."""
    return ROLE_HIERARCHY.get(actor_role, -1) > ROLE_HIERARCHY.get(target_role, -1)
