<script setup lang="ts">
import type { PromptTemplate } from '~/types/prompt'

defineProps<{
  template: PromptTemplate
}>()

defineEmits<{
  edit: []
  delete: []
  publish: []
  unpublish: []
}>()
</script>

<template>
  <div class="group relative flex flex-col rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 transition-all hover:shadow-md hover:border-gray-300 dark:hover:border-gray-700">
    <!-- Header -->
    <div class="flex items-start gap-3 p-4 pb-3">
      <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-violet-50 dark:bg-violet-950 shrink-0">
        <UIcon
          :name="template.icon || 'i-lucide-file-text'"
          class="w-4.5 h-4.5 text-violet-600 dark:text-violet-400"
        />
      </div>

      <div class="flex-1 min-w-0">
        <NuxtLink
          :to="`/prompt-library/${template.id}`"
          class="text-sm font-semibold truncate block hover:text-primary transition-colors"
        >
          {{ template.name }}
        </NuxtLink>
        <div class="flex items-center gap-1.5 mt-1 flex-wrap">
          <UBadge
            size="xs"
            color="neutral"
            variant="subtle"
          >
            v{{ template.current_version }}
          </UBadge>
          <UBadge
            v-if="template.org_id"
            size="xs"
            color="warning"
            variant="subtle"
          >
            Organization
          </UBadge>
          <UBadge
            v-if="template.is_public"
            size="xs"
            color="success"
            variant="subtle"
          >
            Public
          </UBadge>
        </div>
      </div>

      <!-- Actions: yours; an organization's, for its owner and admins -->
      <div
        v-if="template.can_manage !== false"
        class="flex items-center gap-0.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity"
      >
        <UTooltip
          arrow
          text="Edit"
        >
          <UButton
            icon="i-lucide-pencil"
            size="xs"
            color="neutral"
            variant="ghost"
            aria-label="Edit prompt"
            @click="$emit('edit')"
          />
        </UTooltip>
        <UTooltip
          arrow
          :text="template.is_public ? 'Unpublish' : 'Publish to marketplace'"
        >
          <UButton
            :icon="template.is_public ? 'i-lucide-globe-lock' : 'i-lucide-globe'"
            size="xs"
            color="neutral"
            variant="ghost"
            :aria-label="template.is_public ? 'Unpublish prompt' : 'Publish prompt'"
            @click="template.is_public ? $emit('unpublish') : $emit('publish')"
          />
        </UTooltip>
        <UTooltip
          arrow
          text="Delete"
        >
          <UButton
            icon="i-lucide-trash-2"
            size="xs"
            color="error"
            variant="ghost"
            aria-label="Delete prompt"
            @click="$emit('delete')"
          />
        </UTooltip>
      </div>
    </div>

    <!-- Description -->
    <UTooltip
      v-if="template.description"
      :text="template.description"
      :delay-duration="500"
    >
      <p class="text-xs leading-4 text-muted px-4 pb-3 max-h-9 overflow-hidden line-clamp-2">
        {{ template.description }}
      </p>
    </UTooltip>

    <!-- Tags -->
    <div
      v-if="template.tags.length > 0"
      class="flex items-center gap-1.5 px-4 pb-3 flex-wrap"
    >
      <span
        v-for="tag in template.tags.slice(0, 3)"
        :key="tag"
        class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-gray-100 dark:bg-gray-800 text-[11px] text-muted font-medium"
      >
        <UIcon
          name="i-lucide-hash"
          class="w-2.5 h-2.5"
        />
        {{ tag }}
      </span>
      <UTooltip
        v-if="template.tags.length > 3"
        arrow
        :text="template.tags.slice(3).join(', ')"
      >
        <span class="text-[11px] text-muted cursor-default">
          +{{ template.tags.length - 3 }}
        </span>
      </UTooltip>
    </div>

    <!-- Spacer pushes footer down -->
    <div class="flex-1" />

    <!-- Footer stats -->
    <div class="flex items-center gap-4 px-4 py-2.5 border-t border-gray-100 dark:border-gray-800 text-xs text-muted mt-auto">
      <UTooltip
        arrow
        text="Times used by agents"
      >
        <span class="flex items-center gap-1">
          <UIcon
            name="i-lucide-play"
            class="w-3.5 h-3.5"
          />
          {{ template.use_count.toLocaleString() }}
        </span>
      </UTooltip>
      <UTooltip
        arrow
        text="Clones from marketplace"
      >
        <span class="flex items-center gap-1">
          <UIcon
            name="i-lucide-copy"
            class="w-3.5 h-3.5"
          />
          {{ template.clone_count.toLocaleString() }}
        </span>
      </UTooltip>
      <UTooltip
        arrow
        :text="`Updated ${formatDateTime(template.updated_at)}`"
      >
        <span class="ml-auto">
          {{ formatTimeAgo(template.updated_at) }}
        </span>
      </UTooltip>
    </div>
  </div>
</template>
