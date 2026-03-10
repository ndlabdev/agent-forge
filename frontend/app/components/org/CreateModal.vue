<script setup lang="ts">
import { createOrgSchema, type CreateOrgForm } from '~/validations/org'
import { useCreateOrgMutation } from '~/queries/useOrg'
import { getErrorMessage } from '~/utils/error'

const open = defineModel<boolean>('open', { default: false })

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

function resetForm() {
  state.name = ''
  state.slug = ''
}

async function onSubmit() {
  try {
    await mutateAsync({ name: state.name, slug: state.slug })
    toast.add({ title: 'Organization created', color: 'success' })
    resetForm()
    open.value = false
  } catch (err: unknown) {
    toast.add({ title: 'Failed to create organization', description: getErrorMessage(err), color: 'error' })
  }
}

watch(open, (val) => {
  if (!val) resetForm()
})
</script>

<template>
  <UModal v-model:open="open">
    <template #content>
      <div class="p-6 space-y-5">
        <!-- Header -->
        <div class="flex items-center gap-3">
          <div class="flex items-center justify-center size-10 rounded-xl bg-linear-to-br from-indigo-500 to-purple-600 shadow-lg shadow-indigo-500/20">
            <UIcon
              name="i-lucide-building-2"
              class="size-5 text-white"
            />
          </div>
          <div>
            <h3 class="text-base font-semibold">
              Create Organization
            </h3>
            <p class="text-sm text-muted mt-0.5">
              Set up a workspace for your team
            </p>
          </div>
        </div>

        <!-- Form -->
        <UForm
          :schema="createOrgSchema"
          :state="state"
          class="space-y-4"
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

          <div class="flex justify-end gap-2 pt-1">
            <UButton
              label="Cancel"
              color="neutral"
              variant="outline"
              @click="open = false"
            />
            <UButton
              type="submit"
              label="Create Organization"
              icon="i-lucide-plus"
              :loading="isPending"
            />
          </div>
        </UForm>
      </div>
    </template>
  </UModal>
</template>
