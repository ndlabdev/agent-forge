<script setup lang="ts">
import type { ScheduleOut, SchedulePreview } from '~/types/schedule'
import type { FrequencyType, FriendlySchedule } from '~/utils/cron'
import { scheduleSchema, type ScheduleForm } from '~/validations/schedule'
import { useCreateScheduleMutation, useUpdateScheduleMutation, useSchedulePreviewMutation } from '~/queries/useSchedules'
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
const previewMutation = useSchedulePreviewMutation(() => props.agentId)

// A new schedule starts in the viewer's own time zone.
const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
const timezoneItems = computed(() => TIMEZONE_OPTIONS.some(o => o.value === form.timezone)
  ? TIMEZONE_OPTIONS
  : [{ label: form.timezone, value: form.timezone }, ...TIMEZONE_OPTIONS])

// 'custom': any cron the simple choices can't express — kept as it is.
const mode = ref<FrequencyType | 'custom'>('daily')
const friendly = reactive<FriendlySchedule>(defaultSchedule())
const form = reactive<ScheduleForm & { name: string }>({
  cron_expression: '0 9 * * *',
  task_description: '',
  timezone: browserTz,
  name: ''
})
// Where the result goes besides the run page.
const DELIVERY = [
  { label: 'In the app only', value: 'in_app' },
  { label: 'Email me every result', value: 'email:always' },
  { label: 'Email me when a run fails', value: 'email:failure' }
]
const delivery = ref('in_app')
const isEditing = computed(() => !!props.schedule)

watch(() => friendly, () => {
  if (mode.value !== 'custom') form.cron_expression = toCron(friendly)
}, { deep: true })

watch(() => props.open, (val) => {
  if (!val) return
  if (props.schedule) {
    const parsed = fromCron(props.schedule.cron_expression)
    mode.value = parsed ? parsed.frequency : 'custom'
    Object.assign(friendly, parsed ?? defaultSchedule())
    form.cron_expression = props.schedule.cron_expression
    form.task_description = props.schedule.task_description
    form.timezone = props.schedule.timezone
    form.name = props.schedule.name ?? ''
    delivery.value = props.schedule.deliver === 'email' ? `email:${props.schedule.deliver_on ?? 'always'}` : 'in_app'
  } else {
    mode.value = 'daily'
    Object.assign(friendly, defaultSchedule())
    form.cron_expression = toCron(friendly)
    form.task_description = ''
    form.timezone = browserTz
    form.name = ''
    delivery.value = 'in_app'
  }
})

function setMode(val: FrequencyType | 'custom') {
  mode.value = val
  if (val === 'custom') return
  friendly.frequency = val
  form.cron_expression = toCron(friendly)
}

function toggleDay(day: number) {
  const idx = friendly.daysOfWeek.indexOf(day)
  if (idx >= 0) friendly.daysOfWeek.splice(idx, 1)
  else friendly.daysOfWeek.push(day)
}
const noDays = computed(() => mode.value === 'weekly' && friendly.daysOfWeek.length === 0)

// What it would do: the next three times, checked by the server as on save.
const preview = ref<SchedulePreview | null>(null)
const previewError = ref<string | null>(null)
let asked = 0
let timer: ReturnType<typeof setTimeout> | undefined
watch(() => [props.open, form.cron_expression, form.timezone, form.task_description] as const, ([open]) => {
  clearTimeout(timer)
  if (!open || noDays.value) return
  timer = setTimeout(async () => {
    const mine = ++asked
    try {
      const res = await previewMutation.mutateAsync({
        cron_expression: form.cron_expression.trim(),
        timezone: form.timezone,
        task_description: form.task_description,
        ...(props.schedule ? { schedule_id: props.schedule.id } : {})
      })
      if (mine !== asked) return
      preview.value = res.data
      previewError.value = null
    } catch (err: unknown) {
      if (mine !== asked) return
      preview.value = null
      previewError.value = getErrorMessage(err, 'Not a schedule that can run')
    }
  }, 400)
}, { immediate: true })
onBeforeUnmount(() => clearTimeout(timer))

function when(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    timeZone: form.timezone, weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'
  })
}

const isPending = computed(() => createMutation.isPending.value || updateMutation.isPending.value)
const canSave = computed(() => !noDays.value && !previewError.value && !!form.task_description.trim())

