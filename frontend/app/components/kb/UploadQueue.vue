<script setup lang="ts">
import type { KbQueueItem } from '~/composables/useKbUploadQueue'
import type { KBDocumentOut } from '~/types/knowledge-base'
import { KB_EXTENSIONS, KB_MAX_MB, docStatus, kbError } from '~/utils/kb'

/** Drop or choose files, and how each one is doing (docs/KNOWLEDGE_BASES_UI_PLAN.md §3.4).
 * After a file is sent, its row follows the document it became. */
const props = defineProps<{
  items: KbQueueItem[]
  /** The KB's documents, to follow the ones sent (none before the KB exists). */
  documents?: KBDocumentOut[]
}>()
const emit = defineEmits<{ add: [files: File[]], remove: [key: number], clear: [] }>()

const input = ref<HTMLInputElement | null>(null)
const over = ref(false)
const id = useId()

function pick(e: Event) {
  const el = e.target as HTMLInputElement
  if (el.files?.length) emit('add', [...el.files])
  el.value = ''
}
function drop(e: DragEvent) {
  over.value = false
  if (e.dataTransfer?.files?.length) emit('add', [...e.dataTransfer.files])
}

const byId = computed(() => new Map((props.documents ?? []).map(d => [d.id, d])))
function row(it: KbQueueItem): { text: string, icon: string, tone: string, spin?: boolean } {
  if (it.state === 'waiting') return { text: 'Waiting', icon: 'i-lucide-clock', tone: 'text-toned' }
  if (it.state === 'sending') return { text: it.error ?? 'Uploading…', icon: 'i-lucide-loader-circle', tone: 'text-toned', spin: true }
  if (it.state === 'failed') return { text: it.error ?? 'It couldn\'t be uploaded', icon: 'i-lucide-circle-x', tone: 'text-error' }
  const doc = it.docId ? byId.value.get(it.docId) : undefined
  if (!doc) return { text: 'Uploaded', icon: 'i-lucide-check', tone: 'text-toned' }
  if (doc.status === 'error') return { text: kbError(doc).text, icon: 'i-lucide-circle-x', tone: 'text-error' }
  const s = docStatus(doc)
  return {
    text: doc.status === 'ready' ? `Ready · ${doc.chunk_count} passage${doc.chunk_count === 1 ? '' : 's'}` : `${s.label}…`,
    icon: s.icon,
    tone: doc.status === 'ready' ? 'text-success' : 'text-toned',
    spin: doc.status === 'processing'
  }
}
const finished = computed(() => props.items.some(i => i.state === 'failed' || i.state === 'sent'))
</script>

<template>
  <div class="space-y-3">
    <div
      class="rounded-2xl border-2 border-dashed p-5 sm:p-6 text-center transition-colors"
      :class="over ? 'border-primary bg-primary/5' : 'border-default'"
      data-testid="kb-drop"
      @dragenter.prevent="over = true"
      @dragover.prevent="over = true"
      @dragleave.prevent="over = false"
      @drop.prevent="drop"
    >
      <UIcon
        name="i-lucide-upload-cloud"
        class="size-7 text-toned mx-auto"
      />
      <p class="text-sm font-medium mt-2">
        Drop files here, or
        <UButton
          variant="link"
          class="p-0 align-baseline"
          label="choose files"
          :aria-describedby="`${id}-hint`"
          @click="input?.click()"
        />
      </p>
      <p
        :id="`${id}-hint`"
        class="text-xs text-toned mt-1"
      >
        PDF, Word, HTML, Markdown, text or CSV · up to {{ KB_MAX_MB }} MB each. Best: text with headings — help articles, policies, product docs. Scanned images aren't read; of a long file, the first 200,000 characters (50 pages of a PDF) are.
      </p>
      <input
        ref="input"
        type="file"
        multiple
        class="sr-only"
        tabindex="-1"
        aria-hidden="true"
        :accept="KB_EXTENSIONS.join(',')"
        @change="pick"
      >
    </div>

    <div
      v-if="items.length"
      class="rounded-xl border border-default"
    >
      <ul
        class="divide-y divide-default"
        aria-label="Files being added"
        aria-live="polite"
        data-testid="kb-queue"
      >
        <li
          v-for="it in items"
          :key="it.key"
          class="flex items-center gap-3 px-3 py-2"
        >
          <UIcon
            :name="row(it).icon"
            class="size-4 shrink-0"
            :class="[row(it).tone, row(it).spin ? 'animate-spin' : '']"
          />
          <span class="text-sm truncate min-w-0 flex-1">{{ it.file.name }}</span>
          <span
            class="text-xs text-right"
            :class="row(it).tone"
          >{{ row(it).text }}</span>
          <UButton
            v-if="it.state === 'waiting' || it.state === 'failed'"
            icon="i-lucide-x"
            size="xs"
            color="neutral"
            variant="ghost"
            :aria-label="`Remove ${it.file.name} from the list`"
            @click="emit('remove', it.key)"
          />
        </li>
      </ul>
      <div
        v-if="finished"
        class="flex justify-end border-t border-default px-3 py-1.5"
      >
        <UButton
          size="xs"
          color="neutral"
          variant="ghost"
          label="Clear finished"
          @click="emit('clear')"
        />
      </div>
    </div>
  </div>
</template>
