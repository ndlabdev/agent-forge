<script setup lang="ts">
import type { AgentOut } from '~/types/agent'
import { useOrgMembersQuery } from '~/queries/useOrg'
import { SHARE_LEVELS, ROLE_LABELS } from '~/utils/constants'
import { formatShortDate } from '~/utils/formatters'

// What you may do with this organization's agent, why, and whom to ask for
// more — the server's own answer (GET /agents/{id}: access, access_via…),
// never guessed here (docs/ORG_PLAN.md §7.5).
const props = defineProps<{ agent: AgentOut }>()

const { org } = useOrgRole()
const inThisOrg = computed(() => !!org.value && org.value.id === props.agent.org_id)
const { data: membersData } = useOrgMembersQuery(inThisOrg)

const level = computed(() => SHARE_LEVELS.find(l => l.value === props.agent.access) ?? null)
const next = computed(() => {
  const i = SHARE_LEVELS.findIndex(l => l.value === props.agent.access)
  return i >= 0 && i < SHARE_LEVELS.length - 1 ? SHARE_LEVELS[i + 1] : null
})

const why = computed(() => {
  const a = props.agent
  if (a.access_via === 'role') {
    return `You are ${a.access_role === 'owner' ? 'the owner' : 'an admin'} of ${org.value?.name ?? 'its organization'}: you manage every agent of it.`
  }
  if (a.access_via === 'share') {
    const by = a.shared_by ? ` by ${a.shared_by}` : ''
    const when = a.shared_at ? ` on ${formatShortDate(a.shared_at)}` : ''
    return `Shared with you${by}${when}.`
  }
  return ''
})

// Whom to ask for more: its owner and admins.
const askWhom = computed(() => (membersData.value?.data ?? [])
  .filter(m => m.role === 'owner' || m.role === 'admin')
  .map(m => `${m.name || m.email || 'Member'} (${ROLE_LABELS[m.role]})`))
</script>

<template>
  <div
    v-if="level"
    class="rounded-xl border border-default bg-muted/20 px-4 py-3 text-sm space-y-1.5"
    data-testid="agent-access-banner"
  >
    <div class="flex flex-wrap items-center gap-2">
      <UIcon
        name="i-lucide-key-round"
        class="size-4 text-muted"
      />
      <span class="font-semibold">Your access: {{ level.label }}</span>
      <span class="text-muted">{{ why }}</span>
    </div>
    <p class="text-xs text-muted">
      You can: {{ level.description.charAt(0).toLowerCase() + level.description.slice(1) }}.
    </p>
    <p
      v-if="next"
      class="text-xs text-muted"
    >
      Not yet: {{ next.description.replace(/^Also /, '').charAt(0).toLowerCase() + next.description.replace(/^Also /, '').slice(1) }}.
      <template v-if="askWhom.length">
        To get it, ask {{ askWhom.join(', ') }}.
      </template>
    </p>
  </div>
</template>
