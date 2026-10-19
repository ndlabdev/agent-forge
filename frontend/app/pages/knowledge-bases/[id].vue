<script setup lang="ts">
import {
  useKnowledgeBaseQuery,
  useMakeKBPersonalMutation,
  useUpdateKBMutation,
  useKBDocumentsQuery,
  useUploadKBDocumentMutation
} from '~/queries/useKnowledgeBases'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const id = computed(() => route.params.id as string)

const toast = useToast()
const { data: kbData, isLoading } = useKnowledgeBaseQuery(id)
const updateKB = useUpdateKBMutation(id)
const { data: docsData, isLoading: docsLoading } = useKBDocumentsQuery(id)
const uploadDoc = useUploadKBDocumentMutation(id)

const kb = computed(() => kbData.value?.data ?? null)
const documents = computed(() => docsData.value?.data ?? [])
// An organization's KB: its owner and admins change it; members use it in its agents.
const canManage = computed(() => kb.value?.can_manage !== false)
const { data: me } = useUserQuery()
const madeByYou = computed(() => !!kb.value && kb.value.user_id === me.value?.data?.id)

const activeTab = ref('documents')
const tabs = computed(() => [
  { label: 'Documents', value: 'documents', icon: 'i-lucide-file-text' },
  ...(canManage.value ? [{ label: 'Settings', value: 'settings', icon: 'i-lucide-settings' }] : [])
])

// Made while the organization was selected (before KBs were yours by default): take it back.
const makePersonal = useMakeKBPersonalMutation(id)
async function onMakePersonal() {
  try {
    await makePersonal.mutateAsync()
    toast.add({ title: 'Now yours', description: 'The organization\'s agents no longer use it.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

async function onUpdate(data: { name: string, description?: string }) {
  try {
    await updateKB.mutateAsync(data)
    toast.add({ title: 'Knowledge base updated', color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to update knowledge base.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function onUpload(file: File) {
  try {
    await uploadDoc.mutateAsync(file)
    toast.add({ title: `Uploading "${file.name}"...`, color: 'success' })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to upload document.')
    toast.add({ title: 'Upload failed', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="kb-detail">
    <template #header>
      <UDashboardNavbar :title="kb?.name ?? 'Knowledge Base'">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-2">
            <UBadge
              v-if="kb"
              size="sm"
              :color="kb.status === 'active' ? 'success' : 'neutral'"
              variant="subtle"
            >
              {{ kb.total_documents }} doc{{ kb.total_documents !== 1 ? 's' : '' }}
            </UBadge>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Loading -->
      <div
        v-if="isLoading"
        class="space-y-4"
      >
        <USkeleton class="h-10 w-64 rounded-lg" />
        <USkeleton class="h-96 rounded-lg" />
      </div>

      <template v-else-if="kb">
        <div class="flex items-center gap-2.5">
          <UButton
            to="/knowledge-bases"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
            class="mb-4"
          >
            Back to Knowledge Bases
          </UButton>
        </div>

        <UAlert
          v-if="kb.scope === 'org'"
          class="mb-4"
          color="neutral"
          variant="subtle"
          icon="i-lucide-building-2"
          :title="canManage ? 'The organization\'s knowledge base' : 'The organization\'s knowledge base — you use it'"
          :description="canManage
            ? 'Its members use it in the organization\'s agents; only its owner and admins add or delete documents.'
            : 'You can use it in the organization\'s agents. Adding or deleting documents is for its owner and admins.'"
          data-testid="kb-scope"
        >
          <template
            v-if="canManage && madeByYou"
            #actions
          >
            <UButton
              size="xs"
              color="neutral"
              variant="outline"
              :loading="makePersonal.isPending.value"
              label="Make personal"
              @click="onMakePersonal"
            />
          </template>
        </UAlert>

        <!-- Tabs -->
        <div class="flex gap-2 mb-6">
          <UButton
            v-for="tab in tabs"
            :key="tab.value"
            :icon="tab.icon"
            :variant="activeTab === tab.value ? 'solid' : 'ghost'"
            :color="activeTab === tab.value ? 'primary' : 'neutral'"
            size="sm"
            @click="activeTab = tab.value"
          >
            {{ tab.label }}
          </UButton>
        </div>

        <!-- Documents tab -->
        <div
          v-show="activeTab === 'documents'"
          class="space-y-5"
        >
          <KbDocumentUpload
            v-if="canManage"
            :uploading="uploadDoc.isPending.value"
            @upload="onUpload"
          />

          <KbDocumentTable
            :documents="documents"
            :loading="docsLoading"
            :kb-id="id"
            :can-manage="canManage"
          />
        </div>

        <!-- Settings tab -->
        <div
          v-if="canManage"
          v-show="activeTab === 'settings'"
          class="max-w-2xl"
        >
          <KbForm
            :initial="kb"
            :loading="updateKB.isPending.value"
            is-edit
            @submit="onUpdate"
          />
        </div>
      </template>
    </template>
  </UDashboardPanel>
</template>
