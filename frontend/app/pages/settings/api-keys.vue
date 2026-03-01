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
const hasActiveKey = computed(() => apiKeys.value.some(k => k.is_active))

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

const securityFeatures = [
  { icon: 'i-lucide-lock-keyhole', title: 'AES-256-GCM', desc: 'Encrypted before storage' },
  { icon: 'i-lucide-eye-off', title: 'Key masked', desc: 'Only last 4 chars visible' },
  { icon: 'i-lucide-server-off', title: 'Runtime only', desc: 'Never written to logs' },
  { icon: 'i-lucide-trash-2', title: 'Full delete', desc: 'Permanently erased on removal' }
]
</script>

<template>
  <UDashboardPanel id="api-keys">
    <template #header>
      <UDashboardNavbar title="API Keys">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
          >
            Settings
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-3xl space-y-6 sm:space-y-8">
        <!-- Hero -->
        <div class="relative overflow-hidden rounded-2xl bg-linear-to-br from-emerald-500 to-teal-600 dark:from-emerald-600 dark:to-teal-700 p-6 sm:p-8">
          <div class="absolute -top-12 -right-12 w-40 h-40 bg-white/10 rounded-full blur-2xl" />
          <div class="absolute bottom-0 left-1/3 w-32 h-32 bg-white/5 rounded-full blur-xl" />

          <div class="relative z-10">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <p class="text-sm font-medium text-white/70">
                  Bring Your Own Key
                </p>
                <p class="text-2xl sm:text-3xl font-bold text-white mt-2">
                  {{ hasActiveKey ? 'BYOK Active' : 'Using Credits' }}
                </p>
                <p class="text-sm text-white/60 mt-1">
                  {{ hasActiveKey ? 'Agent runs use your own Anthropic API key' : 'Add your key to skip credit deductions' }}
                </p>
              </div>
              <button
                v-if="!showAddForm"
                class="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white/90 text-emerald-700 font-semibold text-sm hover:bg-white transition-colors cursor-pointer shrink-0"
                @click="showAddForm = true"
              >
                <UIcon
                  name="i-lucide-plus"
                  class="w-4 h-4"
                />
                Add Key
              </button>
            </div>
          </div>
        </div>

        <!-- Security Features -->
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div
            v-for="feat in securityFeatures"
            :key="feat.icon"
            class="flex flex-col items-center text-center gap-2 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 transition-shadow hover:shadow-md"
          >
            <div class="flex items-center justify-center w-10 h-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/30">
              <UIcon
                :name="feat.icon"
                class="w-5 h-5 text-emerald-600 dark:text-emerald-400"
              />
            </div>
            <div>
              <p class="text-xs font-semibold">
                {{ feat.title }}
              </p>
              <p class="text-[11px] text-muted leading-tight mt-0.5">
                {{ feat.desc }}
              </p>
            </div>
          </div>
        </div>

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
          <div
            v-if="showAddForm"
            class="rounded-2xl border-2 border-dashed border-emerald-300 dark:border-emerald-700 bg-emerald-50/50 dark:bg-emerald-950/20 p-5 sm:p-6"
          >
            <div class="flex items-center gap-2.5 mb-4">
              <div class="flex items-center justify-center w-9 h-9 rounded-lg bg-emerald-100 dark:bg-emerald-900/40">
                <UIcon
                  name="i-lucide-key-round"
                  class="w-4.5 h-4.5 text-emerald-600 dark:text-emerald-400"
                />
              </div>
              <div>
                <p class="text-sm font-semibold">
                  Add Anthropic API Key
                </p>
                <p class="text-xs text-muted">
                  Your key is encrypted before storage and never logged.
                </p>
              </div>
            </div>

            <UInput
              v-model="newApiKey"
              type="password"
              placeholder="sk-ant-api03-..."
              size="lg"
              icon="i-lucide-key"
              class="mb-4"
            />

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

          <!-- Keys List -->
          <div v-if="apiKeys.length">
            <h2 class="text-base font-semibold mb-3 sm:mb-4">
              Your Keys
            </h2>
            <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 divide-y divide-gray-100 dark:divide-gray-800">
              <div
                v-for="key in apiKeys"
                :key="key.id"
                class="flex items-center justify-between gap-4 p-4 sm:p-5"
              >
                <div class="flex items-center gap-3.5 min-w-0">
                  <div
                    class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0 transition-colors"
                    :class="key.is_active ? 'bg-emerald-100 dark:bg-emerald-900/30' : 'bg-gray-100 dark:bg-gray-800'"
                  >
                    <UIcon
                      name="i-lucide-key"
                      class="w-5 h-5 transition-colors"
                      :class="key.is_active ? 'text-emerald-600 dark:text-emerald-400' : 'text-gray-400 dark:text-gray-500'"
                    />
                  </div>
                  <div class="min-w-0">
                    <div class="flex items-center gap-2">
                      <span class="text-sm font-semibold font-mono tracking-wide">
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
                    <div class="flex items-center gap-1.5 mt-1">
                      <UIcon
                        name="i-lucide-calendar"
                        class="w-3 h-3 text-muted"
                      />
                      <span class="text-xs text-muted">
                        Added {{ formatDate(key.created_at) }}
                      </span>
                      <template v-if="key.last_used_at">
                        <span class="text-xs text-muted">&middot;</span>
                        <UIcon
                          name="i-lucide-activity"
                          class="w-3 h-3 text-muted"
                        />
                        <span class="text-xs text-muted">
                          Used {{ formatDate(key.last_used_at) }}
                        </span>
                      </template>
                    </div>
                  </div>
                </div>

                <div class="flex items-center gap-1 shrink-0">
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
          </div>

          <!-- Empty State -->
          <div
            v-if="!apiKeys.length && !showAddForm"
            class="text-center py-12 sm:py-16"
          >
            <div class="flex items-center justify-center w-16 h-16 rounded-2xl bg-gray-100 dark:bg-gray-800 mx-auto">
              <UIcon
                name="i-lucide-key-round"
                class="w-8 h-8 text-muted"
              />
            </div>
            <p class="text-sm font-medium mt-4">
              No API keys added yet
            </p>
            <p class="text-xs text-muted mt-1 max-w-xs mx-auto">
              Add your Anthropic API key to run agents using your own account without spending credits.
            </p>
            <UButton
              label="Add Your First Key"
              icon="i-lucide-plus"
              class="mt-5"
              @click="showAddForm = true"
            />
          </div>

          <!-- How it works -->
          <div
            v-if="!apiKeys.length || showAddForm"
            class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5"
          >
            <h3 class="text-sm font-semibold mb-3">
              How it works
            </h3>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div
                v-for="(step, i) in [
                  { icon: 'i-lucide-key-round', title: 'Add your key', desc: 'Paste your Anthropic API key — it\'s encrypted instantly.' },
                  { icon: 'i-lucide-play', title: 'Run agents', desc: 'Your key is used for API calls. No credits deducted.' },
                  { icon: 'i-lucide-toggle-right', title: 'Switch anytime', desc: 'Disable or delete to go back to using credits.' }
                ]"
                :key="i"
                class="flex items-start gap-3"
              >
                <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-gray-100 dark:bg-gray-800 shrink-0">
                  <UIcon
                    :name="step.icon"
                    class="w-4 h-4 text-muted"
                  />
                </div>
                <div>
                  <p class="text-xs font-semibold">
                    {{ step.title }}
                  </p>
                  <p class="text-xs text-muted leading-relaxed mt-0.5">
                    {{ step.desc }}
                  </p>
                </div>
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
