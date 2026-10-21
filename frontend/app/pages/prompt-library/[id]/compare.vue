<script setup lang="ts">
import { usePromptQuery, usePromptVersionQuery, usePromptVersionsQuery, useReleasePromptVersionMutation } from '~/queries/usePromptTemplates'
import type { PromptVariable } from '~/types/prompt'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { lineDiff } from '~/utils/lineDiff'

// Two versions of a prompt side by side (docs/PROMPT_LIBRARY_PLAN.md §8.5).
definePageMeta({ middleware: 'auth' })

const route = useRoute()
const router = useRouter()
const toast = useToast()
const id = computed(() => String(route.params.id))
const { data } = usePromptQuery(id)
const versionsQ = usePromptVersionsQuery(id)
const template = computed(() => data.value?.data ?? null)
const versions = computed(() => versionsQ.data.value?.data ?? [])

const num = (q: unknown) => {
  const n = Number(q)
  return Number.isInteger(n) && n > 0 ? n : null
}
const a = computed({
  get: () => num(route.query.a) ?? template.value?.current_version ?? null,
  set: v => router.replace({ query: { ...route.query, a: String(v) } })
})
const b = computed({
  get: () => num(route.query.b) ?? versions.value[0]?.version ?? null,
  set: v => router.replace({ query: { ...route.query, b: String(v) } })
})
const aQ = usePromptVersionQuery(id, a)
const bQ = usePromptVersionQuery(id, b)
const va = computed(() => aQ.data.value?.data ?? null)
const vb = computed(() => bQ.data.value?.data ?? null)

const lines = computed(() => va.value && vb.value ? lineDiff(va.value.content, vb.value.content) : [])
const same = computed(() => !!va.value && !!vb.value && va.value.content === vb.value.content)

function describe(v: PromptVariable) {
  return v.required ? 'required' : v.default ? `default “${v.default}”` : 'optional'
}
const varChanges = computed(() => {
  if (!va.value || !vb.value) return []
  const before = new Map(va.value.variables.map(v => [v.name, v]))
  const after = new Map(vb.value.variables.map(v => [v.name, v]))
  const out: { name: string, change: string }[] = []
  for (const [name, v] of after) {
    const old = before.get(name)
    if (!old) out.push({ name, change: `added (${describe(v)})` })
    else if (describe(old) !== describe(v)) out.push({ name, change: `${describe(old)} → ${describe(v)}` })
  }
  for (const name of before.keys()) if (!after.has(name)) out.push({ name, change: 'removed' })
  return out
})

const label = (v: number | null) => {
  if (v === null) return '—'
  const row = versions.value.find(x => x.version === v)
  return `v${v}${v === template.value?.current_version ? ' (live)' : row?.status === 'draft' ? ' (draft)' : ''}`
}
const items = computed(() => versions.value.map(v => ({ label: label(v.version), value: v.version })))

// Of the two, those that aren't live (each can be released from here).
const releasable = computed(() => [a.value, b.value].filter((x): x is number => x !== null && x !== template.value?.current_version))
const sideBySide = ref(false)
const release = useReleasePromptVersionMutation()
async function releaseIt(v: number, force = false) {
  try {
    await release.mutateAsync({ id: id.value, version: v, force })
    toast.add({ title: `v${v} is live`, description: 'Agents that follow the live version use it from their next run.', color: 'success' })
    router.push(`/prompt-library/${id.value}#versions`)
  } catch (err) {
    if (getErrorCode(err) === 'RELEASE_WOULD_STOP_AGENTS' && !force) {
      wouldStop.value = { version: v, message: getErrorMessage(err, '') }
      return
    }
    toast.add({ title: 'Release failed', description: getErrorMessage(err, ''), color: 'error' })
  }
}
const wouldStop = ref<{ version: number, message: string } | null>(null)
const toRelease = ref<number | null>(null)
</script>

