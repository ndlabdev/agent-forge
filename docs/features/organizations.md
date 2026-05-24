# Organizations — Multi-Tenant Teams

## 1. Purpose

Organizations let multiple users share agents, knowledge bases, custom tools,
MCP servers, and a billing pool under a single team workspace. Every user
also has a private **personal** workspace, and the two namespaces never mix:
a row is owned either by a user (personal) or by an org, and the active
context determines which slice the API returns.

The feature exists so that a small team can centralise spend on one Stripe
subscription, share carefully tuned agents without re-creating them per
member, and audit collaborative work through an activity feed — without
giving up the privacy of each member's own scratch space.

Source files: `backend/app/api/v1/orgs.py`,
`backend/app/api/v1/org_activities.py`, `backend/app/api/deps.py`,
`backend/app/models/organization.py`, `backend/app/models/org_member.py`,
`backend/app/models/org_invitation.py`,
`backend/app/models/agent_assignment.py`,
`backend/app/models/org_activity.py`, `backend/app/core/permissions.py`,
`backend/app/workers/tasks.py`, `frontend/app/queries/useOrg.ts`,
`frontend/app/components/org/Switcher.vue`.

## 2. Data model

| Table | Purpose | Key columns |
| --- | --- | --- |
| `organizations` | Tenant root | `id`, `name`, `slug` (unique), `tier` (default `business`), `credits`, `owner_id`, `stripe_customer_id`, `stripe_subscription_id`, `subscription_status`, `is_active` |
| `org_members` | User ↔ org with role | `org_id`, `user_id`, `role`, `invited_at`, `joined_at`. Unique on `(org_id, user_id)` |
| `org_invitations` | Pending invites | `org_id`, `email`, `role`, `token` (unique 64-char URL-safe), `invited_by`, `expires_at` (now + 7d), `accepted_at` |
| `agent_assignments` | Grants non-owner members visibility to a specific org agent | `org_id`, `agent_id`, `user_id`. Unique on the triple |
| `org_activities` | Append-only audit feed | `org_id`, `actor_id`, `event_type`, `target_type`, `target_id`, `target_name`, `summary`, `metadata` (JSONB) |

`organizations.credits` is the team's pooled balance. The check constraint
`ck_organizations_credits_non_negative` prevents it going below zero even
under concurrent debits.

## 3. User context model

Every user row has a nullable `users.active_org_id`. The value is the
single source of truth for which slice of data the API exposes:

- **`active_org_id IS NULL`** — personal mode. List endpoints filter by
  `row.user_id == current_user.id` and the org_id branch is skipped.
- **`active_org_id = X`** — org mode. `get_active_org(user, db)` in
  `app/api/deps.py` resolves the membership row and returns
  `(OrgMember, Organization)`. Downstream queries union personal-owned
  rows with rows whose `org_id == X`.

Two safety nets live in `get_active_org`:

1. If `active_org_id` points to a deactivated org or a stale membership
   (e.g. the user was removed), it is silently cleared and the call
   returns `None`. This prevents users getting stuck in a dead context.
2. The lookup joins `org_members` and `organizations` in one query, so a
   request only pays one round-trip to resolve context.

Resource accessors honour the same rule. `get_owned_agent` in `deps.py`
first tries direct ownership; on miss, it falls back to the active org
and (for non-owner members) checks the `agent_assignments` table before
returning the agent.

## 4. Switching context

| Method | Route | Effect |
| --- | --- | --- |
| `POST` | `/orgs/{org_id}/switch` | Verifies membership + that the org is active, then sets `users.active_org_id = org_id`. |
| `POST` | `/orgs/deselect` | Clears `users.active_org_id` (back to personal). |
| `GET` | `/orgs/current` | Returns the active org or 404 with `NOT_IN_ORG`. |
| `GET` | `/orgs/mine` | Lists every org the user belongs to, with their role. |

