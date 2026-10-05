<script setup lang="ts">
// A Browser Agent screenshot — run files need the bearer token, so it's
// fetched as a blob (useRunFiles) rather than linked.
const props = defineProps<{ runId: string, file: string, alt?: string }>()

const { objectUrl } = useRunFiles()
const src = ref<string | null>(null)
const failed = ref(false)

watch(() => props.file, async (file) => {
  src.value = null
  failed.value = false
  const cut = file.indexOf('_')
  if (cut < 1) return
  try {
    src.value = await objectUrl(props.runId, { id: file.slice(0, cut), filename: file.slice(cut + 1) } as never)
  } catch {
    failed.value = true
  }
}, { immediate: true })
</script>

<template>
  <img
    v-if="src"
    :src="src"
    :alt="alt || 'Browser screenshot'"
    class="block w-full rounded-md border border-default bg-muted/30"
  >
  <div
    v-else
    class="flex aspect-[16/10] w-full items-center justify-center rounded-md border border-default bg-muted/30 text-xs text-muted"
  >
    {{ failed ? 'Screenshot unavailable' : 'Loading…' }}
  </div>
</template>
