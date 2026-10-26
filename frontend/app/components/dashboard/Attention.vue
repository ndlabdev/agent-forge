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
    action: { label: 'See failed runs', to: '/runs?status=error' },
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
    action: { label: 'Open MCP servers', to: '/mcp-servers' },
    example: e => ({ text: `${e.name} — ${e.reason === 'needs_sign_in' ? 'sign in again' : 'stopped working'}`, to: `/mcp-servers/${e.id}` })
  }),
  alerts_fired: i => ({
    icon: 'i-lucide-bell-ring', tone: 'warning',
    title: `${s(i.count, 'alert')} fired in the last 24 hours`,
    action: { label: 'See alerts', to: '/alerts' },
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
const DOT = { error: 'bg-error', warning: 'bg-warning', info: 'bg-info' }
const title = computed(() => {
  const n = props.items.length
  return `${n} ${n === 1 ? 'thing needs' : 'things need'} you`
})
</script>

<template>
  <section
    v-if="lines.length"
    class="rounded-xl border border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/40 px-4 sm:px-5 py-4"
    aria-labelledby="dash-attention-title"
    data-testid="dashboard-attention"
  >
    <h2
      id="dash-attention-title"
      class="text-sm font-semibold text-amber-900 dark:text-amber-200"
    >
      {{ title }}
    </h2>
    <ul class="mt-3 space-y-3">
      <li
        v-for="(l, n) in lines"
        :key="l.item.kind"
        :data-kind="l.item.kind"
        class="flex items-start gap-3"
      >
        <span
          class="size-2 rounded-full shrink-0 mt-1.5"
          :class="DOT[l.tone]"
          aria-hidden="true"
        />
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
            <p class="text-sm font-medium text-default">
              {{ l.title }}
            </p>
            <UButton
              size="xs"
              :label="l.action.label"
              :to="l.action.to"
              :variant="n === 0 ? 'solid' : 'outline'"
              :class="n === 0
                ? 'bg-amber-700 hover:bg-amber-800 text-white dark:bg-amber-600 dark:hover:bg-amber-500 dark:text-amber-950'
                : 'ring-amber-700/60 text-amber-900 hover:bg-amber-100 dark:ring-amber-500/60 dark:text-amber-100 dark:hover:bg-amber-900/40'"
            />
          </div>
          <p
            v-if="l.item.examples.length"
            class="mt-1 text-xs text-amber-900 dark:text-amber-200 flex flex-wrap items-center gap-x-1.5 gap-y-1"
          >
            <template
              v-for="(e, k) in l.item.examples"
              :key="`${e.id}-${k}`"
            >
              <span
                v-if="k"
                aria-hidden="true"
              >·</span>
              <NuxtLink
                v-if="l.example(e).to"
                :to="l.example(e).to!"
                class="underline underline-offset-2 wrap-break-word"
              >{{ l.example(e).text }}</NuxtLink>
              <span
                v-else
                class="wrap-break-word"
              >{{ l.example(e).text }}</span>
              <span
                v-if="e.space"
                class="rounded border border-amber-700/40 px-1"
              >{{ e.space }}</span>
            </template>
            <span v-if="l.item.kind !== 'failed_runs' && l.item.kind !== 'kb_documents' && l.item.count > l.item.examples.length">
              · and {{ l.item.count - l.item.examples.length }} more
            </span>
          </p>
        </div>
      </li>
    </ul>
  </section>
</template>
