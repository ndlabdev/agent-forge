<script setup lang="ts">
import { useCreateKBMutation } from '~/queries/useKnowledgeBases'

definePageMeta({ middleware: 'auth' })

// One step (docs/KNOWLEDGE_BASES_UI_PLAN.md Q1, §3.2): name it, add files,
// Create — it is made, the files are sent, then its page shows them processed.
const toast = useToast()
const createKB = useCreateKBMutation()
const queue = useKbUploadQueue()
const busy = ref(false)

async function onCreate(data: { name: string, description?: string, share_with_org?: boolean }) {
  busy.value = true
  try {
    const kb = (await createKB.mutateAsync(data)).data
    await queue.start(kb.id)
    const failed = queue.items.value.filter(i => i.state === 'failed').length
    toast.add(failed
      ? { title: `${kb.name} created`, description: `${failed} file${failed === 1 ? '' : 's'} couldn't be added — add them from its page.`, color: 'warning' }
      : { title: `${kb.name} created`, color: 'success' })
    await navigateTo(`/knowledge-bases/${kb.id}`)
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t create it', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    busy.value = false
  }
}
const waiting = computed(() => queue.items.value.filter(i => i.state === 'waiting').length)
</script>

<template>
  <UDashboardPanel id="kb-new">
    <template #header>
      <UDashboardNavbar title="New knowledge base">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-2xl space-y-5">
        <UButton
          to="/knowledge-bases"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          label="Knowledge Bases"
          class="-ml-2"
        />

        <KbForm
          :loading="busy"
          :submit-label="waiting ? `Create and add ${waiting} file${waiting === 1 ? '' : 's'}` : 'Create knowledge base'"
          @submit="onCreate"
        >
          <UFormField
            label="Documents"
            description="Optional — you can add them later."
          >
            <KbUploadQueue
              :items="queue.items.value"
              @add="queue.add"
              @remove="queue.remove"
              @clear="queue.clearFinished"
            />
          </UFormField>
        </KbForm>
      </div>
    </template>
  </UDashboardPanel>
</template>