<template>
  <UDashboardPanel id="prompt-compare">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="flex items-center gap-2.5 min-w-0">
            <UButton
              :to="`/prompt-library/${id}#versions`"
              icon="i-lucide-arrow-left"
              color="neutral"
              variant="ghost"
              size="xs"
              :aria-label="`Back to ${template?.name ?? 'the prompt'}`"
            />
            <span class="text-sm font-semibold truncate">Compare versions{{ template ? ` · ${template.name}` : '' }}</span>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-5xl mx-auto space-y-5">
        <div class="flex flex-wrap items-end gap-3">
          <UFormField label="From">
            <USelect
              :model-value="a ?? undefined"
              :items="items"
              class="w-40"
              @update:model-value="(v: number) => a = v"
            />
          </UFormField>
          <UIcon
            name="i-lucide-arrow-right"
            class="size-5 mb-2 text-toned"
          />
          <UFormField label="To">
            <USelect
              :model-value="b ?? undefined"
              :items="items"
              class="w-40"
              @update:model-value="(v: number) => b = v"
            />
          </UFormField>
          <USwitch
            v-model="sideBySide"
            label="Side by side"
            class="mb-2 hidden lg:flex"
          />
          <div class="flex-1" />
          <template v-if="template?.can_manage !== false && template">
            <UButton
              v-for="v in releasable"
              :key="v"
              :label="`Release v${v}`"
              icon="i-lucide-rocket"
              :variant="v === b ? 'solid' : 'outline'"
              :color="v === b ? 'primary' : 'neutral'"
              @click="toRelease = v"
            />
          </template>
        </div>

        <div
          v-if="va && vb"
          class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm"
        >
          <p class="rounded-xl bg-elevated/50 px-3 py-2">
            <span class="font-semibold">{{ label(a) }}</span> — {{ va.changelog || 'no note' }}
          </p>
          <p class="rounded-xl bg-elevated/50 px-3 py-2">
            <span class="font-semibold">{{ label(b) }}</span> — {{ vb.changelog || 'no note' }}
          </p>
        </div>

        <USkeleton
          v-if="aQ.isLoading.value || bQ.isLoading.value"
          class="h-64 rounded-2xl"
        />

        <template v-else-if="va && vb">
          <section class="rounded-2xl border border-default bg-default overflow-hidden">
            <h2 class="px-4 py-2.5 text-sm font-semibold border-b border-default">
              Text
            </h2>
            <p
              v-if="same"
              class="px-4 py-4 text-sm text-toned"
            >
              The text is the same.
            </p>
            <div
              v-else-if="sideBySide"
              class="grid grid-cols-2 divide-x divide-default"
            >
              <PromptLiveContent
                :content="va.content"
                max-height="40rem"
                class="rounded-none"
              />
              <PromptLiveContent
                :content="vb.content"
                max-height="40rem"
                class="rounded-none"
              />
            </div>
            <!-- tabindex: it scrolls, so it must be reachable by keyboard. -->
            <pre
              v-else
              class="text-sm font-mono whitespace-pre-wrap wrap-break-word p-3 max-h-[40rem] overflow-y-auto"
              tabindex="0"
              aria-label="Changes"
            ><span
              v-for="(line, i) in lines"
              :key="i"
              class="block"
              :class="line.kind === 'added' ? 'bg-success/10' : line.kind === 'removed' ? 'bg-error/10 line-through' : 'text-toned'"
            ><span
              aria-hidden="true"
              :class="line.kind === 'added' ? 'text-success font-bold' : line.kind === 'removed' ? 'text-error font-bold' : ''"
            >{{ line.kind === 'added' ? '+ ' : line.kind === 'removed' ? '− ' : '  ' }}</span><span
              class="sr-only"
            >{{ line.kind === 'added' ? 'Added: ' : line.kind === 'removed' ? 'Removed: ' : '' }}</span>{{ line.kind === 'fold' ? '…' : line.text }}</span></pre>
          </section>

          <section class="rounded-2xl border border-default bg-default p-4">
            <h2 class="text-sm font-semibold mb-2">
              Variables
            </h2>
            <p
              v-if="!varChanges.length"
              class="text-sm text-toned"
            >
              No change.
            </p>
            <ul
              v-else
              class="space-y-1 text-sm"
            >
              <li
                v-for="c in varChanges"
                :key="c.name"
              >
                <span class="font-mono font-medium">{{ c.name }}</span> <span class="text-toned">{{ c.change }}</span>
              </li>
            </ul>
          </section>
        </template>
      </div>

      <CommonConfirmModal
        :open="toRelease !== null"
        :title="`Make v${toRelease} the live version?`"
        description="Agents that follow the live version use it from their next run; agents pinned to a version don't change."
        subtitle="You can release another version at any time"
        confirm-label="Release"
        confirm-color="primary"
        icon="i-lucide-rocket"
        :loading="release.isPending.value"
        @close="toRelease = null"
        @confirm="() => { const v = toRelease; toRelease = null; if (v !== null) releaseIt(v) }"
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
        @confirm="() => { const w = wouldStop; wouldStop = null; if (w) releaseIt(w.version, true) }"
      />
    </template>
  </UDashboardPanel>
</template>
