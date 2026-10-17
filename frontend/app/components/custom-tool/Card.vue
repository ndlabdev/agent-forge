<script setup lang="ts">
import type { CustomToolOut } from '~/types/custom-tool'

const props = defineProps<{ tool: CustomToolOut }>()
defineEmits<{ delete: [id: string] }>()

const timeAgo = computed(() => formatTimeAgo(props.tool.created_at))

const methodColor = computed(() => {
  const colors: Record<string, string> = {
    GET: 'success',
    POST: 'primary',
    PUT: 'warning',
    PATCH: 'warning',
    DELETE: 'error'
  }
  return (colors[props.tool.http_method] ?? 'neutral') as 'success' | 'primary' | 'warning' | 'error' | 'neutral'
})
</script>

<template>
  <div class="group relative flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700">
    <!-- Header -->
    <div class="flex items-start gap-3 p-4 pb-3">
      <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-primary-50 dark:bg-primary-950 shrink-0">
        <UIcon
          name="i-lucide-wrench"
          class="w-4.5 h-4.5 text-primary"
        />
      </div>

      <div class="flex-1 min-w-0">
        <NuxtLink
          :to="`/custom-tools/${tool.id}`"
          class="text-sm font-semibold truncate block hover:text-primary transition-colors"
        >
          {{ tool.display_name }}
        </NuxtLink>
        <div class="flex items-center gap-1.5 mt-1">
          <UBadge
            size="xs"
            :color="methodColor"
            variant="subtle"
          >
            {{ tool.http_method }}
          </UBadge>
          <UBadge
            v-if="tool.org_id"
            size="xs"
            color="warning"
            variant="subtle"
          >
            Organization
          </UBadge>
          <UBadge
            v-if="tool.has_auth"
            size="xs"
            color="info"
            variant="subtle"
          >
            Auth
          </UBadge>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex items-center gap-0.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
        <UTooltip
          arrow
          :text="tool.can_manage ? 'Edit' : 'View — only the organization\'s owner or an admin can change it'"
        >
          <UButton
            :to="`/custom-tools/${tool.id}`"
            :icon="tool.can_manage ? 'i-lucide-pencil' : 'i-lucide-eye'"
            size="xs"
            color="neutral"
            variant="ghost"
            :aria-label="tool.can_manage ? 'Edit tool' : 'View tool'"
          />
        </UTooltip>
        <UTooltip
          v-if="tool.can_manage"
          arrow
          text="Delete"
        >
          <UButton
            icon="i-lucide-trash-2"
            size="xs"
            color="error"
            variant="ghost"
            aria-label="Delete tool"
            @click="$emit('delete', tool.id)"
          />
        </UTooltip>
      </div>
    </div>

    <!-- Description -->
    <UTooltip
      v-if="tool.description"
      :text="tool.description"
      :delay-duration="500"
    >
      <p class="text-xs leading-4 text-muted px-4 pb-3 max-h-9 overflow-hidden line-clamp-2">
        {{ tool.description }}
      </p>
    </UTooltip>

    <!-- URL -->
    <div class="px-4 pb-3">
      <p class="text-[11px] text-muted truncate">
        {{ tool.url_template }}
      </p>
    </div>

    <!-- Footer -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800 text-xs text-muted mt-auto">
      <span class="">{{ tool.name }}</span>
      <UTooltip
        arrow
        :text="formatDateTime(tool.created_at)"
      >
        <span class="ml-auto">
          {{ timeAgo }}
        </span>
      </UTooltip>
    </div>
  </div>
</template>
