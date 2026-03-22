<script setup lang="ts">
import type { ScheduleOut } from '~/types/schedule'
import type { FrequencyType, FriendlySchedule } from '~/utils/cron'
import { scheduleSchema, type ScheduleForm } from '~/validations/schedule'
import { useCreateScheduleMutation, useUpdateScheduleMutation } from '~/queries/useSchedules'
import {
  FREQUENCY_OPTIONS,
  DAY_LABELS,
  HOUR_OPTIONS,
  MINUTE_OPTIONS,
  DAY_OF_MONTH_OPTIONS,
  defaultSchedule,
  toCron,
  fromCron,
  cronToLabel
} from '~/utils/cron'

const props = defineProps<{
  open: boolean
  agentId: string
  schedule?: ScheduleOut | null
}>()

const emit = defineEmits<{
  close: []
  saved: []
}>()

const toast = useToast()

const createMutation = useCreateScheduleMutation(() => props.agentId)
const updateMutation = useUpdateScheduleMutation(() => props.agentId)

// Friendly schedule state
const friendly = reactive<FriendlySchedule>(defaultSchedule())

const form = reactive<ScheduleForm>({
  cron_expression: '0 9 * * *',
  task_description: '',
  timezone: 'UTC'
})

const isEditing = computed(() => !!props.schedule)

// Sync friendly schedule → cron expression
watch(() => friendly, () => {
  form.cron_expression = toCron(friendly)
}, { deep: true })

// Human-readable preview derived from the cron expression
const schedulePreview = computed(() => cronToLabel(form.cron_expression))

// Reset form when opening
watch(() => props.open, (val) => {
  if (val) {
    if (props.schedule) {
      const parsed = fromCron(props.schedule.cron_expression)
      if (parsed) {
        Object.assign(friendly, parsed)
      } else {
        // Cron too complex for friendly UI — use daily default
        Object.assign(friendly, defaultSchedule())
      }
      form.cron_expression = props.schedule.cron_expression
      form.task_description = props.schedule.task_description
      form.timezone = props.schedule.timezone
    } else {
      Object.assign(friendly, defaultSchedule())
      form.cron_expression = toCron(friendly)
      form.task_description = ''
      form.timezone = 'UTC'
    }
  }
})

function setFrequency(val: FrequencyType) {
  friendly.frequency = val
}

function toggleDay(day: number) {
  const idx = friendly.daysOfWeek.indexOf(day)
  if (idx >= 0) {
    friendly.daysOfWeek.splice(idx, 1)
  } else {
    friendly.daysOfWeek.push(day)
  }
}

const isPending = computed(() =>
  createMutation.isPending.value || updateMutation.isPending.value
)

