<script setup lang="ts">
import { formatTimeAgo, formatFileSize } from '~/utils/formatters'
import { renderMarkdown } from '~/composables/useMarkdown'
import type { ChatMessage } from '~/types/chat'

const props = defineProps<{
  message: ChatMessage
}>()

const isUser = computed(() => props.message.role === 'user')
const hasError = computed(() => !!props.message.error)
const attachments = computed(() => props.message.attachments ?? [])
const sources = computed(() => (isUser.value ? [] : props.message.sources ?? []))
const timeAgo = computed(() => {
  try {
    return formatTimeAgo(props.message.created_at)
  } catch {
    return ''
  }
})

// User messages render as plain text; assistant uses markdown
const renderedHtml = computed(() => {
  if (isUser.value || hasError.value || !props.message.content) return ''
  return renderMarkdown(citationsToHtml(props.message.content))
})

function isImage(contentType: string): boolean {
  return contentType.startsWith('image/')
}
</script>

<template>
  <div
    class="flex gap-3"
    :class="isUser ? 'flex-row-reverse' : 'flex-row'"
  >
    <div
      class="flex items-center justify-center size-8 rounded-full shrink-0 mt-1"
      :class="isUser ? 'bg-primary-50 dark:bg-primary-950 text-primary' : 'bg-elevated text-muted'"
    >
      <UIcon
        :name="isUser ? 'i-lucide-user' : 'i-lucide-bot'"
        class="size-4"
      />
    </div>
    <div
      class="max-w-[80%] space-y-1"
      :class="isUser ? 'items-end text-right' : 'items-start'"
    >
      <div
        v-if="hasError"
        class="rounded-lg px-3 py-2 text-sm break-words bg-red-50 dark:bg-red-950/30 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-900"
      >
        <UIcon
          name="i-lucide-circle-x"
          class="inline size-3.5 mr-1 -mt-0.5"
        />
        {{ message.error }}
      </div>
      <div
        v-else-if="isUser"
        class="rounded-lg px-3 py-2 text-sm whitespace-pre-wrap break-words bg-primary-100 dark:bg-primary-950/40 text-default"
      >
        {{ message.content || '...' }}
      </div>
      <!-- v-html: LLM output sanitized in renderMarkdown() (strips scripts, event handlers, javascript: URLs) -->
      <div
        v-else
        class="markdown-body rounded-lg px-3 py-2 text-sm break-words bg-elevated text-default"
        v-html="renderedHtml || '...'"
      />

      <!-- Attachments (shown for both user uploads and assistant-generated files) -->
      <div
        v-if="attachments.length > 0"
        class="flex flex-wrap gap-2"
        :class="isUser ? 'justify-end' : 'justify-start'"
      >
        <div
          v-for="att in attachments"
          :key="att.id"
          class="flex items-center gap-2 rounded-md border border-default bg-default px-2 py-1.5 text-xs max-w-[220px]"
        >
          <UIcon
            :name="isImage(att.content_type) ? 'i-lucide-image' : att.content_type === 'application/pdf' ? 'i-lucide-file-text' : 'i-lucide-file'"
            class="size-3.5 text-muted shrink-0"
          />
          <span class="truncate">{{ att.filename }}</span>
          <span class="text-muted shrink-0">{{ formatFileSize(att.size) }}</span>
        </div>
      </div>

      <!-- Knowledge sources cited inline as [S#] -->
      <div
        v-if="sources.length > 0"
        class="flex flex-wrap gap-1.5"
      >
        <UTooltip
          v-for="src in sources"
          :key="src.id"
          :text="src.snippet"
          :content="{ side: 'top' }"
          :ui="{ content: 'max-w-sm h-auto', text: 'whitespace-normal line-clamp-6' }"
        >
          <span class="inline-flex items-center gap-1 rounded-md border border-default bg-default px-1.5 py-0.5 text-[11px] max-w-[240px]">
            <span class="font-mono font-semibold text-primary">{{ src.id }}</span>
            <span class="truncate text-muted">{{ src.title }}</span>
          </span>
        </UTooltip>
      </div>

      <div class="flex items-center gap-2 text-[11px] text-muted px-1">
        <span>{{ timeAgo }}</span>
        <span
          v-if="message.tokens > 0"
          class="tabular-nums"
        >· {{ message.tokens }} tok</span>
        <NuxtLink
          v-if="message.run_id"
          :to="`/runs/${message.run_id}`"
          class="underline-offset-2 hover:underline"
        >
          view run
        </NuxtLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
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
.markdown-body :deep(a) {
  color: rgb(59 130 246);
  text-decoration: underline;
  text-underline-offset: 2px;
}
.markdown-body :deep(a:hover) { text-decoration: none; }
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
.markdown-body :deep(blockquote) {
  border-left: 3px solid rgb(148 163 184);
  padding-left: 0.75rem;
  margin: 0.5rem 0;
  color: rgb(100 116 139);
  font-style: italic;
}
.markdown-body :deep(table) {
  border-collapse: collapse;
  margin: 0.5rem 0;
  font-size: 0.85em;
}
.markdown-body :deep(th),
.markdown-body :deep(td) {
  border: 1px solid rgb(226 232 240);
  padding: 0.25rem 0.5rem;
  text-align: left;
}
.dark .markdown-body :deep(th),
.dark .markdown-body :deep(td) {
  border-color: rgb(51 65 85);
}
.markdown-body :deep(th) {
  background: rgb(248 250 252);
  font-weight: 600;
}
.dark .markdown-body :deep(th) {
  background: rgb(30 41 59);
}
.markdown-body :deep(hr) {
  border: none;
  border-top: 1px solid rgb(226 232 240);
  margin: 0.75rem 0;
}
.dark .markdown-body :deep(hr) {
  border-top-color: rgb(51 65 85);
}
</style>