Because state lives on the user row (not a cookie), context survives
across devices and sessions. The frontend (`Switcher.vue`,
`useOrg.ts → useSwitchOrgMutation`) does no client-side persistence
beyond invalidating React-Query caches: after a switch it resets
`org.current` and invalidates `user.me`, `agents.all`, members,
invitations, and itself. This guarantees the next render reads the new
scope.

## 5. Roles

The codebase ships **four** roles (the spec's owner/member split is the
minimum subset — see `app/core/permissions.py`):

| Role | Hierarchy | Powers |
| --- | --- | --- |
| `owner` | 3 | `ALL_PERMISSIONS` — manage members, billing, settings, plus everything below |
| `admin` | 2 | Create/edit/delete/run agents, view runs, invite members, manage settings/workflows/knowledge |
| `editor` | 1 | Create/edit/run agents, view runs, manage workflows/knowledge (no delete/invite/billing) |
| `viewer` | 0 | View runs only |

RBAC is enforced through dependency factories in `app/api/deps.py`:

- `require_org_owner` — returns `(User, OrgMember, Organization)` only if
  the active membership has `role == "owner"`. Used on member-management
  and invitation routes.
- `require_org_permission("agents.edit")` — fine-grained check via
  `has_permission(role, perm)` against `ROLE_PERMISSIONS`. Use this
  instead of role string matching for new endpoints.
- `can_manage_role(actor, target)` — guards role changes; an actor can
  only modify a target whose hierarchy rank is strictly lower than their
  own. This stops admins promoting peers above themselves.

## 6. Resource ownership

Shared resources (`agents`, `knowledge_bases`, `custom_tools`, `secrets`,
`mcp_servers`) carry **both** `user_id` (always set, the creator) and an
optional `org_id` (`SET NULL` on org delete). The visibility predicate
applied in list endpoints is:

```sql
row.user_id = :current_user_id
OR row.org_id = :current_user_active_org_id
```

When `active_org_id` is `NULL`, the second clause is dropped and only
personal rows surface. When set, the user sees the union of their own
private rows plus everything the active org owns — but only via the
active context: switching back to personal hides the org rows again,
which is the "pure isolation" property.

## 7. Agent assignment to members

Org agents are **not** automatically visible to every member. The
visibility model in `get_owned_agent` is:

- **Owner** — sees every active agent where `agent.org_id == org.id`.
- **Admin / editor / viewer** — must have a row in `agent_assignments`
  matching `(org_id, agent_id, user_id)` to access an org agent.

The owner manages this via:

- `POST /orgs/agents/{agent_id}/assign` with `{user_id}` — inserts an
  assignment after verifying the agent belongs to the owner and the
  target is a non-owner member.
- `DELETE /orgs/agents/{agent_id}/assign/{user_id}` — revoke.
- `GET /orgs/agents/{agent_id}/assignments` — list current grants with
  email/name.

Removing a member (or a member leaving) cascades a `DELETE FROM
agent_assignments WHERE org_id = :org AND user_id = :user` before the
membership row is dropped, so abandoned grants never linger.

## 8. Invitations

Owners create invites with `POST /orgs/invitations { email }`. The
endpoint:

1. Rejects if the email already belongs to a member of this org
   (`ALREADY_MEMBER`).
2. Rejects if there is an unexpired, unaccepted invite for the same
   email (`INVITE_PENDING`).
3. Generates a 48-byte URL-safe token (`secrets.token_urlsafe`) and
   stores `OrgInvitation` with `expires_at = now + 7 days` and
   `role = "member"`.

Note: as of the current code in `backend/app/api/v1/orgs.py`, the
endpoint persists the invitation and returns `"Invitation sent"` but
does **not** trigger an email send. `app/utils/email.py` exposes
`send_email()` for Resend, so wiring it in is the obvious follow-up;
today the token must be surfaced through another channel (e.g. the
pending-invitations list rendered to the inviter, or a link copy
action) until that hook lands.

