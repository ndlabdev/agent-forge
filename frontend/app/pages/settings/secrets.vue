<script setup lang="ts">
import { useSecretsQuery, useCreateSecretMutation, useUpdateSecretMutation, useToggleSecretMutation, useDeleteSecretMutation, useMakeSecretPersonalMutation } from '~/queries/useSecrets'
import type { Secret } from '~/types/secret'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const toast = useToast()

const { data, isLoading } = useSecretsQuery()
const createMutation = useCreateSecretMutation()
const updateMutation = useUpdateSecretMutation()
const toggleMutation = useToggleSecretMutation()
const deleteMutation = useDeleteSecretMutation()
const makePersonalMutation = useMakeSecretPersonalMutation()
const { org, isManager } = useOrgRole()

const secrets = computed(() => data.value?.data ?? [])
// Yours (your agents use them) and the organization's (only its agents do).
const personalSecrets = computed(() => secrets.value.filter(s => s.scope !== 'org'))
const orgSecrets = computed(() => secrets.value.filter(s => s.scope === 'org'))
const secretGroups = computed(() => [
  {
    key: 'personal',
    title: 'Your secrets',
    items: personalSecrets.value,
    help: 'Your agents use these. Nobody else sees them.'
  },
  {
    key: 'org',
    title: `${org.value?.name ?? 'Organization'}'s secrets`,
    items: orgSecrets.value,
    help: isManager.value
      ? 'Only the organization\'s agents use these. You manage them as its owner or an admin; members see only their names.'
      : 'Only the organization\'s agents use these. Its owner and admins manage them; you see only their names.'
  }
].filter(group => group.items.length))
const activeCount = computed(() => secrets.value.filter(s => s.is_active).length)

const showAddForm = ref(false)

// Confirm dialog state
const confirmAction = ref<{ type: 'toggle' | 'delete', id: string, name: string, isActive: boolean } | null>(null)
const showConfirm = ref(false)

// Edit dialog state
const editTarget = ref<{ id: string, name: string, browser_domains: string[] | null } | null>(null)
const showEdit = ref(false)

function openConfirm(type: 'toggle' | 'delete', secret: { id: string, name: string, is_active: boolean }) {
  confirmAction.value = { type, id: secret.id, name: secret.name, isActive: secret.is_active }
  showConfirm.value = true
}

function closeConfirm() {
  showConfirm.value = false
}

function openEdit(secret: { id: string, name: string, browser_domains?: string[] | null }) {
  editTarget.value = { id: secret.id, name: secret.name, browser_domains: secret.browser_domains ?? null }
  showEdit.value = true
}

function closeEdit() {
  showEdit.value = false
}

async function handleAdd(name: string, value: string, description: string, sites: string[], shareWithOrg: boolean) {
  try {
    await createMutation.mutateAsync({
      name, value, description: description || undefined, browser_domains: sites.length ? sites : undefined,
      share_with_org: shareWithOrg || undefined
    })
    toast.add({
      title: 'Secret created',
      description: shareWithOrg && org.value
        ? `"${name}" is ${org.value.name}'s — its agents can use it.`
        : `"${name}" is yours — your agents can use it.`,
      color: 'success'
    })
    showAddForm.value = false
  } catch (err: unknown) {
    toast.add({ title: 'Failed to create secret', description: getErrorMessage(err, 'Could not save secret.'), color: 'error' })
  }
}

async function handleEdit(value: string, description: string, sites: string[]) {
  if (!editTarget.value) return
  try {
    await updateMutation.mutateAsync({
      id: editTarget.value.id,
      data: {
        value: value || undefined,
        description: description || undefined,
        browser_domains: sites
      }
    })
    toast.add({ title: 'Secret updated', color: 'success' })
    closeEdit()
  } catch (err: unknown) {
    toast.add({ title: 'Failed to update secret', description: getErrorMessage(err, 'Could not update secret.'), color: 'error' })
  }
}

