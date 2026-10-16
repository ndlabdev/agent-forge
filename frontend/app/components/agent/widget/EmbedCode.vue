<script setup lang="ts">
const props = defineProps<{
  widgetKey: string
  isActive: boolean
}>()

const toast = useToast()
const config = useRuntimeConfig()
// The snippet goes on another site: its URL must be absolute (in production
// apiBase is the relative /api/v1).
const apiBase = new URL(config.public.apiBase as string, useRequestURL().origin).href.replace(/\/$/, '')
const CLOSE = '</' + 'script>' // a literal one would end this block

const scriptCode = computed(() =>
  `<script src="${apiBase}/widget/embed.js" data-widget-key="${props.widgetKey}">${CLOSE}`
)

async function copy() {
  await navigator.clipboard.writeText(scriptCode.value)
  toast.add({ title: 'Copied to clipboard', color: 'success' })
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-indigo-100 dark:bg-indigo-900/30">
        <UIcon
          name="i-lucide-code"
          class="size-5 text-indigo-600 dark:text-indigo-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Embed Code
        </p>
        <p class="text-xs text-muted mt-0.5">
          Paste this script tag before &lt;/body&gt; on your website.
        </p>
      </div>
    </div>

    <UBadge
      v-if="!isActive"
      color="warning"
      variant="subtle"
    >
      Widget is currently disabled. Enable it to allow conversations.
    </UBadge>

    <div>
      <div class="flex items-center justify-between mb-2">
        <p class="text-xs font-semibold">
          Script Tag
        </p>
        <UButton
          label="Copy"
          icon="i-lucide-copy"
          size="xs"
          variant="ghost"
          color="neutral"
          @click="copy"
        />
      </div>
      <pre class="text-xs font-mono bg-muted/30 rounded-lg p-3 overflow-x-auto whitespace-pre-wrap break-all">{{ scriptCode }}</pre>
    </div>

    <div class="flex items-center gap-2 text-xs text-muted">
      <UIcon
        name="i-lucide-key"
        class="size-3.5"
      />
      <span class="font-mono">{{ widgetKey }}</span>
    </div>
  </div>
</template>