Acceptance: `POST /orgs/invitations/{token}/accept` (called by the
invitee while authenticated) validates token freshness, asserts
`current_user.email == invitation.email` (else `EMAIL_MISMATCH`), marks
the invitation accepted, inserts an `OrgMember` row, switches the
recipient's `active_org_id` to the joined org, and writes a
`member.joined` activity entry.

Rate limits (`accept_invitation_rate_limit`, `invite_rate_limit`,
`org_create_rate_limit`) are applied via Redis-backed dependencies to
contain abuse of the email/token surface.

## 9. Activity log

`org_activities` is an append-only feed. The helper
`app/utils/activity.py → record_activity()` is called from any endpoint
that performs a team-visible mutation (member joined/removed/role
changed, agents created/deleted in org, runs completed against org
agents). Each row carries an `actor_id`, an `event_type` slug
(`member.joined`, `member.removed`, `member.role_changed`,
`agent.created`, `run.completed`, …), a typed target reference, a
human-readable `summary`, and optional `metadata` JSONB.

The feed is served at `GET /org-activities` (cursor-paginated, with
optional `event_type` / `target_type` filters and a first-page total).
The frontend renders it as the org's activity tab. Only members of the
active org can read it — the endpoint resolves context through
`get_active_org` and returns 400 `No active organization` if the user is
in personal mode.

## 10. Billing

The org's `tier` is independent of every member's personal `users.tier`.
Tier resolution at run time picks org-vs-personal based on **agent
ownership**, not user identity:

```python
# backend/app/workers/tasks.py
if agent.org_id:
    # Load Organization, charge org pool
    if not org.credits >= credit_cost: → INSUFFICIENT_CREDITS
    UPDATE organizations SET credits = credits - :cost
        WHERE id = :org AND credits >= :cost
    CreditTransaction(user_id=user, org_id=org, …)
else:
    # Personal agent → debit user.credits
    UPDATE users SET credits = credits - :cost
        WHERE id = :user AND credits >= :cost
    CreditTransaction(user_id=user, …)
```

Consequences:

- A free-tier user running a Business-tier org agent gets the org's
  rate limits and model access — the engine reads `org.tier` as the
  effective tier when an org pool funds the run.
- The monthly personal budget cap (`UsageAlert.monthly_budget_limit`)
  is skipped for org-funded runs, since the spend doesn't count against
  the user's own wallet.
- BYOK (user-supplied provider key) short-circuits both branches: no
  credits are deducted at all.
- Org Stripe lives under `/billing/org/*`
  (`useOrgCheckoutMutation`, `useOrgSubscribeMutation`,
  `useOrgPortalMutation`), separate from personal billing routes.

## 11. Leaving and deleting

- `POST /orgs/leave` — removes the active membership, but rejects with
  `OWNER_CANNOT_LEAVE` if `role == "owner"`. The owner must either
  promote a successor and have the new owner remove them, or delete the
  org outright. Leaving also deletes the member's agent assignments
  and clears their `active_org_id`.
- `DELETE /orgs` (soft delete, owner-only) — sets the org inactive,
  deactivates every `Agent` it owned, deletes member and assignment
  rows, and clears `active_org_id` for any member who had it pointing
  here. The row is preserved (`is_active = false`) so historical runs,
  invoices, and activities remain joinable.

## 12. Invite + accept flow

```mermaid
sequenceDiagram
    participant Owner
    participant API as Backend API
    participant DB as Postgres
    participant Email as Resend (planned)
    participant Invitee

    Owner->>API: POST /orgs/invitations {email}
    API->>API: require_org_owner
    API->>DB: check no existing member / pending invite
    API->>DB: INSERT org_invitations (token, expires_at = now+7d)
    API-->>Owner: 201 "Invitation sent"
    Note over API,Email: send_email() wiring is the planned next step
    API--xEmail: send_email(to=email, link=/invite/{token})
    Email-->>Invitee: inbox link

    Invitee->>API: POST /orgs/invitations/{token}/accept (JWT)
    API->>DB: SELECT invitation WHERE token, not accepted, not expired
    API->>API: assert current_user.email == invitation.email
    API->>DB: UPDATE invitation SET accepted_at = now
    API->>DB: INSERT org_members (role=member, joined_at=now)
    API->>DB: UPDATE users SET active_org_id = org.id
    API->>DB: INSERT org_activities (event_type=member.joined)
    API-->>Invitee: 200 "You have joined the organization"
```

