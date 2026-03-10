<script setup lang="ts">
import { useAcceptInvitationMutation } from '~/queries/useOrg'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const toast = useToast()
const token = computed(() => route.params.token as string)

const { mutateAsync, isPending } = useAcceptInvitationMutation()
const accepted = ref(false)
const errorMsg = ref('')

async function accept() {
  try {
    await mutateAsync(token.value)
    accepted.value = true
    toast.add({ title: 'Invitation accepted!', description: 'You are now a member of the organization.', color: 'success' })
  } catch (err: unknown) {
    errorMsg.value = getErrorMessage(err)
    toast.add({ title: 'Failed to accept invitation', description: errorMsg.value, color: 'error' })
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center p-4">
    <div class="w-full max-w-md rounded-xl border border-default bg-default p-8 text-center space-y-6">
      <!-- Success -->
      <template v-if="accepted">
        <div class="flex items-center justify-center size-16 rounded-2xl bg-emerald-100 dark:bg-emerald-900/30 mx-auto">
          <UIcon
            name="i-lucide-check-circle"
            class="size-8 text-emerald-500"
          />
        </div>
        <div>
          <h1 class="text-xl font-bold">
            Welcome to the team!
          </h1>
          <p class="text-sm text-muted mt-2">
            You have successfully joined the organization.
          </p>
        </div>
        <UButton
          to="/settings/organization"
          label="Go to Organization"
          icon="i-lucide-building-2"
        />
      </template>

      <!-- Error -->
      <template v-else-if="errorMsg">
        <div class="flex items-center justify-center size-16 rounded-2xl bg-red-100 dark:bg-red-900/30 mx-auto">
          <UIcon
            name="i-lucide-x-circle"
            class="size-8 text-red-500"
          />
        </div>
        <div>
          <h1 class="text-xl font-bold">
            Invitation Failed
          </h1>
          <p class="text-sm text-muted mt-2">
            {{ errorMsg }}
          </p>
        </div>
        <UButton
          to="/"
          label="Go to Dashboard"
          icon="i-lucide-home"
          color="neutral"
          variant="outline"
        />
      </template>

      <!-- Accept prompt -->
      <template v-else>
        <div class="flex items-center justify-center size-16 rounded-2xl bg-primary-100 dark:bg-primary-900/30 mx-auto">
          <UIcon
            name="i-lucide-mail-open"
            class="size-8 text-primary"
          />
        </div>
        <div>
          <h1 class="text-xl font-bold">
            Organization Invitation
          </h1>
          <p class="text-sm text-muted mt-2">
            You've been invited to join an organization. Click below to accept.
          </p>
        </div>
        <UButton
          label="Accept Invitation"
          icon="i-lucide-check"
          :loading="isPending"
          @click="accept"
        />
      </template>
    </div>
  </div>
</template>
