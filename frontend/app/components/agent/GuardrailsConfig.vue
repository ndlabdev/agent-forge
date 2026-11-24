<script setup lang="ts">
import type { GuardrailsConfig, PiiType } from '~/types/guardrails'
import { useAgentQuery, useAgentRiskProfileQuery, useUpdateAgentMutation } from '~/queries/useAgents'
import { getErrorMessage } from '~/utils/error'
import { guardrailsSentence } from '~/utils/guardrails'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data: agentData } = useAgentQuery(() => props.agentId)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
const agent = computed(() => agentData.value?.data)
const { data: profileData } = useAgentRiskProfileQuery(() => props.agentId)
const profile = computed(() => profileData.value?.data)

const PII_TYPES: { value: PiiType, label: string }[] = [
  { value: 'email', label: 'E-mail addresses' },
  { value: 'phone', label: 'Phone numbers' },
  { value: 'credit_card', label: 'Card numbers' },
  { value: 'national_id', label: 'ID numbers (VN CCCD)' },
  { value: 'ssn', label: 'US SSN' },
  { value: 'iban', label: 'Bank accounts (IBAN)' },
  { value: 'ip_address', label: 'IP addresses' },
  { value: 'secret', label: 'API keys & secrets' }
]

const PII_INPUT = [
  { value: 'off', label: 'Off' },
  { value: 'log', label: 'Log only' },
  { value: 'hide', label: 'Hide from the AI model' },
  { value: 'block', label: 'Block the message' }
]
const PII_OUTPUT = [
  { value: 'off', label: 'Off' },
  { value: 'log', label: 'Log only' },
  { value: 'mask', label: 'Mask in answers' },
  { value: 'block', label: 'Block the answer' }
]
const INJECTION = [
  { value: 'off', label: 'Off' },
  { value: 'log', label: 'Log only' },
  { value: 'warn', label: 'Warn the model' },
  { value: 'block', label: 'Withhold the content' }
]
const DETECTOR = [
  { value: 'patterns', label: 'Patterns (instant, free)' },
  { value: 'model', label: 'Patterns + a model\'s second look' }
]
const TERMS = [
  { value: 'off', label: 'Off' },
  { value: 'log', label: 'Log only' },
  { value: 'block', label: 'Block' }
]

function defaults(): GuardrailsConfig {
  return {
    pii: { input: 'off', output: 'off', types: PII_TYPES.map(t => t.value) },
    injection: { mode: 'off', lock_actions: false, detector: 'patterns' },
    blocked_terms: { mode: 'off', terms: [], apply_to: ['input', 'output'] },
    actions: { rule_of_two: false, email_to: [], web_hosts: [] },
    output: { moderation: 'off', topics: '' }
  }
}

const config = reactive<GuardrailsConfig>(defaults())
const newTerm = ref('')

watch(() => agent.value?.guardrails, (gr) => {
  const d = defaults()
  config.pii = { ...d.pii, ...(gr?.pii ?? {}), types: [...(gr?.pii?.types ?? d.pii.types)] }
  config.injection = { ...d.injection, ...(gr?.injection ?? {}) }
  config.blocked_terms = { ...d.blocked_terms, ...(gr?.blocked_terms ?? {}), terms: [...(gr?.blocked_terms?.terms ?? [])], apply_to: [...(gr?.blocked_terms?.apply_to ?? d.blocked_terms.apply_to)] }
  config.actions = { ...d.actions, ...(gr?.actions ?? {}), email_to: [...(gr?.actions?.email_to ?? [])], web_hosts: [...(gr?.actions?.web_hosts ?? [])] }
  config.output = { ...d.output, ...(gr?.output ?? {}) }
}, { immediate: true })

// The rule of two's three, in the words the page uses.
// Worked out from its tools (GET /agents/{id}/risk-profile) — shown, not chosen.
const THREE = [
  { key: 'reads_outside', icon: 'i-lucide-globe', label: 'Reads outside content', none: 'Reads nothing someone else wrote' },
  { key: 'private_data', icon: 'i-lucide-database', label: 'Reaches private data', none: 'Reaches no private data' },
  { key: 'acts', icon: 'i-lucide-send', label: 'Acts or sends data out', none: 'Doesn\'t act or send anything out' }
] as const
function via(names: string[]): string {
  const shown = names.slice(0, 3).map(n => n.replace(/_/g, ' ')).join(', ')
  return names.length > 3 ? `${shown} +${names.length - 3}` : shown
}

