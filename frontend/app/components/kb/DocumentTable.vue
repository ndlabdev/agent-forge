<script setup lang="ts">
import type { KBDocumentOut } from '~/types/knowledge-base'
import {
  useDeleteKBDocumentMutation,
  useReplaceKBDocumentMutation,
  useReprocessKBDocumentMutation
} from '~/queries/useKnowledgeBases'
import { checkFile, docStatus, docType, isBusy, kbError, KB_EXTENSIONS, passages, retryAfter, tryAgainIn } from '~/utils/kb'

/** A KB's documents (docs/KNOWLEDGE_BASES_UI_PLAN.md §3.3): what each became,
 * why one failed and what to do about it; a table, cards on a phone. */
const props = defineProps<{
  documents: KBDocumentOut[]
  loading?: boolean
  /** You may add, fix or delete documents (yours; an organization's: its owner or an admin). */
  canManage?: boolean
  kbId: string
}>()
const emit = defineEmits<{ view: [doc: KBDocumentOut] }>()

const toast = useToast()
const route = useRoute()
const deleteMutation = useDeleteKBDocumentMutation(() => props.kbId)
const reprocess = useReprocessKBDocumentMutation(() => props.kbId)
const replace = useReplaceKBDocumentMutation(() => props.kbId)

// ── Filters ──────────────────────────────────────────────
const search = ref('')
const STATUSES = [
  { label: 'Any status', value: 'all' },
  { label: 'Ready', value: 'ready' },
  { label: 'Processing', value: 'busy' },
  { label: 'Failed or stuck', value: 'error' }
]
const status = ref(STATUSES.some(s => s.value === route.query.status) ? route.query.status as string : 'all')
const STATUS_TONE: Record<string, string> = {
  // Yellow text is too faint to read: a stuck one says so in plain text.
  success: 'text-success', info: 'text-info', warning: 'text-default', error: 'text-error', neutral: 'text-toned'
}
const needsFix = (d: KBDocumentOut) => d.status === 'error' || !!d.stuck
const shown = computed(() => {
  const q = search.value.trim().toLowerCase()
  return props.documents.filter(d => (!q || d.filename.toLowerCase().includes(q))
    && (status.value === 'all'
      || (status.value === 'ready' && d.status === 'ready')
      || (status.value === 'busy' && isBusy(d))
      || (status.value === 'error' && needsFix(d))))
})

// ── Fixing ───────────────────────────────────────────────
// Processing again and replacing share an hourly limit by plan (backend KB_TIER_LIMITS).
function tooMany(err: unknown): string | null {
  const e = err as { status?: number, statusCode?: number, response?: { headers?: Headers } }
  return (e.status ?? e.statusCode) === 429 ? tryAgainIn(retryAfter(e.response?.headers?.get('retry-after')), 'Processing') : null
}
const working = ref<string | null>(null)
async function processAgain(doc: KBDocumentOut, quiet = false): Promise<boolean> {
  working.value = doc.id
  try {
    await reprocess.mutateAsync(doc.id)
    if (!quiet) toast.add({ title: `Processing ${doc.filename} again`, color: 'success' })
    return true
  } catch (err: unknown) {
    if (getErrorCode(err) === 'FILE_MISSING') {
      toast.add({ title: `${doc.filename}: the file is gone`, description: 'Upload it again.', color: 'warning' })
    } else if (!quiet) {
      toast.add({ title: 'Couldn\'t process it again', description: tooMany(err) ?? getErrorMessage(err, ''), color: 'error' })
    }
    return false
  } finally {
    working.value = null
  }
}
const reprocessable = computed(() => props.documents.filter(d => needsFix(d) && (d.stuck || kbError(d).fix === 'reprocess')))
const fixingAll = ref(false)
async function processAllAgain() {
  fixingAll.value = true
  const total = reprocessable.value.length
  let ok = 0
  for (const d of reprocessable.value) if (await processAgain(d, true)) ok++
  fixingAll.value = false
  toast.add({
    title: `Processing ${ok} document${ok === 1 ? '' : 's'} again`,
    description: ok < total ? `${total - ok} couldn't be — see each one.` : undefined,
    color: ok === total ? 'success' : 'warning'
  })
}

