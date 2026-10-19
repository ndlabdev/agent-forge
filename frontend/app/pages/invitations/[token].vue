<script setup lang="ts">
import { useAcceptInvitationMutation, useInvitationByLinkQuery } from '~/queries/useOrg'
import { ROLE_LABELS } from '~/utils/constants'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const toast = useToast()
const token = computed(() => route.params.token as string)

// What the link is for, before accepting: the organization, the role, who invited.
const { data: linkData, isLoading, isError, error } = useInvitationByLinkQuery(token)
const invitation = computed(() => linkData.value?.data ?? null)
const roleLabel = computed(() => invitation.value
  ? ROLE_LABELS[invitation.value.role as keyof typeof ROLE_LABELS] ?? invitation.value.role
  : '')

const { mutateAsync, isPending } = useAcceptInvitationMutation()
const accepted = ref(false)
const errorMsg = ref('')
watch(isError, (failed) => {
  if (failed) errorMsg.value = getErrorMessage(error.value, 'This invitation was not found or has expired.')
})

async function accept() {
  try {
    await mutateAsync(token.value)
    accepted.value = true
    toast.add({ title: 'Invitation accepted!', description: `You are now in ${invitation.value?.org_name}.`, color: 'success' })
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
            You joined {{ invitation?.org_name }} as {{ roleLabel }}. It is now the organization selected.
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
          to="/dashboard"
          label="Go to Dashboard"
          icon="i-lucide-home"
          color="neutral"
          variant="outline"
        />
      </template>

      <!-- Loading -->
      <template v-else-if="isLoading">
        <USkeleton class="h-40 w-full rounded-xl" />
      </template>

      <!-- To another address -->
      <template v-else-if="invitation && !invitation.for_you">
        <div class="flex items-center justify-center size-16 rounded-2xl bg-amber-100 dark:bg-amber-900/30 mx-auto">
          <UIcon
            name="i-lucide-mail-warning"
            class="size-8 text-amber-500"
          />
        </div>
        <div>
          <h1 class="text-xl font-bold">
            This invitation is to another address
          </h1>
          <p class="text-sm text-muted mt-2">
            You were sent a link to join {{ invitation.org_name }}, but it is for another email address than the one
            you are signed in with. Sign in with the address it was sent to, then open the link again.
          </p>
        </div>
      </template>

      <!-- Accept prompt -->
      <template v-else-if="invitation">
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
            <template v-if="invitation.invited_by_name">
              {{ invitation.invited_by_name }} invited you
            </template>
            <template v-else>
              You were invited
            </template>
            to join <span class="font-medium text-default">{{ invitation.org_name }}</span> as {{ roleLabel }}.
          </p>
          <p class="text-xs text-muted mt-2">
            Settings → Organization → Roles says what a {{ roleLabel.toLowerCase() }} may do.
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
