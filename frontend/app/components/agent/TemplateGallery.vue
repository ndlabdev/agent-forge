<script setup lang="ts">
import type { AgentTemplateOut } from '~/types/agent-template'
import { useTemplatesQuery, useCloneTemplateMutation } from '~/queries/useTemplates'
import { MODEL_LABELS } from '~/utils/constants'

const emit = defineEmits<{
  select: [template: AgentTemplateOut]
}>()

const toast = useToast()
const { data, isLoading } = useTemplatesQuery()
const cloneTemplate = useCloneTemplateMutation()

const templates = computed(() => data.value?.data ?? [])

async function onClone(e: Event, template: AgentTemplateOut) {
  e.stopPropagation()
  try {
    const res = await cloneTemplate.mutateAsync(template.id)
    toast.add({ title: `"${template.name}" agent created`, color: 'success' })
    await navigateTo(`/agents/${res.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to clone template.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const CATEGORY_LABELS: Record<string, string> = {
  writing: 'Writing',
  development: 'Development',
  data: 'Data',
  communication: 'Communication',
  research: 'Research',
}
</script>

<template>
  <div class="space-y-4">
    <div>
      <h3 class="text-lg font-semibold">
        Start from a template
      </h3>
      <p class="text-sm text-muted mt-1">
        Choose a pre-configured template to get started quickly, or create from scratch.
      </p>
    </div>

    <div
      v-if="isLoading"
      class="grid grid-cols-1 sm:grid-cols-2 gap-4"
    >
      <USkeleton
        v-for="i in 4"
        :key="i"
        class="h-36 rounded-lg"
      />
    </div>

    <div
      v-else
      class="grid grid-cols-1 sm:grid-cols-2 gap-4"
    >
      <UCard
        v-for="t in templates"
        :key="t.id"
        class="cursor-pointer hover:ring-2 hover:ring-primary-500 transition-all"
        @click="emit('select', t)"
      >
        <div class="space-y-2">
          <div class="flex items-center gap-2">
            <UIcon
              :name="t.icon"
              class="w-5 h-5 text-primary"
            />
            <span class="font-semibold text-sm">{{ t.name }}</span>
            <UBadge
              color="neutral"
              variant="subtle"
              size="xs"
              class="ml-auto"
            >
              {{ CATEGORY_LABELS[t.category] ?? t.category }}
            </UBadge>
          </div>

          <p class="text-xs text-muted line-clamp-2">
            {{ t.description }}
          </p>

          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 flex-wrap">
              <UBadge
                v-for="tool in t.tools"
                :key="tool"
                color="primary"
                variant="subtle"
                size="xs"
              >
                {{ tool.replace('_', ' ') }}
              </UBadge>
              <span
                v-if="t.model_preference !== 'auto'"
                class="text-xs text-muted"
              >
                {{ MODEL_LABELS[t.model_preference] ?? t.model_preference }}
              </span>
            </div>

            <UTooltip text="Quick create without customizing">
              <UButton
                icon="i-lucide-copy-plus"
                size="xs"
                color="neutral"
                variant="ghost"
                :loading="cloneTemplate.isPending.value && cloneTemplate.variables.value === t.id"
                @click="onClone($event, t)"
              />
            </UTooltip>
          </div>
        </div>
      </UCard>
    </div>
  </div>
</template>
