"""Checks the public pages of a running build (docs/LANDING_PLAN.md L5).

    npx nuxt build && PORT=3911 node .output/server/index.mjs &
    python3 scripts/check_public_pages.py --base http://localhost:3911

For every public page, in a real browser (Playwright, Chromium):
  - 7 widths, light and dark: no sideways scroll, no console or page errors,
    no hydration warnings, no Content-Security-Policy violations;
  - axe (WCAG 2.2 AA + best practices), at a phone and a desktop width;
  - SEO: one h1, title ≤ 60 and description ≤ 155 characters, an absolute
    canonical, an og:image that loads, JSON-LD that parses;
  - every internal link answers 200, and every #anchor exists on its page;
  - robots.txt and the sitemap agree with each page's robots meta.
Exits 1 if anything fails. Every wait is bounded.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.async_api import Page, async_playwright

TEMPLATES = [l["slug"] for l in json.loads(
    (Path(__file__).resolve().parents[1] / "app" / "utils" / "gallery-official.json").read_text())]
PAGES = ["/", "/pricing", "/privacy", "/terms", "/templates", *[f"/templates/{s}" for s in TEMPLATES]]
WIDTHS = [320, 375, 390, 768, 1024, 1280, 1440]
AXE = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
TIMEOUT = 30_000

failures: list[str] = []
AXE_SOURCE = ""


def fail(where: str, what: str) -> None:
    failures.append(f"{where}: {what}")
    print(f"  ✗ {where}: {what}")


# Collects CSP violations before any page script runs.
CSP_LISTENER = """
window.__csp = [];
document.addEventListener('securitypolicyviolation', e =>
  window.__csp.push(e.violatedDirective + ' ' + (e.blockedURI || 'inline')));
"""


async def open_page(browser, base: str, path: str, width: int, scheme: str):
    ctx = await browser.new_context(viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce")
    await ctx.add_init_script(CSP_LISTENER)
    page = await ctx.new_page()
    problems: list[str] = []
    page.on("console", lambda m: problems.append(m.text[:160]) if m.type == "error" or "ydrat" in m.text else None)
    page.on("pageerror", lambda e: problems.append(str(e)[:160]))
    await page.goto(base + path, wait_until="networkidle", timeout=TIMEOUT)
    await page.wait_for_timeout(300)
    return ctx, page, problems


async def check_layout(browser, base: str, path: str) -> None:
    for width in WIDTHS:
        for scheme in ("light", "dark"):
            ctx, page, problems = await open_page(browser, base, path, width, scheme)
            where = f"{path} @{width} {scheme}"
            scroll = await page.evaluate("document.documentElement.scrollWidth")
            if scroll > width:
                fail(where, f"scrolls sideways ({scroll}px wide)")
            for p in problems:
                fail(where, f"console: {p}")
            for v in await page.evaluate("window.__csp"):
                fail(where, f"CSP blocked {v}")
            if width in (390, 1440):
                await check_axe(page, where)
            await ctx.close()


async def check_axe(page: Page, where: str) -> None:
    if not AXE_SOURCE:
        fail(where, "axe could not be downloaded")
        return
    # Run through DevTools: the page's own CSP (rightly) blocks a script tag from a CDN.
    await page.evaluate(AXE_SOURCE)
    violations = await page.evaluate(
        "axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa','best-practice']}})"
        ".then(r => r.violations.map(v => v.id + ' ×' + v.nodes.length))"
    )
    for v in violations:
        fail(where, f"axe {v}")


async def check_seo(browser, base: str, path: str, request) -> dict:
    ctx, page, _ = await open_page(browser, base, path, 1280, "light")
    where = f"{path} seo"
    info = await page.evaluate("""() => ({
      h1: document.querySelectorAll('h1').length,
      title: document.title,
      description: document.querySelector('meta[name=description]')?.content || '',
      canonical: document.querySelector('link[rel=canonical]')?.href || '',
      ogImage: document.querySelector('meta[property="og:image"]')?.content || '',
      robots: document.querySelector('meta[name=robots]')?.content || '',
      ld: [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => s.textContent),
      links: [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')),
      ids: [...document.querySelectorAll('[id]')].map(e => e.id)
    })""")
    if info["h1"] != 1:
        fail(where, f"{info['h1']} h1 elements")
    if not 0 < len(info["title"]) <= 60:
        fail(where, f"title is {len(info['title'])} characters")
    if not 50 <= len(info["description"]) <= 155:
        fail(where, f"description is {len(info['description'])} characters")
    if not info["canonical"].startswith("http"):
        fail(where, "no absolute canonical link")
    for block in info["ld"]:
        try:
            json.loads(block)
        except ValueError:
            fail(where, "JSON-LD does not parse")
    if info["ogImage"]:
        # The image's path on this server (the URL itself names the production site)
        res = await request.get(urljoin(base, urlparse(info["ogImage"]).path), timeout=TIMEOUT)
        if res.status != 200 or "image" not in res.headers.get("content-type", ""):
            fail(where, f"og:image {res.status}")
    elif "noindex" not in info["robots"]:
        fail(where, "no og:image")
    await ctx.close()
    return info


async def check_links(base: str, pages: dict[str, dict], request) -> None:
    checked: set[str] = set()
    for path, info in pages.items():
        for href in info["links"]:
            if not href.startswith(("/", "#")) or href.startswith("//"):
                continue
            target = urlparse(urljoin(base + path, href))
            if target.fragment and target.path in pages and target.fragment not in pages[target.path]["ids"]:
                fail(f"{path} link", f"{href}: no #{target.fragment} on {target.path}")
            if target.path in checked:
                continue
            checked.add(target.path)
            res = await request.get(base + target.path, timeout=TIMEOUT, max_redirects=0)
            if res.status != 200:
                fail(f"{path} link", f"{href} answers {res.status}")


async def check_robots(base: str, pages: dict[str, dict], request) -> None:
    sitemap = await (await request.get(base + "/sitemap.xml", timeout=TIMEOUT)).text()
    robots = await (await request.get(base + "/robots.txt", timeout=TIMEOUT)).text()
    # robots.txt rules: "/pricing$" allows that path only; "/templates" allows it and everything under it.
    rules = [line.split(":", 1)[1].strip() for line in robots.splitlines() if line.startswith("Allow:")]

    def is_allowed(path: str) -> bool:
        return any(path == rule[:-1] if rule.endswith("$") else path.startswith(rule) for rule in rules)

    for path, info in pages.items():
        indexed = "noindex" not in info["robots"]
        in_sitemap = f"{path}</loc>" in sitemap
        allowed = is_allowed(path)
        if indexed and not (in_sitemap and allowed):
            fail(f"{path} robots", f"indexable but sitemap={in_sitemap} robots-allow={allowed}")
        if not indexed and in_sitemap:
            fail(f"{path} robots", "noindex but listed in the sitemap")


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:3911")
    base = parser.parse_args().base.rstrip("/")
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        request = p.request
        api = await request.new_context()
        global AXE_SOURCE
        try:
            AXE_SOURCE = await (await api.get(AXE, timeout=TIMEOUT)).text()
        except Exception as e:
            print(f"axe download failed: {str(e)[:80]}")
        pages: dict[str, dict] = {}
        for path in PAGES:
            print(f"{path}")
            pages[path] = await check_seo(browser, base, path, api)
            await check_layout(browser, base, path)
        print("links, robots, sitemap")
        await check_links(base, pages, api)
        await check_robots(base, pages, api)
        await api.dispose()
        await browser.close()
    print(f"\n{len(failures)} problem(s)" if failures else "\nall checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
