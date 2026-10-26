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
    theme: 'github-dark',
    // The theme's comments (#6a737d) read below AA on its background.
    colorReplacements: { '#6a737d': '#8b949e' }
  })
}

watch(() => [props.code, props.lang], highlight, { immediate: true })
</script>

<template>
  <!-- v-html: output from Shiki (trusted, server-built) -->
  <div
    class="code-block max-w-full rounded-lg overflow-x-auto scrollbar-thin [&_pre]:rounded-lg! [&_pre]:p-4! [&_pre]:my-0! [&_pre]:min-w-max [&_pre]:text-xs! [&_pre]:leading-relaxed! [&_code]:text-xs!"
    v-html="html"
  />
</template>

<style scoped>
.scrollbar-thin {
  scrollbar-width: thin;
  scrollbar-color: rgba(148, 163, 184, 0.4) transparent;
}
.scrollbar-thin::-webkit-scrollbar {
  height: 8px;
}
.scrollbar-thin::-webkit-scrollbar-track {
  background: transparent;
}
.scrollbar-thin::-webkit-scrollbar-thumb {
  background-color: rgba(148, 163, 184, 0.4);
  border-radius: 4px;
}
.scrollbar-thin::-webkit-scrollbar-thumb:hover {
  background-color: rgba(148, 163, 184, 0.7);
}
</style>
