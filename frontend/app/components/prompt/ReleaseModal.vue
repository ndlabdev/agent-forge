<script setup lang="ts">
import {
  usePromptUsageQuery,
  usePromptVersionQuery,
  usePromptVersionTestsQuery,
  useTestPromptVersionMutation
} from '~/queries/usePromptTemplates'
import type { PromptTestScore, PromptTestStarted } from '~/types/prompt'
import { getErrorMessage } from '~/utils/error'

/** Releasing a version, saying first what changes for whom
 * (docs/PROMPT_LIBRARY_PLAN.md §8.5). */
const props = defineProps<{ templateId: string, name: string, version: number | null, liveVersion: number, loading?: boolean, canTest?: boolean }>()
const emit = defineEmits<{ close: [], confirm: [version: number] }>()

const idRef = toRef(props, 'templateId')
const { data: usageData, isLoading } = usePromptUsageQuery(idRef)
const { data: vData } = usePromptVersionQuery(idRef, toRef(props, 'version'))
const usage = computed(() => usageData.value?.data ?? null)
const following = computed(() => usage.value?.agents.filter(a => !a.pinned_version) ?? [])
const pinned = computed(() => usage.value?.agents.filter(a => a.pinned_version) ?? [])
// Agents you can't see: counted with those that follow live (a release may change them).
const others = computed(() => usage.value?.others ?? 0)
const nobody = computed(() => !following.value.length && !others.value)
const rollback = computed(() => props.version !== null && props.version < props.liveVersion)

// ── Tests (docs/PROMPT_LIBRARY_PLAN.md §7.5): each following agent's own
// tests with this version, beside how the agent does now.
const toast = useToast()
const versionRef = toRef(props, 'version')
const { data: testsData } = usePromptVersionTestsQuery(idRef, versionRef)
const tests = computed(() => testsData.value?.data ?? [])
const startTests = useTestPromptVersionMutation()
const notRun = ref<PromptTestStarted[]>([])
const running = computed(() => tests.value.some(t => t.result && ['draft', 'running'].includes(t.result.status)))
const failing = computed(() => tests.value.filter(t => t.result && !['draft', 'running'].includes(t.result.status)
  && t.result.passed < t.result.total))
const acknowledged = ref(false)
watch(versionRef, () => {
  acknowledged.value = false
  notRun.value = []
})
function score(s: PromptTestScore | null) {
  if (!s) return '—'
  if (['draft', 'running'].includes(s.status)) return `running (${s.completed}/${s.total})`
  return `${s.passed}/${s.total} passed`
}
async function runTests() {
  if (props.version === null) return
  try {
    const res = await startTests.mutateAsync({ id: props.templateId, version: props.version })
    notRun.value = res.data.filter(r => r.status !== 'started')
    const n = res.data.filter(r => r.status === 'started').length
    toast.add({ title: n ? `Testing on ${n} agent${n > 1 ? 's' : ''}` : 'No tests were started', color: n ? 'success' : 'warning' })
  } catch (err) {
    toast.add({ title: 'Couldn\'t start the tests', description: getErrorMessage(err, ''), color: 'error' })
  }
}
const blocked = computed(() => failing.value.length > 0 && !acknowledged.value)
const followingSentence = computed(() => {
  const n = following.value.length + others.value
  const names = following.value.slice(0, 5).map(a => a.name).join(', ')
  const more = following.value.length > 5 ? ` and ${following.value.length - 5} more` : ''
  const hidden = others.value ? ` (${others.value} you don't have access to)` : ''
  return `${n} agent${n > 1 ? 's follow' : ' follows'} the live version and use${n > 1 ? '' : 's'} v${props.version} from ${n > 1 ? 'their' : 'its'} next run${names ? `: ${names}${more}` : ''}${hidden}.`
})
</script>

