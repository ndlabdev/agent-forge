<script setup lang="ts">
import type { NotificationSettingUpdate } from '~/types/notification'
import type { AlertRuleOut } from '~/types/alert'
import {
  useNotificationSettingsQuery,
  useUpdateNotificationSettingsMutation
} from '~/queries/useNotifications'
import { useAgentAlertEventsQuery, useAgentAlertRulesQuery, useUpdateAlertRuleMutation } from '~/queries/useAlerts'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

/** An agent's Alerts tab (docs/AGENTS_UI_PLAN.md §9): when to be told about
 * your runs of it, and how — and the alert rules watching it. */
const props = defineProps<{ agentId: string }>()
const toast = useToast()

const { data, isLoading, isError, error, refetch } = useNotificationSettingsQuery(() => props.agentId)
const update = useUpdateNotificationSettingsMutation(() => props.agentId)
const { data: userData } = useUserQuery()
const user = computed(() => userData.value?.data)

type Field = keyof NotificationSettingUpdate
// What's on screen: the server's, with the changes on their way laid over it,
// so a second click doesn't wait for (or undo) the first.
const pending = reactive(new Map<Field, boolean>())
const value = (f: Field) => pending.get(f) ?? data.value?.data?.[f] ?? false
const saved = ref<'idle' | 'saving' | 'saved'>('idle')

async function set(field: Field, on: boolean) {
  pending.set(field, on)
  saved.value = 'saving'
  try {
    // Only this field: one toggle can't undo another.
    await update.mutateAsync({ [field]: on })
    saved.value = 'saved'
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t save that', description: getErrorMessage(err, ''), color: 'error' })
    saved.value = 'idle'
  } finally {
    if (pending.get(field) === on) pending.delete(field)
  }
}

const EVENTS: { field: Field, label: string, hint?: string }[] = [
  { field: 'on_failure', label: 'Fails' },
  { field: 'on_timeout', label: 'Runs out of time' },
  { field: 'on_success', label: 'Finishes successfully', hint: 'Off unless you turn it on — a busy agent would send many.' }
]

