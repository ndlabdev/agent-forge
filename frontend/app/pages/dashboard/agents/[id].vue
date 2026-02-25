<script setup lang="ts">
import type { AgentOut, RunOut } from '~/types/api'
import type { AgentFormData } from '~/components/agent/AgentForm.vue'

definePageMeta({ middleware: 'auth', layout: 'dashboard' })

const route = useRoute()
const { $api } = useApi()
const toast = useToast()

const agentId = route.params.id as string

const { data: agentRes, error } = await useAsyncData(`agent-${agentId}`, () =>
  $api<{ data: AgentOut }>(`/api/v1/agents/${agentId}`)
)

if (error.value) {
  await navigateTo('/dashboard/agents')
}

const agent = computed(() => agentRes.value?.data)

// Edit form
const saveLoading = ref(false)

async function onSave(data: AgentFormData) {
  saveLoading.value = true
  try {
    const res = await $api<{ data: AgentOut }>(`/api/v1/agents/${agentId}`, {
      method: 'PUT',
      body: data
    })
    if (agentRes.value) agentRes.value.data = res.data
    toast.add({ title: 'Agent saved', color: 'success' })
  } catch (err: unknown) {
    const msg = (err as { data?: { error?: { message?: string } } })?.data?.error?.message
      ?? 'Failed to save agent.'
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    saveLoading.value = false
  }
}

// Run task
const task = ref('')
const runLoading = ref(false)

async function onRun() {
  if (!task.value.trim()) return
  runLoading.value = true
  try {
    const res = await $api<{ data: RunOut }>(`/api/v1/agents/${agentId}/run`, {
      method: 'POST',
      body: { task: task.value.trim() }
    })
    await navigateTo(`/dashboard/runs/${res.data.id}`)
  } catch (err: unknown) {
    const msg = (err as { data?: { error?: { message?: string } } })?.data?.error?.message
      ?? 'Failed to start run.'
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    runLoading.value = false
  }
}
</script>

<template>
  <div class="max-w-2xl space-y-8">
    <!-- Edit form -->
    <div v-if="agent">
      <AgentAgentForm :initial="agent" :loading="saveLoading" @submit="onSave" />
    </div>

    <USeparator />

    <!-- Run task -->
    <div class="space-y-3">
      <h3 class="text-base font-semibold">Run Agent</h3>
      <p class="text-sm text-muted">Describe the task you want this agent to perform.</p>
      <UTextarea
        v-model="task"
        placeholder="Research the latest trends in AI agents and summarize them..."
        :rows="4"
        class="w-full"
      />
      <UButton
        icon="i-lucide-play"
        :loading="runLoading"
        :disabled="!task.trim()"
        @click="onRun"
      >
        Run Agent
      </UButton>
    </div>
  </div>
</template>
