<script setup lang="ts">
import type { FormSubmitEvent } from '@nuxt/ui'
import { profileSchema, type ProfileForm } from '~/validations/user'
import { useRemoveAvatarMutation, useUpdateProfileMutation, useUploadAvatarMutation, useUserQuery } from '~/queries/useUser'
import { getTier, OAUTH_PROVIDER_LABELS } from '~/utils/constants'
import { getErrorMessage } from '~/utils/error'

// docs/SETTINGS_PLAN.md: edited in place (no pop-up); the plan and credits
// are on Plan & credits, how you sign in on Security.
const AVATAR_TYPES = ['image/png', 'image/jpeg', 'image/webp']
const AVATAR_MAX_BYTES = 2 * 1024 * 1024

const toast = useToast()
const { data: userData, isLoading } = useUserQuery()
const user = computed(() => userData.value?.data)
const update = useUpdateProfileMutation()
const upload = useUploadAvatarMutation()
const removeAvatar = useRemoveAvatarMutation()
const resolveAvatar = useAvatarUrl()
const avatarSrc = computed(() => resolveAvatar(user.value?.avatar_url))
const tier = computed(() => getTier(user.value?.tier ?? 'free'))

const form = reactive<ProfileForm>({ name: '', public_name: '' })
watch(user, (u) => {
  if (u) {
    form.name = u.name ?? ''
    form.public_name = u.public_name ?? ''
  }
}, { immediate: true })
const dirty = computed(() => !!user.value
  && (form.name.trim() !== (user.value.name ?? '') || form.public_name.trim() !== (user.value.public_name ?? '')))

async function onSubmit(event: FormSubmitEvent<ProfileForm>) {
  try {
    await update.mutateAsync({ name: event.data.name || null, public_name: event.data.public_name })
    toast.add({ title: 'Profile saved', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t save', description: getErrorMessage(err, ''), color: 'error' })
  }
}
function reset() {
  form.name = user.value?.name ?? ''
  form.public_name = user.value?.public_name ?? ''
}

const fileInput = ref<HTMLInputElement | null>(null)
async function onFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!AVATAR_TYPES.includes(file.type)) {
    toast.add({ title: 'Use a PNG, JPEG or WebP image', color: 'error' })
    return
  }
  if (file.size > AVATAR_MAX_BYTES) {
    toast.add({ title: 'That image is over 2 MB', color: 'error' })
    return
  }
  try {
    await upload.mutateAsync(file)
    toast.add({ title: 'Photo updated', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t upload the photo', description: getErrorMessage(err, ''), color: 'error' })
  }
}
async function onRemove() {
  try {
    await removeAvatar.mutateAsync()
    toast.add({ title: 'Photo removed', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t remove the photo', description: getErrorMessage(err, ''), color: 'error' })
  }
}

const signIn = computed(() => {
  const u = user.value
  if (!u) return ''
  const ways = [...(u.has_password ? ['Email and password'] : []), ...(u.oauth_providers ?? []).map(p => OAUTH_PROVIDER_LABELS[p] ?? p)]
  return ways.join(', ') || 'Email and password'
})
const joined = computed(() => user.value
  ? new Date(user.value.created_at).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
  : '')
</script>

<template>
  <div>
    <SettingsPageHeader
      title="Profile"
      description="Your name and photo, here and on what you publish."
    />

    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton class="h-20 rounded-xl" />
      <USkeleton class="h-48 rounded-xl" />
    </div>

    <div
      v-else-if="user"
      class="space-y-6 max-w-2xl"
    >
      <section
        aria-label="Photo"
        class="flex items-center gap-4"
      >
        <UAvatar
          :src="avatarSrc"
          :alt="user.name ?? user.email"
          size="3xl"
          :ui="{ root: 'ring-2 ring-default' }"
        />
        <div class="space-y-1.5">
          <div class="flex flex-wrap gap-2">
            <UButton
              icon="i-lucide-upload"
              color="neutral"
              variant="outline"
              size="sm"
              label="Change photo"
              :loading="upload.isPending.value"
              @click="fileInput?.click()"
            />
            <UButton
              v-if="user.avatar_url"
              color="neutral"
              variant="ghost"
              size="sm"
              label="Remove"
              :loading="removeAvatar.isPending.value"
              @click="onRemove"
            />
          </div>
          <p class="text-xs text-toned">
            PNG, JPEG or WebP, up to 2 MB.
          </p>
        </div>
        <input
          ref="fileInput"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          class="hidden"
          aria-label="Choose a photo"
          @change="onFile"
        >
      </section>

      <UForm
        :schema="profileSchema"
        :state="form"
        class="rounded-xl border border-default p-5 space-y-4"
        data-testid="profile-form"
        @submit="onSubmit"
      >
        <UFormField
          label="Name"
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
          :description="`How you show on what you publish to the Gallery and on your reviews. Left empty: “${user.shown_as && !user.public_name ? user.shown_as : 'first name and last initial'}”.`"
        >
          <UInput
            v-model="form.public_name"
            placeholder="e.g. Mai T."
            :maxlength="60"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Email"
          name="email"
          description="The address you sign in with and get emails at."
        >
          <UInput
            :model-value="user.email"
            disabled
            class="w-full"
          />
        </UFormField>
        <div class="flex justify-end gap-2">
          <UButton
            v-if="dirty"
            color="neutral"
            variant="ghost"
            label="Undo changes"
            @click="reset"
          />
          <UButton
            type="submit"
            label="Save"
            :disabled="!dirty"
            :loading="update.isPending.value"
          />
        </div>
      </UForm>

      <dl class="rounded-xl border border-default divide-y divide-default text-sm">
        <div class="flex items-center justify-between gap-4 px-5 py-3">
          <dt class="text-toned">
            Plan
          </dt>
          <dd>
            <NuxtLink
              to="/settings/billing"
              class="underline underline-offset-2"
            >{{ tier.label }}</NuxtLink>
          </dd>
        </div>
        <div class="flex items-center justify-between gap-4 px-5 py-3">
          <dt class="text-toned">
            You sign in with
          </dt>
          <dd class="text-right">
            {{ signIn }}
            <span
              v-if="!user.is_verified"
              class="ms-2 text-warning font-medium"
            >· email not verified</span>
          </dd>
        </div>
        <div class="flex items-center justify-between gap-4 px-5 py-3">
          <dt class="text-toned">
            Joined
          </dt>
          <dd>{{ joined }}</dd>
        </div>
      </dl>
    </div>
  </div>
</template>