## 13. API endpoints

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| POST | `/orgs` | JWT | Create org, auto-add creator as owner, auto-switch context |
| GET | `/orgs/mine` | JWT | List user's orgs with role |
| GET | `/orgs/current` | JWT | Active org or 404 |
| POST | `/orgs/{org_id}/switch` | JWT | Set `active_org_id` |
| POST | `/orgs/deselect` | JWT | Clear `active_org_id` |
| POST | `/orgs/leave` | JWT | Leave active org (owner blocked) |
| DELETE | `/orgs` | Owner | Soft-delete active org |
| POST | `/orgs/invitations` | Owner | Create invite (no email sent yet) |
| GET | `/orgs/invitations` | Owner | List pending invites |
| POST | `/orgs/invitations/{token}/accept` | JWT | Accept and switch context |
| GET | `/orgs/members` | Owner | List members |
| DELETE | `/orgs/members/{user_id}` | Owner | Remove member + assignments |
| PATCH | `/orgs/members/{user_id}/role` | Owner | Change role (hierarchy-checked) |
| GET | `/orgs/roles` | JWT | Enumerate roles + permissions |
| POST | `/orgs/agents/{agent_id}/assign` | Owner | Grant org agent to member |
| DELETE | `/orgs/agents/{agent_id}/assign/{user_id}` | Owner | Revoke grant |
| GET | `/orgs/agents/{agent_id}/assignments` | Owner | List grants |
| GET | `/org-activities` | Member | Cursor-paginated feed |
| POST | `/billing/org/checkout` | Owner | One-time credit pack for org |
| POST | `/billing/org/subscribe` | Owner | Org Pro/Business subscription |
| POST | `/billing/org/portal` | Owner | Stripe customer portal |
| GET | `/billing/org/subscription` | Owner | Current org subscription |

## 14. Edge cases

- **User in two orgs.** `active_org_id` is single-valued, so the user is
  always in exactly one context. The org switcher in the sidebar is the
  only way to flip. There is no "see everything across all orgs" view.
- **Agent transfer between orgs.** Not supported. Once an `agent.org_id`
  is set, no endpoint mutates it to a different org. A workaround is to
  clone the agent inside the destination org.
- **Org deletion is soft.** Setting `organizations.is_active = false`
  hides the org from `/orgs/mine` and `get_active_org`. The FK from
  `agents.org_id` is `SET NULL` on hard delete; members and assignments
  are removed eagerly inside the delete handler so the listing surfaces
  stay clean even though the org row remains.
- **Stale `active_org_id`.** If membership disappears between requests
  (admin removed the user, org was deleted), `get_active_org` clears
  the field on the fly so the next call falls back to personal mode
  rather than failing with a confusing 403.
- **Concurrent credit drains.** Org credit reservation uses a single
  `UPDATE … WHERE credits >= :cost RETURNING credits` so two parallel
  runs can never overdraw. The same pattern guards personal credits.
- **Email mismatch on accept.** Tokens are bound to an email at issue
  time; logging in under a different account and pasting the link
  returns `EMAIL_MISMATCH` instead of silently linking the wrong user.
- **Last owner.** Owners cannot leave or remove themselves. Demoting
  through `PATCH /orgs/members/{id}/role` requires the actor to outrank
  the target, so the last owner has no way to demote themselves and
  must delete the org. Promoting a second owner first (allowed by
  `can_manage_role` because owner outranks every assignable role)
  unlocks the exit.
