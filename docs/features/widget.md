# Widget

An agent's widget puts a chat with the agent on any website with one `<script>` tag: a button, and a chat page in an iframe. Visitors don't sign in. For example: a support agent behind a "Talk to us" button, a knowledge-base Q&A agent on a docs site, a product-advice agent in a shop.

Plan and history: [`WIDGET_PLAN.md`](../WIDGET_PLAN.md) · test cases: [`widget-test-cases.md`](widget-test-cases.md). Pro and Business plans.

Code:
- `core/widgets.py`: what a visitor may do, the caps, conversations, the cached look, the stream filter;
- `api/v1/widgets.py`: management (signed in) and the public endpoints;
- `static/widget-embed.js` (the script on the owner's site) and `static/widget-embed.html` (the chat page).

## 1. One widget per agent and person

`agent_widgets` holds one row per (agent, person). The widget runs as that person: every message is a run of theirs, paid by the pool their runs use (the organization's for its agents).

- A Free plan can't make or turn on a widget, and a widget made before answers no one (`PLAN_REQUIRED`).
- The widget answers only while its owner may still use the agent (`can_use_agent`). Leaving an organization turns the member's widgets on its agents off (`agent_access.stop_for_org_exit`).
- An agent with an approval step doesn't answer visitors (`NOT_FOR_VISITORS`): no one would be there to approve.

## 2. The key, the script, the page

The widget key is public: it is in the page's source. Nothing trusts it alone.

```html
<script src="https://<app>/api/v1/widget/embed.js" data-widget-key="…"></script>
```

- `embed.js` asks for the widget's public look (`GET /widget/{key}/config`). It shows a button only for an active widget, on the side set by `position` (`data-position="left"` still wins). The chat page loads on the first open, not on every page view.
- Escape closes the chat, from the page or from inside the chat (`postMessage`, checked against the chat's origin and window).
- **Framing:** the chat page sends `Content-Security-Policy: frame-ancestors` built from the widget's domains (and their subdomains, over https), plus this app for the tab's preview. With no domain set, any site may show it.
- **Who may send:** messages, ratings and the stream answer only the chat page itself (its `Origin` is this server). A script on another site is refused (`NOT_FROM_WIDGET`). A script outside a browser can always send, since the key is public: the daily caps are what bound the cost.

### The cached look

`GET /config` runs on every page view of the owner's site. The look (agent name, settings, framing domains) is cached in Redis for 5 minutes. It is dropped at once when:
- the widget is saved, re-keyed, deleted, or turned off by an organization exit;
- the agent is renamed or deleted.

A key that doesn't exist is remembered for a minute. If Redis is down, the database answers. The response carries `Cache-Control: public, max-age=60`. Limit: 120 a minute per IP.

## 3. A visitor

A visitor is a browser. On its first visit, the chat page makes a random token (32 bytes) and keeps it in `localStorage`. Whoever holds the token holds the conversation; nothing else identifies the visitor.

- The server keeps only the token's SHA-256 (`widget_visitors`), made on the first message. Page views write nothing.
- The token goes in the `X-Widget-Visitor` header, and in the stream's `Sec-WebSocket-Protocol` (`visitor.<token>`, echoed). It is never in a URL.
- Visitors silent for 90 days are pruned nightly (`prune_widget_records`). Their conversations stay for the owner.

### Conversations

- Each message is a turn of the visitor's conversation: a chat session of the owner's with `origin = "widget"`, sent through the chat path (`_send_message_core`). The history goes to the agent like any chat.
- A conversation ends after 50 turns, or a day of silence. The next message starts another, and the old one stays for the owner.
- A reload shows the conversation again (`GET /widget/{key}/conversation`, no-store): the visitor's messages and the answers. A failed answer is marked `failed` and shown in the widget's language. An unfinished one is streamed on.
- The visitor is told the site owner may read the conversation.

## 4. What a visitor's run may do

- **Tools:** the read-only tools only (`tools/dry_run.READ_ONLY_TOOLS`, without `code_execute`), plus the action tools the owner turns on in the tab. These are removed from the run, not faked, so the agent never says it did what it didn't.
- Never a tool that waits for an approval, never delegation to the owner's other agents. Runs a visitor's run starts inherit the `widget` origin and get the read-only tools only.
- A visitor is no one the owner's memory knows: no memory about people.
- **The stream** (`/widget/{key}/ws/{run_id}`) shows only a run of the conversation of the token it carries, and only:
  - the answer's text;
  - how it ended: the answer, or a neutral "couldn't answer".
- The stream never carries tool calls, tool results, steps, or the owner's errors (credits, plan, model). It replays what was sent before it connected, and ends at the longest a run may take. 30 streams a minute per IP.

## 5. Caps

All in one transaction, under the lock run creation takes on the owner:

| Cap | Default | Refusal |
| --- | --- | --- |
| Messages a day, all visitors (UTC days), counted in `widget_usage` | 500, set in the tab (1–100,000) | 429 `WIDGET_DAILY_LIMIT` |
| Messages a day, one visitor | 50 | 429 `VISITOR_DAILY_LIMIT` |
| Widget runs at once | half of the owner's runs at once (Pro: 5 of 10) | 429 `WIDGET_BUSY` |
| Per IP per widget / per owner | 10 / 120 a minute | 429 |

- A refused run (credits, the owner's runs at once…) rolls back the counts and the message. The visitor sees `WIDGET_UNAVAILABLE` (503), never why.
- The owner is told once at 80% and once at 100% of the day's cap.

## 6. What the widget shows

Settings (`config`):
- `title`, `primary_color`, `welcome_message`, `placeholder_text`;
- `position` (`bottom-right` / `bottom-left`);
- `logo_url` (https only; loaded without a referrer);
- `starters` (up to 4 questions, shown until the first message);
- `language` (`en` / `vi`: what the widget itself says, including refusals by their code; the agent answers in the visitor's language);
- `show_sources` (off by default).

Display:
- **Markdown:** answers are rendered by a small renderer that escapes everything first, and only makes:
  - bold, italic, code, code blocks and lists;
  - https links, which open in a new tab with `noopener noreferrer nofollow`.

  Markup in an answer shows as text.
- **Sources** (when on): the titles of the knowledge an answer used, and a web page's https link. Never the text, nor where it is kept.
- **Ratings:** a visitor can give 👍 / 👎 on a finished answer of their own conversation (`POST /widget/{key}/rate`). It is kept in `runs.visitor_rating`, apart from the owner's rating. The owner sees it on the transcript. **Auto-Optimize never learns from it**, only from the owner's own ratings: a stranger could otherwise steer the owner's prompt.

## 7. The Widget tab

- Counts: messages today against the cap, conversations, visitors (90 days).
- **What visitors can do:** which action tools to allow; messages a day.
- **Preview:** the chat as visitors see it. Its messages are a real conversation, counted like a visitor's.
- **Conversations:** latest first. Each one is read and deleted like any chat (`/chat/sessions/{id}`), and the owner can rate its answers. The owner's own chat list doesn't show them.
- Embed code (an absolute URL), the look, the domains.

## 8. API

| Method | Path | |
| --- | --- | --- |
| GET / POST / PATCH / DELETE | `/agents/{id}/widget` | the widget; `visitor_tools`, `daily_limit`, `config`, `allowed_domains`, `is_active` |
| POST | `/agents/{id}/widget/regenerate-key` | a new key (the old one stops at once) |
| GET | `/agents/{id}/widget/conversations` | visitors' conversations (`before`, `limit`) |
| GET | `/widget/{key}/config` | the public look (CORS) |
| GET | `/widget/embed.js`, `/widget/embed/{key}` | the script, the chat page |
| POST | `/widget/{key}/chat` | a message (`X-Widget-Visitor`) |
| GET | `/widget/{key}/conversation` | the visitor's conversation |
| POST | `/widget/{key}/rate` | 👍 / 👎 on an answer |
| WS | `/widget/{key}/ws/{run_id}` | an answer, live |
