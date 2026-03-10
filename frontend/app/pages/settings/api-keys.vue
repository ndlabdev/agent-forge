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
      <div class="max-w-3xl space-y-6">
        <!-- Status Overview -->
        <div class="rounded-xl border border-default bg-default p-5 sm:p-6">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div class="flex items-center gap-4">
              <div
                class="flex items-center justify-center size-12 rounded-xl shrink-0"
                :class="hasActiveKey
                  ? 'bg-emerald-100 dark:bg-emerald-900/30'
                  : 'bg-muted/50'"
              >
                <UIcon
                  :name="hasActiveKey ? 'i-lucide-shield-check' : 'i-lucide-key-round'"
                  class="size-6"
                  :class="hasActiveKey
                    ? 'text-emerald-600 dark:text-emerald-400'
                    : 'text-muted'"
                />
              </div>
              <div>
                <div class="flex items-center gap-2">
                  <h2 class="text-lg font-bold">
                    Bring Your Own Key
                  </h2>
                  <UBadge
                    :color="hasActiveKey ? 'success' : 'neutral'"
                    variant="subtle"
                    size="xs"
                  >
                    {{ hasActiveKey ? 'Active' : 'Using Credits' }}
                  </UBadge>
                </div>
                <p class="text-sm text-muted mt-0.5">
                  {{ hasActiveKey ? 'Agent runs use your own API key — no credits deducted' : 'Add your key to skip credit deductions' }}
                </p>
              </div>
            </div>
            <UButton
              v-if="!showAddForm"
              label="Add Key"
              icon="i-lucide-plus"
              size="sm"
              class="shrink-0"
              @click="showAddForm = true"
            />
          </div>
        </div>

        <!-- Security Features -->
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div
            v-for="feat in securityFeatures"
            :key="feat.icon"
            class="flex flex-col items-center text-center gap-2 rounded-xl border border-default bg-default p-4"
          >
            <div class="flex items-center justify-center size-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/30">
              <UIcon
                :name="feat.icon"
                class="size-5 text-emerald-600 dark:text-emerald-400"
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
                size="xs"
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
              No API keys added yet
            </p>
            <p class="text-xs text-muted mt-1 max-w-xs mx-auto">
              Add your API key (Anthropic, OpenAI, or Google) to run agents using your own account without spending credits.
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
            class="rounded-xl border border-default bg-default p-5"
          >
            <h3 class="text-sm font-semibold mb-3">
              How it works
            </h3>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div
                v-for="(step, i) in [
                  { icon: 'i-lucide-key-round', title: 'Add your key', desc: 'Paste your API key — it\'s encrypted instantly.' },
                  { icon: 'i-lucide-play', title: 'Run agents', desc: 'Your key is used for API calls. No credits deducted.' },
                  { icon: 'i-lucide-toggle-right', title: 'Switch anytime', desc: 'Disable or delete to go back to using credits.' }
                ]"
                :key="i"
                class="flex items-start gap-3"
              >
                <div class="flex items-center justify-center size-8 rounded-lg bg-muted/50 shrink-0">
                  <UIcon
                    :name="step.icon"
                    class="size-4 text-muted"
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

      <!-- Confirm Dialog -->
      <ApiKeyConfirmModal
        :open="showConfirm"
        :action="confirmAction"
        :loading="confirmAction?.type === 'delete' ? deleteMutation.isPending.value : toggleMutation.isPending.value"
        @close="closeConfirm"
        @confirm="handleConfirm"
        @after:leave="confirmAction = null"
      />
    </template>
  </UDashboardPanel>
</template>
