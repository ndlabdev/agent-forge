<script setup lang="ts">
defineProps<{
  open: boolean
  plainKey: string
  keyName: string
}>()

const emit = defineEmits<{
  close: []
}>()

const copied = ref(false)

async function copyKey(key: string) {
  await navigator.clipboard.writeText(key)
  copied.value = true
  setTimeout(() => { copied.value = false }, 2000)
}
</script>

<template>
  <UModal
    :open="open"
    @update:open="val => { if (!val) emit('close') }"
    @after:enter="copied = false"
  >
    <template #header>
      <div class="flex items-center gap-3">
        <div class="flex items-center justify-center size-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/30">
          <UIcon
            name="i-lucide-check-circle"
            class="size-5 text-emerald-600 dark:text-emerald-400"
          />
        </div>
        <div>
          <h3 class="text-base font-semibold">
            API Key Created
          </h3>
          <p class="text-xs text-muted mt-0.5">
            {{ keyName }}
          </p>
        </div>
      </div>
    </template>

    <template #body>
      <div class="space-y-4">
        <div class="rounded-xl border border-amber-300 dark:border-amber-700 bg-amber-50 dark:bg-amber-950/30 p-3.5">
          <div class="flex items-start gap-2.5">
            <UIcon
              name="i-lucide-triangle-alert"
              class="size-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5"
            />
            <p class="text-xs text-amber-800 dark:text-amber-200 leading-relaxed">
              Copy this key now. You won't be able to see it again. Store it securely — treat it like a password.
            </p>
          </div>
        </div>

        <div class="relative">
          <div class="font-mono text-xs bg-muted/30 border border-default rounded-lg p-3.5 pr-12 break-all select-all">
            {{ plainKey }}
          </div>
          <UButton
            :icon="copied ? 'i-lucide-check' : 'i-lucide-copy'"
            :color="copied ? 'success' : 'neutral'"
            variant="ghost"
            size="xs"
            class="absolute top-2.5 right-2.5"
            @click="copyKey(plainKey)"
          />
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end">
        <UButton
          label="Done"
          @click="emit('close')"
        />
      </div>
    </template>
  </UModal>
</template>
