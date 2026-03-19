<script setup lang="ts">
defineProps<{
  secret: string
  qrCode: string
}>()

const emit = defineEmits<{ next: [] }>()
</script>

<template>
  <div class="space-y-4">
    <p class="text-sm text-muted">
      Scan this QR code with your authenticator app (Google Authenticator, Authy, 1Password, etc.).
    </p>
    <div class="flex justify-center">
      <img
        :src="`data:image/png;base64,${qrCode}`"
        alt="QR Code"
        class="w-48 h-48 rounded-lg border border-default"
      >
    </div>
    <div class="text-center">
      <p class="text-xs text-muted mb-1">
        Or enter this key manually:
      </p>
      <code class="text-xs font-mono bg-muted/30 px-2 py-1 rounded select-all">
        {{ secret }}
      </code>
    </div>
    <div class="flex justify-end">
      <UButton @click="emit('next')">
        Next
      </UButton>
    </div>
  </div>
</template>
