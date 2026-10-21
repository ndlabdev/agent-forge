<script setup lang="ts">
import { usePromptQuery, usePromptVersionQuery, usePromptVersionsQuery } from '~/queries/usePromptTemplates'
import { useAgentQuery, useDetachPromptMutation, useUpdateAgentMutation } from '~/queries/useAgents'
import type { PromptTemplate } from '~/types/prompt'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { fillPrompt } from '~/utils/promptLibrary'

/** "Use from Library": the agent's instructions come from a Prompt Library
 * prompt (docs/PROMPT_LIBRARY_PLAN.md §8.6). It sits inside the agent's form,
 * so it is not a form of its own: its buttons never submit the agent. */
const props = defineProps<{ agentId: string, agentOrgId?: string | null }>()
const emit = defineEmits<{ unlinked: [] }>()

const toast = useToast()
const { data: agentData, refetch: refetchAgent } = useAgentQuery(() => props.agentId)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
const detach = useDetachPromptMutation(() => props.agentId)

const agent = computed(() => agentData.value?.data ?? null)
const linkedId = computed(() => agent.value?.prompt_template_id ?? null)
// Step 2 of linking: a prompt picked, its values being filled in. Nothing is
// saved until "Use it" (a run needs its required values).
const pending = ref<PromptTemplate | null>(null)
const shownId = computed(() => pending.value?.id ?? linkedId.value ?? undefined)
const { data: promptData, isError: promptGone } = usePromptQuery(shownId)
const prompt = computed(() => promptData.value?.data ?? null)
const versionsQ = usePromptVersionsQuery(shownId)

const values = ref<Record<string, string>>({})
const pinned = ref<number | null>(null)
const fieldError = ref<{ name: string | null, message: string } | null>(null)
const showPicker = ref(false)
const askStop = ref(false)

watch([agent, prompt, pending], ([a, p, pend]) => {
  if (!a || !p) return
  fieldError.value = null
  if (pend) {
    values.value = {}
    pinned.value = null
    return
  }
  values.value = { ...(a.prompt_template_values || {}) }
  pinned.value = a.prompt_version_pinned ?? null
}, { immediate: true })

// The version that applies: the pinned one, else live — its variables are the ones to fill in.
const pinnedQ = usePromptVersionQuery(shownId, computed(() => pinned.value && pinned.value !== prompt.value?.current_version ? pinned.value : null))
const applies = computed(() => pinned.value && pinnedQ.data.value?.data ? pinnedQ.data.value.data : prompt.value?.current ?? null)
const versionItems = computed(() => [
  { label: `Follows live (now v${prompt.value?.current_version ?? '…'})`, value: 0 },
  ...(versionsQ.data.value?.data ?? []).filter(v => v.status === 'released').map(v => ({ label: `Pinned to v${v.version}${v.changelog ? ` — ${v.changelog}` : ''}`, value: v.version }))
])
const newer = computed(() => !!pinned.value && !!prompt.value && prompt.value.current_version > pinned.value && !pending.value)

// What the agent receives: its values, else each variable's default.
const rendered = computed(() => {
  if (!applies.value) return ''
  const filled: Record<string, string> = {}
  for (const v of applies.value.variables) filled[v.name] = values.value[v.name] || v.default || ''
  return fillPrompt(applies.value.content, filled)
})
const showRendered = ref(false)

function pick(t: PromptTemplate) {
  pending.value = t.id === linkedId.value ? null : t
}

