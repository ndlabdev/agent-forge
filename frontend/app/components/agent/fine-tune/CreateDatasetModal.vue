<script setup lang="ts">
import { datasetCreateSchema } from '~/validations/fine-tune'
import type { DatasetCreateForm } from '~/validations/fine-tune'
import { useCreateDatasetMutation } from '~/queries/useFineTune'

interface Props {
  agentId: string
  open: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

const toast = useToast()
const agentId = toRef(props, 'agentId')
const createDataset = useCreateDatasetMutation(agentId)

const formState = reactive<DatasetCreateForm>({
  name: ''
})

function resetForm() {
  formState.name = ''
}

async function onSubmit() {
  try {
    await createDataset.mutateAsync({ name: formState.name })
    toast.add({ title: 'Dataset created', color: 'success' })
    emit('update:open', false)
    resetForm()
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to create dataset.'), color: 'error' })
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
        :schema="datasetCreateSchema"
        :state="formState"
        class="p-6 space-y-4"
        @submit="onSubmit"
      >
        <h3 class="text-lg font-semibold">
          Create Dataset
        </h3>
        <UFormField
          label="Name"
          name="name"
        >
          <UInput
            v-model="formState.name"
            placeholder="e.g. Best customer support runs"
            autofocus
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
            :loading="createDataset.isPending.value"
          >
            Create
          </UButton>
        </div>
      </UForm>
    </template>
  </UModal>
</template>
