<script setup lang="ts">
import type { FormErrorEvent, FormSubmitEvent } from '@nuxt/ui'
import {
  usePromptQuery,
  usePromptVersionsQuery,
  usePromptUsageQuery,
  useUpdatePromptMutation,
  useCreatePromptVersionMutation,
  useDeletePromptMutation,
  useReleasePromptVersionMutation
} from '~/queries/usePromptTemplates'
import { useUserQuery } from '~/queries/useUser'
import { promptUpdateSchema, promptVersionCreateSchema, type PromptCreateForm } from '~/validations/prompt'
import type { PromptVariable } from '~/types/prompt'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { formatShortDate } from '~/utils/formatters'
import { PROMPT_CATEGORIES, PROMPT_CATEGORY_LABEL } from '~/utils/promptLibrary'

// docs/PROMPT_LIBRARY_PLAN.md §8.3
definePageMeta({ middleware: 'auth' })

const route = useRoute()
const router = useRouter()
const toast = useToast()
const id = computed(() => String(route.params.id))

const { data, isLoading, isError, error, refetch } = usePromptQuery(id)
const versionsQ = usePromptVersionsQuery(id)
const usageQ = usePromptUsageQuery(id)
const { data: userData } = useUserQuery()
const update = useUpdatePromptMutation()
const newVersion = useCreatePromptVersionMutation()
const del = useDeletePromptMutation()
const release = useReleasePromptVersionMutation()

const template = computed(() => data.value?.data ?? null)
const meId = computed(() => userData.value?.data?.id)
// An organization's prompt: everyone in it uses it; its owner and admins change it.
const canManage = computed(() => template.value?.can_manage !== false)
const versions = computed(() => versionsQ.data.value?.data ?? [])
const drafts = computed(() => versions.value.filter(v => v.status === 'draft'))
const latestDraft = computed(() => drafts.value[0] ?? null)
const liveRow = computed(() => versions.value.find(v => v.version === template.value?.current_version) ?? null)
const usage = computed(() => usageQ.data.value?.data ?? null)
const usedBy = computed(() => (usage.value?.agents.length ?? 0) + (usage.value?.others ?? 0))
const following = computed(() => usage.value?.agents.filter(a => !a.pinned_version).length ?? 0)

const activeTab = useTabHash(new Set(['overview', 'versions', 'usage', 'settings']), 'overview')
const tabs = computed(() => [
  { label: 'Overview', value: 'overview' },
  { label: `Versions (${versions.value.length})`, value: 'versions' },
  { label: `Usage (${usedBy.value})`, value: 'usage' },
  { label: 'Settings', value: 'settings' }
])

function focusFirstError(event: FormErrorEvent) {
  const fid = event?.errors?.[0]?.id
  if (fid) {
    const el = document.getElementById(fid)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el?.focus()
  }
}

async function copyLive() {
  if (!template.value) return
  try {
    await navigator.clipboard.writeText(template.value.current.content)
    toast.add({ title: 'Copied', color: 'success' })
  } catch {
    toast.add({ title: 'Couldn\'t copy', color: 'error' })
  }
}

// ── A new version (the editor page comes in PL3) ────────────
const editing = ref(false)
const versionForm = reactive<{ content: string, variables: PromptVariable[], changelog: string | null }>({
  content: '', variables: [], changelog: null
})

function startEdit() {
  if (!template.value) return
  versionForm.content = template.value.current.content
  versionForm.variables = JSON.parse(JSON.stringify(template.value.current.variables))
  versionForm.changelog = null
  editing.value = true
  activeTab.value = 'overview'
}

function addDetected(names: string[]) {
  for (const n of names) {
    if (!versionForm.variables.some(v => v.name === n)) versionForm.variables.push({ name: n, required: false, default: null, description: null })
  }
}