<template>
  <UModal
    :open="version !== null"
    :title="`Release v${version} of “${name}”`"
    :description="rollback ? `Rolls back from v${liveVersion}.` : `It replaces v${liveVersion} as the live version.`"
    @update:open="(o: boolean) => { if (!o) emit('close') }"
  >
    <template #body>
      <div class="primary-aa space-y-4 text-sm">
        <USkeleton
          v-if="isLoading"
          class="h-20 rounded-lg"
        />
        <template v-else>
          <section>
            <h3 class="font-semibold mb-1.5">
              What changes
            </h3>
            <p
              v-if="nobody"
              class="text-toned"
            >
              No agent follows the live version — nothing changes for anyone.
            </p>
            <ul
              v-else
              class="space-y-1.5"
            >
              <li v-if="following.length || others">
                {{ followingSentence }}
              </li>
              <li v-if="pinned.length">
                {{ pinned.length }} agent{{ pinned.length > 1 ? 's are' : ' is' }} pinned to a version and won't change.
              </li>
            </ul>
          </section>
          <section v-if="!nobody">
            <div class="flex flex-wrap items-center justify-between gap-2 mb-1.5">
              <h3 class="font-semibold">
                Tests
              </h3>
              <UButton
                v-if="canTest"
                :label="tests.length ? 'Test again' : `Test v${version}`"
                icon="i-lucide-flask-conical"
                size="xs"
                color="neutral"
                variant="outline"
                :loading="startTests.isPending.value"
                :disabled="running"
                @click="runTests"
              />
            </div>
            <p
              v-if="!tests.length && !notRun.length"
              class="text-toned"
            >
              Not tested yet. Testing runs each following agent's tests (its Evals tab) with v{{ version }} — every case is a paid run; nothing is released.
            </p>
            <ul
              v-else
              class="space-y-1"
            >
              <li
                v-for="t in tests"
                :key="t.agent_id"
                class="flex flex-wrap items-center gap-x-2"
              >
                <UIcon
                  :name="!t.result || ['draft', 'running'].includes(t.result.status) ? 'i-lucide-loader' : t.result.passed < t.result.total ? 'i-lucide-circle-x' : 'i-lucide-circle-check'"
                  class="size-4 shrink-0"
                  :class="!t.result || ['draft', 'running'].includes(t.result.status) ? 'text-toned animate-spin' : t.result.passed < t.result.total ? 'text-error' : 'text-success'"
                  aria-hidden="true"
                />
                <NuxtLink
                  :to="`/agents/${t.agent_id}#evals`"
                  class="font-medium hover:underline"
                >{{ t.name }}</NuxtLink>
                <span>{{ score(t.result) }}</span>
                <span class="text-toned">({{ t.live ? `now: ${score(t.live)}` : 'not tested as it is now' }})</span>
              </li>
              <li
                v-for="t in notRun"
                :key="t.agent_id"
                class="text-toned"
              >
                – {{ t.name }}: {{ t.message }}
              </li>
            </ul>
            <UCheckbox
              v-if="failing.length"
              v-model="acknowledged"
              class="mt-2"
              :label="`I've looked at the failing test${failing.length > 1 ? 's' : ''} — release anyway`"
            />
          </section>
          <section>
            <h3 class="font-semibold mb-1">
              Changes in v{{ version }}
            </h3>
            <p class="text-toned">
              {{ vData?.data?.changelog || 'No note' }} ·
              <NuxtLink
                :to="`/prompt-library/${templateId}/compare?a=${liveVersion}&b=${version}`"
                class="text-primary hover:underline"
              >View the diff</NuxtLink>
            </p>
          </section>
          <p class="text-toned">
            You can release another version at any time, and undo right after.
          </p>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="primary-aa flex w-full justify-end gap-2">
        <UButton
          label="Cancel"
          color="neutral"
          variant="ghost"
          @click="emit('close')"
        />
        <UButton
          :label="`Release v${version}`"
          icon="i-lucide-rocket"
          :loading="loading"
          :disabled="blocked"
          @click="version !== null && emit('confirm', version)"
        />
      </div>
    </template>
  </UModal>
</template>