async function onSubmit() {
  const data = {
    cron_expression: form.cron_expression.trim(),
    task_description: form.task_description.trim(),
    timezone: form.timezone
  }

  try {
    if (isEditing.value && props.schedule) {
      await updateMutation.mutateAsync({
        scheduleId: props.schedule.id,
        data
      })
      toast.add({ title: 'Schedule updated', color: 'success' })
    } else {
      await createMutation.mutateAsync(data)
      toast.add({ title: 'Schedule created', color: 'success' })
    }
    emit('saved')
    emit('close')
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to save schedule.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UModal
    :open="open"
    @close="emit('close')"
  >
    <template #content>
      <UCard>
        <template #header>
          <div class="flex items-center gap-2">
            <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-primary-50 dark:bg-primary-950">
              <UIcon
                name="i-lucide-clock"
                class="w-4 h-4 text-primary"
              />
            </div>
            <h3 class="text-base font-semibold">
              {{ isEditing ? 'Edit Schedule' : 'New Schedule' }}
            </h3>
          </div>
        </template>

        <UForm
          :schema="scheduleSchema"
          :state="form"
          class="space-y-5"
          @submit="onSubmit"
        >
          <!-- Frequency type selector -->
          <div>
            <label class="block text-sm font-medium mb-2">Frequency</label>
            <div class="grid grid-cols-4 gap-1.5">
              <button
                v-for="opt in FREQUENCY_OPTIONS"
                :key="opt.value"
                type="button"
                class="flex flex-col items-center gap-1 rounded-lg border px-2 py-2.5 text-xs font-medium transition-all cursor-pointer"
                :class="friendly.frequency === opt.value
                  ? 'border-primary bg-primary-50 dark:bg-primary-950 text-primary'
                  : 'border-gray-200 dark:border-gray-700 text-muted hover:border-gray-300 dark:hover:border-gray-600'"
                @click="setFrequency(opt.value)"
              >
                <UIcon
                  :name="opt.icon"
                  class="w-4 h-4"
                />
                {{ opt.label }}
              </button>
            </div>
          </div>

          <!-- Time configuration -->
          <div class="rounded-lg border border-gray-200 dark:border-gray-700 p-4 space-y-4">
            <!-- Hourly: minute picker -->
            <div
              v-if="friendly.frequency === 'hourly'"
              class="flex items-center gap-3"
            >
              <span class="text-sm text-muted whitespace-nowrap">Run at minute</span>
              <USelect
                :model-value="friendly.minute"
                :items="MINUTE_OPTIONS"
                value-key="value"
                label-key="label"
                class="w-24"
                @update:model-value="friendly.minute = Number($event)"
              />
              <span class="text-sm text-muted">of every hour</span>
            </div>

            <!-- Daily / Weekly / Monthly: time picker -->
            <div
              v-if="friendly.frequency !== 'hourly'"
              class="flex items-center gap-3 flex-wrap"
            >
              <span class="text-sm text-muted whitespace-nowrap">Run at</span>
              <USelect
                :model-value="friendly.hour"
                :items="HOUR_OPTIONS"
                value-key="value"
                label-key="label"
                class="w-28"
                @update:model-value="friendly.hour = Number($event)"
              />
              <span class="text-sm text-muted">:</span>
              <USelect
                :model-value="friendly.minute"
                :items="MINUTE_OPTIONS"
                value-key="value"
                label-key="label"
                class="w-24"
                @update:model-value="friendly.minute = Number($event)"
              />
            </div>

            <!-- Weekly: day selector -->
            <div v-if="friendly.frequency === 'weekly'">
              <label class="block text-sm text-muted mb-2">Repeat on</label>
              <div class="flex gap-1.5">
                <button
                  v-for="(label, idx) in DAY_LABELS"
                  :key="idx"
                  type="button"
                  class="flex items-center justify-center w-10 h-10 rounded-full text-xs font-medium transition-all cursor-pointer"
                  :class="friendly.daysOfWeek.includes(idx)
                    ? 'bg-primary text-white'
                    : 'bg-gray-100 dark:bg-gray-800 text-muted hover:bg-gray-200 dark:hover:bg-gray-700'"
                  @click="toggleDay(idx)"
                >
                  {{ label.slice(0, 2) }}
                </button>
              </div>
            </div>

            <!-- Monthly: day of month -->
            <div
              v-if="friendly.frequency === 'monthly'"
              class="flex items-center gap-3"
            >
              <span class="text-sm text-muted whitespace-nowrap">On day</span>
              <USelect
                :model-value="friendly.dayOfMonth"
                :items="DAY_OF_MONTH_OPTIONS"
                value-key="value"
                label-key="label"
                class="w-24"
                @update:model-value="friendly.dayOfMonth = Number($event)"
              />
              <span class="text-sm text-muted">of every month</span>
            </div>

            <!-- Schedule preview -->
            <div class="flex items-center gap-2 rounded-md bg-gray-50 dark:bg-gray-800/50 px-3 py-2">
              <UIcon
                name="i-lucide-info"
                class="w-3.5 h-3.5 text-muted shrink-0"
              />
              <span class="text-xs text-muted">{{ schedulePreview }}</span>
            </div>
          </div>

          <!-- Task description -->
          <UFormField
            label="Task"
            name="task_description"
            required
          >
            <UTextarea
              v-model="form.task_description"
              placeholder="Describe the task the agent should perform..."
              :rows="4"
              class="w-full"
            />
          </UFormField>

          <!-- Timezone -->
          <UFormField
            label="Timezone"
            name="timezone"
          >
            <USelectMenu
              v-model="form.timezone"
              :items="TIMEZONE_OPTIONS"
              value-key="value"
              label-key="label"
              searchable
              class="w-full"
            />
          </UFormField>

          <div class="flex justify-end gap-3 pt-2">
            <UButton
              color="neutral"
              variant="outline"
              @click="emit('close')"
            >
              Cancel
            </UButton>
            <UButton
              type="submit"
              icon="i-lucide-save"
              :loading="isPending"
            >
              {{ isEditing ? 'Update' : 'Create' }}
            </UButton>
          </div>
        </UForm>
      </UCard>
    </template>
  </UModal>
</template>
