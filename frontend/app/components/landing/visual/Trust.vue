<template>
  <LandingVisualFrame label="An agent's settings: personal data hidden from the model, email sending needs approval, and a cost limit per run.">
    <p class="text-xs font-semibold uppercase tracking-wide text-muted">
      Incoming message
    </p>
    <p class="rounded-lg bg-muted/50 px-3 py-2">
      Hi, I'm <span class="rounded bg-amber-500/15 px-1">[email hidden]</span>, my card
      <span class="rounded bg-amber-500/15 px-1">[card hidden]</span> was charged twice.
    </p>
    <p class="flex items-center gap-2 text-xs text-amber-700 dark:text-amber-300">
      <UIcon
        name="i-lucide-eye-off"
        class="size-3.5"
      />
      2 pieces of personal data hidden from the model
    </p>
    <div class="h-px bg-default" />
    <ul class="space-y-2">
      <li class="flex items-center justify-between">
        <span><code class="text-xs">email_send</code></span>
        <span class="inline-flex items-center rounded-md bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">Needs approval</span>
      </li>
      <li class="flex items-center justify-between">
        <span><code class="text-xs">browser</code> · purchases, deletions</span>
        <span class="inline-flex items-center rounded-md bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">Always asks</span>
      </li>
      <li class="flex items-center justify-between">
        <span>Limit per run</span>
        <span class="tabular-nums text-muted">10 steps · $0.50</span>
      </li>
    </ul>
  </LandingVisualFrame>
</template>
