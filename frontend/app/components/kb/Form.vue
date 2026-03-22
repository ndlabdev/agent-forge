<script setup lang="ts">
import type { KBOut } from '~/types/knowledge-base'
import { kbSchema } from '~/validations/knowledge-base'

const props = defineProps<{
  initial?: KBOut | null
  loading?: boolean
  isEdit?: boolean
}>()

const emit = defineEmits<{
  submit: [data: { name: string, description?: string }]
}>()

const state = reactive({
  name: '',
  description: ''
})

watch(() => props.initial, (val) => {
  if (val) {
    state.name = val.name
    state.description = val.description ?? ''
  }
}, { immediate: true })

function onSubmit() {
  emit('submit', {
    name: state.name,
    description: state.description || undefined
  })
}
</script>

<template>
  <UForm
    :schema="kbSchema"
    :state="state"
    class="space-y-5"
    @submit="onSubmit"
  >
    <UFormField
      label="Name"
      name="name"
      required
    >
      <UInput
        v-model="state.name"
        placeholder="My Knowledge Base"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Description"
      name="description"
    >
      <UTextarea
        v-model="state.description"
        placeholder="What kind of documents does this knowledge base contain?"
        :rows="3"
        class="w-full"
      />
    </UFormField>

    <div class="flex gap-3 pt-2">
      <UButton
        type="submit"
        :loading="loading"
        :icon="isEdit ? 'i-lucide-save' : 'i-lucide-plus'"
      >
        {{ isEdit ? 'Save Changes' : 'Create Knowledge Base' }}
      </UButton>
    </div>
  </UForm>
</template>
