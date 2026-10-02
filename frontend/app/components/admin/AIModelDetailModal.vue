<script setup lang="ts">
import { useAdminAIModelDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  modelId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminAIModelDetailQuery(
  computed(() => props.modelId ?? '')
)
const model = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!model.value) return []
  return [
    { label: 'Model ID', value: model.value.model_id },
    { label: 'Display Name', value: model.value.display_name },
    { label: 'Provider', value: model.value.provider },
    { label: 'Credit Cost', value: model.value.credit_cost },
    { label: 'Input Price', value: `$${model.value.input_price}/1M tokens` },
    { label: 'Output Price', value: `$${model.value.output_price}/1M tokens` },
    { label: 'Cache Read Price', value: model.value.cache_read_price == null ? 'Provider default' : `$${model.value.cache_read_price}/1M tokens` },
    { label: 'Cache Write Price', value: model.value.cache_write_price == null ? 'Provider default' : `$${model.value.cache_write_price}/1M tokens` },
    { label: 'Free Tier', value: model.value.is_free_tier ? 'Yes' : 'No' },
    { label: 'Context Window', value: formatNumber(model.value.context_window) },
    { label: 'Max Output', value: formatNumber(model.value.max_output_tokens) },
    { label: 'Status', value: model.value.is_active ? 'Active' : 'Disabled' },
    { label: 'Sort Order', value: model.value.sort_order },
    { label: 'Created', value: formatDateTimeFull(model.value.created_at) },
    { label: 'Updated', value: formatDateTimeFull(model.value.updated_at) }
  ]
})

const capabilities = computed(() => {
  if (!model.value) return []
  const caps = []
  if (model.value.supports_tools) caps.push('Tools')
  if (model.value.supports_vision) caps.push('Vision')
  if (model.value.supports_streaming) caps.push('Streaming')
  return caps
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
          {{ model?.display_name || 'Model Details' }}
        </h3>
        <UBadge
          v-if="model"
          :color="model.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ model.is_active ? 'Active' : 'Disabled' }}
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
        v-else-if="model"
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
            <p class="text-sm font-medium truncate">
              {{ item.value }}
            </p>
          </div>
        </div>

        <!-- Capabilities -->
        <div v-if="capabilities.length > 0">
          <p class="text-xs text-muted mb-1">
            Capabilities
          </p>
          <div class="flex flex-wrap gap-1.5">
            <UBadge
              v-for="cap in capabilities"
              :key="cap"
              color="neutral"
              variant="subtle"
              size="xs"
            >
              {{ cap }}
            </UBadge>
          </div>
        </div>

        <!-- Description -->
        <div v-if="model.description">
          <p class="text-xs text-muted mb-1">
            Description
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ model.description }}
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
