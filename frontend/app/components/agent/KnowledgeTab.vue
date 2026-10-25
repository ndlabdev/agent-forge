<script setup lang="ts">
import type { KBOut } from '~/types/knowledge-base'
import { useAgentKBsQuery, useAssignKBsMutation, useKnowledgeBasesQuery } from '~/queries/useKnowledgeBases'
import { useUserQuery } from '~/queries/useUser'
import { kbCounts } from '~/utils/kb'

/** The knowledge bases an agent reads (docs/KNOWLEDGE_BASES_UI_PLAN.md §3.5). */
const props = defineProps<{
  agentId: string
  /** The agent's organization (none: personal — yours): its runs read only KBs of its scope (backend core/org_scope). */
  orgId?: string | null
}>()
const { data: me } = useUserQuery()

const toast = useToast()
const picking = ref(false)
const removingId = ref<string | null>(null)
const find = ref('')

const { data: agentKBsData, isLoading, isError, refetch } = useAgentKBsQuery(() => props.agentId)
const { data: allKBsData, isLoading: allLoading } = useKnowledgeBasesQuery({ enabled: picking })
const assignMutation = useAssignKBsMutation(() => props.agentId)

const assignedKBs = computed(() => agentKBsData.value?.data ?? [])
const assignedIds = computed(() => assignedKBs.value.map(kb => kb.id))
// What is kept when one is added or taken off: those its runs read (one of another
// scope, attached before, goes — the server would refuse it).
const keptIds = computed(() => assignedKBs.value.filter(kb => kb.in_use !== false).map(kb => kb.id))

// Only KBs of its scope: an organization's agent, its organization's; a personal agent, its owner's own.
const availableKBs = computed(() => {
  const q = find.value.trim().toLowerCase()
  return (allKBsData.value?.data ?? []).filter(kb => !assignedIds.value.includes(kb.id)
    && (props.orgId ? kb.org_id === props.orgId : !kb.org_id && kb.user_id === me.value?.data?.id)
    && (!q || kb.name.toLowerCase().includes(q)))
})

function warning(kb: KBOut): string | null {
  if (kb.in_use === false) {
    return `Not used: it is ${kb.scope === 'org' ? 'an organization\'s' : 'someone\'s personal'} knowledge base, and this agent is ${props.orgId ? 'an organization\'s' : 'personal'}. Take it off, or make the KB ${props.orgId ? 'the organization\'s' : 'yours'}.`
  }
  if (!kb.total_documents) return kb.documents_processing ? 'Its documents are still being processed.' : 'It has no ready documents yet — the agent finds nothing in it.'
  if (kb.documents_failed) return `${kb.documents_failed} of its documents failed — the agent doesn't find them.`
  return null
}

