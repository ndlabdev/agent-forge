<script setup lang="ts">
const props = defineProps<{ runId: string }>()
const emit = defineEmits<{ done: [] }>()

const { events, isDone, isConnected, streamingText } = useRunWebSocket(props.runId)
const containerRef = ref<HTMLElement | null>(null)

watch(isDone, (val) => {
  if (val) emit('done')
})

watch([() => events.value.length, streamingText], async () => {
  await nextTick()
  containerRef.value?.scrollTo({ top: containerRef.value.scrollHeight, behavior: 'auto' })
})
</script>

<template>
  <div class="space-y-3">
    <div class="flex items-center gap-2 text-sm">
      <span
        v-if="!isDone"
        class="flex items-center gap-1.5 text-blue-500"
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
      <RunTimeline :events="events" />

      <!-- Streaming text output -->
      <div
        v-if="streamingText"
        class="mt-3 text-sm whitespace-pre-wrap text-gray-700 dark:text-gray-300"
      >
        {{ streamingText }}<span class="inline-block w-1.5 h-4 ml-0.5 bg-blue-500 rounded-sm animate-pulse align-text-bottom" />
      </div>

      <p
        v-if="events.length === 0 && !streamingText"
        class="text-sm text-muted italic"
      >
        Waiting for events…
      </p>
    </div>
  </div>
</template>
