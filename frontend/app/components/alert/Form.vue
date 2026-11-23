<script setup lang="ts">
import type { AlertPreviewRequest, AlertRuleCreate, AlertRuleOut, AlertRuleUpdate, RemindMinutes } from '~/types/alert'
import { useAlertPreviewQuery } from '~/queries/useAlerts'
import { useUserQuery } from '~/queries/useUser'
import { ALERT_KINDS, REMIND_OPTIONS, WINDOW_OPTIONS, kindOf, ruleSentence, shortDate } from '~/utils/alerts'

/** A rule as a sentence to fill in (docs/ALERTS_PLAN.md, the shared form):
 * what to watch for, on which agent, how to be told — and beside it, what
 * the rule would have done on the last 30 days. Editing, what it watches and
 * on which agent stay. */
const props = defineProps<{
  initial?: Partial<AlertRuleOut>
  loading?: boolean
  isEdit?: boolean
  submitLabel?: string
}>()

const emit = defineEmits<{ submit: [data: AlertRuleCreate | AlertRuleUpdate] }>()

const { data: me } = useUserQuery()
const space = computed(() => me.value?.data?.active_org_id ?? 'personal')

const startKind = props.initial?.metric ? kindOf(props.initial as AlertRuleOut) : ALERT_KINDS[0]!
const form = reactive({
  kind: startKind.id,
  agent_id: props.initial?.agent_id ?? '',
  agent_name: props.initial?.agent_name ?? null as string | null,
  metric: props.initial?.metric ?? startKind.metric,
  operator: props.initial?.operator ?? startKind.operator,
  threshold: props.initial?.threshold ?? startKind.threshold,
  window_minutes: props.initial?.window_minutes ?? startKind.window,
  min_runs: props.initial?.min_runs ?? 5,
  remind_minutes: (props.initial?.remind_minutes ?? 1440) as RemindMinutes,
  notify_resolved: props.initial?.notify_resolved ?? true,
  channel_in_app: props.initial?.channel_in_app ?? true,
  channel_email: props.initial?.channel_email ?? false,
  name: props.initial?.name ?? ''
})
const nameTouched = ref(!!props.initial?.name)

function pickKind(id: string) {
  if (props.isEdit) return
  const k = ALERT_KINDS.find(x => x.id === id)!
  Object.assign(form, { kind: k.id, metric: k.metric, operator: k.operator, threshold: k.threshold, window_minutes: k.window })
}

const needsAgent = computed(() => form.kind === 'quiet')
// Seconds on the form, milliseconds in the rule.
const slowSeconds = computed({
  get: () => Math.round(form.threshold / 100) / 10,
  set: (v: number) => { form.threshold = Math.max(1, Math.round((v || 0) * 1000)) }
})
const sentence = computed(() => ruleSentence({ ...form, agent_id: form.agent_id || null, agent_name: form.agent_name }))
watch(sentence, (s) => {
  if (!nameTouched.value) form.name = s.slice(0, 200)
}, { immediate: true })

const valid = computed(() => form.threshold > 0 && (!needsAgent.value || !!form.agent_id)
  && form.name.trim().length >= 2 && (form.channel_in_app || form.channel_email))

// The preview follows the sentence, a moment after it stops changing.
const spec = computed<AlertPreviewRequest | null>(() => form.threshold > 0 && (!needsAgent.value || form.agent_id)
  ? { agent_id: form.agent_id || null, metric: form.metric, operator: form.operator, threshold: form.threshold,
      window_minutes: form.window_minutes, min_runs: form.min_runs }
  : null)
const specDebounced = refDebounced(spec, 500)
const preview = useAlertPreviewQuery(specDebounced)
const p = computed(() => preview.data.value?.data)
// Numbers of an earlier sentence are shown dimmed until the new ones come.
const stale = computed(() => preview.isFetching.value || JSON.stringify(spec.value) !== JSON.stringify(specDebounced.value))

function onSubmit() {
  if (!valid.value) return
  const common = {
    name: form.name.trim(), operator: form.operator, threshold: form.threshold, window_minutes: form.window_minutes,
    min_runs: form.min_runs, remind_minutes: form.remind_minutes, notify_resolved: form.notify_resolved,
    channel_in_app: form.channel_in_app, channel_email: form.channel_email
  }
  emit('submit', props.isEdit ? common : { ...common, agent_id: form.agent_id || null, metric: form.metric })
}
</script>

