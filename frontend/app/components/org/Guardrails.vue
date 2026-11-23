<script setup lang="ts">
import { useOrgGuardrailsQuery, useSetOrgGuardrailsMutation } from '~/queries/useOrg'
import type { GuardrailsConfig } from '~/types/guardrails'
import { getErrorMessage } from '~/utils/error'
import { guardrailsPhrases } from '~/utils/guardrails'

// The organization's minimum guardrails (docs/GUARDRAILS_PLAN.md G4): every
// run of its agents keeps at least these, whatever an agent's own settings say.
// Its owner and admins set them; everyone in it sees them.
const props = defineProps<{ orgId: string }>()
const toast = useToast()
const { data, isLoading } = useOrgGuardrailsQuery(() => props.orgId)
const save = useSetOrgGuardrailsMutation(() => props.orgId)
const floor = computed(() => data.value?.data?.floor ?? null)
const canEdit = computed(() => !!data.value?.data?.can_edit)

function blank(): GuardrailsConfig {
  return {
    pii: { input: 'off', output: 'off', types: ['email', 'phone', 'credit_card', 'national_id', 'ssn', 'iban', 'ip_address', 'secret'] },
    injection: { mode: 'off', lock_actions: false, detector: 'patterns' },
    blocked_terms: { mode: 'off', terms: [], apply_to: ['input', 'output'] },
    actions: { rule_of_two: false, email_to: [], web_hosts: [] },
    output: { moderation: 'off', topics: '' }
  }
}
const editing = ref(false)
const form = reactive<GuardrailsConfig>(blank())
function edit() {
  const f = floor.value ?? blank()
  Object.assign(form, JSON.parse(JSON.stringify({ ...blank(), ...f, output: { ...blank().output, ...(f.output ?? {}) } })))
  editing.value = true
}

const PII_IN = [{ value: 'off', label: 'No minimum' }, { value: 'log', label: 'Log' }, { value: 'hide', label: 'Hide from the AI model' }, { value: 'block', label: 'Block' }]
const PII_OUT = [{ value: 'off', label: 'No minimum' }, { value: 'log', label: 'Log' }, { value: 'mask', label: 'Mask' }, { value: 'block', label: 'Block' }]
const INJ = [{ value: 'off', label: 'No minimum' }, { value: 'log', label: 'Log' }, { value: 'warn', label: 'Warn the model' }, { value: 'block', label: 'Withhold' }]
const MOD = [{ value: 'off', label: 'No minimum' }, { value: 'log', label: 'Log' }, { value: 'block', label: 'Withhold' }]

async function onSave(clear = false) {
  try {
    await save.mutateAsync(clear ? null : JSON.parse(JSON.stringify(form)))
    editing.value = false
    toast.add({ title: clear ? 'Minimum removed' : 'Minimum saved', description: 'It applies from each agent\'s next run.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t save', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <section
    class="space-y-3 rounded-xl border border-default bg-default p-4"
    aria-labelledby="org-guardrails-title"
    data-testid="org-guardrails"
  >
    <div class="flex items-start gap-3">
      <div class="flex size-8 shrink-0 items-center justify-center rounded-lg bg-rose-100 dark:bg-rose-900/30">
        <UIcon
          name="i-lucide-shield-check"
          class="size-4 text-rose-600 dark:text-rose-400"
        />
      </div>
      <div class="min-w-0 flex-1">
        <h3
          id="org-guardrails-title"
          class="text-sm font-semibold"
        >
          Minimum guardrails
        </h3>
        <p class="text-xs text-toned">
          Every run of the organization's agents keeps at least these — an agent can add checks, not drop them.
        </p>
      </div>
      <UButton
        v-if="canEdit && !editing"
        size="sm"
        color="neutral"
        variant="outline"
        :label="floor ? 'Change' : 'Set a minimum'"
        @click="edit"
      />
    </div>

    <USkeleton
      v-if="isLoading"
      class="h-10 rounded-lg"
    />
    <template v-else-if="!editing">
      <ul
        v-if="floor && guardrailsPhrases(floor).length"
        class="flex flex-wrap gap-1.5"
        data-testid="org-guardrails-summary"
      >
        <li
          v-for="p in guardrailsPhrases(floor)"
          :key="p"
          class="rounded-full bg-elevated px-2.5 py-1 text-xs"
        >
          {{ p }}
        </li>
      </ul>
      <p
        v-else
        class="text-sm text-toned"
      >
        None — each agent's own settings apply.
      </p>
    </template>

    <div
      v-else
      class="space-y-3"
    >
      <div class="grid gap-3 sm:grid-cols-2">
        <UFormField label="Personal data in messages">
          <USelect
            v-model="form.pii.input"
            :items="PII_IN"
            class="w-full"
            data-testid="org-guard-pii-in"
          />
        </UFormField>
        <UFormField label="Personal data in answers">
          <USelect
            v-model="form.pii.output"
            :items="PII_OUT"
            class="w-full"
          />
        </UFormField>
        <UFormField label="Prompt injection">
          <USelect
            v-model="form.injection.mode"
            :items="INJ"
            class="w-full"
            data-testid="org-guard-injection"
          />
        </UFormField>
        <UFormField label="Harmful answers">
          <USelect
            v-model="form.output.moderation"
            :items="MOD"
            class="w-full"
          />
        </UFormField>
      </div>
      <UCheckbox
        v-model="form.injection.lock_actions"
        label="Approval for actions after a likely prompt injection"
        :disabled="form.injection.mode === 'off'"
      />
      <UCheckbox
        v-model="form.actions.rule_of_two"
        label="Rule of two: approval for actions after outside content, when private data is in reach"
        data-testid="org-guard-rule-of-two"
      />
      <div class="flex flex-wrap justify-end gap-2">
        <UButton
          v-if="floor"
          size="sm"
          color="error"
          variant="ghost"
          label="Remove the minimum"
          @click="onSave(true)"
        />
        <UButton
          size="sm"
          color="neutral"
          variant="ghost"
          label="Cancel"
          @click="editing = false"
        />
        <UButton
          size="sm"
          label="Save minimum"
          :loading="save.isPending.value"
          data-testid="org-guard-save"
          @click="onSave()"
        />
      </div>
    </div>
  </section>
</template>
