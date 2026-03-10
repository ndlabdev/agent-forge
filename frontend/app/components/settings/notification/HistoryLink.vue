<template>
  <section class="space-y-3">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Notification History
      </h2>
      <p class="text-xs text-muted mt-0.5">
        View past notifications and unread alerts
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default overflow-hidden">
      <NuxtLink
        to="/notifications"
        class="group flex items-center gap-3.5 px-5 py-4 transition-colors hover:bg-muted/30"
      >
        <div class="flex items-center justify-center size-10 rounded-xl bg-muted/50 shrink-0">
          <UIcon
            name="i-lucide-bell"
            class="size-5 text-muted"
          />
        </div>
        <div class="flex-1 min-w-0">
          <p class="text-sm font-medium">
            View all notifications
          </p>
          <p class="text-xs text-muted mt-0.5">
            Browse your notification history, mark as read, and manage alerts
          </p>
        </div>
        <UIcon
          name="i-lucide-chevron-right"
          class="size-4 text-muted shrink-0 transition-transform group-hover:translate-x-0.5"
        />
      </NuxtLink>
    </div>
  </section>
</template>
