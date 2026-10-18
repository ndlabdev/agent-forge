<script setup lang="ts">
import type { AgentShareLevel } from '~/types/role'
import { useAgentAssignmentsQuery, useAssignAgentMutation, useUnassignAgentMutation } from '~/queries/useOrg'
import { ROLE_LABELS, SHARE_LEVELS } from '~/utils/constants'
import { getErrorMessage } from '~/utils/error'

// Who has access to this agent, and how far — shown to those who manage it
// (the tab needs manage; the server checks the same: backend core/agent_access).
// The people are of the agent's organization, whichever one is selected in the app.
const props = defineProps<{
  agentId: string
  /** The agent's organization; none for a personal agent, which is only its owner's. */
  orgId: string | null
}>()

const toast = useToast()
const agentIdRef = computed(() => props.agentId)
const isOrgAgent = computed(() => !!props.orgId)

const { data: assignmentsData, isLoading } = useAgentAssignmentsQuery(agentIdRef, isOrgAgent)

const assignments = computed(() => assignmentsData.value?.data ?? [])
const members = computed(() => assignmentsData.value?.members ?? [])

// The owner and admins manage every agent: listed, not shared with.
const managersByRole = computed(() => members.value.filter(m => m.role === 'owner' || m.role === 'admin'))
const sharedIds = computed(() => new Set(assignments.value.map(a => a.user_id)))
const notYetShared = computed(() =>
  members.value.filter(m => m.role !== 'owner' && m.role !== 'admin' && !sharedIds.value.has(m.user_id))
)

function nameOf(person: { name: string | null, email: string | null }): string {
  return person.name || person.email || 'A member'
}

// A viewer can only be given use.
function levelsFor(role: string) {
  return SHARE_LEVELS.filter(level => role !== 'viewer' || level.value === 'use')
    .map(level => ({ value: level.value, label: level.label, description: level.description }))
}

const newLevel = reactive<Record<string, AgentShareLevel>>({})

const { mutateAsync: assign, isPending: assigning } = useAssignAgentMutation()
const { mutateAsync: unassign } = useUnassignAgentMutation()

async function share(userId: string, level: AgentShareLevel, name: string) {
  try {
    await assign({ agentId: props.agentId, userId, level })
    toast.add({ title: `${name}: ${SHARE_LEVELS.find(l => l.value === level)?.label}`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not share', description: getErrorMessage(err), color: 'error' })
  }
}

async function stopSharing(userId: string, name: string) {
  try {
    await unassign({ agentId: props.agentId, userId })
    toast.add({
      title: `No longer shared with ${name}`,
      description: 'Their schedules, webhooks and widgets on it stopped.',
      color: 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Could not stop sharing', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <!-- A personal agent: only yours -->
  <div
    v-if="!isOrgAgent"
    class="text-center py-12"
    data-testid="team-tab-personal"
  >
    <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
      <UIcon
        name="i-lucide-building-2"
        class="size-6 text-muted"
      />
    </div>
    <p class="text-sm font-medium mt-3">
      A personal agent
    </p>
    <p class="text-sm text-muted mt-1 max-w-md mx-auto">
      Only you use it, and it uses only your own secrets and tools. To share an agent with your team,
      make a new one with the organization selected, and set "Whose agent" to the organization.
    </p>
    <UButton
      to="/settings/organization"
      label="Organization settings"
      icon="i-lucide-building-2"
      variant="outline"
      color="neutral"
      size="sm"
      class="mt-4"
    />
  </div>

  <div
    v-else
    class="space-y-6"
    data-testid="team-tab"
  >
    <!-- What each level means -->
    <div class="rounded-xl border border-default bg-muted/20 p-4 space-y-1.5">
      <p class="text-sm font-semibold">
        How far it is shared
      </p>
      <div
        v-for="level in SHARE_LEVELS"
        :key="level.value"
        class="text-xs text-muted"
      >
        <span class="font-medium text-default">{{ level.label }}</span> — {{ level.description }}
      </div>
    </div>

    <!-- Who has access -->
    <div class="space-y-3">
      <h3 class="text-sm font-semibold">
        Who has access
      </h3>
      <div
        v-if="isLoading"
        class="space-y-2"
      >
        <USkeleton
          v-for="i in 3"
          :key="i"
          class="h-14 rounded-xl"
        />
      </div>
      <div
        v-else
        class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
      >
        <div
          v-for="m in managersByRole"
          :key="m.user_id"
          class="flex items-center gap-3 px-4 py-3"
        >
          <UIcon
            name="i-lucide-shield"
            class="size-4 text-muted shrink-0"
          />
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium truncate">
              {{ nameOf(m) }}
            </p>
            <p class="text-xs text-muted">
              {{ ROLE_LABELS[m.role as keyof typeof ROLE_LABELS] ?? m.role }} — manages every agent of the organization
            </p>
          </div>
        </div>
        <div
          v-for="a in assignments"
          :key="a.user_id"
          class="flex items-center gap-3 px-4 py-3"
          :data-testid="`share-${a.user_id}`"
        >
          <UIcon
            name="i-lucide-user-check"
            class="size-4 text-emerald-500 shrink-0"
          />
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium truncate">
              {{ nameOf(a) }}
            </p>
            <p class="text-xs text-muted">
              {{ ROLE_LABELS[a.role as keyof typeof ROLE_LABELS] ?? a.role }}<template v-if="a.shared_by">
                · shared by {{ a.shared_by }}
              </template>
            </p>
          </div>
          <USelect
            :model-value="a.level"
            :items="levelsFor(a.role)"
            size="xs"
            class="w-40"
            :aria-label="`Access of ${nameOf(a)}`"
            @update:model-value="(v: AgentShareLevel) => v !== a.level && share(a.user_id, v, nameOf(a))"
          />
          <UTooltip text="Stop sharing">
            <UButton
              icon="i-lucide-x"
              color="error"
              variant="ghost"
              size="xs"
              :aria-label="`Stop sharing with ${nameOf(a)}`"
              @click="stopSharing(a.user_id, nameOf(a))"
            />
          </UTooltip>
        </div>
      </div>
    </div>

    <!-- Share with -->
    <div
      v-if="notYetShared.length > 0"
      class="space-y-3"
    >
      <h3 class="text-sm font-semibold">
        Share with
      </h3>
      <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
        <div
          v-for="member in notYetShared"
          :key="member.user_id"
          class="flex items-center gap-3 px-4 py-3"
        >
          <UIcon
            name="i-lucide-user"
            class="size-4 text-muted shrink-0"
          />
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium truncate">
              {{ nameOf(member) }}
            </p>
            <p class="text-xs text-muted">
              {{ ROLE_LABELS[member.role as keyof typeof ROLE_LABELS] ?? member.role }}
            </p>
          </div>
          <USelect
            :model-value="newLevel[member.user_id] ?? 'use'"
            :items="levelsFor(member.role)"
            size="xs"
            class="w-40"
            :aria-label="`Level for ${nameOf(member)}`"
            @update:model-value="(v: AgentShareLevel) => newLevel[member.user_id] = v"
          />
          <UButton
            label="Share"
            icon="i-lucide-plus"
            size="xs"
            :loading="assigning"
            @click="share(member.user_id, newLevel[member.user_id] ?? 'use', nameOf(member))"
          />
        </div>
      </div>
    </div>
  </div>
</template>
