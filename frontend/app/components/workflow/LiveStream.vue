<script setup lang="ts">
const props = defineProps<{ workflowRunId: string }>()
const emit = defineEmits<{ done: [] }>()

const { events, isDone, isConnected } = useWorkflowWebSocket(props.workflowRunId)
const containerRef = ref<HTMLElement | null>(null)

watch(isDone, (val) => {
  if (val) emit('done')
})

watch(events, async () => {
  await nextTick()
  containerRef.value?.scrollTo({ top: containerRef.value.scrollHeight, behavior: 'smooth' })
}, { deep: true })
</script>

<template>
  <div class="space-y-3">
    <div class="flex items-center gap-2 text-sm">
      <span
        v-if="!isDone"
        class="flex items-center gap-1.5 text-violet-500"
      >
        <UIcon
          name="i-lucide-radio"
          class="w-4 h-4 animate-pulse"
        />
        {{ isConnected ? 'Live' : 'Connecting…' }}
      </span>
      <span
        v-else
        class="flex items-center gap-1.5 text-muted"
      >
        <UIcon
          name="i-lucide-check"
          class="w-4 h-4"
        />
        Completed
      </span>
    </div>

    <div
      ref="containerRef"
      class="max-h-60 sm:max-h-80 overflow-y-auto rounded-lg border border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-900 p-3 sm:p-4"
    >
      <WorkflowRunTimeline :events="events" />
      <p
        v-if="events.length === 0"
        class="text-sm text-muted italic"
      >
        Waiting for events…
      </p>
    </div>
  </div>
</template>
