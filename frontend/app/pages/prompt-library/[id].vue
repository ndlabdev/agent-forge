<script setup lang="ts">
import type { FormErrorEvent, FormSubmitEvent } from '@nuxt/ui'
import {
  usePromptQuery,
  usePromptVersionsQuery,
  useUpdatePromptMutation,
  useCreatePromptVersionMutation,
  useDeletePromptMutation,
  useUnpublishPromptMutation
} from '~/queries/usePromptTemplates'
import { promptUpdateSchema, promptVersionCreateSchema } from '~/validations/prompt'
import type { PromptVariable } from '~/types/prompt'
import { getErrorMessage } from '~/utils/error'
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
const unpublish = useUnpublishPromptMutation()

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

async function onVersionSubmit(event: FormSubmitEvent<typeof versionForm>) {
  try {
    await newVersion.mutateAsync({
      id: id.value,
      data: {
        content: event.data.content,
        variables: event.data.variables,
        changelog: event.data.changelog || null
      }
    })
    toast.add({ title: 'New version created', color: 'success' })
    showNewVersion.value = false
  } catch (err) {
    toast.add({
      title: 'Version create failed',
      description: getErrorMessage(err, ''),
      color: 'error'
    })
  }
}

// ── Preview / Publish / Delete ──────────────────────────────
const showPreview = ref(false)
const showPublish = ref(false)
const showDeleteConfirm = ref(false)
const showUnpublishConfirm = ref(false)

async function confirmDelete() {
  try {
    await del.mutateAsync(id.value)
    toast.add({ title: 'Deleted', color: 'success' })
    router.push('/prompt-library')
  } catch (err) {
    toast.add({ title: 'Delete failed', description: getErrorMessage(err, ''), color: 'error' })
    showDeleteConfirm.value = false
  }
}

async function confirmUnpublish() {
  try {
    await unpublish.mutateAsync(id.value)
    toast.add({ title: 'Unpublished', color: 'success' })
  } catch (err) {
    toast.add({ title: 'Unpublish failed', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    showUnpublishConfirm.value = false
  }
}

function openVersion(_: number) {
  // Future: open VersionDiff modal. For now nothing.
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
              size="xs"
            >
              v{{ template.current_version }}
            </UBadge>
            <UBadge
              v-if="template?.is_public"
              color="success"
              variant="subtle"
              size="xs"
            >
              Public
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
        class="max-w-4xl mx-auto space-y-5"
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
                  <span>·</span>
                  <span class="inline-flex items-center gap-1">
                    <UIcon
                      name="i-lucide-copy"
                      class="w-3 h-3"
                    />
                    {{ template.clone_count.toLocaleString() }} clones
                  </span>
                  <span>·</span>
                  <span>Updated {{ formatShortDate(template.updated_at) }}</span>
                  <template v-if="template.is_public && template.slug">
                    <span>·</span>
                    <span class="inline-flex items-center gap-1 font-mono">
                      <UIcon
                        name="i-lucide-link"
                        class="w-3 h-3"
                      />
                      {{ template.slug }}
                    </span>
                  </template>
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
                v-if="canManage && !template.is_public"
                icon="i-lucide-globe"
                variant="ghost"
                color="neutral"
                size="sm"
                aria-label="Publish to marketplace"
                @click="showPublish = true"
              />
              <UButton
                v-else-if="canManage"
                icon="i-lucide-globe-lock"
                variant="ghost"
                color="neutral"
                size="sm"
                aria-label="Unpublish from marketplace"
                @click="showUnpublishConfirm = true"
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
              Current content (v{{ template.current_version }})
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
          @open="openVersion"
        />
      </div>

      <!-- Modals -->
      <PromptPreviewModal
        v-if="template"
        v-model:open="showPreview"
        :template-id="template.id"
        :variables="template.current.variables"
      />

      <PromptPublishModal
        v-if="template"
        v-model:open="showPublish"
        :template-id="template.id"
        :template-name="template.name"
      />

      <CommonConfirmModal
        :open="showDeleteConfirm"
        :title="`Delete “${template?.name}”?`"
        description="Permanently removes the prompt and all its versions. Cannot be undone."
        confirm-label="Delete"
        confirm-color="error"
        :loading="del.isPending.value"
        @close="showDeleteConfirm = false"
        @confirm="confirmDelete"
      />

      <CommonConfirmModal
        :open="showUnpublishConfirm"
        :title="`Unpublish “${template?.name}”?`"
        description="Removes from marketplace. Existing clones keep their copies."
        confirm-label="Unpublish"
        confirm-color="warning"
        :loading="unpublish.isPending.value"
        @close="showUnpublishConfirm = false"
        @confirm="confirmUnpublish"
      />
    </template>
  </UDashboardPanel>
</template>
