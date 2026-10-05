<script setup lang="ts">
// Artifacts shown with an answer: those of one run, read from the run's own
// list or (in a chat) from the session's list shared by every message.
const props = defineProps<{ runId: string, sessionId?: string | null }>()

const { data } = useArtifactsQuery(computed(() =>
  props.sessionId ? { sessionId: props.sessionId } : { runId: props.runId }))
// In a chat an artifact stays with the answer that first showed it (later
// versions update it in place); a run page shows every artifact the run touched.
const items = computed(() => (data.value?.data ?? []).filter(a => !props.sessionId || a.run_id === props.runId))
</script>

<template>
  <div
    v-if="items.length"
    class="space-y-3"
  >
    <ArtifactCard
      v-for="a in items"
      :key="a.root_id"
      :artifact="a"
    />
  </div>
</template>