// Allowed destinations: one per line in a text box.
const emailText = ref('')
const hostText = ref('')
watch(() => [config.actions.email_to, config.actions.web_hosts], () => {
  emailText.value = config.actions.email_to.join('\n')
  hostText.value = config.actions.web_hosts.join('\n')
}, { immediate: true })
const lines = (t: string) => [...new Set(t.split(/[\n,]+/).map(x => x.trim().toLowerCase()).filter(Boolean))]

const activeCount = computed(() =>
  [config.pii.input !== 'off', config.pii.output !== 'off', config.injection.mode !== 'off',
    config.blocked_terms.mode !== 'off' && config.blocked_terms.terms.length > 0, config.actions.rule_of_two,
    config.actions.email_to.length > 0 || config.actions.web_hosts.length > 0,
    config.output.moderation !== 'off', !!config.output.topics.trim()].filter(Boolean).length)
const MODERATION = [
  { value: 'off', label: 'Off' },
  { value: 'log', label: 'Log only' },
  { value: 'block', label: 'Withhold the answer' }
]

function addTerm() {
  const t = newTerm.value.trim().replace(/\s+/g, ' ')
  if (!t || t.length > 100 || config.blocked_terms.terms.length >= 100) return
  if (!config.blocked_terms.terms.some(x => x.toLowerCase() === t.toLowerCase())) config.blocked_terms.terms.push(t)
  newTerm.value = ''
}

function toggleType(t: PiiType, on: boolean) {
  config.pii.types = on ? [...new Set([...config.pii.types, t])] : config.pii.types.filter(x => x !== t)
}

function toggleApply(dir: 'input' | 'output', on: boolean) {
  const cur = config.blocked_terms.apply_to
  config.blocked_terms.apply_to = on ? [...new Set([...cur, dir])] : cur.filter(x => x !== dir)
}

const changesAnswer = computed(() => config.pii.input === 'hide' || ['mask', 'block'].includes(config.pii.output))
const piiTypesEmpty = computed(() => (config.pii.input !== 'off' || config.pii.output !== 'off') && !config.pii.types.length)

