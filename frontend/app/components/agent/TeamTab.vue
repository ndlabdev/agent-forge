<script setup lang="ts">
import { useAgentAssignmentsQuery, useOrgMembersQuery, useAssignAgentMutation, useUnassignAgentMutation, useCurrentOrgQuery } from '~/queries/useOrg'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{
  agentId: string
}>()

const toast = useToast()
const agentIdRef = computed(() => props.agentId)

const { data: orgData } = useCurrentOrgQuery()
const hasOrg = computed(() => !!orgData.value?.data)

const { data: assignmentsData, isLoading } = useAgentAssignmentsQuery(agentIdRef, hasOrg)
const { data: membersData } = useOrgMembersQuery(hasOrg)

const assignments = computed(() => assignmentsData.value?.data ?? [])
const members = computed(() => membersData.value?.data ?? [])

const _ownerId = computed(() => orgData.value?.data?.owner_id)
const assignedUserIds = computed(() => new Set(assignments.value.map(a => a.user_id)))
const unassignedMembers = computed(() =>
  members.value.filter(m => m.role !== 'owner' && !assignedUserIds.value.has(m.user_id))
)

const { mutateAsync: assign, isPending: assigning } = useAssignAgentMutation()
const { mutateAsync: unassign } = useUnassignAgentMutation()

async function onAssign(userId: string) {
  try {
    await assign({ agentId: props.agentId, userId })
    toast.add({ title: 'Member assigned', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to assign', description: getErrorMessage(err), color: 'error' })
  }
}

async function onUnassign(userId: string) {
  try {
    await unassign({ agentId: props.agentId, userId })
    toast.add({ title: 'Member unassigned', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to unassign', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <!-- No org -->
  <div
    v-if="!hasOrg"
    class="text-center py-12"
  >
    <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
      <UIcon
        name="i-lucide-building-2"
        class="size-6 text-muted"
      />
    </div>
    <p class="text-sm font-medium mt-3">
      No organization
    </p>
    <p class="text-sm text-muted mt-1">
      Create or join an organization to share agents with your team.
    </p>
    <UButton
      to="/settings/organization"
      label="Set up Organization"
      icon="i-lucide-building-2"
      variant="outline"
      color="neutral"
      size="sm"
      class="mt-4"
    />
  </div>

  <!-- Has org -->
  <div
    v-else
    class="space-y-6"
  >
    <!-- Add members -->
    <div
      v-if="unassignedMembers.length > 0"
      class="space-y-3"
    >
      <h3 class="text-sm font-semibold">
        Add Team Members
      </h3>
      <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
        <div
          v-for="member in unassignedMembers"
          :key="member.user_id"
          class="flex items-center gap-3 px-4 py-3"
        >
          <div class="flex items-center justify-center size-9 rounded-full bg-muted/60 shrink-0">
            <UIcon
              name="i-lucide-user"
              class="size-4 text-muted"
            />
          </div>
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium truncate">
              {{ member.name || member.email }}
            </p>
            <p class="text-xs text-muted truncate">
              {{ member.email }}
            </p>
          </div>
          <UButton
            icon="i-lucide-plus"
            color="primary"
            variant="ghost"
            size="xs"
            :loading="assigning"
            @click="onAssign(member.user_id)"
          />
        </div>
      </div>
    </div>

    <!-- Assigned members -->
    <div class="space-y-3">
      <div class="flex items-center justify-between">
        <h3 class="text-sm font-semibold">
          Assigned Members
        </h3>
        <UBadge
          v-if="!isLoading"
          color="neutral"
          size="sm"
        >
          {{ assignments.length }}
        </UBadge>
      </div>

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
        v-else-if="assignments.length === 0"
        class="text-center py-8"
      >
        <UIcon
          name="i-lucide-users"
          class="size-8 text-muted mx-auto"
        />
        <p class="text-sm text-muted mt-2">
          No members assigned to this agent
        </p>
      </div>

      <div
        v-else
        class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden"
      >
        <div
          v-for="assignment in assignments"
          :key="assignment.user_id"
          class="flex items-center gap-3 px-4 py-3"
        >
          <div class="flex items-center justify-center size-9 rounded-full bg-emerald-100 dark:bg-emerald-900/30 shrink-0">
            <UIcon
              name="i-lucide-user-check"
              class="size-4 text-emerald-500"
            />
          </div>
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium truncate">
              {{ assignment.name || assignment.email }}
            </p>
            <p class="text-xs text-muted truncate">
              {{ assignment.email }}
            </p>
          </div>
          <UButton
            icon="i-lucide-x"
            color="error"
            variant="ghost"
            size="xs"
            @click="onUnassign(assignment.user_id)"
          />
        </div>
      </div>
    </div>
  </div>
</template>
