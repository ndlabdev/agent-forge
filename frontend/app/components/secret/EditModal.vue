<script setup lang="ts">
import { parseSites, secretUpdateSchema, type SecretUpdateForm } from '~/validations/secret'

const props = defineProps<{
  open: boolean
  secretName: string | null
  currentSites?: string[] | null
  loading: boolean
}>()

const emit = defineEmits<{
  'close': []
  'save': [value: string, description: string, sites: string[]]
  'after:leave': []
}>()

const form = reactive<SecretUpdateForm>({
  value: '',
  description: '',
  sites: ''
})

watch(() => props.open, (isOpen) => {
  if (isOpen) {
    form.value = ''
    form.description = ''
    form.sites = (props.currentSites ?? []).join(', ')
  }
})

function onSubmit() {
  emit('save', form.value.trim(), form.description.trim(), parseSites(form.sites))
}
</script>

<template>
  <UModal
    :open="open"
    @close="$emit('close')"
    @after:leave="$emit('after:leave')"
  >
    <template #content>
      <div class="p-6 space-y-4">
        <div class="flex items-center gap-3">
          <div class="flex items-center justify-center size-10 rounded-xl bg-violet-100 dark:bg-violet-900/30">
            <UIcon
              name="i-lucide-pencil"
              class="size-5 text-violet-600 dark:text-violet-400"
            />
          </div>
          <div>
            <h3 class="text-base font-semibold">
              Update Secret
            </h3>
            <p class="text-xs text-muted mt-0.5">
              Secret: <span class="font-mono">{{ secretName }}</span>
            </p>
          </div>
        </div>

        <UForm
          :schema="secretUpdateSchema"
          :state="form"
          class="space-y-4"
          @submit="onSubmit"
        >
          <UFormField
            label="New Value"
            name="value"
            description="Leave empty to keep current value"
          >
            <UInput
              v-model="form.value"
              type="password"
              placeholder="Enter new secret value..."
              icon="i-lucide-lock"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Description"
            name="description"
            description="Leave empty to keep current description"
          >
            <UInput
              v-model="form.description"
              placeholder="Update description..."
              icon="i-lucide-text"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Browser sites"
            name="sites"
            description="Where the Browser Agent may type it (and subdomains). Empty: not in the browser."
          >
            <UInput
              v-model="form.sites"
              placeholder="e.g. accounts.example.com"
              icon="i-lucide-app-window"
              class="w-full"
            />
          </UFormField>

          <div class="flex justify-end gap-2">
            <UButton
              label="Cancel"
              color="neutral"
              variant="outline"
              @click="$emit('close')"
            />
            <UButton
              type="submit"
              label="Update"
              icon="i-lucide-check"
              :loading="loading"
            />
          </div>
        </UForm>
      </div>
    </template>
  </UModal>
</template>