const fileInput = ref<HTMLInputElement | null>(null)
const replacing = ref<KBDocumentOut | null>(null)
function uploadAgain(doc: KBDocumentOut) {
  replacing.value = doc
  fileInput.value?.click()
}
async function onReplaceFile(e: Event) {
  const el = e.target as HTMLInputElement
  const file = el.files?.[0]
  el.value = ''
  const doc = replacing.value
  if (!file || !doc) return
  const problem = checkFile(file)
  if (problem) {
    toast.add({ title: `${file.name} can't be used`, description: problem, color: 'error' })
    return
  }
  working.value = doc.id
  try {
    await replace.mutateAsync({ docId: doc.id, file })
    toast.add({ title: `${doc.filename} replaced`, description: 'Its new passages replace the old ones once it is processed.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t replace it', description: tooMany(err) ?? getErrorMessage(err, ''), color: 'error' })
  } finally {
    working.value = null
    replacing.value = null
  }
}

// ── Deleting (one, or those selected) ─────────────────────
const selected = ref<Set<string>>(new Set())
watch(() => props.documents, (docs) => {
  const ids = new Set(docs.map(d => d.id))
  selected.value = new Set([...selected.value].filter(id => ids.has(id)))
})
function toggle(id: string, on: boolean | 'indeterminate') {
  const next = new Set(selected.value)
  if (on === true) next.add(id)
  else next.delete(id)
  selected.value = next
}
const allShown = computed(() => shown.value.length > 0 && shown.value.every(d => selected.value.has(d.id)))
function toggleAll(on: boolean | 'indeterminate') {
  selected.value = on === true ? new Set(shown.value.map(d => d.id)) : new Set()
}

