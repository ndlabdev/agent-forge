<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { profileSchema, type ProfileForm } from '~/validations/user'
import {
  useUserQuery,
  useUpdateProfileMutation,
  useUploadAvatarMutation,
  useRemoveAvatarMutation
} from '~/queries/useUser'

const AVATAR_TYPES = ['image/png', 'image/jpeg', 'image/webp']
const AVATAR_MAX_BYTES = 2 * 1024 * 1024

const open = defineModel<boolean>('open', { default: false })

const { data: userData } = useUserQuery()
const { mutate: updateProfile, isPending } = useUpdateProfileMutation()
const { mutateAsync: uploadAvatar, isPending: isUploading } = useUploadAvatarMutation()
const { mutateAsync: removeAvatar, isPending: isRemoving } = useRemoveAvatarMutation()
const toast = useToast()

const user = computed(() => userData.value?.data)
const resolveAvatar = useAvatarUrl()
const avatarSrc = computed(() => resolveAvatar(user.value?.avatar_url))

const fileInput = ref<HTMLInputElement | null>(null)
const form = reactive<ProfileForm>({ name: '', public_name: '' })

watch(open, (val) => {
  if (val && user.value) {
    form.name = user.value.name ?? ''
    form.public_name = user.value.public_name ?? ''
  }
})

function pickFile() {
  fileInput.value?.click()
}

async function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = '' // allow re-selecting the same file later
  if (!file) return

  if (!AVATAR_TYPES.includes(file.type)) {
    toast.add({ title: 'Unsupported image', description: 'Use a PNG, JPEG, or WebP file.', color: 'error' })
    return
  }
  if (file.size > AVATAR_MAX_BYTES) {
    toast.add({ title: 'Image too large', description: 'Maximum avatar size is 2MB.', color: 'error' })
    return
  }

  try {
    await uploadAvatar(file)
    toast.add({ title: 'Avatar updated', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to upload avatar', description: getErrorMessage(err), color: 'error' })
  }
}

async function onRemoveAvatar() {
  try {
    await removeAvatar()
    toast.add({ title: 'Avatar removed', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to remove avatar', description: getErrorMessage(err), color: 'error' })
  }
}

function onSubmit(event: FormSubmitEvent<ProfileForm>) {
  updateProfile({ name: event.data.name || null, public_name: event.data.public_name }, {
    onSuccess: () => {
      toast.add({ title: 'Profile updated', color: 'success' })
      open.value = false
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Failed to update profile', description: getErrorMessage(err, ''), color: 'error' })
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
      <div class="space-y-5">
        <!-- Avatar -->
        <div class="flex items-center gap-4">
          <UAvatar
            :src="avatarSrc"
            :alt="user?.name ?? 'U'"
            size="2xl"
            :ui="{ root: 'ring-2 ring-default' }"
          />
          <div class="space-y-2">
            <div class="flex items-center gap-2">
              <UButton
                label="Change photo"
                color="neutral"
                variant="outline"
                size="xs"
                icon="i-lucide-upload"
                :loading="isUploading"
                @click="pickFile"
              />
              <UButton
                v-if="user?.avatar_url"
                label="Remove"
                color="neutral"
                variant="ghost"
                size="xs"
                :loading="isRemoving"
                @click="onRemoveAvatar"
              />
            </div>
            <p class="text-xs text-muted">
              PNG, JPEG or WebP. Max 2MB.
            </p>
          </div>
          <input
            ref="fileInput"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            class="hidden"
            @change="onFileChange"
          >
        </div>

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

          <UFormField
            label="Public name"
            name="public_name"
            :description="`How you show on things you publish to the Gallery and on your reviews. Left empty: “${user?.shown_as && !user?.public_name ? user.shown_as : 'First name and last initial'}”.`"
          >
            <UInput
              v-model="form.public_name"
              placeholder="e.g. Mai T."
              :maxlength="60"
              class="w-full"
            />
          </UFormField>
        </UForm>
      </div>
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