async function saveVersion(event: FormSubmitEvent<typeof versionForm>, releaseIt: boolean) {
  const body = { content: event.data.content, variables: event.data.variables, changelog: event.data.changelog || null, release: releaseIt }
  try {
    await newVersion.mutateAsync({ id: id.value, data: body })
    toast.add({ title: releaseIt ? 'New version is live' : 'Saved as a draft', color: 'success' })
    editing.value = false
  } catch (err) {
    // It would stop agents that follow the live version: keep it as a draft instead.
    const stops = getErrorCode(err) === 'RELEASE_WOULD_STOP_AGENTS'
    toast.add({
      title: stops ? 'Not released' : 'Couldn\'t save the version',
      description: getErrorMessage(err, ''),
      color: 'error',
      actions: stops
        ? [{ label: 'Save as a draft', color: 'neutral', variant: 'outline', onClick: () => { saveVersion(event, false) } }]
        : undefined
    })
  }
}
const submitAs = ref<'draft' | 'release'>('draft')

// ── Release (an earlier version: roll back) ────────────────
const toRelease = ref<number | null>(null)
// Releasing it would stop agents that follow the live version: asked again.
const wouldStop = ref<{ version: number, message: string } | null>(null)

async function confirmRelease(version: number, undo = false, force = false) {
  try {
    const res = await release.mutateAsync({ id: id.value, version, force })
    toRelease.value = null
    wouldStop.value = null
    const { previous_version: previous } = res.data
    usageQ.refetch()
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

// ── Open a version; preview with values ────────────────────
const opened = ref<number | null>(null)
const showPreview = ref(false)

// ── Settings ───────────────────────────────────────────────
const meta = reactive({ name: '', description: '' as string | null, category: 'other' as PromptCreateForm['category'], icon: 'i-lucide-file-text', tags: [] as string[] })
watch(template, (t) => {
  if (!t) return
  Object.assign(meta, { name: t.name, description: t.description ?? '', category: t.category as PromptCreateForm['category'], icon: t.icon, tags: [...t.tags] })
}, { immediate: true })
const categoryItems = PROMPT_CATEGORIES.map(c => ({ label: c.label, value: c.value, icon: c.icon }))

async function saveMeta(event: FormSubmitEvent<Partial<typeof meta>>) {
  try {
    await update.mutateAsync({
      id: id.value,
      data: {
        name: event.data.name ?? meta.name,
        description: event.data.description || null,
        category: event.data.category ?? meta.category,
        icon: event.data.icon ?? meta.icon,
        tags: event.data.tags ?? meta.tags
      }
    })
    toast.add({ title: 'Saved', color: 'success' })
  } catch (err) {
    toast.add({ title: 'Couldn\'t save', description: getErrorMessage(err, ''), color: 'error' })
  }
}

// ── Publish / delete ───────────────────────────────────────
const publishing = ref(false)
const showDeleteConfirm = ref(false)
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

const menu = computed(() => [[
  { label: 'Publish to the Gallery', icon: 'i-lucide-upload', onSelect: () => { publishing.value = true } },
  { label: 'Delete', icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => { showDeleteConfirm.value = true } }
]])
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
            <span class="text-sm font-semibold truncate">{{ template?.name || 'Prompt' }}</span>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div
        v-if="isLoading"
        class="max-w-5xl mx-auto space-y-3"
        aria-busy="true"
      >
        <USkeleton class="h-28 rounded-2xl" />
        <USkeleton class="h-72 rounded-2xl" />
      </div>

      <UAlert
        v-else-if="isError"
        class="max-w-5xl mx-auto"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-x"
        :title="getErrorCode(error) === 'PROMPT_NOT_FOUND' ? 'This prompt doesn\'t exist, or isn\'t yours to see' : 'Couldn\'t load this prompt'"
        :description="getErrorCode(error) === 'PROMPT_NOT_FOUND' ? undefined : getErrorMessage(error, '')"
        :actions="[{ label: 'Back to the Library', to: '/prompt-library', color: 'neutral', variant: 'outline' }, ...(getErrorCode(error) === 'PROMPT_NOT_FOUND' ? [] : [{ label: 'Try again', color: 'neutral' as const, variant: 'outline' as const, onClick: () => { refetch() } }])]"
      />

      <div
        v-else-if="template"
        class="primary-aa max-w-5xl mx-auto space-y-5"
      >
        <!-- Header -->
        <header class="flex flex-col sm:flex-row sm:items-start gap-4">
          <div class="flex items-start gap-3 min-w-0 flex-1">
            <div class="flex items-center justify-center size-12 rounded-2xl bg-violet-50 dark:bg-violet-950 shrink-0">
              <UIcon
                :name="template.icon"
                class="size-6 text-violet-700 dark:text-violet-300"
              />
            </div>
            <div class="min-w-0">
              <h1 class="text-xl font-semibold leading-tight">
                {{ template.name }}
              </h1>
              <p class="mt-1 text-sm text-toned flex flex-wrap gap-x-1.5">
                <span>{{ template.org_id ? 'Organization' : 'Yours' }}</span>
                <span aria-hidden="true">·</span>
                <span>Live v{{ template.current_version }}<template v-if="liveRow"> ({{ formatShortDate(liveRow.created_at) }})</template></span>
                <template v-if="drafts.length">
                  <span aria-hidden="true">·</span>
                  <span class="text-warning font-medium">{{ drafts.length }} draft{{ drafts.length > 1 ? 's' : '' }}</span>
                </template>
                <span aria-hidden="true">·</span>
                <span>{{ usedBy ? `Used by ${usedBy} agent${usedBy > 1 ? 's' : ''}` : 'Not used yet' }}</span>
              </p>
              <p
                v-if="template.description"
                class="mt-2 text-sm max-w-2xl"
              >
                {{ template.description }}
              </p>
            </div>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <UButton
              v-if="canManage && !editing"
              label="Edit"
              icon="i-lucide-pencil"
              color="neutral"
              variant="outline"
              @click="startEdit"
            />
            <UDropdownMenu
              v-if="canManage"
              :items="menu"
            >
              <UButton
                icon="i-lucide-ellipsis"
                color="neutral"
                variant="ghost"
                aria-label="More actions"
              />
            </UDropdownMenu>
          </div>
        </header>

        <p
          v-if="!canManage"
          class="text-sm text-toned"
        >
          This is your organization's prompt — you can use it in your agents; only its owner and admins change it.
        </p>

        <UTabs
          v-model="activeTab"
          :items="tabs"
          :content="false"
          variant="link"
          class="w-full"
        />

        <!-- Overview -->
        <div
          v-if="activeTab === 'overview'"
          class="space-y-5"
        >
          <div
            v-if="latestDraft && !editing"
            class="flex flex-wrap items-center gap-3 rounded-2xl border border-warning/40 bg-warning/5 px-4 py-3"
          >
            <UIcon
              name="i-lucide-file-pen"
              class="size-5 text-warning shrink-0"
            />
            <p class="text-sm flex-1 min-w-0">
              <span class="font-semibold">Draft v{{ latestDraft.version }}</span>
              <span class="text-toned"> · saved {{ formatShortDate(latestDraft.created_at) }}<template v-if="latestDraft.created_by === meId"> by you</template> · nothing changes for agents until it's released</span>
            </p>
            <div class="flex gap-2">
              <UButton
                label="Compare with live"
                :to="`/prompt-library/${template.id}/compare?a=${template.current_version}&b=${latestDraft.version}`"
                size="sm"
                color="neutral"
                variant="outline"
              />
              <UButton
                v-if="canManage"
                label="Release"
                icon="i-lucide-rocket"
                size="sm"
                @click="toRelease = latestDraft.version"
              />
            </div>
          </div>

          <!-- New version -->
          <section
            v-if="editing"
            class="rounded-2xl border border-default bg-default p-5 space-y-4"
          >
            <h2 class="text-base font-semibold">
              New version (from live v{{ template.current_version }})
            </h2>
            <UForm
              :schema="promptVersionCreateSchema"
              :state="versionForm"
              :validate-on="['blur', 'change']"
              class="space-y-4"
              @submit="(e: FormSubmitEvent<typeof versionForm>) => saveVersion(e, submitAs === 'release')"
              @error="focusFirstError"
            >
              <PromptEditor
                v-model="versionForm.content"
                :variables="versionForm.variables"
                @auto-detect="addDetected"
              />
              <PromptVariableEditor v-model="versionForm.variables" />
              <UFormField
                label="What changed"
                name="changelog"
                :hint="usedBy ? 'Shown to the people whose agents use it' : 'Optional'"
              >
                <UInput
                  :model-value="versionForm.changelog ?? ''"
                  placeholder="Shorter answers; adds a tone variable"
                  class="w-full"
                  @update:model-value="(v: string | number) => versionForm.changelog = String(v) || null"
                />
              </UFormField>
              <p class="text-sm text-toned">
                <template v-if="following">
                  {{ following }} agent{{ following > 1 ? 's follow' : ' follows' }} the live version. A draft changes nothing for {{ following > 1 ? 'them' : 'it' }} until you release it.
                </template>
                <template v-else>
                  No agent follows the live version, so releasing it now changes nothing for anyone.
                </template>
              </p>
              <div class="flex flex-wrap justify-end gap-2 pt-3 border-t border-default">
                <UButton
                  label="Cancel"
                  variant="ghost"
                  color="neutral"
                  @click="editing = false"
                />
                <UButton
                  type="submit"
                  label="Save draft"
                  :variant="following ? 'solid' : 'outline'"
                  :color="following ? 'primary' : 'neutral'"
                  :loading="newVersion.isPending.value && submitAs === 'draft'"
                  @click="submitAs = 'draft'"
                />
                <UButton
                  type="submit"
                  label="Save and release"
                  icon="i-lucide-rocket"
                  :variant="following ? 'outline' : 'solid'"
                  :color="following ? 'neutral' : 'primary'"
                  :loading="newVersion.isPending.value && submitAs === 'release'"
                  @click="submitAs = 'release'"
                />
              </div>
            </UForm>
          </section>

          <div
            v-else
            class="grid grid-cols-1 lg:grid-cols-3 gap-5"
          >
            <section class="lg:col-span-2 rounded-2xl border border-default bg-default p-4 space-y-3">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <h2 class="text-base font-semibold">
                  Live — v{{ template.current_version }}
                </h2>
                <div class="flex gap-1.5">
                  <UButton
                    label="Copy"
                    icon="i-lucide-copy"
                    size="sm"
                    color="neutral"
                    variant="ghost"
                    @click="copyLive"
                  />
                  <UButton
                    label="Preview with values"
                    icon="i-lucide-eye"
                    size="sm"
                    color="neutral"
                    variant="outline"
                    @click="showPreview = true"
                  />
                </div>
              </div>
              <PromptLiveContent :content="template.current.content" />
              <p class="text-xs text-toned">
                ~{{ template.current.estimated_tokens.toLocaleString() }} tokens<template v-if="liveRow?.changelog">
                  · {{ liveRow.changelog }}
                </template>
              </p>
            </section>

            <div class="space-y-5">
              <section class="rounded-2xl border border-default bg-default p-4">
                <h2 class="text-sm font-semibold mb-2">
                  Variables
                </h2>
                <p
                  v-if="!template.current.variables.length"
                  class="text-sm text-toned"
                >
                  None — it works as it is.
                </p>
                <ul
                  v-else
                  class="space-y-2"
                >
                  <li
                    v-for="v in template.current.variables"
                    :key="v.name"
                    class="text-sm"
                  >
                    <span class="font-mono font-medium">{{ v.name }}</span>
                    <span class="text-toned"> · {{ v.required ? 'required' : v.default ? `default “${v.default}”` : 'optional' }}</span>
                    <p
                      v-if="v.description"
                      class="text-xs text-toned"
                    >
                      {{ v.description }}
                    </p>
                  </li>
                </ul>
              </section>

              <section class="rounded-2xl border border-default bg-default p-4">
                <h2 class="text-sm font-semibold mb-2">
                  Used by
                </h2>
                <p
                  v-if="!usedBy"
                  class="text-sm text-toned"
                >
                  No agent yet. Link it from an agent's Configuration tab.
                </p>
                <ul
                  v-else
                  class="space-y-1.5 text-sm"
                >
                  <li
                    v-for="a in usage?.agents.slice(0, 3)"
                    :key="a.id"
                    class="flex justify-between gap-2"
                  >
                    <NuxtLink
                      :to="`/agents/${a.id}`"
                      class="truncate hover:underline"
                    >{{ a.name }}</NuxtLink>
                    <span class="text-toned shrink-0">{{ a.pinned_version ? `pinned v${a.pinned_version}` : 'follows live' }}</span>
                  </li>
                  <li v-if="usedBy > 3">
                    <UButton
                      :label="`See all ${usedBy}`"
                      size="xs"
                      variant="link"
                      class="px-0"
                      @click="activeTab = 'usage'"
                    />
                  </li>
                </ul>
              </section>
            </div>
          </div>
        </div>

        <!-- Versions -->
        <PromptVersionTimeline
          v-else-if="activeTab === 'versions'"
          :template-id="template.id"
          :versions="versions"
          :current-version="template.current_version"
          :can-release="canManage"
          :releasing="release.isPending.value ? toRelease : null"
          :me-id="meId"
          @release="(v: number) => toRelease = v"
          @open="(v: number) => opened = v"
        />

        <!-- Usage -->
        <template v-else-if="activeTab === 'usage'">
          <USkeleton
            v-if="usageQ.isLoading.value"
            class="h-48 rounded-2xl"
          />
          <PromptUsagePanel
            v-else-if="usage"
            :usage="usage"
            :live-version="template.current_version"
          />
        </template>

        <!-- Settings -->
        <template v-else-if="activeTab === 'settings'">
          <section
            v-if="!canManage"
            class="rounded-2xl border border-default bg-default p-5 text-sm space-y-1"
          >
            <p><span class="text-toned">Category:</span> {{ PROMPT_CATEGORY_LABEL[template.category] ?? 'Other' }}</p>
            <p v-if="template.tags.length">
              <span class="text-toned">Tags:</span> {{ template.tags.join(', ') }}
            </p>
            <p class="text-toned">
              Only the organization's owner and admins change it.
            </p>
          </section>
          <template v-else>
            <UForm
              :schema="promptUpdateSchema"
              :state="meta"
              :validate-on="['blur', 'change']"
              class="rounded-2xl border border-default bg-default p-5 space-y-5"
              @submit="saveMeta"
              @error="focusFirstError"
            >
              <UFormField
                label="Name"
                name="name"
                required
              >
                <UInput
                  v-model="meta.name"
                  class="w-full"
                />
              </UFormField>
              <UFormField
                label="Description"
                name="description"
              >
                <UTextarea
                  :model-value="meta.description ?? ''"
                  :rows="2"
                  class="w-full"
                  @update:model-value="(v: string | number) => meta.description = String(v)"
                />
              </UFormField>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <UFormField
                  label="Category"
                  name="category"
                >
                  <USelect
                    v-model="meta.category"
                    :items="categoryItems"
                    class="w-full"
                  />
                </UFormField>
                <UFormField
                  label="Tags"
                  name="tags"
                  :error-pattern="/^tags\..+/"
                >
                  <UInputTags
                    v-model="meta.tags"
                    placeholder="Press Enter to add"
                    class="w-full"
                  />
                </UFormField>
              </div>
              <UFormField
                label="Icon"
                name="icon"
              >
                <PromptIconPicker v-model="meta.icon" />
              </UFormField>
              <div class="flex justify-end">
                <UButton
                  type="submit"
                  label="Save"
                  icon="i-lucide-save"
                  :loading="update.isPending.value"
                />
              </div>
            </UForm>

            <section class="rounded-2xl border border-error/40 p-5 space-y-3">
              <h2 class="text-base font-semibold">
                Delete this prompt
              </h2>
              <p class="text-sm text-toned">
                <template v-if="usedBy">
                  {{ usedBy }} agent{{ usedBy > 1 ? 's use' : ' uses' }} it. Deleting it gives {{ usedBy > 1 ? 'each of them' : 'it' }} the prompt's text as {{ usedBy > 1 ? 'their' : 'its' }} own instructions, so nothing stops working.
                </template>
                <template v-else>
                  No agent uses it. Its versions are deleted with it.
                </template>
              </p>
              <UButton
                label="Delete prompt"
                icon="i-lucide-trash-2"
                color="error"
                variant="outline"
                @click="showDeleteConfirm = true"
              />
            </section>
          </template>
        </template>
      </div>

      <!-- Modals -->
      <PromptPreviewModal
        v-if="template"
        v-model:open="showPreview"
        :template-id="template.id"
        :variables="template.current.variables"
      />

      <PromptVersionModal
        v-if="template"
        :template-id="template.id"
        :version="opened"
        :live-version="template.current_version"
        @close="opened = null"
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
