<script setup lang="ts">
import type { AuditGroup, AuditItem } from '~/types/settings'
import { useAuditLogsQuery } from '~/queries/useAuditLogs'

// docs/SETTINGS_PLAN.md S2, Q4: your security log by group (Security first),
// a section a day in your time zone, repeats as one line ×N.
const route = useRoute()
const router = useRouter()

const GROUPS: { id: AuditGroup | 'all', label: string, hint: string }[] = [
  { id: 'security', label: 'Security', hint: 'failed sign-ins, password, two-factor, devices, keys, secrets' },
  { id: 'signin', label: 'Sign-ins', hint: 'when and where you signed in' },
  { id: 'tools', label: 'Tools', hint: 'custom tools and MCP servers: approved, running without asking' },
  { id: 'agents', label: 'Agents', hint: 'memory and guardrails' },
  { id: 'prompts', label: 'Prompts', hint: 'released and deleted' },
  { id: 'org', label: 'Organization', hint: 'handed over or deleted' },
  { id: 'all', label: 'Everything', hint: '' }
]
const group = computed<AuditGroup | 'all'>(() => {
  const g = route.query.group
  return GROUPS.some(x => x.id === g) ? g as AuditGroup | 'all' : 'security'
})
function pick(id: AuditGroup | 'all') {
  router.replace({ query: { ...route.query, group: id === 'security' ? undefined : id } })
}

const q = useAuditLogsQuery(() => group.value === 'all' ? [] : [group.value], 30)
const items = computed(() => q.data.value?.pages.flatMap(p => p.data) ?? [])
const counts = computed(() => q.data.value?.pages[0]?.meta.groups)
function countOf(id: AuditGroup | 'all') {
  if (!counts.value) return null
  return id === 'all' ? q.data.value?.pages[0]?.meta.total ?? null : counts.value[id]
}

function dayLabel(day: string): string {
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  const today = new Date()
  const named = new Date(`${day}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
  if (day === iso(today)) return `Today · ${named}`
  if (day === iso(new Date(today.getTime() - 86_400_000))) return `Yesterday · ${named}`
  return named
}
const days = computed(() => {
  const out: { day: string, label: string, items: AuditItem[] }[] = []
  for (const i of items.value) {
    const last = out[out.length - 1]
    if (last && last.day === i.day) last.items.push(i)
    else out.push({ day: i.day, label: dayLabel(i.day), items: [i] })
  }
  return out
})
const hint = computed(() => GROUPS.find(g => g.id === group.value)?.hint)
</script>

<template>
  <div>
    <SettingsPageHeader
      title="Audit log"
      description="What happened to your account. The same thing from the same device on one day is one line."
      scope="Only you see it; kept for 180 days"
    />

    <div
      role="group"
      aria-label="Groups"
      class="flex flex-wrap gap-1.5 mb-5"
      data-testid="audit-groups"
    >
      <UButton
        v-for="g in GROUPS"
        :key="g.id"
        :aria-pressed="group === g.id"
        size="sm"
        color="neutral"
        :variant="group === g.id ? 'solid' : 'outline'"
        @click="pick(g.id)"
      >
        {{ g.label }}
        <span
          v-if="countOf(g.id) != null"
          class="tabular-nums"
          :class="group === g.id ? 'opacity-80' : 'text-toned'"
        >{{ countOf(g.id)!.toLocaleString() }}</span>
      </UButton>
    </div>
    <p
      v-if="hint"
      class="text-sm text-toned mb-4"
    >
      {{ hint }}
    </p>

    <div
      v-if="q.isLoading.value"
      class="space-y-2"
      aria-busy="true"
    >
      <USkeleton
        v-for="i in 4"
        :key="i"
        class="h-14 rounded-xl"
      />
    </div>
    <UEmpty
      v-else-if="!items.length"
      icon="i-lucide-shield-check"
      :title="group === 'security' ? 'Nothing here' : 'Nothing yet'"
      :description="group === 'security' ? 'No failed sign-ins, password, two-factor, device, key or secret changes.' : 'Events of this kind will show here.'"
    />
    <div
      v-else
      class="space-y-5"
      data-testid="audit-days"
    >
      <section
        v-for="d in days"
        :key="d.day"
        :aria-label="d.label"
        class="space-y-2"
      >
        <h3 class="text-xs font-semibold uppercase tracking-wide text-toned">
          {{ d.label }}
        </h3>
        <ul class="rounded-xl border border-default divide-y divide-default">
          <SettingsAuditRow
            v-for="i in d.items"
            :key="i.id"
            :item="i"
          />
        </ul>
      </section>
      <UButton
        v-if="q.hasNextPage.value"
        color="neutral"
        variant="outline"
        size="sm"
        label="Show older"
        :loading="q.isFetchingNextPage.value"
        @click="q.fetchNextPage()"
      />
    </div>
  </div>
</template>
