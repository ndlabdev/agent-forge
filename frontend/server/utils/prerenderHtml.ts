// Touches on a prerendered public page before it is written (nuxt.config
// prerender hook). Pure, so nuxt.config can import it.

/**
 * The page's text is all in its HTML; its JavaScript only wakes up the
 * interactive parts (menu, hero animation, cookie banner). Fetched at high
 * priority, the 150 KB of it competes with the stylesheet for a slow phone's
 * bandwidth and holds back the first paint (docs/LANDING_PLAN.md L5: LCP 2.7 s
 * → see §12). Low priority lets the stylesheet win; the scripts follow.
 */
export function deprioritizeScripts(html: string): string {
  return html
    .replace(/<link rel="modulepreload"(?![^>]*fetchpriority)/g, '<link rel="modulepreload" fetchpriority="low"')
    .replace(/<script type="module"(?![^>]*fetchpriority)/g, '<script type="module" fetchpriority="low"')
}
