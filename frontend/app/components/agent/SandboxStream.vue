<script setup lang="ts">
const props = defineProps<{ sandboxRunId: string }>()
const emit = defineEmits<{
  (e: 'done', data: Record<string, unknown>): void
}>()

const { events, isDone, isConnected, streamingText } = useSandboxWebSocket(props.sandboxRunId)
const containerRef = ref<HTMLElement | null>(null)

// Scroll on new events or streaming text — watch length instead of deep
watch([() => events.value.length, streamingText], async () => {
  await nextTick()
  containerRef.value?.scrollTo({ top: containerRef.value.scrollHeight, behavior: 'auto' })
})

// Done event is always the last one
const doneData = computed(() => {
  if (!isDone.value) return null
  const last = events.value[events.value.length - 1]
  return last?.event === 'done' ? last.data : null
})

watch(isDone, (val) => {
  if (val && doneData.value) {
    emit('done', doneData.value)
  }
})
</script>

<template>
  <div>
    <div class="flex items-center gap-2 text-sm mb-3">
      <template v-if="!isDone">
        <UIcon
          name="i-lucide-radio"
          class="w-4 h-4 text-blue-500 animate-pulse"
        />
        <span class="text-blue-500">
          {{ isConnected ? 'Running...' : 'Connecting...' }}
        </span>
      </template>
      <template v-else>
        <UIcon
          name="i-lucide-check"
          class="w-4 h-4 text-muted"
        />
        <span class="text-muted">Done</span>
        <UBadge
          v-if="doneData?.status"
          :color="doneData.status === 'success' ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ doneData.status }}
        </UBadge>
      </template>
    </div>

    <div
      ref="containerRef"
      class="max-h-80 overflow-y-auto rounded-lg border border-default bg-gray-50 dark:bg-gray-900 p-4"
    >
      <RunTimeline :events="events" />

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
        Waiting for events...
      </p>
    </div>

    <!-- Result -->
    <div
      v-if="isDone && doneData?.result"
      class="mt-4 p-4 rounded-lg border"
      :class="doneData.status === 'success'
        ? 'border-default bg-default'
        : 'border-red-200 dark:border-red-800 bg-red-50 dark:bg-red-950/30'"
    >
      <div class="flex items-center gap-1.5 mb-2">
        <UIcon
          :name="doneData.status === 'success' ? 'i-lucide-check-circle' : 'i-lucide-circle-x'"
          class="w-3.5 h-3.5"
          :class="doneData.status === 'success' ? 'text-muted' : 'text-red-500 dark:text-red-400'"
        />
        <p
          class="text-xs font-medium"
          :class="doneData.status === 'success' ? 'text-muted' : 'text-red-600 dark:text-red-400'"
        >
          {{ doneData.status === 'success' ? 'Result' : 'Error' }}
        </p>
      </div>
      <div
        class="text-sm whitespace-pre-wrap"
        :class="doneData.status === 'success' ? '' : 'text-red-700 dark:text-red-300'"
      >
        {{ doneData.result }}
      </div>
    </div>
  </div>
</template>
