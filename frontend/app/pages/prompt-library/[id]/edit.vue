<script setup lang="ts">
import {
  useCreatePromptVersionMutation,
  usePromptQuery,
  usePromptUsageQuery,
  usePromptVersionQuery
} from '~/queries/usePromptTemplates'
import type { PromptVariable } from '~/types/prompt'
import { getErrorCode, getErrorMessage } from '~/utils/error'

// A new version of a prompt, from the live one or from ?from=N (docs/PROMPT_LIBRARY_PLAN.md §8.4).
definePageMeta({ middleware: 'auth' })

const route = useRoute()
const router = useRouter()
const toast = useToast()
const id = computed(() => String(route.params.id))
const { data, isError, error } = usePromptQuery(id)
const template = computed(() => data.value?.data ?? null)
const fromN = computed(() => {
  const n = Number(route.query.from)
  return Number.isInteger(n) && n > 0 ? n : template.value?.current_version ?? null
})
const { data: baseData } = usePromptVersionQuery(id, fromN)
const base = computed(() => baseData.value?.data ?? null)
const { data: usageData } = usePromptUsageQuery(id)
const usage = computed(() => usageData.value?.data ?? null)
const following = computed(() => (usage.value?.agents.filter(a => !a.pinned_version).length ?? 0) + (usage.value?.others ?? 0))
const usedBy = computed(() => (usage.value?.agents.length ?? 0) + (usage.value?.others ?? 0))
const create = useCreatePromptVersionMutation()

const content = ref('')
const variables = ref<PromptVariable[]>([])
const changelog = ref('')
const started = ref(false)
const bench = ref<{ blocking: { label: string }[] } | null>(null)

// Unsaved text is kept in this browser until it is saved or thrown away.
const storeKey = computed(() => `prompt-draft:${id.value}`)
const restorable = ref<{ content: string, variables: PromptVariable[], changelog: string, at: number } | null>(null)
watch(base, (b) => {
  if (!b || started.value) return
  content.value = b.content
  variables.value = JSON.parse(JSON.stringify(b.variables))
  started.value = true
  try {
    const kept = JSON.parse(localStorage.getItem(storeKey.value) || 'null')
    if (kept && kept.content !== b.content) restorable.value = kept
  } catch { /* nothing kept */ }
}, { immediate: true })
const dirty = computed(() => started.value && !!base.value && (content.value !== base.value.content
  || JSON.stringify(variables.value) !== JSON.stringify(base.value.variables) || !!changelog.value))
watchDebounced([content, variables, changelog], () => {
  if (!dirty.value) return
  try {
    localStorage.setItem(storeKey.value, JSON.stringify({ content: content.value, variables: variables.value, changelog: changelog.value, at: Date.now() }))
  } catch { /* storage blocked */ }
}, { debounce: 800, deep: true })
function restore() {
  if (!restorable.value) return
  content.value = restorable.value.content
  variables.value = restorable.value.variables
  changelog.value = restorable.value.changelog
  restorable.value = null
}
function forget() {
  try {
    localStorage.removeItem(storeKey.value)
  } catch { /* nothing kept */ }
}

