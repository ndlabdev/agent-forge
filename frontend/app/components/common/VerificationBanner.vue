<script setup lang="ts">
import { useUserQuery } from '~/queries/useUser'
import { useResendVerificationMutation } from '~/queries/useAuth'

const { data: userData } = useUserQuery()
const { mutate: resendVerification, isPending } = useResendVerificationMutation()
const toast = useToast()
const dismissed = ref(false)

const showBanner = computed(() =>
  !dismissed.value && userData.value?.data && !userData.value.data.is_verified
)

function resend() {
  resendVerification(undefined, {
    onSuccess: () => {
      toast.add({ title: 'Verification email sent', description: 'Check your inbox for the verification link.', color: 'success' })
    },
    onError: (err: unknown) => {
      toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to send verification email'), color: 'error' })
    }
  })
}
</script>

<template>
  <div
    v-if="showBanner"
    class="flex items-center justify-between gap-3 px-4 py-2.5 bg-amber-50 dark:bg-amber-950/30 border-b border-amber-200 dark:border-amber-800/50 text-sm"
  >
    <div class="flex items-center gap-2 min-w-0">
      <UIcon
        name="i-lucide-mail-warning"
        class="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0"
      />
      <span class="text-amber-800 dark:text-amber-200 truncate">
        Please verify your email address.
      </span>
      <UButton
        size="xs"
        variant="link"
        :loading="isPending"
        class="text-amber-700 dark:text-amber-300 shrink-0"
        @click="resend"
      >
        Resend email
      </UButton>
    </div>
    <UButton
      size="xs"
      variant="ghost"
      color="neutral"
      icon="i-lucide-x"
      class="shrink-0"
      aria-label="Dismiss"
      @click="dismissed = true"
    />
  </div>
</template>
