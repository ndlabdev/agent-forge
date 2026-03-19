<script setup lang="ts">
defineProps<{ loading: boolean }>()

const emit = defineEmits<{
  complete: [digits: number[]]
  back: []
}>()

const pinValue = ref<number[]>([])

function onComplete(digits: number[]) {
  emit('complete', digits)
}

function reset() {
  pinValue.value = []
}

defineExpose({ reset })
</script>

<template>
  <div class="space-y-4">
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
        :disabled="loading"
        @complete="onComplete"
      />
    </div>
    <div class="flex items-center gap-2 justify-between">
      <UButton
        variant="ghost"
        color="neutral"
        size="sm"
        @click="emit('back')"
      >
        Back
      </UButton>
      <UButton
        :loading="loading"
        @click="onComplete(pinValue)"
      >
        Verify & Enable
      </UButton>
    </div>
  </div>
</template>
