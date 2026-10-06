<script setup lang="ts">
import type { BrowserStep } from '~/types/run'

// What the Browser Agent did, step by step: action, page, screenshot.
const props = defineProps<{ runId: string, steps: BrowserStep[] }>()

const ACTION: Record<string, { label: string, icon: string }> = {
  navigate: { label: 'Opened', icon: 'i-lucide-globe' },
  click: { label: 'Clicked', icon: 'i-lucide-mouse-pointer-click' },
  type: { label: 'Typed', icon: 'i-lucide-keyboard' },
  select: { label: 'Selected', icon: 'i-lucide-list' },
  press: { label: 'Pressed', icon: 'i-lucide-corner-down-left' },
  scroll: { label: 'Scrolled', icon: 'i-lucide-arrow-down-up' },
  back: { label: 'Went back', icon: 'i-lucide-undo-2' },
  snapshot: { label: 'Read the page', icon: 'i-lucide-scan-text' },
  extract: { label: 'Read the whole page', icon: 'i-lucide-file-text' }
}
const host = (url: string) => {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}
const zoomed = ref<BrowserStep | null>(null)
const open = computed({
  get: () => !!zoomed.value,
  set: (v: boolean) => {
    if (!v) zoomed.value = null
  }
})
const shown = ref(6)
const visible = computed(() => props.steps.slice(0, shown.value))
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
    <div class="flex items-center gap-2 px-4 py-3 border-b border-default">
      <UIcon
        name="i-lucide-app-window"
        class="size-4 text-muted"
      />
      <h3 class="text-sm font-semibold">
        Browser
      </h3>
      <span class="text-xs text-muted">{{ steps.length }} action{{ steps.length === 1 ? '' : 's' }}</span>
    </div>
    <ol class="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-3">
      <li
        v-for="s in visible"
        :key="s.n"
        class="min-w-0 space-y-1.5"
      >
        <button
          v-if="s.screenshot"
          class="block w-full"
          :aria-label="`Enlarge step ${s.n}`"
          @click="zoomed = s"
        >
          <RunBrowserShot
            :run-id="runId"
            :file="s.screenshot"
            :alt="s.title"
          />
        </button>
        <p class="flex min-w-0 items-center gap-1.5 text-xs font-medium">
          <span class="shrink-0 tabular-nums text-muted">{{ s.n }}.</span>
          <UIcon
            :name="ACTION[s.action]?.icon || 'i-lucide-dot'"
            class="size-3.5 text-muted shrink-0"
          />
          <span class="shrink-0">{{ ACTION[s.action]?.label || s.action }}</span>
          <span
            v-if="s.detail"
            class="min-w-0 truncate font-normal text-muted"
            :title="s.detail"
          >{{ s.detail }}</span>
        </p>
        <p
          class="truncate text-[11px] text-muted"
          :title="s.url"
        >
          {{ host(s.url) }}<template v-if="s.title">
            · {{ s.title }}
          </template>
        </p>
      </li>
    </ol>
    <div
      v-if="steps.length > shown"
      class="px-4 pb-4"
    >
      <UButton
        size="xs"
        variant="ghost"
        @click="shown = steps.length"
      >
        Show all {{ steps.length }} actions
      </UButton>
    </div>
    <UModal
      v-model:open="open"
      :title="zoomed ? `${zoomed.n}. ${ACTION[zoomed.action]?.label || zoomed.action}` : ''"
      :description="zoomed?.url"
      :ui="{ content: 'sm:max-w-5xl' }"
    >
      <template #body>
        <RunBrowserShot
          v-if="zoomed?.screenshot"
          :run-id="runId"
          :file="zoomed.screenshot"
          :alt="zoomed.title"
        />
      </template>
    </UModal>
  </div>
</template>
