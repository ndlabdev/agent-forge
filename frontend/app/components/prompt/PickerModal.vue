<script setup lang="ts">
import { usePromptsQuery } from '~/queries/usePromptTemplates'
import type { PromptTemplate } from '~/types/prompt'

const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{ pick: [template: PromptTemplate] }>()

const search = ref('')
const filters = computed(() => ({ search: search.value || undefined }))
const { data, isPending, refetch } = usePromptsQuery(filters)

watch(open, (v) => {
  if (v) {
    search.value = ''
    refetch()
  }
})

const templates = computed<PromptTemplate[]>(() => data.value?.data ?? [])
</script>

<template>
  <UModal
    v-model:open="open"
    title="Pick a prompt template"
    :ui="{ content: 'sm:max-w-2xl' }"
  >
    <template #body>
      <div class="space-y-3">
        <UInput
          v-model="search"
          placeholder="Search by name or description..."
          icon="i-lucide-search"
          autofocus
        />

        <div
          v-if="isPending"
          class="py-8 text-center text-sm text-muted"
        >
          Loading...
        </div>

        <div
          v-else-if="!templates.length"
          class="py-8 text-center text-sm text-muted"
        >
          No matching templates.
          <NuxtLink
            to="/prompt-library"
            class="text-primary hover:underline"
          >
            Create one →
          </NuxtLink>
        </div>

        <ul
          v-else
          class="divide-y divide-default border border-default rounded-lg max-h-96 overflow-y-auto"
        >
          <li
            v-for="t in templates"
            :key="t.id"
            class="px-3 py-2.5 hover:bg-elevated/40 cursor-pointer flex items-center justify-between gap-3"
            @click="() => { emit('pick', t); open = false }"
          >
            <div class="min-w-0 flex items-start gap-3">
              <UIcon
                :name="t.icon || 'i-lucide-file-text'"
                class="size-5 mt-0.5 text-violet-500 shrink-0"
              />
              <div class="min-w-0">
                <div class="text-sm font-semibold truncate">
                  {{ t.name }}
                </div>
                <div
                  v-if="t.description"
                  class="text-xs text-muted truncate"
                >
                  {{ t.description }}
                </div>
              </div>
            </div>
            <UBadge
              color="neutral"
              variant="subtle"
              size="xs"
            >
              v{{ t.current_version }}
            </UBadge>
          </li>
        </ul>
      </div>
    </template>
  </UModal>
</template>
