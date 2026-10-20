<script setup lang="ts">
import type { ExecutionStep } from '~/types/run'

const { modelLabels } = useAIModelMaps()
const { toolLabels: toolLabelMap } = useToolMaps()

defineProps<{ steps: ExecutionStep[] }>()
const expandedSteps = ref<Set<number>>(new Set())

function toggle(stepNum: number) {
  if (expandedSteps.value.has(stepNum)) {
    expandedSteps.value.delete(stepNum)
  } else {
    expandedSteps.value.add(stepNum)
  }
}

function isExpanded(stepNum: number) {
  return expandedSteps.value.has(stepNum)
}

function toolLabel(name: string): string {
  return toolLabelMap.value[name] ?? name
}

// Research steps make dozens of calls — show one badge per tool with a count.
function toolBadges(step: ExecutionStep) {
  const groups = new Map<string, { name: string, count: number, failed: number }>()
  for (const tc of step.tool_calls) {
    const g = groups.get(tc.name) ?? { name: tc.name, count: 0, failed: 0 }
    g.count += 1
    if (tc.is_error) g.failed += 1
    groups.set(tc.name, g)
  }
  return [...groups.values()]
}

// Pre-retrieval (first step) plus every search_knowledge call in the step.
function retrievals(step: ExecutionStep) {
  return [
    ...(step.retrieval ?? []),
    ...step.tool_calls.flatMap(tc => (tc.retrieval ? [tc.retrieval] : []))
  ]
}
</script>