async function handleMakePersonal(secret: Secret) {
  try {
    await makePersonalMutation.mutateAsync(secret.id)
    toast.add({
      title: `"${secret.name}" is yours again`,
      description: 'Your agents use it; the organization\'s agents no longer do.',
      color: 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Could not move it', description: getErrorMessage(err), color: 'error' })
  }
}

async function handleConfirm() {
  if (!confirmAction.value) return
  const { type, id, isActive } = confirmAction.value

  try {
    if (type === 'toggle') {
      await toggleMutation.mutateAsync(id)
      toast.add({ title: isActive ? 'Secret disabled' : 'Secret enabled', color: 'success' })
    } else {
      await deleteMutation.mutateAsync(id)
      toast.add({ title: 'Secret deleted', color: 'success' })
    }
  } catch (err: unknown) {
    const action = type === 'toggle' ? 'toggle' : 'delete'
    toast.add({ title: 'Error', description: getErrorMessage(err, `Could not ${action} secret.`), color: 'error' })
  } finally {
    closeConfirm()
  }
}

const securityFeatures = [
  { icon: 'i-lucide-lock-keyhole', title: 'AES-256-GCM', desc: 'Encrypted before storage' },
  { icon: 'i-lucide-eye-off', title: 'Never exposed', desc: 'Values never returned via API' },
  { icon: 'i-lucide-server-off', title: 'Runtime only', desc: 'Decrypted only during execution' },
  { icon: 'i-lucide-variable', title: 'Easy reference', desc: 'Use {{NAME}} in tool configs' }
]
</script>

<template>
  <UDashboardPanel id="secrets">
    <template #header>
      <UDashboardNavbar title="Secrets">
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
                :class="activeCount
                  ? 'bg-violet-100 dark:bg-violet-900/30'
                  : 'bg-muted/50'"
              >
                <UIcon
                  :name="activeCount ? 'i-lucide-shield-check' : 'i-lucide-lock-keyhole'"
                  class="size-6"
                  :class="activeCount
                    ? 'text-violet-600 dark:text-violet-400'
                    : 'text-muted'"
                />
              </div>
              <div>
                <div class="flex items-center gap-2">
                  <h2 class="text-lg font-bold">
                    Environment Secrets
                  </h2>
                  <UBadge
                    v-if="secrets.length"
                    color="neutral"
                    variant="subtle"
                    size="xs"
                  >
                    {{ activeCount }} active
                  </UBadge>
                </div>
                <p class="text-sm text-muted mt-0.5">
                  Store API keys, tokens, and passwords securely for use in agent tools and custom integrations.
                </p>
              </div>
            </div>
            <UButton
              v-if="!showAddForm"
              label="Add Secret"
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
            :key="feat.title"
            class="flex flex-col items-center text-center gap-2 rounded-xl border border-default bg-default p-4"
          >
            <div class="flex items-center justify-center size-10 rounded-xl bg-violet-100 dark:bg-violet-900/30">
              <UIcon
                :name="feat.icon"
                class="size-5 text-violet-600 dark:text-violet-400"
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
          <!-- Add Secret Form -->
          <SecretAddForm
            v-if="showAddForm"
            :loading="createMutation.isPending.value"
            :share-with="isManager ? org?.name : null"
            @save="handleAdd"
            @cancel="showAddForm = false"
          />

          <!-- Secrets: yours, then the organization's -->
          <div
            v-for="group in secretGroups"
            :key="group.key"
            :data-testid="`secrets-${group.key}`"
          >
            <div class="flex items-center gap-2 px-1">
              <h2 class="text-sm font-semibold">
                {{ group.title }}
              </h2>
              <UBadge
                color="neutral"
                variant="subtle"
                size="xs"
              >
                {{ group.items.length }}
              </UBadge>
            </div>
            <p class="text-xs text-muted px-1 mt-0.5 mb-3">
              {{ group.help }}
            </p>
            <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
              <SecretCard
                v-for="secret in group.items"
                :key="secret.id"
                :secret="secret"
                @edit="openEdit(secret)"
                @toggle="openConfirm('toggle', secret)"
                @delete="openConfirm('delete', secret)"
                @make-personal="handleMakePersonal(secret)"
              />
            </div>
          </div>

          <!-- Empty State -->
          <div
            v-if="!secrets.length && !showAddForm"
            class="rounded-xl border border-dashed border-default p-8 sm:p-12 text-center"
          >
            <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
              <UIcon
                name="i-lucide-lock-keyhole"
                class="size-6 text-muted"
              />
            </div>
            <p class="text-sm font-medium mt-4">
              No secrets added yet
            </p>
            <p class="text-xs text-muted mt-1 max-w-xs mx-auto">
              Add secrets like API tokens, passwords, or credentials that your agent tools can reference securely.
            </p>
            <UButton
              label="Add Your First Secret"
              icon="i-lucide-plus"
              class="mt-5"
              @click="showAddForm = true"
            />
          </div>

          <!-- How it works -->
          <div
            v-if="!secrets.length || showAddForm"
            class="rounded-xl border border-default bg-default p-5"
          >
            <h3 class="text-sm font-semibold mb-3">
              How it works
            </h3>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div
                v-for="(step, i) in [
                  { icon: 'i-lucide-lock-keyhole', title: 'Store a secret', desc: 'Add a named secret — it\'s encrypted instantly with AES-256-GCM.' },
                  { icon: 'i-lucide-variable', title: 'Reference it', desc: 'Use {{SECRET_NAME}} in custom tool configs or webhook headers.' },
                  { icon: 'i-lucide-play', title: 'Runs use it', desc: 'Secrets are decrypted at runtime only — never logged or exposed.' }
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
      <SecretConfirmModal
        :open="showConfirm"
        :action="confirmAction"
        :loading="confirmAction?.type === 'delete' ? deleteMutation.isPending.value : toggleMutation.isPending.value"
        @close="closeConfirm"
        @confirm="handleConfirm"
        @after:leave="confirmAction = null"
      />

      <!-- Edit Dialog -->
      <SecretEditModal
        :open="showEdit"
        :secret-name="editTarget?.name ?? null"
        :current-sites="editTarget?.browser_domains ?? null"
        :loading="updateMutation.isPending.value"
        @close="closeEdit"
        @save="handleEdit"
        @after:leave="editTarget = null"
      />
    </template>
  </UDashboardPanel>
</template>