async function onSubmit() {
  if (!canSave.value) return
  const data = {
    cron_expression: form.cron_expression.trim(),
    task_description: form.task_description.trim(),
    timezone: form.timezone,
    name: form.name.trim() || null,
    deliver: delivery.value === 'in_app' ? 'in_app' as const : 'email' as const,
    deliver_on: delivery.value === 'email:failure' ? 'failure' as const : 'always' as const
  }
  try {
    if (isEditing.value && props.schedule) {
      await updateMutation.mutateAsync({ scheduleId: props.schedule.id, data })
      toast.add({ title: 'Schedule updated', color: 'success' })
    } else {
      await createMutation.mutateAsync(data)
      toast.add({ title: 'Schedule created', color: 'success' })
    }
    emit('saved')
    emit('close')
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to save schedule.'), color: 'error' })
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
            <div class="flex items-center justify-center w-8 h-8 rounded-lg bg-primary/10">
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
          <UFormField
            label="Name"
            name="name"
            hint="Optional"
          >
            <UInput
              v-model="form.name"
              placeholder="e.g. Morning briefing"
              maxlength="100"
              class="w-full"
              data-testid="schedule-name"
            />
          </UFormField>

          <div>
            <label class="block text-sm font-medium mb-2">Frequency</label>
            <div class="grid grid-cols-5 gap-1.5">
              <button
                v-for="opt in [...FREQUENCY_OPTIONS, { label: 'Custom', value: 'custom' as const, icon: 'i-lucide-code' }]"
                :key="opt.value"
                type="button"
                class="flex flex-col items-center gap-1 rounded-lg border px-2 py-2.5 text-xs font-medium transition-all cursor-pointer"
                :class="mode === opt.value
                  ? 'border-primary bg-primary/10 text-primary'
                  : 'border-default text-muted hover:border-accented'"
                :data-testid="`schedule-mode-${opt.value}`"
                @click="setMode(opt.value)"
              >
                <UIcon
                  :name="opt.icon"
                  class="w-4 h-4"
                />
                {{ opt.label }}
              </button>
            </div>
          </div>

          <div class="rounded-lg border border-default p-4 space-y-4">
            <UFormField
              v-if="mode === 'custom'"
              name="cron_expression"
              help="Cron: minute hour day-of-month month day-of-week. At least 5 minutes between runs."
            >
              <UInput
                v-model="form.cron_expression"
                placeholder="*/30 9-17 * * 1-5"
                class="w-full font-mono"
                data-testid="schedule-cron"
              />
            </UFormField>

            <div
              v-if="mode === 'hourly'"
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

            <div
              v-if="mode === 'daily' || mode === 'weekly' || mode === 'monthly'"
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

            <div v-if="mode === 'weekly'">
              <label class="block text-sm text-muted mb-2">Repeat on</label>
              <div class="flex gap-1.5 flex-wrap">
                <button
                  v-for="(label, idx) in DAY_LABELS"
                  :key="idx"
                  type="button"
                  class="flex items-center justify-center w-10 h-10 rounded-full text-xs font-medium transition-all cursor-pointer"
                  :class="friendly.daysOfWeek.includes(idx)
                    ? 'bg-primary text-inverted'
                    : 'bg-elevated text-muted hover:bg-accented'"
                  @click="toggleDay(idx)"
                >
                  {{ label.slice(0, 2) }}
                </button>
              </div>
              <p
                v-if="noDays"
                class="text-xs text-error mt-2"
              >
                Pick at least one day.
              </p>
            </div>

            <div
              v-if="mode === 'monthly'"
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
              <span class="text-sm text-muted">of every month (skipped in months without it)</span>
            </div>

            <!-- What it would do -->
            <div
              class="rounded-md bg-elevated/50 px-3 py-2 text-xs space-y-1"
              data-testid="schedule-preview"
            >
              <p class="text-muted">
                {{ cronToLabel(form.cron_expression) }}
              </p>
              <p
                v-if="previewError"
                class="text-error"
              >
                {{ previewError }}
              </p>
              <p
                v-else-if="preview"
                class="text-default"
              >
                Next: {{ preview.next_runs.map(r => when(r.local)).join(' · ') }}
              </p>
            </div>
          </div>

          <UFormField
            label="Task"
            name="task_description"
            required
            help="Use {{date}}, {{time}}, {{weekday}} or {{last_run_date}} (the last successful run) — filled in when it runs, in the schedule's time zone."
          >
            <UTextarea
              v-model="form.task_description"
              placeholder="Describe the task the agent should perform..."
              :rows="4"
              class="w-full"
            />
          </UFormField>
          <p
            v-if="preview && preview.task && preview.task !== form.task_description"
            class="-mt-3 rounded-md bg-elevated/50 px-3 py-2 text-xs text-muted whitespace-pre-wrap"
            data-testid="schedule-task-preview"
          >
            <span class="font-medium text-default">Next run gets:</span> {{ preview.task }}
          </p>

          <UFormField
            label="Send the result"
            name="deliver"
            help="Emails go to you only, at most 100 a day. Results are always on the run page."
          >
            <USelect
              v-model="delivery"
              :items="DELIVERY"
              value-key="value"
              class="w-full"
              data-testid="schedule-deliver"
            />
          </UFormField>

          <UFormField
            label="Timezone"
            name="timezone"
          >
            <USelectMenu
              v-model="form.timezone"
              :items="timezoneItems"
              value-key="value"
              label-key="label"
              searchable
              class="w-full"
              data-testid="schedule-timezone"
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
              :disabled="!canSave"
            >
              {{ isEditing ? 'Update' : 'Create' }}
            </UButton>
          </div>
        </UForm>
      </UCard>
    </template>
  </UModal>
</template>
