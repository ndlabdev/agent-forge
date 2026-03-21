<script setup lang="ts">
import { fineTuneJobCreateSchema } from '~/validations/fine-tune'
import type { FineTuneJobCreateForm } from '~/validations/fine-tune'
import type { SelectOption } from '~/types/ui'
import { useCreateFineTuneJobMutation } from '~/queries/useFineTune'

interface Props {
  agentId: string
  open: boolean
  readyDatasetOptions: SelectOption[]
}

const props = defineProps<Props>()

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

const toast = useToast()
const agentId = toRef(props, 'agentId')
const createJob = useCreateFineTuneJobMutation(agentId)

const formState = reactive<FineTuneJobCreateForm>({
  dataset_id: '',
  base_model: FINE_TUNE_DEFAULT_BASE_MODEL,
  epochs: FINE_TUNE_DEFAULT_EPOCHS
})

function resetForm() {
  formState.dataset_id = ''
  formState.base_model = FINE_TUNE_DEFAULT_BASE_MODEL
  formState.epochs = FINE_TUNE_DEFAULT_EPOCHS
}

async function onSubmit() {
  try {
    await createJob.mutateAsync({
      dataset_id: formState.dataset_id,
      base_model: formState.base_model,
      epochs: formState.epochs
    })
    toast.add({ title: 'Fine-tune job started', color: 'success' })
    emit('update:open', false)
    resetForm()
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to start fine-tune job.'), color: 'error' })
  }
}
</script>

<template>
  <UModal
    :open="open"
    @update:open="emit('update:open', $event)"
  >
    <template #content>
      <UForm
        :schema="fineTuneJobCreateSchema"
        :state="formState"
        class="p-6 space-y-4"
        @submit="onSubmit"
      >
        <h3 class="text-lg font-semibold">
          Start Fine-tune Job
        </h3>
        <UAlert
          icon="i-lucide-info"
          color="warning"
          title="Requirements"
          description="Fine-tuning uses your OpenAI API key and may take 30 minutes to several hours. You will be notified when it completes."
        />
        <UFormField
          label="Dataset"
          name="dataset_id"
        >
          <USelectMenu
            v-model="formState.dataset_id"
            :items="readyDatasetOptions"
            value-key="value"
            :placeholder="`Select dataset (min ${FINE_TUNE_MIN_DATASET_RUNS} runs)`"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Base Model"
          name="base_model"
        >
          <USelectMenu
            v-model="formState.base_model"
            :items="FINE_TUNE_BASE_MODELS"
            value-key="value"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Epochs"
          name="epochs"
        >
          <UInput
            v-model.number="formState.epochs"
            type="number"
            :min="FINE_TUNE_MIN_EPOCHS"
            :max="FINE_TUNE_MAX_EPOCHS"
            class="w-full"
          />
        </UFormField>
        <div class="flex justify-end gap-2">
          <UButton
            color="neutral"
            variant="ghost"
            @click="emit('update:open', false)"
          >
            Cancel
          </UButton>
          <UButton
            type="submit"
            :loading="createJob.isPending.value"
          >
            Start Fine-tuning
          </UButton>
        </div>
      </UForm>
    </template>
  </UModal>
</template>