const confirming = ref<KBDocumentOut[] | null>(null)
async function onDelete() {
  const docs = confirming.value
  if (!docs) return
  let gone = 0
  try {
    for (const d of docs) {
      await deleteMutation.mutateAsync(d.id)
      gone++
    }
    toast.add({ title: docs.length === 1 ? `${docs[0]!.filename} deleted` : `${gone} documents deleted`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: gone ? `${gone} deleted, then it stopped` : 'Couldn\'t delete it', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    confirming.value = null
    selected.value = new Set()
  }
}
const confirmTitle = computed(() => confirming.value?.length === 1
  ? `Delete ${confirming.value[0]!.filename}?`
  : `Delete ${confirming.value?.length ?? 0} documents?`)
</script>

<template>
  <div class="space-y-3">
    <div class="flex flex-wrap items-center gap-2">
      <UInput
        v-model="search"
        icon="i-lucide-search"
        placeholder="Search documents"
        aria-label="Search documents"
        class="w-full sm:w-56"
      />
      <USelect
        v-model="status"
        :items="STATUSES"
        aria-label="Status"
        class="w-44"
      />
      <div class="ml-auto flex flex-wrap gap-2">
        <UButton
          v-if="canManage && reprocessable.length > 1"
          size="sm"
          color="neutral"
          variant="outline"
          icon="i-lucide-refresh-cw"
          :loading="fixingAll"
          :label="`Process ${reprocessable.length} again`"
          @click="processAllAgain"
        />
        <UButton
          v-if="canManage && selected.size"
          size="sm"
          color="error"
          variant="outline"
          icon="i-lucide-trash-2"
          :label="`Delete ${selected.size}`"
          @click="confirming = documents.filter(d => selected.has(d.id))"
        />
      </div>
    </div>

    <div
      v-if="loading"
      class="space-y-2"
      aria-busy="true"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-12 rounded-lg"
      />
    </div>
    <p
      v-else-if="!documents.length"
      class="text-sm text-toned py-6 text-center"
    >
      No documents yet.{{ canManage ? ' Drop files above to add some.' : '' }}
    </p>
    <div
      v-else-if="!shown.length"
      class="text-center py-6"
    >
      <p class="text-sm text-toned">
        No document matches.
      </p>
      <UButton
        size="sm"
        variant="link"
        label="Clear filters"
        @click="search = ''; status = 'all'"
      />
    </div>

    <template v-else>
      <!-- Wide: a table -->
      <div class="hidden md:block rounded-xl border border-default overflow-hidden">
        <table
          class="w-full text-sm"
          data-testid="kb-docs"
        >
          <thead class="bg-elevated/50 text-left text-xs text-toned">
            <tr>
              <th
                v-if="canManage"
                scope="col"
                class="w-10 px-3 py-2"
              >
                <UCheckbox
                  :model-value="allShown"
                  aria-label="Select all shown documents"
                  @update:model-value="toggleAll"
                />
              </th>
              <th
                scope="col"
                class="px-3 py-2 font-medium"
              >
                Name
              </th>
              <th
                scope="col"
                class="px-3 py-2 font-medium"
              >
                Type
              </th>
              <th
                scope="col"
                class="px-3 py-2 font-medium text-right"
              >
                Size
              </th>
              <th
                scope="col"
                class="px-3 py-2 font-medium"
              >
                Status
              </th>
              <th
                scope="col"
                class="px-3 py-2 font-medium"
              >
                Added
              </th>
              <th
                scope="col"
                class="px-3 py-2 font-medium text-right"
              >
                <span class="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-default">
            <tr
              v-for="d in shown"
              :key="d.id"
              class="align-top"
            >
              <td
                v-if="canManage"
                class="px-3 py-2.5"
              >
                <UCheckbox
                  :model-value="selected.has(d.id)"
                  :aria-label="`Select ${d.filename}`"
                  @update:model-value="toggle(d.id, $event)"
                />
              </td>
              <th
                scope="row"
                class="px-3 py-2.5 font-medium text-left max-w-xs"
              >
                <span class="block truncate">{{ d.filename }}</span>
                <span
                  v-if="needsFix(d)"
                  class="block text-xs font-normal text-error mt-0.5 whitespace-normal"
                >{{ d.stuck ? 'Stuck — nothing has processed it for a while. Process it again.' : kbError(d).text }}</span>
              </th>
              <td class="px-3 py-2.5 text-toned">
                {{ docType(d.content_type) }}
              </td>
              <td class="px-3 py-2.5 text-toned text-right tabular-nums whitespace-nowrap">
                {{ formatFileSize(d.size_bytes) }}
              </td>
              <td class="px-3 py-2.5 whitespace-nowrap">
                <span
                  class="inline-flex items-center gap-1.5"
                  :class="STATUS_TONE[docStatus(d).color]"
                >
                  <UIcon
                    :name="docStatus(d).icon"
                    class="size-4"
                    :class="d.status === 'processing' && !d.stuck ? 'animate-spin' : ''"
                  />
                  {{ docStatus(d).label }}<template v-if="d.status === 'ready'"> · {{ passages(d.chunk_count) }}</template>
                </span>
              </td>
              <td class="px-3 py-2.5 text-toned whitespace-nowrap">
                {{ formatTimeAgo(d.created_at) }}
              </td>
              <td class="px-3 py-2.5">
                <KbDocumentActions
                  :doc="d"
                  :can-manage="canManage"
                  :working="working === d.id"
                  @view="emit('view', d)"
                  @reprocess="processAgain(d)"
                  @replace="uploadAgain(d)"
                  @delete="confirming = [d]"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Narrow: cards -->
      <ul class="md:hidden space-y-2">
        <li
          v-for="d in shown"
          :key="d.id"
          class="rounded-xl border border-default p-3 space-y-1.5"
        >
          <div class="flex items-start gap-2">
            <UCheckbox
              v-if="canManage"
              :model-value="selected.has(d.id)"
              :aria-label="`Select ${d.filename}`"
              class="mt-0.5"
              @update:model-value="toggle(d.id, $event)"
            />
            <p class="text-sm font-medium truncate min-w-0 flex-1">
              {{ d.filename }}
            </p>
          </div>
          <p class="text-xs text-toned">
            {{ docType(d.content_type) }} · {{ formatFileSize(d.size_bytes) }} · {{ docStatus(d).label }}<template v-if="d.status === 'ready'">
              · {{ passages(d.chunk_count) }}
            </template> · {{ formatTimeAgo(d.created_at) }}
          </p>
          <p
            v-if="needsFix(d)"
            class="text-xs text-error"
          >
            {{ d.stuck ? 'Stuck — nothing has processed it for a while. Process it again.' : kbError(d).text }}
          </p>
          <KbDocumentActions
            :doc="d"
            :can-manage="canManage"
            :working="working === d.id"
            class="justify-start"
            @view="emit('view', d)"
            @reprocess="processAgain(d)"
            @replace="uploadAgain(d)"
            @delete="confirming = [d]"
          />
        </li>
      </ul>
    </template>

    <input
      ref="fileInput"
      type="file"
      class="sr-only"
      tabindex="-1"
      aria-hidden="true"
      :accept="KB_EXTENSIONS.join(',')"
      @change="onReplaceFile"
    >
    <CommonConfirmModal
      :open="!!confirming"
      :title="confirmTitle"
      description="Their files and passages are removed: agents no longer find them, and sources that cite them stop opening. This can't be undone."
      :confirm-label="confirming?.length === 1 ? 'Delete document' : `Delete ${confirming?.length ?? 0} documents`"
      :loading="deleteMutation.isPending.value"
      @close="confirming = null"
      @confirm="onDelete"
    />
  </div>
</template>
