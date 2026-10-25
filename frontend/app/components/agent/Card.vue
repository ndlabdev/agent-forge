<script setup lang="ts">
import { SHARE_LEVELS } from '~/utils/constants'
import type { AgentOut } from '~/types/agent'

/** An agent in the list (docs/AGENTS_UI_PLAN.md §3.1): what it runs on, whose
 * it is, how it's been doing — and Run / Chat at hand; more in "⋯". */
const props = defineProps<{ agent: AgentOut, orgName?: string | null }>()
const emit = defineEmits<{ run: [id: string], duplicate: [agent: AgentOut], delete: [agent: AgentOut] }>()

const { modelLabels } = useAIModelMaps()
const manages = computed(() => (props.agent.access ?? 'manage') === 'manage')
const steps = computed(() => props.agent.pipeline?.length ?? 0)
// agent.success_rate is already 0–100 (backend Agent.success_rate).
const rate = computed(() => Math.round(props.agent.success_rate))
const rateColor = computed(() => getSuccessRateColor(rate.value))
const whose = computed(() => {
  if (!props.agent.org_id) return 'Yours'
  const org = props.orgName ?? 'Organization'
  return manages.value ? org : `${org} · shared (${SHARE_LEVELS.find(l => l.value === props.agent.access)?.label ?? 'Use'})`
})
const menu = computed(() => [[
  { label: 'Edit', icon: 'i-lucide-pencil', to: `/agents/${props.agent.id}#config` },
  { label: 'Duplicate', icon: 'i-lucide-copy', onSelect: () => emit('duplicate', props.agent) }
], [
  { label: 'Delete', icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => emit('delete', props.agent) }
]])
</script>

<template>
  <article
    class="group relative flex flex-col rounded-2xl border border-default bg-default transition-colors hover:border-accented focus-within:ring-2 focus-within:ring-primary"
    data-testid="agent-card"
  >
    <div class="p-4 space-y-2 flex-1">
      <div class="flex items-start justify-between gap-3">
        <h3 class="text-sm font-semibold min-w-0">
          <NuxtLink
            :to="`/agents/${agent.id}`"
            class="block truncate after:absolute after:inset-0 after:rounded-2xl focus:outline-none"
          >
            {{ agent.name }}
          </NuxtLink>
        </h3>
        <UBadge
          v-if="agent.recent_failed"
          color="error"
          variant="outline"
          icon="i-lucide-circle-alert"
          class="shrink-0"
        >
          {{ agent.recent_failed }} failed this week
        </UBadge>
      </div>
      <p class="text-xs text-toned">
        <template v-if="steps">
          {{ steps }} steps
        </template>
        <template v-else>
          {{ modelLabels[agent.model_preference] ?? agent.model_preference }}
        </template>
        · {{ whose }}<template v-if="!steps && agent.tools.length">
          · {{ agent.tools.length }} tool{{ agent.tools.length === 1 ? '' : 's' }}
        </template>
      </p>
      <p
        v-if="agent.description"
        class="text-sm text-toned line-clamp-2 wrap-break-word"
      >
        {{ agent.description }}
      </p>
    </div>
    <div class="flex items-center gap-2 px-4 py-2.5 border-t border-default text-xs text-toned">
      <span
        v-if="!agent.total_runs"
        class="truncate"
      >Not run yet</span>
      <span
        v-else
        class="truncate"
      >
        <template v-if="agent.last_run_at">Last run {{ formatTimeAgo(agent.last_run_at) }} · </template>
        <span :class="rateColor">{{ rate }}%</span> of {{ agent.total_runs }} run{{ agent.total_runs === 1 ? '' : 's' }}
      </span>
      <!-- Above the card's link (relative z-10): its own actions. -->
      <div class="relative z-10 ml-auto flex items-center gap-1 shrink-0">
        <UButton
          size="xs"
          color="neutral"
          variant="ghost"
          icon="i-lucide-play"
          label="Run"
          :aria-label="`Run ${agent.name}`"
          @click="emit('run', agent.id)"
        />
        <UButton
          size="xs"
          color="neutral"
          variant="ghost"
          icon="i-lucide-message-square"
          label="Chat"
          :aria-label="`Chat with ${agent.name}`"
          :to="`/agents/${agent.id}#chat`"
        />
        <UDropdownMenu
          v-if="manages"
          :items="menu"
          :content="{ align: 'end' }"
        >
          <UButton
            size="xs"
            color="neutral"
            variant="ghost"
            icon="i-lucide-ellipsis"
            :aria-label="`More for ${agent.name}`"
          />
        </UDropdownMenu>
      </div>
    </div>
  </article>
</template>