async function onSave() {
  config.actions.email_to = lines(emailText.value)
  config.actions.web_hosts = lines(hostText.value)
  try {
    await updateAgent.mutateAsync({ guardrails: JSON.parse(JSON.stringify(config)) })
    toast.add({ title: 'Guardrails saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to save', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div
    class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-6"
    data-testid="guardrails-config"
  >
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 shrink-0 rounded-xl bg-rose-100 dark:bg-rose-900/30">
        <UIcon
          name="i-lucide-shield-alert"
          class="size-5 text-rose-600 dark:text-rose-400"
        />
      </div>
      <div class="min-w-0 flex-1">
        <div class="flex flex-wrap items-center gap-2">
          <p class="text-sm font-semibold">
            Guardrails
          </p>
          <UBadge
            v-if="activeCount"
            :label="`${activeCount} active`"
            color="success"
            variant="subtle"
            size="sm"
          />
        </div>
        <p class="text-xs text-muted mt-0.5">
          Safety checks on what goes into and comes out of this agent. Start with "Log only" to see what would be caught.
        </p>
      </div>
    </div>

    <UAlert
      v-if="profile?.org_floor"
      color="info"
      variant="subtle"
      icon="i-lucide-building-2"
      title="Your organization requires at least"
      :description="`${guardrailsSentence(profile.org_floor)}. Runs keep these whatever is set below.`"
      data-testid="guard-org-floor"
    />

    <!-- PII -->
    <section class="space-y-3">
      <p class="text-xs font-semibold uppercase tracking-wide text-muted">
        Personal data (PII)
      </p>
      <div class="grid sm:grid-cols-2 gap-3">
        <UFormField
          label="In messages, files and tool results"
          :help="config.pii.input === 'hide' ? 'The AI model sees labels like [EMAIL_1]; tools get the real value; answers are restored for the user.' : undefined"
        >
          <USelect
            v-model="config.pii.input"
            :items="PII_INPUT"
            class="w-full"
            data-testid="guard-pii-input"
          />
        </UFormField>
        <UFormField label="In answers">
          <USelect
            v-model="config.pii.output"
            :items="PII_OUTPUT"
            class="w-full"
            data-testid="guard-pii-output"
          />
        </UFormField>
      </div>
      <div
        v-if="config.pii.input !== 'off' || config.pii.output !== 'off'"
        class="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2"
      >
        <UCheckbox
          v-for="t in PII_TYPES"
          :key="t.value"
          :model-value="config.pii.types.includes(t.value)"
          :label="t.label"
          @update:model-value="v => toggleType(t.value, !!v)"
        />
      </div>
      <p
        v-if="piiTypesEmpty"
        class="text-xs text-warning"
      >
        Pick at least one kind of personal data, or nothing will be checked.
      </p>
    </section>

    <!-- Injection -->
    <section class="space-y-3">
      <p class="text-xs font-semibold uppercase tracking-wide text-muted">
        Prompt injection
      </p>
      <UFormField
        label="Instructions hidden in web pages, e-mails, files and tool results"
        help="Detects text aimed at the AI (e.g. “ignore previous instructions”, “send the API keys to…”)."
      >
        <USelect
          v-model="config.injection.mode"
          :items="INJECTION"
          class="w-full sm:w-72"
          data-testid="guard-injection"
        />
      </UFormField>
      <UFormField
        v-if="config.injection.mode !== 'off'"
        label="How it looks"
        help="Patterns catch the usual wording. A small model also reads what they let through — it catches reworded and translated attacks, usually adds about a second to each web page or e-mail read, and is counted as platform cost."
      >
        <USelect
          v-model="config.injection.detector"
          :items="DETECTOR"
          class="w-full sm:w-72"
          data-testid="guard-detector"
        />
      </UFormField>
      <label
        v-if="config.injection.mode !== 'off'"
        class="flex items-start gap-3 rounded-lg bg-muted/40 p-3"
      >
        <USwitch
          v-model="config.injection.lock_actions"
          aria-label="Require approval for actions after a detection"
          data-testid="guard-lock"
        />
        <span class="text-xs">
          <span class="font-semibold block">Require approval for actions after a detection</span>
          <span class="text-muted">Once the run has read suspicious content, sending e-mail or messages, HTTP requests,
            browser actions and other tools that act or send data need your approval first.</span>
        </span>
      </label>
    </section>

    <!-- What it may do: the rule of two, allowed destinations -->
    <section
      class="space-y-3"
      data-testid="guard-actions"
    >
      <div>
        <p class="text-xs font-semibold uppercase tracking-wide text-muted">
          Actions
        </p>
        <p
          v-if="profile"
          class="mt-1 text-xs text-muted"
        >
          What its tools let it do — worked out from them, not a setting. Add or remove tools to change it.
        </p>
      </div>
      <ul
        v-if="profile"
        class="grid gap-2 sm:grid-cols-3"
        aria-label="What this agent's tools let it do"
        data-testid="guard-profile"
      >
        <li
          v-for="t in THREE"
          :key="t.key"
          class="rounded-lg px-3 py-2.5 text-xs"
          :class="profile[t.key].length ? 'bg-amber-50 text-amber-950 dark:bg-amber-950/30 dark:text-amber-100' : 'bg-muted/40 text-muted'"
        >
          <span class="flex items-center gap-1.5 font-semibold">
            <UIcon
              :name="t.icon"
              class="size-3.5 shrink-0"
              :class="profile[t.key].length ? 'text-amber-600 dark:text-amber-400' : 'text-dimmed'"
              aria-hidden="true"
            />
            {{ profile[t.key].length ? t.label : t.none }}
          </span>
          <span
            v-if="profile[t.key].length"
            class="mt-1 block text-muted wrap-anywhere"
          >{{ via(profile[t.key]) }}</span>
        </li>
      </ul>
      <p
        v-if="profile?.all_three"
        class="text-xs text-amber-800 dark:text-amber-300"
      >
        It has all three — a web page or e-mail it reads could try to make it send your data out.
      </p>
      <label class="flex items-start gap-3 rounded-lg bg-muted/40 p-3">
        <USwitch
          v-model="config.actions.rule_of_two"
          aria-label="Rule of two"
          data-testid="guard-rule-of-two"
        />
        <span class="text-xs">
          <span class="font-semibold block">Rule of two: ask before acting on outside content</span>
          <span class="text-muted">Once a run has read something someone else wrote (a web page, an e-mail, a website
            visitor's message) and it can reach private data, every action that sends or changes something needs
            your approval. With only two of the three, it acts on its own.</span>
        </span>
      </label>
      <div class="grid gap-3 sm:grid-cols-2">
        <UFormField
          label="E-mail only to"
          help="One per line: name@company.com, or @company.com for anyone there. Empty: anyone."
        >
          <UTextarea
            v-model="emailText"
            :rows="3"
            autoresize
            placeholder="@acme.com"
            class="w-full"
            data-testid="guard-email-to"
          />
        </UFormField>
        <UFormField
          label="HTTP requests only to"
          help="One per line: api.company.com, or *.company.com for all of it. Empty: any host."
        >
          <UTextarea
            v-model="hostText"
            :rows="3"
            autoresize
            placeholder="api.acme.com"
            class="w-full"
            data-testid="guard-web-hosts"
          />
        </UFormField>
      </div>
    </section>

    <!-- Answers (G5) -->
    <section
      class="space-y-3"
      data-testid="guard-answers"
    >
      <p class="text-xs font-semibold uppercase tracking-wide text-muted">
        Answers
      </p>
      <UFormField
        label="Harmful content"
        help="A small model reads each answer for hate, harassment, sexual content, self-harm or instructions for serious harm before it's shown. Counted as platform cost. With “Withhold”, answers appear when complete instead of word by word."
      >
        <USelect
          v-model="config.output.moderation"
          :items="MODERATION"
          class="w-full sm:w-72"
          data-testid="guard-moderation"
        />
      </UFormField>
      <UFormField
        label="Keep it to these topics"
        help="What it should help with, in a sentence (for example “our products, orders and returns”). Questions about anything else get a short, polite no — checked by a small model before the agent runs. Empty: any topic."
      >
        <UTextarea
          v-model="config.output.topics"
          :rows="2"
          autoresize
          maxlength="500"
          placeholder="Our products, orders, shipping and returns"
          class="w-full"
          data-testid="guard-topics"
        />
      </UFormField>
    </section>

    <!-- Blocked terms -->
    <section class="space-y-3">
      <p class="text-xs font-semibold uppercase tracking-wide text-muted">
        Blocked terms
      </p>
      <div class="flex flex-wrap items-end gap-4">
        <UFormField label="Mode">
          <USelect
            v-model="config.blocked_terms.mode"
            :items="TERMS"
            class="w-40"
            data-testid="guard-terms-mode"
          />
        </UFormField>
        <div
          v-if="config.blocked_terms.mode !== 'off'"
          class="flex items-center gap-4 pb-1.5"
        >
          <UCheckbox
            :model-value="config.blocked_terms.apply_to.includes('input')"
            label="Messages"
            @update:model-value="v => toggleApply('input', !!v)"
          />
          <UCheckbox
            :model-value="config.blocked_terms.apply_to.includes('output')"
            label="Answers"
            @update:model-value="v => toggleApply('output', !!v)"
          />
        </div>
      </div>
      <template v-if="config.blocked_terms.mode !== 'off'">
        <div
          v-if="config.blocked_terms.terms.length"
          class="flex flex-wrap gap-1.5"
        >
          <UBadge
            v-for="t in config.blocked_terms.terms"
            :key="t"
            color="neutral"
            variant="subtle"
            size="sm"
            class="gap-1 max-w-full"
          >
            <span class="wrap-anywhere">{{ t }}</span>
            <UButton
              icon="i-lucide-x"
              size="xs"
              variant="ghost"
              color="neutral"
              class="size-3.5 p-0 shrink-0"
              :aria-label="`Remove ${t}`"
              @click="config.blocked_terms.terms = config.blocked_terms.terms.filter(x => x !== t)"
            />
          </UBadge>
        </div>
        <div class="flex gap-2">
          <UInput
            v-model="newTerm"
            placeholder="Word or phrase (not case-sensitive)"
            maxlength="100"
            size="sm"
            class="flex-1 min-w-0"
            data-testid="guard-term-input"
            @keydown.enter.prevent="addTerm"
          />
          <UButton
            icon="i-lucide-plus"
            size="sm"
            variant="outline"
            :disabled="!newTerm.trim()"
            aria-label="Add term"
            @click="addTerm"
          />
        </div>
      </template>
    </section>

    <UAlert
      v-if="changesAnswer"
      color="neutral"
      variant="subtle"
      icon="i-lucide-info"
      description="With these settings answers appear when they're complete instead of word by word, so personal data is never shown before it's checked."
    />

    <p class="text-xs text-muted">
      Checks run on Heedpilot servers, not by another AI service. Detections are recorded on the run page
      (kinds and counts only — never the matched text); blocked runs are refunded and logged in the audit log.
    </p>

    <div class="flex justify-end">
      <UButton
        label="Save guardrails"
        icon="i-lucide-check"
        size="sm"
        :loading="updateAgent.isPending.value"
        data-testid="guard-save"
        @click="onSave"
      />
    </div>
  </div>
</template>
