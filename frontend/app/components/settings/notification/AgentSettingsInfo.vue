<template>
  <section class="space-y-3">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Per-Agent Settings
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Fine-tune notification preferences for each agent individually
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default p-5">
      <div class="flex items-start gap-3.5">
        <div class="flex items-center justify-center size-10 rounded-xl bg-muted/50 shrink-0">
          <UIcon
            name="i-lucide-settings-2"
            class="size-5 text-muted"
          />
        </div>
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium">
            Agent-level notification settings
          </p>
          <p class="text-xs text-muted mt-1 leading-relaxed">
            You can configure which events trigger notifications (success, failure, timeout) and which channels to use (in-app, email) for each agent individually. Go to any agent's detail page and open the <strong>Notifications</strong> tab.
          </p>
          <UButton
            to="/agents"
            label="Go to Agents"
            icon="i-lucide-arrow-right"
            variant="soft"
            color="neutral"
            size="xs"
            class="mt-3"
          />
        </div>
      </div>
    </div>
  </section>
</template>
