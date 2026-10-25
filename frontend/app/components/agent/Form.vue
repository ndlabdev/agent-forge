<script setup lang="ts">
import type { AgentOut } from '~/types/agent'
import { agentSchema, type AgentForm } from '~/validations/agent'
import type { AgentDraft } from '~/types/eval'
import { useUserQuery } from '~/queries/useUser'
import { useSaveToLibraryMutation } from '~/queries/useAgents'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{
  initial?: Partial<AgentOut>
  loading?: boolean
  isEdit?: boolean
  // Offer to run a test suite with the form's settings before saving them.
  testable?: boolean
}>()

const emit = defineEmits<{
  submit: [data: AgentForm]
  test: [draft: AgentDraft]
}>()

// The settings that change the agent's answers, as they are in the form.
// (Its instructions from the Library aren't in the form: testing a prompt's
// draft is done from the prompt.)
function onTest() {
  emit('test', {
    ...(linked.value ? {} : { system_prompt: form.system_prompt }),
    model_preference: form.model_preference,
    tools: [...form.tools],
    max_steps: form.max_steps,
    max_budget: form.max_budget
  })
}

const { data: userData } = useUserQuery()
const isInOrg = computed(() => !!userData.value?.data?.active_org_id)
const { org, role: orgRole } = useOrgRole()
// A viewer only uses shared agents: they don't make the organization's (backend core/permissions).
const canMakeOrgAgent = computed(() => isInOrg.value && orgRole.value !== 'viewer')

const form = reactive<AgentForm>({
  name: props.initial?.name ?? '',
  description: props.initial?.description ?? '',
  system_prompt: props.initial?.system_prompt ?? '',
  model_preference: props.initial?.model_preference ?? 'auto',
  tools: props.initial?.tools ?? ['web_search'],
  max_steps: props.initial?.max_steps ?? 10,
  max_budget: props.initial?.max_budget ?? 0.50,
  is_public: props.initial?.is_public ?? false,
  org_agent: false
})

// Whose tools it may use: the organization's for its agent, else yours (backend core/org_scope).
// (An existing agent: whose it is. A new one: what you chose.)
const toolScope = computed<'personal' | 'org'>(() => (props.initial?.org_id || form.org_agent) ? 'org' : 'personal')
const { tools: catalogue } = useToolMaps(() => props.initial?.org_id)
const toast = useToast()
// Switching whose agent it is (when making one) drops the custom / MCP tools it can no longer use.
watch(toolScope, (scope) => {
  const scopeOf = new Map(catalogue.value.map(t => [t.name, t.scope]))
  const kept = form.tools.filter(name => !scopeOf.get(name) || scopeOf.get(name) === scope)
  if (kept.length !== form.tools.length) {
    const dropped = form.tools.filter(name => !kept.includes(name))
    form.tools = kept
    toast.add({
      title: 'Some tools were taken off',
      description: `${dropped.join(', ')} ${dropped.length > 1 ? 'are' : 'is'} not available to ${scope === 'org' ? 'the organization\'s' : 'your'} agents.`,
      color: 'warning'
    })
  }
})

// Load AI models from API
const { modelOptions } = useAIModelMaps()

