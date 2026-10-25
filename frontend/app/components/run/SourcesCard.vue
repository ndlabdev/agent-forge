<script setup lang="ts">
import type { KnowledgeSource } from '~/types/run'
import { sourceLink } from '~/utils/kb'

defineProps<{
  sources: KnowledgeSource[]
}>()

const expanded = ref<string | null>(null)

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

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
        {{ sources.length }} cited
      </span>
    </div>

    <ul class="divide-y divide-gray-100 dark:divide-gray-800">
      <li
        v-for="src in sources"
        :key="src.id"
        class="flex items-start gap-3 px-5 py-3 hover:bg-gray-50 dark:hover:bg-gray-800/40 transition-colors"
      >
        <span class="shrink-0 mt-0.5 rounded bg-primary-50 dark:bg-primary-950/50 text-primary px-1.5 py-0.5 text-[11px] font-mono font-semibold">
          {{ src.id }}
        </span>
        <div class="flex-1 min-w-0">
          <button
            type="button"
            class="w-full text-left"
            :aria-expanded="expanded === src.id"
            @click="toggle(src.id)"
          >
            <p class="text-sm font-medium truncate">
              {{ src.title }}
            </p>
          </button>
          <a
            v-if="src.url"
            :href="src.url"
            target="_blank"
            rel="noopener noreferrer nofollow"
            class="inline-flex items-center gap-1 text-xs text-primary hover:underline max-w-full"
          >
            <UIcon
              name="i-lucide-external-link"
              class="size-3 shrink-0"
            />
            <span class="truncate">{{ hostOf(src.url) }}</span>
            <span
              v-if="src.section"
              class="text-muted shrink-0"
            >· {{ src.section }}</span>
          </a>
          <NuxtLink
            v-else-if="sourceLink(src)"
            :to="sourceLink(src)!"
            class="inline-flex items-center gap-1 text-xs text-primary hover:underline max-w-full"
            :aria-label="`Open ${src.id} in its knowledge base`"
          >
            <UIcon
              name="i-lucide-book-open"
              class="size-3 shrink-0"
            />
            <span class="truncate">Open the passage</span>
          </NuxtLink>
          <button
            type="button"
            class="block w-full text-left"
            :aria-expanded="expanded === src.id"
            @click="toggle(src.id)"
          >
            <p
              class="text-xs text-muted mt-0.5"
              :class="expanded === src.id ? 'whitespace-pre-line' : 'line-clamp-2'"
            >
              {{ src.snippet }}
            </p>
          </button>
        </div>
        <UButton
          :icon="expanded === src.id ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
          size="xs"
          variant="ghost"
          color="neutral"
          :aria-label="expanded === src.id ? 'Collapse source' : 'Expand source'"
          @click="toggle(src.id)"
        />
      </li>
    </ul>
  </div>
</template>