<template>
  <div class="space-y-0">
    <div
      v-for="(step, idx) in steps"
      :key="step.step"
      class="relative pl-6 sm:pl-7"
      :class="idx < steps.length - 1 ? 'pb-4' : ''"
    >
      <!-- Vertical line -->
      <span
        v-if="idx < steps.length - 1"
        class="absolute left-2 sm:left-2.25 top-5 bottom-0 w-px bg-gray-200 dark:bg-gray-700"
      />

      <!-- Dot -->
      <span class="absolute left-0 top-1 flex items-center justify-center w-4 h-4 sm:w-4.75 sm:h-4.75 rounded-full bg-white dark:bg-gray-900 ring-2 ring-gray-200 dark:ring-gray-700">
        <span class="w-1.5 h-1.5 sm:w-2 sm:h-2 rounded-full bg-indigo-500" />
      </span>

      <!-- Step header -->
      <button
        class="w-full text-left min-h-4.75 rounded-md hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors -ml-1 pl-1"
        @click="toggle(step.step)"
      >
        <!-- Row 1: Step label + chevron -->
        <div class="flex items-center gap-1.5 sm:gap-2">
          <UIcon
            :name="step.phase ? 'i-lucide-telescope' : 'i-lucide-cpu'"
            class="w-3.5 h-3.5 shrink-0"
            :class="step.phase ? 'text-teal-500' : 'text-indigo-500'"
          />
          <span class="text-sm font-medium whitespace-nowrap">
            {{ step.phase ? `${step.step}. ${RESEARCH_PHASE_LABELS[step.phase] ?? step.phase}` : `Step ${step.step}` }}
          </span>
          <span class="text-xs text-muted truncate hidden sm:inline">
            · {{ modelLabels[step.model] ?? step.model }}
          </span>
          <span class="text-xs text-muted whitespace-nowrap hidden sm:inline">
            · {{ (step.tokens ?? 0).toLocaleString() }} tokens
          </span>
          <span
            v-if="step.latency_ms"
            class="text-xs text-muted whitespace-nowrap hidden md:inline"
          >
            · {{ formatDuration(step.latency_ms) }}
          </span>
          <span
            v-if="step.cost"
            class="text-xs text-muted whitespace-nowrap hidden md:inline"
          >
            · {{ formatCost(step.cost) }}
          </span>

          <UIcon
            name="i-lucide-chevron-down"
            class="w-3.5 h-3.5 text-muted ml-auto shrink-0 transition-transform"
            :class="{ 'rotate-180': isExpanded(step.step) }"
          />
        </div>

        <!-- Row 2: Mobile meta + tool badges -->
        <div class="flex items-center gap-1.5 flex-wrap mt-1">
          <!-- Mobile-only meta -->
          <span class="text-[11px] text-muted sm:hidden">
            {{ modelLabels[step.model] ?? step.model }}
            · {{ (step.tokens ?? 0).toLocaleString() }} tok
            <template v-if="step.latency_ms"> · {{ formatDuration(step.latency_ms) }}</template>
          </span>

          <!-- Tool badges (all screens) -->
          <span
            v-for="badge in toolBadges(step)"
            :key="badge.name"
            class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[11px] font-medium"
            :class="badge.failed === badge.count
              ? 'bg-red-50 dark:bg-red-950 text-red-600 dark:text-red-400'
              : 'bg-green-50 dark:bg-green-950 text-green-600 dark:text-green-400'"
            :title="badge.failed ? `${badge.failed} of ${badge.count} failed` : undefined"
          >
            <UIcon
              name="i-lucide-wrench"
              class="w-2.5 h-2.5"
            />
            {{ toolLabel(badge.name) }}<template v-if="badge.count > 1"> ×{{ badge.count }}</template>
          </span>
        </div>
      </button>

      <!-- Expanded content -->
      <div
        v-if="isExpanded(step.step)"
        class="mt-2 space-y-3 min-w-0"
      >
        <!-- Step metrics -->
        <div
          v-if="step.input_tokens || step.output_tokens || step.latency_ms || step.cost"
          class="flex items-center gap-2 sm:gap-3 flex-wrap"
        >
          <span
            v-if="step.input_tokens"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-blue-50 dark:bg-blue-950/30 text-[11px] font-medium text-blue-600 dark:text-blue-400"
          >
            <UIcon
              name="i-lucide-arrow-down"
              class="w-2.5 h-2.5"
            />
            {{ step.input_tokens.toLocaleString() }} in
          </span>
          <span
            v-if="step.output_tokens"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-violet-50 dark:bg-violet-950/30 text-[11px] font-medium text-violet-600 dark:text-violet-400"
          >
            <UIcon
              name="i-lucide-arrow-up"
              class="w-2.5 h-2.5"
            />
            {{ step.output_tokens.toLocaleString() }} out
          </span>
          <span
            v-if="step.cache_read_tokens"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-cyan-50 dark:bg-cyan-950/30 text-[11px] font-medium text-cyan-600 dark:text-cyan-400"
            title="Input tokens served from the prompt cache"
          >
            <UIcon
              name="i-lucide-database-zap"
              class="w-2.5 h-2.5"
            />
            {{ step.cache_read_tokens.toLocaleString() }} cached
          </span>
          <span
            v-if="step.latency_ms"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-50 dark:bg-amber-950/30 text-[11px] font-medium text-amber-600 dark:text-amber-400"
          >
            <UIcon
              name="i-lucide-timer"
              class="w-2.5 h-2.5"
            />
            {{ formatDuration(step.latency_ms) }}
          </span>
          <span
            v-if="step.cost"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50 dark:bg-emerald-950/30 text-[11px] font-medium text-emerald-600 dark:text-emerald-400"
          >
            <UIcon
              name="i-lucide-dollar-sign"
              class="w-2.5 h-2.5"
            />
            {{ formatCost(step.cost) }}
          </span>
        </div>

        <!-- What the agent remembered about this person (first step only) -->
        <div
          v-if="step.person_facts_used && step.person_facts_used.length > 0"
          class="rounded-lg border border-violet-200 dark:border-violet-900/50 bg-violet-50/50 dark:bg-violet-950/20 p-3"
          data-testid="run-person-facts"
        >
          <div class="flex items-center gap-1.5 mb-2">
            <UIcon
              name="i-lucide-user-round"
              class="w-3.5 h-3.5 text-violet-500"
            />
            <span class="text-xs font-semibold text-violet-700 dark:text-violet-400">
              Remembered about this person ({{ step.person_facts_used.length }})
            </span>
          </div>
          <ul class="space-y-1">
            <li
              v-for="fact in step.person_facts_used"
              :key="fact.id"
              class="rounded-md bg-white dark:bg-gray-900 p-2 text-xs whitespace-pre-wrap wrap-anywhere"
            >
              {{ fact.content }}
            </li>
          </ul>
        </div>

        <!-- Learned examples the agent followed (first step only): past 👍 runs on similar tasks -->
        <div
          v-if="step.examples_used && step.examples_used.length > 0"
          class="rounded-lg border border-emerald-200 dark:border-emerald-900/50 bg-emerald-50/50 dark:bg-emerald-950/20 p-3"
          data-testid="run-examples-used"
        >
          <div class="flex items-center gap-1.5 mb-2">
            <UIcon
              name="i-lucide-graduation-cap"
              class="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400"
            />
            <span class="text-xs font-semibold text-emerald-800 dark:text-emerald-300">
              Followed learned examples ({{ step.examples_used.length }})
            </span>
          </div>
          <ul class="space-y-1">
            <li
              v-for="example in step.examples_used"
              :key="example.id"
              class="rounded-md bg-white dark:bg-gray-900 p-2 text-xs whitespace-pre-wrap wrap-anywhere"
            >
              {{ example.task }}
            </li>
          </ul>
        </div>

        <!-- The owner's notes given to this run (first step only) -->
        <div
          v-if="step.notes_used && step.notes_used.length > 0"
          class="rounded-lg border border-indigo-200 dark:border-indigo-900/50 bg-indigo-50/50 dark:bg-indigo-950/20 p-3"
          data-testid="run-notes-used"
        >
          <div class="flex items-center gap-1.5 mb-2">
            <UIcon
              name="i-lucide-notebook-pen"
              class="w-3.5 h-3.5 text-indigo-500"
            />
            <span class="text-xs font-semibold text-indigo-700 dark:text-indigo-400">
              Notes used ({{ step.notes_used.length }})
            </span>
          </div>
          <ul class="space-y-1">
            <li
              v-for="note in step.notes_used"
              :key="note.id"
              class="rounded-md bg-white dark:bg-gray-900 p-2 text-xs whitespace-pre-wrap wrap-anywhere"
            >
              {{ note.content }}
            </li>
          </ul>
        </div>

        <!-- Runs from before 2026-10-13: the saved runs they were given -->
        <div
          v-else-if="step.memories_used && step.memories_used.length > 0"
          class="rounded-lg border border-default p-3"
        >
          <p class="text-xs font-semibold text-muted mb-2">
            Saved runs used ({{ step.memories_used.length }}) — no longer done
          </p>
          <p
            v-for="(mem, mIdx) in step.memories_used"
            :key="mIdx"
            class="rounded-md bg-elevated/50 p-2 text-xs whitespace-pre-wrap wrap-anywhere line-clamp-3 mb-1"
          >
            {{ mem.content }}
          </p>
        </div>

        <!-- Knowledge retrieval trace -->
        <RunRetrievalTrace
          v-if="retrievals(step).length > 0"
          :traces="retrievals(step)"
        />

        <!-- Debug trace (only for debug runs) -->
        <div
          v-if="step.debug"
          class="rounded-lg border border-orange-200 dark:border-orange-900/50 bg-orange-50/50 dark:bg-orange-950/20 p-3 space-y-2"
        >
          <div class="flex items-center gap-1.5">
            <UIcon
              name="i-lucide-bug"
              class="w-3.5 h-3.5 text-orange-500"
            />
            <span class="text-xs font-semibold text-orange-700 dark:text-orange-400">
              Debug Trace
            </span>
          </div>

          <div
            v-if="step.debug.system_prompt"
            class="space-y-1"
          >
            <p class="text-[10px] font-medium text-muted uppercase tracking-wider">
              System Prompt
            </p>
            <pre class="text-xs bg-white dark:bg-gray-900 rounded-md p-2 overflow-x-auto max-h-32 whitespace-pre-wrap break-all">{{ step.debug.system_prompt }}</pre>
          </div>

          <div
            v-if="step.debug.past_context"
            class="space-y-1"
          >
            <p class="text-[10px] font-medium text-muted uppercase tracking-wider">
              Past Context (memory + knowledge base)
            </p>
            <pre class="text-xs bg-white dark:bg-gray-900 rounded-md p-2 overflow-x-auto max-h-32 whitespace-pre-wrap break-all">{{ step.debug.past_context }}</pre>
          </div>

          <div class="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
            <div
              v-if="step.debug.messages_count"
              class="rounded-md bg-white dark:bg-gray-900 p-2"
            >
              <span class="text-muted">Messages:</span>
              <span class="font-medium ml-1">{{ step.debug.messages_count }}</span>
            </div>
          </div>

          <div
            v-if="step.debug.last_user_message"
            class="space-y-1"
          >
            <p class="text-[10px] font-medium text-muted uppercase tracking-wider">
              Last User Message
            </p>
            <pre class="text-xs bg-white dark:bg-gray-900 rounded-md p-2 overflow-x-auto max-h-24 whitespace-pre-wrap break-all">{{ step.debug.last_user_message }}</pre>
          </div>

          <div
            v-if="step.debug.raw_response_text"
            class="space-y-1"
          >
            <p class="text-[10px] font-medium text-muted uppercase tracking-wider">
              Raw LLM Response
            </p>
            <pre class="text-xs bg-white dark:bg-gray-900 rounded-md p-2 overflow-x-auto max-h-32 whitespace-pre-wrap break-all">{{ step.debug.raw_response_text }}</pre>
          </div>
        </div>

        <!-- Output -->
        <div
          v-if="step.output"
          class="rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50 p-3 min-w-0"
        >
          <p class="text-xs font-medium text-muted mb-1">
            Output
          </p>
          <div class="text-sm leading-relaxed wrap-anywhere prose prose-sm dark:prose-invert max-w-none prose-headings:mt-3 prose-headings:mb-1 prose-p:my-1.5 prose-pre:my-2 prose-ul:my-1.5 prose-ol:my-1.5 prose-li:my-0 prose-code:text-xs prose-code:before:content-none prose-code:after:content-none">
            <MDC :value="citationsToMdc(step.output)" />
          </div>
        </div>

        <!-- Tool calls -->
        <div
          v-for="tc in step.tool_calls"
          :key="tc.id"
          class="rounded-lg border p-3 min-w-0"
          :class="tc.is_error
            ? 'border-red-200 dark:border-red-900/50 bg-red-50/50 dark:bg-red-950/20'
            : 'border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50'"
        >
          <div class="flex items-center gap-1.5 mb-2">
            <UIcon
              name="i-lucide-wrench"
              class="w-3.5 h-3.5"
              :class="tc.is_error ? 'text-red-500' : 'text-green-500'"
            />
            <span class="text-xs font-semibold">
              {{ toolLabel(tc.name) }}
            </span>
            <UBadge
              size="xs"
              :color="tc.is_error ? 'error' : 'success'"
              variant="subtle"
            >
              {{ tc.is_error ? 'Error' : 'OK' }}
            </UBadge>
          </div>

          <!-- Input -->
          <div
            v-if="Object.keys(tc.input).length > 0"
            class="mb-2"
          >
            <p class="text-[11px] font-medium text-muted mb-1">
              Input
            </p>
            <pre class="text-xs bg-gray-100 dark:bg-gray-800 rounded p-2 overflow-x-auto max-w-full whitespace-pre-wrap wrap-anywhere">{{ JSON.stringify(tc.input, null, 2) }}</pre>
          </div>

          <!-- Result -->
          <div v-if="tc.result">
            <p class="text-[11px] font-medium text-muted mb-1">
              Result
            </p>
            <pre class="text-xs bg-gray-100 dark:bg-gray-800 rounded p-2 overflow-x-auto max-w-full whitespace-pre-wrap wrap-anywhere max-h-40">{{ tc.result }}</pre>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
