<script setup lang="ts">
import type { FormSubmitEvent } from '#ui/types'
import type { TwoFactorStep } from '~/types/ui'
import { twoFactorPasswordSchema, type TwoFactorPasswordForm } from '~/validations/auth'
import { useSetup2FAMutation, useConfirm2FAMutation } from '~/queries/useTwoFactor'

const open = defineModel<boolean>('open', { default: false })

const toast = useToast()
const setupMutation = useSetup2FAMutation()
const confirmMutation = useConfirm2FAMutation()

const step = ref<TwoFactorStep>('password')

const passwordForm = reactive({ password: '' })
const pinValue = ref<number[]>([])
const setupData = ref<{ secret: string, qr_code: string } | null>(null)
const backupCodes = ref<string[]>([])

function reset() {
  step.value = 'password'
  passwordForm.password = ''
  pinValue.value = []
  setupData.value = null
  backupCodes.value = []
}

watch(open, (v) => { if (!v) reset() })

async function onPasswordSubmit(event: FormSubmitEvent<TwoFactorPasswordForm>) {
  try {
    const res = await setupMutation.mutateAsync(event.data.password)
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
    pinValue.value = []
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Invalid code. Please try again.'), color: 'error' })
  }
}

const copiedCodes = ref(false)
async function copyBackupCodes() {
  await navigator.clipboard.writeText(backupCodes.value.join('\n'))
  copiedCodes.value = true
  setTimeout(() => { copiedCodes.value = false }, 2000)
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
      <!-- Step 1: Password -->
      <UForm
        v-if="step === 'password'"
        :schema="twoFactorPasswordSchema"
        :state="passwordForm"
        class="space-y-4"
        @submit="onPasswordSubmit"
      >
        <p class="text-sm text-muted">
          Enter your password to begin 2FA setup.
        </p>
        <UFormField
          label="Password"
          name="password"
          required
        >
          <UInput
            v-model="passwordForm.password"
            type="password"
            placeholder="Enter your password"
            class="w-full"
            autofocus
          />
        </UFormField>
        <div class="flex justify-end">
          <UButton
            type="submit"
            :loading="setupMutation.isPending.value"
          >
            Continue
          </UButton>
        </div>
      </UForm>

      <!-- Step 2: Scan QR -->
      <div
        v-else-if="step === 'scan' && setupData"
        class="space-y-4"
      >
        <p class="text-sm text-muted">
          Scan this QR code with your authenticator app (Google Authenticator, Authy, 1Password, etc.).
        </p>
        <div class="flex justify-center">
          <img
            :src="`data:image/png;base64,${setupData.qr_code}`"
            alt="QR Code"
            class="w-48 h-48 rounded-lg border border-default"
          >
        </div>
        <div class="text-center">
          <p class="text-xs text-muted mb-1">
            Or enter this key manually:
          </p>
          <code class="text-xs font-mono bg-muted/30 px-2 py-1 rounded select-all">
            {{ setupData.secret }}
          </code>
        </div>
        <div class="flex justify-end">
          <UButton @click="step = 'verify'">
            Next
          </UButton>
        </div>
      </div>

      <!-- Step 3: Verify code -->
      <div
        v-else-if="step === 'verify'"
        class="space-y-4"
      >
        <p class="text-sm text-muted">
          Enter the 6-digit code from your authenticator app to verify setup.
        </p>
        <div class="flex justify-center">
          <UPinInput
            v-model="pinValue"
            :length="6"
            type="number"
            otp
            placeholder="○"
            size="lg"
            :disabled="confirmMutation.isPending.value"
            @complete="onCodeComplete"
          />
        </div>
        <div class="flex items-center gap-2 justify-between">
          <UButton
            variant="ghost"
            color="neutral"
            size="sm"
            @click="step = 'scan'"
          >
            Back
          </UButton>
          <UButton
            :loading="confirmMutation.isPending.value"
            @click="onCodeComplete(pinValue)"
          >
            Verify & Enable
          </UButton>
        </div>
      </div>

      <!-- Step 4: Backup codes -->
      <div
        v-else-if="step === 'backup'"
        class="space-y-4"
      >
        <div class="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 p-3">
          <p class="text-sm text-amber-800 dark:text-amber-200">
            Save these backup codes in a safe place. Each code can only be used once. You won't be able to see them again.
          </p>
        </div>
        <div class="grid grid-cols-2 gap-2">
          <code
            v-for="code in backupCodes"
            :key="code"
            class="text-sm font-mono text-center bg-muted/30 px-3 py-2 rounded-lg select-all"
          >
            {{ code }}
          </code>
        </div>
        <div class="flex items-center gap-2 justify-between">
          <UButton
            :icon="copiedCodes ? 'i-lucide-check' : 'i-lucide-copy'"
            variant="outline"
            color="neutral"
            size="sm"
            @click="copyBackupCodes"
          >
            {{ copiedCodes ? 'Copied!' : 'Copy codes' }}
          </UButton>
          <UButton @click="open = false">
            Done
          </UButton>
        </div>
      </div>
    </template>
  </UModal>
</template>
