<script setup lang="ts">
import { usePromptQuery, useUpdatePromptMutation } from '~/queries/usePromptTemplates'
import { useUpdateAgentMutation, useAgentQuery } from '~/queries/useAgents'
import type { PromptTemplate } from '~/types/prompt'
import { getErrorCode, getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string }>()

const toast = useToast()

const { data: agentData, refetch: refetchAgent } = useAgentQuery(() => props.agentId)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
useUpdatePromptMutation()

const agent = computed(() => agentData.value?.data ?? null)
const linkedId = computed(() => agent.value?.prompt_template_id ?? null)
// A prompt picked but not linked yet: its values are filled in first (a run
// needs its required ones, so linking without them is refused).
const pending = ref<PromptTemplate | null>(null)
const shownId = computed(() => pending.value?.id ?? linkedId.value)

const { data: linkedData } = usePromptQuery(shownId as Ref<string | undefined>)
const linked = computed(() => linkedData.value?.data ?? null)
// The API's word on a value (missing, too long), shown at its field.
const fieldError = ref<{ name: string | null, message: string } | null>(null)

// Editable variable values
const values = ref<Record<string, string>>({})
const pinnedVersion = ref<number | null>(null)
const showPicker = ref(false)
const showUnlinkConfirm = ref(false)

// Reactive view passed to UForm — keeps validation hookable per field
const linkForm = computed(() => ({
  pinnedVersion: pinnedVersion.value,
  values: values.value
}))

watch([agent, linked, pending], ([a, l, p]) => {
  if (!a || !l) return
  fieldError.value = null
  if (p) {
    values.value = {}
    pinnedVersion.value = null
    return
  }
  values.value = { ...(a.prompt_template_values || {}) }
  pinnedVersion.value = a.prompt_version_pinned ?? null
}, { immediate: true })

function pickTemplate(t: PromptTemplate) {
  pending.value = t.id === linkedId.value ? null : t
}

