<script setup lang="ts">
import type { AttentionExample, AttentionItem, AttentionKind } from '~/types/dashboard'

/** What is waiting on you, everywhere you work (docs/DASHBOARD_PLAN.md §7.2):
 * each line says what, how many, where, and takes you to fix it. */
const props = defineProps<{ items: AttentionItem[] }>()

const s = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

type Line = {
  icon: string
  tone: 'error' | 'warning' | 'info'
  title: string
  action: { label: string, to: string }
  example: (e: AttentionExample) => { text: string, to?: string }
}

const LINES: Record<AttentionKind, (i: AttentionItem) => Line> = {
  approvals: i => ({
    icon: 'i-lucide-hand', tone: 'warning',
    title: `${s(i.count, 'tool call')} waiting for your approval`,
    action: { label: 'Review', to: '/approvals' },
    example: e => ({ text: e.name })
  }),
  failed_runs: i => ({
    icon: 'i-lucide-circle-x', tone: 'error',
    title: `${s(i.count, 'run')} of yours failed in the last 24 hours${i.agents && i.agents > 1 ? `, on ${i.agents} agents` : ''}`,
    action: { label: 'Failed runs', to: '/runs?status=error' },
    example: e => ({ text: `${e.name} — ${e.count}`, to: `/agents/${e.id}#monitoring` })
  }),
  paused_schedules: i => ({
    icon: 'i-lucide-calendar-x', tone: 'warning',
    title: `${s(i.count, 'schedule')} stopped`,
    action: { label: 'Open', to: i.examples[0] ? `/agents/${i.examples[0].id}#schedules` : '/agents' },
    example: e => ({
      text: `${e.name}: ${e.detail} — ${e.reason === 'failures' ? 'after failing in a row' : 'access to the agent was lost'}`,
      to: `/agents/${e.id}#schedules`
    })
  }),
  kb_documents: i => ({
    icon: 'i-lucide-file-warning', tone: 'warning',
    title: `${s(i.count, 'document')} couldn't be read or got stuck`,
    action: { label: 'Fix', to: i.examples[0] ? `/knowledge-bases/${i.examples[0].id}` : '/knowledge-bases' },
    example: e => ({ text: `${e.name} — ${e.count}`, to: `/knowledge-bases/${e.id}` })
  }),
  mcp_servers: i => ({
    icon: 'i-lucide-plug-zap', tone: 'error',
    title: `${s(i.count, 'MCP server')} ${i.count === 1 ? 'needs' : 'need'} a look — agents using ${i.count === 1 ? 'its' : 'their'} tools get errors`,
    action: { label: 'MCP servers', to: '/mcp-servers' },
    example: e => ({ text: `${e.name} — ${e.reason === 'needs_sign_in' ? 'sign in again' : 'stopped working'}`, to: `/mcp-servers/${e.id}` })
  }),
  alerts_fired: i => ({
    icon: 'i-lucide-bell-ring', tone: 'warning',
    title: `${s(i.count, 'alert')} fired in the last 24 hours`,
    action: { label: 'Alerts', to: '/alerts' },
    example: e => ({ text: e.name })
  }),
  webhook_callbacks: i => ({
    icon: 'i-lucide-webhook', tone: 'warning',
    title: `${s(i.count, 'webhook callback')} paused — answers aren't being sent`,
    action: { label: 'Open', to: i.examples[0] ? `/agents/${i.examples[0].id}#webhooks` : '/agents' },
    example: e => ({ text: e.name, to: `/agents/${e.id}#webhooks` })
  }),
  low_credits: i => ({
    icon: 'i-lucide-coins', tone: 'warning',
    title: `Credits running low (under ${i.threshold})`,
    action: { label: 'Add credits', to: '/settings/billing' },
    example: e => ({ text: `${e.name}: ${formatNumber(e.count ?? 0)} left` })
  })
}

const lines = computed(() => props.items.map(i => ({ item: i, ...LINES[i.kind](i) })))
const TONE = { error: 'text-error', warning: 'text-warning', info: 'text-info' }
</script>

<template>
  <section
    class="rounded-xl border border-default"
    aria-labelledby="dash-attention-title"
    data-testid="dashboard-attention"
  >
    <h2
      id="dash-attention-title"
      class="px-4 sm:px-5 pt-4 text-sm font-semibold"
    >
      Needs your attention
    </h2>
    <p
      v-if="!lines.length"
      class="px-4 sm:px-5 pt-1 pb-4 text-sm text-toned flex items-center gap-2"
    >
      <UIcon
        name="i-lucide-circle-check"
        class="size-4 text-success shrink-0"
      />
      Nothing needs you right now.
    </p>
    <ul
      v-else
      class="divide-y divide-default mt-2"
    >
      <li
        v-for="l in lines"
        :key="l.item.kind"
        class="px-4 sm:px-5 py-3 flex flex-wrap items-start gap-x-3 gap-y-2"
        :data-kind="l.item.kind"
      >
        <UIcon
          :name="l.icon"
          class="size-5 shrink-0 mt-0.5"
          :class="TONE[l.tone]"
        />
        <div class="flex-1 min-w-48">
          <p class="text-sm font-medium">
            {{ l.title }}
          </p>
          <ul
            v-if="l.item.examples.length"
            class="mt-1 space-y-0.5"
          >
            <li
              v-for="(e, n) in l.item.examples"
              :key="`${e.id}-${n}`"
              class="text-xs text-toned flex flex-wrap items-center gap-1.5"
            >
              <NuxtLink
                v-if="l.example(e).to"
                :to="l.example(e).to!"
                class="underline underline-offset-2 wrap-break-word min-w-0"
              >{{ l.example(e).text }}</NuxtLink>
              <span
                v-else
                class="wrap-break-word min-w-0"
              >{{ l.example(e).text }}</span>
              <UBadge
                v-if="e.space"
                color="neutral"
                variant="outline"
                size="sm"
                :label="e.space"
              />
            </li>
            <li
              v-if="l.item.kind !== 'failed_runs' && l.item.kind !== 'kb_documents' && l.item.count > l.item.examples.length"
              class="text-xs text-toned"
            >
              and {{ l.item.count - l.item.examples.length }} more
            </li>
          </ul>
        </div>
        <UButton
          size="xs"
          color="neutral"
          variant="outline"
          :label="l.action.label"
          :to="l.action.to"
          class="shrink-0"
        />
      </li>
    </ul>
  </section>
</template>
