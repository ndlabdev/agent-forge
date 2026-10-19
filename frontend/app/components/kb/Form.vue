<script setup lang="ts">
import type { KBOut } from '~/types/knowledge-base'
import { kbSchema } from '~/validations/knowledge-base'

const props = defineProps<{
  initial?: KBOut | null
  loading?: boolean
  isEdit?: boolean
}>()

const emit = defineEmits<{
  submit: [data: { name: string, description?: string, share_with_org?: boolean }]
}>()

const state = reactive({
  name: '',
  description: '',
  share_with_org: false
})
// Yours by default; its owner and admins may make it the organization's (backend core/org_scope).
const { org, isManager } = useOrgRole()

watch(() => props.initial, (val) => {
  if (val) {
    state.name = val.name
    state.description = val.description ?? ''
  }
}, { immediate: true })

function onSubmit() {
  emit('submit', {
    name: state.name,
    description: state.description || undefined,
    ...(props.isEdit ? {} : { share_with_org: state.share_with_org })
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

    <UFormField
      v-if="!isEdit && isManager && org"
      label="Whose"
      name="share_with_org"
      :description="state.share_with_org
        ? `${org.name}'s: its members use it in its agents; only its owner and admins add or delete documents.`
        : 'Yours: only your own agents use it.'"
    >
      <div class="flex items-center gap-3">
        <USwitch v-model="state.share_with_org" />
        <span class="text-sm">{{ state.share_with_org ? org.name : 'Yours' }}</span>
      </div>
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