<template>
  <form
    class="flex flex-wrap gap-8 items-start"
    data-testid="alert-form"
    @submit.prevent="onSubmit"
  >
    <div class="flex-[999_1_34rem] min-w-0 space-y-7">
      <fieldset class="space-y-3">
        <legend class="text-base font-semibold mb-3">
          What should we watch for?
        </legend>
        <div
          class="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3"
          role="radiogroup"
          aria-label="Kind of rule"
        >
          <button
            v-for="k in ALERT_KINDS"
            :key="k.id"
            type="button"
            role="radio"
            :aria-checked="form.kind === k.id"
            :disabled="isEdit && form.kind !== k.id"
            class="flex flex-col gap-1 rounded-xl px-3.5 py-3 text-start border transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            :class="form.kind === k.id ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'border-default hover:bg-elevated/60'"
            @click="pickKind(k.id)"
          >
            <span class="flex items-center gap-2 font-semibold">
              <UIcon
                :name="k.icon"
                class="size-4 text-toned"
              />
              {{ k.title }}
            </span>
            <span class="text-sm text-toned">{{ k.hint }}</span>
          </button>
        </div>
      </fieldset>

      <section
        aria-labelledby="alert-when"
        class="space-y-3"
      >
        <h2
          id="alert-when"
          class="text-base font-semibold"
        >
          Tell me when
        </h2>
        <div class="flex flex-wrap items-center gap-x-2.5 gap-y-2 text-base leading-loose">
          <AgentSelectMenu
            v-if="!isEdit"
            v-model="form.agent_id"
            :space="space"
            :placeholder="needsAgent ? 'Choose an agent' : 'Any agent'"
            :default-label="form.agent_name ?? undefined"
            aria-label="Agent"
            class="w-60"
            @select="(_id: string, name: string) => form.agent_name = name"
          />
          <span
            v-else
            class="font-semibold"
          >{{ form.agent_id ? (form.agent_name || 'Its agent') : 'Any agent' }}</span>
          <UButton
            v-if="!isEdit && form.agent_id && !needsAgent"
            size="xs"
            color="neutral"
            variant="link"
            label="Any agent"
            @click="form.agent_id = ''; form.agent_name = null"
          />

          <template v-if="form.metric === 'consecutive_failures'">
            <span>fails</span>
            <UInputNumber
              v-model="form.threshold"
              :min="1"
              :max="1000"
              aria-label="Runs in a row"
              class="w-28"
            />
            <span>runs in a row</span>
          </template>

          <template v-else-if="form.metric === 'error_rate'">
            <span>: more than</span>
            <UInputNumber
              v-model="form.threshold"
              :min="1"
              :max="100"
              aria-label="Share of runs that fail, in percent"
              class="w-28"
            />
            <span>% of runs fail within</span>
            <USelect
              v-model="form.window_minutes"
              :items="WINDOW_OPTIONS"
              aria-label="Within"
              class="w-36"
            />
          </template>

          <template v-else-if="form.metric === 'avg_duration'">
            <span>: runs take more than</span>
            <UInputNumber
              v-model="slowSeconds"
              :min="1"
              :step="1"
              aria-label="Seconds on average"
              class="w-28"
            />
            <span>seconds on average, over</span>
            <USelect
              v-model="form.window_minutes"
              :items="WINDOW_OPTIONS"
              aria-label="Over"
              class="w-36"
            />
          </template>

          <template v-else-if="form.metric === 'credits_per_day'">
            <span>spends more than</span>
            <UInputNumber
              v-model="form.threshold"
              :min="1"
              aria-label="Credits in a day"
              class="w-32"
            />
            <span>credits in a day</span>
          </template>

          <template v-else-if="form.metric === 'cost_per_day'">
            <span>: provider cost more than $</span>
            <UInputNumber
              v-model="form.threshold"
              :min="0.01"
              :step="0.5"
              aria-label="Dollars in a day"
              class="w-28"
            />
            <span>in a day</span>
          </template>

          <template v-else-if="form.metric === 'guardrail_flags'">
            <span>: guardrails flag at least</span>
            <UInputNumber
              v-model="form.threshold"
              :min="1"
              aria-label="Flagged runs"
              class="w-28"
            />
            <span>runs within</span>
            <USelect
              v-model="form.window_minutes"
              :items="WINDOW_OPTIONS"
              aria-label="Within"
              class="w-36"
            />
          </template>

          <template v-else-if="form.kind === 'quiet'">
            <span>doesn't run for</span>
            <USelect
              v-model="form.window_minutes"
              :items="WINDOW_OPTIONS"
              aria-label="For"
              class="w-36"
            />
          </template>

          <template v-else>
            <span>: more than</span>
            <UInputNumber
              v-model="form.threshold"
              :min="1"
              aria-label="Runs"
              class="w-28"
            />
            <span>runs within</span>
            <USelect
              v-model="form.window_minutes"
              :items="WINDOW_OPTIONS"
              aria-label="Within"
              class="w-36"
            />
          </template>
        </div>
        <p
          v-if="form.metric === 'error_rate'"
          class="text-sm text-toned flex flex-wrap items-center gap-2"
        >
          Only once at least
          <UInputNumber
            v-model="form.min_runs"
            :min="1"
            :max="1000"
            size="xs"
            aria-label="Fewest finished runs"
            class="w-24"
          />
          runs have finished — 1 failure of 1 run isn't a trend.
        </p>
        <p
          v-if="needsAgent && !form.agent_id"
          class="text-sm text-warning"
        >
          Choose the agent: every agent that isn't running would hold it.
        </p>
        <p class="text-sm text-toned">
          Counts the runs people, schedules, webhooks and the API start ({{ form.agent_id ? 'yours, and everyone\'s on an agent you manage' : 'on every agent of this space' }}). Eval runs and the steps of a multi-step run don't count.
        </p>
      </section>

      <section
        aria-labelledby="alert-how"
        class="space-y-3"
      >
        <h2
          id="alert-how"
          class="text-base font-semibold"
        >
          How
        </h2>
        <div class="flex flex-wrap gap-x-6 gap-y-2">
          <UCheckbox
            v-model="form.channel_in_app"
            label="In the app"
          />
          <UCheckbox
            v-model="form.channel_email"
            label="By email"
          />
        </div>
        <p
          v-if="!form.channel_in_app && !form.channel_email"
          class="text-sm text-warning"
        >
          Choose at least one: otherwise nobody hears of it.
        </p>
        <div class="flex flex-wrap items-center gap-2.5">
          <label
            for="alert-remind"
            class="text-sm"
          >While it lasts, remind me</label>
          <USelect
            id="alert-remind"
            v-model="form.remind_minutes"
            :items="REMIND_OPTIONS"
            aria-label="While it lasts, remind me"
            class="w-40"
          />
        </div>
        <UCheckbox
          v-model="form.notify_resolved"
          label="Tell me when it's back to normal"
        />
        <UFormField
          label="Name"
          description="Its name in alerts and emails."
          class="max-w-lg"
        >
          <UInput
            v-model="form.name"
            :maxlength="200"
            class="w-full"
            @update:model-value="nameTouched = true"
          />
        </UFormField>
      </section>

      <div class="flex flex-wrap gap-2.5">
        <UButton
          type="submit"
          :loading="loading"
          :disabled="!valid"
          :label="submitLabel ?? (isEdit ? 'Save' : 'Create rule')"
          class="primary-aa"
        />
        <slot name="actions" />
      </div>
    </div>

    <!-- The rule on the last 30 days -->
    <aside
      class="flex-[1_1_20rem] max-w-md rounded-xl border border-default bg-elevated/40 p-5 space-y-2.5 lg:sticky lg:top-4"
      aria-label="On the last 30 days"
      aria-live="polite"
      :aria-busy="stale"
      data-testid="alert-preview"
    >
      <p class="text-xs font-semibold uppercase tracking-wide text-toned">
        On the last 30 days
      </p>
      <template v-if="!spec">
        <p class="text-sm text-toned">
          {{ needsAgent ? 'Choose the agent to see what it would have done.' : 'Fill in the rule to see what it would have done.' }}
        </p>
      </template>
      <template v-else-if="preview.isLoading.value">
        <USkeleton class="h-6 w-3/4" />
        <USkeleton class="h-4 w-full" />
      </template>
      <template v-else-if="p">
        <p
          v-if="stale"
          class="text-xs text-toned flex items-center gap-1.5"
        >
          <UIcon
            name="i-lucide-loader-circle"
            class="size-3.5 animate-spin"
          />
          Replaying…
        </p>
        <div
          class="space-y-2.5 transition-opacity"
          :class="stale ? 'opacity-50' : ''"
        >
          <p class="text-lg font-semibold">
            <template v-if="p.open_now">
              It would be firing now{{ p.agent_count > 1 ? ` — ${p.open_now} agent${p.open_now === 1 ? '' : 's'}` : '' }}
            </template>
            <template v-else-if="p.incidents">
              It would have gone off {{ p.incidents }} time{{ p.incidents === 1 ? '' : 's' }}
            </template>
            <template v-else>
              It would not have gone off
            </template>
          </p>
          <p class="text-sm">
            It counted {{ formatNumber(p.runs) }} run{{ p.runs === 1 ? '' : 's' }}, {{ formatNumber(p.failed) }} failed.
          </p>
          <ul
            v-if="p.agents.length"
            class="text-sm space-y-1 border-t border-default pt-2.5"
          >
            <li
              v-for="a in p.agents"
              :key="a.agent_id"
            >
              <b>{{ a.agent_name || 'An agent' }}</b>
              <span class="text-toned">
                — {{ a.open ? `${a.incidents > 1 ? `${a.incidents} times; ` : ''}on since ${shortDate(a.since!)}` : `${a.incidents} time${a.incidents === 1 ? '' : 's'}` }}
              </span>
            </li>
            <li
              v-if="p.agent_count > p.agents.length"
              class="text-toned"
            >
              and {{ p.agent_count - p.agents.length }} more agents
            </li>
          </ul>
          <p
            v-if="p.capped"
            class="text-xs text-toned"
          >
            Replayed on the latest 50,000 runs only.
          </p>
        </div>
      </template>
      <p
        v-else-if="preview.isError.value"
        class="text-sm text-toned"
      >
        Couldn't replay it just now.
      </p>
    </aside>
  </form>
</template>
