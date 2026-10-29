"""Link-preview images (1200×630) for the public pages → public/og/*.png.

Drawn from HTML in a headless browser, in the landing page's look, so they
need no designer and can be redrawn when the copy changes
(docs/LANDING_PLAN.md §5, L4). Run from frontend/ after changing the text:

    python3 scripts/make_og_images.py

Needs Playwright for Python with Chromium (`pip install playwright &&
playwright install chromium`).
"""

from __future__ import annotations

import asyncio
import base64
import html
import json
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "og"
BRAND = "Heedpilot"
LIMITS = json.loads((ROOT / "app" / "utils" / "plan-limits.json").read_text())

PRIMARY = "#155dfc"  # blue-600, the marketing pages' primary
ICONS = {
    "bot": '<g fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="2"><path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2m16 0h2m-7-1v2m-6-2v2"/></g>',
    "shield": '<g fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="2"><path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12l2 2l4-4"/></g>',
    "check": '<path fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20 6L9 17l-5-5"/>',
}


def icon(name: str, size: int, color: str) -> str:
    return f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" style="color:{color}">{ICONS[name]}</svg>'


def approval_card() -> str:
    steps = "".join(
        f'<div class="step">{icon("check", 22, "#10b981")}<span><code>{tool}</code>{html.escape(text)}</span></div>'
        for tool, text in [("http_request", "Looked up order #4821"), ("search_knowledge", "Found the refund policy")]
    )
    return f"""
    <div class="card">
      <div class="bar"><i style="background:#f87171"></i><i style="background:#fbbf24"></i><i style="background:#34d399"></i>
        <span>Support triage · run #1294</span><b>Awaiting approval</b></div>
      <div class="body">{steps}
        <div class="ask">{icon("shield", 24, "#d97706")}<div><strong>Wants to send an email to the customer</strong>
          <div class="btns"><span class="ok">Approve</span><span class="no">Reject</span></div></div></div>
      </div>
    </div>"""


def price_cards() -> str:
    plans = [("Free", "$0", f"{LIMITS['free']['credits']} credits to start"),
             ("Pro", f"${LIMITS['pro']['price']}", f"{LIMITS['pro']['credits']:,} credits / month"),
             ("Business", f"${LIMITS['business']['price']}", f"{LIMITS['business']['credits']:,} credits / month")]
    cards = "".join(
        f'<div class="plan{" hi" if name == "Pro" else ""}"><div class="pn">{name}</div>'
        f'<div class="pp">{price}<small>{"" if name == "Free" else "/mo"}</small></div><div class="pc">{credits}</div></div>'
        for name, price, credits in plans
    )
    return f'<div class="plans">{cards}</div>'


PAGES = {
    "home": {
        "eyebrow": "Human approval built in",
        "title": "Put AI agents to work — and stay in control",
        "lead": "They do the recurring work, ask before anything risky, and tell you when something breaks.",
        "visual": approval_card,
    },
    "pricing": {
        "eyebrow": "Pricing",
        "title": "Start free. Upgrade when it goes to work.",
        "lead": f"{LIMITS['free']['credits']} free credits, no card. Every model on Pro.",
        "visual": price_cards,
    },
}

# Embedded: a page made with set_content can't load file:// URLs.
FONT = "data:font/woff2;base64," + base64.b64encode(
    (ROOT / "node_modules" / "@fontsource-variable" / "quicksand" / "files" / "quicksand-latin-wght-normal.woff2").read_bytes()
).decode()

