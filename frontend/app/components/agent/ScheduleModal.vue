<script setup lang="ts">
import type { ScheduleOut } from '~/types/schedule'
import { scheduleSchema, type ScheduleForm } from '~/validations/schedule'
import { useCreateScheduleMutation, useUpdateScheduleMutation } from '~/queries/useSchedules'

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

const preset = ref('0 9 * * *')

const form = reactive<ScheduleForm>({
  cron_expression: '0 9 * * *',
  task_description: '',
  timezone: 'UTC'
})

const isEditing = computed(() => !!props.schedule)

// Reset form when opening
watch(() => props.open, (val) => {
  if (val) {
    if (props.schedule) {
      const matchedPreset = CRON_PRESETS.find(p => p.value === props.schedule!.cron_expression)
      preset.value = matchedPreset ? props.schedule!.cron_expression : 'custom'
      form.cron_expression = props.schedule!.cron_expression
      form.task_description = props.schedule!.task_description
      form.timezone = props.schedule!.timezone
    } else {
      preset.value = '0 9 * * *'
      form.cron_expression = '0 9 * * *'
      form.task_description = ''
      form.timezone = 'UTC'
    }
  }
})

// Sync preset → cron_expression
watch(preset, (val) => {
  if (val !== 'custom') {
    form.cron_expression = val
  }
})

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
          class="space-y-4"
          @submit="onSubmit"
        >
          <UFormField
            label="Frequency"
            name="preset"
          >
            <USelect
              v-model="preset"
              :items="CRON_PRESETS"
              value-key="value"
              label-key="label"
              class="w-full"
            />
          </UFormField>

          <UFormField
            v-if="preset === 'custom'"
            label="Cron Expression"
            name="cron_expression"
            required
          >
            <UInput
              v-model="form.cron_expression"
              placeholder="0 9 * * *"
              class="w-full font-mono"
            />
            <template #hint>
              Format: minute hour day-of-month month day-of-week
            </template>
          </UFormField>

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

          <UFormField
            label="Timezone"
            name="timezone"
          >
            <USelect
              v-model="form.timezone"
              :items="TIMEZONE_OPTIONS"
              value-key="value"
              label-key="label"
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