async function saveValues() {
  fieldError.value = null
  // Only the values someone typed: an empty field uses the variable's default.
  const filled = Object.fromEntries(Object.entries(values.value).filter(([, v]) => v !== ''))
  try {
    await updateAgent.mutateAsync({
      ...(pending.value ? { prompt_template_id: pending.value.id } : {}),
      prompt_template_values: filled,
      prompt_version_pinned: pinnedVersion.value
    })
    toast.add({ title: pending.value ? `Linked “${pending.value.name}”` : 'Saved', color: 'success' })
    pending.value = null
    await refetchAgent()
  } catch (err) {
    const detail = (err as { data?: { detail?: { variable?: string | null } } })?.data?.detail
    if (getErrorCode(err) === 'PROMPT_VARIABLES_INVALID') {
      fieldError.value = { name: detail?.variable ?? null, message: getErrorMessage(err, '') }
      if (detail?.variable) return
    }
    toast.add({ title: pending.value ? 'Link failed' : 'Save failed', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function unlink() {
  try {
    await updateAgent.mutateAsync({
      prompt_template_id: null,
      prompt_version_pinned: null,
      prompt_template_values: null
    })
    toast.add({ title: 'Unlinked', color: 'success' })
    await refetchAgent()
  } catch (err) {
    toast.add({ title: 'Unlink failed', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    showUnlinkConfirm.value = false
  }
}
</script>

<template>
  <div class="primary-aa rounded-xl border border-default bg-default p-5 space-y-4">
    <div class="flex items-start justify-between gap-3">
      <div>
        <h3 class="text-sm font-semibold">
          Prompt Library
        </h3>
        <p class="text-xs text-toned mt-0.5">
          Use a prompt from the Library instead of this agent's own system prompt.
          Each run checks it — if it can't be used (deleted, turned off, not yours to use), the run stops and says why.
        </p>
      </div>
      <UButton
        v-if="!linkedId"
        label="Link template"
        icon="i-lucide-link"
        size="sm"
        @click="showPicker = true"
      />
    </div>

    <UAlert
      v-if="pending"
      color="info"
      variant="subtle"
      icon="i-lucide-info"
      :title="`Fill in the values of “${pending.name}” to use it`"
      description="Nothing changes for this agent until you link it."
      :actions="[{ label: 'Cancel', color: 'neutral', variant: 'outline', onClick: () => { pending = null } }]"
    />

    <div
      v-if="linkedId && !linked && !pending"
      class="text-xs text-muted py-3"
    >
      Linked template <span class="font-mono">{{ linkedId }}</span> is no longer accessible.
      <UButton
        label="Unlink"
        size="xs"
        variant="ghost"
        color="error"
        class="ml-2"
        @click="unlink"
      />
    </div>

    <div
      v-else-if="linked"
      class="space-y-3"
    >
      <div class="flex items-center justify-between gap-3 p-3 rounded-lg bg-elevated/30">
        <div class="flex items-center gap-2 min-w-0">
          <UIcon
            :name="linked.icon"
            class="size-5 text-violet-500 shrink-0"
          />
          <NuxtLink
            :to="`/prompt-library/${linked.id}`"
            class="text-sm font-semibold truncate hover:underline"
          >
            {{ linked.name }}
          </NuxtLink>
          <UBadge
            color="neutral"
            variant="subtle"
            size="sm"
          >
            v{{ pinnedVersion ?? linked.current_version }}
          </UBadge>
          <UBadge
            v-if="!pinnedVersion"
            color="neutral"
            variant="subtle"
            size="md"
            icon="i-lucide-radio"
          >
            Follows live
          </UBadge>
        </div>
        <div class="flex items-center gap-1 shrink-0">
          <UTooltip text="Pick a different prompt">
            <UButton
              icon="i-lucide-replace"
              variant="ghost"
              color="neutral"
              size="xs"
              aria-label="Pick a different prompt"
              @click="showPicker = true"
            />
          </UTooltip>
          <UTooltip
            v-if="!pending"
            text="Unlink"
          >
            <UButton
              icon="i-lucide-unlink"
              variant="ghost"
              color="error"
              size="xs"
              aria-label="Unlink the prompt"
              @click="showUnlinkConfirm = true"
            />
          </UTooltip>
        </div>
      </div>

      <UForm
        :state="linkForm"
        class="space-y-4"
        @submit="saveValues"
      >
        <!-- Version pin -->
        <div class="space-y-1.5">
          <p class="text-sm font-medium">
            Version
          </p>
          <div class="flex items-center gap-3">
            <USwitch
              :model-value="pinnedVersion !== null"
              aria-label="Pin this agent to a version"
              @update:model-value="(v: boolean) => pinnedVersion = v ? linked!.current_version : null"
            />
            <span class="text-xs text-toned">
              {{ pinnedVersion !== null
                ? `Pinned to v${pinnedVersion} — a new release doesn't change this agent`
                : `Follows the live version (now v${linked.current_version}) — a release changes this agent` }}
            </span>
          </div>
        </div>

        <!-- Variable values -->
        <div
          v-if="linked.current.variables.length"
          class="space-y-2"
        >
          <p class="text-sm font-medium">
            Variable values
          </p>
          <UFormField
            v-for="v in linked.current.variables"
            :key="v.name"
            :name="`values.${v.name}`"
            :required="v.required"
            :error="fieldError?.name === v.name ? fieldError.message : undefined"
          >
            <template #label>
              <span class="font-mono text-xs">{{ v.name }}</span>
            </template>
            <template
              v-if="v.description"
              #help
            >
              <span class="text-xs">{{ v.description }}</span>
            </template>
            <UInput
              v-model="values[v.name]"
              :placeholder="v.default || ''"
              size="sm"
              class="w-full"
            />
          </UFormField>
        </div>

        <p
          v-if="fieldError && !fieldError.name"
          class="text-sm text-error"
          role="alert"
        >
          {{ fieldError.message }}
        </p>
        <div class="flex justify-end pt-3 border-t border-default">
          <UButton
            type="submit"
            :label="pending ? `Link “${pending.name}”` : 'Save link settings'"
            icon="i-lucide-save"
            size="sm"
            :loading="updateAgent.isPending.value"
          />
        </div>
      </UForm>
    </div>

    <PromptPickerModal
      v-model:open="showPicker"
      @pick="pickTemplate"
    />

    <CommonConfirmModal
      :open="showUnlinkConfirm"
      title="Unlink the prompt?"
      description="Future runs use this agent's own system prompt again (the one in the form above), not this prompt."
      confirm-label="Unlink"
      confirm-color="warning"
      :loading="updateAgent.isPending.value"
      @close="showUnlinkConfirm = false"
      @confirm="unlink"
    />
  </div>
</template>
