<script setup lang="ts">
import { useAIModelsQuery } from '~/queries/useAIModels'
import type { AIModelOut } from '~/types/ai-model'

const { data, isLoading } = useAIModelsQuery()

interface RowVM {
  key: string
  name: string
  cost: number
  badge: string
  color: 'success' | 'info' | 'primary' | 'neutral'
  icon: string
}

// Badge label is derived from credit_cost so the order/copy stays in sync
// with whatever pricing the catalog currently holds — no per-model maintenance.
function badgeFor(cost: number): { label: string, color: RowVM['color'] } {
  if (cost <= 1) return { label: 'Fastest', color: 'success' }
  if (cost <= 3) return { label: 'Balanced', color: 'info' }
  return { label: 'Smartest', color: 'primary' }
}

const rows = computed<RowVM[]>(() => {
  const models = data.value?.data ?? []
  // De-dupe by display_name across providers so the public pricing card
  // shows one row per tier (Haiku 4.5 / Sonnet 4.6 / Opus 4.7 …),
  // keeping the cheapest credit_cost per tier as the canonical row.
  const byCost = new Map<number, AIModelOut>()
  for (const m of models) {
    const existing = byCost.get(m.credit_cost)
    // Prefer Anthropic for the public card (familiar names: Haiku/Sonnet/Opus).
    if (!existing || (m.provider === 'anthropic' && existing.provider !== 'anthropic')) {
      byCost.set(m.credit_cost, m)
    }
  }
  return Array.from(byCost.values())
    .sort((a, b) => a.credit_cost - b.credit_cost)
    .map((m) => {
      const b = badgeFor(m.credit_cost)
      return {
        key: m.model_id,
        name: m.display_name,
        cost: m.credit_cost,
        badge: b.label,
        color: b.color,
        icon: m.icon || 'i-lucide-brain'
      }
    })
})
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
      <template v-if="isLoading">
        <div
          v-for="i in 3"
          :key="i"
          class="flex items-center justify-between px-4 sm:px-5 py-3.5"
        >
          <USkeleton class="h-5 w-32" />
          <USkeleton class="h-5 w-24" />
        </div>
      </template>
      <div
        v-for="model in rows"
        v-else
        :key="model.key"
        class="flex items-center justify-between px-4 sm:px-5 py-3.5"
      >
        <div class="flex items-center gap-3 min-w-0">
          <div class="flex items-center justify-center size-8 rounded-lg bg-muted/60 shrink-0">
            <UIcon
              :name="model.icon"
              class="size-4 text-muted"
            />
          </div>
          <span class="text-sm font-medium truncate">{{ model.name }}</span>
        </div>

        <div class="flex items-center gap-3 shrink-0">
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
