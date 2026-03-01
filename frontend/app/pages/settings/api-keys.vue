<script setup lang="ts">
import { useApiKeysQuery, useCreateApiKeyMutation, useToggleApiKeyMutation, useDeleteApiKeyMutation } from '~/queries/useApiKeys'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const toast = useToast()

const { data, isLoading } = useApiKeysQuery()
const createMutation = useCreateApiKeyMutation()
const toggleMutation = useToggleApiKeyMutation()
const deleteMutation = useDeleteApiKeyMutation()

const apiKeys = computed(() => data.value?.data ?? [])

const showAddForm = ref(false)
const newApiKey = ref('')

// Confirm dialog state — keep data until transition ends to avoid text flash
const confirmAction = ref<{ type: 'toggle' | 'delete'; id: string; hint: string; isActive: boolean } | null>(null)
const showConfirm = ref(false)

function openConfirm(type: 'toggle' | 'delete', key: { id: string; key_hint: string | null; is_active: boolean }) {
  confirmAction.value = { type, id: key.id, hint: key.key_hint ?? '••••••', isActive: key.is_active }
  showConfirm.value = true
}

function closeConfirm() {
  showConfirm.value = false
}

function clearConfirmData() {
  confirmAction.value = null
}

async function handleAdd() {
  if (!newApiKey.value.trim()) return

  try {
    await createMutation.mutateAsync({ provider: 'anthropic', api_key: newApiKey.value.trim() })
    toast.add({ title: 'API key added', description: 'Your Anthropic API key has been securely stored.', color: 'success' })
    newApiKey.value = ''
    showAddForm.value = false
  }
  catch (err: unknown) {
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
    }
    else {
      await deleteMutation.mutateAsync(id)
      toast.add({ title: 'API key deleted', color: 'success' })
    }
  }
  catch (err: unknown) {
    const action = type === 'toggle' ? 'toggle' : 'delete'
    toast.add({ title: 'Error', description: getErrorMessage(err, `Could not ${action} API key.`), color: 'error' })
  }
  finally {
    closeConfirm()
  }
}

function formatDate(dateStr: string) {
  return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}
</script>

