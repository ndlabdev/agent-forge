<script setup lang="ts">
import type { FormErrorEvent, FormSubmitEvent } from '@nuxt/ui'
import {
  usePromptQuery,
  usePromptVersionsQuery,
  useUpdatePromptMutation,
  useCreatePromptVersionMutation,
  useDeletePromptMutation,
  useReleasePromptVersionMutation
} from '~/queries/usePromptTemplates'
import { promptUpdateSchema, promptVersionCreateSchema } from '~/validations/prompt'
import type { PromptVariable } from '~/types/prompt'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { formatShortDate } from '~/utils/formatters'

function focusFirstError(event: FormErrorEvent) {
  const id = event?.errors?.[0]?.id
  if (id) {
    const el = document.getElementById(id)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el?.focus()
  }
}

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const router = useRouter()
const toast = useToast()
const id = computed(() => String(route.params.id))

const { data, isLoading } = usePromptQuery(id)
const versionsQ = usePromptVersionsQuery(id)
const update = useUpdatePromptMutation()
const newVersion = useCreatePromptVersionMutation()
const del = useDeletePromptMutation()
const release = useReleasePromptVersionMutation()

const template = computed(() => data.value?.data ?? null)
// An organization's prompt: everyone in it uses it; its owner and admins change it.
const canManage = computed(() => template.value?.can_manage !== false)
const versions = computed(() => versionsQ.data.value?.data ?? [])

// ── Metadata edit mode ──────────────────────────────────────
const editingMeta = ref(false)
const metaForm = reactive<{
  name: string
  description: string | null
  category: string
  icon: string
  tags: string[]
}>({
  name: '',
  description: null,
  category: '',
  icon: '',
  tags: []
})

function startEditMeta() {
  if (!template.value) return
  metaForm.name = template.value.name
  metaForm.description = template.value.description || null
  metaForm.category = template.value.category
  metaForm.icon = template.value.icon
  metaForm.tags = [...template.value.tags]
  editingMeta.value = true
}

async function onMetaSubmit(event: FormSubmitEvent<Partial<typeof metaForm>>) {
  try {
    await update.mutateAsync({
      id: id.value,
      data: {
        name: event.data.name ?? metaForm.name,
        description: event.data.description || null,
        category: event.data.category ?? metaForm.category,
        icon: event.data.icon ?? metaForm.icon,
        tags: event.data.tags ?? metaForm.tags
      }
    })
    toast.add({ title: 'Updated', color: 'success' })
    editingMeta.value = false
  } catch (err) {
    toast.add({ title: 'Update failed', description: getErrorMessage(err, ''), color: 'error' })
  }
}

// ── New version ─────────────────────────────────────────────
const showNewVersion = ref(false)
const versionForm = reactive<{
  content: string
  variables: PromptVariable[]
  changelog: string | null
}>({
  content: '',
  variables: [],
  changelog: null
})

function startNewVersion() {
  if (!template.value) return
  versionForm.content = template.value.current.content
  versionForm.variables = JSON.parse(JSON.stringify(template.value.current.variables))
  versionForm.changelog = null
  showNewVersion.value = true
}

async function onVersionSubmit(event: FormSubmitEvent<typeof versionForm>, release = true) {
  const data = {
    content: event.data.content,
    variables: event.data.variables,
    changelog: event.data.changelog || null,
    release
  }
  try {
    await newVersion.mutateAsync({ id: id.value, data })
    toast.add({ title: release ? 'New version is live' : 'Saved as a draft', color: 'success' })
    showNewVersion.value = false
  } catch (err) {
    // It would stop agents that follow the live version: keep it as a draft instead.
    const stops = getErrorCode(err) === 'RELEASE_WOULD_STOP_AGENTS'
    toast.add({
      title: stops ? 'Not released' : 'Version create failed',
      description: getErrorMessage(err, ''),
      color: 'error',
      actions: stops
        ? [{ label: 'Save as a draft', color: 'neutral', variant: 'outline', onClick: () => { onVersionSubmit(event, false) } }]
        : undefined
    })
  }
}

// ── Preview / Delete ────────────────────────────────────────
const showPreview = ref(false)
const showDeleteConfirm = ref(false)
const publishing = ref(false)

// Agents use it: deleting gives each its text as their own instructions.
const inUse = ref<number | null>(null)

