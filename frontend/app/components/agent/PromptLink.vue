<script setup lang="ts">
import { usePromptQuery, useUpdatePromptMutation } from '~/queries/usePromptTemplates'
import { useUpdateAgentMutation, useAgentQuery } from '~/queries/useAgents'
import type { PromptTemplate } from '~/types/prompt'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string }>()

const toast = useToast()

const { data: agentData, refetch: refetchAgent } = useAgentQuery(() => props.agentId)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
useUpdatePromptMutation()

const agent = computed(() => agentData.value?.data ?? null)
const linkedId = computed(() => agent.value?.prompt_template_id ?? null)

const { data: linkedData } = usePromptQuery(linkedId as Ref<string | undefined>)
const linked = computed(() => linkedData.value?.data ?? null)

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

watch([agent, linked], ([a, l]) => {
  if (!a || !l) return
  values.value = { ...(a.prompt_template_values || {}) }
  pinnedVersion.value = a.prompt_version_pinned ?? null
}, { immediate: true })

async function pickTemplate(t: PromptTemplate) {
  try {
    await updateAgent.mutateAsync({
      prompt_template_id: t.id,
      prompt_version_pinned: null,
      prompt_template_values: {}
    })
    toast.add({ title: `Linked “${t.name}”`, color: 'success' })
    await refetchAgent()
  } catch (err) {
    toast.add({ title: 'Link failed', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function saveValues() {
  try {
    await updateAgent.mutateAsync({
      prompt_template_values: values.value,
      prompt_version_pinned: pinnedVersion.value
    })
    toast.add({ title: 'Saved', color: 'success' })
  } catch (err) {
    toast.add({ title: 'Save failed', description: getErrorMessage(err, ''), color: 'error' })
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
  <div class="rounded-xl border border-default bg-default p-5 space-y-4">
    <div class="flex items-start justify-between gap-3">
      <div>
        <h3 class="text-sm font-semibold">
          Prompt Library
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Link a reusable template instead of (or alongside) the inline system prompt.
          When linked, the engine renders the template at runtime.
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

    <div
      v-if="linkedId && !linked"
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
          <UIcon :name="linked.icon" class="size-5 text-violet-500 shrink-0" />
          <NuxtLink
            :to="`/prompt-library/${linked.id}`"
            class="text-sm font-semibold truncate hover:underline"
          >
            {{ linked.name }}
          </NuxtLink>
          <UBadge color="neutral" variant="subtle" size="xs">
            v{{ pinnedVersion ?? linked.current_version }}
          </UBadge>
          <UBadge
            v-if="!pinnedVersion"
            color="success"
            variant="subtle"
            size="xs"
          >
            Auto-updates
          </UBadge>
        </div>
        <div class="flex items-center gap-1 shrink-0">
          <UTooltip text="Pick a different template">
            <UButton
              icon="i-lucide-replace"
              variant="ghost"
              color="neutral"
              size="xs"
              @click="showPicker = true"
            />
          </UTooltip>
          <UTooltip text="Unlink">
            <UButton
              icon="i-lucide-unlink"
              variant="ghost"
              color="error"
              size="xs"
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
        <UFormField label="Version pinning" name="pinnedVersion">
          <div class="flex items-center gap-3">
            <USwitch
              :model-value="pinnedVersion !== null"
              @update:model-value="(v: boolean) => pinnedVersion = v ? linked!.current_version : null"
            />
            <span class="text-xs text-muted">
              {{ pinnedVersion !== null
                ? `Pinned to v${pinnedVersion} — agent won&apos;t auto-update`
                : `Always use latest (currently v${linked.current_version})` }}
            </span>
          </div>
        </UFormField>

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
          >
            <template #label>
              <span class="font-mono text-xs">{{ v.name }}</span>
            </template>
            <template v-if="v.description" #help>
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

        <div class="flex justify-end pt-3 border-t border-default">
          <UButton
            type="submit"
            label="Save link settings"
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
      title="Unlink prompt template?"
      description="The agent will revert to its inline system prompt for future runs."
      confirm-label="Unlink"
      confirm-color="warning"
      :loading="updateAgent.isPending.value"
      @close="showUnlinkConfirm = false"
      @confirm="unlink"
    />
  </div>
</template>
