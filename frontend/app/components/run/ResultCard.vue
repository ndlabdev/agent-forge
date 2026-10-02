<script setup lang="ts">
const props = defineProps<{
  result: string
}>()

const toast = useToast()
const viewMode = ref<'rendered' | 'raw'>('rendered')
const copied = ref(false)

const hasMarkdown = computed(() => {
  const md = props.result
  return /[#*`\-\[\]|>]/.test(md)
    && (/^#{1,6}\s/m.test(md)
      || /\*\*.+?\*\*/m.test(md)
      || /```/m.test(md)
      || /^\s*[-*]\s/m.test(md)
      || /^\s*\d+\.\s/m.test(md)
      || /\[.+?\]\(.+?\)/m.test(md)
      || /^\|.+\|$/m.test(md)
      || /^>\s/m.test(md))
})

const wordCount = computed(() => {
  const words = props.result.trim().split(/\s+/).filter(Boolean).length
  return words
})

const charCount = computed(() => props.result.length)

async function onCopy() {
  try {
    await navigator.clipboard.writeText(props.result)
    copied.value = true
    toast.add({ title: 'Result copied to clipboard', color: 'success' })
    setTimeout(() => { copied.value = false }, 2000)
  } catch {
    toast.add({ title: 'Failed to copy', color: 'error' })
  }
}
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden">
    <!-- Header -->
    <div class="flex items-center gap-2 px-5 py-3 border-b border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50">
      <UIcon
        name="i-lucide-file-text"
        class="w-4 h-4 text-green-600 dark:text-green-400"
      />
      <h3 class="text-sm font-semibold">
        Result
      </h3>

      <span class="text-[11px] text-muted ml-1">
        {{ wordCount.toLocaleString() }} words · {{ charCount.toLocaleString() }} chars
      </span>

      <div class="ml-auto flex items-center gap-1">
        <!-- View mode toggle -->
        <div
          v-if="hasMarkdown"
          class="flex items-center rounded-lg bg-gray-100 dark:bg-gray-700/50 p-0.5"
        >
          <UTooltip text="Rendered">
            <button
              class="flex items-center justify-center size-7 rounded-md text-xs transition-colors"
              :class="viewMode === 'rendered'
                ? 'bg-white dark:bg-gray-600 shadow-sm text-foreground'
                : 'text-muted hover:text-foreground'"
              @click="viewMode = 'rendered'"
            >
              <UIcon
                name="i-lucide-eye"
                class="size-3.5"
              />
            </button>
          </UTooltip>
          <UTooltip text="Raw text">
            <button
              class="flex items-center justify-center size-7 rounded-md text-xs transition-colors"
              :class="viewMode === 'raw'
                ? 'bg-white dark:bg-gray-600 shadow-sm text-foreground'
                : 'text-muted hover:text-foreground'"
              @click="viewMode = 'raw'"
            >
              <UIcon
                name="i-lucide-code"
                class="size-3.5"
              />
            </button>
          </UTooltip>
        </div>

        <!-- Copy button -->
        <UTooltip text="Copy result">
          <UButton
            :icon="copied ? 'i-lucide-check' : 'i-lucide-copy'"
            size="xs"
            variant="ghost"
            :color="copied ? 'success' : 'neutral'"
            @click="onCopy"
          />
        </UTooltip>
      </div>
    </div>

    <!-- Content -->
    <div class="p-5">
      <!-- Rendered markdown -->
      <div
        v-if="viewMode === 'rendered' && hasMarkdown"
        class="prose prose-sm dark:prose-invert max-w-none prose-headings:mt-4 prose-headings:mb-2 prose-p:my-2 prose-pre:my-3 prose-ul:my-2 prose-ol:my-2 prose-li:my-0.5 prose-code:text-xs prose-code:before:content-none prose-code:after:content-none"
      >
        <MDC :value="citationsToMdc(result)" />
      </div>

      <!-- Raw text -->
      <pre
        v-else
        class="text-sm leading-relaxed whitespace-pre-wrap break-words font-sans"
      >{{ result }}</pre>
    </div>
  </div>
</template>