const saved = ref(false)
onBeforeRouteLeave(() => saved.value || !dirty.value || window.confirm('Leave without saving this version? Your text stays in this browser.'))
function beforeUnload(e: BeforeUnloadEvent) {
  if (dirty.value && !saved.value) e.preventDefault()
}
onMounted(() => window.addEventListener('beforeunload', beforeUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', beforeUnload))

const changelogNeeded = computed(() => usedBy.value > 0 && !changelog.value.trim())
const blocked = computed(() => !content.value.trim() || !!bench.value?.blocking.length || changelogNeeded.value)
const submitting = ref<'draft' | 'release' | null>(null)

async function save(releaseIt: boolean) {
  if (blocked.value || create.isPending.value) return
  submitting.value = releaseIt ? 'release' : 'draft'
  // Agents follow the live version: it is saved as a draft, then released
  // from the prompt's page, which says first what changes for whom.
  const viaModal = releaseIt && following.value > 0
  const release = releaseIt && !viaModal
  try {
    const res = await create.mutateAsync({ id: id.value, data: { content: content.value, variables: variables.value, changelog: changelog.value.trim() || null, release } })
    if (viaModal) {
      saved.value = true
      forget()
      router.push(`/prompt-library/${id.value}?release=${res.data.version}`)
      return
    }
    saved.value = true
    forget()
    toast.add({
      title: release ? `v${res.data.version} is live` : `Saved draft v${res.data.version}`,
      description: release ? undefined : 'Nothing changes for any agent until you release it.',
      color: 'success'
    })
    router.push(`/prompt-library/${id.value}${release ? '' : '#versions'}`)
  } catch (err) {
    const code = getErrorCode(err)
    toast.add({
      title: code === 'RELEASE_WOULD_STOP_AGENTS' ? 'Not released' : code === 'DUPLICATE_CONTENT' ? 'Nothing changed' : 'Couldn\'t save',
      description: getErrorMessage(err, ''),
      color: 'error',
      actions: code === 'RELEASE_WOULD_STOP_AGENTS'
        ? [{ label: 'Save as a draft', color: 'neutral', variant: 'outline', onClick: () => { save(false) } }]
        : undefined
    })
  } finally {
    submitting.value = null
  }
}

// ⌘S / Ctrl+S saves a draft.
function onKey(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
    e.preventDefault()
    save(false)
  }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <UDashboardPanel id="prompt-edit">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="flex items-center gap-2.5 min-w-0">
            <UButton
              :to="`/prompt-library/${id}`"
              icon="i-lucide-arrow-left"
              color="neutral"
              variant="ghost"
              size="xs"
              :aria-label="`Back to ${template?.name ?? 'the prompt'}`"
            />
            <span class="text-sm font-semibold truncate">{{ template?.name ?? 'Prompt' }} · new version from v{{ fromN }}</span>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <UAlert
        v-if="isError"
        class="max-w-6xl mx-auto"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-x"
        title="Couldn't open this prompt"
        :description="getErrorMessage(error, '')"
      />
      <UAlert
        v-else-if="template && template.can_manage === false"
        class="max-w-6xl mx-auto"
        color="neutral"
        variant="subtle"
        icon="i-lucide-lock"
        title="Only the organization's owner and admins change this prompt"
        :actions="[{ label: 'Back', to: `/prompt-library/${id}`, color: 'neutral', variant: 'outline' }]"
      />
      <div
        v-else-if="!started"
        class="max-w-6xl mx-auto grid grid-cols-1 lg:grid-cols-5 gap-5"
        aria-busy="true"
      >
        <USkeleton class="lg:col-span-3 h-96 rounded-2xl" />
        <USkeleton class="lg:col-span-2 h-96 rounded-2xl" />
      </div>
      <div
        v-else
        class="primary-aa max-w-6xl mx-auto space-y-5 pb-4"
      >
        <UAlert
          v-if="restorable"
          color="info"
          variant="subtle"
          icon="i-lucide-history"
          title="You have unsaved text from before"
          :description="`Kept in this browser on ${new Date(restorable.at).toLocaleString()}.`"
          :actions="[
            { label: 'Restore it', color: 'neutral', variant: 'outline', onClick: restore },
            { label: 'Discard it', color: 'neutral', variant: 'ghost', onClick: () => { restorable = null; forget() } }
          ]"
        />

        <PromptWorkbench
          ref="bench"
          v-model:content="content"
          v-model:variables="variables"
          :base="base ? { content: base.content, label: `v${base.version}` } : null"
        />

        <section class="rounded-2xl border border-default bg-default p-4 space-y-3 sticky bottom-0">
          <UFormField
            label="What changed"
            :required="usedBy > 0"
            :help="usedBy > 0 ? 'Shown to the people whose agents use it.' : undefined"
          >
            <UInput
              v-model="changelog"
              placeholder="Shorter answers; adds a tone variable"
              maxlength="500"
              class="w-full"
            />
          </UFormField>
          <div class="flex flex-wrap items-center gap-3">
            <p class="text-sm text-toned flex-1 min-w-60">
              <template v-if="following">
                {{ following }} agent{{ following > 1 ? 's follow' : ' follows' }} the live version. A draft changes nothing for {{ following > 1 ? 'them' : 'it' }} until you release it.
              </template>
              <template v-else-if="usedBy">
                The agents that use it are pinned to a version: releasing changes none of them.
              </template>
              <template v-else>
                No agent uses it yet: releasing now changes nothing for anyone.
              </template>
            </p>
            <UButton
              :to="`/prompt-library/${id}`"
              label="Cancel"
              color="neutral"
              variant="ghost"
            />
            <UButton
              label="Save draft"
              :variant="following ? 'solid' : 'outline'"
              :color="following ? 'primary' : 'neutral'"
              :disabled="blocked"
              :loading="submitting === 'draft'"
              aria-keyshortcuts="Meta+S Control+S"
              @click="save(false)"
            />
            <UButton
              label="Save and release"
              icon="i-lucide-rocket"
              :variant="following ? 'outline' : 'solid'"
              :color="following ? 'neutral' : 'primary'"
              :disabled="blocked"
              :loading="submitting === 'release'"
              @click="save(true)"
            />
          </div>
          <p
            v-if="blocked && content.trim()"
            class="text-xs text-error"
            role="status"
          >
            {{ bench?.blocking.length ? 'Fix the checks marked ✗ first.' : changelogNeeded ? 'Say what changed — the people whose agents use it see it.' : '' }}
          </p>
        </section>
      </div>
    </template>
  </UDashboardPanel>
</template>
