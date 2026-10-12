<script setup lang="ts">
import type { WorkflowStepDef } from '~/types/workflow'
import { VALUE_LESS_OPERATORS } from '~/utils/constants'

defineProps<{
  steps: WorkflowStepDef[]
  currentStep?: number
  status?: string
}>()
</script>

<template>
  <div class="space-y-0">
    <div
      v-for="(step, idx) in steps"
      :key="step.step_number"
      class="relative pl-7"
      :class="idx < steps.length - 1 ? 'pb-4' : ''"
    >
      <!-- Vertical line -->
      <span
        v-if="idx < steps.length - 1"
        class="absolute left-2.25 top-5 bottom-0 w-px bg-gray-200 dark:bg-gray-700"
      />

      <!-- Dot -->
      <span
        class="absolute left-0 top-1 flex items-center justify-center w-4.75 h-4.75 rounded-full ring-2"
        :class="[
          step.step_type === 'condition'
            ? (currentStep != null && step.step_number <= currentStep
              ? 'bg-amber-500 ring-amber-200 dark:ring-amber-900'
              : 'bg-white dark:bg-gray-900 ring-amber-300 dark:ring-amber-700')
            : (currentStep != null && step.step_number <= currentStep
              ? (step.step_number < currentStep
                ? 'bg-green-500 ring-green-200 dark:ring-green-900'
                : (status === 'running'
                  ? 'bg-blue-500 ring-blue-200 dark:ring-blue-900 animate-pulse'
                  : (status === 'waiting_approval'
                    ? 'bg-orange-500 ring-orange-200 dark:ring-orange-900'
                    : 'bg-green-500 ring-green-200 dark:ring-green-900')))
              : 'bg-white dark:bg-gray-900 ring-gray-200 dark:ring-gray-700')
        ]"
      >
        <!-- Condition icon -->
        <UIcon
          v-if="step.step_type === 'condition'"
          name="i-lucide-git-branch"
          class="w-3 h-3"
          :class="currentStep != null && step.step_number <= currentStep ? 'text-white' : 'text-amber-500 dark:text-amber-400'"
        />
        <!-- Agent step icons -->
        <template v-else>
          <span
            v-if="currentStep == null || step.step_number > currentStep"
            class="w-2 h-2 rounded-full bg-gray-300 dark:bg-gray-600"
          />
          <UIcon
            v-else-if="step.step_number < currentStep"
            name="i-lucide-check"
            class="w-3 h-3 text-white"
          />
          <UIcon
            v-else
            name="i-lucide-loader-circle"
            class="w-3 h-3 text-white animate-spin"
          />
        </template>
      </span>

      <!-- Step content -->
      <div class="min-h-4.75 flex items-start gap-2">
        <div class="flex-1 min-w-0">
          <!-- Approval step -->
          <template v-if="step.step_type === 'approval' && step.approval">
            <div class="flex items-center gap-2">
              <span class="text-sm font-medium">
                Step {{ step.step_number }} — Approval
              </span>
              <UBadge
                size="xs"
                color="success"
                variant="subtle"
              >
                Waits for you
              </UBadge>
            </div>
            <p class="text-xs text-muted mt-0.5 line-clamp-2">
              {{ step.approval.message_template }}
            </p>
            <p class="text-xs text-muted mt-0.5">
              If rejected → {{ step.approval.on_reject_step ? `Step ${step.approval.on_reject_step}` : 'the workflow stops' }}
            </p>
          </template>

          <!-- Agent step -->
          <template v-else-if="step.step_type !== 'condition'">
            <span class="text-sm font-medium">
              Step {{ step.step_number }}{{ step.step_type === 'parallel'
                ? ` — ${step.branches?.length ?? 0}× parallel`
                : (step.agent_name ? ` — ${step.agent_name}` : '') }}
            </span>
            <p class="text-xs text-muted mt-0.5 line-clamp-2">
              {{ step.task_template }}
            </p>
            <div class="flex items-center gap-2 mt-1">
              <UBadge
                v-if="step.on_error === 'skip'"
                size="xs"
                color="warning"
                variant="subtle"
              >
                Skip on error
              </UBadge>
            </div>
          </template>

          <!-- Condition step -->
          <template v-else-if="step.condition">
            <div class="flex items-center gap-2">
              <span class="text-sm font-medium">
                Step {{ step.step_number }} — Condition
              </span>
              <UBadge
                size="xs"
                color="warning"
                variant="subtle"
              >
                If/Else
              </UBadge>
            </div>
            <p class="text-xs text-muted mt-0.5">
              If source
              <strong>{{ getOperatorLabel(step.condition.operator) }}</strong>
              <template v-if="!VALUE_LESS_OPERATORS.has(step.condition.operator)">
                "{{ step.condition.value }}"
              </template>
              → Step {{ step.condition.then_step }},
              else → Step {{ step.condition.else_step }}
            </p>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>
