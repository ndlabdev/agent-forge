<script setup lang="ts">
import type { KnowledgeSource } from '~/types/run'

defineProps<{
  sources: KnowledgeSource[]
}>()

const expanded = ref<string | null>(null)

function toggle(id: string) {
  expanded.value = expanded.value === id ? null : id
}
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden">
    <div class="flex items-center gap-2 px-5 py-3 border-b border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50">
      <UIcon
        name="i-lucide-book-open-check"
        class="w-4 h-4 text-primary"
      />
      <h3 class="text-sm font-semibold">
        Sources
      </h3>
      <span class="text-[11px] text-muted ml-1">
        {{ sources.length }} cited from knowledge bases
      </span>
    </div>

    <ul class="divide-y divide-gray-100 dark:divide-gray-800">
      <li
        v-for="src in sources"
        :key="src.id"
      >
        <button
          type="button"
          class="w-full flex items-start gap-3 px-5 py-3 text-left hover:bg-gray-50 dark:hover:bg-gray-800/40 transition-colors"
          :aria-expanded="expanded === src.id"
          @click="toggle(src.id)"
        >
          <span class="shrink-0 mt-0.5 rounded bg-primary-50 dark:bg-primary-950/50 text-primary px-1.5 py-0.5 text-[11px] font-mono font-semibold">
            {{ src.id }}
          </span>
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium truncate">
              {{ src.title }}
            </p>
            <p
              class="text-xs text-muted mt-0.5"
              :class="expanded === src.id ? 'whitespace-pre-line' : 'line-clamp-2'"
            >
              {{ src.snippet }}
            </p>
          </div>
          <UIcon
            :name="expanded === src.id ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
            class="size-4 text-muted shrink-0 mt-0.5"
          />
        </button>
      </li>
    </ul>
  </div>
</template>
