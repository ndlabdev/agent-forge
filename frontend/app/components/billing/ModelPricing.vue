<script setup lang="ts">
const PRICING_MODELS = Object.freeze([
  { name: 'Haiku 4.5', cost: 1, badge: 'Fastest', color: 'success' as const, icon: 'i-lucide-zap' },
  { name: 'Sonnet 4.6', cost: 3, badge: 'Balanced', color: 'info' as const, icon: 'i-lucide-brain' },
  { name: 'Opus 4.6', cost: 15, badge: 'Smartest', color: 'primary' as const, icon: 'i-lucide-sparkles' }
])
</script>

<template>
  <section class="space-y-4">
    <div class="px-1">
      <h2 class="text-sm font-semibold">
        Model Pricing
      </h2>
      <p class="text-xs text-muted mt-0.5">
        Credits consumed per agent run
      </p>
    </div>

    <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
      <div
        v-for="model in PRICING_MODELS"
        :key="model.name"
        class="flex items-center justify-between px-4 sm:px-5 py-3.5"
      >
        <div class="flex items-center gap-3">
          <div class="flex items-center justify-center size-8 rounded-lg bg-muted/60 shrink-0">
            <UIcon
              :name="model.icon"
              class="size-4 text-muted"
            />
          </div>
          <span class="text-sm font-medium">{{ model.name }}</span>
        </div>

        <div class="flex items-center gap-3">
          <UBadge
            :color="model.color"
            variant="subtle"
            size="xs"
            class="hidden sm:inline-flex"
          >
            {{ model.badge }}
          </UBadge>
          <span class="text-sm font-bold tabular-nums">
            {{ model.cost }} <span class="text-xs font-normal text-muted">credit{{ model.cost > 1 ? 's' : '' }}/run</span>
          </span>
        </div>
      </div>
    </div>
  </section>
</template>