// Push: this browser has to allow it, once.
const push = usePushNotifications()
const pushState = computed(() => {
  if (!push.isSupported.value) return 'unsupported'
  if (push.permission.value === 'denied') return 'blocked'
  return push.isSubscribed.value ? 'on' : 'off'
})
async function allowPush() {
  try {
    if (await push.subscribe()) toast.add({ title: 'Push notifications are on in this browser', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t turn on push notifications', description: getErrorMessage(err, ''), color: 'error' })
  }
}

// Alert rules on this agent (Pro): they watch a number over a time window.
const tierBlocked = computed(() => (user.value?.tier ?? 'free') === 'free')
const rulesQ = useAgentAlertRulesQuery(() => props.agentId, computed(() => !!user.value && !tierBlocked.value))
const eventsQ = useAgentAlertEventsQuery(() => props.agentId, computed(() => !!user.value && !tierBlocked.value))
const rules = computed(() => rulesQ.data.value?.data ?? [])
const events = computed(() => eventsQ.data.value?.data ?? [])
const toggleRule = useUpdateAlertRuleMutation()
async function onToggle(rule: AlertRuleOut) {
  try {
    await toggleRule.mutateAsync({ id: rule.id, data: { is_active: !rule.is_active } })
    toast.add({ title: rule.is_active ? `${rule.name} paused` : `${rule.name} on`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t change it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <div
    class="primary-aa space-y-6 pb-2"
    data-testid="agent-alerts"
  >
    <!-- Run alerts -->
    <section
      class="space-y-4"
      aria-labelledby="alerts-runs-title"
    >
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h3
            id="alerts-runs-title"
            class="text-sm font-semibold"
          >
            Run alerts
          </h3>
          <p class="text-xs text-toned mt-0.5 max-w-2xl">
            Runs of this agent that are yours: the ones you start, and the ones your schedules start. A batch tells you once, when it ends.
          </p>
        </div>
        <p
          role="status"
          class="text-xs text-toned"
          data-testid="alerts-saved"
        >
          {{ saved === 'saving' ? 'Saving…' : saved === 'saved' ? 'Saved' : '' }}
        </p>
      </div>

      <div
        v-if="isLoading"
        class="space-y-2"
        aria-busy="true"
      >
        <USkeleton
          v-for="i in 3"
          :key="i"
          class="h-6 w-56 rounded"
        />
      </div>

      <UAlert
        v-else-if="isError"
        color="error"
        variant="subtle"
        title="Couldn't load your alert settings"
        :description="getErrorMessage(error, '')"
        :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
      />

      <div
        v-else
        class="grid grid-cols-1 md:grid-cols-2 gap-4"
      >
        <fieldset class="rounded-xl border border-default p-4 space-y-3">
          <legend class="px-1 text-xs font-medium text-toned">
            Tell you when a run…
          </legend>
          <UCheckbox
            v-for="e in EVENTS"
            :key="e.field"
            :model-value="value(e.field)"
            :label="e.label"
            :description="e.hint"
            :ui="{ description: 'text-toned' }"
            @update:model-value="set(e.field, !!$event)"
          />
        </fieldset>

        <fieldset class="rounded-xl border border-default p-4 space-y-3">
          <legend class="px-1 text-xs font-medium text-toned">
            How
          </legend>
          <UCheckbox
            :model-value="value('channel_in_app')"
            label="In the app"
            description="The bell at the top of the page."
            :ui="{ description: 'text-toned' }"
            @update:model-value="set('channel_in_app', !!$event)"
          />
          <div class="space-y-1.5">
            <UCheckbox
              :model-value="value('channel_email')"
              label="Email"
              :description="user?.email ? `To ${user.email}.` : undefined"
              :ui="{ description: 'text-toned wrap-break-word' }"
              @update:model-value="set('channel_email', !!$event)"
            />
            <p
              v-if="value('channel_email') && user && !user.email_notifications"
              class="ms-6 text-xs text-warning"
              data-testid="alerts-email-off"
            >
              Emails are off for your account, so none is sent.
              <NuxtLink
                to="/settings/notifications"
                class="underline underline-offset-2"
              >Turn them on</NuxtLink>
            </p>
          </div>
          <div class="space-y-1.5">
            <UCheckbox
              :model-value="value('channel_push')"
              label="Browser push"
              description="A notification from your browser, even when this page is closed."
              :ui="{ description: 'text-toned' }"
              @update:model-value="set('channel_push', !!$event)"
            />
            <div
              v-if="value('channel_push')"
              class="ms-6 text-xs"
              data-testid="alerts-push-state"
            >
              <p
                v-if="pushState === 'unsupported'"
                class="text-warning"
              >
                This browser can't show push notifications.
              </p>
              <p
                v-else-if="pushState === 'blocked'"
                class="text-warning"
              >
                Blocked in this browser — allow notifications for this site in its settings.
              </p>
              <p
                v-else-if="pushState === 'on'"
                class="text-toned"
              >
                On in this browser.
              </p>
              <div
                v-else
                class="flex flex-wrap items-center gap-2"
              >
                <span class="text-warning">Not on in this browser yet.</span>
                <UButton
                  size="xs"
                  variant="outline"
                  label="Allow in this browser"
                  :loading="push.isBusy.value"
                  @click="allowPush"
                />
              </div>
            </div>
          </div>
        </fieldset>
      </div>
    </section>

    <USeparator />

    <!-- Alert rules -->
    <section
      class="space-y-3"
      aria-labelledby="alerts-rules-title"
    >
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3
            id="alerts-rules-title"
            class="text-sm font-semibold"
          >
            Alert rules
          </h3>
          <p class="text-xs text-toned mt-0.5 max-w-2xl">
            Watch a number over time — its error rate, failures in a row, cost per day, how long it takes, how often it runs — and tell you when it crosses a line.
          </p>
        </div>
        <UButton
          v-if="!tierBlocked"
          size="sm"
          icon="i-lucide-plus"
          label="New rule for this agent"
          :to="{ path: '/alerts/new', query: { agent: agentId } }"
        />
      </div>

      <div
        v-if="tierBlocked"
        class="rounded-xl border border-default p-4 text-sm"
      >
        <p class="font-medium">
          Alert rules come with Pro
        </p>
        <p class="text-xs text-toned mt-1">
          The run alerts above work on every plan.
          <NuxtLink
            to="/pricing"
            class="underline underline-offset-2"
          >See plans</NuxtLink>
        </p>
      </div>

      <template v-else>
        <USkeleton
          v-if="rulesQ.isLoading.value"
          class="h-20 rounded-xl"
        />
        <div
          v-else-if="rules.length"
          class="rounded-xl border border-default divide-y divide-default overflow-hidden"
          data-testid="agent-alert-rules"
        >
          <AlertRuleCard
            v-for="rule in rules"
            :key="rule.id"
            :rule="rule"
            in-agent
            @toggle="onToggle(rule)"
          />
        </div>
        <p
          v-else
          class="rounded-xl border border-dashed border-default p-4 text-sm text-toned"
        >
          None on this agent yet. For example: tell you when more than 20% of its runs fail in an hour.
        </p>

        <div
          v-if="events.length"
          class="space-y-2"
        >
          <div class="flex items-center justify-between gap-3">
            <h4 class="text-xs font-medium text-toned">
              Latest alerts
            </h4>
            <NuxtLink
              to="/alerts"
              class="text-xs underline underline-offset-2"
            >All alert rules</NuxtLink>
          </div>
          <ul class="rounded-xl border border-default divide-y divide-default">
            <li
              v-for="e in events"
              :key="e.id"
              class="p-3 text-sm flex flex-wrap gap-x-3 gap-y-1"
            >
              <span class="text-toned shrink-0">{{ formatTimeAgo(e.created_at) }}</span>
              <span class="min-w-0 wrap-break-word">{{ e.message }}</span>
            </li>
          </ul>
        </div>
        <p
          v-else-if="rules.length"
          class="text-xs text-toned"
        >
          None of them has fired yet. <NuxtLink
            to="/alerts"
            class="underline underline-offset-2"
          >All alert rules</NuxtLink>
        </p>
      </template>
    </section>
  </div>
</template>
