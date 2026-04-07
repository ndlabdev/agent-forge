<script setup lang="ts">
import { useAdminABTestDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  testId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminABTestDetailQuery(
  computed(() => props.testId ?? '')
)
const test = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!test.value) return []
  return [
    { label: 'Agent', value: test.value.agent_name },
    { label: 'Owner', value: test.value.owner_email },
    { label: 'Status', value: test.value.status },
    { label: 'Variants', value: String(test.value.variant_count) },
    { label: 'Tasks', value: String(test.value.task_count) },
    { label: 'Progress', value: `${test.value.completed_runs}/${test.value.total_runs} runs` },
    { label: 'Started', value: test.value.started_at ? formatDateTimeFull(test.value.started_at) : '-' },
    { label: 'Completed', value: test.value.completed_at ? formatDateTimeFull(test.value.completed_at) : '-' },
    { label: 'Created', value: formatDateTimeFull(test.value.created_at) }
  ]
})
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <h3 class="text-base font-semibold truncate">
          {{ test?.name || 'A/B Test Details' }}
        </h3>
        <UBadge
          v-if="test"
          :color="AB_TEST_STATUS_COLORS[test.status] || 'neutral'"
          variant="subtle"
          size="xs"
        >
          {{ test.status }}
        </UBadge>
      </div>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="space-y-3"
      >
        <USkeleton
          v-for="i in 6"
          :key="i"
          class="h-5 rounded"
        />
      </div>

      <div
        v-else-if="test"
        class="space-y-4"
      >
        <!-- Info grid -->
        <div class="grid grid-cols-2 gap-x-4 gap-y-2">
          <div
            v-for="item in infoItems"
            :key="item.label"
          >
            <p class="text-xs text-muted">
              {{ item.label }}
            </p>
            <p
              v-if="item.label !== 'Status'"
              class="text-sm font-medium truncate"
            >
              {{ item.value }}
            </p>
            <UBadge
              v-else
              :color="AB_TEST_STATUS_COLORS[test.status] || 'neutral'"
              variant="subtle"
              size="xs"
              class="mt-0.5"
            >
              {{ test.status }}
            </UBadge>
          </div>
        </div>

        <!-- Description -->
        <div v-if="test.description">
          <p class="text-xs text-muted mb-1">
            Description
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ test.description }}
          </div>
        </div>

        <!-- Error Message -->
        <div v-if="test.error_message">
          <p class="text-xs text-muted mb-1">
            Error Message
          </p>
          <div class="rounded-lg bg-error-50 dark:bg-error-900/20 p-3 text-sm text-error whitespace-pre-wrap break-words max-h-40 overflow-y-auto">
            {{ test.error_message }}
          </div>
        </div>

        <!-- Variants -->
        <div v-if="test.variants && test.variants.length > 0">
          <p class="text-xs text-muted mb-1">
            Variants ({{ test.variants.length }})
          </p>
          <div class="space-y-2">
            <div
              v-for="variant in test.variants"
              :key="variant.id"
              class="rounded-lg bg-muted/30 p-3"
            >
              <p class="text-sm font-bold mb-1">
                {{ variant.name }}
              </p>
              <div class="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                <div>
                  <span class="text-xs text-muted">Model:</span>
                  <span class="ml-1">{{ variant.model || 'Default' }}</span>
                </div>
                <div>
                  <span class="text-xs text-muted">Success Rate:</span>
                  <span class="ml-1">{{ variant.success_rate != null ? `${(variant.success_rate * 100).toFixed(1)}%` : '-' }}</span>
                </div>
                <div>
                  <span class="text-xs text-muted">Avg Cost:</span>
                  <span class="ml-1">{{ variant.avg_cost != null ? formatCost(variant.avg_cost) : '-' }}</span>
                </div>
                <div>
                  <span class="text-xs text-muted">Runs:</span>
                  <span class="ml-1">{{ variant.total_runs }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          color="neutral"
          variant="outline"
          @click="$emit('close')"
        >
          Close
        </UButton>
      </div>
    </template>
  </UModal>
</template>
