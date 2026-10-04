<script setup lang="ts">
import { useStartRunMutation } from '~/queries/useRuns'
import { useCreditsQuery } from '~/queries/useCredits'
import { useUserTier } from '~/composables/useUserTier'
import type { ResearchDepth } from '~/types/run'

const props = defineProps<{
  agentId: string
}>()

const toast = useToast()
const startRun = useStartRunMutation(props.agentId)
const { data: credits } = useCreditsQuery()
const { tier: userTier } = useUserTier()
const task = ref('')
const files = ref<File[]>([])
const debugMode = ref(false)

// Deep Research: a long, cited report instead of a single agent answer.
const researchMode = ref(false)
const researchDepth = ref<ResearchDepth>('quick')
const depthOptions = computed(() => RESEARCH_DEPTHS.map(d => ({
  ...d,
  locked: (TIER_ORDER[userTier.value] ?? 0) < (TIER_ORDER[d.minTier] ?? 0)
})))
const selectedDepth = computed(() => RESEARCH_DEPTHS.find(d => d.value === researchDepth.value)!)

const hasCredits = computed(() => credits.value > 0)
const canRun = computed(() => task.value.trim().length > 0 && hasCredits.value)

async function onRun() {
  if (!canRun.value) return
  try {
    const res = await startRun.mutateAsync(researchMode.value
      ? { task: task.value.trim(), research: { depth: researchDepth.value, include_kb: true } }
      : {
          task: task.value.trim(),
          files: files.value.length > 0 ? files.value : undefined,
          debug: debugMode.value
        })
    task.value = ''
    files.value = []
    await navigateTo(`/runs/${res.data.id}`)
  } catch (err: unknown) {
    const code = getErrorCode(err)
    const msg = getErrorMessage(err, 'Failed to start run.')
    const title = code === 'IMAGE_LIMIT_EXCEEDED' || code === 'IMAGE_SIZE_EXCEEDED'
      ? 'Image limit'
      : code === 'RESEARCH_DEPTH_NOT_ALLOWED' ? 'Upgrade needed' : 'Error'
    toast.add({ title, description: msg, color: 'error' })
  }
}

function onKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    e.preventDefault()
    onRun()
  }
}
</script>

<template>
  <div
    v-if="!hasCredits"
    class="flex items-center gap-2 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 px-4 py-3 mb-4"
  >
    <UIcon
      name="i-lucide-circle-alert"
      class="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0"
    />
    <p class="text-sm text-amber-700 dark:text-amber-300">
      You have no credits remaining.
      <NuxtLink
        to="/settings/billing"
        class="font-medium underline underline-offset-2"
      >
        Add credits
      </NuxtLink>
      to run this agent.
    </p>
  </div>

  <!-- Deep Research toggle -->
  <div
    class="mb-3 rounded-lg border transition-colors"
    :class="researchMode ? 'border-teal-300 dark:border-teal-800 bg-teal-50/50 dark:bg-teal-950/20' : 'border-default'"
  >
    <label class="flex items-center gap-3 px-3 py-2.5 cursor-pointer">
      <USwitch
        v-model="researchMode"
        size="sm"
      />
      <UIcon
        name="i-lucide-telescope"
        class="size-4 text-teal-600 dark:text-teal-400"
      />
      <span class="text-sm font-medium">Deep research</span>
      <span class="text-xs text-muted hidden sm:inline">
        Searches the web and this agent's knowledge bases, then writes a cited report
      </span>
    </label>

    <div
      v-if="researchMode"
      class="grid sm:grid-cols-3 gap-2 px-3 pb-3"
      role="radiogroup"
      aria-label="Research depth"
    >
      <button
        v-for="d in depthOptions"
        :key="d.value"
        type="button"
        role="radio"
        :aria-checked="researchDepth === d.value"
        :disabled="d.locked"
        class="rounded-lg border px-3 py-2 text-left transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        :class="researchDepth === d.value
          ? 'border-teal-500 bg-white dark:bg-gray-900 ring-1 ring-teal-500'
          : 'border-default bg-white/60 dark:bg-gray-900/60 hover:border-teal-300'"
        @click="researchDepth = d.value"
      >
        <div class="flex items-center gap-1.5">
          <span class="text-sm font-medium">{{ d.label }}</span>
          <UBadge
            v-if="d.locked"
            size="xs"
            variant="subtle"
            color="neutral"
          >
            {{ d.minTier === 'pro' ? 'Pro' : 'Business' }}
          </UBadge>
          <span class="ml-auto text-[11px] text-muted tabular-nums">×{{ d.creditMultiplier }} credits</span>
        </div>
        <p class="text-[11px] text-muted mt-0.5 leading-snug">
          {{ d.description }}
        </p>
      </button>
    </div>
  </div>

  <UTextarea
    v-model="task"
    :placeholder="researchMode
      ? 'Ask a big question, e.g. Compare the leading vector databases for a SaaS startup in 2026 — performance, cost, when to choose which'
      : 'Research the latest trends in AI agents and summarize them...'"
    :rows="5"
    class="w-full"
    @keydown="onKeydown"
  />

  <CommonFileDropZone
    v-if="!researchMode"
    v-model:files="files"
    :tier="userTier"
    class="mt-3"
  />
  <p
    v-else
    class="mt-2 text-xs text-muted"
  >
    Uses {{ selectedDepth.creditMultiplier }}× the agent model's credits · runs in the background — you'll be notified when the report is ready.
    <template v-if="researchDepth === 'quick'">
      <br>Quick skips the gap-filling round — for comparisons or full market data (competitors, totals), choose Standard.
    </template>
  </p>

  <div class="flex items-center justify-between mt-4">
    <div class="flex items-center gap-4">
      <UButton
        :icon="researchMode ? 'i-lucide-telescope' : 'i-lucide-play'"
        :loading="startRun.isPending.value"
        :disabled="!canRun"
        @click="onRun"
      >
        {{ researchMode ? 'Start research' : 'Run Agent' }}
      </UButton>
      <label
        v-if="!researchMode"
        class="flex items-center gap-2 cursor-pointer"
      >
        <USwitch
          v-model="debugMode"
          size="xs"
        />
        <span class="text-xs text-muted flex items-center gap-1">
          <UIcon
            name="i-lucide-bug"
            class="size-3"
          />
          Debug
        </span>
      </label>
    </div>
    <kbd class="hidden sm:inline text-xs text-muted">
      ⌘ Enter
    </kbd>
  </div>
</template>