async function confirmDelete() {
  try {
    await del.mutateAsync({ id: id.value, detach: inUse.value !== null })
    toast.add({
      title: 'Deleted',
      description: inUse.value ? `${inUse.value} agent${inUse.value > 1 ? 's' : ''} now ha${inUse.value > 1 ? 've' : 's'} its text as their own instructions.` : undefined,
      color: 'success'
    })
    router.push('/prompt-library')
  } catch (err) {
    if (getErrorCode(err) === 'PROMPT_IN_USE' && inUse.value === null) {
      inUse.value = Number((err as { data?: { detail?: { agents?: number } } })?.data?.detail?.agents) || 1
      return
    }
    toast.add({ title: 'Delete failed', description: getErrorMessage(err, ''), color: 'error' })
    showDeleteConfirm.value = false
  }
}

function closeDelete() {
  showDeleteConfirm.value = false
  inUse.value = null
}

// ── Release (an earlier version: roll back) ────────────────
const toRelease = ref<number | null>(null)
// Releasing it would stop agents that follow the live version: the API's
// reason, and the version — asked again before releasing anyway.
const wouldStop = ref<{ version: number, message: string } | null>(null)

async function confirmRelease(version: number, undo = false, force = false) {
  try {
    const res = await release.mutateAsync({ id: id.value, version, force })
    toRelease.value = null
    wouldStop.value = null
    const { previous_version: previous } = res.data
    toast.add({
      title: `v${version} is live`,
      description: undo ? undefined : 'Agents that follow the live version use it from their next run.',
      color: 'success',
      actions: undo
        ? undefined
        : [{ label: `Undo (back to v${previous})`, color: 'neutral', variant: 'outline', onClick: () => { confirmRelease(previous, true) } }]
    })
  } catch (err) {
    toRelease.value = null
    if (getErrorCode(err) === 'RELEASE_WOULD_STOP_AGENTS' && !force) {
      wouldStop.value = { version, message: getErrorMessage(err, '') }
      return
    }
    wouldStop.value = null
    toast.add({ title: 'Release failed', description: getErrorMessage(err, ''), color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="prompt-detail">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="flex items-center gap-2.5 min-w-0">
            <UButton
              to="/prompt-library"
              icon="i-lucide-arrow-left"
              color="neutral"
              variant="ghost"
              size="xs"
              aria-label="Back to the Prompt Library"
            />
            <USeparator
              orientation="vertical"
              class="h-4"
            />
            <UIcon
              v-if="template"
              :name="template.icon"
              class="size-4 text-violet-500 shrink-0"
            />
            <span class="text-sm font-semibold truncate">
              {{ template?.name || 'Loading...' }}
            </span>
            <UBadge
              v-if="template"
              color="neutral"
              variant="subtle"
              size="md"
            >
              Live v{{ template.current_version }}
            </UBadge>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="max-w-4xl mx-auto space-y-3"
      >
        <USkeleton class="h-32 rounded-xl" />
        <USkeleton class="h-64 rounded-xl" />
      </div>

      <div
        v-else-if="!template"
        class="max-w-4xl mx-auto text-center py-12"
      >
        <p class="text-sm text-muted">
          Prompt not found.
        </p>
      </div>

      <div
        v-else
        class="primary-aa max-w-4xl mx-auto space-y-5"
      >
        <!-- Header card -->
        <div class="rounded-xl border border-default bg-default p-5 space-y-4">
          <div
            v-if="!editingMeta"
            class="flex items-start justify-between gap-4"
          >
            <div class="flex items-start gap-3 min-w-0">
              <div class="flex items-center justify-center w-10 h-10 rounded-xl bg-violet-50 dark:bg-violet-950 shrink-0">
                <UIcon
                  :name="template.icon"
                  class="w-5 h-5 text-violet-600 dark:text-violet-400"
                />
              </div>
              <div class="min-w-0">
                <p
                  v-if="template.description"
                  class="text-sm text-default"
                >
                  {{ template.description }}
                </p>
                <p
                  v-else
                  class="text-sm text-muted italic"
                >
                  No description
                </p>
                <div class="flex items-center gap-2 mt-2 text-xs text-muted flex-wrap">
                  <span class="inline-flex items-center gap-1">
                    <UIcon
                      name="i-lucide-tag"
                      class="w-3 h-3"
                    />
                    {{ template.category }}
                  </span>
                  <span>·</span>
                  <span class="inline-flex items-center gap-1">
                    <UIcon
                      name="i-lucide-play"
                      class="w-3 h-3"
                    />
                    {{ template.use_count.toLocaleString() }} runs
                  </span>
                  <template v-if="template.clone_count > 0">
                    <span>·</span>
                    <span class="inline-flex items-center gap-1">
                      <UIcon
                        name="i-lucide-copy"
                        class="w-3 h-3"
                      />
                      {{ template.clone_count.toLocaleString() }} copies made from the old marketplace
                    </span>
                  </template>
                  <span>·</span>
                  <span>Updated {{ formatShortDate(template.updated_at) }}</span>
                </div>
                <div
                  v-if="template.tags.length"
                  class="flex items-center gap-1.5 mt-2 flex-wrap"
                >
                  <UBadge
                    v-for="t in template.tags"
                    :key="t"
                    color="neutral"
                    variant="soft"
                    size="xs"
                  >
                    {{ t }}
                  </UBadge>
                </div>
              </div>
            </div>
            <div class="flex items-center gap-1 shrink-0">
              <UButton
                icon="i-lucide-play"
                variant="outline"
                size="sm"
                label="Preview"
                @click="showPreview = true"
              />
              <UButton
                v-if="canManage"
                icon="i-lucide-pencil"
                variant="ghost"
                color="neutral"
                size="sm"
                aria-label="Edit metadata"
                @click="startEditMeta"
              />
              <UButton
                v-if="canManage"
                icon="i-lucide-upload"
                variant="ghost"
                color="neutral"
                size="sm"
                aria-label="Publish to the Gallery"
                @click="publishing = true"
              />
              <UButton
                v-if="canManage"
                icon="i-lucide-trash-2"
                variant="ghost"
                color="error"
                size="sm"
                aria-label="Delete prompt"
                @click="showDeleteConfirm = true"
              />
            </div>
          </div>

          <UForm
            v-else
            :schema="promptUpdateSchema"
            :state="metaForm"
            :validate-on="['blur', 'change']"
            class="space-y-4"
            @submit="onMetaSubmit"
            @error="focusFirstError"
          >
            <UFormField
              label="Name"
              name="name"
              required
            >
              <UInput
                v-model="metaForm.name"
                class="w-full"
              />
            </UFormField>
            <UFormField
              label="Description"
              name="description"
            >
              <UTextarea
                :model-value="metaForm.description ?? ''"
                :rows="2"
                class="w-full"
                @update:model-value="(v: string | number) => metaForm.description = String(v) || null"
              />
            </UFormField>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <UFormField
                label="Category"
                name="category"
              >
                <UInput
                  v-model="metaForm.category"
                  class="w-full"
                />
              </UFormField>
              <UFormField
                label="Icon"
                name="icon"
              >
                <UInput
                  v-model="metaForm.icon"
                  placeholder="i-lucide-file-text"
                  class="w-full font-mono"
                />
              </UFormField>
            </div>
            <UFormField
              label="Tags"
              name="tags"
              :error-pattern="/^tags\..+/"
            >
              <UInputTags
                v-model="metaForm.tags"
                placeholder="Press Enter to add..."
                class="w-full"
              />
            </UFormField>
            <div class="flex justify-end gap-2 pt-3 border-t border-default">
              <UButton
                label="Cancel"
                variant="ghost"
                color="neutral"
                size="sm"
                @click="editingMeta = false"
              />
              <UButton
                type="submit"
                label="Save"
                icon="i-lucide-save"
                size="sm"
                :loading="update.isPending.value"
              />
            </div>
          </UForm>
        </div>

        <!-- Current content -->
        <div class="rounded-xl border border-default bg-default p-5 space-y-3">
          <div class="flex items-center justify-between">
            <h2 class="text-base font-semibold">
              Live version (v{{ template.current_version }})
            </h2>
            <UButton
              v-if="!showNewVersion && canManage"
              label="New Version"
              icon="i-lucide-plus"
              size="xs"
              variant="outline"
              @click="startNewVersion"
            />
          </div>

          <div
            v-if="!showNewVersion"
            class="space-y-2"
          >
            <pre class="text-xs font-mono whitespace-pre-wrap wrap-break-word bg-elevated/30 p-3 rounded-lg max-h-80 overflow-y-auto">{{ template.current.content }}</pre>
            <div class="text-xs text-muted">
              ~{{ template.current.estimated_tokens.toLocaleString() }} tokens · {{ template.current.variables.length }} variables
            </div>
          </div>

          <UForm
            v-else
            :schema="promptVersionCreateSchema"
            :state="versionForm"
            :validate-on="['blur', 'change', 'input']"
            :validate-on-input-delay="500"
            class="space-y-4"
            @submit="onVersionSubmit"
            @error="focusFirstError"
          >
            <PromptEditor
              v-model="versionForm.content"
              :variables="versionForm.variables"
              @auto-detect="(names) => {
                names.forEach(n => {
                  if (!versionForm.variables.some(v => v.name === n)) {
                    versionForm.variables.push({ name: n, required: false, default: null, description: null })
                  }
                })
              }"
            />
            <PromptVariableEditor v-model="versionForm.variables" />
            <UFormField
              label="Changelog"
              name="changelog"
              hint="Optional"
            >
              <UInput
                :model-value="versionForm.changelog ?? ''"
                placeholder="Why this version?"
                class="w-full"
                @update:model-value="(v: string | number) => versionForm.changelog = String(v) || null"
              />
            </UFormField>
            <div class="flex justify-end gap-2 pt-3 border-t border-default">
              <UButton
                label="Cancel"
                variant="ghost"
                color="neutral"
                @click="showNewVersion = false"
              />
              <UButton
                type="submit"
                label="Save version"
                icon="i-lucide-save"
                :loading="newVersion.isPending.value"
              />
            </div>
          </UForm>
        </div>

        <!-- Version history -->
        <PromptVersionList
          :versions="versions"
          :current-version="template.current_version"
          :can-release="canManage"
          :releasing="release.isPending.value ? toRelease : null"
          @release="(v: number) => toRelease = v"
        />
      </div>

      <!-- Modals -->
      <PromptPreviewModal
        v-if="template"
        v-model:open="showPreview"
        :template-id="template.id"
        :variables="template.current.variables"
      />

      <GalleryPublishModal
        v-if="template"
        v-model:open="publishing"
        :prompt-template-id="template.id"
        :default-name="template.name"
        :default-description="template.description"
      />

      <CommonConfirmModal
        :open="showDeleteConfirm"
        :title="`Delete “${template?.name}”?`"
        :description="inUse === null
          ? 'Permanently removes the prompt and all its versions. Cannot be undone.'
          : `${inUse} agent${inUse > 1 ? 's use' : ' uses'} this prompt. Deleting it gives ${inUse > 1 ? 'each of them' : 'it'} the prompt's text as ${inUse > 1 ? 'their' : 'its'} own instructions, so ${inUse > 1 ? 'they keep' : 'it keeps'} working as before. Anyone else who manages ${inUse > 1 ? 'them' : 'it'} is told.`"
        :confirm-label="inUse === null ? 'Delete' : 'Detach and delete'"
        confirm-color="error"
        :loading="del.isPending.value"
        @close="closeDelete"
        @confirm="confirmDelete"
      />

      <CommonConfirmModal
        :open="toRelease !== null"
        :title="`Make v${toRelease} the live version?`"
        :description="toRelease !== null && toRelease < (template?.current_version ?? 0)
          ? `Rolls back from v${template?.current_version}. Agents that follow the live version use v${toRelease} from their next run; agents pinned to a version don't change.`
          : `Agents that follow the live version use v${toRelease} from their next run; agents pinned to a version don't change.`"
        subtitle="You can release another version at any time"
        confirm-label="Release"
        confirm-color="primary"
        icon="i-lucide-rocket"
        :loading="release.isPending.value"
        @close="toRelease = null"
        @confirm="toRelease !== null && confirmRelease(toRelease)"
      />

      <CommonConfirmModal
        :open="wouldStop !== null"
        :title="`Release v${wouldStop?.version} anyway?`"
        :description="wouldStop?.message ?? ''"
        subtitle="Their runs stop, with this reason, until their values are filled in"
        confirm-label="Release anyway"
        confirm-color="error"
        :loading="release.isPending.value"
        @close="wouldStop = null"
        @confirm="wouldStop && confirmRelease(wouldStop.version, false, true)"
      />
    </template>
  </UDashboardPanel>
</template>
