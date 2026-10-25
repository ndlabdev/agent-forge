<script setup lang="ts">
const model = defineModel<string>({ default: '' })

const CHARS_PER_TOKEN = 4

const mode = ref<'write' | 'preview'>('write')
const textareaRef = ref<HTMLTextAreaElement | null>(null)

const stats = computed(() => {
  const text = model.value || ''
  const chars = text.length
  let lines = 0
  for (let i = 0; i < text.length; i++) {
    if (text[i] === '\n') lines++
  }
  return {
    chars,
    lines: lines + (chars > 0 ? 1 : 0),
    tokens: Math.ceil(chars / CHARS_PER_TOKEN)
  }
})

function insertSnippet(before: string, after = '') {
  const el = textareaRef.value
  if (!el) return
  const start = el.selectionStart
  const end = el.selectionEnd
  const selected = model.value.slice(start, end)
  const replacement = `${before}${selected || 'text'}${after}`
  model.value = model.value.slice(0, start) + replacement + model.value.slice(end)
  nextTick(() => {
    const cursorPos = start + before.length
    const selectEnd = cursorPos + (selected || 'text').length
    el.focus()
    el.setSelectionRange(cursorPos, selectEnd)
  })
}

const modes = [
  { key: 'write' as const, label: 'Write' },
  { key: 'preview' as const, label: 'Preview' }
]

const toolbarActions = [
  { id: 'bold', icon: 'i-lucide-bold', tooltip: 'Bold', action: () => insertSnippet('**', '**') },
  { id: 'italic', icon: 'i-lucide-italic', tooltip: 'Italic', action: () => insertSnippet('_', '_') },
  { id: 'code', icon: 'i-lucide-code', tooltip: 'Code', action: () => insertSnippet('`', '`') },
  { id: 'list', icon: 'i-lucide-list', tooltip: 'List', action: () => insertSnippet('\n- ') },
  { id: 'ol', icon: 'i-lucide-list-ordered', tooltip: 'Numbered list', action: () => insertSnippet('\n1. ') },
  { id: 'heading', icon: 'i-lucide-heading-1', tooltip: 'Heading', action: () => insertSnippet('\n## ') },
  { id: 'divider', icon: 'i-lucide-minus', tooltip: 'Divider', action: () => insertSnippet('\n---\n') }
]
</script>

<template>
  <div class="rounded-lg border border-gray-200 dark:border-gray-700 overflow-hidden bg-white dark:bg-gray-900">
    <!-- Toolbar -->
    <div class="flex items-center justify-between px-3 py-1.5 border-b border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50">
      <!-- Left: mode toggle + formatting tools -->
      <div class="flex items-center gap-1">
        <button
          v-for="m in modes"
          :key="m.key"
          type="button"
          class="px-2.5 py-1 text-xs font-medium rounded-md transition-colors"
          :class="mode === m.key
            ? 'bg-white dark:bg-gray-700 text-foreground shadow-sm'
            : 'text-toned hover:text-foreground'"
          @click="mode = m.key"
        >
          {{ m.label }}
        </button>

        <USeparator
          v-if="mode === 'write'"
          orientation="vertical"
          class="mx-1 h-4"
        />

        <template v-if="mode === 'write'">
          <UTooltip
            v-for="tool in toolbarActions"
            :key="tool.id"
            :text="tool.tooltip"
          >
            <button
              type="button"
              :aria-label="tool.tooltip"
              class="p-1 rounded text-toned hover:text-foreground hover:bg-gray-200 dark:hover:bg-gray-700 transition-colors"
              @click="tool.action"
            >
              <UIcon
                :name="tool.icon"
                class="size-3.5"
              />
            </button>
          </UTooltip>
        </template>
      </div>

      <!-- Right: stats -->
      <div class="flex items-center gap-2 text-[11px] text-muted tabular-nums">
        <span>{{ stats.lines }} lines</span>
        <span>&middot;</span>
        <span>{{ stats.chars.toLocaleString() }} chars</span>
        <span>&middot;</span>
        <span>~{{ stats.tokens.toLocaleString() }} tokens</span>
      </div>
    </div>

    <!-- Write mode -->
    <div v-show="mode === 'write'">
      <textarea
        ref="textareaRef"
        v-model="model"
        aria-label="System prompt"
        placeholder="You are a helpful assistant that..."
        rows="14"
        class="w-full resize-y border-0 bg-transparent px-4 py-3 text-sm outline-none placeholder:text-muted"
      />
    </div>

    <!-- Preview mode -->
    <div v-if="mode === 'preview'">
      <div
        v-if="model"
        class="p-4 min-h-[280px] overflow-auto"
      >
        <MDC :value="model" />
      </div>
      <div
        v-else
        class="flex flex-col items-center justify-center min-h-[280px] text-muted"
      >
        <UIcon
          name="i-lucide-eye-off"
          class="size-8 mb-2 opacity-40"
        />
        <p class="text-sm">
          Nothing to preview yet
        </p>
      </div>
    </div>
  </div>
</template>
