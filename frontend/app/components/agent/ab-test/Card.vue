<script setup lang="ts">
import type { ABTestOut } from '~/types/ab-test'

interface Props {
  test: ABTestOut
  startPending: boolean
  cancelPending: boolean
  deletePending: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  start: []
  cancel: []
  delete: []
  view: []
}>()

const isRunning = computed(() => props.test.status === 'running')
const isDraft = computed(() => props.test.status === 'draft')
const isTerminal = computed(() => !AB_TEST_ACTIVE_STATUSES.has(props.test.status))
const isFailed = computed(() => props.test.status === 'failed')

const progress = computed(() => {
  if (props.test.total_runs === 0) return 0
  return Math.round((props.test.completed_runs / props.test.total_runs) * 100)
})

const statusIcon = computed(() => AB_TEST_STATUS_ICONS[props.test.status] ?? 'i-lucide-file-edit')
</script>

<template>
  <div
    class="group rounded-xl border border-default bg-default p-4 transition-all hover:shadow-sm cursor-pointer"
    @click="emit('view')"
  >
    <div class="flex items-start gap-3">
      <!-- Status icon -->
      <div
        class="flex items-center justify-center size-10 rounded-lg shrink-0"
        :class="{
          'bg-gray-100 dark:bg-gray-800': isDraft,
          'bg-blue-50 dark:bg-blue-950/40': isRunning,
          'bg-green-50 dark:bg-green-950/40': test.status === 'completed',
          'bg-red-50 dark:bg-red-950/40': isFailed,
          'bg-amber-50 dark:bg-amber-950/40': test.status === 'cancelled'
        }"
      >
        <UIcon
          :name="statusIcon"
          class="size-5"
          :class="{
            'text-muted': isDraft,
            'text-blue-600 dark:text-blue-400': isRunning,
            'text-green-600 dark:text-green-400': test.status === 'completed',
            'text-red-500 dark:text-red-400': isFailed,
            'text-amber-600 dark:text-amber-400': test.status === 'cancelled'
          }"
        />
      </div>

      <!-- Content -->
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2">
          <h4 class="text-sm font-semibold truncate">
            {{ test.name }}
          </h4>
          <UBadge
            :color="AB_TEST_STATUS_COLORS[test.status] ?? 'neutral'"
            variant="subtle"
            size="xs"
          >
            {{ AB_TEST_STATUS_LABELS[test.status] ?? test.status }}
          </UBadge>
        </div>

        <p
          v-if="test.description"
          class="text-xs text-muted mt-0.5 line-clamp-1"
        >
          {{ test.description }}
        </p>

        <!-- Metadata -->
        <div class="flex items-center gap-3 mt-2 text-xs text-muted">
          <span class="inline-flex items-center gap-1">
            <UIcon
              name="i-lucide-git-branch"
              class="size-3"
            />
            {{ test.variant_count }} variants
          </span>
          <span class="inline-flex items-center gap-1">
            <UIcon
              name="i-lucide-list-checks"
              class="size-3"
            />
            {{ test.task_count }} tasks
          </span>
          <span class="inline-flex items-center gap-1">
            <UIcon
              name="i-lucide-play-circle"
              class="size-3"
            />
            {{ test.completed_runs }}/{{ test.total_runs }}
          </span>
          <span class="hidden sm:inline-flex items-center gap-1">
            <UIcon
              name="i-lucide-clock"
              class="size-3"
            />
            {{ formatTimeAgo(test.created_at) }}
          </span>
        </div>

        <!-- Progress bar -->
        <div
          v-if="isRunning"
          class="mt-2.5"
        >
          <UProgress
            :value="progress"
            size="xs"
            color="info"
          />
          <p class="text-[11px] text-muted mt-1 tabular-nums">
            {{ progress }}% complete
          </p>
        </div>

        <!-- Error message -->
        <div
          v-if="test.error_message"
          class="flex items-center gap-1.5 mt-2"
        >
          <UIcon
            name="i-lucide-alert-triangle"
            class="size-3 text-red-500 shrink-0"
          />
          <p class="text-xs text-red-500 dark:text-red-400 line-clamp-1">
            {{ test.error_message }}
          </p>
        </div>
      </div>

      <!-- Actions -->
      <div
        class="flex items-center gap-1 shrink-0"
        @click.stop
      >
        <UButton
          v-if="isDraft"
          icon="i-lucide-play"
          size="xs"
          color="primary"
          variant="soft"
          :loading="startPending"
          @click="emit('start')"
        >
          Start
        </UButton>

        <UButton
          v-if="isRunning"
          icon="i-lucide-square"
          size="xs"
          color="warning"
          variant="soft"
          :loading="cancelPending"
          @click="emit('cancel')"
        >
          Stop
        </UButton>

        <UButton
          v-if="isTerminal"
          icon="i-lucide-bar-chart-3"
          size="xs"
          color="neutral"
          variant="ghost"
          @click="emit('view')"
        >
          Results
        </UButton>

        <UButton
          v-if="!isRunning"
          icon="i-lucide-trash-2"
          size="xs"
          color="error"
          variant="ghost"
          :loading="deletePending"
          @click="emit('delete')"
        />
      </div>
    </div>
  </div>
</template>
