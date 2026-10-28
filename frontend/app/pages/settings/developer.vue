<script setup lang="ts">
import { useApiBase } from '~/queries/useDeveloper'
import type { PlatformKey, PlatformKeyCreated } from '~/types/platform-key'
import type { PlatformKeyForm } from '~/validations/platform-key'
import { usePlatformKeysQuery, useCreatePlatformKeyMutation, useDeletePlatformKeyMutation } from '~/queries/usePlatformKeys'
import { getErrorMessage } from '~/utils/error'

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
</script>

<template>
  <div>
    <div class="max-w-3xl space-y-6">
      <SettingsPageHeader
        title="Heedpilot API keys"
        description="Keys for calling your agents and runs from your own code, CI or other apps."
        scope="Each key works in one space: yours, or an organization you're in."
      >
        <template #below>
          <p class="text-xs text-toned">
            Shown once when made; only a SHA-256 hash is stored. Each has scopes, and can expire.
          </p>
        </template>
        <UButton
          label="Create a key"
          icon="i-lucide-plus"
          size="sm"
          @click="showCreateModal = true"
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
            label="Create your first key"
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
              class="text-primary underline underline-offset-2"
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
  </div>
</template>
