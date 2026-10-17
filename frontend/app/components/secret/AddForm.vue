<script setup lang="ts">
import { parseSites, secretCreateSchema, type SecretCreateForm } from '~/validations/secret'

const props = defineProps<{
  loading: boolean
  /** The organization you have selected — when you may give it secrets (owner, admin). */
  shareWith?: string | null
}>()

const emit = defineEmits<{
  save: [name: string, value: string, description: string, sites: string[], shareWithOrg: boolean]
  cancel: []
}>()

const shareWithOrg = ref(false)

const form = reactive<SecretCreateForm>({
  name: '',
  value: '',
  description: '',
  sites: ''
})

function onSubmit() {
  emit('save', form.name.trim(), form.value.trim(), form.description.trim(), parseSites(form.sites),
    !!props.shareWith && shareWithOrg.value)
  shareWithOrg.value = false
  form.name = ''
  form.value = ''
  form.description = ''
  form.sites = ''
}

function handleCancel() {
  form.name = ''
  form.value = ''
  form.description = ''
  form.sites = ''
  emit('cancel')
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-5 sm:p-6">
    <div class="flex items-center gap-3 mb-5">
      <div class="flex items-center justify-center size-10 rounded-xl bg-violet-100 dark:bg-violet-900/30">
        <UIcon
          name="i-lucide-lock-keyhole"
          class="size-5 text-violet-600 dark:text-violet-400"
        />
      </div>
      <div>
        <p class="text-sm font-semibold">
          Add New Secret
        </p>
        <p class="text-xs text-muted mt-0.5">
          Your secret is encrypted with AES-256-GCM before storage.
        </p>
      </div>
    </div>

    <UForm
      :schema="secretCreateSchema"
      :state="form"
      class="space-y-4"
      @submit="onSubmit"
    >
      <UFormField
        label="Name"
        name="name"
        required
      >
        <UInput
          v-model="form.name"
          placeholder="e.g. SLACK_TOKEN"
          icon="i-lucide-tag"
          class="w-full font-mono"
        />
      </UFormField>

      <UFormField
        label="Value"
        name="value"
        required
      >
        <UInput
          v-model="form.value"
          type="password"
          placeholder="Enter secret value..."
          icon="i-lucide-lock"
          class="w-full"
        />
      </UFormField>

      <UFormField
        label="Description"
        name="description"
      >
        <UInput
          v-model="form.description"
          placeholder="What is this secret used for? (optional)"
          icon="i-lucide-text"
          class="w-full"
        />
      </UFormField>

      <UFormField
        label="Browser sites"
        name="sites"
        help="The Browser Agent can type this secret only on these sites (and their subdomains) — it writes {{NAME}} and never sees the value. Leave empty to keep it out of the browser."
      >
        <UInput
          v-model="form.sites"
          placeholder="e.g. accounts.example.com, shop.example.org"
          icon="i-lucide-app-window"
          class="w-full"
        />
      </UFormField>

      <UFormField
        v-if="shareWith"
        label="Who uses it"
        :help="shareWithOrg
          ? `${shareWith}'s agents use it — not your personal ones. Its owner and admins manage it; members see only its name.`
          : 'Your agents use it. Nobody else sees it.'"
      >
        <UCheckbox
          id="secret-share-with-org"
          v-model="shareWithOrg"
          :label="`Give it to ${shareWith}`"
        />
      </UFormField>

      <div class="flex items-center gap-2 pt-1">
        <UButton
          type="submit"
          label="Save Secret"
          icon="i-lucide-shield-check"
          size="sm"
          :loading="loading"
        />
        <UButton
          label="Cancel"
          variant="ghost"
          color="neutral"
          size="sm"
          @click="handleCancel"
        />
      </div>
    </UForm>
  </div>
</template>
