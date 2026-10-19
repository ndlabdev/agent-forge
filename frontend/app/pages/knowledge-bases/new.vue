<script setup lang="ts">
import type { KBCreate } from '~/types/knowledge-base'
import { useCreateKBMutation } from '~/queries/useKnowledgeBases'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const createKB = useCreateKBMutation()

async function onCreate(data: { name: string, description?: string, share_with_org?: boolean }) {
  try {
    const result = await createKB.mutateAsync(data)
    toast.add({ title: 'Knowledge base created', color: 'success' })
    await navigateTo(`/knowledge-bases/${result.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to create knowledge base.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}
</script>

<template>
  <UDashboardPanel id="kb-new">
    <template #header>
      <UDashboardNavbar title="New Knowledge Base">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-2xl">
        <UButton
          to="/knowledge-bases"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          class="mb-4"
        >
          Back to Knowledge Bases
        </UButton>

        <KbForm
          :loading="createKB.isPending.value"
          @submit="onCreate"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
