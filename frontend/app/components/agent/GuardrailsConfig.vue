<script setup lang="ts">
import type { GuardrailsConfig, PiiType } from '~/types/guardrails'
import { useAgentQuery, useUpdateAgentMutation } from '~/queries/useAgents'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data: agentData } = useAgentQuery(() => props.agentId)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
const agent = computed(() => agentData.value?.data)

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
const TERMS = [
  { value: 'off', label: 'Off' },
  { value: 'log', label: 'Log only' },
  { value: 'block', label: 'Block' }
]

function defaults(): GuardrailsConfig {
  return {
    pii: { input: 'off', output: 'off', types: PII_TYPES.map(t => t.value) },
    injection: { mode: 'off', lock_actions: false },
    blocked_terms: { mode: 'off', terms: [], apply_to: ['input', 'output'] }
  }
}

const config = reactive<GuardrailsConfig>(defaults())
const newTerm = ref('')

watch(() => agent.value?.guardrails, (gr) => {
  const d = defaults()
  config.pii = { ...d.pii, ...(gr?.pii ?? {}), types: [...(gr?.pii?.types ?? d.pii.types)] }
  config.injection = { ...d.injection, ...(gr?.injection ?? {}) }
  config.blocked_terms = { ...d.blocked_terms, ...(gr?.blocked_terms ?? {}), terms: [...(gr?.blocked_terms?.terms ?? [])], apply_to: [...(gr?.blocked_terms?.apply_to ?? d.blocked_terms.apply_to)] }
}, { immediate: true })

const activeCount = computed(() =>
  [config.pii.input !== 'off', config.pii.output !== 'off', config.injection.mode !== 'off',
    config.blocked_terms.mode !== 'off' && config.blocked_terms.terms.length > 0].filter(Boolean).length)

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
