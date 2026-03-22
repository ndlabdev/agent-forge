<script setup lang="ts">
import { useAgentKBsQuery, useAssignKBsMutation, useKnowledgeBasesQuery } from '~/queries/useKnowledgeBases'

const props = defineProps<{
  agentId: string
}>()

const toast = useToast()
const showAssignModal = ref(false)
const removingId = ref<string | null>(null)

const { data: agentKBsData, isLoading } = useAgentKBsQuery(() => props.agentId)
const { data: allKBsData } = useKnowledgeBasesQuery({ enabled: showAssignModal })
const assignMutation = useAssignKBsMutation(() => props.agentId)

const assignedKBs = computed(() => agentKBsData.value?.data ?? [])
const assignedIds = computed(() => assignedKBs.value.map(kb => kb.id))

const availableKBs = computed(() =>
  (allKBsData.value?.data ?? []).filter(kb => !assignedIds.value.includes(kb.id))
)

async function onAssign(kbId: string) {
  try {
    await assignMutation.mutateAsync({ kb_ids: [...assignedIds.value, kbId] })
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
    await assignMutation.mutateAsync({ kb_ids: assignedIds.value.filter(id => id !== kbId) })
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
          </p>
        </div>
        <UButton
          icon="i-lucide-x"
          size="xs"
          color="error"
          variant="ghost"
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
          <div
            v-for="kb in availableKBs"
            :key="kb.id"
            class="flex items-center gap-3 p-3 rounded-lg border border-gray-200 dark:border-gray-800 hover:border-primary cursor-pointer transition-colors"
            @click="onAssign(kb.id)"
          >
            <UIcon
              name="i-lucide-database"
              class="w-5 h-5 text-muted shrink-0"
            />
            <div class="flex-1 min-w-0">
              <p class="text-sm font-medium">
                {{ kb.name }}
              </p>
              <p class="text-xs text-muted">
                {{ kb.total_documents }} doc{{ kb.total_documents !== 1 ? 's' : '' }}
              </p>
            </div>
            <UIcon
              name="i-lucide-plus"
              class="w-4 h-4 text-muted"
            />
          </div>
        </div>
      </template>
    </UModal>
  </div>
</template>
