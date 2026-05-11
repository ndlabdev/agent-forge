<script setup lang="ts">
import { renderMarkdown } from '~/composables/useMarkdown'

const props = defineProps<{
  text: string
}>()

const renderedHtml = computed(() => renderMarkdown(props.text))
</script>

<template>
  <div class="flex gap-3 flex-row">
    <div class="flex items-center justify-center size-8 rounded-full shrink-0 mt-1 bg-elevated text-muted">
      <UIcon
        name="i-lucide-bot"
        class="size-4"
      />
    </div>
    <div class="max-w-[80%] space-y-1">
      <!-- v-html: LLM stream sanitized in renderMarkdown() -->
      <div
        class="markdown-body rounded-lg px-3 py-2 text-sm break-words bg-elevated text-default"
        v-html="renderedHtml + '<span class=&quot;streaming-cursor&quot;>▋</span>'"
      />
      <div class="flex items-center gap-1 text-[11px] text-muted px-1">
        <UIcon
          name="i-lucide-loader-2"
          class="size-3 animate-spin"
        />
        <span>Generating…</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.streaming-cursor {
  display: inline-block;
  animation: blink 1s steps(2, start) infinite;
  margin-left: 1px;
  opacity: 0.7;
}
@keyframes blink {
  to { visibility: hidden; }
}

.markdown-body :deep(p) {
  margin: 0;
}
.markdown-body :deep(p + p),
.markdown-body :deep(p + ul),
.markdown-body :deep(p + ol),
.markdown-body :deep(p + pre),
.markdown-body :deep(p + blockquote),
.markdown-body :deep(ul + p),
.markdown-body :deep(ol + p) {
  margin-top: 0.5rem;
}
.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4) {
  font-weight: 600;
  margin: 0.75rem 0 0.375rem;
  line-height: 1.3;
}
.markdown-body :deep(h1) { font-size: 1.1rem; }
.markdown-body :deep(h2) { font-size: 1.05rem; }
.markdown-body :deep(h3) { font-size: 1rem; }
.markdown-body :deep(h4) { font-size: 0.9rem; }
.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  margin: 0.25rem 0;
  padding-left: 1.25rem;
}
.markdown-body :deep(ul) { list-style: disc; }
.markdown-body :deep(ol) { list-style: decimal; }
.markdown-body :deep(li) { margin: 0.125rem 0; }
.markdown-body :deep(strong) { font-weight: 600; }
.markdown-body :deep(em) { font-style: italic; }
.markdown-body :deep(code) {
  background: rgb(0 0 0 / 0.05);
  padding: 0.1rem 0.3rem;
  border-radius: 0.25rem;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 0.85em;
}
.dark .markdown-body :deep(code) {
  background: rgb(255 255 255 / 0.08);
}
.markdown-body :deep(pre) {
  background: rgb(15 23 42);
  color: rgb(226 232 240);
  padding: 0.75rem;
  border-radius: 0.5rem;
  overflow-x: auto;
  margin: 0.5rem 0;
}
.markdown-body :deep(pre code) {
  background: transparent;
  padding: 0;
  color: inherit;
  font-size: 0.8rem;
  line-height: 1.5;
}
</style>
