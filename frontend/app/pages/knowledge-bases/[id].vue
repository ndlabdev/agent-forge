<script setup lang="ts">
import type { KBDocumentOut } from '~/types/knowledge-base'
import {
  useDeleteKBMutation,
  useKBAgentsQuery,
  useKBDocumentsQuery,
  useKnowledgeBaseQuery,
  useMakeKBPersonalMutation,
  useUpdateKBMutation
} from '~/queries/useKnowledgeBases'
import { useUserQuery } from '~/queries/useUser'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { kbCounts, usedBy } from '~/utils/kb'

definePageMeta({ middleware: 'auth' })

// docs/KNOWLEDGE_BASES_UI_PLAN.md §3.3 — tabs like the MCP server and custom tool pages.
const route = useRoute()
const id = computed(() => route.params.id as string)
const toast = useToast()
const { org } = useOrgRole()

const { data: kbData, isLoading, isError, refetch } = useKnowledgeBaseQuery(id)
const kb = computed(() => kbData.value?.data ?? null)
const { data: docsData, isLoading: docsLoading } = useKBDocumentsQuery(id)
const documents = computed(() => docsData.value?.data ?? [])
// An organization's KB: its owner and admins change it; members use it (and may try it, Q4).
const canManage = computed(() => kb.value?.can_manage !== false)
const { data: me } = useUserQuery()
const madeByYou = computed(() => !!kb.value && kb.value.user_id === me.value?.data?.id)
const whose = computed(() => kb.value?.org_id ? (org.value?.name ?? 'Organization') : 'Yours')

const activeTab = useTabHash(new Set(['documents', 'search', 'agents', 'settings']), 'documents')
const tabs = computed(() => [
  { label: `Documents (${documents.value.length})`, value: 'documents' },
  { label: 'Try a search', value: 'search' },
  { label: `Agents (${kb.value?.used_by ?? 0})`, value: 'agents' },
  { label: 'Settings', value: 'settings' }
])

const queue = useKbUploadQueue()
watch(id, v => queue.start(v), { immediate: true })

const confirmingDelete = ref(false)
const agentsQ = useKBAgentsQuery(id, () => activeTab.value === 'search' || activeTab.value === 'settings' || confirmingDelete.value)
const agentNames = computed(() => agentsQ.data.value?.data ?? null)

// ── View a document (from the table, or a passage a search found) ──
const viewing = ref<KBDocumentOut | null>(null)
const viewAt = ref<number | null>(null)
function view(doc: KBDocumentOut, at: number | null = null) {
  viewAt.value = at
  viewing.value = doc
}
function viewPassage(docId: string, index: number) {
  const doc = documents.value.find(d => d.id === docId)
  if (doc) view(doc, index)
}
// A cited source (run / chat) opens here: ?doc=…&at=… — once its documents are in.
const router = useRouter()
watch([() => route.query.doc, docsData], ([docId]) => {
  if (typeof docId !== 'string' || !docsData.value) return
  const doc = documents.value.find(d => d.id === docId)
  const at = Number(route.query.at)
  if (doc && doc.status === 'ready') view(doc, Number.isInteger(at) && at >= 0 ? at : null)
  else toast.add({ title: doc ? `${doc.filename} isn't ready — see its status below` : 'That document isn\'t in this knowledge base any more', color: 'warning' })
  router.replace({ query: {}, hash: route.hash })
}, { immediate: true })

