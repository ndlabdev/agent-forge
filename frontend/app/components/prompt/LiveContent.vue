<script setup lang="ts">
import { promptSegments } from '~/utils/promptLibrary'

/** A prompt's text with its {{variables}} marked (read only). */
const props = defineProps<{
  content: string
  maxHeight?: string
}>()

const segments = computed(() => promptSegments(props.content))
const VARIABLE = 'rounded px-1 py-0.5 bg-violet-100 text-violet-900 dark:bg-violet-900/50 dark:text-violet-100 ring-1 ring-inset ring-violet-300 dark:ring-violet-700'
</script>

<template>
  <!-- eslint-disable vue/max-attributes-per-line, vue/singleline-html-element-content-newline, vue/multiline-html-element-content-newline -->
  <!-- tabindex: the box scrolls, so it must be reachable by keyboard. Each
       segment is on one line: the box keeps whitespace as written. -->
  <div
    class="text-sm font-mono whitespace-pre-wrap wrap-break-word bg-elevated/40 p-3.5 rounded-lg overflow-y-auto leading-relaxed"
    :style="{ maxHeight: maxHeight ?? '24rem' }"
    tabindex="0"
    role="region"
    aria-label="Prompt text"
  ><span v-for="(s, i) in segments" :key="i" :class="s.variable ? VARIABLE : undefined"><span v-if="s.variable" class="sr-only">variable </span>{{ s.text }}</span></div>
</template>
