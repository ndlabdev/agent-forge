<script setup lang="ts">
import type { SettingsSummary } from '~/types/settings'

/** The Settings menu (docs/SETTINGS_PLAN.md, direction A): groups, a search,
 * and next to each item what it is now ("2FA off", "3", "none"). Beside the
 * page from lg up; on a phone it is /settings itself, as a list. */
const props = defineProps<{
  summary?: SettingsSummary
  list?: boolean
}>()

interface Item {
  to: string
  label: string
  icon: string
  /** Other words people look for it by. */
  words: string
  hint?: string
  warn?: boolean
}

const search = ref('')
const route = useRoute()

const groups = computed(() => {
  const s = props.summary
  const n = (count: number | undefined, none = 'none') => count == null ? undefined : count ? String(count) : none
  const out: { title: string, items: Item[] }[] = [
    {
      title: 'You',
      items: [
        { to: '/settings/profile', label: 'Profile', icon: 'i-lucide-user', words: 'name avatar photo public name email' },
        {
          to: '/settings/security',
          label: 'Security',
          icon: 'i-lucide-shield',
          words: 'password two-factor 2fa totp sessions devices signed in sign out delete account',
          hint: s ? (s.failed_sign_ins_30d ? `${s.failed_sign_ins_30d} failed` : s.has_password && !s.two_factor ? '2FA off' : undefined) : undefined,
          warn: !!s && (s.failed_sign_ins_30d > 0 || (s.has_password && !s.two_factor))
        },
        {
          to: '/settings/notifications',
          label: 'Notifications',
          icon: 'i-lucide-bell',
          words: 'email digest report push in the app',
          hint: s ? (s.email_notifications ? 'email on' : 'email off') : undefined
        },
        { to: '/settings/preferences', label: 'Preferences', icon: 'i-lucide-sliders-horizontal', words: 'time zone timezone theme dark light', hint: s?.timezone?.split('/').pop()?.replaceAll('_', ' ') }
      ]
    },
    {
      title: 'Billing',
      items: [
        { to: '/settings/billing', label: 'Plan & credits', icon: 'i-lucide-credit-card', words: 'plan subscription credits buy invoice transactions pricing upgrade', hint: s ? s.credits.toLocaleString() : undefined },
        { to: '/settings/usage-alerts', label: 'Usage alerts', icon: 'i-lucide-bell-ring', words: 'low credits budget limit', hint: s ? (s.low_credit != null ? `below ${s.low_credit}` : 'off') : undefined }
      ]
    },
    {
      title: s?.org?.name ?? 'Organization',
      items: [
        { to: '/settings/organization', label: s?.org ? 'Members & invitations' : 'Organization', icon: 'i-lucide-building-2', words: 'team members invite roles organization owner', hint: s?.org ? String(s.org.members) : undefined },
        ...(s?.org ? [{ to: '/settings/organization-usage', label: 'Usage', icon: 'i-lucide-chart-column', words: 'spending credits by person by agent' }] : [])
      ]
    },
    {
      title: 'What agents use',
      items: [
        { to: '/settings/api-keys', label: 'Model provider keys', icon: 'i-lucide-key-round', words: 'byok openai anthropic google gemini api keys own key', hint: n(s?.provider_keys) },
        { to: '/settings/secrets', label: 'Secrets', icon: 'i-lucide-lock-keyhole', words: 'passwords tokens environment variables', hint: s ? n(s.secrets + s.org_secrets) : undefined },
        { to: '/settings/observability', label: 'Trace export', icon: 'i-lucide-activity', words: 'observability opentelemetry otel langfuse langsmith grafana honeycomb traces', hint: n(s?.trace_exports, 'off') }
      ]
    },
    {
      title: 'Developers',
      items: [
        { to: '/settings/developer', label: 'Heedpilot API keys', icon: 'i-lucide-terminal', words: 'platform api keys rest programmatic access', hint: n(s?.platform_keys) },
        { to: '/settings/audit-log', label: 'Audit log', icon: 'i-lucide-scroll-text', words: 'security events history log sign-ins' }
      ]
    }
  ]
  return out
})

const shown = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return groups.value
  return groups.value
    .map(g => ({ ...g, items: g.items.filter(i => `${i.label} ${i.words} ${g.title}`.toLowerCase().includes(q)) }))
    .filter(g => g.items.length)
})

function first() {
  const item = shown.value[0]?.items[0]
  if (item) {
    search.value = ''
    navigateTo(item.to)
  }
}

function here(to: string) {
  return route.path === to || route.path.startsWith(`${to}/`)
}
</script>

<template>
  <nav
    aria-label="Settings"
    class="flex flex-col gap-1"
    data-testid="settings-nav"
  >
    <UInput
      v-model="search"
      icon="i-lucide-search"
      placeholder="Search settings"
      aria-label="Search settings"
      :size="list ? 'lg' : 'md'"
      class="mb-2"
      @keydown.enter.prevent="first"
    />
    <p
      v-if="!shown.length"
      class="px-2 py-3 text-sm text-toned"
    >
      Nothing called that. Try "password", "OpenAI" or "time zone".
    </p>
    <div
      v-for="g in shown"
      :key="g.title"
      :class="list ? 'mb-3' : 'mb-2'"
    >
      <p class="px-2 pb-1 text-xs font-semibold uppercase tracking-wide text-toned truncate">
        {{ g.title }}
      </p>
      <ul :class="list ? 'rounded-xl border border-default bg-default divide-y divide-default overflow-hidden' : 'space-y-0.5'">
        <li
          v-for="item in g.items"
          :key="item.to"
        >
          <NuxtLink
            :to="item.to"
            :aria-current="here(item.to) ? 'page' : undefined"
            class="flex items-center gap-2.5 text-sm"
            :class="[
              list ? 'min-h-12 px-4' : 'rounded-lg px-2 py-1.5',
              here(item.to) ? 'bg-elevated font-semibold text-highlighted' : list ? 'hover:bg-elevated/60' : 'text-default hover:bg-elevated/60'
            ]"
          >
            <UIcon
              :name="item.icon"
              class="size-4 shrink-0 text-toned"
            />
            <span class="flex-1 min-w-0 truncate">{{ item.label }}</span>
            <SettingsPill
              v-if="item.hint && item.warn"
              tone="warning"
            >
              {{ item.hint }}
            </SettingsPill>
            <span
              v-else-if="item.hint"
              class="shrink-0 text-xs tabular-nums text-toned font-normal"
            >{{ item.hint }}</span>
            <UIcon
              v-if="list"
              name="i-lucide-chevron-right"
              class="size-4 shrink-0 text-toned"
            />
          </NuxtLink>
        </li>
      </ul>
    </div>
  </nav>
</template>
