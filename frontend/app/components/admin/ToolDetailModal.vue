<script setup lang="ts">
import { useAdminToolDetailQuery } from '~/queries/useAdmin'
import { TOOL_CATEGORY_LABELS, TOOL_CATEGORY_ICONS, TOOL_CATEGORY_COLORS } from '~/utils/constants'

const props = defineProps<{
  open: boolean
  toolId: string | null
}>()

const emit = defineEmits<{
  close: []
}>()

const open = computed({
  get: () => props.open,
  set: (val) => { if (!val) emit('close') }
})

const { data, isLoading } = useAdminToolDetailQuery(
  computed(() => props.toolId ?? '')
)

const tool = computed(() => data.value?.data)
</script>

<template>
  <UModal
    v-model:open="open"
    title="Tool Details"
    :ui="{ content: 'sm:max-w-2xl' }"
  >
    <template #body>
      <div
        v-if="isLoading"
        class="space-y-4 p-4"
      >
        <USkeleton class="h-6 w-48" />
        <USkeleton class="h-4 w-full" />
        <USkeleton class="h-32 w-full" />
      </div>

      <div
        v-else-if="tool"
        class="space-y-5 p-4"
      >
        <!-- Header -->
        <div class="flex items-start gap-3">
          <div
            class="flex items-center justify-center size-10 rounded-lg shrink-0"
            :class="tool.is_active
              ? 'bg-primary-100 dark:bg-primary-900/30 text-primary'
              : 'bg-muted/50 text-muted'"
          >
            <UIcon
              :name="TOOL_CATEGORY_ICONS[tool.category] || 'i-lucide-wrench'"
              class="size-5"
            />
          </div>
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <h3 class="text-base font-semibold">
                {{ tool.display_name }}
              </h3>
              <UBadge
                :color="tool.is_active ? 'success' : 'error'"
                variant="subtle"
                size="xs"
              >
                {{ tool.is_active ? 'Active' : 'Inactive' }}
              </UBadge>
            </div>
            <p class="text-xs text-muted mt-0.5">
              {{ tool.name }}
            </p>
          </div>
        </div>

        <!-- Info grid -->
        <div class="grid grid-cols-2 gap-3">
          <div class="rounded-lg border border-default p-3">
            <p class="text-xs text-muted mb-1">
              Category
            </p>
            <div class="flex items-center gap-1.5">
              <UIcon
                :name="TOOL_CATEGORY_ICONS[tool.category] || 'i-lucide-folder'"
                class="size-3.5"
                :class="TOOL_CATEGORY_COLORS[tool.category] || 'text-muted'"
              />
              <span class="text-sm font-medium">
                {{ TOOL_CATEGORY_LABELS[tool.category] || tool.category }}
              </span>
            </div>
          </div>
          <div class="rounded-lg border border-default p-3">
            <p class="text-xs text-muted mb-1">
              Sort Order
            </p>
            <span class="text-sm font-medium tabular-nums">{{ tool.sort_order }}</span>
          </div>
          <div class="rounded-lg border border-default p-3">
            <p class="text-xs text-muted mb-1">
              Created
            </p>
            <span class="text-sm">{{ formatDateTimeShort(tool.created_at) }}</span>
          </div>
          <div class="rounded-lg border border-default p-3">
            <p class="text-xs text-muted mb-1">
              Updated
            </p>
            <span class="text-sm">{{ formatDateTimeShort(tool.updated_at) }}</span>
          </div>
        </div>

        <!-- Description -->
        <div>
          <p class="text-xs text-muted mb-1 font-medium">
            Description
          </p>
          <p class="text-sm leading-relaxed rounded-lg border border-default p-3 bg-muted/20">
            {{ tool.description }}
          </p>
        </div>

        <!-- Input Schema -->
        <div>
          <p class="text-xs text-muted mb-1 font-medium">
            Input Schema
          </p>
          <pre class="text-xs rounded-lg border border-default p-3 bg-muted/20 overflow-auto max-h-60">{{ JSON.stringify(tool.input_schema, null, 2) }}</pre>
        </div>

        <!-- Config -->
        <div v-if="tool.config && Object.keys(tool.config).length > 0">
          <p class="text-xs text-muted mb-1 font-medium">
            Config
          </p>
          <pre class="text-xs rounded-lg border border-default p-3 bg-muted/20 overflow-auto max-h-40">{{ JSON.stringify(tool.config, null, 2) }}</pre>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          label="Close"
          variant="outline"
          color="neutral"
          @click="emit('close')"
        />
      </div>
    </template>
  </UModal>
</template>
