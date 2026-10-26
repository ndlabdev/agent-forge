<script setup lang="ts">
import { useApiBase } from '~/queries/useDeveloper'
import type { PlatformKey, PlatformKeyCreated } from '~/types/platform-key'
import type { PlatformKeyForm } from '~/validations/platform-key'
import { usePlatformKeysQuery, useCreatePlatformKeyMutation, useDeletePlatformKeyMutation } from '~/queries/usePlatformKeys'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const toast = useToast()

const { data, isLoading } = usePlatformKeysQuery()
const createMutation = useCreatePlatformKeyMutation()
const deleteMutation = useDeletePlatformKeyMutation()

const keys = computed(() => data.value?.data ?? [])

const showCreateModal = ref(false)
const showRevealModal = ref(false)
const revealedKey = ref<PlatformKeyCreated | null>(null)

const deleteTarget = ref<PlatformKey | null>(null)
const showDeleteModal = ref(false)

async function handleCreate(form: PlatformKeyForm) {
  try {
    const result = await createMutation.mutateAsync({
      name: form.name,
      scopes: form.scopes,
      expires_in_days: form.expires_in_days,
      agent_ids: form.agent_ids ?? null
    })
    showCreateModal.value = false
    revealedKey.value = result.data
    showRevealModal.value = true
    toast.add({ title: 'API key created', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to create key', description: getErrorMessage(err, 'Could not create API key.'), color: 'error' })
  }
}

function openDelete(key: PlatformKey) {
  deleteTarget.value = key
  showDeleteModal.value = true
}

async function handleDelete() {
  if (!deleteTarget.value) return
  try {
    await deleteMutation.mutateAsync(deleteTarget.value.id)
    toast.add({ title: 'API key deleted', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to delete key', description: getErrorMessage(err, 'Could not delete API key.'), color: 'error' })
  } finally {
    showDeleteModal.value = false
  }
}

const base = useApiBase()
const curlExample = `curl -H "X-API-Key: $HEEDPILOT_API_KEY" \\
  ${base}/agents`

const securityFeatures = [
  { icon: 'i-lucide-hash', title: 'SHA-256 Hashed', desc: 'Only hash stored in DB' },
  { icon: 'i-lucide-eye-off', title: 'Shown Once', desc: 'Plaintext never stored' },
  { icon: 'i-lucide-shield-check', title: 'Scoped Access', desc: 'Fine-grained permissions' },
  { icon: 'i-lucide-timer', title: 'Expiration', desc: 'Optional auto-expiry' }
]
</script>

<template>
  <UDashboardPanel id="developer-keys">
    <template #header>
      <UDashboardNavbar title="Platform API Keys">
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
              <div class="flex items-center justify-center size-12 rounded-xl bg-primary-50 dark:bg-primary-950/40 shrink-0">
                <UIcon
                  name="i-lucide-terminal"
                  class="size-6 text-primary"
                />
              </div>
              <div>
                <div class="flex items-center gap-2">
                  <h2 class="text-lg font-bold">
                    Platform API Keys
                  </h2>
                  <UBadge
                    v-if="keys.length"
                    color="neutral"
                    variant="subtle"
                    size="xs"
                  >
                    {{ keys.length }} key{{ keys.length === 1 ? '' : 's' }}
                  </UBadge>
                </div>
                <p class="text-sm text-muted mt-0.5">
                  Generate API keys for programmatic access to your agents and runs
                </p>
              </div>
            </div>
            <UButton
              label="Create Key"
              icon="i-lucide-plus"
              size="sm"
              class="shrink-0"
              @click="showCreateModal = true"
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
            <div class="flex items-center justify-center size-10 rounded-xl bg-primary-50 dark:bg-primary-950/40">
              <UIcon
                :name="feat.icon"
                class="size-5 text-primary"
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
          <!-- Keys List -->
          <div v-if="keys.length">
            <div class="flex items-center gap-2 px-1 mb-3">
              <h2 class="text-sm font-semibold">
                Your Keys
              </h2>
            </div>
            <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
              <DeveloperKeyCard
                v-for="key in keys"
                :key="key.id"
                :platform-key="key"
                @delete="openDelete(key)"
              />
            </div>
          </div>

          <!-- Empty State -->
          <div
            v-if="!keys.length"
            class="rounded-xl border border-dashed border-default p-8 sm:p-12 text-center"
          >
            <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
              <UIcon
                name="i-lucide-terminal"
                class="size-6 text-muted"
              />
            </div>
            <p class="text-sm font-medium mt-4">
              No API keys yet
            </p>
            <p class="text-xs text-muted mt-1 max-w-xs mx-auto">
              Create an API key to access your agents and runs programmatically via the REST API.
            </p>
            <UButton
              label="Create Your First Key"
              icon="i-lucide-plus"
              class="mt-5"
              @click="showCreateModal = true"
            />
          </div>

          <!-- Usage Example -->
          <div class="rounded-xl border border-default bg-default p-5">
            <h3 class="text-sm font-semibold mb-3">
              Quick Start
            </h3>
            <DeveloperCodeBlock
              :code="curlExample"
              lang="bash"
            />
            <p class="text-xs text-muted mt-3">
              See the <NuxtLink
                to="/developers"
                class="text-primary hover:underline"
              >
                API Documentation
              </NuxtLink> for full endpoint reference and code examples.
            </p>
          </div>
        </template>
      </div>

      <!-- Modals -->
      <DeveloperCreateKeyModal
        :open="showCreateModal"
        :loading="createMutation.isPending.value"
        @close="showCreateModal = false"
        @submit="handleCreate"
      />

      <DeveloperKeyRevealModal
        v-if="revealedKey"
        :open="showRevealModal"
        :plain-key="revealedKey.plain_key"
        :key-name="revealedKey.name"
        @close="showRevealModal = false; revealedKey = null"
      />

      <DeveloperDeleteKeyModal
        :open="showDeleteModal"
        :key-name="deleteTarget?.name ?? ''"
        :loading="deleteMutation.isPending.value"
        @close="showDeleteModal = false; deleteTarget = null"
        @confirm="handleDelete"
      />
    </template>
  </UDashboardPanel>
</template>
