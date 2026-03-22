<script setup lang="ts">
const { text } = defineProps<{
  text: string
}>()

const { copy, copied } = useClipboard()
</script>

<template>
  <button
    class="flex items-center justify-center size-7 rounded-md transition-colors"
    :class="copied ? 'text-emerald-400' : 'text-gray-500 hover:text-gray-300'"
    :title="copied ? 'Copied!' : 'Copy'"
    @click="copy(text)"
  >
    <UIcon
      :name="copied ? 'i-lucide-check' : 'i-lucide-copy'"
      class="size-3.5"
    />
  </button>
</template>
