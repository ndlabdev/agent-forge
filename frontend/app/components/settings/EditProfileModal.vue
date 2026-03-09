<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { profileSchema, type ProfileForm } from '~/validations/user'
import { useUserQuery, useUpdateProfileMutation } from '~/queries/useUser'

const open = defineModel<boolean>('open', { default: false })

const { data: userData } = useUserQuery()
const { mutate: updateProfile, isPending } = useUpdateProfileMutation()
const toast = useToast()

const user = computed(() => userData.value?.data)

const form = reactive<ProfileForm>({ name: '' })

watch(open, (val) => {
  if (val && user.value) {
    form.name = user.value.name ?? ''
  }
})

function onSubmit(event: FormSubmitEvent<ProfileForm>) {
  updateProfile({ name: event.data.name || null }, {
    onSuccess: () => {
      toast.add({ title: 'Profile updated', color: 'success' })
      open.value = false
    },
    onError: () => {
      toast.add({ title: 'Failed to update profile', color: 'error' })
    }
  })
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="Edit Profile"
    :ui="{ footer: 'justify-end' }"
  >
    <template #body>
      <UForm
        id="profile-form"
        :schema="profileSchema"
        :state="form"
        class="space-y-4"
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
      </UForm>
    </template>

    <template #footer>
      <UButton
        label="Cancel"
        color="neutral"
        variant="outline"
        @click="open = false"
      />
      <UButton
        type="submit"
        form="profile-form"
        label="Save"
        :loading="isPending"
      />
    </template>
  </UModal>
</template>
