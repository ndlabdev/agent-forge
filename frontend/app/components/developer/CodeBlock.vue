<script lang="ts">
</script>

<script setup lang="ts">
import { getShikiHighlighter } from '~/composables/useShikiHighlighter'

const LANG_MAP: Record<string, string> = {
  javascript: 'js',
  bash: 'shellscript'
}

const props = defineProps<{
  code: string
  lang?: 'json' | 'bash' | 'python' | 'javascript'
}>()

const html = ref('')
let generation = 0

async function highlight() {
  const gen = ++generation
  const shikiLang = LANG_MAP[props.lang ?? 'json'] ?? props.lang ?? 'json'
  const highlighter = await getShikiHighlighter()
  if (gen !== generation) return

  html.value = highlighter.codeToHtml(props.code, {
    lang: shikiLang,
    theme: 'github-dark'
  })
}

watch(() => [props.code, props.lang], highlight, { immediate: true })
</script>

<template>
  <div
    class="code-block rounded-lg overflow-x-auto [&_pre]:!rounded-lg [&_pre]:!p-4 [&_pre]:!text-xs [&_pre]:!leading-relaxed [&_code]:!text-xs [&_code]:!font-mono"
    v-html="html"
  />
</template>
