<script setup lang="ts">
import type { ApiResponse } from '~/types/api'
import type { KBOut } from '~/types/knowledge-base'
import { useKBAgentsQuery } from '~/queries/useKnowledgeBases'
import { queryKeys } from '~/queries/keys'

/** The agents that read a knowledge base (docs/KNOWLEDGE_BASES_UI_PLAN.md §3.3):
 * by name those you may use, the rest a count; and adding it to one of yours
 * of the same space (an organization's KB, its agents; yours, your own). */
const props = defineProps<{ kb: KBOut }>()

const toast = useToast()
const { api } = useApi()
const queryClient = useQueryClient()
const { data, isLoading, isError, refetch } = useKBAgentsQuery(() => props.kb.id)
const using = computed(() => data.value?.data ?? null)

const picking = ref(false)
const find = ref('')
const searched = refDebounced(find, 300)
const agentFilters = computed(() => ({ search: searched.value.trim() || undefined, space: props.kb.org_id ?? 'personal' }))
const agentsQ = useAgentsQuery(agentFilters)
const choices = computed(() => {
  const taken = new Set(using.value?.agents.map(a => a.id) ?? [])
  return (agentsQ.data.value?.pages.flatMap(p => p.data) ?? [])
    .filter(a => !taken.has(a.id) && a.access === 'manage' && !a.pipeline?.length)
})

const adding = ref<string | null>(null)
async function addTo(agent: { id: string, name: string }) {
  adding.value = agent.id
  try {
    // What its runs read now stays (one of another space, attached before, goes — the server would refuse it).
    const current = await api<ApiResponse<KBOut[]>>(`/agents/${agent.id}/knowledge-bases`)
    const kept = current.data.filter(k => k.in_use !== false).map(k => k.id)
    await api(`/agents/${agent.id}/knowledge-bases`, { method: 'PUT', body: { kb_ids: [...kept, props.kb.id] } })
    toast.add({ title: `${agent.name} now reads ${props.kb.name}`, color: 'success' })
    picking.value = false
    queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.all })
    queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.byAgent(agent.id) })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn\'t add it', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    adding.value = null
  }
}
</script>

<template>
  <section
    class="space-y-4 max-w-2xl"
    data-testid="kb-agents"
  >
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="text-sm text-toned">
        Before answering, these agents look in it and use the passages that match well. They can also search it while they work, and cite what they used.
      </p>
      <UButton
        size="sm"
        icon="i-lucide-plus"
        label="Use in an agent"
        @click="picking = true"
      />
    </div>

    <USkeleton
      v-if="isLoading"
      class="h-24 rounded-xl"
    />
    <UAlert
      v-else-if="isError"
      color="error"
      variant="subtle"
      title="Couldn't load its agents"
      :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
    />
    <p
      v-else-if="using && !using.agents.length && !using.others"
      class="text-sm text-toned"
    >
      No agent uses it yet.
    </p>
    <ul
      v-else-if="using"
      class="divide-y divide-default rounded-xl border border-default"
    >
      <li
        v-for="a in using.agents"
        :key="a.id"
        class="p-3 flex flex-wrap items-center gap-x-3 gap-y-1"
      >
        <NuxtLink
          :to="`/agents/${a.id}#knowledge`"
          class="text-sm font-medium underline-offset-2 hover:underline"
        >
          {{ a.name }}
        </NuxtLink>
        <NuxtLink
          :to="`/agents/${a.id}#evals`"
          class="text-xs text-toned underline-offset-2 hover:underline ml-auto"
        >
          Evals
        </NuxtLink>
      </li>
      <li
        v-if="using.others"
        class="p-3 text-sm text-toned"
      >
        and {{ using.others }} other agent{{ using.others === 1 ? '' : 's' }} you don't have access to
      </li>
    </ul>

    <UModal
      v-model:open="picking"
      title="Use it in an agent"
      :description="kb.org_id ? 'The organization\'s agents you manage.' : 'Your own agents.'"
    >
      <template #body>
        <div class="space-y-3">
          <UInput
            v-model="find"
            icon="i-lucide-search"
            placeholder="Search agents"
            aria-label="Search agents"
            class="w-full"
          />
          <USkeleton
            v-if="agentsQ.isLoading.value"
            class="h-24 rounded-lg"
          />
          <p
            v-else-if="!choices.length"
            class="text-sm text-toned"
          >
            No agent to add it to{{ find ? ' matches' : '' }}.
          </p>
          <ul
            v-else
            class="space-y-1.5 max-h-80 overflow-y-auto"
          >
            <li
              v-for="a in choices"
              :key="a.id"
            >
              <UButton
                block
                color="neutral"
                variant="outline"
                class="justify-between"
                trailing-icon="i-lucide-plus"
                :label="a.name"
                :aria-label="`Use it in ${a.name}`"
                :loading="adding === a.id"
                :disabled="adding !== null && adding !== a.id"
                @click="addTo(a)"
              />
            </li>
          </ul>
        </div>
      </template>
    </UModal>
  </section>
</template>
