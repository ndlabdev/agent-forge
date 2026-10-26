<script setup lang="ts">
const { text } = defineProps<{
  text: string
}>()

const { copy, copied } = useClipboard()
</script>

<template>
  <button
    type="button"
    :aria-label="copied ? 'Copied' : 'Copy'"
    class="flex items-center justify-center size-7 rounded-md transition-colors"
    :class="copied ? 'text-emerald-400' : 'text-gray-300 hover:text-white'"
    :title="copied ? 'Copied!' : 'Copy'"
    @click="copy(text)"
  >
    <UIcon
      :name="copied ? 'i-lucide-check' : 'i-lucide-copy'"
      class="size-3.5"
    />
  </button>
</template>
