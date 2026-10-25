<script setup lang="ts">
import type { KBDocumentOut } from '~/types/knowledge-base'
import { useKBChunksQuery } from '~/queries/useKnowledgeBases'
import { docType, passages } from '~/utils/kb'

/** What a document became (docs/KNOWLEDGE_BASES_UI_PLAN.md §3.3 View): its
 * passages in order, the context written for each, how it was embedded.
 * *at*: open on that passage (a source an answer cited). */
const props = defineProps<{ kbId: string, doc: KBDocumentOut | null, at?: number | null }>()
const emit = defineEmits<{ close: [] }>()

const PER_PAGE = 20
const page = ref(1)
const search = ref('')
const searched = refDebounced(search, 300)
const params = computed(() => ({ offset: (page.value - 1) * PER_PAGE, limit: PER_PAGE, q: searched.value.trim() || undefined }))
const { data, isLoading, isError, refetch } = useKBChunksQuery(() => props.kbId, () => props.doc?.id ?? null, params)
const view = computed(() => data.value?.data ?? null)

watch(() => [props.doc?.id, props.at], () => {
  search.value = ''
  page.value = props.at != null ? Math.floor(props.at / PER_PAGE) + 1 : 1
}, { immediate: true })
watch(searched, () => {
  page.value = 1
})

// The cited passage: in view once its page is loaded.
watch(() => [view.value, props.at] as const, async ([v, at]) => {
  if (v == null || at == null) return
  await nextTick()
  document.getElementById(`kb-passage-${at}`)?.scrollIntoView({ block: 'center' })
})

const open = computed({
  get: () => !!props.doc,
  set: (v: boolean) => {
    if (!v) emit('close')
  }
})
</script>

<template>
  <USlideover
    v-model:open="open"
    :title="doc?.filename ?? 'Document'"
    :description="doc ? `${docType(doc.content_type)} · ${formatFileSize(doc.size_bytes)} · ${passages(doc.chunk_count)} · added ${formatTimeAgo(doc.created_at)}` : undefined"
    :ui="{ content: 'sm:max-w-2xl' }"
  >
    <template #body>
      <div
        class="space-y-4"
        data-testid="kb-view"
      >
        <p
          v-if="view"
          class="text-sm text-toned"
        >
          {{ view.with_context ? `${view.with_context} of ${doc?.chunk_count} passages have a context written for them, so they are found even when they don't name what they're about.` : 'No context was written for its passages.' }}
          <template v-if="view.embedding_models.length">
            Embedded with {{ view.embedding_models.join(', ') }}.
          </template>
        </p>
        <UInput
          v-model="search"
          icon="i-lucide-search"
          placeholder="Find in this document"
          aria-label="Find in this document"
          class="w-full"
        />

        <div
          v-if="isLoading"
          class="space-y-2"
          aria-busy="true"
        >
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-20 rounded-lg"
          />
        </div>
        <UAlert
          v-else-if="isError"
          color="error"
          variant="subtle"
          title="Couldn't load its passages"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />
        <p
          v-else-if="view && !view.items.length"
          class="text-sm text-toned"
        >
          {{ searched ? 'No passage contains that.' : 'It has no passages.' }}
        </p>
        <ol
          v-else-if="view"
          class="space-y-3"
        >
          <li
            v-for="c in view.items"
            :id="`kb-passage-${c.index}`"
            :key="c.index"
            class="rounded-xl border p-3 space-y-2"
            :class="c.index === at ? 'border-primary ring-1 ring-primary' : 'border-default'"
            :aria-current="c.index === at ? 'true' : undefined"
          >
            <p class="text-xs text-toned">
              Passage {{ c.index + 1 }}<template v-if="c.index === at">
                · the one cited
              </template>
            </p>
            <p class="text-sm whitespace-pre-wrap wrap-break-word">
              {{ c.content }}
            </p>
            <details
              v-if="c.context"
              class="text-xs"
            >
              <summary class="cursor-pointer text-toned">
                Context written for it
              </summary>
              <p class="mt-1 text-toned whitespace-pre-wrap wrap-break-word">
                {{ c.context }}
              </p>
            </details>
          </li>
        </ol>
        <div
          v-if="view && view.total > PER_PAGE"
          class="flex justify-center"
        >
          <UPagination
            v-model:page="page"
            :total="view.total"
            :items-per-page="PER_PAGE"
            size="sm"
          />
        </div>
      </div>
    </template>
  </USlideover>
</template>
