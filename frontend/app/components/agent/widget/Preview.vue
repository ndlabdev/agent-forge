<script setup lang="ts">
const props = defineProps<{
  widgetKey: string
  // Reloads the preview when the widget is saved.
  updatedAt: string
}>()

const config = useRuntimeConfig()
const src = computed(() => {
  const base = new URL(config.public.apiBase as string, useRequestURL().origin).href.replace(/\/$/, '')
  return `${base}/widget/embed/${encodeURIComponent(props.widgetKey)}`
})
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4">
    <div class="flex items-center gap-3">
      <div class="flex items-center justify-center size-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/30">
        <UIcon
          name="i-lucide-eye"
          class="size-5 text-emerald-600 dark:text-emerald-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Preview
        </p>
        <p class="text-xs text-muted mt-0.5">
          The chat as visitors see it. Messages sent here are a real conversation: they count toward today's messages and show in Conversations.
        </p>
      </div>
    </div>
    <div class="flex justify-center rounded-lg bg-muted/30 p-4">
      <iframe
        :key="updatedAt"
        :src="src"
        title="Widget preview"
        class="w-full max-w-[380px] h-[520px] rounded-2xl border border-default shadow-lg bg-white"
        data-testid="widget-preview"
      />
    </div>
  </div>
</template>
