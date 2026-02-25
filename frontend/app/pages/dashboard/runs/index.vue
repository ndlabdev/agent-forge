<script setup lang="ts">
import type { RunOut } from '~/types/api'

definePageMeta({ middleware: 'auth', layout: 'dashboard' })

const { $api } = useApi()
const route = useRoute()

const agentFilter = ref((route.query.agent_id as string) ?? '')
const runs = ref<RunOut[]>([])
const nextCursor = ref<string | null>(null)
const loadingMore = ref(false)

async function fetchRuns(cursor?: string) {
  const params = new URLSearchParams({ limit: '20' })
  if (agentFilter.value) params.set('agent_id', agentFilter.value)
  if (cursor) params.set('cursor', cursor)

  const res = await $api<{ data: RunOut[]; meta: { next_cursor: string | null } }>(
    `/api/v1/runs?${params}`
  )
  return res
}

const { pending } = await useAsyncData('runs-list', async () => {
  const res = await fetchRuns()
  runs.value = res.data
  nextCursor.value = res.meta.next_cursor
})

async function loadMore() {
  if (!nextCursor.value) return
  loadingMore.value = true
  try {
    const res = await fetchRuns(nextCursor.value)
    runs.value.push(...res.data)
    nextCursor.value = res.meta.next_cursor
  } finally {
    loadingMore.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between">
      <p class="text-sm text-muted">{{ runs.length }} run{{ runs.length !== 1 ? 's' : '' }}</p>
    </div>

    <div v-if="pending" class="space-y-3">
      <USkeleton v-for="i in 5" :key="i" class="h-20 rounded-lg" />
    </div>

    <div v-else-if="runs.length === 0" class="flex flex-col items-center justify-center py-16 text-center">
      <UIcon name="i-lucide-play-circle" class="w-12 h-12 text-muted mb-3" />
      <h3 class="text-base font-medium">No runs yet</h3>
      <p class="text-sm text-muted mt-1">Run an agent to see results here.</p>
      <UButton to="/dashboard/agents" icon="i-lucide-bot" class="mt-4" color="neutral" variant="outline">
        Go to Agents
      </UButton>
    </div>

    <div v-else class="space-y-3">
      <RunRunCard v-for="run in runs" :key="run.id" :run="run" />
    </div>

    <div v-if="nextCursor" class="flex justify-center pt-2">
      <UButton color="neutral" variant="outline" :loading="loadingMore" @click="loadMore">
        Load more
      </UButton>
    </div>
  </div>
</template>
