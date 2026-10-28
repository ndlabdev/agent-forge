<script setup lang="ts">
import { useOrgRolesQuery } from '~/queries/useOrg'
import { ROLE_LABELS, ROLE_BADGE_COLORS, SHARE_LEVELS } from '~/utils/constants'

// What each role and each share level may do — the server's own table
// (GET /orgs/roles: backend core/permissions), shown as it is.
const { data, isLoading } = useOrgRolesQuery()
const { role: myRole } = useOrgRole()
const roles = computed(() => data.value?.data?.roles ?? [])
const levels = computed(() => data.value?.data?.levels ?? [])
const levelLabel = (name: string) => SHARE_LEVELS.find(l => l.value === name)?.label ?? name
</script>

<template>
  <div
    class="rounded-xl border border-default bg-default p-5 space-y-5"
    data-testid="org-roles"
  >
    <div>
      <p class="text-sm font-semibold">
        Roles and what they may do
      </p>
      <p class="text-xs text-muted mt-0.5">
        What the server enforces. Owners and admins change people's roles below theirs.
      </p>
    </div>
    <div
      v-if="isLoading"
      class="space-y-2"
    >
      <USkeleton
        v-for="i in 4"
        :key="i"
        class="h-16 rounded-lg"
      />
    </div>
    <div
      v-else
      class="space-y-3"
    >
      <div
        v-for="r in roles"
        :key="r.name"
        class="rounded-lg border p-3"
        :class="r.name === myRole ? 'border-primary bg-primary/5' : 'border-default'"
      >
        <div class="flex items-center gap-2">
          <UBadge
            :color="ROLE_BADGE_COLORS[r.name]"
            variant="subtle"
            size="sm"
          >
            {{ ROLE_LABELS[r.name] }}
          </UBadge>
          <span
            v-if="r.name === myRole"
            class="text-xs text-primary font-medium"
          >your role</span>
        </div>
        <ul class="mt-2 space-y-0.5">
          <li
            v-for="c in r.capabilities"
            :key="c"
            class="text-xs text-muted"
          >
            · {{ c }}
          </li>
        </ul>
      </div>
    </div>
    <div v-if="levels.length">
      <p class="text-sm font-semibold">
        How far an agent is shared
      </p>
      <p class="text-xs text-muted mt-0.5 mb-2">
        Members and viewers have the agents shared with them, at one of these (a viewer: use only).
      </p>
      <div class="space-y-2">
        <div
          v-for="l in levels"
          :key="l.name"
          class="text-xs"
        >
          <span class="font-medium">{{ levelLabel(l.name) }}</span>
          <span class="text-muted"> — {{ l.capabilities.join('; ') }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
