# Organizations — teams, roles, sharing

> Rebuilt 2026-10-17 → 10-19 (O0–O4, plan and decisions: [`ORG_PLAN.md`](../ORG_PLAN.md)).
> Test cases and results: [`organizations-test-cases.md`](organizations-test-cases.md).

## 1. Purpose

An organization lets people work on the same agents, tools, secrets,
knowledge bases and prompts, on one pool of credits, under one owner who
pays. Everyone also keeps a **personal** space; the two never mix.

Three rules hold everywhere:

1. **The organization owns its resources.** Who made something is recorded
   (`user_id`), but rights come from the person's **role** and from how far an
   agent is **shared** with them — never from having made it. Leaving the
   organization ends every right on its resources, including what you made.
2. **The scope is the resource's, not the app's selection.** What a run may
   use, who may change something, what an API key reaches: all follow the
   resource's `org_id`. `users.active_org_id` (the organization selected in
   the app) only decides what lists show and where something new is made.
3. **Transparent.** The app shows the same permission table the server
   enforces (`GET /orgs/roles`), each agent says your access and why, and
   every refusal says what it takes.

## 2. Roles

`org_members.role`, one of four (CHECK constraint). The table the server
enforces — and the app shows as it is — is `backend/app/core/permissions.py`.

| Role | For | What it adds |
|---|---|---|
| **owner** (one) | who answers for it and pays | everything an admin does; billing; making others admins; handing the organization over; deleting it; forgetting what its agents remember about someone, on request |
| **admin** | who runs the team | manages every agent of the organization; its secrets, custom tools, MCP servers, knowledge bases, prompts; invites and changes people **below admin**; decides approvals; sees everyone's runs, chats and spending |
| **member** | who builds | makes the organization's agents (and manages those they make); uses agents shared with them at their level; uses its shared resources in its agents |
| **viewer** | who only uses | uses agents shared with them (at most *use*); its prompts; never makes agents, never runs anything unattended |

Someone may act only on a role **below** their own (`permissions.outranks`):
an admin invites, changes and removes members and viewers, never admins.
Email addresses of members are shown only to the owner and admins; everyone
else sees names ("a member" when there is none) — in lists, "shared by",
notifications and the activity log.

## 3. Access to an agent

`core/agent_access.py`. A person's access to an agent is one of
`NONE < USE < AUTOMATE < MANAGE`:

| Level | Allows |
|---|---|
| **use** | see what it does; run it, chat with it, Deep Research; your own runs, results and analytics |
| **automate** | also your schedules, webhooks, widgets and batches on it (they run on the organization's credits) |
| **manage** | also its settings, versions, examples, notes, knowledge, evals, optimize, connect; share it; decide its approvals; see everyone's runs and chats on it; delete it |

- A personal agent: its owner manages it, nobody else has access.
- An organization's agent: its owner and admins manage it; anyone else has
  the level it is **shared** with them at (`agent_assignments.level`), a
  viewer never more than *use*; nobody outside the organization has any.
- A member who makes an agent gets a *manage* share, which an admin can take back.
- Publishing an organization's agent to the marketplace and exporting it are
  for its owner and admins only.
- Below *manage*, the agent's data leaves out its prompt, prompt values,
  guardrails and delegation settings (its description and tools stay).

**One check.** Endpoints call `get_owned_agent(..., need=Access.X)`; the
default is `MANAGE`, so an endpoint that says nothing gets the strictest
check. No access: `404 AGENT_NOT_FOUND` (an agent's existence isn't told).
Some, but too little: `403 ACCESS_REQUIRED {need, have, message}`. Lists use
the same rule in SQL (`accessible_agents`), in a fixed number of queries.

**Sharing.** `POST /orgs/agents/{id}/assign {user_id, level}` — by whoever
manages the agent, in the agent's organization (whichever is selected).
Lowering a share below *automate*, taking it back, or someone becoming a
viewer stops their schedules, webhooks and widgets on it at once
(`stop_unattended`). The person is told (`access_changed` notification).

**Where it comes from.** `GET /agents/{id}` returns `access`, `access_via`
(`owner` / `role` / `share`), `access_role`, `shared_by`, `shared_at`; the
agent page shows "Your access: …, shared by …" and hides what you can't do.

## 4. Approvals

When someone below *manage* runs an organization's agent and a tool needs
approval, the request waits for **those who manage the agent**
(`approval_requests.for_managers`): they are notified, see who asked ("in
Lan's run") and may open the run. Whoever manages it approves their own runs
as before.

## 5. Shared resources

Secrets, custom tools, MCP servers, knowledge bases and prompt templates go
by one rule, `core/org_scope.py`:

| | Personal (`org_id` NULL) | The organization's |
|---|---|---|
| made by | anyone (the default, whatever is selected) | its owner or an admin, choosing "the organization's" |
| seen by | its maker | its members (knowledge bases: not viewers; prompts: viewers too) |
| changed by | its maker | its owner and admins — not whoever made it, nobody who left |
| used by | its maker's personal agents | the organization's agents only |

- **Run time follows the agent** (`Scope.of_run`): an organization's agent
  uses its organization's tools, secrets, MCP servers and knowledge bases,
  whichever organization its runner has selected; a personal agent, its
  owner's own. A personal custom tool can't read an organization's secret.
- **Knowledge bases** attach to an agent only within its scope; one attached
  before the rule, of another scope, is not read and shows "Not used". A
  KB's files stay in its maker's folder whoever adds to it; an organization's
  KBs count against its plan's limits.
- **"Make personal"** (secrets, knowledge bases): for one that became the
  organization's only because it was made while the organization was selected
  (before 2026-10-17/18), its maker — an owner or admin — takes it back.
- **Multi-step agents** (`step_space`): an organization's agent may run any
  of its organization's single-step agents as steps, whoever made them, if
  whoever sets the steps may use them; a personal one, its owner's own.
- **Delegation** (`delegable`): the agents a coordinator may hand work to go
  by the same rule — of its own space, ones whoever sets it up (and whoever
  runs it) may use; checked on save, on restoring a version, for the run's
  roster and by the delegate tool. A person's agents never work inside an
  organization's flow, nor its credits pay for a personal one.
- **Viewers** don't see the organization's secrets, custom tools, MCP servers
  or knowledge bases (`org_scope.seen_org`); they only use agents shared with them.
- A copy from the prompt marketplace is always personal.

## 6. Runs and chats

`core/run_access.py`:

- **Your own runs and chats** — while you still have access to their agent.
  An organization's runs stay its own: leaving it, or losing the share,
  hides what you ran on its agents.
- **Everyone's** — on agents you manage: run detail, trace, tree, export,
  files, artifacts; in **Runs**, filtered by an agent you manage, "Everyone's
  runs"; in **Chat**, "Everyone's conversations" (read-only).
- Rating, running again, writing in a chat, renaming or deleting it stay
  their own person's. Others are named, never by email.
- A debug trace hides the secrets the run could have used: its person's and
  its agent's organization's.

## 7. Memory

Nobody reads what an agent remembers about someone else — not whoever made
the agent, not the owner. The organization's **owner** sees who an agent
remembers things about and how many facts (never the facts), and can forget
them when that person asks; the person is told.

## 8. Invitations

- `POST /orgs/invitations {email, role}` — by the owner or an admin, a role
  below their own. The link is emailed and returned **once** to copy
  (`emailed: false` when email isn't set up). Only a SHA-256 hash of the
  token is stored; addresses are kept in lower case.
- Pending invitations list who invited; **Send again** makes a new link (the
  old one stops), **Take back** removes it — both only below your role.
- `GET /orgs/invitations/by-link/{token}` tells the invitee the organization,
  role and inviter; only the address it was sent to can accept
  (`EMAIL_MISMATCH`).
- **Invitations for you** (`/orgs/invitations/mine`): pending invitations to
  your **verified** address, accept or decline; you are also told in the app.
- One acceptance even when two arrive at once (a conditional `UPDATE`).
- The activity log never names the invited address.

## 9. Ownership, leaving, deleting

- **Transfer** (`POST /orgs/transfer`) — the owner hands the organization to
  one of its **admins**, confirmed by typing its name and, for an account with
  one, the password. The owner stays as an admin; the new owner is told; the
  Stripe customer's email becomes theirs. Two hand-overs at once still make
  one owner (the row is locked and its owner checked again).
- **Leave** — anyone but the owner (`OWNER_CANNOT_LEAVE`: hand it over first).
  Leaving or being removed takes away shares and stops what ran on its agents
  for you; `active_org_id` is cleared.
- **Delete** (`DELETE /orgs {confirmation, password}`) — the owner reads
  `GET /orgs/delete-preview` first: credits that will be lost, a paid plan,
  people, agents, what runs by itself, pending invitations. Deleting cancels
  the Stripe subscription **first** — if Stripe can't be told, nothing is
  deleted (`BILLING_CANCEL_FAILED`, `BILLING_UNAVAILABLE`); then its agents
  stop, schedules pause with a reason, webhooks and widgets turn off, pending
  invitations go, everyone leaves and is told. The row stays
  (`is_active = false`) so history still joins.

## 10. Billing and usage

- An organization's agent runs on its pool (`organizations.credits`) and its
  plan (`plan_of`), whoever runs it. New organizations start on `free`; the
  subscription webhook sets the plan.
- **Usage** (`GET /orgs/usage?days=`, Settings → Organization → Usage): what
  the pool went on, by person, by agent and by day. Owner and admins see
  everyone's; anyone else their own. One rule for "spent"
  (`core/org_usage.py`): deductions, older `usage` rows and reservations
  still held; a refund with a positive amount is taken off; a refund with a
  negative amount (a returned reservation) and top-ups are not spending.
  The numbers reconcile with `credit_transactions`.

## 11. API keys

A platform API key reaches **one space**, chosen when it is made
(`core/key_scope.py`): its owner's personal agents (the default, and every
key made before 2026-10-18) or one organization's. It sees and runs only that
space's agents — and only those listed, if the key lists agents (over the
REST API as over MCP / A2A) — whatever is selected in the app. An
organization's key stops when you leave it (`401 KEY_ORG_LEFT`) and goes by
its plan.

## 12. Data

| Table | Columns that matter |
|---|---|
| `organizations` | `owner_id`, `tier`, `credits` (≥ 0), `stripe_customer_id`, `stripe_subscription_id`, `subscription_status`, `is_active` |
| `org_members` | `org_id`, `user_id`, `role` (CHECK owner/admin/member/viewer), unique `(org_id, user_id)` |
| `agent_assignments` | `org_id`, `agent_id`, `user_id`, `level` (CHECK use/automate/manage), `shared_by`, `assigned_at` |
| `org_invitations` | `email` (lower case), `role`, `token` (SHA-256 of the link's token), `invited_by`, `expires_at`, `accepted_at` |
| `approval_requests` | `for_managers` |
| `platform_api_keys` | `org_id` (the key's space) |
| `users` | `email` (CHECK lower case), `active_org_id` (what the app shows) |
| `credit_transactions` | index `(org_id, created_at)` for Usage |

## 13. API

| Method | Path | Who |
|---|---|---|
| POST | `/orgs` | anyone — makes it, as its owner |
| GET | `/orgs/mine`, `/orgs/current` | anyone / a member (with `role`) |
| POST | `/orgs/{id}/switch`, `/orgs/deselect` | a member / anyone |
| GET | `/orgs/roles` | anyone — the enforced table |
| GET | `/orgs/members` | a member (emails: owner, admins) |
| PATCH | `/orgs/members/{user_id}/role` | owner, admin — below their own |
| DELETE | `/orgs/members/{user_id}` | owner, admin — below their own |
| POST | `/orgs/leave` | anyone but the owner |
| POST | `/orgs/transfer` | owner |
| GET | `/orgs/delete-preview` · DELETE `/orgs` | owner |
| POST · GET | `/orgs/invitations` | owner, admin |
| POST | `/orgs/invitations/{id}/resend` · DELETE `/orgs/invitations/{id}` | owner, admin — below their own |
| GET | `/orgs/invitations/by-link/{token}` · POST `/orgs/invitations/{token}/accept` | the invitee |
| GET | `/orgs/invitations/mine` · POST `…/mine/{id}/accept` · DELETE `…/mine/{id}` | the invitee (verified) |
| POST · DELETE · GET | `/orgs/agents/{id}/assign`, `/assign/{user_id}`, `/assignments` | who manages the agent |
| GET | `/orgs/usage` | a member (everyone's: owner, admins) |
| GET | `/activity` (and the older `/org-activities`) | a member — keys and access: owner, admins |
| POST · GET | `/billing/org/*` | owner |

## 14. Code

| What | Where |
|---|---|
| Access to agents, sharing, stopping unattended runs | `backend/app/core/agent_access.py` |
| Personal vs organization resources, run scope, KBs of an agent | `backend/app/core/org_scope.py` |
| Whose runs and chats someone sees | `backend/app/core/run_access.py` |
| API key scope | `backend/app/core/key_scope.py` |
| Usage numbers | `backend/app/core/org_usage.py` |
| The role table | `backend/app/core/permissions.py` |
| Endpoints | `backend/app/api/v1/orgs.py`, `deps.py` (`get_owned_agent`, `get_active_org`, `selected_org_id`) |
| App | `frontend/app/pages/settings/organization.vue`, `organization-usage.vue`, `components/org/*`, `components/agent/AccessBanner.vue`, `TeamTab.vue`, `composables/useOrgRole.ts` |
| Tests | `backend/tests/test_org_*_pg.py`, `test_agent_access_pg.py`, `test_email_case.py` |

## 15. Known limits

- An organization's custom tools and MCP servers count against their
  maker's plan limit, and their names are unique per maker: two admins can
  make two of the organization's tools with the same name. (Secrets and
  knowledge bases already go by the organization.)
- Concurrent-run limits are per person, not per organization.
- Not yet checked in a browser for each role (see the test cases).