async function save() {
  fieldError.value = null
  // Only the values of the version that applies (a pinned older one may
  // take fewer), and only those filled in: an empty one uses its default.
  const names = new Set((applies.value?.variables ?? []).map(v => v.name))
  const filled = Object.fromEntries(Object.entries(values.value).filter(([k, v]) => v !== '' && names.has(k)))
  try {
    await updateAgent.mutateAsync({
      ...(pending.value ? { prompt_template_id: pending.value.id } : {}),
      prompt_template_values: filled,
      prompt_version_pinned: pinned.value || null
    })
    toast.add({ title: pending.value ? `Now uses “${pending.value.name}”` : 'Saved', color: 'success' })
    pending.value = null
    await refetchAgent()
  } catch (err) {
    const detail = (err as { data?: { detail?: { variable?: string | null } } })?.data?.detail
    if (getErrorCode(err) === 'PROMPT_VARIABLES_INVALID') {
      fieldError.value = { name: detail?.variable ?? null, message: getErrorMessage(err, '') }
      if (detail?.variable) return
    }
    toast.add({ title: pending.value ? 'Couldn\'t use it' : 'Couldn\'t save', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function doDetach() {
  try {
    await detach.mutateAsync()
    askStop.value = false
    toast.add({ title: 'Detached', description: 'The prompt\'s text is now this agent\'s own instructions.', color: 'success' })
    await refetchAgent()
    emit('unlinked')
  } catch (err) {
    toast.add({ title: 'Couldn\'t detach', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function useEarlier() {
  try {
    await updateAgent.mutateAsync({ prompt_template_id: null, prompt_version_pinned: null, prompt_template_values: null })
    askStop.value = false
    toast.add({ title: 'Stopped using the prompt', description: 'Its runs use the instructions it had before.', color: 'success' })
    await refetchAgent()
    emit('unlinked')
  } catch (err) {
    toast.add({ title: 'Couldn\'t change it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

defineExpose({
  openPicker: () => {
    showPicker.value = true
  },
  askStop: () => {
    askStop.value = true
  }
})
</script>

<template>
  <!-- Enter in a value field must not save the whole agent. -->
  <div
    class="primary-aa rounded-xl border border-default bg-elevated/30 p-4 space-y-4"
    @keydown.enter="(e: KeyboardEvent) => { if ((e.target as HTMLElement).tagName === 'INPUT') e.preventDefault() }"
  >
    <!-- Nothing picked yet -->
    <div
      v-if="!linkedId && !pending"
      class="text-center py-4 space-y-3"
    >
      <p class="text-sm text-toned">
        Pick a prompt: its text becomes this agent's instructions. Nothing changes until you choose “Use it”.
      </p>
      <UButton
        label="Pick a prompt"
        icon="i-lucide-scroll-text"
        @click="showPicker = true"
      />
    </div>

    <UAlert
      v-else-if="linkedId && !pending && promptGone"
      color="error"
      variant="subtle"
      icon="i-lucide-circle-x"
      title="Its prompt can't be opened"
      description="It was deleted or you no longer have access — its runs stop until you pick another prompt or stop using it."
      :actions="[
        { label: 'Pick another', color: 'neutral', variant: 'outline', onClick: () => { showPicker = true } },
        { label: 'Stop using it', color: 'neutral', variant: 'ghost', onClick: () => { useEarlier() } }
      ]"
    />

    <template v-else-if="prompt">
      <UAlert
        v-if="pending"
        color="info"
        variant="subtle"
        icon="i-lucide-info"
        :title="`Fill in the values of “${pending.name}”`"
        description="Then choose “Use it”. Nothing changes for this agent before that."
      />

      <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
        <UIcon
          :name="prompt.icon"
          class="size-5 text-violet-700 dark:text-violet-300 shrink-0"
        />
        <NuxtLink
          :to="`/prompt-library/${prompt.id}`"
          class="text-sm font-semibold hover:underline"
        >
          {{ prompt.name }}
        </NuxtLink>
        <span class="text-xs text-toned">{{ prompt.org_id ? 'Organization' : 'Yours' }}</span>
        <div class="flex-1" />
        <UButton
          label="Change"
          icon="i-lucide-replace"
          size="xs"
          color="neutral"
          variant="outline"
          @click="showPicker = true"
        />
        <UButton
          v-if="pending"
          label="Cancel"
          size="xs"
          color="neutral"
          variant="ghost"
          @click="pending = null"
        />
      </div>

      <UFormField
        label="Version"
        :help="pinned ? 'A new release doesn\'t change this agent.' : 'A release changes this agent from its next run.'"
      >
        <USelect
          :model-value="pinned ?? 0"
          :items="versionItems"
          class="w-full sm:w-96"
          @update:model-value="(v: number) => pinned = v || null"
        />
      </UFormField>
      <UAlert
        v-if="newer"
        color="neutral"
        variant="outline"
        icon="i-lucide-arrow-up-circle"
        :title="`v${prompt.current_version} is live; this agent stays on v${pinned}.`"
        :actions="[{ label: 'Follow live', color: 'neutral', variant: 'outline', onClick: () => { pinned = null } }]"
      />

      <div
        v-if="applies?.variables.length"
        class="space-y-3"
      >
        <p class="text-sm font-medium">
          Values
        </p>
        <UFormField
          v-for="v in applies.variables"
          :key="v.name"
          :label="v.name"
          :required="v.required"
          :help="v.description || (v.default ? `Empty: “${v.default}”` : v.example ? `For example: ${v.example}` : undefined)"
          :error="fieldError?.name === v.name ? fieldError.message : undefined"
          :ui="{ label: 'font-mono' }"
        >
          <PromptValueInput
            v-model="values[v.name]"
            :variable="v"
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

      <div>
        <UButton
          :label="showRendered ? 'Hide what the agent receives' : 'What the agent receives'"
          :icon="showRendered ? 'i-lucide-chevron-down' : 'i-lucide-chevron-right'"
          size="xs"
          color="neutral"
          variant="link"
          class="px-0"
          :aria-expanded="showRendered"
          @click="showRendered = !showRendered"
        />
        <PromptLiveContent
          v-if="showRendered"
          :content="rendered"
          max-height="16rem"
          class="mt-2"
        />
      </div>

      <div class="flex flex-wrap items-center gap-2 pt-3 border-t border-default">
        <UButton
          v-if="!pending"
          label="Detach — copy into this agent"
          icon="i-lucide-unlink"
          size="sm"
          color="neutral"
          variant="ghost"
          @click="askStop = true"
        />
        <div class="flex-1" />
        <UButton
          :label="pending ? 'Use it' : 'Save values'"
          :icon="pending ? 'i-lucide-check' : 'i-lucide-save'"
          size="sm"
          :loading="updateAgent.isPending.value"
          @click="save"
        />
      </div>
    </template>

    <USkeleton
      v-else
      class="h-32 rounded-lg"
    />

    <PromptPickerModal
      v-model:open="showPicker"
      :agent-org-id="agentOrgId"
      :current-id="linkedId"
      @pick="pick"
    />

    <UModal
      v-model:open="askStop"
      title="Write this agent's instructions here instead?"
      description="Choose what its instructions become."
    >
      <template #body>
        <div class="primary-aa space-y-3">
          <button
            type="button"
            class="w-full text-left rounded-xl border border-default p-4 hover:bg-elevated focus-visible:outline-2 focus-visible:outline-primary"
            :disabled="detach.isPending.value"
            @click="doDetach"
          >
            <span class="block text-sm font-semibold">Detach — copy the prompt's text into this agent</span>
            <span class="block text-sm text-toned mt-1">It keeps working exactly as now; you edit its instructions here from then on.</span>
          </button>
          <button
            type="button"
            class="w-full text-left rounded-xl border border-default p-4 hover:bg-elevated focus-visible:outline-2 focus-visible:outline-primary"
            :disabled="updateAgent.isPending.value"
            @click="useEarlier"
          >
            <span class="block text-sm font-semibold">Go back to its earlier instructions</span>
            <span class="block text-sm text-toned mt-1">The text it had before it used the prompt.</span>
          </button>
        </div>
      </template>
    </UModal>
  </div>
</template>
