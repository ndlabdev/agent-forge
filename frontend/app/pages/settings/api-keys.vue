<script setup lang="ts">
import { useApiKeysQuery, useCreateApiKeyMutation, useToggleApiKeyMutation, useDeleteApiKeyMutation } from '~/queries/useApiKeys'
import { getErrorMessage } from '~/utils/error'

const toast = useToast()

const { data, isLoading } = useApiKeysQuery()
const createMutation = useCreateApiKeyMutation()
const toggleMutation = useToggleApiKeyMutation()
const deleteMutation = useDeleteApiKeyMutation()

const apiKeys = computed(() => data.value?.data ?? [])
const hasActiveKey = computed(() => apiKeys.value.some(k => k.is_active))

const showAddForm = ref(false)

// Confirm dialog state
const confirmAction = ref<{ type: 'toggle' | 'delete', id: string, hint: string, isActive: boolean } | null>(null)
const showConfirm = ref(false)

function openConfirm(type: 'toggle' | 'delete', key: { id: string, key_hint: string | null, is_active: boolean }) {
  confirmAction.value = { type, id: key.id, hint: key.key_hint ?? '••••••', isActive: key.is_active }
  showConfirm.value = true
}

function closeConfirm() {
  showConfirm.value = false
}

async function handleAdd(provider: string, apiKey: string) {
  try {
    await createMutation.mutateAsync({ provider, api_key: apiKey })
    toast.add({ title: 'API key added', description: `Your ${provider} API key has been securely stored.`, color: 'success' })
    showAddForm.value = false
  } catch (err: unknown) {
    toast.add({ title: 'Failed to add key', description: getErrorMessage(err, 'Could not save API key.'), color: 'error' })
  }
}

async function handleConfirm() {
  if (!confirmAction.value) return
  const { type, id, isActive } = confirmAction.value

  try {
    if (type === 'toggle') {
      await toggleMutation.mutateAsync(id)
      toast.add({ title: isActive ? 'API key disabled' : 'API key enabled', color: 'success' })
    } else {
      await deleteMutation.mutateAsync(id)
      toast.add({ title: 'API key deleted', color: 'success' })
    }
  } catch (err: unknown) {
    const action = type === 'toggle' ? 'toggle' : 'delete'
    toast.add({ title: 'Error', description: getErrorMessage(err, `Could not ${action} API key.`), color: 'error' })
  } finally {
    closeConfirm()
  }
}
</script>

<template>
  <div>
    <div class="max-w-3xl space-y-6">
      <SettingsPageHeader
        title="Model provider keys"
        description="Your own OpenAI, Anthropic or Google key (BYOK). A run of a model whose provider has your key uses it, and spends no credits."
        scope="Yours alone: used for the runs you start, in any space. Nobody else sees them."
      >
        <template #below>
          <p class="text-xs text-toned">
            Encrypted (AES-256-GCM) before it's stored, only its last 4 characters shown, never written to logs.
            {{ hasActiveKey ? 'Runs with a key of yours spend no credits.' : 'Without one, runs spend credits.' }}
          </p>
        </template>
        <UButton
          v-if="!showAddForm"
          label="Add a key"
          icon="i-lucide-plus"
          size="sm"
          @click="showAddForm = true"
        />
      </SettingsPageHeader>

      <!-- Loading -->
      <div
        v-if="isLoading"
        class="space-y-3"
      >
        <USkeleton class="h-24 rounded-xl" />
        <USkeleton class="h-24 rounded-xl" />
      </div>

      <template v-else>
        <!-- Add Key Form -->
        <ApiKeyAddForm
          v-if="showAddForm"
          :loading="createMutation.isPending.value"
          @save="handleAdd"
          @cancel="showAddForm = false"
        />

        <!-- Keys List -->
        <div v-if="apiKeys.length">
          <div class="flex items-center gap-2 px-1 mb-3">
            <h2 class="text-sm font-semibold">
              Your Keys
            </h2>
            <UBadge
              color="neutral"
              variant="subtle"
              size="sm"
            >
              {{ apiKeys.length }}
            </UBadge>
          </div>
          <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
            <ApiKeyCard
              v-for="key in apiKeys"
              :key="key.id"
              :api-key="key"
              @toggle="openConfirm('toggle', key)"
              @delete="openConfirm('delete', key)"
            />
          </div>
        </div>

        <!-- Empty State -->
        <div
          v-if="!apiKeys.length && !showAddForm"
          class="rounded-xl border border-dashed border-default p-8 sm:p-12 text-center"
        >
          <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
            <UIcon
              name="i-lucide-key-round"
              class="size-6 text-muted"
            />
          </div>
          <p class="text-sm font-medium mt-4">
            No provider keys yet
          </p>
          <p class="text-xs text-muted mt-1 max-w-xs mx-auto">
            Add an Anthropic, OpenAI or Google key: runs of its models then use your own account, not credits.
          </p>
          <UButton
            label="Add your first key"
            icon="i-lucide-plus"
            class="mt-5"
            @click="showAddForm = true"
          />
        </div>
      </template>
    </div>

    <!-- Confirm Dialog -->
    <ApiKeyConfirmModal
      :open="showConfirm"
      :action="confirmAction"
      :loading="confirmAction?.type === 'delete' ? deleteMutation.isPending.value : toggleMutation.isPending.value"
      @close="closeConfirm"
      @confirm="handleConfirm"
      @after:leave="confirmAction = null"
    />
  </div>
</template>
