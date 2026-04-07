<script setup lang="ts">
import { useAdminCustomToolDetailQuery } from '~/queries/useAdmin'

const props = defineProps<{
  open: boolean
  toolId: string | null
}>()

defineEmits<{
  close: []
}>()

const { data, isLoading } = useAdminCustomToolDetailQuery(
  computed(() => props.toolId ?? '')
)
const tool = computed(() => data.value?.data)

const infoItems = computed(() => {
  if (!tool.value) return []
  return [
    { label: 'Name', value: tool.value.name },
    { label: 'Display Name', value: tool.value.display_name },
    { label: 'Owner', value: tool.value.owner_email },
    { label: 'HTTP Method', value: tool.value.http_method },
    { label: 'Auth Type', value: tool.value.auth_type || 'None' },
    { label: 'Status', value: tool.value.is_active ? 'Active' : 'Disabled' },
    { label: 'Timeout', value: `${tool.value.timeout_seconds}s` },
    { label: 'Created', value: formatDateTimeFull(tool.value.created_at) },
    { label: 'Updated', value: tool.value.updated_at ? formatDateTimeFull(tool.value.updated_at) : '-' }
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
          {{ tool?.display_name || 'Custom Tool Details' }}
        </h3>
        <UBadge
          v-if="tool"
          :color="tool.is_active ? 'success' : 'error'"
          variant="subtle"
          size="xs"
        >
          {{ tool.is_active ? 'Active' : 'Disabled' }}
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
        v-else-if="tool"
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
              v-if="item.label === 'HTTP Method'"
              class="text-sm font-medium"
            >
              <UBadge
                color="info"
                variant="subtle"
                size="xs"
              >
                {{ item.value }}
              </UBadge>
            </p>
            <p
              v-else
              class="text-sm font-medium truncate"
            >
              {{ item.value }}
            </p>
          </div>
        </div>

        <!-- Description -->
        <div v-if="tool.description">
          <p class="text-xs text-muted mb-1">
            Description
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm whitespace-pre-wrap break-words max-h-32 overflow-y-auto">
            {{ tool.description }}
          </div>
        </div>

        <!-- URL Template -->
        <div v-if="tool.url_template">
          <p class="text-xs text-muted mb-1">
            URL Template
          </p>
          <div class="rounded-lg bg-muted/30 p-3 text-sm break-all">
            {{ tool.url_template }}
          </div>
        </div>

        <!-- Input Schema -->
        <div v-if="tool.input_schema">
          <p class="text-xs text-muted mb-1">
            Input Schema
          </p>
          <pre class="rounded-lg bg-muted/30 p-3 text-sm max-h-48 overflow-y-auto"><code>{{ JSON.stringify(tool.input_schema, null, 2) }}</code></pre>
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
