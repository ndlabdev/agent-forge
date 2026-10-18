<script setup lang="ts">
import type { RememberedPerson } from '~/types/memory'
import { useMemoriesQuery, useMemoryMutation, usePeopleQuery } from '~/queries/useMemories'
import { useAgentQuery, useUpdateAgentMutation } from '~/queries/useAgents'

// "Remember people": what the agent keeps about each person it talks to,
// written by the agent itself and recalled only for that person.
const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data: agentData } = useAgentQuery(() => props.agentId)
const agent = computed(() => agentData.value?.data)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
const change = useMemoryMutation(() => props.agentId)

const peopleQuery = usePeopleQuery(() => props.agentId)
const people = computed(() => peopleQuery.data.value?.pages.flatMap(p => p.data) ?? [])

const open = ref<string | null>(null)
const factsQuery = useMemoriesQuery(() => props.agentId, 'person', '', open)
const facts = computed(() => factsQuery.data.value?.pages.flatMap(p => p.data) ?? [])

async function setOn(on: boolean) {
  try {
    await updateAgent.mutateAsync({ memory_people: on })
  } catch (err) {
    toast.add({ title: 'Could not change the setting', description: getErrorMessage(err), color: 'error' })
  }
}

function who(p: RememberedPerson) {
  return p.is_you ? `${p.subject_label || 'You'} (you)` : (p.subject_label || 'Someone')
}

const confirm = ref<{ type: 'fact', id: string } | { type: 'person', person: RememberedPerson } | null>(null)
async function onConfirm() {
  const op = confirm.value
  confirm.value = null
  if (!op) return
  try {
    if (op.type === 'fact') await change.mutateAsync({ type: 'delete', id: op.id })
    else {
      await change.mutateAsync({ type: 'forget-person', subject: op.person.subject_key })
      if (open.value === op.person.subject_key) open.value = null
    }
  } catch (err) {
    toast.add({ title: 'Could not delete', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <section
    class="rounded-xl border border-default p-5 space-y-4"
    data-testid="memory-people"
  >
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h3 class="text-sm font-semibold">
          Remember people
        </h3>
        <p class="text-xs text-muted mt-0.5 max-w-xl">
          The agent keeps short facts about the person it talks to — their name, a preference, an open issue — and uses them the next time that same person talks to it. Never for anyone else.
        </p>
      </div>
      <USwitch
        :model-value="!!agent?.memory_people"
        :loading="updateAgent.isPending.value"
        label="Remember people"
        data-testid="people-switch"
        @update:model-value="setOn"
      />
    </div>

    <ul
      v-if="agent?.memory_people"
      class="text-xs text-muted list-disc pl-5 space-y-0.5"
    >
      <li>Only people signed in to AgentForge (Run and Chat). Runs from an API key, webhook, widget, schedule, batch or eval remember nothing.</li>
      <li>Up to 3 facts per conversation and 50 per person; nothing that looks like a password, code or card number.</li>
      <li>Once a conversation reads a web page, file or another outside source, nothing more is remembered in it.</li>
      <li>A fact unused for 180 days is deleted. People can ask the agent to forget.</li>
    </ul>

    <p
      v-if="peopleQuery.isLoading.value"
      class="text-sm text-muted"
    >
      Loading…
    </p>
    <p
      v-else-if="people.length === 0"
      class="text-sm text-muted"
    >
      {{ agent?.memory_people ? 'Nothing remembered about anyone yet.' : 'Off.' }}
    </p>
    <ul
      v-else
      class="divide-y divide-default rounded-lg border border-default"
    >
      <li
        v-for="p in people"
        :key="p.subject_key"
        data-testid="person"
      >
        <div class="flex items-center gap-3 px-3 py-2.5">
          <UIcon
            name="i-lucide-user-round"
            class="size-4 text-muted shrink-0"
          />
          <!-- Someone else (you own its organization): who and how many, to forget on request — never what -->
          <button
            type="button"
            class="flex-1 min-w-0 text-left text-sm"
            :disabled="p.can_read === false"
            :class="p.can_read === false && 'cursor-default'"
            @click="open = open === p.subject_key ? null : p.subject_key"
          >
            <span class="font-medium">{{ who(p) }}</span>
            <span class="text-xs text-muted"> · {{ p.facts }} fact{{ p.facts === 1 ? '' : 's' }} · {{ p.last_used_at ? `used ${formatTimeAgo(p.last_used_at)}` : `saved ${formatTimeAgo(p.updated_at)}` }}</span>
            <span
              v-if="p.can_read === false"
              class="text-xs text-muted"
            > · private to them — you can only forget it, when they ask</span>
          </button>
          <UButton
            size="xs"
            color="error"
            variant="ghost"
            @click="confirm = { type: 'person', person: p }"
          >
            Forget
          </UButton>
        </div>
        <ul
          v-if="open === p.subject_key"
          class="px-10 pb-3 space-y-1"
        >
          <li
            v-for="f in facts"
            :key="f.id"
            class="flex items-start gap-2 text-sm"
            data-testid="person-fact"
          >
            <span class="flex-1 whitespace-pre-wrap wrap-break-word">{{ f.content }}</span>
            <UButton
              icon="i-lucide-trash-2"
              size="xs"
              color="error"
              variant="ghost"
              aria-label="Delete fact"
              @click="confirm = { type: 'fact', id: f.id }"
            />
          </li>
        </ul>
      </li>
    </ul>

    <CommonConfirmModal
      :open="!!confirm"
      :title="confirm?.type === 'person' ? `Forget everything about ${who(confirm.person)}?` : 'Delete this fact?'"
      description="It is deleted for good."
      subtitle="Can't be undone"
      confirm-label="Delete"
      @close="confirm = null"
      @confirm="onConfirm"
    />
  </section>
</template>
