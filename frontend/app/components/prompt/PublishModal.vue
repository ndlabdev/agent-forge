<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { usePublishPromptMutation } from '~/queries/usePromptTemplates'
import { promptPublishSchema, type PromptPublishForm } from '~/validations/prompt'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{
  templateId: string
  templateName: string
}>()

const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{ published: [slug: string] }>()

const toast = useToast()
const publish = usePublishPromptMutation()

// Schema treats null as "auto-generate"; form starts with empty string and
// we normalise it at submit time.
const form = reactive<{ slug: string | null }>({ slug: null })

watch(open, (v) => {
  if (v) form.slug = null
})

async function onSubmit(_event: FormSubmitEvent<PromptPublishForm>) {
  try {
    const res = await publish.mutateAsync({
      id: props.templateId,
      slug: form.slug || null
    })
    emit('published', res.data.slug || '')
    open.value = false
  } catch (err: unknown) {
    toast.add({
      title: 'Publish failed',
      description: getErrorMessage(err, 'Could not publish prompt.'),
      color: 'error'
    })
  }
}
</script>

<template>
  <UModal v-model:open="open" title="Publish to marketplace" :ui="{ content: 'sm:max-w-md' }">
    <template #body>
      <UForm
        :schema="promptPublishSchema"
        :state="form"
        :validate-on="['blur', 'change']"
        class="space-y-4"
        @submit="onSubmit"
      >
        <UAlert
          color="warning"
          variant="subtle"
          icon="i-lucide-globe"
          :title="`Publishing makes “${templateName}” discoverable to anyone in the marketplace`"
        />

        <UFormField
          label="Custom slug"
          name="slug"
          hint="Optional"
          help="Lowercase letters, digits, and dashes. Auto-generated if blank."
        >
          <UInput
            :model-value="form.slug ?? ''"
            placeholder="my-research-assistant"
            icon="i-lucide-link"
            class="w-full font-mono"
            @update:model-value="(v: string | number) => form.slug = String(v) || null"
          />
        </UFormField>

        <p class="text-xs text-muted">
          By publishing you confirm the content contains no secrets or sensitive data.
        </p>

        <div class="flex justify-end gap-2 pt-3 border-t border-default">
          <UButton
            label="Cancel"
            variant="ghost"
            color="neutral"
            @click="open = false"
          />
          <UButton
            type="submit"
            label="Publish"
            icon="i-lucide-globe"
            :loading="publish.isPending.value"
          />
        </div>
      </UForm>
    </template>
  </UModal>
</template>