// ── Instructions: written here, or from the Prompt Library (docs/PROMPT_LIBRARY_PLAN.md §8.6) ──
const agentId = computed(() => props.isEdit ? props.initial?.id : undefined)
const linked = computed(() => !!props.initial?.prompt_template_id)
const mode = ref<'own' | 'library'>(linked.value ? 'library' : 'own')
watch(linked, v => mode.value = v ? 'library' : 'own')
const linkCard = ref<{ openPicker: () => void, askStop: () => void } | null>(null)
const modeItems = [
  { label: 'Write here', value: 'own', icon: 'i-lucide-pen-line' },
  { label: 'Use from Library', value: 'library', icon: 'i-lucide-scroll-text' }
]
function setMode(v: string | number) {
  if (v === 'own' && linked.value) {
    linkCard.value?.askStop() // detach, or its earlier text: asked
    return
  }
  mode.value = v as 'own' | 'library'
  if (v === 'library' && !linked.value) nextTick(() => linkCard.value?.openPicker())
}
// ── Unsaved changes (docs/AGENTS_UI_PLAN.md A8) ──
// Leaving the page (or closing the tab) with edits asks first. Switching the
// agent's tabs keeps them (KeepAlive). The page marks them saved once it saved.
const snapshot = ref(JSON.stringify(form))
const dirty = computed(() => JSON.stringify(form) !== snapshot.value)
function markSaved() {
  snapshot.value = JSON.stringify(form)
}
// Back to what was saved (the sticky bar's Discard).
function discard() {
  Object.assign(form, JSON.parse(snapshot.value))
}
defineExpose({ markSaved, dirty })
const warnUnload = (e: BeforeUnloadEvent) => {
  if (dirty.value) e.preventDefault()
}
onMounted(() => window.addEventListener('beforeunload', warnUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', warnUnload))
onBeforeRouteLeave(() => !dirty.value || window.confirm('You have unsaved changes to this agent. Leave without saving?'))

// Instructions changed on the server (detached, restored): the form shows
// them — unless you were editing them.
watch(() => props.initial?.system_prompt, (now, before) => {
  if (form.system_prompt === (before ?? '')) {
    form.system_prompt = now ?? ''
    snapshot.value = JSON.stringify(form)
  }
})

// Save its instructions to the Library (the saved text — not unsaved edits).
const saveToLibrary = useSaveToLibraryMutation(() => agentId.value ?? '')
const showSave = ref(false)
const libName = ref('')
const unsavedPrompt = computed(() => form.system_prompt !== (props.initial?.system_prompt ?? ''))
function openSave() {
  libName.value = `${form.name || 'Agent'} instructions`.slice(0, 200)
  showSave.value = true
}
async function doSaveToLibrary() {
  try {
    await saveToLibrary.mutateAsync({ name: libName.value.trim() })
    showSave.value = false
    toast.add({ title: 'Saved to the Library', description: 'This agent now uses it. Edit it there; release a version to change the agent.', color: 'success' })
  } catch (err) {
    toast.add({ title: 'Couldn\'t save it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <UForm
    :schema="agentSchema"
    :state="form"
    class="space-y-5"
    @submit="emit('submit', { ...form })"
  >
    <UFormField
      id="cfg-basics"
      label="Agent Name"
      name="name"
      required
    >
      <UInput
        v-model="form.name"
        placeholder="My Research Agent"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Description"
      name="description"
    >
      <UTextarea
        v-model="form.description"
        placeholder="What does this agent do?"
        :rows="2"
        class="w-full"
      />
    </UFormField>

    <section
      v-if="agentId"
      id="cfg-instructions"
      class="primary-aa space-y-3"
      aria-labelledby="instructions-heading"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3
          id="instructions-heading"
          class="text-sm font-medium"
        >
          Instructions
        </h3>
        <UTabs
          :model-value="mode"
          :items="modeItems"
          :content="false"
          size="xs"
          :ui="{ trigger: 'data-[state=inactive]:text-toned' }"
          aria-label="Where its instructions come from"
          @update:model-value="setMode"
        />
      </div>
      <template v-if="mode === 'own'">
        <UFormField
          name="system_prompt"
          required
          :ui="{ label: 'sr-only' }"
          label="System prompt"
        >
          <AgentSystemPromptEditor v-model="form.system_prompt" />
        </UFormField>
        <div class="flex flex-wrap items-center gap-2 text-xs text-toned">
          <UButton
            label="Save to Library"
            icon="i-lucide-library"
            size="xs"
            color="neutral"
            variant="outline"
            :disabled="unsavedPrompt || !form.system_prompt.trim()"
            @click="openSave"
          />
          <span>{{ unsavedPrompt ? 'Save the agent first, then share its instructions.' : 'Reuse these instructions in other agents.' }}</span>
        </div>
      </template>
      <AgentPromptLink
        v-else
        ref="linkCard"
        :agent-id="agentId"
        :agent-org-id="initial?.org_id ?? null"
        @unlinked="mode = 'own'"
      />
    </section>
    <UFormField
      v-else
      label="System Prompt"
      name="system_prompt"
      required
    >
      <AgentSystemPromptEditor v-model="form.system_prompt" />
    </UFormField>

    <UModal
      v-model:open="showSave"
      title="Save these instructions to the Library"
      :description="initial?.org_id ? 'As your organization\'s prompt; this agent uses it from now on.' : 'As your prompt; this agent uses it from now on.'"
    >
      <template #body>
        <div class="primary-aa space-y-4">
          <UFormField
            label="Name"
            required
          >
            <UInput
              v-model="libName"
              class="w-full"
              maxlength="200"
            />
          </UFormField>
          <p class="text-sm text-toned">
            Nothing changes in how it answers: the same text, now from the Library. To change it later, edit the prompt and release a version.
          </p>
        </div>
      </template>
      <template #footer>
        <div class="primary-aa flex w-full justify-end gap-2">
          <UButton
            label="Cancel"
            color="neutral"
            variant="ghost"
            @click="showSave = false"
          />
          <UButton
            label="Save to Library"
            :disabled="!libName.trim()"
            :loading="saveToLibrary.isPending.value"
            @click="doSaveToLibrary"
          />
        </div>
      </template>
    </UModal>

    <UFormField
      id="cfg-model"
      label="Model"
      name="model_preference"
    >
      <USelect
        v-model="form.model_preference"
        :items="modelOptions"
        value-key="value"
        label-key="label"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Tools"
      name="tools"
    >
      <AgentToolPicker
        v-model="form.tools"
        :scope="toolScope"
        :org-id="props.initial?.org_id"
        :org-name="!props.initial?.org_id || props.initial.org_id === org?.id ? org?.name : null"
      />
    </UFormField>

    <div
      id="cfg-limits"
      class="grid grid-cols-2 gap-4"
    >
      <UFormField
        label="Max Steps"
        name="max_steps"
      >
        <UInput
          v-model.number="form.max_steps"
          type="number"
          :min="1"
          :max="50"
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Max Budget ($)"
        name="max_budget"
      >
        <UInput
          v-model.number="form.max_budget"
          type="number"
          :min="0.01"
          :max="10"
          :step="0.01"
          class="w-full"
        />
      </UFormField>
    </div>

    <UFormField
      v-if="canMakeOrgAgent && !isEdit"
      label="Whose agent"
      name="org_agent"
      :description="form.org_agent
        ? `${org?.name}'s: it runs on the organization's credits and uses its tools and secrets; it can be shared with members.`
        : 'Yours: it runs on your credits and uses your tools and secrets.'"
    >
      <div class="flex items-center gap-3">
        <USwitch
          v-model="form.org_agent"
          :aria-label="`The organization's agent (${org?.name ?? 'organization'})`"
        />
        <span class="text-sm">{{ form.org_agent ? org?.name : 'Yours' }}</span>
      </div>
    </UFormField>

    <!-- Editing: one bar for this form, stuck to the bottom while you scroll
         (docs/AGENTS_UI_PLAN.md Q4); the sections below save on their own. -->
    <div
      v-if="isEdit"
      class="sticky bottom-0 z-10 -mx-4 sm:-mx-6 px-4 sm:px-6 py-3 border-t border-default bg-default/95 backdrop-blur flex flex-wrap items-center gap-3"
      data-testid="agent-save-bar"
    >
      <span
        class="text-sm"
        :class="dirty ? 'font-medium' : 'text-toned'"
        role="status"
      >
        {{ dirty ? 'Unsaved changes' : 'All changes saved' }}
      </span>
      <div class="ml-auto flex flex-wrap gap-2">
        <UButton
          v-if="dirty"
          color="neutral"
          variant="ghost"
          label="Discard"
          @click="discard"
        />
        <UButton
          v-if="testable"
          color="neutral"
          variant="outline"
          icon="i-lucide-flask-conical"
          :disabled="!form.system_prompt.trim()"
          data-testid="agent-test-draft"
          label="Test before saving"
          @click="onTest"
        />
        <UButton
          type="submit"
          :loading="loading"
          :disabled="!dirty"
          label="Save Agent"
        />
      </div>
    </div>
    <div
      v-else
      class="flex justify-end gap-3 pt-2"
    >
      <UButton
        color="neutral"
        variant="outline"
        label="Cancel"
        @click="$router.back()"
      />
      <UButton
        type="submit"
        :loading="loading"
        label="Save Agent"
      />
    </div>
  </UForm>
</template>
