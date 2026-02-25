<script setup lang="ts">
import type { AgentFormData } from '~/components/agent/AgentForm.vue'

definePageMeta({ middleware: 'auth', layout: 'dashboard' })

const { $api } = useApi()
const toast = useToast()
const loading = ref(false)

async function onCreate(data: AgentFormData) {
  loading.value = true
  try {
    await $api('/api/v1/agents', { method: 'POST', body: data })
    toast.add({ title: 'Agent created', color: 'success' })
    await navigateTo('/dashboard/agents')
  } catch (err: unknown) {
    const msg = (err as { data?: { error?: { message?: string } } })?.data?.error?.message
      ?? 'Failed to create agent.'
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="max-w-2xl">
    <AgentAgentForm :loading="loading" @submit="onCreate" />
  </div>
</template>
