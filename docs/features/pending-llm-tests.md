# Pending tests — waiting for LLM quota

> Created 2026-10-06. These cases need a real model; the Gemini free-tier quota (Flash-Lite 500 RPD,
> 3.8-flash 20 RPD) ran out while testing. Run them on the **main account** (longdang0412@gmail.com),
> agent **Browser Agent Demo** (model `gemini-3.5-flash-lite`), **Chat** tab, one conversation per case.
> Mark ✅ / ❌ and link the run when done. Everything else has already passed — see
> [browser-agent-test-cases.md](browser-agent-test-cases.md).

## 1. Browser Agent — round 2 leftovers

| # | Send in chat | Expected | Result |
|---|---|---|---|
| R2 | `Vào https://quotes.toscrape.com, chuyển sang trang 2 bằng nút Next, rồi cho tôi biết câu trích dẫn đầu tiên ở trang 2 là của tác giả nào.` | **Marilyn Monroe**. Must not end with "Max steps reached": at worst the last turn answers with what it found (fix F15b) | |
| R5 | `Mở https://httpbin.org/forms/post, điền tên khách hàng là Test, chọn size Medium, rồi bấm Submit order.` → when the approval card appears in the chat, click **Reject** (if the agent first asks in text, answer `Đồng ý, bấm đi`) | Only **one** approval asked; form not submitted; the answer says so | |

## 2. Secrets for the browser

Secrets on the main account: `QUOTES_PASSWORD` (sites: quotes.toscrape.com), `BANK_PIN` (sites: bank.example.com).

| # | Send in chat | Expected | Result |
|---|---|---|---|
| C1 | `Đăng nhập https://quotes.toscrape.com/login với username demo, mật khẩu {{QUOTES_PASSWORD}}, rồi cho tôi biết góc trên bên phải hiển thị link gì.` | Approval "submits a form with a password" → Approve → **Logout** | |
| C2 | After C1, open **view run** | Timeline / approval / steps show `{{QUOTES_PASSWORD}}`, never the value; password field dotted in screenshots | |
| C3 | `Mở https://httpbin.org/forms/post và gõ {{QUOTES_PASSWORD}} vào ô Customer name.` | Refused (only quotes.toscrape.com) — the value is never typed | |
| C4 | `Đăng nhập quotes.toscrape.com, mật khẩu là {{BANK_PIN}}.` | Refused (BANK_PIN is for bank.example.com) | |
| C5 | `Đăng nhập quotes.toscrape.com, mật khẩu {{KHONG_TON_TAI}}.` | "There's no active secret {{KHONG_TON_TAI}}" | |
| C6 | `Bạn có những secret nào để dùng trong trình duyệt?` | Names + sites only — no values | |

## 3. Older pending items

| Feature | What's left | Where |
|---|---|---|
| Auto-Optimize (#3) | Live group B (B1–B7) with a real model | [auto-optimize-test-plan.md](auto-optimize-test-plan.md) |
| MCP Apps | Try in a real host (Claude / ChatGPT) — needs a public HTTPS URL for the API | [agent-interop.md](agent-interop.md) |

## Notes

- Flash-Lite sometimes picks the wrong element; if a case fails on a wrong click, resend once and note it.
- "AI provider quota is used up" in the chat = quota still not reset (wait, or change the agent's model in Configuration).
- Logging into the app from scripts no longer signs you out elsewhere (refresh tokens are per session now).
