<script setup lang="ts">
import type { TwoFactorStep } from '~/types/ui'
import type { TwoFactorPasswordForm } from '~/validations/auth'
import { useSetup2FAMutation, useConfirm2FAMutation } from '~/queries/useTwoFactor'

const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const setupMutation = useSetup2FAMutation()
const confirmMutation = useConfirm2FAMutation()

const step = ref<TwoFactorStep>('password')
const setupData = ref<{ secret: string, qr_code: string } | null>(null)
const backupCodes = ref<string[]>([])
const verifyStepRef = ref<{ reset: () => void } | null>(null)

function reset() {
  step.value = 'password'
  setupData.value = null
  backupCodes.value = []
}

watch(open, (v) => {
  if (!v) reset()
})

async function onPasswordSubmit(data: TwoFactorPasswordForm) {
  try {
    const res = await setupMutation.mutateAsync(data.password)
    setupData.value = { secret: res.data.secret, qr_code: res.data.qr_code }
    step.value = 'scan'
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to start 2FA setup.'), color: 'error' })
  }
}

async function onCodeComplete(digits: number[]) {
  try {
    const res = await confirmMutation.mutateAsync(digits.join(''))
    backupCodes.value = res.data.backup_codes
    step.value = 'backup'
    toast.add({ title: 'Two-factor authentication enabled', color: 'success' })
  } catch (err: unknown) {
    verifyStepRef.value?.reset()
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Invalid code. Please try again.'), color: 'error' })
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    :ui="{ content: 'sm:max-w-md' }"
  >
    <template #header>
      <div class="flex items-center gap-2">
        <UIcon
          name="i-lucide-shield-check"
          class="size-5 text-primary"
        />
        <h3 class="text-base font-semibold">
          {{ step === 'backup' ? 'Backup Codes' : 'Set Up Two-Factor Authentication' }}
        </h3>
      </div>
    </template>

    <template #body>
      <SettingsTwoFactorPasswordStep
        v-if="step === 'password'"
        :loading="setupMutation.isPending.value"
        @submit="onPasswordSubmit"
      />

      <SettingsTwoFactorScanStep
        v-else-if="step === 'scan' && setupData"
        :secret="setupData.secret"
        :qr-code="setupData.qr_code"
        @next="step = 'verify'"
      />

      <SettingsTwoFactorVerifyStep
        v-else-if="step === 'verify'"
        ref="verifyStepRef"
        :loading="confirmMutation.isPending.value"
        @complete="onCodeComplete"
        @back="step = 'scan'"
      />

      <SettingsTwoFactorBackupStep
        v-else-if="step === 'backup'"
        :codes="backupCodes"
        @done="open = false"
      />
    </template>
  </UModal>
</template>
