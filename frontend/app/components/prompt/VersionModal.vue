<script setup lang="ts">
import { usePromptVersionQuery } from '~/queries/usePromptTemplates'

/** One version's text and variables, read only. */
const props = defineProps<{ templateId: string, version: number | null, liveVersion: number }>()
const emit = defineEmits<{ close: [] }>()

const versionRef = computed(() => props.version)
const { data, isLoading } = usePromptVersionQuery(toRef(props, 'templateId'), versionRef)
const v = computed(() => data.value?.data ?? null)
</script>

<template>
  <UModal
    :open="version !== null"
    :title="`Version ${version}${version === liveVersion ? ' (live)' : v?.status === 'draft' ? ' (draft)' : ''}`"
    :description="v?.changelog || 'No note'"
    :ui="{ content: 'sm:max-w-3xl' }"
    @update:open="(o: boolean) => { if (!o) emit('close') }"
  >
    <template #body>
      <USkeleton
        v-if="isLoading"
        class="h-48 rounded-lg"
      />
      <div
        v-else-if="v"
        class="space-y-4"
      >
        <PromptLiveContent :content="v.content" />
        <div
          v-if="v.variables.length"
          class="text-sm"
        >
          <p class="font-medium mb-1.5">
            Variables
          </p>
          <ul class="space-y-1">
            <li
              v-for="x in v.variables"
              :key="x.name"
              class="text-toned"
            >
              <span class="font-mono text-default">{{ x.name }}</span>
              · {{ x.required ? 'required' : x.default ? `default “${x.default}”` : 'optional' }}
              <template v-if="x.description">
                — {{ x.description }}
              </template>
            </li>
          </ul>
        </div>
      </div>
    </template>
  </UModal>
</template>
