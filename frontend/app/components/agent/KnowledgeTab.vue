<script setup lang="ts">
import { useAgentKBsQuery, useAssignKBsMutation, useKnowledgeBasesQuery } from '~/queries/useKnowledgeBases'
import { useUserQuery } from '~/queries/useUser'

const props = defineProps<{
  agentId: string
  /** The agent's organization (none: personal — yours): its runs read only KBs of its scope (backend core/org_scope). */
  orgId?: string | null
}>()
const { data: me } = useUserQuery()

const toast = useToast()
const showAssignModal = ref(false)
const removingId = ref<string | null>(null)

const { data: agentKBsData, isLoading } = useAgentKBsQuery(() => props.agentId)
const { data: allKBsData } = useKnowledgeBasesQuery({ enabled: showAssignModal })
const assignMutation = useAssignKBsMutation(() => props.agentId)

const assignedKBs = computed(() => agentKBsData.value?.data ?? [])
const assignedIds = computed(() => assignedKBs.value.map(kb => kb.id))
// What is kept when one is added or taken off: those its runs read (one of another
// scope, attached before, goes — the server would refuse it).
const keptIds = computed(() => assignedKBs.value.filter(kb => kb.in_use !== false).map(kb => kb.id))

// Only KBs of its scope: an organization's agent, its organization's; a personal agent, its owner's own.
const availableKBs = computed(() =>
  (allKBsData.value?.data ?? []).filter(kb => !assignedIds.value.includes(kb.id)
    && (props.orgId ? kb.org_id === props.orgId : !kb.org_id && kb.user_id === me.value?.data?.id))
)

async function onAssign(kbId: string) {
  try {
    await assignMutation.mutateAsync({ kb_ids: [...keptIds.value, kbId] })
    toast.add({ title: 'Knowledge base assigned', color: 'success' })
    showAssignModal.value = false
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to assign knowledge base.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function onRemove(kbId: string) {
  removingId.value = kbId
  try {
    await assignMutation.mutateAsync({ kb_ids: keptIds.value.filter(id => id !== kbId) })
    toast.add({ title: 'Knowledge base removed', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to remove knowledge base.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    removingId.value = null
  }
}
</script>

<template>
  <div class="space-y-4">
    <!-- Header -->
    <div class="flex items-center justify-between">
      <p class="text-sm text-muted">
        Assigned knowledge bases provide context to your agent during runs.
      </p>
      <UButton
        icon="i-lucide-plus"
        size="sm"
        @click="showAssignModal = true"
      >
        Assign KB
      </UButton>
    </div>

    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton
        v-for="i in 2"
        :key="i"
        class="h-16 rounded-lg"
      />
    </div>

    <!-- Empty -->
    <div
      v-else-if="assignedKBs.length === 0"
      class="text-center py-8"
    >
      <UIcon
        name="i-lucide-database"
        class="w-8 h-8 text-muted mx-auto mb-2"
      />
      <p class="text-sm text-muted">
        No knowledge bases assigned
      </p>
      <p class="text-xs text-muted mt-1">
        Assign a knowledge base to give your agent access to document context.
      </p>
    </div>

    <!-- Assigned KBs -->
    <div
      v-else
      class="space-y-2"
    >
      <div
        v-for="kb in assignedKBs"
        :key="kb.id"
        class="flex items-center gap-3 p-3 sm:p-4 rounded-lg border border-gray-200 dark:border-gray-800"
      >
        <UIcon
          name="i-lucide-database"
          class="w-5 h-5 text-primary shrink-0"
        />
        <div class="flex-1 min-w-0">
          <NuxtLink
            :to="`/knowledge-bases/${kb.id}`"
            class="text-sm font-medium hover:text-primary transition-colors"
          >
            {{ kb.name }}
          </NuxtLink>
          <p class="text-xs text-muted mt-0.5">
            {{ kb.total_documents }} doc{{ kb.total_documents !== 1 ? 's' : '' }} — {{ formatFileSize(kb.total_size_bytes) }}
            <template v-if="kb.scope === 'org'">
              · the organization's
            </template>
          </p>
          <p
            v-if="kb.in_use === false"
            class="text-xs text-amber-600 dark:text-amber-400 mt-0.5"
            data-testid="kb-not-in-use"
          >
            Not used: it is {{ kb.scope === 'org' ? "an organization's" : "someone's personal" }} knowledge base, and this agent is
            {{ orgId ? "an organization's" : 'personal' }}. Take it off, or make the KB {{ orgId ? "the organization's" : 'yours' }}.
          </p>
        </div>
        <UButton
          icon="i-lucide-x"
          size="xs"
          color="error"
          variant="ghost"
          :aria-label="`Take ${kb.name} off this agent`"
          :loading="removingId === kb.id"
          :disabled="removingId !== null && removingId !== kb.id"
          @click="onRemove(kb.id)"
        />
      </div>
    </div>

    <!-- Assign Modal -->
    <UModal v-model:open="showAssignModal">
      <template #header>
        <div class="flex items-center gap-2">
          <UIcon
            name="i-lucide-database"
            class="w-5 h-5 text-primary"
          />
          <h3 class="text-base font-semibold">
            Assign Knowledge Base
          </h3>
        </div>
      </template>

      <template #body>
        <div
          v-if="availableKBs.length === 0"
          class="text-center py-6"
        >
          <p class="text-sm text-muted">
            No available knowledge bases.
          </p>
          <UButton
            to="/knowledge-bases/new"
            icon="i-lucide-plus"
            size="sm"
            variant="outline"
            class="mt-3"
          >
            Create Knowledge Base
          </UButton>
        </div>

        <div
          v-else
          class="space-y-2"
        >
          <button
            v-for="kb in availableKBs"
            :key="kb.id"
            type="button"
            class="w-full text-left flex items-center gap-3 p-3 rounded-lg border border-default hover:border-primary focus-visible:outline-2 focus-visible:outline-primary transition-colors"
            :aria-label="`Use ${kb.name}`"
            @click="onAssign(kb.id)"
          >
            <UIcon
              name="i-lucide-database"
              class="w-5 h-5 text-muted shrink-0"
            />
            <span class="flex-1 min-w-0">
              <span class="block text-sm font-medium">{{ kb.name }}</span>
              <span class="block text-xs text-toned">{{ kb.total_documents }} ready document{{ kb.total_documents !== 1 ? 's' : '' }}</span>
            </span>
            <UIcon
              name="i-lucide-plus"
              class="w-4 h-4 text-muted"
            />
          </button>
        </div>
      </template>
    </UModal>
  </div>
</template>
