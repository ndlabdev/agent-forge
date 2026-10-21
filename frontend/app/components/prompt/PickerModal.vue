<script setup lang="ts">
import { usePromptQuery, usePromptsQuery } from '~/queries/usePromptTemplates'
import type { PromptTemplate } from '~/types/prompt'

/** Step 1 of using a Library prompt in an agent: pick one, seeing its live
 * text (docs/PROMPT_LIBRARY_PLAN.md §8.6). Only prompts the agent can use are
 * listed: an organization's agent, its organization's; a personal agent,
 * yours and your organization's. */
const props = defineProps<{ agentOrgId?: string | null, currentId?: string | null }>()
const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{ pick: [template: PromptTemplate] }>()

const search = ref('')
const searched = refDebounced(search, 300)
const filters = computed(() => ({ search: searched.value.trim() || undefined, sort: 'name' as const }))
const { data, isPending, refetch } = usePromptsQuery(filters)
const selected = ref<string | undefined>(undefined)

watch(open, (v) => {
  if (v) {
    search.value = ''
    selected.value = undefined
    refetch()
  }
})

const templates = computed<PromptTemplate[]>(() => (data.value?.data ?? []).filter(t =>
  props.agentOrgId ? t.org_id === props.agentOrgId : true))
const { data: detail, isFetching } = usePromptQuery(selected)
const chosen = computed(() => detail.value?.data ?? null)

function choose() {
  const t = templates.value.find(x => x.id === selected.value)
  if (!t) return
  emit('pick', t)
  open.value = false
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="Use a prompt from the Library"
    :description="agentOrgId ? 'Your organization\'s prompts — an organization\'s agent uses only those.' : 'Your prompts and your organization\'s.'"
    :ui="{ content: 'sm:max-w-4xl' }"
  >
    <template #body>
      <div class="primary-aa grid grid-cols-1 md:grid-cols-5 gap-4">
        <div class="md:col-span-2 space-y-2">
          <UInput
            v-model="search"
            placeholder="Search prompts"
            aria-label="Search prompts"
            icon="i-lucide-search"
            class="w-full"
            autofocus
          />
          <p
            v-if="isPending"
            class="py-6 text-center text-sm text-toned"
          >
            Loading…
          </p>
          <p
            v-else-if="!templates.length"
            class="py-6 text-center text-sm text-toned"
          >
            No prompt here yet.
            <NuxtLink
              to="/prompt-library/new"
              class="text-primary hover:underline"
            >Write one</NuxtLink>
          </p>
          <ul
            v-else
            class="space-y-1 max-h-96 overflow-y-auto pr-1"
            aria-label="Prompts"
          >
            <li
              v-for="t in templates"
              :key="t.id"
            >
              <button
                type="button"
                class="w-full text-left rounded-lg px-3 py-2 flex items-start gap-2.5 hover:bg-elevated focus-visible:outline-2 focus-visible:outline-primary"
                :class="selected === t.id ? 'bg-elevated ring-1 ring-primary' : ''"
                :aria-pressed="selected === t.id"
                @click="selected = t.id"
                @dblclick="selected = t.id; choose()"
              >
                <UIcon
                  :name="t.icon || 'i-lucide-file-text'"
                  class="size-5 mt-0.5 text-violet-700 dark:text-violet-300 shrink-0"
                />
                <span class="min-w-0">
                  <span class="block text-sm font-semibold truncate">{{ t.name }}</span>
                  <span class="block text-xs text-toned truncate">
                    {{ t.org_id ? (t.org_name || 'Organization') : 'Yours' }} · v{{ t.current_version }}<template v-if="t.id === currentId"> · in use</template><template v-if="t.live_variables?.length"> · {{ t.live_variables.length }} value{{ t.live_variables.length > 1 ? 's' : '' }} to fill in</template>
                  </span>
                </span>
              </button>
            </li>
          </ul>
        </div>
        <div class="md:col-span-3 min-h-48">
          <p
            v-if="!selected"
            class="h-full flex items-center justify-center text-sm text-toned rounded-xl border border-dashed border-default p-6 text-center"
          >
            Pick a prompt to see its text.
          </p>
          <USkeleton
            v-else-if="isFetching && !chosen"
            class="h-48 rounded-lg"
          />
          <div
            v-else-if="chosen"
            class="space-y-2"
          >
            <p class="text-sm font-semibold">
              {{ chosen.name }} · live v{{ chosen.current_version }}
            </p>
            <p
              v-if="chosen.description"
              class="text-sm text-toned"
            >
              {{ chosen.description }}
            </p>
            <PromptLiveContent
              :content="chosen.current.content"
              max-height="18rem"
            />
          </div>
        </div>
      </div>
    </template>
    <template #footer>
      <div class="primary-aa flex w-full justify-end gap-2">
        <UButton
          label="Cancel"
          color="neutral"
          variant="ghost"
          @click="open = false"
        />
        <UButton
          label="Use this prompt"
          icon="i-lucide-arrow-right"
          :disabled="!selected || selected === currentId"
          @click="choose"
        />
      </div>
    </template>
  </UModal>
</template>
