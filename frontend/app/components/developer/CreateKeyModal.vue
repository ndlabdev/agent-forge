<script setup lang="ts">
import { platformKeySchema, type PlatformKeyForm } from '~/validations/platform-key'
import { useAgentsQuery } from '~/queries/useAgents'

defineProps<{
  open: boolean
  loading: boolean
}>()

const emit = defineEmits<{
  close: []
  submit: [form: PlatformKeyForm]
}>()

const state = reactive<PlatformKeyForm>({
  name: '',
  scopes: [...VALID_SCOPES],
  expires_in_days: null,
  agent_ids: null
})

// MCP / A2A: all agents opened to them, or only some
const { data: agentPages } = useAgentsQuery()
const agentItems = computed(() =>
  (agentPages.value?.pages ?? []).flatMap(p => p.data ?? []).map(a => ({ label: a.name, value: a.id }))
)
const limitAgents = ref(false)
watch(limitAgents, (on) => {
  state.agent_ids = on ? [] : null
})

const expirationOptions = [
  { label: 'No expiration', value: null },
  { label: '30 days', value: 30 },
  { label: '60 days', value: 60 },
  { label: '90 days', value: 90 },
  { label: '180 days', value: 180 },
  { label: '365 days', value: 365 }
]

function onSubmit() {
  emit('submit', { ...state })
}

function resetForm() {
  state.name = ''
  state.scopes = [...VALID_SCOPES]
  state.expires_in_days = null
  state.agent_ids = null
  limitAgents.value = false
}
</script>

<template>
  <UModal
    :open="open"
    @update:open="val => { if (!val) emit('close') }"
    @after:leave="resetForm"
  >
    <template #header>
      <div class="flex items-center gap-3">
        <div class="flex items-center justify-center size-10 rounded-xl bg-primary-50 dark:bg-primary-950/40">
          <UIcon
            name="i-lucide-key-round"
            class="size-5 text-primary"
          />
        </div>
        <div>
          <h3 class="text-base font-semibold">
            Create API Key
          </h3>
          <p class="text-xs text-muted mt-0.5">
            Generate a key for programmatic access
          </p>
        </div>
      </div>
    </template>

    <template #body>
      <UForm
        :schema="platformKeySchema"
        :state="state"
        class="space-y-5"
        @submit="onSubmit"
      >
        <UFormField
          label="Key Name"
          name="name"
          required
        >
          <UInput
            v-model="state.name"
            placeholder="e.g. CI Pipeline, Local Dev"
            autofocus
            class="w-full"
          />
        </UFormField>

        <UFormField
          label="Scopes"
          name="scopes"
          required
        >
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <label
              v-for="scope in VALID_SCOPES"
              :key="scope"
              class="flex items-center gap-2.5 rounded-lg border border-default px-3 py-2.5 cursor-pointer hover:bg-muted/30 transition-colors"
              :class="state.scopes.includes(scope) ? 'bg-primary-50/50 dark:bg-primary-950/20 border-primary/30' : ''"
            >
              <UCheckbox
                :model-value="state.scopes.includes(scope)"
                @update:model-value="checked => {
                  if (checked) state.scopes.push(scope)
                  else state.scopes = state.scopes.filter(s => s !== scope)
                }"
              />
              <div>
                <span class="text-sm font-medium">{{ SCOPE_LABELS[scope] }}</span>
                <span class="text-xs text-muted ml-1.5">{{ scope }}</span>
              </div>
            </label>
          </div>
        </UFormField>

        <UFormField
          label="Expiration"
          name="expires_in_days"
        >
          <USelect
            v-model="state.expires_in_days"
            :items="expirationOptions"
            value-key="value"
            class="w-full"
          />
        </UFormField>

        <UFormField
          label="Agents (MCP / A2A)"
          name="agent_ids"
          description="Which agents this key can call from MCP clients and other agents."
        >
          <div class="space-y-2">
            <URadioGroup
              :model-value="limitAgents ? 'some' : 'all'"
              :items="[
                { label: 'Every agent opened to MCP / A2A', value: 'all' },
                { label: 'Only these agents', value: 'some' }
              ]"
              @update:model-value="v => limitAgents = v === 'some'"
            />
            <USelectMenu
              v-if="limitAgents"
              :model-value="state.agent_ids ?? []"
              :items="agentItems"
              value-key="value"
              multiple
              placeholder="Select agents"
              class="w-full"
              @update:model-value="(v: string[]) => state.agent_ids = v"
            />
          </div>
        </UFormField>

        <div class="flex justify-end gap-2 pt-2">
          <UButton
            label="Cancel"
            color="neutral"
            variant="ghost"
            @click="emit('close')"
          />
          <UButton
            type="submit"
            label="Create Key"
            icon="i-lucide-plus"
            :loading="loading"
          />
        </div>
      </UForm>
    </template>
  </UModal>
</template>
