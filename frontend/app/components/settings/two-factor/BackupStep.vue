<script setup lang="ts">
const props = defineProps<{ codes: string[] }>()
const emit = defineEmits<{ done: [] }>()

const copiedCodes = ref(false)

async function copyBackupCodes() {
  await navigator.clipboard.writeText(props.codes.join('\n'))
  copiedCodes.value = true
  setTimeout(() => {
    copiedCodes.value = false
  }, 2000)
}
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 p-3">
      <p class="text-sm text-amber-800 dark:text-amber-200">
        Save these backup codes in a safe place. Each code can only be used once. You won't be able to see them again.
      </p>
    </div>
    <div class="grid grid-cols-2 gap-2">
      <code
        v-for="code in codes"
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
      <UButton @click="emit('done')">
        Done
      </UButton>
    </div>
  </div>
</template>