async function onAssign(kb: KBOut) {
  try {
    await assignMutation.mutateAsync({ kb_ids: [...keptIds.value, kb.id] })
    toast.add({ title: `It now reads ${kb.name}`, color: 'success' })
    picking.value = false
    find.value = ''
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t add it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function onRemove(kb: KBOut) {
  removingId.value = kb.id
  try {
    await assignMutation.mutateAsync({ kb_ids: keptIds.value.filter(id => id !== kb.id) })
    toast.add({ title: `It no longer reads ${kb.name}`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t take it off', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    removingId.value = null
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <p class="text-sm text-toned max-w-2xl">
        Before answering, the agent looks in these knowledge bases and uses the passages that match well. It can also search them again while it works, and cites what it used.
      </p>
      <UButton
        icon="i-lucide-plus"
        size="sm"
        label="Add knowledge base"
        @click="picking = true"
      />
    </div>

    <div
      v-if="isLoading"
      class="space-y-3"
      aria-busy="true"
    >
      <USkeleton
        v-for="i in 2"
        :key="i"
        class="h-16 rounded-xl"
      />
    </div>
    <UAlert
      v-else-if="isError"
      color="error"
      variant="subtle"
      title="Couldn't load its knowledge bases"
      :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
    />
    <div
      v-else-if="!assignedKBs.length"
      class="rounded-xl border border-dashed border-default p-6 text-center"
    >
      <UIcon
        name="i-lucide-database"
        class="size-8 text-toned mx-auto mb-2"
      />
      <p class="text-sm font-medium">
        It reads no knowledge base
      </p>
      <p class="text-sm text-toned mt-1">
        Add your help articles, policies or product docs, and it answers from them — with sources.
      </p>
    </div>

    <ul
      v-else
      class="space-y-2"
      data-testid="agent-kbs"
    >
      <li
        v-for="kb in assignedKBs"
        :key="kb.id"
        class="flex items-start gap-3 p-3 sm:p-4 rounded-xl border border-default"
      >
        <UIcon
          name="i-lucide-database"
          class="size-5 text-toned shrink-0 mt-0.5"
        />
        <div class="flex-1 min-w-0 space-y-0.5">
          <NuxtLink
            :to="`/knowledge-bases/${kb.id}`"
            class="text-sm font-medium underline-offset-2 hover:underline"
          >
            {{ kb.name }}
          </NuxtLink>
          <p class="text-xs text-toned">
            {{ kbCounts(kb) }} · {{ formatFileSize(kb.total_size_bytes) }}<template v-if="kb.scope === 'org'">
              · the organization's
            </template>
          </p>
          <p
            v-if="warning(kb)"
            class="text-xs flex items-start gap-1.5"
            :data-testid="kb.in_use === false ? 'kb-not-in-use' : 'kb-warning'"
          >
            <UIcon
              name="i-lucide-triangle-alert"
              class="size-3.5 shrink-0 text-warning mt-px"
            />
            <span>{{ warning(kb) }}</span>
          </p>
          <NuxtLink
            :to="`/knowledge-bases/${kb.id}#search`"
            class="text-xs text-toned underline underline-offset-2"
          >
            Try a search
          </NuxtLink>
        </div>
        <UButton
          icon="i-lucide-x"
          size="xs"
          color="neutral"
          variant="ghost"
          :aria-label="`Take ${kb.name} off this agent`"
          :loading="removingId === kb.id"
          :disabled="removingId !== null && removingId !== kb.id"
          @click="onRemove(kb)"
        />
      </li>
    </ul>

    <UModal
      v-model:open="picking"
      title="Add a knowledge base"
      :description="orgId ? 'The organization\'s knowledge bases.' : 'Your own knowledge bases.'"
    >
      <template #body>
        <div class="space-y-3">
          <UInput
            v-model="find"
            icon="i-lucide-search"
            placeholder="Search knowledge bases"
            aria-label="Search knowledge bases"
            class="w-full"
          />
          <USkeleton
            v-if="allLoading"
            class="h-24 rounded-lg"
          />
          <div
            v-else-if="!availableKBs.length"
            class="text-center py-4 space-y-3"
          >
            <p class="text-sm text-toned">
              {{ find ? 'None matches.' : 'No other knowledge base it can read.' }}
            </p>
            <UButton
              to="/knowledge-bases/new"
              icon="i-lucide-plus"
              size="sm"
              variant="outline"
              label="New knowledge base"
            />
          </div>
          <ul
            v-else
            class="space-y-1.5 max-h-80 overflow-y-auto"
          >
            <li
              v-for="kb in availableKBs"
              :key="kb.id"
            >
              <button
                type="button"
                class="w-full text-left flex items-center gap-3 p-3 rounded-lg border border-default hover:border-primary focus-visible:outline-2 focus-visible:outline-primary transition-colors disabled:opacity-60"
                :aria-label="`Add ${kb.name}`"
                :disabled="assignMutation.isPending.value"
                @click="onAssign(kb)"
              >
                <span class="flex-1 min-w-0">
                  <span class="block text-sm font-medium truncate">{{ kb.name }}</span>
                  <span class="block text-xs text-toned">{{ kbCounts(kb) }}</span>
                </span>
                <UIcon
                  name="i-lucide-plus"
                  class="size-4 text-toned"
                />
              </button>
            </li>
          </ul>
        </div>
      </template>
    </UModal>
  </div>
</template>