// ── Settings ──────────────────────────────────────────────
const updateKB = useUpdateKBMutation(id)
async function onUpdate(data: { name: string, description?: string }) {
  try {
    await updateKB.mutateAsync(data)
    toast.add({ title: 'Saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t save it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
// Made while the organization was selected (before KBs were yours by default): take it back.
const makePersonal = useMakeKBPersonalMutation(id)
async function onMakePersonal() {
  try {
    await makePersonal.mutateAsync()
    toast.add({ title: 'Now yours', description: 'The organization\'s agents no longer use it.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t make it yours', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const remove = useDeleteKBMutation()
const inUse = computed(() => kb.value?.used_by ?? 0)
const deleteText = computed(() => {
  if (!inUse.value) return 'No agent uses it. Its documents and passages are removed. This can\'t be undone.'
  const names = agentNames.value?.agents.map(a => a.name) ?? []
  const shown = names.slice(0, 5).join(', ')
  const more = inUse.value - Math.min(names.length, 5)
  return `${inUse.value} agent${inUse.value === 1 ? ' uses' : 's use'} it${shown ? ` (${shown}${more > 0 ? ` and ${more} more` : ''})` : ''}. `
    + 'Deleting it takes it off them, and their managers are told. Its documents and passages are removed.'
})
async function deleteKB() {
  try {
    await remove.mutateAsync({ id: id.value, detach: inUse.value > 0 })
    toast.add({ title: `${kb.value?.name ?? 'Knowledge base'} deleted`, color: 'success' })
    confirmingDelete.value = false
    await navigateTo('/knowledge-bases')
  } catch (err: unknown) {
    // Someone added it to an agent meanwhile: the dialog names them now.
    if (getErrorCode(err) === 'KB_IN_USE') {
      await Promise.all([refetch(), agentsQ.refetch()])
      return
    }
    toast.add({ title: 'Couldn\'t delete it', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="kb-detail">
    <template #header>
      <UDashboardNavbar :title="kb?.name ?? 'Knowledge base'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-5">
        <UButton
          to="/knowledge-bases"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          label="Knowledge Bases"
          class="-ml-2"
        />

        <div
          v-if="isLoading"
          class="space-y-3"
          aria-busy="true"
        >
          <USkeleton class="h-10 w-72 rounded-lg" />
          <USkeleton class="h-64 rounded-2xl" />
        </div>

        <UEmpty
          v-else-if="isError || !kb"
          icon="i-lucide-database"
          title="Knowledge base not found"
          description="It may have been deleted, or you can't see it."
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }, { label: 'Knowledge Bases', to: '/knowledge-bases' }]"
        />

        <template v-else>
          <div class="space-y-1">
            <h1 class="text-xl font-semibold wrap-break-word">
              {{ kb.name }}
            </h1>
            <p
              class="text-sm text-toned"
              data-testid="kb-summary"
            >
              {{ whose }} · {{ kbCounts(kb) }} · {{ usedBy(kb.used_by) }} · {{ formatFileSize(kb.total_size_bytes) }}
            </p>
            <p
              v-if="kb.description"
              class="text-sm text-toned max-w-3xl whitespace-pre-wrap wrap-break-word"
            >
              {{ kb.description }}
            </p>
          </div>

          <UAlert
            v-if="!canManage"
            icon="i-lucide-lock"
            color="neutral"
            variant="subtle"
            title="View only"
            description="The organization's knowledge base: you can use it in its agents and try a search. Only its owner and admins add or change documents."
            data-testid="kb-view-only"
          />

          <UTabs
            v-model="activeTab"
            :items="tabs"
            :content="false"
            variant="link"
            class="w-full min-w-0"
            :ui="{ list: 'overflow-x-auto overflow-y-hidden', trigger: 'shrink-0' }"
          />

          <!-- Documents -->
          <div
            v-if="activeTab === 'documents'"
            class="space-y-5"
          >
            <KbUploadQueue
              v-if="canManage"
              :items="queue.items.value"
              :documents="documents"
              @add="queue.add"
              @remove="queue.remove"
              @clear="queue.clearFinished"
            />
            <KbDocumentTable
              :documents="documents"
              :loading="docsLoading"
              :kb-id="id"
              :can-manage="canManage"
              @view="view"
            />
          </div>

          <!-- Try a search -->
          <KbTrySearch
            v-else-if="activeTab === 'search'"
            :kb-id="id"
            :agents="agentNames?.agents"
            @view="viewPassage"
          />

          <!-- Agents -->
          <KbAgentsPanel
            v-else-if="activeTab === 'agents'"
            :kb="kb"
          />

          <!-- Settings -->
          <div
            v-else
            class="space-y-6 max-w-2xl"
          >
            <p class="text-sm">
              <span class="text-toned">Whose:</span> {{ kb.org_id ? `${whose} — its members use it in its agents; its owner and admins manage it` : 'Yours — only your own agents use it' }}
            </p>
            <UButton
              v-if="kb.org_id && canManage && madeByYou"
              size="sm"
              color="neutral"
              variant="outline"
              label="Make personal"
              :loading="makePersonal.isPending.value"
              @click="onMakePersonal"
            />
            <KbForm
              v-if="canManage"
              :key="kb.updated_at"
              :initial="kb"
              :loading="updateKB.isPending.value"
              is-edit
              @submit="onUpdate"
            />
            <section
              v-if="canManage"
              class="rounded-2xl border border-error/40 p-4 sm:p-5 space-y-2"
            >
              <h2 class="text-sm font-semibold">
                Delete this knowledge base
              </h2>
              <p class="text-sm text-toned">
                {{ inUse ? `${inUse} agent${inUse === 1 ? ' uses' : 's use'} it: deleting it takes it off them.` : 'No agent uses it.' }} Its documents and passages are removed.
              </p>
              <UButton
                label="Delete knowledge base"
                color="error"
                variant="outline"
                icon="i-lucide-trash-2"
                @click="confirmingDelete = true"
              />
            </section>
          </div>
        </template>
      </div>

      <KbDocumentDrawer
        :kb-id="id"
        :doc="viewing"
        :at="viewAt"
        @close="viewing = null"
      />
      <CommonConfirmModal
        :open="confirmingDelete"
        :title="`Delete ${kb?.name ?? 'this knowledge base'}?`"
        :description="deleteText"
        :confirm-label="inUse ? `Take it off ${inUse} agent${inUse === 1 ? '' : 's'} and delete` : 'Delete knowledge base'"
        :loading="remove.isPending.value"
        @close="confirmingDelete = false"
        @confirm="deleteKB"
      />
    </template>
  </UDashboardPanel>
</template>
