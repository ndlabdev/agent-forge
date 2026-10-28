# Settings

Your account, what your agents use, billing, and your security log, in one
place with its own menu. The plan and the decisions behind it are in
[`docs/SETTINGS_PLAN.md`](../SETTINGS_PLAN.md).

## Where things are

`pages/settings.vue` is the frame: the Settings menu on the left (from lg up)
and the page on the right. On a phone, `/settings` is the menu as a list, and
each page's title starts with "Settings /" to go back. On a desktop, `/settings`
opens Profile.

Every `/settings/*` URL is the same as before; emails and other pages link to
them.

| Group | Item | URL | Next to it |
|---|---|---|---|
| You | Profile | `/settings/profile` | |
| | Security | `/settings/security` | "2FA off" or "N failed", as a warning |
| | Notifications | `/settings/notifications` | email on / off |
| | Preferences | `/settings/preferences` | your time zone's city |
| Billing | Plan & credits | `/settings/billing` | credits |
| | Usage alerts | `/settings/usage-alerts` | "below 20", or off |
| The organization you work in | Members & invitations (Organization without one) | `/settings/organization` | members |
| | Usage | `/settings/organization-usage` | |
| What agents use | Model provider keys (BYOK) | `/settings/api-keys` | how many, or none |
| | Secrets | `/settings/secrets` | yours and the organization's |
| | Trace export | `/settings/observability` | how many, or off |
| Developers | Heedpilot API keys | `/settings/developer` | how many, or none |
| | Audit log | `/settings/audit-log` | |

- **Search** (top of the menu) matches labels and the words people use:
  "openai", "2fa", "langfuse", "time zone"… Enter opens the first match.
- **The hints** come from `GET /users/me/settings-summary`, fetched again
  each time you move to another page.
- **Each page** starts with what it is, who it applies to ("Yours alone: used
  for the runs you start, in any space"), and its main action. The
  "AES-256-GCM / Key masked / …" tiles are now one line under the title.

## Profile

Name, public name (how you show in the Gallery) and photo are edited in
place. Email is read-only. Below: your plan (a link), how you sign in, when
you joined.

## Security

- **Signing in.** Password (changing it signs out your other devices) and
  two-factor. A banner at the top lists what to look at: two-factor off, or
  failed sign-ins in the last 30 days.
- **Where you're signed in.** One line per device: browser and system, and
  address. A browser that signed in several times has several sessions (each
  lives a week); they are one line, "N sessions".
  - "Sign out" ends every session of that device.
  - On this device's line, "Sign out the others" keeps this session.
  - "Sign out of all N other sessions" keeps only this one.
  - Sessions from before devices were recorded are one line of their own.
- **Recent sign-ins and security events**, from the audit log.
- **Delete account.** If you own the organization you work in, the page says
  so: hand it over or delete it first; the server refuses otherwise.

## Preferences

- **Time zone.** Daily and weekly digests go out at 9:00, and reports at
  9:05, in it. The app sets it from your browser the first time it sees none.
  The page offers "Use <this browser's zone>" when the two differ. Times in the
  app follow the browser.
- **Appearance:** System, Light or Dark, on this device.

## Audit log

Groups:
- **Security**, shown first: failed sign-ins, password, two-factor, devices
  signed out, provider and Heedpilot keys, secrets;
- Sign-ins;
- Tools;
- Agents (memory, guardrails);
- Prompts;
- Organization;
- Everything.

A section a day, in your time zone. The same event, from the same address and
browser, with the same details, on the same day is one line, "×N", with the
first and last time. Kept 180 days (`prune_audit_logs`).

## How it works

- **Sessions** (`core/redis_client.py`). Each login session (its `sid`)
  stores where it signed in from in its Redis hash: `ua`, `ip`, `at`. They
  expire with the session.
  - `GET /users/me/sessions` lists them: this one first, then by last refresh,
    which is within 15 minutes of last use.
  - `POST /users/me/sessions/sign-out {ids}` ends some, never this one.
  - Ids are digests of the sid; the sid never leaves the server.
- **The client address** (`core/rate_limit.client_ip`) is read through trusted
  proxies only, as the rate limiter does. The audit log and admin log used to
  record the proxy's address.
- **The catalogue** (`utils/audit.KINDS`). Every `record_audit` action has a
  group, label, icon and tone; `tests/test_settings_pg.py` fails if one is
  missing. Newly recorded:
  - sign-ins with two-factor, a backup code, Google or GitHub (and wrong
    two-factor or backup codes, as failed sign-ins);
  - Heedpilot API keys created, rotated or revoked;
  - secrets added, value changed or deleted;
  - a device signed out.
- **`GET /audit-logs`**: `group` (one or more), `tz`, cursor. Each item has
  `label`, `group`, `tone`, `device` ("Chrome on macOS", from
  `utils/user_agent.describe`), `count`, `first_at`, `day`. `meta.groups`
  has the counts. `GET /audit-logs/kinds` gives the catalogue.
- **`GET /users/me/settings-summary`**: one query of counts, plus your
  sessions from Redis.
- **Time zone**: `users.timezone` (migration `st1t2z3o4n5e`), validated as an
  IANA name. `send_email_digests` (hourly) and `send_reports` (hourly at :05)
  send each person's at 9 in their zone: weekly on their Monday, monthly on
  their 1st.

## Tests

- **`tests/test_auth_sessions.py`:**
  - devices listed, this one first;
  - signing out some ends only those, never this one;
  - someone else's sessions aren't yours;
  - "others only" keeps this one;
  - sessions from before devices were recorded.
- **`tests/test_settings_pg.py`:**
  - the catalogue is whole;
  - user agents as people say them;
  - the real address behind a trusted proxy;
  - grouping by day in the viewer's zone, groups, paging, old kinds;
  - the summary (yours, the organization's, a viewer's);
  - IANA names;
  - digests and reports at 9 in each person's zone.
- Mutations of the guards were caught.
- **E2E on the demo account, in the browser:**
  - `/settings` opens Profile;
  - edit the name in place;
  - search "openai";
  - sign out an iPhone session from the desktop, and the phone is signed out;
  - the audit log shows it;
  - change the time zone and back;
  - the phone menu.
- Axe is clean on all 14 pages at 1440 (light, dark) and 390.

## Not yet

- Email or push for a new sign-in.
- Signing out the sessions a browser leaves behind when it signs in again
  (they expire after a week).
- The admin user events log still uses its own labels.