<template>
  <UDashboardPanel id="api-keys">
    <template #header>
      <UDashboardNavbar title="API Keys">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl space-y-6">
        <!-- Back link -->
        <NuxtLink
          to="/settings"
          class="inline-flex items-center gap-1.5 text-sm text-muted hover:text-foreground transition-colors"
        >
          <UIcon
            name="i-lucide-arrow-left"
            class="w-4 h-4"
          />
          Back to Settings
        </NuxtLink>

        <!-- Header -->
        <div>
          <h1 class="text-xl font-bold">
            Bring Your Own Key
          </h1>
          <p class="text-sm text-muted mt-1">
            Add your own Anthropic API key to use your account's quota instead of credits.
            Your key is encrypted with AES-256-GCM and never stored in plain text.
          </p>
        </div>

        <!-- How it works -->
        <div class="flex items-start gap-3 rounded-xl border border-blue-200 dark:border-blue-800/50 bg-blue-50 dark:bg-blue-950/30 p-4">
          <UIcon
            name="i-lucide-info"
            class="w-5 h-5 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5"
          />
          <div class="text-sm text-blue-800 dark:text-blue-300">
            <p class="font-medium">
              How it works
            </p>
            <ul class="mt-1.5 space-y-1 text-blue-700 dark:text-blue-400">
              <li>When an active API key is present, agent runs use your key directly.</li>
              <li>No credits are deducted for runs that use your own key.</li>
              <li>You can disable or delete your key at any time to switch back to credits.</li>
            </ul>
          </div>
        </div>

        <!-- Security Notice -->
        <div class="rounded-xl border border-green-200 dark:border-green-800/50 bg-green-50 dark:bg-green-950/30 p-4">
          <div class="flex items-center gap-2 mb-3">
            <UIcon
              name="i-lucide-shield-check"
              class="w-5 h-5 text-green-600 dark:text-green-400"
            />
            <p class="text-sm font-medium text-green-800 dark:text-green-300">
              Your key is safe with us
            </p>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div
              v-for="item in [
                { icon: 'i-lucide-lock-keyhole', text: 'Encrypted with AES-256-GCM before storage — we never store plain text' },
                { icon: 'i-lucide-eye-off', text: 'Only the last 4 characters are visible — full key is never exposed in the UI or API' },
                { icon: 'i-lucide-server-off', text: 'Key is decrypted only at runtime in memory — never written to logs or disk' },
                { icon: 'i-lucide-trash-2', text: 'Delete anytime to permanently remove — the encrypted data is erased from our database' }
              ]"
              :key="item.icon"
              class="flex items-start gap-2.5"
            >
              <UIcon
                :name="item.icon"
                class="w-4 h-4 text-green-600 dark:text-green-400 shrink-0 mt-0.5"
              />
              <span class="text-xs text-green-700 dark:text-green-400 leading-relaxed">{{ item.text }}</span>
            </div>
          </div>
        </div>

        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-3"
        >
          <USkeleton class="h-20 rounded-xl" />
          <USkeleton class="h-20 rounded-xl" />
        </div>

        <template v-else>
          <!-- Existing Keys -->
          <div
            v-if="apiKeys.length"
            class="space-y-3"
          >
            <div
              v-for="key in apiKeys"
              :key="key.id"
              class="flex items-center justify-between gap-4 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4"
            >
              <div class="flex items-center gap-3 min-w-0">
                <div class="flex items-center justify-center w-10 h-10 rounded-lg shrink-0"
                     :class="key.is_active ? 'bg-green-100 dark:bg-green-900/30' : 'bg-gray-100 dark:bg-gray-800'"
                >
                  <UIcon
                    name="i-lucide-key"
                    class="w-5 h-5"
                    :class="key.is_active ? 'text-green-600 dark:text-green-400' : 'text-gray-400 dark:text-gray-500'"
                  />
                </div>
                <div class="min-w-0">
                  <div class="flex items-center gap-2">
                    <span class="text-sm font-medium font-mono">
                      {{ key.key_hint ?? '••••••' }}
                    </span>
                    <UBadge
                      :color="key.is_active ? 'success' : 'neutral'"
                      variant="subtle"
                      size="sm"
                    >
                      {{ key.is_active ? 'Active' : 'Disabled' }}
                    </UBadge>
                  </div>
                  <p class="text-xs text-muted mt-0.5">
                    Added {{ formatDate(key.created_at) }}
                    <template v-if="key.last_used_at">
                      &middot; Last used {{ formatDate(key.last_used_at) }}
                    </template>
                  </p>
                </div>
              </div>

              <div class="flex items-center gap-1.5 shrink-0">
                <UTooltip :text="key.is_active ? 'Disable' : 'Enable'">
                  <UButton
                    :icon="key.is_active ? 'i-lucide-pause' : 'i-lucide-play'"
                    size="sm"
                    variant="ghost"
                    color="neutral"
                    @click="openConfirm('toggle', key)"
                  />
                </UTooltip>

                <UTooltip text="Delete">
                  <UButton
                    icon="i-lucide-trash-2"
                    size="sm"
                    variant="ghost"
                    color="error"
                    @click="openConfirm('delete', key)"
                  />
                </UTooltip>
              </div>
            </div>
          </div>

          <!-- Empty State -->
          <div
            v-else-if="!showAddForm"
            class="text-center py-8 rounded-xl border border-dashed border-gray-300 dark:border-gray-700"
          >
            <UIcon
              name="i-lucide-key-round"
              class="w-10 h-10 text-muted mx-auto"
            />
            <p class="text-sm text-muted mt-3">
              No API keys added yet
            </p>
            <UButton
              label="Add API Key"
              icon="i-lucide-plus"
              class="mt-4"
              @click="showAddForm = true"
            />
          </div>

          <!-- Add Key Form -->
          <div v-if="showAddForm || apiKeys.length">
            <div
              v-if="!showAddForm && apiKeys.length"
              class="pt-2"
            >
              <UButton
                label="Add Another Key"
                icon="i-lucide-plus"
                variant="outline"
                @click="showAddForm = true"
              />
            </div>

            <div
              v-if="showAddForm"
              class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 space-y-4"
            >
              <div>
                <label class="block text-sm font-medium mb-1.5">Anthropic API Key</label>
                <UInput
                  v-model="newApiKey"
                  type="password"
                  placeholder="sk-ant-api03-..."
                  size="lg"
                  icon="i-lucide-key"
                />
                <p class="text-xs text-muted mt-1.5">
                  Your key is encrypted before storage and never logged or exposed.
                </p>
              </div>
              <div class="flex items-center gap-2">
                <UButton
                  label="Save Key"
                  icon="i-lucide-shield-check"
                  :loading="createMutation.isPending.value"
                  :disabled="!newApiKey.trim()"
                  @click="handleAdd"
                />
                <UButton
                  label="Cancel"
                  variant="ghost"
                  color="neutral"
                  @click="showAddForm = false; newApiKey = ''"
                />
              </div>
            </div>
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>

  <!-- Confirm Dialog -->
  <UModal
    :open="showConfirm"
    @close="closeConfirm"
    @after:leave="clearConfirmData"
  >
    <template #content>
      <UCard>
        <template #header>
          <h3 class="text-base font-semibold">
            {{ confirmAction?.type === 'delete' ? 'Delete API Key' : confirmAction?.isActive ? 'Disable API Key' : 'Enable API Key' }}
          </h3>
        </template>

        <p
          v-if="confirmAction?.type === 'delete'"
          class="text-sm text-muted"
        >
          Are you sure you want to delete the API key <strong class="font-mono">{{ confirmAction.hint }}</strong>?
          This action cannot be undone.
        </p>
        <p
          v-else-if="confirmAction?.isActive"
          class="text-sm text-muted"
        >
          Disabling <strong class="font-mono">{{ confirmAction.hint }}</strong> will switch your agent runs back to using credits.
          You can re-enable it at any time.
        </p>
        <p
          v-else
          class="text-sm text-muted"
        >
          Enabling <strong class="font-mono">{{ confirmAction?.hint }}</strong> will use your own Anthropic key for agent runs.
          No credits will be deducted while active.
        </p>

        <template #footer>
          <div class="flex justify-end gap-3">
            <UButton
              color="neutral"
              variant="outline"
              @click="closeConfirm"
            >
              Cancel
            </UButton>
            <UButton
              :color="confirmAction?.type === 'delete' ? 'error' : 'primary'"
              :loading="confirmAction?.type === 'delete' ? deleteMutation.isPending.value : toggleMutation.isPending.value"
              @click="handleConfirm"
            >
              {{ confirmAction?.type === 'delete' ? 'Delete' : confirmAction?.isActive ? 'Disable' : 'Enable' }}
            </UButton>
          </div>
        </template>
      </UCard>
    </template>
  </UModal>
</template>
