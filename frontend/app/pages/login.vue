<script setup lang="ts">
import type { FormSubmitEvent, AuthFormField } from '@nuxt/ui'
import { loginSchema, twoFactorBackupSchema, type LoginForm, type TwoFactorBackupForm } from '~/validations/auth'
import { useLoginMutation } from '~/queries/useAuth'
import { useVerify2FAMutation, useVerify2FABackupMutation } from '~/queries/useTwoFactor'

definePageMeta({ layout: 'auth' })

const { mutateAsync: login, isPending: loading } = useLoginMutation()
const { mutateAsync: verify2FA, isPending: verifying } = useVerify2FAMutation()
const { mutateAsync: verify2FABackup, isPending: verifyingBackup } = useVerify2FABackupMutation()
const toast = useToast()
const config = useRuntimeConfig()

// ── State ────────────────────────────────────────────────────
const route = useRoute()
const sessionToken = ref<string | null>(null)
const useBackupCode = ref(false)
const pinValue = ref<number[]>([])
const backupForm = reactive({ backup_code: '' })

const is2FAStep = computed(() => !!sessionToken.value)

// Pick up 2FA session from OAuth callback redirect
onMounted(() => {
  const token = route.query['2fa_session'] as string | undefined
  if (token) sessionToken.value = token
})

// ── Login form ──────────────────────────────────────────────
const providers = [{
  label: 'Google',
  icon: 'i-simple-icons-google',
  onClick: () => { window.location.href = `${config.public.apiBase}/auth/google` }
}, {
  label: 'GitHub',
  icon: 'i-simple-icons-github',
  onClick: () => { window.location.href = `${config.public.apiBase}/auth/github` }
}]

const fields: AuthFormField[] = [{
  name: 'email',
  type: 'text' as const,
  label: 'Email',
  placeholder: 'Enter your email'
}, {
  name: 'password',
  label: 'Password',
  type: 'password' as const,
  placeholder: 'Enter your password'
}]

async function onSubmit(payload: FormSubmitEvent<LoginForm>) {
  try {
    const res = await login({ email: payload.data.email, password: payload.data.password })
    if ('requires_2fa' in res.data) {
      sessionToken.value = res.data.session_token
    } else {
      await navigateTo(safeNext(route.query.next), { replace: true })
    }
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Login failed. Please check your credentials.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

// ── 2FA verification ────────────────────────────────────────
async function onVerifyCode(digits: number[]) {
  try {
    await verify2FA({ session_token: sessionToken.value!, code: digits.join('') })
    await navigateTo(safeNext(route.query.next), { replace: true })
  } catch (err: unknown) {
    pinValue.value = []
    const msg = getErrorMessage(err, 'Invalid code. Please try again.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

async function onVerifyBackup(event: FormSubmitEvent<TwoFactorBackupForm>) {
  try {
    await verify2FABackup({ session_token: sessionToken.value!, backup_code: event.data.backup_code })
    await navigateTo(safeNext(route.query.next), { replace: true })
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Invalid backup code.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

function backToLogin() {
  sessionToken.value = null
  useBackupCode.value = false
  pinValue.value = []
  backupForm.backup_code = ''
}
</script>

<template>
  <!-- 2FA Verification Step -->
  <div
    v-if="is2FAStep"
    class="w-full max-w-sm mx-auto space-y-6"
  >
    <div class="text-center space-y-2">
      <div class="flex justify-center">
        <div class="flex items-center justify-center size-12 rounded-xl bg-primary/10">
          <UIcon
            name="i-lucide-shield-check"
            class="size-6 text-primary"
          />
        </div>
      </div>
      <h1 class="text-xl font-bold">
        Two-Factor Authentication
      </h1>
      <p class="text-sm text-muted">
        {{ useBackupCode ? 'Enter one of your backup codes' : 'Enter the 6-digit code from your authenticator app' }}
      </p>
    </div>

    <!-- TOTP code form -->
    <div
      v-if="!useBackupCode"
      class="space-y-4"
    >
      <div class="flex justify-center">
        <UPinInput
          v-model="pinValue"
          :length="6"
          type="number"
          otp
          placeholder="○"
          size="lg"
          :disabled="verifying"
          @complete="onVerifyCode"
        />
      </div>
      <UButton
        class="w-full"
        :loading="verifying"
        @click="onVerifyCode(pinValue)"
      >
        Verify
      </UButton>
    </div>

    <!-- Backup code form -->
    <UForm
      v-else
      :schema="twoFactorBackupSchema"
      :state="backupForm"
      class="space-y-4"
      @submit="onVerifyBackup"
    >
      <UFormField
        label="Backup Code"
        name="backup_code"
        required
      >
        <UInput
          v-model="backupForm.backup_code"
          placeholder="Enter backup code"
          class="w-full text-center tracking-wider"
          autofocus
        />
      </UFormField>
      <UButton
        type="submit"
        class="w-full"
        :loading="verifyingBackup"
      >
        Verify
      </UButton>
    </UForm>

    <div class="flex items-center justify-between text-sm">
      <UButton
        variant="link"
        color="neutral"
        size="sm"
        @click="useBackupCode = !useBackupCode"
      >
        {{ useBackupCode ? 'Use authenticator app' : 'Use a backup code' }}
      </UButton>
      <UButton
        variant="link"
        color="neutral"
        size="sm"
        @click="backToLogin"
      >
        Back to login
      </UButton>
    </div>
  </div>

  <!-- Normal login form -->
  <UAuthForm
    v-else
    :fields="fields"
    :providers="providers"
    :schema="loginSchema"
    title="Welcome back"
    icon="i-lucide-lock"
    :loading="loading"
    @submit="onSubmit"
  >
    <template #description>
      Don't have an account?
      <ULink
        :to="{ path: '/register', query: route.query.next ? { next: route.query.next } : {} }"
        class="text-primary font-medium"
      >Sign up</ULink>.
    </template>

    <template #password-hint>
      <ULink
        to="/forgot-password"
        class="text-primary font-medium"
        tabindex="-1"
      >
        Forgot password?
      </ULink>
    </template>

    <template #footer>
      By signing in, you agree to our
      <ULink
        to="/terms"
        class="text-primary font-medium"
      >Terms of Service</ULink>.
    </template>
  </UAuthForm>
</template>
