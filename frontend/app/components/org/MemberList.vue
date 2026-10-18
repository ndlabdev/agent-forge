<script setup lang="ts">
import type { OrgMemberOut } from '~/types/org'
import type { OrgRole } from '~/types/role'
import { ASSIGNABLE_ROLES, ROLE_LABELS, ROLE_BADGE_COLORS, ROLE_RANK } from '~/utils/constants'

const props = defineProps<{
  members: OrgMemberOut[]
  loading: boolean
  currentUserId: string
  /** Your role: you change and remove only those below you, to roles below yours (backend core/permissions). */
  myRole: OrgRole | null
}>()

const myRank = computed(() => (props.myRole ? ROLE_RANK[props.myRole] : -1))
function canActOn(member: OrgMemberOut) {
  return member.user_id !== props.currentUserId && myRank.value > ROLE_RANK[member.role]
}

defineEmits<{
  remove: [userId: string]
  changeRole: [userId: string, role: OrgRole]
}>()

function getInitials(member: OrgMemberOut) {
  const name = member.name || member.email || '?'
  return name.slice(0, 2).toUpperCase()
}

function getAvatarColor(member: OrgMemberOut) {
  const colors = [
    'bg-blue-100 text-blue-600 dark:bg-blue-900/40 dark:text-blue-400',
    'bg-emerald-100 text-emerald-600 dark:bg-emerald-900/40 dark:text-emerald-400',
    'bg-violet-100 text-violet-600 dark:bg-violet-900/40 dark:text-violet-400',
    'bg-amber-100 text-amber-600 dark:bg-amber-900/40 dark:text-amber-400',
    'bg-rose-100 text-rose-600 dark:bg-rose-900/40 dark:text-rose-400',
    'bg-cyan-100 text-cyan-600 dark:bg-cyan-900/40 dark:text-cyan-400'
  ]
  const hash = member.user_id.charCodeAt(0) + member.user_id.charCodeAt(member.user_id.length - 1)
  return colors[hash % colors.length]
}

function formatJoined(date: string | null) {
  if (!date) return 'Pending'
  return new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

const roleOptions = computed(() => ASSIGNABLE_ROLES
  .filter(r => ROLE_RANK[r] < myRank.value)
  .map(r => ({ value: r, label: ROLE_LABELS[r] })))
</script>

<template>
  <!-- Loading -->
  <div
    v-if="loading"
    class="space-y-3"
  >
    <USkeleton
      v-for="i in 3"
      :key="i"
      class="h-16 rounded-xl"
    />
  </div>

  <!-- Empty -->
  <div
    v-else-if="members.length === 0"
    class="rounded-xl border border-default bg-default p-8 text-center"
  >
    <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
      <UIcon
        name="i-lucide-users"
        class="size-6 text-muted"
      />
    </div>
    <p class="text-sm font-medium mt-3">
      No members yet
    </p>
    <p class="text-xs text-muted mt-1">
      Invite people to start collaborating
    </p>
  </div>

  <!-- Members -->
  <div
    v-else
    class="rounded-xl border border-default bg-default overflow-hidden"
  >
    <div
      v-for="(member, index) in members"
      :key="member.user_id"
      class="flex items-center gap-3 px-4 py-3.5 sm:px-5 transition-colors hover:bg-muted/30"
      :class="index !== members.length - 1 && 'border-b border-default'"
    >
      <!-- Avatar -->
      <div
        class="flex items-center justify-center size-10 rounded-full shrink-0 text-xs font-bold select-none"
        :class="member.role === 'owner'
          ? 'bg-linear-to-br from-indigo-500 to-purple-600 text-white'
          : getAvatarColor(member)"
      >
        <UIcon
          v-if="member.role === 'owner'"
          name="i-lucide-crown"
          class="size-4"
        />
        <template v-else>
          {{ getInitials(member) }}
        </template>
      </div>

      <!-- Info -->
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-1.5">
          <p class="text-sm font-medium truncate">
            {{ member.name || member.email?.split('@')[0] || 'Member' }}
          </p>
          <span
            v-if="member.user_id === currentUserId"
            class="text-[10px] font-medium text-primary bg-primary/10 px-1.5 py-0.5 rounded-full shrink-0"
          >
            you
          </span>
        </div>
        <p
          v-if="member.email"
          class="text-xs text-muted truncate mt-0.5"
        >
          {{ member.email }}
        </p>
      </div>

      <!-- Joined date (desktop only) -->
      <span class="text-xs text-muted tabular-nums hidden sm:block shrink-0">
        {{ formatJoined(member.joined_at) }}
      </span>

      <!-- Role: dropdown for owner viewing non-owners, badge for everyone else -->
      <USelect
        v-if="canActOn(member)"
        :model-value="member.role"
        :items="roleOptions"
        size="xs"
        class="w-24 shrink-0"
        @update:model-value="$emit('changeRole', member.user_id, $event as OrgRole)"
      />
      <UBadge
        v-else
        :color="ROLE_BADGE_COLORS[member.role]"
        variant="subtle"
        size="xs"
        class="shrink-0 capitalize"
      >
        {{ ROLE_LABELS[member.role] ?? member.role }}
      </UBadge>

      <!-- Remove button -->
      <UButton
        v-if="canActOn(member)"
        icon="i-lucide-user-minus"
        color="error"
        variant="ghost"
        size="xs"
        class="shrink-0"
        @click="$emit('remove', member.user_id)"
      />
      <div
        v-else
        class="w-7 shrink-0"
      />
    </div>
  </div>
</template>
