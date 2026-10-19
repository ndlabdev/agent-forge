<template>
  <LandingVisualFrame label="Ways to use an agent outside the app: a one-line widget for a website, a webhook URL, and an MCP connection for Claude Code or Cursor.">
    <p class="text-xs font-semibold uppercase tracking-wide text-muted">
      On your website
    </p>
    <pre class="overflow-x-auto rounded-lg bg-neutral-900 px-3 py-2.5 text-xs leading-relaxed text-neutral-100"><code>&lt;script src="…/widget/embed.js"
        data-widget-key="…"&gt;&lt;/script&gt;</code></pre>
    <p class="text-xs font-semibold uppercase tracking-wide text-muted">
      From your systems
    </p>
    <pre class="overflow-x-auto rounded-lg bg-neutral-900 px-3 py-2.5 text-xs leading-relaxed text-neutral-100"><code>POST /api/v1/webhooks/…/trigger  {"ticket": 4821}</code></pre>
    <p class="text-xs font-semibold uppercase tracking-wide text-muted">
      In your editor
    </p>
    <div class="flex flex-wrap gap-2">
      <span class="inline-flex items-center gap-1.5 rounded-md border border-default px-2 py-1 text-xs"><UIcon
        name="i-simple-icons-claude"
        class="size-3.5"
      /> Claude Code</span>
      <span class="inline-flex items-center gap-1.5 rounded-md border border-default px-2 py-1 text-xs"><UIcon
        name="i-simple-icons-cursor"
        class="size-3.5"
      /> Cursor</span>
      <span class="inline-flex items-center gap-1.5 rounded-md border border-default px-2 py-1 text-xs"><UIcon
        name="i-simple-icons-visualstudiocode"
        class="size-3.5"
      /> VS Code</span>
    </div>
  </LandingVisualFrame>
</template>
