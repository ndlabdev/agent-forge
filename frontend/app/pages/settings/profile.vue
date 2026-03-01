<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { profileSchema, type ProfileForm } from '~/validations/user'
import { useUserQuery, useUpdateProfileMutation } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const { data: userData, isLoading } = useUserQuery()
const { mutate: updateProfile, isPending } = useUpdateProfileMutation()
const toast = useToast()

const user = computed(() => userData.value?.data)

const form = reactive<ProfileForm>({
  name: ''
})

watch(user, (u) => {
  if (u) form.name = u.name ?? ''
}, { immediate: true })

function onSubmit(event: FormSubmitEvent<ProfileForm>) {
  updateProfile({ name: event.data.name || null }, {
    onSuccess: () => {
      toast.add({ title: 'Profile updated', color: 'success' })
    },
    onError: () => {
      toast.add({ title: 'Failed to update profile', color: 'error' })
    }
  })
}
</script>

<template>
  <UDashboardPanel id="settings-profile">
    <template #header>
      <UDashboardNavbar title="Edit Profile">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-xl">
        <div
          v-if="isLoading"
          class="space-y-4"
        >
          <USkeleton class="h-10 rounded-lg" />
          <USkeleton class="h-10 rounded-lg" />
        </div>

        <UForm
          v-else
          :schema="profileSchema"
          :state="form"
          class="space-y-5"
          @submit="onSubmit"
        >
          <UFormField
            label="Email"
            name="email"
          >
            <UInput
              :model-value="user?.email"
              disabled
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Display Name"
            name="name"
          >
            <UInput
              v-model="form.name"
              placeholder="Your name"
              class="w-full"
            />
          </UFormField>

          <div class="flex justify-end gap-3 pt-2">
            <UButton
              color="neutral"
              variant="outline"
              to="/settings"
            >
              Cancel
            </UButton>
            <UButton
              type="submit"
              :loading="isPending"
            >
              Save Changes
            </UButton>
          </div>
        </UForm>
      </div>
    </template>
  </UDashboardPanel>
</template>