CSS = f"""
@font-face {{ font-family: 'Quicksand Variable'; font-weight: 300 700; src: url({FONT}) format('woff2-variations'); }}
* {{ box-sizing: border-box; margin: 0; }}
body {{ width: 1200px; height: 630px; overflow: hidden; font-family: 'Quicksand Variable', system-ui, sans-serif;
  color: #0f172b; background: #fff; position: relative; }}
.bg {{ position: absolute; inset: 0; background:
  radial-gradient(55% 60% at 85% 0%, rgba(21,93,252,.22), transparent 70%),
  linear-gradient(to right, #e2e8f0 1px, transparent 1px) 0 0 / 48px 48px,
  linear-gradient(to bottom, #e2e8f0 1px, transparent 1px) 0 0 / 48px 48px;
  -webkit-mask-image: radial-gradient(120% 100% at 50% 0%, #000 55%, transparent); opacity: .9; }}
.wrap {{ position: relative; display: grid; grid-template-columns: 1.1fr 1fr; gap: 48px; align-items: center; height: 100%; padding: 64px 72px; }}
.logo {{ display: flex; align-items: center; gap: 14px; font-weight: 800; font-size: 34px; letter-spacing: -.02em; }}
.logo .mark {{ width: 56px; height: 56px; border-radius: 14px; background: {PRIMARY}; display: grid; place-items: center; color: #fff; }}
.eyebrow {{ margin-top: 44px; display: inline-flex; align-items: center; gap: 8px; padding: 6px 14px; border: 1px solid #cad5e2;
  border-radius: 999px; font-size: 20px; color: #45556c; background: #fff; }}
h1 {{ margin-top: 20px; font-size: 62px; line-height: 1.04; letter-spacing: -.035em; font-weight: 800; }}
.lead {{ margin-top: 22px; font-size: 26px; line-height: 1.35; color: #45556c; }}
.card {{ border: 1px solid #e2e8f0; border-radius: 22px; background: rgba(255,255,255,.95); box-shadow: 0 30px 60px -20px rgba(21,93,252,.28); }}
.bar {{ display: flex; align-items: center; gap: 8px; padding: 16px 20px; border-bottom: 1px solid #e2e8f0; font-size: 17px; color: #62748e; }}
.bar i {{ width: 12px; height: 12px; border-radius: 99px; }}
.bar span {{ margin-left: 8px; }}
.bar b {{ margin-left: auto; font-weight: 600; font-size: 15px; color: #92400e; background: #fef3c7; padding: 4px 10px; border-radius: 8px; }}
.body {{ padding: 20px; display: grid; gap: 12px; }}
.step {{ display: flex; gap: 12px; align-items: center; padding: 12px 14px; border-radius: 12px; background: #f1f5f9; font-size: 19px; }}
.step code {{ display: block; font-size: 14px; color: #62748e; font-family: ui-monospace, Menlo, monospace; }}
.ask {{ display: flex; gap: 12px; padding: 16px; border-radius: 14px; border: 1.5px solid rgba(245,158,11,.55); background: rgba(245,158,11,.1); font-size: 19px; }}
.btns {{ display: flex; gap: 10px; margin-top: 12px; }}
.btns span {{ padding: 7px 18px; border-radius: 9px; font-size: 16px; font-weight: 600; }}
.ok {{ background: {PRIMARY}; color: #fff; }} .no {{ border: 1px solid #cad5e2; color: #314158; }}
.plans {{ display: grid; gap: 14px; }}
.plan {{ border: 1px solid #e2e8f0; border-radius: 18px; background: rgba(255,255,255,.95); padding: 18px 24px;
  display: grid; grid-template-columns: 1fr auto; align-items: baseline; }}
.plan.hi {{ border: 2px solid {PRIMARY}; box-shadow: 0 24px 50px -20px rgba(21,93,252,.35); }}
.pn {{ font-size: 24px; font-weight: 700; }} .pp {{ font-size: 40px; font-weight: 800; letter-spacing: -.03em; }}
.pp small {{ font-size: 18px; font-weight: 500; color: #62748e; }}
.pc {{ grid-column: 1 / -1; font-size: 18px; color: #45556c; margin-top: 2px; }}
"""


def page_html(page: dict) -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
    <div class="bg"></div>
    <div class="wrap"><div>
      <div class="logo"><span class="mark">{icon("bot", 34, "#fff")}</span>{BRAND}</div>
      <div class="eyebrow">{icon("shield", 20, PRIMARY)}{html.escape(page["eyebrow"])}</div>
      <h1>{html.escape(page["title"])}</h1>
      <p class="lead">{html.escape(page["lead"])}</p>
    </div><div>{page["visual"]()}</div></div>
    </body></html>"""


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1200, "height": 630})
        for name, spec in PAGES.items():
            await page.set_content(page_html(spec), wait_until="load", timeout=15000)
            await page.evaluate("document.fonts.ready")
            await page.screenshot(path=str(OUT / f"{name}.png"), timeout=15000)
            print("wrote", OUT / f"{name}.png")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
