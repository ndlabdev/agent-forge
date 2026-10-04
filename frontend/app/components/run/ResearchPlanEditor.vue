<script setup lang="ts">
import type { ResearchAnswer, ResearchPlan, ResearchPlanResponse } from '~/types/run'

const props = defineProps<{
  draft: ResearchPlanResponse
  starting?: boolean
  replanning?: boolean
}>()

const emit = defineEmits<{
  start: [plan: ResearchPlan, answers: ResearchAnswer[]]
  replan: [answers: ResearchAnswer[]]
  discard: []
}>()

// Local, editable copy — the draft stays as the planner returned it.
const plan = ref<ResearchPlan>(structuredClone(toRaw(props.draft.plan)))
const answers = ref<string[]>((props.draft.plan.clarifications ?? []).map(() => ''))
const newQuery = ref<string[]>(plan.value.subquestions.map(() => ''))

watch(() => props.draft, (d) => {
  plan.value = structuredClone(toRaw(d.plan))
  answers.value = (d.plan.clarifications ?? []).map(() => '')
  newQuery.value = plan.value.subquestions.map(() => '')
})

const limits = computed(() => props.draft.limits)
const canAddSub = computed(() => plan.value.subquestions.length < limits.value.max_subquestions)
const answered = computed<ResearchAnswer[]>(() =>
  (plan.value.clarifications ?? [])
    .map((c, i) => ({ question: c.question, answer: (answers.value[i] ?? '').trim() }))
    .filter(a => a.answer)
)
const valid = computed(() =>
  plan.value.objective.trim().length > 0
  && plan.value.subquestions.length > 0
  && plan.value.subquestions.every(s => s.question.trim().length > 0)
)

function addSub() {
  if (!canAddSub.value) return
  plan.value.subquestions.push({ question: '', queries: [] })
  newQuery.value.push('')
}

function removeSub(i: number) {
  plan.value.subquestions.splice(i, 1)
  newQuery.value.splice(i, 1)
}

function addQuery(i: number) {
  const q = (newQuery.value[i] ?? '').trim()
  const sub = plan.value.subquestions[i]
  if (!q || !sub || sub.queries.length >= limits.value.queries_per_subquestion || sub.queries.includes(q)) return
  sub.queries.push(q)
  newQuery.value[i] = ''
}

function removeQuery(i: number, qi: number) {
  plan.value.subquestions[i]?.queries.splice(qi, 1)
}

function onStart() {
  if (!valid.value) return
  const cleaned: ResearchPlan = {
    ...plan.value,
    title: plan.value.title.trim(),
    objective: plan.value.objective.trim(),
    subquestions: plan.value.subquestions.map(s => ({ question: s.question.trim(), queries: s.queries }))
  }
  emit('start', cleaned, answered.value)
}
</script>

