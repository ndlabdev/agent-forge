<script setup lang="ts">
import { createOrgSchema, type CreateOrgForm } from '~/validations/org'
import { useCreateOrgMutation } from '~/queries/useOrg'
import { getErrorMessage } from '~/utils/error'

const toast = useToast()
const { mutateAsync, isPending } = useCreateOrgMutation()

const state = reactive<CreateOrgForm>({
  name: '',
  slug: ''
})

function generateSlug() {
  state.slug = state.name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 100)
}

async function onSubmit() {
  try {
    await mutateAsync({ name: state.name, slug: state.slug })
    toast.add({ title: 'Organization created', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to create organization', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div class="max-w-lg mx-auto py-8 sm:py-16">
    <div class="text-center mb-8">
      <div class="flex items-center justify-center size-16 rounded-2xl bg-linear-to-br from-indigo-500 to-purple-600 mx-auto shadow-lg shadow-indigo-500/20">
        <UIcon
          name="i-lucide-building-2"
          class="size-8 text-white"
        />
      </div>
      <h1 class="text-xl sm:text-2xl font-bold mt-5">
        Create your organization
      </h1>
      <p class="text-sm text-muted mt-2 max-w-sm mx-auto">
        Set up a workspace to share agents, manage billing, and collaborate with your team.
      </p>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-8">
      <div class="flex items-center gap-2.5 rounded-lg border border-default bg-default px-3.5 py-3">
        <UIcon
          name="i-lucide-users"
          class="size-4 text-indigo-500 shrink-0"
        />
        <span class="text-xs font-medium">Team collaboration</span>
      </div>
      <div class="flex items-center gap-2.5 rounded-lg border border-default bg-default px-3.5 py-3">
        <UIcon
          name="i-lucide-share-2"
          class="size-4 text-purple-500 shrink-0"
        />
        <span class="text-xs font-medium">Shared agents</span>
      </div>
      <div class="flex items-center gap-2.5 rounded-lg border border-default bg-default px-3.5 py-3">
        <UIcon
          name="i-lucide-credit-card"
          class="size-4 text-emerald-500 shrink-0"
        />
        <span class="text-xs font-medium">Unified billing</span>
      </div>
    </div>

    <div class="rounded-xl border border-default bg-default p-5 sm:p-6">
      <UForm
        :schema="createOrgSchema"
        :state="state"
        class="space-y-5"
        @submit="onSubmit"
      >
        <UFormField
          label="Organization Name"
          name="name"
          required
        >
          <UInput
            v-model="state.name"
            placeholder="My Team"
            icon="i-lucide-building-2"
            class="w-full"
            @blur="!state.slug && generateSlug()"
          />
        </UFormField>

        <UFormField
          label="URL Slug"
          name="slug"
          required
          description="Lowercase letters, numbers, and hyphens only."
        >
          <div class="flex items-center gap-2">
            <UInput
              v-model="state.slug"
              placeholder="my-team"
              icon="i-lucide-link"
              class="w-full"
            />
            <UButton
              icon="i-lucide-wand-2"
              color="neutral"
              variant="outline"
              size="sm"
              :disabled="!state.name"
              @click="generateSlug"
            />
          </div>
        </UFormField>

        <UButton
          type="submit"
          label="Create Organization"
          icon="i-lucide-plus"
          :loading="isPending"
          block
          size="md"
        />
      </UForm>
    </div>
  </div>
</template>