<template>
  <div class="mt-3 rounded-lg border border-teal-300 dark:border-teal-800 bg-white dark:bg-gray-900">
    <div class="flex items-center gap-2 px-4 py-3 border-b border-default">
      <UIcon
        name="i-lucide-list-checks"
        class="size-4 text-teal-600 dark:text-teal-400"
      />
      <h3 class="text-sm font-semibold">
        Review the research plan
      </h3>
      <span class="ml-auto text-xs text-muted">
        Edit anything, then start — nothing runs or is charged until you do.
      </span>
    </div>

    <div class="p-4 space-y-4">
      <!-- Clarifying questions -->
      <div
        v-if="plan.clarifications?.length"
        class="rounded-lg bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-900/50 p-3 space-y-3"
      >
        <p class="text-xs font-semibold text-amber-800 dark:text-amber-300 flex items-center gap-1.5">
          <UIcon
            name="i-lucide-circle-help"
            class="size-3.5"
          />
          A few questions — answer the ones that matter (optional)
        </p>
        <div
          v-for="(c, i) in plan.clarifications"
          :key="i"
          class="space-y-1"
        >
          <p class="text-sm">
            {{ c.question }}
          </p>
          <UInput
            v-model="answers[i]"
            size="sm"
            class="w-full"
            :placeholder="c.assumption ? `If left blank: ${c.assumption}` : 'Your answer'"
          />
        </div>
        <div class="flex justify-end">
          <UButton
            size="xs"
            variant="soft"
            color="warning"
            icon="i-lucide-refresh-cw"
            :disabled="!answered.length"
            :loading="replanning"
            @click="emit('replan', answered)"
          >
            Update plan with my answers
          </UButton>
        </div>
      </div>

      <UFormField label="Report title">
        <UInput
          v-model="plan.title"
          class="w-full"
          :maxlength="200"
        />
      </UFormField>
      <UFormField label="What the report must answer">
        <UTextarea
          v-model="plan.objective"
          class="w-full"
          :rows="2"
          :maxlength="1000"
        />
      </UFormField>

      <!-- Sub-questions -->
      <div class="space-y-2">
        <div class="flex items-center justify-between">
          <p class="text-sm font-medium">
            Sub-questions
            <span class="text-xs text-muted font-normal">({{ plan.subquestions.length }}/{{ limits.max_subquestions }})</span>
          </p>
          <UButton
            size="xs"
            variant="ghost"
            icon="i-lucide-plus"
            :disabled="!canAddSub"
            @click="addSub"
          >
            Add
          </UButton>
        </div>

        <div
          v-for="(sub, i) in plan.subquestions"
          :key="i"
          class="rounded-lg border border-default p-3 space-y-2"
        >
          <div class="flex items-start gap-2">
            <span class="text-xs font-mono text-muted mt-2 shrink-0">{{ i + 1 }}.</span>
            <UInput
              v-model="sub.question"
              class="flex-1"
              size="sm"
              :maxlength="500"
              placeholder="Sub-question"
            />
            <UButton
              size="xs"
              variant="ghost"
              color="error"
              icon="i-lucide-x"
              :disabled="plan.subquestions.length <= 1"
              aria-label="Remove sub-question"
              @click="removeSub(i)"
            />
          </div>
          <div class="flex flex-wrap items-center gap-1.5 pl-5">
            <span
              v-for="(q, qi) in sub.queries"
              :key="qi"
              class="inline-flex items-center gap-1 rounded-md bg-gray-100 dark:bg-gray-800 px-2 py-0.5 text-xs"
            >
              <UIcon
                name="i-lucide-search"
                class="size-3 text-muted"
              />
              {{ q }}
              <button
                type="button"
                class="text-muted hover:text-error"
                :aria-label="`Remove query ${q}`"
                @click="removeQuery(i, qi)"
              >
                <UIcon
                  name="i-lucide-x"
                  class="size-3"
                />
              </button>
            </span>
            <UInput
              v-if="sub.queries.length < limits.queries_per_subquestion"
              v-model="newQuery[i]"
              size="xs"
              class="w-48"
              :maxlength="200"
              placeholder="Add search query ↵"
              @keydown.enter.prevent="addQuery(i)"
            />
            <span
              v-if="!sub.queries.length"
              class="text-[11px] text-muted"
            >no query — the sub-question itself is searched</span>
          </div>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2 pt-1">
        <UButton
          icon="i-lucide-telescope"
          :loading="starting"
          :disabled="!valid || replanning"
          @click="onStart"
        >
          Start research
          <template v-if="draft.credits != null">
            · {{ draft.credits }} credits
          </template>
        </UButton>
        <UButton
          variant="ghost"
          color="neutral"
          :disabled="starting"
          @click="emit('discard')"
        >
          Discard
        </UButton>
        <span
          v-if="answered.length && !replanning"
          class="text-xs text-muted"
        >
          Your answers are applied even without updating the plan.
        </span>
      </div>
    </div>
  </div>
</template>
